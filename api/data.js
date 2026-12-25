// Data relay on Vercel (24 Dec 2026). The dashboard reads its data through this function instead of the copies inside the site, so a Jira pull no longer needs a new site build.
//   GET /api/data?f=meta.json            the latest pull stamp (small; the page checks it every 3 s while its own refresh runs)
//   GET /api/data?f=bundle               every data file of the latest pull in one answer (the page reads this once per new pull)
//   GET /api/data?f=<name>.json          one data file of the latest pull (only the names below)
//   GET /api/data?f=bundle&b=<bundle>    one exact bundle (the _bundle that meta.json names). A bundle never changes once written, so this answer is cached by
//                                        Vercel's CDN for a year: after the first reader, everyone else gets it from the edge without running this function (24 Dec 2026).
//                                        The same data is public in the GitHub repository (data/*.json), so a cached copy exposes nothing new.
//   add &fresh=1 to read straight from the store (no cached copy): used only while a refresh the page started is running
// GitHub Actions writes the files to the private Vercel Blob store "retrospectives" (prefix data/) right after each pull:
//   data/bundle/<id>.json  one bundle per pull (never changed afterwards), data/pointer.json  which bundle is the latest, with its meta.json, data/leave.json  leave (written by the leave job)
// The store token (BLOB_READ_WRITE_TOKEN) is a private Vercel setting; the page never sees it. When the store has nothing, or fails, this answers 404 or 502 and the page reads
// the copy inside the site (data/<name>), so a local preview and the GitHub Pages copy keep working.
const blob = require("@vercel/blob");
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const FILES = ["map.json", "burndown.json", "meta.json", "runs.json", "leave.json", "backlog.json", "backlog_notes.json", "board_memory.json", "story_coverage.json", "tech_docs.json", "bundle"];
const POINTER = "data/pointer.json", LEAVE = "data/leave.json", NOTES = "data/backlog_notes.json", BUNDLE_RE = /^data\/bundle\/[A-Za-z0-9_-]{6,80}\.json$/;
const MAX_BYTES = 4000000, TIMEOUT_MS = 8000;      // a Vercel function answers at most 4.5 MB; a slow store is given up after 8 s (the page then reads the site's copy)
const sameSite = req => { const sf = req.headers["sec-fetch-site"]; return sf === "same-origin" || sf === "same-site"; };
const query = req => { try { return Object.fromEntries(new URL(req.url || "/", "http://x").searchParams); } catch (e) { return {}; } };
const late = (p, ms) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(Object.assign(new Error("slow"), { slow: true })), ms))]);
const bundles = new Map();      // a bundle never changes once written, so a warm function keeps the last two

async function readJson(path, useCache) {
  const r = await late(blob.get(path, { access: "private", useCache }), TIMEOUT_MS);
  if (!r || r.statusCode !== 200 || !r.stream) return null;
  const parts = []; let n = 0; const rd = r.stream.getReader();
  for (;;) { const { done, value } = await late(rd.read(), TIMEOUT_MS); if (done) break; n += value.length; if (n > MAX_BYTES * 3) throw Object.assign(new Error("too large"), { big: true }); parts.push(Buffer.from(value)); }
  return JSON.parse(Buffer.concat(parts).toString("utf8"));
}
async function bundleOf(path) {
  if (!BUNDLE_RE.test(String(path || ""))) return null;
  if (bundles.has(path)) return bundles.get(path);
  const b = await readJson(path, true);
  if (b && b.files) { bundles.set(path, b); while (bundles.size > 2) bundles.delete(bundles.keys().next().value); }
  return b;
}
function send(res, code, obj) {
  const text = JSON.stringify(obj);
  if (Buffer.byteLength(text) > MAX_BYTES) { res.status(413); return res.json({ state: "too large" }); }
  res.status(code); res.setHeader("Content-Type", "application/json; charset=utf-8"); return res.end(text);
}

module.exports = async (req, res) => {
  const o = req.headers.origin, ok = ORIGINS.includes(o);
  res.setHeader("Access-Control-Allow-Origin", ok ? o : ORIGINS[0]);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "GET") return res.status(405).json({ state: "denied" });
  if (!(ok || sameSite(req))) return res.status(403).json({ state: "denied" });      // the page itself (same site), like the other relays; a typed address or another site is refused
  const q = query(req), f = q.f, fresh = q.fresh === "1";
  if (typeof f !== "string" || !FILES.includes(f)) return res.status(400).json({ state: "refused", detail: "Unknown file" });
  res.setHeader("X-Data-Source", "blob");
  try {
    if (f === "backlog_notes.json") { const nt = await readJson(NOTES, !fresh); if (nt) return send(res, 200, nt); }      // a saved reason is read from its own file; with none saved, the copy inside the latest pull answers below
    if (f === "leave.json") { const lv = await readJson(LEAVE, !fresh); return lv ? send(res, 200, lv) : res.status(404).json({ state: "missing" }); }
    if (f === "bundle" && q.b != null) {      // an exact bundle: no pointer read, and cached at the edge for good
      if (!BUNDLE_RE.test(String(q.b))) return res.status(400).json({ state: "refused", detail: "Bad bundle" });
      const b = await bundleOf(q.b);
      if (!b) return res.status(404).json({ state: "missing" });
      res.setHeader("Cache-Control", "public, max-age=31536000, immutable"); res.setHeader("CDN-Cache-Control", "public, s-maxage=31536000, immutable");
      return send(res, 200, { bundle: q.b, files: b.files });
    }
    const ptr = await readJson(POINTER, !fresh);
    if (!ptr || !ptr.meta || !ptr.bundle) return res.status(404).json({ state: "missing" });
    if (f === "meta.json") return send(res, 200, Object.assign({}, ptr.meta, { _bundle: ptr.bundle, _runsAt: ptr.runsAt || null, _src: "blob" }));
    const b = await bundleOf(ptr.bundle);
    if (!b) return res.status(404).json({ state: "missing" });
    if (f === "bundle") return send(res, 200, { bundle: ptr.bundle, meta: ptr.meta, files: b.files });
    return Object.prototype.hasOwnProperty.call(b.files, f) ? send(res, 200, b.files[f]) : res.status(404).json({ state: "missing" });
  } catch (e) {
    console.error("data:", e && e.message);      // the detail stays in the Vercel log
    return res.status(e && e.slow ? 504 : e && e.big ? 413 : 502).json({ state: "error" });
  }
};
module.exports.FILES = FILES;
