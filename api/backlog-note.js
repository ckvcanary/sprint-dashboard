// Backlog reason relay on Vercel (25 Dec 2026). The dashboard calls this when someone adds, changes or removes the reason a user story is in the backlog;
// it starts the GitHub job that checks the change and writes data/backlog_notes.json. Same light gate as the Leave relay: it checks the page address,
// the person, the ticket, the sprint and the text, and stops after 40 saves in 24 hours. The token is the private Vercel setting the other relays use (GH_TOKEN); the page never sees it.
const REPO = "ckvcanary/sprint-dashboard", WORKFLOW = "note.yml";
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"], LIMIT = 40, MAX_TEXT = 280, DAY_MS = 86400000;
const gh = (path, opt = {}) => fetch("https://api.github.com/repos/" + REPO + path, Object.assign({}, opt, {
  headers: { Authorization: "Bearer " + process.env.GH_TOKEN, Accept: "application/vnd.github+json", "User-Agent": "sprint-dashboard-relay", "Content-Type": "application/json" },
}));
function check(body) {
  if (typeof body === "string") { try { body = JSON.parse(body); } catch (e) { return "Bad request"; } }
  if (!body || typeof body !== "object") return "Bad request";
  if (!PEOPLE.includes(body.name)) return "Unknown person";
  if (typeof body.ticket !== "string" || !/^[A-Z][A-Z0-9]{1,9}-\d{1,7}$/.test(body.ticket)) return "Bad ticket";
  if (typeof body.sprint !== "string" || !/^S\d{1,3}$/.test(body.sprint)) return "Bad sprint";
  if (typeof body.text !== "string") return "Bad text";
  const t = body.text.replace(/\s+/g, " ").trim();
  if (/[\u0000-\u001f\u007f<>]/.test(t)) return "The text has characters that are not allowed";
  if (t.length > MAX_TEXT) return "The reason is longer than " + MAX_TEXT + " characters";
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
  const bad = check(req.body);
  if (bad) return res.status(400).json({ state: "refused", detail: bad });
  try {
    const since = new Date(Date.now() - DAY_MS).toISOString().replace(/\.\d+Z$/, "Z");
    let mine = 0;
    { const cr = await gh("/actions/workflows/" + WORKFLOW + "/runs?per_page=1&created=" + encodeURIComponent(">=" + since)); if (cr.ok) mine = (await cr.json()).total_count || 0; }
    if (mine >= LIMIT) return res.status(429).json({ state: "limit", used: mine, limit: LIMIT });
    const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body;
    const r = await gh("/actions/workflows/" + WORKFLOW + "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main", inputs: { name: body.name, ticket: body.ticket, sprint: body.sprint, text: body.text.replace(/\s+/g, " ").trim() } }) });
    return r.ok ? res.status(200).json({ state: "queued", at: Date.now() }) : res.status(502).json({ state: "error", detail: "GitHub answered " + r.status });
  } catch (e) {
    return res.status(502).json({ state: "error", detail: "Could not reach GitHub" });
  }
};
module.exports.check = check;
