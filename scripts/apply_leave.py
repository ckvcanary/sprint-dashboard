"""Applies one leave update to data/leave.json. Run by .github/workflows/leave.yml.
Input (environment): LEAVE_NAME, LEAVE_CHANGES (JSON list of {"date": "YYYY-MM-DD", "hours": 0..8}); hours 0 removes the day.
New entries live in the "_all" list (the page puts each date into its sprint). Older entries in sprint lists such as "S24" are still read, and are moved when edited."""
import datetime as dt, json, os, pathlib, sys

PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]
MAX_CHANGES = 62
FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "leave.json"


def clean(name, changes, today=None):
    """Returns (name, [(date, hours)]) or raises ValueError with a plain reason."""
    if name not in PEOPLE: raise ValueError("Unknown person")
    if isinstance(changes, str): changes = json.loads(changes)
    if not isinstance(changes, list) or not changes: raise ValueError("No days to change")
    if len(changes) > MAX_CHANGES: raise ValueError("Too many days in one update")
    today = today or dt.date.today(); out = {}
    for c in changes:
        if not isinstance(c, dict): raise ValueError("Bad entry")
        try: d = dt.date.fromisoformat(str(c.get("date")))
        except ValueError: raise ValueError("Bad date")
        if d.weekday() > 4: raise ValueError("Weekends are not working days")
        if d < today - dt.timedelta(days=60) or d > today + dt.timedelta(days=400): raise ValueError("Date out of range")
        h = c.get("hours")
        if isinstance(h, bool) or not isinstance(h, (int, float)) or h < 0 or h > 8 or (h * 2) % 1: raise ValueError("Hours must be 0 to 8 in steps of 0.5")
        out[d.isoformat()] = float(h) if h % 1 else int(h)
    return name, sorted(out.items())


def apply(data, name, changes, now):
    # a line that is not an object (null, a number, text) is dropped; an object without a name or a date is kept as it is (the page ignores it) and never stops a save
    data = {k: [x for x in v if isinstance(x, dict)] for k, v in (data.items() if isinstance(data, dict) else []) if isinstance(v, list)}
    data.setdefault("_all", [])
    for date, hours in changes:
        for k in data:                                  # an older entry for the same person and day is dropped, then the new value is written
            data[k] = [x for x in data[k] if not (x.get("name") == name and x.get("date") == date)]
        if hours > 0: data["_all"].append({"name": name, "date": date, "hours": hours, "at": now})
    data["_all"].sort(key=lambda x: (str(x.get("date") or ""), str(x.get("name") or "")))
    return data


def main():
    name, ch = clean(os.environ.get("LEAVE_NAME", ""), os.environ.get("LEAVE_CHANGES", ""))
    cur = json.loads(FILE.read_text()) if FILE.exists() else {}
    new = apply(cur, name, ch, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
    FILE.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n")
    print(f"{name}: {len(ch)} day(s) updated")


if __name__ == "__main__":
    try: main()
    except ValueError as e: sys.exit("Refused: " + str(e))
