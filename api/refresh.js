// Refresh relay on Vercel. The dashboard calls this; it starts the GitHub job.
// The token is a private Vercel setting named GH_TOKEN (fine-grained: this repo only, Actions: Read and write). The page never sees it.
// A click never waits on a timer. A run that is queued has not read Jira yet, so a click joins it. A run that is already reading Jira may have read it before the new time log, so a new run is queued behind it (GitHub keeps one waiting run at most, so many clicks collapse into one).
// and refreshes stop at 95 in 24 hours (5 stay free for the scheduled pulls). Since 24 Dec 2026 a pull no longer publishes the site: its data goes to the private Blob store
// and the page reads it there, so the 100 deployments a day of the free Vercel plan no longer limit pulls. The store allows 2,000 writes a month and a pull writes 2 files,
// so clicks also stop once 800 pulls ran in 30 days (1,600 writes; the rest is kept for leave saves, 1 write each, and the scheduled pulls).
const REPO = "ckvcanary/sprint-dashboard", WORKFLOW = "refresh.yml";
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const ACTIVE = ["queued", "in_progress", "waiting", "pending", "requested"], LIMIT = 100, RESERVE = 5, DAY_MS = 86400000, MONTH_LIMIT = 800, MONTH_MS = 30 * DAY_MS;
const gh = (path, opt = {}) => fetch("https://api.github.com/repos/" + REPO + path, Object.assign({}, opt, {
  headers: { Authorization: "Bearer " + process.env.GH_TOKEN, Accept: "application/vnd.github+json", "User-Agent": "sprint-dashboard-relay", "Content-Type": "application/json" },
}));
// Who starts a pull (decided 24 Dec 2026, one role each):
//   cron-job.org pull job, 10:50 AM and 6:50 PM IST       PRIMARY scheduled pull (source cron-job.org)
//   cron-job.org catch-up job, 11:05 AM and 7:05 PM IST   SAFETY NET: pulls only when no scheduled pull worked in the last 2 hours (source catch-up)
//   GitHub Actions schedule, 11:20 AM and 7:20 PM IST     BACKUP if cron-job.org is down; GitHub starts these runs 3 to 15 hours late, so they almost always stand down
//   Refresh button                                        on demand, any time (manual)
//   ?mode=warm                                            not scheduled any more: a manual health check of GitHub and the token; starts nothing
// The cron-job.org timer calls this relay at 10:50 AM and 6:50 PM IST every day, weekends included (30 minutes either side of a slot counts as that slot). A call from cron-job.org inside a slot window is a scheduled pull:
// it always starts a run (the workflow queues it behind one already running) and tells the workflow so, so the Pull log records the slot as Pulled.
const SLOTS = [[10, 50], [18, 50]], WINDOW_MS = 30 * 60000;
function inSlotWindow(now) {
  const ist = new Date(now + 5.5 * 3600e3);
  const mins = ist.getUTCHours() * 60 + ist.getUTCMinutes();
  return SLOTS.some(([h, m]) => Math.abs(mins - (h * 60 + m)) * 60000 <= WINDOW_MS);
}
// A User-Agent can be copied by anyone, so once the private Vercel setting CRON_SECRET exists the timer must also send the same value in a header named x-cron-key. Without the setting the old User-Agent check stays (nothing breaks until the owner adds it to both places).
const sameText = (a, b) => { a = String(a || ""); b = String(b || ""); let d = a.length ^ b.length; for (let i = 0; i < Math.max(a.length, b.length); i++) d |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0); return d === 0; };
const cronKeyOk = req => !process.env.CRON_SECRET || sameText(req.headers["x-cron-key"], process.env.CRON_SECRET);
const fromCronJob = (req, now) => /cron-job\.org/i.test(req.headers["user-agent"] || "") && inSlotWindow(now) && cronKeyOk(req);
// Two extra calls from cron-job.org make the 10:50 AM and 6:50 PM pulls safe:
//   ?mode=warm     at 10:50 AM and 6:50 PM: wakes this function and checks that GitHub and the token answer; starts nothing.
//   ?mode=catchup  at 11:05 AM and 7:05 PM: starts a scheduled pull only when no scheduled pull worked in the last 2 hours (read from the public data/runs.json).
const RUNS_URL = "https://raw.githubusercontent.com/" + REPO + "/main/data/runs.json", CATCHUP_MS = 120 * 60000;
const modeOf = req => { try { return new URL(req.url || "/", "http://relay").searchParams.get("mode") || ""; } catch (e) { return ""; } };
async function lastScheduledPull() {
  try { const r = await fetch(RUNS_URL + "?v=" + Date.now()); if (!r.ok) return 0; const runs = await r.json(); const ok = runs.filter(x => x.trigger === "schedule" && x.ok).map(x => Date.parse(x.at)); return ok.length ? Math.max(...ok) : 0; } catch (e) { return 0; }
}
// Decides and dispatches one click. Clicks that arrive while this is still being decided share it (no timer): GitHub would only keep one waiting run anyway, so a burst of clicks must not use up the daily run count.
async function startClick(cron, source) {
  const iso = ms => new Date(Date.now() - ms).toISOString().replace(/\.\d+Z$/, "Z");
  // pulls in the last 24 hours (refresh runs only: leave saves and retrospective PDFs have limits of their own). Clicks stop at 95; the cron-job.org timer may use the last 5, so scheduled pulls still happen on a busy day.
  const count = async ms => { const cr = await gh("/actions/workflows/" + WORKFLOW + "/runs?per_page=1&created=" + encodeURIComponent(">=" + iso(ms))); return cr.ok ? ((await cr.json()).total_count || 0) : 0; };
  // the three reads go to GitHub side by side (24 Dec 2026): about 0.5 s saved on every click
  const [rr, n, m] = await Promise.all([cron ? { ok: false } : gh("/actions/workflows/" + WORKFLOW + "/runs?per_page=5"), count(DAY_MS), cron ? 0 : count(MONTH_MS)]);
  let followUp = false;
  if (rr.ok) {
    const runs = (await rr.json()).workflow_runs || [];
    const active = runs.filter(r => ACTIVE.includes(r.status));
    if (active.length) {
      const waiting = active.some(r => r.status !== "in_progress" && r.event !== "schedule");      // a queued run started by a click or the cron-job.org timer has not read Jira yet, so it will include whatever was logged before this click.
      // A queued GitHub schedule run is never joined: it stands down when the slot already has a scheduled pull, and a click joined to it would get no new data (18 Dec 2026).
      if (waiting) return [202, { state: "running", since: Date.now() }];
      followUp = true;     // the running pull already read Jira and may have missed a new log, so one more pull is queued behind it
    }
  }
  if (n >= (cron ? LIMIT : LIMIT - RESERVE)) return [429, { state: "limit", used: n, limit: LIMIT }];
  if (!cron && m >= MONTH_LIMIT) return [429, { state: "limit", reason: "month", used: m, limit: MONTH_LIMIT }];
  const r = await gh("/actions/workflows/" + WORKFLOW + "/dispatches", { method: "POST", body: JSON.stringify(cron ? { ref: "main", inputs: { source: source || "cron-job.org" } } : { ref: "main" }) });
  return r.ok ? [200, { state: followUp ? "queued" : "started", since: Date.now() }] : [502, { state: "error", detail: "GitHub answered " + r.status }];
}
// Vercel pull (25 Dec 2026): a click reads Jira in api/pull.py (about 8 to 12 s, no GitHub queue). GitHub below answers when it is off (VERCEL_PULL=off), fails, is busy or
// takes over 50 s. Timers stay on GitHub. /api/pull trusts only x-pull-key, an HMAC of BLOB_READ_WRITE_TOKEN. archive.yml then copies the data into the repository.
const PULL_TIMEOUT_MS = 50000, PULL_HOSTS = ["sprint-dashboard-umber.vercel.app"], ARCHIVE = "archive.yml";
const vercelPullOn = () => !!(process.env.BLOB_READ_WRITE_TOKEN && process.env.JIRA_BASE && process.env.JIRA_EMAIL && process.env.JIRA_TOKEN && process.env.VERCEL_PULL !== "off");
async function pullKey(tok) {
  const enc = new TextEncoder(), k = await crypto.subtle.importKey("raw", enc.encode(tok), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return Array.from(new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode("vercel-pull-v1"))), b => b.toString(16).padStart(2, "0")).join("");
}
function pullUrl(req) {      // production address only: the key never goes elsewhere
  if (process.env.VERCEL_PULL_URL) return process.env.VERCEL_PULL_URL;
  const h = String(req.headers["x-forwarded-host"] || req.headers.host || "").toLowerCase();
  return PULL_HOSTS.includes(h) ? "https://" + h + "/api/pull" : "";
}
async function vercelPull(req, since) {
  const url = pullUrl(req); if (!url) return { use: false, why: "not on the production address" };
  const ac = new AbortController(), t = setTimeout(() => ac.abort(), PULL_TIMEOUT_MS);
  try {
    const r = await fetch(url, { method: "POST", signal: ac.signal, headers: { "Content-Type": "application/json", "x-pull-key": await pullKey(process.env.BLOB_READ_WRITE_TOKEN) },
      body: JSON.stringify({ click: since, req: String(req.headers["x-vercel-id"] || "").slice(0, 58) }) });
    const got = await r.json().catch(() => null), out = got && typeof got === "object" ? got : {};
    if (r.status === 429 && out.state === "limit") return { use: true, code: 429, body: out };
    if (r.ok && ["done", "joined", "superseded"].includes(out.state) && typeof out.stamp === "string")
      return { use: true, code: 200, archive: out.state === "done", body: { state: "done", since, via: "vercel", stamp: out.stamp, pull: out.pull || null, joined: out.state === "joined" } };
    return { use: false, why: String(out.state || "answered " + r.status) };
  } catch (e) { return { use: false, why: e && e.name === "AbortError" ? "timeout" : "unreachable" }; }
  finally { clearTimeout(t); }
}
const later = p => {      // after the answer, via Vercel's waitUntil when offered
  try { const c = globalThis[Symbol.for("@vercel/request-context")], w = c && c.get && c.get() && c.get().waitUntil; if (typeof w === "function") { w(p); return null; } } catch (e) {}
  return p;
};
const archive = () => gh("/actions/workflows/" + ARCHIVE + "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main" }) }).then(() => null, () => null);
let deciding = null;
module.exports = async (req, res) => {
  const o = req.headers.origin, ok = ORIGINS.includes(o);
  res.setHeader("Access-Control-Allow-Origin", ok ? o : ORIGINS[0]);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "POST" || !ok) return res.status(403).json({ state: "denied" });
  try {
    const mode = modeOf(req);
    if (mode === "warm") {
      const t0 = Date.now(); let github = "unreachable";
      try { const r = await gh(""); github = r.ok ? "ok" : "token problem (" + r.status + ")"; } catch (e) {}
      return res.status(github === "ok" ? 200 : 502).json({ state: "warm", github, ms: Date.now() - t0 });
    }
    if (mode === "catchup") {
      const at = await lastScheduledPull();
      if (at && Date.now() - at < CATCHUP_MS) return res.status(200).json({ state: "already pulled", at: new Date(at).toISOString() });
    }
    const cron = fromCronJob(req, Date.now());
    let fellBack = "";
    if (!cron && mode !== "catchup" && vercelPullOn()) {
      const since = Date.now(), v = await vercelPull(req, since);
      if (v.use) { res.status(v.code).json(v.body); if (v.archive) { const p = later(archive()); if (p) await p; } return; }
      fellBack = v.why;
    }
    if (!cron && deciding) { const [code, out] = await deciding; return code === 200 ? res.status(202).json({ state: "running", since: Date.now() }) : res.status(code).json(out); }
    const job = startClick(cron, mode === "catchup" ? "catch-up" : "cron-job.org"); if (!cron) deciding = job;
    try { const [code, out] = await job; return res.status(code).json(fellBack ? Object.assign({}, out, { via: "github", fallback: fellBack }) : out); } finally { if (deciding === job) deciding = null; }
  } catch (e) {
    return res.status(502).json({ state: "error", detail: "Could not reach GitHub" });
  }
};

module.exports.inSlotWindow = inSlotWindow;
module.exports.pullKey = pullKey;
