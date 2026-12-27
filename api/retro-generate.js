// Retrospective generator relay on Vercel. The dashboard calls this when someone presses "Generate retrospective PDF" (or deletes a generated file).
// It starts the GitHub job .github/workflows/retro.yml, which builds the PDF from the repository's data files and saves it under data/retrospectives/.
// The token is the same private Vercel setting the other relays use (GH_TOKEN, Actions: Read and write). The page never sees it.
// Like the sign-in page this is a light gate for a small team: it checks the page address, the person, the sprint and the file name, and stops after 10 generations and 20 deletes in 24 hours.
// Runs are counted whatever their state (queued, in progress or finished), and retro.yml has a concurrency group, so a burst of requests cannot publish more than one commit at a time.
const REPO = "ckvcanary/sprint-dashboard", WORKFLOW = "retro.yml";
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit", "Dashboard"], LIMIT = 10, DEL_LIMIT = 20, SHARED_LIMIT = 90, DAY_MS = 86400000;
const FILE_RE = /^Sprint\d{1,3}_Retrospective_\d{8}(?:_\d{4})?\.pdf$/;
const gh = (path, opt = {}) => fetch("https://api.github.com/repos/" + REPO + path, Object.assign({}, opt, {
  headers: { Authorization: "Bearer " + process.env.GH_TOKEN, Accept: "application/vnd.github+json", "User-Agent": "sprint-dashboard-relay", "Content-Type": "application/json" },
}));
function check(body) {
  if (typeof body === "string") { try { body = JSON.parse(body); } catch (e) { return "Bad request"; } }
  if (!body || typeof body !== "object") return "Bad request";
  if (!PEOPLE.includes(body.by)) return "Unknown requester";      // 27 Dec 2026: the page sends the generic actor "Dashboard" (no name is asked for generating); the seven names stay accepted
  if (body.delete != null) return typeof body.delete === "string" && FILE_RE.test(body.delete) ? null : "Bad file";
  if (typeof body.sprint !== "string" || !/^S\d{1,3}$/.test(body.sprint)) return "Choose a sprint";
  const n = +body.sprint.slice(1); if (n < 16 || n > 200) return "Choose a sprint";
  return null;
}
// Status of one request (24 Dec 2026): GET /api/retro-generate?id=<request id> follows the GitHub run the POST started, so the page can show real progress
// and a real failure instead of waiting six minutes. The id is the random request id the POST returned; the workflow puts it in its run name as [id].
//   waiting   GitHub has not listed the run yet (normal for the first few seconds)
//   queued    the run waits for a runner, or behind another retrospective run
//   running   with phase: start (runner setup), printer (Chromium), build (PDF built and saved to GitHub)
//   saved     the run finished and the PDF is in GitHub; the site still has to publish it (about 30 to 60 s), so the page keeps checking the list
//   nochange  the run finished but nothing changed (the same file was already there)
//   failed    the run failed (step names the step that failed); cancelled: GitHub cancelled it (a newer request replaced it in the queue)
const ID_RE = /^[a-z0-9]{10,24}$/;
const PHASES = [[/install chromium/i, "printer"], [/build the pdf/i, "build"]];
const phaseOf = steps => { const cur = (steps || []).find(x => x.status === "in_progress") || (steps || []).filter(x => x.status === "completed").pop(); if (!cur) return "start"; for (const [re, p] of PHASES) if (re.test(cur.name)) return p; return /post |complete job/i.test(cur.name) ? "build" : "start"; };
async function statusOf(id) {
  const cr = await gh("/actions/workflows/" + WORKFLOW + "/runs?per_page=30&event=workflow_dispatch");
  if (!cr.ok) return [502, { state: "error", detail: "Could not read the runs" }];
  const run = ((await cr.json()).workflow_runs || []).find(r => String(r.display_title || "").includes("[" + id + "]"));
  if (!run) return [200, { state: "waiting" }];
  const base = { run: run.id, created: run.created_at, started: run.run_started_at || null, updated: run.updated_at };
  if (run.status !== "completed") {
    if (run.status !== "in_progress") return [200, Object.assign(base, { state: "queued" })];
    let phase = "start"; try { const jr = await gh("/actions/runs/" + run.id + "/jobs"); if (jr.ok) { const job = ((await jr.json()).jobs || [])[0]; phase = phaseOf(job && job.steps); } } catch (e) {}
    return [200, Object.assign(base, { state: "running", phase })];
  }
  if (run.conclusion === "success") return [200, Object.assign(base, { state: "saved" })];
  if (run.conclusion === "cancelled") return [200, Object.assign(base, { state: "cancelled" })];
  let step = ""; try { const jr = await gh("/actions/runs/" + run.id + "/jobs"); if (jr.ok) { const job = ((await jr.json()).jobs || [])[0]; const f = ((job && job.steps) || []).find(x => x.conclusion === "failure"); step = f ? f.name : ""; } } catch (e) {}
  return [200, Object.assign(base, { state: "failed", step })];
}
const newId = () => { let s = ""; while (s.length < 16) s += Math.random().toString(36).slice(2); return s.slice(0, 16); };

module.exports = async (req, res) => {
  const o = req.headers.origin, ok = ORIGINS.includes(o);
  res.setHeader("Access-Control-Allow-Origin", ok ? o : ORIGINS[0]);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method === "GET") {
    const sf = req.headers["sec-fetch-site"];
    if (!(ok || sf === "same-origin" || sf === "same-site")) return res.status(403).json({ state: "denied" });
    res.setHeader("Cache-Control", "no-store");
    let id = ""; try { id = new URL(req.url || "/", "http://x").searchParams.get("id") || ""; } catch (e) {}
    if (!ID_RE.test(id)) return res.status(400).json({ state: "refused", detail: "Bad id" });
    try { const [code, out] = await statusOf(id); return res.status(code).json(out); } catch (e) { return res.status(502).json({ state: "error", detail: "Could not reach GitHub" }); }
  }
  if (req.method !== "POST" || !ok) return res.status(403).json({ state: "denied" });
  const bad = check(req.body);
  if (bad) return res.status(400).json({ state: "refused", detail: bad });
  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body, deleting = body.delete != null;
    const since = new Date(Date.now() - DAY_MS).toISOString().replace(/\.\d+Z$/, "Z");
    // every run of the last 24 hours counts, queued and in progress as well as finished (the list holds runs in every state). A run is a delete only when its name says so;
    // any other run, also one whose name is not set yet, counts as a generation. Every run that publishes the site counts toward the shared budget (free Vercel plan: 100 deployments a day).
    let n = 0, gens = 0, dels = 0;
    for (const wf of [WORKFLOW]) {      // since 24 Dec 2026 only retrospective runs still publish the site (pulls and leave saves go to the Blob store), so only they count toward the 100 deployments a day
      const cr = await gh("/actions/workflows/" + wf + "/runs?per_page=100&created=" + encodeURIComponent(">=" + since));
      if (!cr.ok) { if (wf === WORKFLOW) return res.status(502).json({ state: "error", detail: "Could not read the runs" }); continue; }      // never start a run without knowing how many ran
      const j = await cr.json(); const runs = j.workflow_runs || []; n += Math.max(j.total_count || 0, runs.length);
      if (wf === WORKFLOW) { dels = runs.filter(r => /delete/i.test(r.display_title || r.name || "")).length; gens = Math.max(j.total_count || 0, runs.length) - dels; }
    }
    if ((!deleting && gens >= LIMIT) || (deleting && dels >= DEL_LIMIT) || n >= SHARED_LIMIT) return res.status(429).json({ state: "limit", used: deleting ? dels : gens, limit: deleting ? DEL_LIMIT : LIMIT });
    const id = newId(), inputs = deleting ? { by: body.by, delete: body.delete, nonce: id } : { by: body.by, sprint: body.sprint, nonce: id };
    const r = await gh("/actions/workflows/" + WORKFLOW + "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main", inputs }) });
    return r.ok ? res.status(200).json({ state: "queued", at: Date.now(), id }) : res.status(502).json({ state: "error", detail: "GitHub answered " + r.status });
  } catch (e) {
    return res.status(502).json({ state: "error", detail: "Could not reach GitHub" });
  }
};
module.exports.check = check;
module.exports.phaseOf = phaseOf;
