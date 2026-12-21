// Leave relay on Vercel. The dashboard calls this when someone saves their leave; it starts the GitHub job that checks the change and writes data/leave.json.
// The token is the same private Vercel setting the refresh relay uses (GH_TOKEN, Actions: Read and write). The page never sees it.
// Like the sign-in page this is a light gate for a small team: it checks the page address, the person and the dates, and stops after 40 updates in 24 hours.
const REPO = "ckvcanary/sprint-dashboard", WORKFLOW = "leave.yml";
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"], MAX_CHANGES = 62, LIMIT = 40, SHARED_LIMIT = 90, DAY_MS = 86400000;
const gh = (path, opt = {}) => fetch("https://api.github.com/repos/" + REPO + path, Object.assign({}, opt, {
  headers: { Authorization: "Bearer " + process.env.GH_TOKEN, Accept: "application/vnd.github+json", "User-Agent": "sprint-dashboard-relay", "Content-Type": "application/json" },
}));
function check(body, now) {
  if (typeof body === "string") { try { body = JSON.parse(body); } catch (e) { return "Bad request"; } }
  if (!body || typeof body !== "object") return "Bad request";
  if (!PEOPLE.includes(body.name)) return "Unknown person";
  const ch = body.changes;
  if (!Array.isArray(ch) || !ch.length) return "No days to change";
  if (ch.length > MAX_CHANGES) return "Too many days in one update";
  const today = Math.floor(now / DAY_MS) * DAY_MS;
  for (const c of ch) {
    if (!c || typeof c !== "object" || typeof c.date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(c.date)) return "Bad date";
    const t = Date.parse(c.date + "T00:00:00Z"); if (isNaN(t) || new Date(t).toISOString().slice(0, 10) !== c.date) return "Bad date";
    const wd = new Date(t).getUTCDay(); if (wd === 0 || wd === 6) return "Weekends are not working days";
    if (t < today - 60 * DAY_MS || t > today + 400 * DAY_MS) return "Date out of range";
    const h = c.hours; if (typeof h !== "number" || !isFinite(h) || h < 0 || h > 8 || (h * 2) % 1 !== 0) return "Hours must be 0 to 8 in steps of 0.5";
  }
  return null;
}
module.exports = async (req, res) => {
  const o = req.headers.origin, ok = ORIGINS.includes(o);
  res.setHeader("Access-Control-Allow-Origin", ok ? o : ORIGINS[0]);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "POST" || !ok) return res.status(403).json({ state: "denied" });
  const bad = check(req.body, Date.now());
  if (bad) return res.status(400).json({ state: "refused", detail: bad });
  try {
    const since = new Date(Date.now() - DAY_MS).toISOString().replace(/\.\d+Z$/, "Z");
    // every run that publishes the site counts, leave saves and refreshes together (the free Vercel plan allows 100 deployments a day; refresh.js stops clicks at 95)
    let n = 0, mine = 0;
    for (const wf of [WORKFLOW, "refresh.yml"]) { const cr = await gh("/actions/workflows/" + wf + "/runs?per_page=1&created=" + encodeURIComponent(">=" + since)); if (cr.ok) { const c = (await cr.json()).total_count || 0; n += c; if (wf === WORKFLOW) mine = c; } }
    if (mine >= LIMIT || n >= SHARED_LIMIT) return res.status(429).json({ state: "limit", used: n, limit: LIMIT });
    const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body;
    const r = await gh("/actions/workflows/" + WORKFLOW + "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main", inputs: { name: body.name, changes: JSON.stringify(body.changes) } }) });
    return r.ok ? res.status(200).json({ state: "queued", at: Date.now() }) : res.status(502).json({ state: "error", detail: "GitHub answered " + r.status });
  } catch (e) {
    return res.status(502).json({ state: "error", detail: "Could not reach GitHub" });
  }
};
module.exports.check = check;
