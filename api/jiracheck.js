// TEMPORARY Jira key check (25 Dec 2026). Proves from inside Vercel that JIRA_BASE, JIRA_EMAIL and JIRA_TOKEN work, without returning any secret.
// Runs only with a one-time code whose SHA-256 is below (the code is never in the repo). Read-only Jira calls. Removed right after the check.
const crypto = require("crypto");
const CODE_SHA = "19fa00a72a22bd4b66d4ce42c21c5ffa32d244a32eacbed2af19c3102978b3a7";
async function call(url, headers) {
  const ac = new AbortController(); const t = setTimeout(() => ac.abort(), 12000); const t0 = Date.now();
  try { const r = await fetch(url, { headers, signal: ac.signal }); let j = null; try { j = await r.json(); } catch (e) {} return { status: r.status, ms: Date.now() - t0, j }; }
  catch (e) { return { status: 0, ms: Date.now() - t0, err: String(e.name || "error") }; } finally { clearTimeout(t); }
}
module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store"); res.setHeader("Content-Type", "application/json");
  let code = ""; try { code = new URL(req.url || "/", "http://x").searchParams.get("code") || ""; } catch (e) {}
  const ok = code && crypto.timingSafeEqual(Buffer.from(crypto.createHash("sha256").update(code).digest("hex")), Buffer.from(CODE_SHA));
  if (req.method !== "GET" || !ok) { res.statusCode = 404; return res.end("{}"); }
  const base = (process.env.JIRA_BASE || "").trim().replace(/\/+$/, ""), email = (process.env.JIRA_EMAIL || "").trim(), tok = (process.env.JIRA_TOKEN || "").trim();
  const out = { region: process.env.VERCEL_REGION || null, present: { JIRA_BASE: !!base, JIRA_EMAIL: !!email, JIRA_TOKEN: !!tok }, base_is_canary: base === "https://canaryai.atlassian.net", email_looks_right: /^[^@\s]+@canaryai\.com$/.test(email) };
  if (base && email && tok) {
    const H = { Authorization: "Basic " + Buffer.from(email + ":" + tok).toString("base64"), Accept: "application/json" };
    const me = await call(base + "/rest/api/3/myself", H);
    out.myself_http = me.status; out.myself_ms = me.ms; out.signed_in_as_matches_email = !!(me.j && me.j.emailAddress && me.j.emailAddress.toLowerCase() === email.toLowerCase());
    const q = await call(base + "/rest/api/3/search/jql?jql=" + encodeURIComponent("project = PROD AND sprint in openSprints()") + "&maxResults=1&fields=summary", H);
    out.search_http = q.status; out.search_ms = q.ms; out.search_returned_issues = !!(q.j && Array.isArray(q.j.issues) && q.j.issues.length > 0);
  }
  res.statusCode = 200; res.end(JSON.stringify(out, null, 1));
};
