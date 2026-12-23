// Retrospectives on Vercel: the team keeps sprint retrospective PDFs here, in a private Vercel Blob store, and everyone sees the same list.
//   GET    /api/retro?list=1                list the PDFs (newest first)
//   GET    /api/retro?file=<pathname>       open one PDF to view (add &download=1 to save it instead)
//   POST   /api/retro?sprint=S25&by=Aditi&name=Sprint25.pdf   add a file (the body is the PDF itself; a file over 3 MB is sent in parts: &id=<random>&part=1&of=2)
//   DELETE /api/retro?file=<pathname>&by=Aditi              delete one PDF
// The store token (BLOB_READ_WRITE_TOKEN) is a private Vercel setting; the page never sees it. Like the sign-in page this is a light gate for a small team:
// it checks the page address, the person, the file type and size, and stops after 60 uploads and deletes in 24 hours. Only the person who added a file can delete it. Every upload and delete is written to a small log file.
const blob = require("@vercel/blob");
const ORIGINS = ["https://ckvcanary.github.io", "https://sprint-dashboard-umber.vercel.app"];
const PEOPLE = ["Abhishek", "Aditi", "Chetan", "Nikita", "Nitin", "Rushikesh", "Sumit"];
const MAX_BYTES = 5000000, PART_MAX = 3500000, LIMIT = 60, DAY_MS = 86400000, TMP_MS = 3600000;     // a file is up to 5 MB; a Vercel function accepts a request body of up to 4.5 MB, so the page sends a bigger file in parts of 3 MB
const FILE_RE = /^retro\/S\d{1,3}\/\d{13}__[A-Za-z]+__[A-Za-z0-9._ -]{1,80}\.pdf$/;
const clean = n => String(n || "").replace(/\.pdf$/i, "").replace(/[^A-Za-z0-9._ -]+/g, "_").replace(/^[. _-]+|[. _-]+$/g, "").slice(0, 70) || "Retrospective";
const parse = b => { const m = /^retro\/(S\d+)\/(\d{13})__([A-Za-z]+)__(.+)\.pdf$/.exec(b.pathname); return m ? { id: b.pathname, sprint: m[1], by: m[3], name: m[4], at: new Date(b.uploadedAt || +m[2]).toISOString(), size: b.size } : null; };

async function listFiles() {
  const out = []; let cursor;
  do { const r = await blob.list({ prefix: "retro/", cursor, limit: 1000 }); out.push(...r.blobs.map(parse).filter(Boolean)); cursor = r.hasMore ? r.cursor : null; } while (cursor);
  return out.sort((a, b) => (a.at < b.at ? 1 : -1));
}
async function usedToday(now) {      // reads every page of the log (one page holds 1000 entries), so the daily limit keeps working as the log grows
  let n = 0, cursor;
  do { const r = await blob.list({ prefix: "retrolog/", limit: 1000, cursor }); n += r.blobs.filter(b => now - new Date(b.uploadedAt).getTime() < DAY_MS).length; cursor = r.hasMore ? r.cursor : null; } while (cursor);
  return n;
}
const logAction = (action, by, what, now) => blob.put("retrolog/" + now + "__" + action + "__" + by + "__" + String(what).replace(/[^A-Za-z0-9._-]+/g, "_").slice(0, 90) + ".txt", action + " " + what + " by " + by + " at " + new Date(now).toISOString(), { access: "private", contentType: "text/plain", allowOverwrite: true });
async function bodyOf(req) {
  if (Buffer.isBuffer(req.body)) return req.body;
  const parts = []; let n = 0;
  for await (const c of req) { n += c.length; if (n > PART_MAX + 1000) return null; parts.push(c); }
  return Buffer.concat(parts);
}
async function readAll(stream) { const out = []; const rd = stream.getReader(); for (;;) { const { done, value } = await rd.read(); if (done) break; out.push(Buffer.from(value)); } return Buffer.concat(out); }
async function sweepTmp(now) {      // parts of an upload that was never finished are removed after an hour
  const r = await blob.list({ prefix: "retro-tmp/", limit: 1000 }); const old = r.blobs.filter(b => now - new Date(b.uploadedAt).getTime() > TMP_MS).map(b => b.pathname);
  if (old.length) await blob.del(old); return r.blobs.length - old.length;
}
function query(req) { try { return Object.fromEntries(new URL(req.url, "http://x").searchParams); } catch (e) { return {}; } }
// A read needs the page's own address: the Origin header, or the browser's Sec-Fetch-Site same-origin / same-site (the PDF viewer frame sends no Origin).
// The Referer header and Sec-Fetch-Site none (a typed address) are not accepted any more (23 Dec 2026).
const sameSite = req => { const sf = req.headers["sec-fetch-site"]; return sf === "same-origin" || sf === "same-site"; };

module.exports = async (req, res) => {
  const o = req.headers.origin, ok = ORIGINS.includes(o);
  res.setHeader("Access-Control-Allow-Origin", ok ? o : ORIGINS[0]);
  res.setHeader("Vary", "Origin");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.status(204).end();
  const q = query(req), now = Date.now();
  try {
    if (req.method === "GET") {
      if (!(ok || sameSite(req))) return res.status(403).json({ state: "denied" });
      if (q.file) {
        if (!FILE_RE.test(q.file)) return res.status(400).json({ state: "refused", detail: "Bad file" });
        const r = await blob.get(q.file, { access: "private", useCache: false });
        if (!r || r.statusCode !== 200) return res.status(404).json({ state: "missing" });
        const name = q.file.split("__").slice(2).join("__");
        res.setHeader("Content-Type", "application/pdf"); res.setHeader("Content-Disposition", (q.download === "1" ? "attachment" : "inline") + '; filename="' + name.replace(/"/g, "") + '"');      // inline: the dashboard shows it in its viewer; download=1: it is saved to the computer
        res.setHeader("Content-Security-Policy", "frame-ancestors 'self' " + ORIGINS.join(" "));      // only the dashboard may show it inside a page
        res.setHeader("Cache-Control", "private, max-age=60"); res.setHeader("X-Content-Type-Options", "nosniff");
        res.status(200);
        const reader = r.stream.getReader();
        for (;;) { const { done, value } = await reader.read(); if (done) break; res.write(Buffer.from(value)); }
        return res.end();
      }
      res.setHeader("Cache-Control", "no-store");
      return res.status(200).json({ files: await listFiles(), maxBytes: MAX_BYTES, people: PEOPLE });
    }
    if (!ok) return res.status(403).json({ state: "denied" });
    if (!PEOPLE.includes(q.by)) return res.status(400).json({ state: "refused", detail: "Choose your name" });
    if (await usedToday(now) >= LIMIT) return res.status(429).json({ state: "limit", limit: LIMIT });
    if (req.method === "POST") {
      if (!/^S\d{1,3}$/.test(q.sprint || "")) return res.status(400).json({ state: "refused", detail: "Choose a sprint" });
      let buf = await bodyOf(req);
      if (!buf) return res.status(413).json({ state: "refused", detail: "The file is larger than 5 MB" });
      if (!buf.length) return res.status(400).json({ state: "refused", detail: "The file is empty" });
      if (q.part == null && q.of == null && buf.length > PART_MAX) return res.status(413).json({ state: "refused", detail: "The file is larger than 5 MB" });      // the page sends anything over 3 MB in parts
      if (q.part != null || q.of != null) {            // a file sent in parts: each part is kept for a short while, the last part puts them together
        const part = +q.part, of = +q.of, id = q.id || "";
        if (!(Number.isInteger(part) && Number.isInteger(of) && of >= 2 && of <= 4 && part >= 1 && part <= of) || !/^[a-z0-9]{8,24}$/.test(id)) return res.status(400).json({ state: "refused", detail: "Bad upload" });
        if (buf.length > PART_MAX) return res.status(413).json({ state: "refused", detail: "The file is larger than 5 MB" });
        if (await sweepTmp(now) > 20) return res.status(429).json({ state: "limit", reason: "parts", limit: LIMIT });
        await blob.put("retro-tmp/" + id + "/" + part, buf, { access: "private", contentType: "application/octet-stream", allowOverwrite: true });
        if (part < of) return res.status(200).json({ state: "part", part });
        const got = [];
        for (let i = 1; i <= of; i++) { const r = await blob.get("retro-tmp/" + id + "/" + i, { access: "private", useCache: false }); if (!r || r.statusCode !== 200) return res.status(400).json({ state: "refused", detail: "A part of the file is missing. Try again." }); got.push(await readAll(r.stream)); }
        buf = Buffer.concat(got); await blob.del(Array.from({ length: of }, (_, i) => "retro-tmp/" + id + "/" + (i + 1)));
      }
      if (buf.length > MAX_BYTES) return res.status(413).json({ state: "refused", detail: "The file is larger than 5 MB" });
      if (buf.slice(0, 5).toString("latin1") !== "%PDF-") return res.status(400).json({ state: "refused", detail: "Only PDF files can be added" });
      const path = "retro/" + q.sprint + "/" + now + "__" + q.by + "__" + clean(q.name) + ".pdf";
      const r = await blob.put(path, buf, { access: "private", contentType: "application/pdf", allowOverwrite: false });
      await logAction("upload", q.by, path, now);      // logged after the file is saved, so the log never records an upload that failed
      return res.status(200).json({ state: "saved", file: parse({ pathname: r.pathname, size: buf.length, uploadedAt: now }) });
    }
    if (req.method === "DELETE") {
      if (!FILE_RE.test(q.file || "")) return res.status(400).json({ state: "refused", detail: "Bad file" });
      const owner = q.file.split("__")[1];      // the person who added the file is part of its name: retro/S25/<time>__<name>__<file>.pdf
      if (owner !== q.by) return res.status(403).json({ state: "refused", detail: "Only " + owner + " can delete this file" });
      await blob.del(q.file);
      await logAction("delete", q.by, q.file, now);      // logged after the delete worked, so the log never records a delete that failed
      return res.status(200).json({ state: "deleted" });
    }
    return res.status(405).json({ state: "denied" });
  } catch (e) {
    console.error("retro:", e && e.stack || e);      // the detail stays in the Vercel log; the caller gets a fixed message
    return res.status(500).json({ state: "error", detail: "Something went wrong. Try again." });
  }
};
