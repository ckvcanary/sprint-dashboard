// JB model providers and the fallback chain (26 Dec 2026). A folder starting with an underscore is not a Vercel function, so this costs nothing against the 12-function limit.
// One call for every provider: ask({ providers, store, prompt, validate }) tries them in order and returns the first answer that passes `validate`.
// A provider is skipped while: its daily or per-minute budget is used, its last answer said no requests remain (read from the headers), or its circuit breaker is open
// (3 failures within 60 s open it for 120 s). Each call has a time limit. When every provider is out, the caller uses the no-model fast path. Nothing here writes to Blob.
"use strict";

const DAY = 86400000, MIN = 60000;
const DEFAULTS = { timeoutMs: 3000, failLimit: 3, failWindowMs: 60000, openMs: 120000 };

// ---------- the store: Upstash in production, memory in tests (same three calls)
function memoryStore(clock = Date.now) {
  const m = new Map();
  const live = k => { const v = m.get(k); if (v && v.exp && v.exp <= clock()) { m.delete(k); return null; } return v || null; };
  return {
    async get(k) { const v = live(k); return v ? v.val : null; },
    async set(k, val, ttlMs) { m.set(k, { val, exp: ttlMs ? clock() + ttlMs : 0 }); },
    async incr(k, ttlMs) { const v = live(k); const n = (v ? v.val : 0) + 1; m.set(k, { val: n, exp: v ? v.exp : (ttlMs ? clock() + ttlMs : 0) }); return n; },
  };
}
function upstashStore({ url, token, fetchImpl = fetch }) {
  const call = async cmd => { const r = await fetchImpl(url, { method: "POST", headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" }, body: JSON.stringify(cmd) }); if (!r.ok) throw new Error("store " + r.status); return (await r.json()).result; };
  return {
    async get(k) { const v = await call(["GET", k]); if (v == null) return null; try { return JSON.parse(v); } catch (e) { return v; } },
    async set(k, val, ttlMs) { await call(ttlMs ? ["SET", k, JSON.stringify(val), "PX", String(ttlMs)] : ["SET", k, JSON.stringify(val)]); },
    async incr(k, ttlMs) { const n = await call(["INCR", k]); if (n === 1 && ttlMs) await call(["PEXPIRE", k, String(ttlMs)]); return n; },
  };
}

const dayKey = now => new Date(now).toISOString().slice(0, 10), minKey = now => Math.floor(now / MIN);

function withTimeout(promise, ms, ac) {
  let t; const timer = new Promise((_, rej) => { t = setTimeout(() => { try { ac.abort(); } catch (e) {} rej(Object.assign(new Error("timeout"), { kind: "timeout" })); }, ms); });
  return Promise.race([promise, timer]).finally(() => clearTimeout(t));
}

// ---------- the chain
async function ask({ providers, store, prompt, validate, now = Date.now, options = {} }) {
  const o = Object.assign({}, DEFAULTS, options), tried = [];
  for (const p of providers) {
    const t = now(), st = { name: p.name };
    try {
      const cb = await store.get(`jb:cb:${p.name}`);
      if (cb && cb.openUntil > t) { tried.push({ ...st, skipped: "breaker" }); continue; }
      const rl = await store.get(`jb:rl:${p.name}`);
      if (rl && rl.until > t) { tried.push({ ...st, skipped: "no_requests_left" }); continue; }
      const used = (await store.get(`jb:q:${p.name}:${dayKey(t)}`)) || 0, perMin = (await store.get(`jb:m:${p.name}:${minKey(t)}`)) || 0;
      if (p.perDay && used >= p.perDay) { tried.push({ ...st, skipped: "day_budget" }); continue; }
      if (p.perMinute && perMin >= p.perMinute) { tried.push({ ...st, skipped: "minute_budget" }); continue; }
    } catch (e) { /* a store problem never blocks an answer: the call goes ahead */ }
    try { await store.incr(`jb:q:${p.name}:${dayKey(t)}`, DAY + MIN); await store.incr(`jb:m:${p.name}:${minKey(t)}`, 2 * MIN); } catch (e) {}
    const ac = new AbortController();
    try {
      const res = await withTimeout(p.call({ prompt, signal: ac.signal }), o.timeoutMs, ac);      // { text, headers? }
      if (res && res.headers) await noteHeaders(p, res.headers, store, now);
      let value; try { value = JSON.parse(res.text); } catch (e) { throw Object.assign(new Error("bad_json"), { kind: "bad_json" }); }
      if (validate && !validate(value)) throw Object.assign(new Error("invalid"), { kind: "invalid" });
      return { ok: true, provider: p.name, value, tried };
    } catch (e) {
      const kind = e && e.kind || (e && e.status === 429 ? "rate_limit" : e && e.status >= 500 ? "server" : "error");
      if (e && e.status === 429) { const wait = Math.max(1, Math.min(3600, +e.retryAfter || 60)); try { await store.set(`jb:rl:${p.name}`, { until: now() + wait * 1000 }, wait * 1000); } catch (x) {} }
      else await fail(p, store, now, o);
      tried.push({ ...st, failed: kind });
    }
  }
  return { ok: false, reason: "all_down", tried };
}

async function fail(p, store, now, o) {
  try {
    const k = `jb:cb:${p.name}`, cb = (await store.get(k)) || { fails: [], openUntil: 0 }, t = now();
    cb.fails = cb.fails.filter(x => t - x < o.failWindowMs).concat([t]);
    if (cb.fails.length >= o.failLimit) { cb.openUntil = t + o.openMs; cb.fails = []; }
    await store.set(k, cb, o.openMs + o.failWindowMs);
  } catch (e) {}
}
async function noteHeaders(p, h, store, now) {      // Groq and others report what is left in x-ratelimit-remaining-requests; 0 means: skip this provider until it resets
  try {
    const get = n => typeof h.get === "function" ? h.get(n) : h[n];
    const rem = get("x-ratelimit-remaining-requests"); if (rem == null || +rem > 0) return;
    const reset = get("x-ratelimit-reset-requests"), sec = parseReset(reset);
    await store.set(`jb:rl:${p.name}`, { until: now() + sec * 1000 }, sec * 1000);
  } catch (e) {}
}
function parseReset(v) {      // "2m59.56s", "1h2m", "45s", or a plain number of seconds
  if (v == null) return 60; if (!isNaN(+v)) return Math.max(1, Math.min(86400, +v));
  let s = 0; const m = String(v).match(/(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?/); if (m) s = (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + (+m[3] || 0);
  return Math.max(1, Math.min(86400, Math.ceil(s) || 60));
}

// ---------- adapters: same call, different wire formats. Keys come from the environment, never from the page.
function httpError(r) { const e = new Error("http " + r.status); e.status = r.status; e.retryAfter = r.headers.get && r.headers.get("retry-after"); return e; }
function groq({ key, model = "openai/gpt-oss-20b", fetchImpl = fetch, perDay = 90, perMinute = 20 }) {
  return { name: "groq", perDay, perMinute, async call({ prompt, signal }) {
    const r = await fetchImpl("https://api.groq.com/openai/v1/chat/completions", { method: "POST", signal, headers: { Authorization: "Bearer " + key, "Content-Type": "application/json" },
      body: JSON.stringify({ model, temperature: 0, response_format: { type: "json_object" }, messages: [{ role: "system", content: prompt.system }, { role: "user", content: prompt.user }] }) });
    if (!r.ok) throw httpError(r); const j = await r.json(); return { text: j.choices && j.choices[0] && j.choices[0].message.content, headers: r.headers }; } };
}
function gemini({ key, model = "gemini-2.5-flash-lite", fetchImpl = fetch, perDay = 0, perMinute = 10 }) {      // perDay stays 0 (unlimited here) until the real free-tier number is read in AI Studio
  return { name: "gemini", perDay, perMinute, async call({ prompt, signal }) {
    const r = await fetchImpl(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, { method: "POST", signal, headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
      body: JSON.stringify({ systemInstruction: { parts: [{ text: prompt.system }] }, contents: [{ role: "user", parts: [{ text: prompt.user }] }], generationConfig: { temperature: 0, responseMimeType: "application/json" } }) });
    if (!r.ok) throw httpError(r); const j = await r.json(); const c = j.candidates && j.candidates[0]; return { text: c && c.content && c.content.parts && c.content.parts.map(x => x.text).join(""), headers: r.headers }; } };
}
function cloudflare({ accountId, token, model = "@cf/meta/llama-3.1-8b-instruct", fetchImpl = fetch, perDay = 0, perMinute = 20 }) {
  return { name: "cloudflare", perDay, perMinute, async call({ prompt, signal }) {
    const r = await fetchImpl(`https://api.cloudflare.com/client/v4/accounts/${accountId}/ai/run/${model}`, { method: "POST", signal, headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
      body: JSON.stringify({ messages: [{ role: "system", content: prompt.system }, { role: "user", content: prompt.user }], response_format: { type: "json_object" } }) });
    if (!r.ok) throw httpError(r); const j = await r.json(); const res = j.result && j.result.response; return { text: typeof res === "string" ? res : JSON.stringify(res), headers: r.headers }; } };
}
function gateway({ key, model = "openai/gpt-oss-20b", fetchImpl = fetch, perDay = 0, perMinute = 20 }) {      // key: AI_GATEWAY_API_KEY, or the OIDC token Vercel gives a deployed function
  return { name: "gateway", perDay, perMinute, async call({ prompt, signal }) {
    const r = await fetchImpl("https://ai-gateway.vercel.sh/v1/chat/completions", { method: "POST", signal, headers: { Authorization: "Bearer " + key, "Content-Type": "application/json" },
      body: JSON.stringify({ model, temperature: 0, response_format: { type: "json_object" }, messages: [{ role: "system", content: prompt.system }, { role: "user", content: prompt.user }] }) });
    if (!r.ok) throw httpError(r); const j = await r.json(); return { text: j.choices && j.choices[0] && j.choices[0].message.content, headers: r.headers }; } };
}

// ---------- the Decisions API (Gemini Decision 2): a ROUTER, not a writer. It scores options we define; it never writes text. One call can hold several independent questions about the same input.
// questions: { intent: { criteria: { person_numbers: "...", sprint_status: "..." } }, person: { criteria: { Sumit: "", Nikita: "" } } }  ->  { intent: { choice, probabilities, confidence }, person: {...} }
async function decide({ key, model = "gemini-decision-2", input, questions, fetchImpl = fetch, timeoutMs = 3000, signal }) {
  const ac = new AbortController(), body = { model, input, questions: {} };
  for (const [k, q] of Object.entries(questions)) body.questions[k] = { type: "choice", criteria: q.criteria, ...(q.instructions ? { instructions: q.instructions } : {}) };
  const t = setTimeout(() => ac.abort(), timeoutMs);
  if (signal) signal.addEventListener("abort", () => ac.abort());
  try {
    const r = await fetchImpl("https://generativelanguage.googleapis.com/v1beta/decisions", { method: "POST", signal: ac.signal, headers: { "x-goog-api-key": key, "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw httpError(r);
    const j = await r.json(), out = {};
    for (const k of Object.keys(questions)) {
      const a = j.answers && j.answers[k];
      if (!a || a.type !== "choice" || typeof a.choice !== "string" || !Object.prototype.hasOwnProperty.call(questions[k].criteria, a.choice) || !(a.confidence >= 0 && a.confidence <= 1)) throw Object.assign(new Error("bad_decision"), { kind: "invalid" });
      out[k] = { choice: a.choice, confidence: a.confidence, probabilities: a.probabilities || {} };
    }
    return { answers: out, usage: j.usage || null, headers: r.headers };
  } catch (e) { if (e && e.name === "AbortError") throw Object.assign(new Error("timeout"), { kind: "timeout" }); throw e; }
  finally { clearTimeout(t); }
}
// "ask instead of guess": the router acts only when the top probability clears the threshold; otherwise the caller asks a short follow-up
function pick(answer, threshold = 0.8) { return answer && answer.confidence >= threshold ? { choice: answer.choice, sure: true } : { choice: null, sure: false, best: answer && answer.choice }; }
// the chain in order, built only from what is configured: a missing key means that provider is simply absent
function chainFromEnv(env, fetchImpl = fetch) {
  const out = [];
  if (env.GROQ_API_KEY) out.push(groq({ key: env.GROQ_API_KEY, fetchImpl }));
  if (env.GEMINI_API_KEY) out.push(gemini({ key: env.GEMINI_API_KEY, model: env.GEMINI_MODEL || undefined, fetchImpl, perDay: +env.GEMINI_PER_DAY || 0 }));
  if (env.CF_ACCOUNT_ID && env.CF_API_TOKEN) out.push(cloudflare({ accountId: env.CF_ACCOUNT_ID, token: env.CF_API_TOKEN, model: env.CF_MODEL || undefined, fetchImpl }));
  if (env.JB_USE_GATEWAY === "1" && (env.AI_GATEWAY_API_KEY || env.VERCEL_OIDC_TOKEN)) out.push(gateway({ key: env.AI_GATEWAY_API_KEY || env.VERCEL_OIDC_TOKEN, fetchImpl }));
  return out;
}

module.exports = { ask, decide, pick, memoryStore, upstashStore, groq, gemini, cloudflare, gateway, chainFromEnv, parseReset, DEFAULTS };
