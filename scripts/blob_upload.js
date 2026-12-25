// Puts the dashboard data into the private Vercel Blob store (24 Dec 2026). Run by GitHub Actions only, never from a laptop:
//   node scripts/blob_upload.js pull      after a Jira pull: one new bundle with every data file, then data/pointer.json names it (2 writes per pull)
//   node scripts/blob_upload.js leave     after a leave save: data/leave.json (1 write)
//   node scripts/blob_upload.js notes     after a Backlog reason save: data/backlog_notes.json (1 write)
// The token comes from the GitHub secret BLOB_READ_WRITE_TOKEN (the same store and token the Vercel functions use). It is never printed.
// The free Vercel plan allows 2,000 Blob writes a month: a pull costs 2 (bundle and pointer), a leave save 1. Old bundles are deleted (deletes are free); the last 3 are kept.
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const BUNDLED = ["map.json", "burndown.json", "meta.json", "runs.json", "backlog.json", "backlog_notes.json", "board_memory.json", "story_coverage.json", "tech_docs.json"];      // leave.json is written by the leave job on its own, so a pull never puts back an older leave file
const POINTER = "data/pointer.json", LEAVE = "data/leave.json", NOTES = "data/backlog_notes.json", KEEP = 3;

async function readJson(blob, p) {
  try {
    const r = await blob.get(p, { access: "private", useCache: false });
    if (!r || r.statusCode !== 200 || !r.stream) return null;
    const out = []; const rd = r.stream.getReader();
    for (;;) { const { done, value } = await rd.read(); if (done) break; out.push(Buffer.from(value)); }
    return JSON.parse(Buffer.concat(out).toString("utf8"));
  } catch (e) { return null; }
}

async function uploadPull({ dir, blob, runId, now, rand }) {
  const files = {};
  for (const n of BUNDLED) { const p = path.join(dir, n); if (fs.existsSync(p)) files[n] = JSON.parse(fs.readFileSync(p, "utf8")); }      // a damaged file stops the upload here (JSON.parse throws), before anything is written
  const meta = files["meta.json"];
  if (!meta || typeof meta.refreshedAt !== "string") throw new Error("meta.json is missing or has no refreshedAt");
  const runs = Array.isArray(files["runs.json"]) ? files["runs.json"] : [];
  const id = "data/bundle/" + String(meta.refreshedAt).replace(/[^0-9TZ]/g, "") + "-" + String(runId || "local").replace(/[^A-Za-z0-9]/g, "").slice(0, 20) + "-" + (rand || crypto.randomBytes(4).toString("hex")) + ".json";
  // the bundle upload and the read of the old pointer run side by side (24 Dec 2026: about 0.5 to 1 s saved); the pointer is still written only after the bundle is in the store
  const [, prev] = await Promise.all([
    blob.put(id, JSON.stringify({ files }), { access: "private", addRandomSuffix: false, allowOverwrite: false, contentType: "application/json", cacheControlMaxAge: 31536000 }),      // a bundle is never changed, so it may stay cached
    readJson(blob, POINTER),
  ]);
  if (prev && prev.meta && typeof prev.meta.refreshedAt === "string" && prev.meta.refreshedAt > meta.refreshedAt) {      // the pointer only moves forward (25 Dec 2026): a Vercel pull that started later already published, so this older pull stays out
    try { await blob.del([id]); } catch (e) {}
    return { bundle: null, superseded: prev.meta.refreshedAt, files: Object.keys(files).length };
  }
  const keep = [id].concat(((prev && prev.keep) || []).filter(k => k !== id)).slice(0, KEEP);
  const ptr = { v: 1, bundle: id, meta, runsAt: runs.length ? runs[runs.length - 1].at : null, keep, at: new Date(now || Date.now()).toISOString() };
  await blob.put(POINTER, JSON.stringify(ptr), { access: "private", addRandomSuffix: false, allowOverwrite: true, contentType: "application/json", cacheControlMaxAge: 60 });      // written last: a reader sees the new pull only once every file of it is there
  const drop = ((prev && prev.keep) || []).filter(k => !keep.includes(k) && /^data\/bundle\//.test(k));
  if (drop.length) { try { await blob.del(drop); } catch (e) { console.log("old bundles not deleted:", e.message); } }
  return { bundle: id, dropped: drop.length, files: Object.keys(files).length };
}

async function uploadLeave({ dir, blob }) {
  const text = fs.readFileSync(path.join(dir, "leave.json"), "utf8"); JSON.parse(text);
  await blob.put(LEAVE, text, { access: "private", addRandomSuffix: false, allowOverwrite: true, contentType: "application/json", cacheControlMaxAge: 60 });
  return { leave: true };
}

async function uploadNotes({ dir, blob }) {      // the Backlog reasons file on its own, so a saved reason shows at once without waiting for the next pull (1 write)
  const text = fs.readFileSync(path.join(dir, "backlog_notes.json"), "utf8"); JSON.parse(text);
  await blob.put(NOTES, text, { access: "private", addRandomSuffix: false, allowOverwrite: true, contentType: "application/json", cacheControlMaxAge: 60 });
  return { notes: true };
}

// node scripts/blob_upload.js fetch <dir>   writes the latest pull's files from the store into <dir> (25 Dec 2026): the archive job copies a Vercel pull into the repository with it,
// and the GitHub pull merges the store's pull log into data/runs.json before it starts, so a row written by a Vercel pull is never lost. Reads only, no write.
async function fetchLatest({ dir, blob }) {
  const ptr = await readJson(blob, POINTER);
  if (!ptr || !ptr.bundle) return { fetched: 0 };
  const b = await readJson(blob, ptr.bundle);
  if (!b || !b.files) return { fetched: 0 };
  fs.mkdirSync(dir, { recursive: true });
  let n = 0;
  for (const name of BUNDLED) if (Object.prototype.hasOwnProperty.call(b.files, name)) { fs.writeFileSync(path.join(dir, name), JSON.stringify(b.files[name])); n++; }
  return { fetched: n, bundle: ptr.bundle, refreshedAt: ptr.meta && ptr.meta.refreshedAt, src: ptr.src || "github" };
}

module.exports = { uploadPull, uploadLeave, uploadNotes, fetchLatest, BUNDLED };

if (require.main === module) {
  (async () => {
    if (!process.env.BLOB_READ_WRITE_TOKEN) { console.log("BLOB_READ_WRITE_TOKEN is not set: nothing uploaded"); process.exit(3); }
    const blob = require("@vercel/blob"), dir = path.join(__dirname, "..", "data"), mode = process.argv[2];
    const t0 = Date.now();
    const out = mode === "leave" ? await uploadLeave({ dir, blob }) : mode === "notes" ? await uploadNotes({ dir, blob }) : mode === "fetch" ? await fetchLatest({ dir: process.argv[3] || path.join(dir, "..", ".blob-latest"), blob }) : await uploadPull({ dir, blob, runId: process.env.GITHUB_RUN_ID });
    console.log("uploaded to Blob in", Date.now() - t0, "ms:", JSON.stringify(out));
  })().catch(e => { console.log("Blob upload failed:", e && e.message); process.exit(1); });
}
