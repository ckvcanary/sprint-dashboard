"use strict";
const test = require("node:test"), assert = require("node:assert/strict");
const P = require("../../api/_jb/providers.js");

const clock = (t0 = 1_800_000_000_000) => { let t = t0; const f = () => t; f.adv = ms => { t += ms; }; return f; };
const ok = (name, v = { intent: "x" }, headers) => ({ name, calls: 0, async call() { this.calls++; return { text: JSON.stringify(v), headers }; } });
const bad = (name, mk) => ({ name, calls: 0, async call() { this.calls++; throw mk(); } });
const slow = (name, ms) => ({ name, calls: 0, async call({ signal }) { this.calls++; return new Promise((res, rej) => { const t = setTimeout(() => res({ text: "{}" }), ms); signal.addEventListener("abort", () => { clearTimeout(t); rej(new Error("aborted")); }); }); } });
const http = (status, retryAfter) => () => Object.assign(new Error("http " + status), { status, retryAfter });
const prompt = { system: "s", user: "u" };
const run = (providers, store, now, validate, options) => P.ask({ providers, store, prompt, now, validate, options });

test("the first provider answers and the others are never called", async () => {
  const now = clock(), a = ok("groq"), b = ok("gemini"); const r = await run([a, b], P.memoryStore(now), now);
  assert.equal(r.ok, true); assert.equal(r.provider, "groq"); assert.equal(a.calls, 1); assert.equal(b.calls, 0);
});
test("a 429 moves to the next provider and groq is skipped until Retry-After has passed", async () => {
  const now = clock(), store = P.memoryStore(now), a = bad("groq", http(429, "30")), b = ok("gemini");
  let r = await run([a, b], store, now); assert.equal(r.provider, "gemini"); assert.equal(a.calls, 1);
  r = await run([a, b], store, now); assert.equal(a.calls, 1, "skipped while the wait lasts"); assert.deepEqual(r.tried[0], { name: "groq", skipped: "no_requests_left" });
  now.adv(31000); a.call = async () => ({ text: '{"intent":"x"}' }); r = await run([a, b], store, now); assert.equal(r.provider, "groq", "back after the wait");
});
test("x-ratelimit-remaining-requests of 0 in an answer makes the next calls skip that provider until the reset", async () => {
  const now = clock(), store = P.memoryStore(now), a = ok("groq", { intent: "x" }, { "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2m59.5s" }), b = ok("gemini");
  let r = await run([a, b], store, now); assert.equal(r.provider, "groq", "this answer still counts");
  r = await run([a, b], store, now); assert.equal(r.provider, "gemini"); assert.equal(a.calls, 1);
  now.adv(181000); r = await run([a, b], store, now); assert.equal(r.provider, "groq");
});
test("a timeout moves on within the time limit and aborts the slow call", async () => {
  const now = Date.now, store = P.memoryStore(now), a = slow("groq", 5000), b = ok("gemini"), t0 = Date.now();
  const r = await run([a, b], store, now, null, { timeoutMs: 80 }); assert.equal(r.provider, "gemini"); assert.ok(Date.now() - t0 < 1000); assert.equal(r.tried[0].failed, "timeout");
});
test("bad JSON and an invalid answer are failures, not answers", async () => {
  const now = clock(), store = P.memoryStore(now), a = { name: "groq", async call() { return { text: "not json" }; } }, b = ok("gemini", { nope: 1 }), c = ok("cloudflare", { intent: "x" });
  const r = await run([a, b, c], store, now, v => typeof v.intent === "string"); assert.equal(r.provider, "cloudflare"); assert.deepEqual(r.tried.map(x => x.failed), ["bad_json", "invalid"]);
});
test("three failures in a minute open the breaker for two minutes, then it closes", async () => {
  const now = clock(), store = P.memoryStore(now), a = bad("groq", http(500)), b = ok("gemini");
  for (let i = 0; i < 3; i++) { await run([a, b], store, now); now.adv(5000); }
  assert.equal(a.calls, 3); let r = await run([a, b], store, now); assert.equal(a.calls, 3, "breaker open: not called"); assert.equal(r.tried[0].skipped, "breaker");
  now.adv(121000); a.call = async () => ({ text: "{}" }); r = await run([a, b], store, now); assert.equal(r.provider, "groq");
});
test("failures spread over more than a minute never open the breaker", async () => {
  const now = clock(), store = P.memoryStore(now), a = bad("groq", http(500)), b = ok("gemini");
  for (let i = 0; i < 5; i++) { await run([a, b], store, now); now.adv(40000); }
  assert.equal(a.calls, 5);
});
test("the daily and the per-minute budgets skip a provider", async () => {
  const now = clock(), store = P.memoryStore(now), a = Object.assign(ok("groq"), { perDay: 2, perMinute: 5 }), b = ok("gemini");
  await run([a, b], store, now); await run([a, b], store, now); let r = await run([a, b], store, now);
  assert.equal(a.calls, 2); assert.equal(r.provider, "gemini"); assert.equal(r.tried[0].skipped, "day_budget");
  now.adv(86400000 + 1000); r = await run([a, b], store, now); assert.equal(r.provider, "groq", "a new day");
  const c = Object.assign(ok("groq"), { perMinute: 2 }); const s2 = P.memoryStore(now);
  await run([c, b], s2, now); await run([c, b], s2, now); r = await run([c, b], s2, now); assert.equal(r.tried[0].skipped, "minute_budget"); now.adv(61000); r = await run([c, b], s2, now); assert.equal(r.provider, "groq");
});
test("every provider down: ok false with the reasons, so the caller can use the fast path", async () => {
  const now = clock(), store = P.memoryStore(now), r = await run([bad("groq", http(500)), bad("gemini", http(429)), bad("cloudflare", http(503))], store, now);
  assert.equal(r.ok, false); assert.equal(r.reason, "all_down"); assert.equal(r.tried.length, 3);
});
test("a broken store never blocks an answer", async () => {
  const now = clock(), broken = { get: async () => { throw new Error("down"); }, set: async () => { throw new Error("down"); }, incr: async () => { throw new Error("down"); } };
  const r = await run([ok("groq")], broken, now); assert.equal(r.ok, true);
});
test("parseReset reads Groq's formats", () => {
  assert.equal(P.parseReset("2m59.56s"), 180); assert.equal(P.parseReset("45s"), 45); assert.equal(P.parseReset("1h2m"), 3720); assert.equal(P.parseReset("30"), 30); assert.equal(P.parseReset(undefined), 60); assert.equal(P.parseReset("garbage"), 60);
});
test("the chain is built only from what is configured, in the agreed order", () => {
  assert.deepEqual(P.chainFromEnv({ GROQ_API_KEY: "k", GEMINI_API_KEY: "k", CF_ACCOUNT_ID: "a", CF_API_TOKEN: "t" }).map(p => p.name), ["groq", "gemini", "cloudflare"]);
  assert.deepEqual(P.chainFromEnv({ GROQ_API_KEY: "k", CF_ACCOUNT_ID: "a", CF_API_TOKEN: "t" }).map(p => p.name), ["groq", "cloudflare"]);
  assert.deepEqual(P.chainFromEnv({}).map(p => p.name), []);
  assert.deepEqual(P.chainFromEnv({ GROQ_API_KEY: "k", JB_USE_GATEWAY: "1", VERCEL_OIDC_TOKEN: "t" }).map(p => p.name), ["groq", "gateway"]);
});
test("adapters send the key only in a header, never in the address, and read each wire format", async () => {
  const seen = [], mk = body => async (url, opt) => { seen.push({ url, opt }); return { ok: true, headers: { get: () => null }, json: async () => body }; };
  const g = P.groq({ key: "SECRET1", fetchImpl: mk({ choices: [{ message: { content: '{"a":1}' } }] }) }), m = P.gemini({ key: "SECRET2", fetchImpl: mk({ candidates: [{ content: { parts: [{ text: '{"a":2}' }] } }] }) }), c = P.cloudflare({ accountId: "ACC", token: "SECRET3", fetchImpl: mk({ result: { response: '{"a":3}' } }) });
  assert.equal((await g.call({ prompt, signal: undefined })).text, '{"a":1}'); assert.equal((await m.call({ prompt })).text, '{"a":2}'); assert.equal((await c.call({ prompt })).text, '{"a":3}');
  for (const s of seen) { assert.ok(!/SECRET/.test(s.url), "no key in the address: " + s.url); assert.ok(/SECRET/.test(JSON.stringify(s.opt.headers)), "the key is in a header"); }
});
test("a 5xx or 429 from an adapter carries its status and Retry-After", async () => {
  const f = async () => ({ ok: false, status: 429, headers: { get: n => n === "retry-after" ? "17" : null } });
  await assert.rejects(P.groq({ key: "k", fetchImpl: f }).call({ prompt }), e => e.status === 429 && e.retryAfter === "17");
});

// ---------- the Decisions router
const decisionFetch = (answers, status = 200) => async () => ({ ok: status === 200, status, headers: { get: () => null }, json: async () => ({ answers, usage: { total_output_tokens: 0 } }) });
const Q = { intent: { criteria: { person_numbers: "", sprint_status: "", help: "" } }, person: { criteria: { Sumit: "", Nikita: "", none: "" } } };
test("decide sends the key in a header, one call for several questions, and reads each answer", async () => {
  let seen; const f = async (u, o) => { seen = { u, o }; return decisionFetch({ intent: { type: "choice", choice: "person_numbers", probabilities: { person_numbers: 0.93 }, confidence: 0.93 }, person: { type: "choice", choice: "Sumit", probabilities: {}, confidence: 0.97 } })(); };
  const r = await P.decide({ key: "SECRETK", input: "How many hours has Sumit logged?", questions: Q, fetchImpl: f });
  assert.equal(r.answers.intent.choice, "person_numbers"); assert.equal(r.answers.person.choice, "Sumit"); assert.ok(!/SECRETK/.test(seen.u)); assert.equal(seen.o.headers["x-goog-api-key"], "SECRETK");
  const body = JSON.parse(seen.o.body); assert.equal(body.model, "gemini-decision-2"); assert.deepEqual(Object.keys(body.questions), ["intent", "person"]); assert.equal(body.questions.intent.type, "choice");
});
test("decide refuses an option we did not offer, a missing answer and a bad confidence", async () => {
  const mk = a => P.decide({ key: "k", input: "x", questions: Q, fetchImpl: decisionFetch(a) });
  await assert.rejects(mk({ intent: { type: "choice", choice: "invented", confidence: 0.9 }, person: { type: "choice", choice: "none", confidence: 0.9 } }), e => e.kind === "invalid");
  await assert.rejects(mk({ intent: { type: "choice", choice: "help", confidence: 0.9 } }), e => e.kind === "invalid");
  await assert.rejects(mk({ intent: { type: "choice", choice: "help", confidence: 1.5 }, person: { type: "choice", choice: "none", confidence: 0.9 } }), e => e.kind === "invalid");
});
test("decide turns a 429 into an error that carries the status, and a slow call into a timeout", async () => {
  await assert.rejects(P.decide({ key: "k", input: "x", questions: Q, fetchImpl: decisionFetch({}, 429) }), e => e.status === 429);
  const slowFetch = (u, o) => new Promise((res, rej) => { o.signal.addEventListener("abort", () => rej(Object.assign(new Error("a"), { name: "AbortError" }))); });
  await assert.rejects(P.decide({ key: "k", input: "x", questions: Q, fetchImpl: slowFetch, timeoutMs: 50 }), e => e.kind === "timeout");
});
test("pick acts only above the threshold and otherwise asks instead of guessing", () => {
  assert.deepEqual(P.pick({ choice: "help", confidence: 0.91 }), { choice: "help", sure: true });
  assert.deepEqual(P.pick({ choice: "help", confidence: 0.55 }), { choice: null, sure: false, best: "help" });
  assert.deepEqual(P.pick(undefined), { choice: null, sure: false, best: undefined });
  assert.equal(P.pick({ choice: "help", confidence: 0.6 }, 0.5).sure, true);
});
