"""Applies one Backlog reason to data/backlog_notes.json. Run by .github/workflows/note.yml (started by api/backlog-note.js).
Input (environment): NOTE_NAME, NOTE_TICKET, NOTE_SPRINT, NOTE_TEXT. The file is {"PROD-1": {"S25": "reason"}}: one reason per ticket and per sprint it left.
An empty text removes the reason. Anything that does not pass is refused with a plain reason and nothing is written."""
import json, os, pathlib, re, sys

PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"]
MAX_TEXT = 280
FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "backlog_notes.json"


def clean(name, ticket, sprint, text):
    """Returns (ticket, sprint, text) or raises ValueError with a plain reason."""
    if name not in PEOPLE: raise ValueError("Unknown person")
    if not isinstance(ticket, str) or not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}-\d{1,7}", ticket): raise ValueError("Bad ticket")
    if not isinstance(sprint, str) or not re.fullmatch(r"S\d{1,3}", sprint): raise ValueError("Bad sprint")
    if not isinstance(text, str): raise ValueError("Bad text")
    text = re.sub(r"\s+", " ", text).strip()
    if re.search(r"[\x00-\x1f\x7f<>]", text): raise ValueError("The text has characters that are not allowed")
    if len(text) > MAX_TEXT: raise ValueError(f"The reason is longer than {MAX_TEXT} characters")
    return ticket, sprint, text


def apply(data, ticket, sprint, text):
    data = {k: dict(v) for k, v in (data.items() if isinstance(data, dict) else []) if isinstance(v, dict)}
    if text:
        data.setdefault(ticket, {})[sprint] = text
    elif ticket in data:
        data[ticket].pop(sprint, None)
        if not data[ticket]: del data[ticket]
    return dict(sorted(data.items()))


def main():
    t, s, x = clean(os.environ.get("NOTE_NAME", ""), os.environ.get("NOTE_TICKET", ""), os.environ.get("NOTE_SPRINT", ""), os.environ.get("NOTE_TEXT", ""))
    try: cur = json.loads(FILE.read_text())
    except Exception: cur = {}
    new = apply(cur, t, s, x)
    FILE.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n")
    print(f"{t} {s}: reason {'saved' if x else 'removed'}")


if __name__ == "__main__":
    try: main()
    except ValueError as e: sys.exit("Refused: " + str(e))
