// TEMPORARY key check (24 Dec 2026). Proves from inside Vercel that the chatbot keys work, without ever returning a key.
// It runs only with a one-time code whose SHA-256 is below (the code itself is never in the repo). Removed right after the check.
// Checks: Groq (model list, one tiny strict-JSON answer), Cloudflare Workers AI (token verify, one tiny answer), Upstash Redis (PING, SET/GET/DEL, read-only token refuses a write).
const crypto = require("crypto");
const CODE_SHA = "dd34bf8c6c98dcc597ee5b7ea939b4bfd9212490d977b0b25590506751ba6b9a";
const T = 12000;
const scrub = s => String(s || "").replace(/(gsk_|Bearer\s+)[A-Za-z0-9._-]+/g, "$1***").slice(0, 160);
async function call(url, opt) {
  const ac = new AbortController(); const t = setTimeout(() => ac.abort(), T); const t0 = Date.now();
  try {
    const r = await fetch(url, { ...opt, signal: ac.signal }); const txt = await r.text(); let j = null; try { j = JSON.parse(txt); } catch (e) {}
    return { status: r.status, ms: Date.now() - t0, j, txt, h: r.headers };
  } catch (e) { return { status: 0, ms: Date.now() - t0, err: scrub(e.message) }; } finally { clearTimeout(t); }
}
const has = k => Boolean(process.env[k] && String(process.env[k]).trim());

async function groq() {
  const k = process.env.GROQ_API_KEY; if (!k) return { present: false };
  const H = { Authorization: `Bearer ${k}`, "Content-Type": "application/json" };
  const m = await call("https://api.groq.com/openai/v1/models", { headers: H });
  const ids = (m.j && m.j.data || []).map(x => x.id);
  const want = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"];
  const schema = { type: "object", properties: { tool: { type: "string", enum: ["person_numbers", "info_box", "where_in_dashboard"] }, person: { type: "string", enum: ["Sumit", "Nikita", "Aditi", "none"] } }, required: ["tool", "person"], additionalProperties: false };
  const c = await call("https://api.groq.com/openai/v1/chat/completions", { method: "POST", headers: H, body: JSON.stringify({
    model: "openai/gpt-oss-20b", temperature: 0, max_completion_tokens: 300,
    messages: [{ role: "system", content: "Route the question to one tool. person_numbers = a person's hours. info_box = what a term means. where_in_dashboard = where a feature is." }, { role: "user", content: "how many hours are left for sumit" }],
    response_format: { type: "json_schema", json_schema: { name: "route", strict: true, schema } } }) });
  let out = null; try { out = JSON.parse(c.j.choices[0].message.content); } catch (e) {}
  const hh = c.h || new Map();
  return { present: true, models_http: m.status, models_ms: m.ms, wanted_models_listed: want.map(w => [w, ids.includes(w)]),
    chat_http: c.status, chat_ms: c.ms, routed: out, routed_right: Boolean(out && out.tool === "person_numbers" && out.person === "Sumit"),
    limits: { requests_per_day: hh.get && hh.get("x-ratelimit-limit-requests"), tokens_per_minute: hh.get && hh.get("x-ratelimit-limit-tokens") },
    error: c.status !== 200 ? scrub(c.j && c.j.error && c.j.error.message || c.txt || c.err) : undefined };
}
async function cloudflare() {
  const id = process.env.CF_ACCOUNT_ID, tok = process.env.CF_API_TOKEN; if (!id || !tok) return { present: { account: Boolean(id), token: Boolean(tok) } };
  const H = { Authorization: `Bearer ${tok}`, "Content-Type": "application/json" };
  const v = await call("https://api.cloudflare.com/client/v4/user/tokens/verify", { headers: H });
  const r = await call(`https://api.cloudflare.com/client/v4/accounts/${encodeURIComponent(id.trim())}/ai/run/@cf/meta/llama-3.1-8b-instruct`, { method: "POST", headers: H, body: JSON.stringify({ messages: [{ role: "user", content: "Reply with the single word OK." }], max_tokens: 8 }) });
  const text = r.j && r.j.result && r.j.result.response;
  return { present: true, verify_http: v.status, token_status: v.j && v.j.result && v.j.result.status, run_http: r.status, run_ms: r.ms, run_success: Boolean(r.j && r.j.success),
    answered: typeof text === "string" ? scrub(text) : null, error: r.status !== 200 ? scrub(JSON.stringify(r.j && r.j.errors || r.txt || r.err)) : undefined };
}
async function redis() {
  const url = process.env.KV_REST_API_URL, tok = process.env.KV_REST_API_TOKEN, ro = process.env.KV_REST_API_READ_ONLY_TOKEN;
  if (!url || !tok) return { present: { url: Boolean(url), token: Boolean(tok), read_only_token: Boolean(ro) } };
  const run = (cmd, t) => call(url, { method: "POST", headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json" }, body: JSON.stringify(cmd) });
  const key = "keycheck:" + crypto.randomBytes(4).toString("hex");
  const p = await run(["PING"], tok), s = await run(["SET", key, "ok", "EX", "60"], tok), g = await run(["GET", key], tok);
  const roW = ro ? await run(["SET", key + ":ro", "x", "EX", "60"], ro) : null, roR = ro ? await run(["GET", key], ro) : null;
  const d = await run(["DEL", key], tok);
  return { present: true, ping: p.j && p.j.result, ping_ms: p.ms, set_get_ok: Boolean(s.j && s.j.result === "OK" && g.j && g.j.result === "ok"), cleaned_up: Boolean(d.j && d.j.result === 1),
    read_only_can_read: Boolean(roR && roR.j && roR.j.result === "ok"), read_only_refuses_write: roW ? !(roW.j && roW.j.result === "OK") : null };
}
module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store"); res.setHeader("Content-Type", "application/json");
  let code = ""; try { code = new URL(req.url || "/", "http://x").searchParams.get("code") || ""; } catch (e) {}
  const ok = code && crypto.timingSafeEqual(Buffer.from(crypto.createHash("sha256").update(code).digest("hex")), Buffer.from(CODE_SHA));
  if (req.method !== "GET" || !ok) { res.statusCode = 404; return res.end("{}"); }
  const [g, c, r] = await Promise.all([groq(), cloudflare(), redis()]);
  res.statusCode = 200;
  res.end(JSON.stringify({ region: process.env.VERCEL_REGION || null, vars_present: ["GROQ_API_KEY", "CF_ACCOUNT_ID", "CF_API_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN", "KV_REST_API_READ_ONLY_TOKEN"].map(k => [k, has(k)]), groq: g, cloudflare: c, redis: r }, null, 1));
};
