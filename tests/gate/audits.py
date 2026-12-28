"""Rule audits of the unified gate. Each audit is data (id, bug class, JS or Python check, minimum elements it must select) plus a seeded defect.
 - an audit returns (n, bad): n = elements it examined, bad = what is wrong
 - VACUITY GUARD: an audit that examined fewer than `min_total` elements across a whole run FAILS (it proved nothing)
 - SELF-CHECK: each audit runs on a tiny synthetic page that is correct (must be green, n >= 1) and on one with the defect planted (must be red)
Python 3.9 only."""
import json

COMMON = """const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
const root = () => document.querySelector('section[id^=v-]:not([hidden])') || document.body;
const name = e => ((e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\\s+/).join('.') : '') || e.tagName).slice(0, 40);"""

JS = {}
JS["role_height"] = COMMON + """
const seen = new Set(), bad = []; let n = 0;
const isCtl = e => e.matches('button,select,input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=range])') && !e.matches('.ibtn,.tab,.tl,[data-nosize]') && !e.closest('.tabs,#tabs,svg,.cal,.tmwrap');
document.querySelectorAll('main *, section[id^=v-] *').forEach(p => { if (seen.has(p) || !vis(p)) return; seen.add(p);
  const kids = [...p.children].filter(c => vis(c) && isCtl(c) && c.getBoundingClientRect().height < 60 && !c.matches('[data-s],[data-k],[data-covi],.card,.mmc,.mbtn'));
  if (kids.length < 2) return; n++;
  const hs = kids.map(c => Math.round(c.getBoundingClientRect().height));
  if (Math.max(...hs) - Math.min(...hs) > 2) bad.push(name(p) + ' :: ' + kids.map((c, i) => (c.innerText || c.value || c.tagName).trim().slice(0, 14) + '=' + hs[i]).join(', ')); });
return { n, bad: bad.slice(0, 6) };"""

JS["repeated_label"] = COMMON + """
const bad = []; let n = 0;
document.querySelectorAll('section[id^=v-]:not([hidden]) .mp, #gtip').forEach(card => { if (!vis(card)) return; n++;
  const c = {}, w = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const nd = w.currentNode, t = nd.textContent.replace(/\\s+/g, ' ').trim(); if (t.length < 5 || /^[\\d.,:%+\\-() hdpts/]+$/i.test(t)) continue;
    const pe = nd.parentElement; if (!pe || pe.closest('[hidden]') || pe.getBoundingClientRect().width === 0) continue; c[t] = (c[t] || 0) + 1; }
  Object.entries(c).forEach(([t, k]) => { if (k >= 3) bad.push(name(card) + ' :: "' + t.slice(0, 36) + '" x' + k); }); });
return { n, bad: bad.slice(0, 6) };"""

JS["clipped_by_ancestor"] = COMMON + """
const bad = []; let n = 0;
document.querySelectorAll('section[id^=v-]:not([hidden]) *').forEach(e => { if (e.closest('svg,[hidden],#gtip')) return; const cs = getComputedStyle(e);
  if (!['hidden', 'clip'].includes(cs.overflowX) && !['hidden', 'clip'].includes(cs.overflowY)) return;
  const r = e.getBoundingClientRect(); if (r.width === 0) return; n++;
  [...e.children].forEach(c => { if (c.closest('[hidden]') || (e.matches('details:not([open])') && c.tagName !== 'SUMMARY')) return; const cr = c.getBoundingClientRect(); if (cr.width === 0 || cr.height === 0) return;
    const pos = getComputedStyle(c).position; if (pos === 'absolute' || pos === 'fixed') return;
    const x = Math.max(r.left - cr.left, cr.right - r.right), y = Math.max(r.top - cr.top, cr.bottom - r.bottom);
    if ((x > 2 || y > 2) && Math.max(x, y) < 300) bad.push(name(e) + ' cuts ' + name(c) + ' by ' + Math.round(Math.max(x, y)) + 'px'); }); });
return { n, bad: [...new Set(bad)].slice(0, 6) };"""

JS["tap_target_44"] = COMMON + """
const bad = []; let n = 0; if (innerWidth > 720) return { n: -1, bad: [] };
document.querySelectorAll('button, a[href], select, input:not([type=hidden]):not([type=checkbox]):not([type=radio]), [role=button], [role=tab]').forEach(e => {
  if (!vis(e) || e.closest('svg,[inert]') || e.disabled) return; if (e.matches('a') && e.closest('p, li, td') && e.parentElement.childNodes.length > 1) return;
  const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return; n++;
  const a = getComputedStyle(e, '::after'), aw = parseFloat(a.width) || 0, ah = parseFloat(a.height) || 0;
  const okSize = (r.width >= 43 && r.height >= 43) || (aw >= 44 && ah >= 44 && a.content !== 'none');
  if (!okSize) bad.push(name(e) + ' ' + (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 14) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); });
return { n, bad: bad.slice(0, 8) };"""

JS["text_11px_phone"] = COMMON + """
const bad = []; let n = 0; if (innerWidth > 720) return { n: -1, bad: [] };
const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
while (w.nextNode()) { const t = w.currentNode.textContent.trim(); if (!t) continue; const p = w.currentNode.parentElement; if (!p || p.closest('script,style,[hidden],#gtipA') || !vis(p.closest('svg') ? p.closest('svg') : p)) continue;
  let fs = parseFloat(getComputedStyle(p).fontSize); if (p.closest('svg') && p.getScreenCTM) { const m = p.getScreenCTM(); if (m) fs = fs * Math.hypot(m.a, m.b); }      /* the scale of the text, not the width of its rotated box */
  if (fs < 0.5) continue; n++; if (fs < 10.95) bad.push(name(p) + ' ' + fs.toFixed(1) + 'px "' + t.slice(0, 18) + '"'); }
return { n, bad: [...new Set(bad)].slice(0, 8) };"""

JS["no_horizontal_scroll"] = COMMON + """
const d = document.documentElement, bad = [], over = d.scrollWidth - d.clientWidth;
if (over > 1) { const out = []; document.querySelectorAll('body *').forEach(e => { if (e.closest('[hidden],svg,#gtip,#stack,.tabs,.tmwrap')) return; const r = e.getBoundingClientRect();
  if (r.width > 0 && r.height > 0 && r.right > d.clientWidth + 1 && getComputedStyle(e).position !== 'fixed') out.push(name(e) + ' ..' + Math.round(r.right)); });
  bad.push('page scrolls sideways by ' + over + 'px; wide: ' + out.slice(0, 3).join(' | ')); }
return { n: 1, bad };"""

JS["one_colour_per_level"] = COMMON + """
const probe = v => { const i = document.createElement('i'); i.style.color = 'var(' + v + ')'; document.body.appendChild(i); const c = getComputedStyle(i).color; i.remove(); return c; };
const L = ['epic', 'story', 'task'], pal = {}; L.forEach(l => pal[l] = { bg: probe('--' + l), ink: probe('--' + l + 'Ink'), line: probe('--' + l + 'Line') });
const bad = []; let n = 0;
document.querySelectorAll('section[id^=v-]:not([hidden]) .epic, section[id^=v-]:not([hidden]) .story, section[id^=v-]:not([hidden]) .task').forEach(e => {
  if (!vis(e) || e.closest('svg')) return; const own = L.filter(l => e.classList.contains(l)); if (own.length !== 1) return; n++;
  const cs = getComputedStyle(e), used = [cs.color, cs.backgroundColor, cs.borderTopColor];
  L.filter(l => l !== own[0]).forEach(o => { Object.entries(pal[o]).forEach(([k, c]) => { if (used.includes(c) && !Object.values(pal[own[0]]).some(x => used.includes(x) && x === c)) bad.push(name(e) + ' is a ' + own[0] + ' but wears the ' + o + ' ' + k + ' colour'); }); }); });
return { n, bad: [...new Set(bad)].slice(0, 6) };"""

JS["info_statuses_exist"] = """
if (typeof jiraPop !== 'function' || typeof D === 'undefined') return { n: 0, bad: [] };
const bad = []; let n = 0; const old = typeof jiraTab !== 'undefined' ? jiraTab : 'open';
try { jiraTab = 'open'; } catch (e) {}
const doc = new DOMParser().parseFromString(jiraPop(), 'text/html'), f = a => new Set(a.map(x => x.s).filter(Boolean));
const tk = D.stories.flatMap(s => s.tasks), noTask = D.stories.filter(s => !s.tasks.length);
const used = { epic: f(D.epics), story: f(D.stories), task: f(tk.concat(noTask)), bug: f(tk.filter(t => t.ty === 'Bug sub-task')) };
doc.querySelectorAll('.ttg').forEach(g => { const lab = (g.querySelector('.ttgl') || {}).textContent || ''; const key = /^Epic/i.test(lab) ? 'epic' : /^User story/i.test(lab) ? 'story' : /^Bug/i.test(lab) ? 'bug' : 'task';
  g.querySelectorAll('.tchip').forEach(c => { n++; if (!used[key].has(c.textContent.trim())) bad.push('"' + c.textContent.trim() + '" is listed as open for ' + lab.trim().slice(0, 24) + ' but no such ticket has it'); }); });
try { jiraTab = old; } catch (e) {}
return { n, bad: bad.slice(0, 6) };"""

JS["one_loading_sign"] = COMMON + """
const sel = '.bootspin, .rtspin, .btn.spin svg, #rfprog:not([hidden]) .spark, [aria-busy=true], [role=progressbar], progress';
const on = [...document.querySelectorAll(sel)].filter(e => vis(e));
const groups = new Set(on.map(e => e.closest('#rfprog, #bootload, .btn, [aria-busy=true], [role=progressbar]') || e));
return { n: 1, bad: groups.size > 1 ? ['loading signs visible together: ' + [...groups].map(name).join(' + ')] : [] };"""

JS["font_scale"] = COMMON + """
/* 26 Dec 2026: the funnel's new `.fit{font-size:20px;font-weight:700}` collided with the existing `table.fit` class and made every table cell on six pages 20 px bold. Cells and list rows have a ceiling. */
const bad = [], sizes = new Set(); let n = 0;
document.querySelectorAll('section[id^=v-]:not([hidden]) :is(td, li, [role=row]) *, section[id^=v-]:not([hidden]) td').forEach(e => {
  if (e.closest('svg,[hidden],#gtip,th,thead,h1,h2,h3,h4,.kpi,.big,.mtl')      /* the four number tiles of the math panel are hero numbers by design */ || !vis(e)) return;
  const own = [...e.childNodes].some(c => c.nodeType === 3 && c.textContent.trim()); if (!own) return;
  const cs = getComputedStyle(e), fs = parseFloat(cs.fontSize), fw = parseInt(cs.fontWeight, 10); n++; sizes.add(fs);
  if (fs > 16.01 || fw > 700) bad.push(name(e) + ' ' + fs + 'px/' + fw + ' "' + e.textContent.trim().slice(0, 16) + '"'); });
if (sizes.size > 9) bad.push('cells and rows use ' + sizes.size + ' different sizes: ' + [...sizes].sort((a, b) => a - b).join(', '));
return { n, bad: [...new Set(bad)].slice(0, 6) };"""

JS["corner_clip"] = COMMON + """
/* 26 Dec 2026: a child that paints (background or border) right in the rounded corner of its parent must be rounded as much as the parent, or the parent must clip it. */
const bad = []; let n = 0; const px = v => parseFloat(v) || 0;
const rad = (cs, k) => { const v = cs[k].split(' ').map(px); return [v[0] || 0, (v[1] === undefined ? v[0] : v[1]) || 0]; };
const inside = (e, cs, r, x, y) => { const R = { tl: rad(cs, 'borderTopLeftRadius'), tr: rad(cs, 'borderTopRightRadius'), br: rad(cs, 'borderBottomRightRadius'), bl: rad(cs, 'borderBottomLeftRadius') };
  if (x < r.left || x > r.right || y < r.top || y > r.bottom) return false;
  const t = (rx, ry, cx, cy) => { if (rx <= 0 || ry <= 0) return true; const dx = (x - cx) / rx, dy = (y - cy) / ry; return dx * dx + dy * dy <= 1; };
  if (x < r.left + R.tl[0] && y < r.top + R.tl[1]) return t(R.tl[0], R.tl[1], r.left + R.tl[0], r.top + R.tl[1]);
  if (x > r.right - R.tr[0] && y < r.top + R.tr[1]) return t(R.tr[0], R.tr[1], r.right - R.tr[0], r.top + R.tr[1]);
  if (x > r.right - R.br[0] && y > r.bottom - R.br[1]) return t(R.br[0], R.br[1], r.right - R.br[0], r.bottom - R.br[1]);
  if (x < r.left + R.bl[0] && y > r.bottom - R.bl[1]) return t(R.bl[0], R.bl[1], r.left + R.bl[0], r.bottom - R.bl[1]);
  return true; };
const paints = cs => { const m = cs.backgroundColor.match(/[\\d.]+/g) || []; const a = m.length > 3 ? +m[3] : 1; return a > 0.02 || px(cs.borderTopWidth) > 0 || px(cs.borderLeftWidth) > 0 || px(cs.borderBottomWidth) > 0 || px(cs.borderRightWidth) > 0; };
const rr = e => { const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height }; };
document.querySelectorAll('section[id^=v-]:not([hidden]) *, #gtip, .drawer, .cvpop, .ddpop').forEach(P => {
  if (P.closest('svg,[hidden]') || !vis(P)) return; const cs = getComputedStyle(P); const radii = ['borderTopLeftRadius', 'borderTopRightRadius', 'borderBottomRightRadius', 'borderBottomLeftRadius'].map(k => rad(cs, k)[0]);
  if (Math.max(...radii) < 3) return; const r = rr(P); if (r.width < 24 || r.height < 24) return;
  if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible' || cs.clipPath !== 'none' || cs.contain.includes('paint')) { n++; return; }
  n++; const pts = [[r.left, r.top, 1, 1, radii[0]], [r.right, r.top, -1, 1, radii[1]], [r.right, r.bottom, -1, -1, radii[2]], [r.left, r.bottom, 1, -1, radii[3]]];
  const all = [...P.querySelectorAll('*')].slice(0, 1500);
  pts.forEach(([cx, cy, sx, sy, rc]) => { if (rc < 3) return; const d = rc * (1 - Math.SQRT1_2) * 0.5 + 0.2; const x = cx + sx * d, y = cy + sy * d;
    const kids = all.filter(D => { const q = D.getBoundingClientRect(); return q.width > 2 && q.height > 2 && x >= q.left && x <= q.right && y >= q.top && y <= q.bottom && !D.closest('svg') && vis(D); });
    kids.forEach(D => { const dc = getComputedStyle(D); if (!paints(dc) || dc.position === 'fixed') return; const q = rr(D); if (!inside(D, dc, q, x, y)) return; bad.push(name(P) + ' corner is covered by square ' + name(D)); }); }); });
return { n, bad: [...new Set(bad)].slice(0, 8) };"""

JS["table_shell"] = COMMON + """
/* 26 Dec 2026: one table system. The heading bar is flush with its rows (same edges, no seam, square bottom, one rule) and its (i) shares the label's centre. */
const bad = []; let n = 0; const px = v => parseFloat(v) || 0;
const alpha = c => { const m = c.match(/[\\d.]+/g) || []; return m.length > 3 ? +m[3] : 1; };
document.querySelectorAll('table').forEach(t => { if (!vis(t) || t.closest('svg,[hidden],#gtip,.lim') || !t.tHead || getComputedStyle(t.tHead).display === 'none') return;
  const ths = [...t.tHead.querySelectorAll('th')].filter(vis); if (!ths.length) return; n++;
  const L = ths[0].getBoundingClientRect().left, R = ths[ths.length - 1].getBoundingClientRect().right, nm = name(t);
  const rows = t.tBodies[0] ? [...t.tBodies[0].rows].filter(vis).slice(0, 6) : [];
  rows.forEach(r => { if (!r.cells.length) return; const a = r.cells[0].getBoundingClientRect(), b = r.cells[r.cells.length - 1].getBoundingClientRect(); if (Math.abs(a.left - L) > 0.5 || Math.abs(b.right - R) > 0.5) bad.push(nm + ' bar ' + L.toFixed(1) + '..' + R.toFixed(1) + ' but row ' + a.left.toFixed(1) + '..' + b.right.toFixed(1)); });
  if (rows[0]) { const g = rows[0].getBoundingClientRect().top - t.tHead.getBoundingClientRect().bottom; if (Math.abs(g) > 0.5) bad.push(nm + ' gap of ' + g.toFixed(1) + 'px between the bar and the first row'); }
  const first = getComputedStyle(ths[0]), last = getComputedStyle(ths[ths.length - 1]);
  if (px(first.borderBottomLeftRadius) > 0 || px(last.borderBottomRightRadius) > 0) bad.push(nm + ' bar has rounded bottom corners');
  if (Math.abs(px(first.borderTopLeftRadius) - px(last.borderTopRightRadius)) > 0.5) bad.push(nm + ' bar top corners differ');
  const rule = ths.map(th => { const c = getComputedStyle(th); return c.borderBottomWidth + c.borderBottomColor; }); if (new Set(rule).size > 1) bad.push(nm + ' bottom rule differs between headings');
  ths.forEach((th, i) => { const c = getComputedStyle(th); if (px(c.borderLeftWidth) > 0 || px(c.borderRightWidth) > 0) bad.push(nm + ' heading ' + i + ' has a side border (a seam)'); if (alpha(c.backgroundColor) < 1) bad.push(nm + ' heading ' + i + ' is see-through');
    if (i < ths.length - 1) { const gp = ths[i + 1].getBoundingClientRect().left - th.getBoundingClientRect().right; if (Math.abs(gp) > 0.05) bad.push(nm + ' gap ' + gp.toFixed(2) + 'px between headings'); if (!/\\d/.test(c.boxShadow) || c.boxShadow === 'none') bad.push(nm + ' heading ' + i + ' does not cover the seam'); } });
  const tops = ths.map(th => { const w = document.createTreeWalker(th, NodeFilter.SHOW_TEXT); while (w.nextNode()) if (w.currentNode.textContent.trim()) { const g = document.createRange(); g.selectNodeContents(w.currentNode); return g.getBoundingClientRect().top; } return null; }).filter(v => v !== null);
  if (tops.length > 1 && Math.max(...tops) - Math.min(...tops) > 0.5) bad.push(nm + ' heading labels are not on one line (' + (Math.max(...tops) - Math.min(...tops)).toFixed(1) + 'px apart)');
  ths.forEach(th => { const b = th.querySelector('.ibtn'); if (!b || !vis(b)) return; const cv = document.createElement('canvas').getContext('2d'), c = getComputedStyle(th); cv.font = c.fontStyle + ' ' + c.fontWeight + ' ' + c.fontSize + ' ' + c.fontFamily;
    const cap = cv.measureText('H').actualBoundingBoxAscent, pr = document.createElement('i'); pr.style.cssText = 'display:inline-block;width:0;height:0;vertical-align:baseline'; th.insertBefore(pr, th.firstChild);
    const base = pr.getBoundingClientRect().bottom; pr.remove(); const br = b.getBoundingClientRect(); const dy = Math.abs((br.top + br.height / 2) - (base - cap / 2));
    if (dy > 1.5) bad.push(nm + ' "' + th.textContent.trim().slice(0, 18) + '" (i) is ' + dy.toFixed(1) + 'px off the label centre'); if (Math.abs(br.width - 16) > 0.6) bad.push(nm + ' (i) is ' + br.width.toFixed(1) + 'px wide, not 16'); }); });
return { n, bad: [...new Set(bad)].slice(0, 8) };"""


JS["inline_error_text"] = COMMON + """
/* 27 Dec 2026: an error is a toast, never text beside a control. Allowed homes: #toasts, the two page-level banners, the failed step list of the retrospective generator. */
const allowed = e => e.closest('#toasts, #loaderr, #datawarn, .rtgsteps, .rtgp'); const bad = []; let n = document.getElementById('toasts') ? 1 : 0;
document.querySelectorAll('[role=alert], [class~=err], [class~=error], [class~=gerr], .rtmsg.bad').forEach(e => { n++; if (allowed(e) || !vis(e)) return; const t = (e.innerText || '').trim(); if (t) bad.push(name(e) + ' :: "' + t.slice(0, 40) + '"'); });
return { n, bad: bad.slice(0, 6) };"""

# 28 Dec 2026 (Chetan): a legend or chart label is a short name only. A formula, a parenthesis or a note belongs under the (i) of its chart title.
JS["short_chart_labels"] = COMMON + """
const bad = []; let n = 0;
const txt = e => { const c = e.cloneNode(true); c.querySelectorAll('.ibtn,button,i,.dot').forEach(x => x.remove()); return (c.textContent || '').replace(/\\s+/g, ' ').trim(); };
document.querySelectorAll('section[id^=v-]:not([hidden]) :is(.key, .keytop, .legend, .lvleg, .stripkey, .funkey) > *, section[id^=v-]:not([hidden]) svg.chart text').forEach(e => { if (!vis(e) && !e.closest('svg')) return; if (e.closest('[hidden]')) return;
  const t = txt(e).replace(/\\s*\\((h|%)\\)/g, ''); if (!t) return; n++; if (t.length > 28 || /[(;=]/.test(t)) bad.push(name(e) + ' :: "' + t.slice(0, 50) + '"'); });
return { n, bad: bad.slice(0, 6) };"""


# 28 Dec 2026 (Chetan): a word is never broken in the middle. A long token may wrap only after an underscore, dot, hyphen or slash; a text box is never narrower than three characters.
JS["word_break"] = COMMON + """
const bad = [], seenB = new Set(); let n = 0;
const OKB = '-_./\\u2010\\u2013,:;)(|';
const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, { acceptNode: t => /\\S/.test(t.nodeValue) && !/^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA)$/.test(t.parentElement.tagName) && !t.parentElement.closest('svg,[hidden],[inert],template') ? 1 : 3 });
const rg = document.createRange(), key = t => (name(t.parentElement) + ' :: ' + t.nodeValue.replace(/\\s+/g, ' ').trim().slice(0, 28));
while (w.nextNode()) { const t = w.currentNode, pe = t.parentElement, cs = getComputedStyle(pe);
  if (cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.fontSize) < 1 || cs.textOverflow === 'ellipsis') continue;
  const pr = pe.getBoundingClientRect(); if (pr.width === 0 || pr.height === 0) continue;
  const s = t.nodeValue, re = /\\S+/g; let m, boxed = false;
  while ((m = re.exec(s))) { const word = m[0], a = m.index; n++;
    rg.setStart(t, a); rg.setEnd(t, a + word.length); const rs = [...rg.getClientRects()].filter(r => r.width > 0);
    if (rs.length < 2 || Math.max(...rs.map(r => r.top)) - Math.min(...rs.map(r => r.top)) < 3) continue;
    let tops = []; for (let i = 0; i < word.length; i++) { rg.setStart(t, a + i); rg.setEnd(t, a + i + 1); const r = rg.getClientRects()[0]; tops.push(r ? Math.round(r.top) : null); }
    for (let i = 1; i < word.length; i++) if (tops[i] !== null && tops[i - 1] !== null && Math.abs(tops[i] - tops[i - 1]) > 2 && !OKB.includes(word[i - 1]) && !OKB.includes(word[i])) { const k = key(t); if (!seenB.has(k)) { seenB.add(k); bad.push(k + ' :: "' + word.slice(0, 30) + '" broken after "' + word.slice(0, i).slice(-8) + '"'); } break; } }
  const txt = s.replace(/\\s+/g, ''); if (txt.length >= 4) { let bl = pe; while (bl && getComputedStyle(bl).display.startsWith('inline') && bl.parentElement) bl = bl.parentElement;
    const br = bl.getBoundingClientRect(), pad = parseFloat(getComputedStyle(bl).paddingLeft) + parseFloat(getComputedStyle(bl).paddingRight), cw = br.width - pad, fs = parseFloat(cs.fontSize);
    if (cw > 0 && cw < 3 * 0.5 * fs && cs.overflow !== 'hidden') { const k = 'narrow ' + key(t); if (!seenB.has(k)) { seenB.add(k); bad.push(k + ' :: box ' + Math.round(cw) + 'px wide'); } } } }
return { n, bad: bad.slice(0, 30) };"""

# (id, bug class from the owner's list, js key or python function name, minimum elements across a whole run, applies to widths)
AUDITS = [
    dict(id="role_height", cls="role-size-mismatch", js="role_height", min_total=8),
    dict(id="short_chart_labels", cls="long-chart-label", js="short_chart_labels", min_total=20),
    dict(id="inline_error_text", cls="inline-error", js="inline_error_text", min_total=1),
    dict(id="repeated_label", cls="repeated-label", js="repeated_label", min_total=1),
    dict(id="clipped_by_ancestor", cls="clipped-by-ancestor", js="clipped_by_ancestor", min_total=5),
    dict(id="tap_target_44", cls="tap-target", js="tap_target_44", min_total=30, phone_only=True),
    dict(id="text_11px_phone", cls="small-text", js="text_11px_phone", min_total=100, phone_only=True),
    dict(id="no_horizontal_scroll", cls="overflow-x", js="no_horizontal_scroll", min_total=10),
    dict(id="one_colour_per_level", cls="colour-per-level", js="one_colour_per_level", min_total=5),
    dict(id="info_statuses_exist", cls="unused-status-listed", js="info_statuses_exist", min_total=3),
    dict(id="one_loading_sign", cls="two-loaders", js="one_loading_sign", min_total=1),
    dict(id="corner_clip", cls="corner-clip", js="corner_clip", min_total=50),
    dict(id="table_shell", cls="table-shell", js="table_shell", min_total=8),
    dict(id="focus_blue", cls="focus-blue", py="focus_blue", min_total=5),
    dict(id="font_scale", cls="font-scale", js="font_scale", min_total=100),
    dict(id="hover_only_interactive", cls="hover-on-static-card", py="hover_only_interactive", min_total=3),
    dict(id="popover_size_and_place", cls="popover", py="popover_size_and_place", min_total=3),
    dict(id="copy_plural", cls="copy-plural", py="copy_plural", min_total=30),
    dict(id="copy_leak_tokens", cls="copy-leak", py="copy_leak_tokens", min_total=500),
    dict(id="copy_repeated_in_group", cls="copy-repeated-in-group", py="copy_repeated_in_group", min_total=1),
    dict(id="copy_term_variants", cls="copy-term-variant", py="copy_term_variants", min_total=500),
    dict(id="copy_date_format", cls="copy-date-format", py="copy_date_format", min_total=30),
    dict(id="copy_units", cls="copy-units", py="copy_units", min_total=30),
    dict(id="copy_case", cls="copy-case", py="copy_case", min_total=20),
    dict(id="copy_em_dash", cls="copy-em-dash", py="copy_em_dash", min_total=500),
    dict(id="copy_dangling_key", cls="copy-dangling-key", py="copy_dangling_key", min_total=0),   # 28 Dec: the Backlog no longer prints sentences with a ticket key (epic is a key-only cell), so no page prose may carry one; the audit still proves itself on its synthetic good and bad pages
    dict(id="copy_empty_label", cls="copy-empty-label", py="copy_empty_label", min_total=50),
    dict(id="copy_stops", cls="copy-stops", py="copy_stops", min_total=5),
    dict(id="word_break", cls="word-break", js="word_break", min_total=500),
    dict(id="overlay_buttons", cls="overlay-buttons", py="overlay_buttons", min_total=40),
]
BY_ID = {a["id"]: a for a in AUDITS}


# ---------------------------------------------------------------- Python (mouse driven) audits
HOVER_PICK = """() => { const out = []; const sel = 'section[id^=v-]:not([hidden]) :is(.card, .tile, .kpi, .stat, .widget, .mp, .rfcard)';
  document.querySelectorAll(sel).forEach((e, i) => { const r = e.getBoundingClientRect(); if (r.width < 40 || r.height < 24 || e.closest('[hidden],svg')) return;
    if (r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) return;
    if (e.matches('button,a,[role=button],[tabindex],[data-k],[data-s],[data-covi],[onclick]') || e.closest('button,a,[role=button],[tabindex],[data-k],[data-s]') || e.querySelector('button,a,[role=button],input,select,[tabindex],[data-k],[data-s]')) return;
    if (getComputedStyle(e).cursor === 'pointer') return;
    const x = r.left + 4, y = r.top + 4; if (document.elementFromPoint(x, y) !== e) return;
    e.setAttribute('data-gh', String(out.length)); out.push({ i: out.length, x, y }); }); return out.slice(0, 10); }"""
HOVER_STYLE = """i => { const e = document.querySelector('[data-gh="' + i + '"]'); const c = getComputedStyle(e);
  return [c.transform, c.boxShadow, c.backgroundColor, c.borderTopColor, c.filter, c.opacity, c.outlineStyle].join('|'); }"""


def hover_only_interactive(pg):
    picks = pg.evaluate(HOVER_PICK); bad = []
    pg.mouse.move(1, 1)
    for p in picks:
        pg.mouse.move(1, 1); pg.wait_for_timeout(30); before = pg.evaluate(HOVER_STYLE, p["i"])
        pg.mouse.move(p["x"], p["y"]); pg.wait_for_timeout(260); after = pg.evaluate(HOVER_STYLE, p["i"])     # 260 ms: longer than any transition on the page
        if before != after: bad.append("static card reacts to hover: " + pg.evaluate("i => { const e = document.querySelector('[data-gh=\"' + i + '\"]'); return ((e.id || '') + '.' + String(e.className)).slice(0, 40); }", p["i"]))
    pg.mouse.move(1, 1)
    return len(picks), bad[:6]


BLUE = """c => { const m = (c || '').match(/[\\d.]+/g); if (!m || m.length < 3) return false; const [r, g, b] = m.map(Number); return b >= r + 50 && b >= g + 20; }"""
FOCUS_PICK = """() => { const ok = e => { const r = e.getBoundingClientRect(); return r.width > 20 && r.height > 14 && r.top >= 0 && r.bottom <= innerHeight && !e.closest('[hidden],svg,.fdisc,#gtip') && !e.disabled && getComputedStyle(e).visibility !== 'hidden'; };
  const out = []; document.querySelectorAll('select, input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]):not([type=range]), textarea').forEach(e => { if (ok(e) && out.length < 3) { e.setAttribute('data-gf', String(out.length)); out.push(out.length); } });
  return out; }"""
FOCUS_READ = """i => { const e = document.querySelector('[data-gf="' + i + '"]'); if (!e) return null; const c = getComputedStyle(e); return { fv: e.matches(':focus-visible'), os: c.outlineStyle, ow: parseFloat(c.outlineWidth) || 0, oc: c.outlineColor, bc: c.borderTopColor, sh: c.boxShadow }; }"""
FOCUS_BTN = """() => { const b = [...document.querySelectorAll('section[id^=v-]:not([hidden]) button:not(.ibtn):not(.fdisc), .btn')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 20 && r.height > 14 && r.top >= 0 && r.bottom <= innerHeight && !e.closest('[hidden],svg,#gtip') && !e.disabled; })[0]; if (!b) return null; b.setAttribute('data-gfb', '1'); return true; }"""


def focus_blue(pg):
    """a mouse click on a select or a text box shows no ring and no blue; a keyboard focus shows one neutral 2 px ring"""
    idx = pg.evaluate(FOCUS_PICK); bad = []; n = 0
    for i in idx:
        loc = pg.locator('[data-gf="%d"]' % i)
        try:
            pg.mouse.move(1, 1); loc.click(timeout=1500); pg.wait_for_timeout(60)
        except Exception:
            continue
        m = pg.evaluate(FOCUS_READ, i); n += 1
        if m:
            if m["ow"] > 0 and m["os"] != "none": bad.append("mouse click leaves an outline on a form control (%s %spx)" % (m["os"], m["ow"]))
            if pg.evaluate(BLUE, m["bc"]) or pg.evaluate(BLUE, m["oc"]) and m["ow"] > 0: bad.append("blue border or ring after a mouse click")
        pg.keyboard.press("Escape")
        pg.evaluate("i => document.querySelector('[data-gf=\"' + i + '\"]').blur()", i)
        pg.keyboard.press("Shift"); pg.evaluate("i => document.querySelector('[data-gf=\"' + i + '\"]').focus()", i); pg.wait_for_timeout(40)
        k = pg.evaluate(FOCUS_READ, i); n += 1
        if k:
            if k["os"] == "auto": bad.append("keyboard focus uses the browser's own ring")
            elif k["fv"] and (k["ow"] < 2 or k["os"] == "none") and "0px 0px 0px 2px" not in k["sh"]: bad.append("keyboard focus shows no 2 px ring")
            if k["fv"] and pg.evaluate(BLUE, k["oc"]): bad.append("keyboard focus ring is blue")
        pg.evaluate("i => document.querySelector('[data-gf=\"' + i + '\"]').blur()", i)
    if pg.evaluate(FOCUS_BTN):
        pg.keyboard.press("Shift"); pg.evaluate("document.querySelector('[data-gfb]').focus()"); pg.wait_for_timeout(40)
        k = pg.evaluate("() => { const c = getComputedStyle(document.querySelector('[data-gfb]')); return { fv: document.querySelector('[data-gfb]').matches(':focus-visible'), os: c.outlineStyle, ow: parseFloat(c.outlineWidth) || 0, oc: c.outlineColor }; }"); n += 1
        if k["fv"]:
            if k["os"] == "auto": bad.append("a button's keyboard focus uses the browser's own ring")
            elif pg.evaluate(BLUE, k["oc"]): bad.append("a button's keyboard focus ring is blue")
        pg.evaluate("document.querySelector('[data-gfb]').blur()")
    return n, bad[:6]


POP_OPEN = """() => { const b = [...document.querySelectorAll('.ibtn[data-tip]')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && r.top > 60 && r.bottom < innerHeight - 70 && r.left >= 0 && r.right <= innerWidth; });
  b.forEach((e, i) => e.setAttribute('data-gp', String(i))); return Math.min(b.length, 3); }"""
POP_MEASURE = """i => { const b = document.querySelector('[data-gp="' + i + '"]'), t = document.getElementById('gtip'); if (!b || !t) return null; const cs = getComputedStyle(t);
  if (cs.display === 'none' || cs.visibility === 'hidden' || t.getBoundingClientRect().height === 0) return { open: false }; const a = b.getBoundingClientRect(), r = t.getBoundingClientRect();
  const ox = Math.min(a.right, r.right) - Math.max(a.left, r.left), oy = Math.min(a.bottom, r.bottom) - Math.max(a.top, r.top);
  return { open: true, h: r.height, vh: innerHeight, overlap: ox > 1 && oy > 1, w: innerWidth }; }"""


def popover_size_and_place(pg):
    n = pg.evaluate(POP_OPEN); bad = []; tested = 0; phone = pg.evaluate("innerWidth") <= 720
    for i in range(n):
        loc = pg.locator('[data-gp="%d"]' % i)
        try:
            if phone: loc.tap(timeout=2000)
            else: loc.hover(timeout=2000)
            pg.wait_for_timeout(280)
        except Exception:
            continue
        m = pg.evaluate(POP_MEASURE, i)
        if m and m.get("open"):
            tested += 1
            if m["overlap"]: bad.append("popover sits on its own button (button %d)" % i)
            if phone and m["h"] > 0.46 * m["vh"] + 1: bad.append("popover %dpx is %d%% of the screen (limit 46%%)" % (m["h"], 100 * m["h"] / m["vh"]))
        try:
            if phone: pg.mouse.click(2, 2)
            else: pg.mouse.move(1, 1)
        except Exception: pass
        pg.wait_for_timeout(80)
    return tested, bad[:6]



# ---------------------------------------------------------------- overlay buttons (27 Dec 2026): buttons that sit side by side in a dialog, sheet, popover or card are one role and one height; none is clipped or wraps by letter
OV_MEASURE = """root => { const r0 = document.querySelector(root); if (!r0) return null;
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
  const rr = r0.getBoundingClientRect(); if (!(rr.width > 0 && rr.height > 0)) return null;
  const nm = e => ((e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\\s+/)[0] : '') || e.tagName).slice(0, 30);
  const btns = [...r0.querySelectorAll('button, .btn, [role=button]')].filter(e => vis(e) && !e.closest('svg') && !e.matches('.ibtn, .gdsec, .mmc, [data-gdsec]') && !e.querySelector('select'));
  const bad = [], groups = new Map();
  btns.forEach(e => { const k = e.parentElement; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e);
    const r = e.getBoundingClientRect(), label = (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 16);
    if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) { if (!/^(hidden|clip)$/.test(getComputedStyle(e).overflowX) || e.scrollWidth > e.clientWidth + 1) bad.push(nm(e) + ' "' + label + '" is clipped'); }
    if (r.right > rr.right + 1 || r.left < rr.left - 1) bad.push(nm(e) + ' "' + label + '" runs past the overlay edge');
    const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let lines = 0, words = 0;
    while (w.nextNode()) { const t = w.currentNode.textContent.trim(); if (!t) continue; words += t.split(/\\s+/).length; const rg = document.createRange(); rg.selectNodeContents(w.currentNode); const tops = new Set([...rg.getClientRects()].filter(x => x.width > 1).map(x => Math.round(x.top / 4))); lines += tops.size; }
    if (words && lines > words) bad.push(nm(e) + ' "' + label + '" wraps by letter (' + lines + ' lines, ' + words + ' words)'); });
  groups.forEach((g0, k) => { const rows = new Map(); g0.forEach(e => { const t = Math.round(e.getBoundingClientRect().top / 4); rows.set(t, (rows.get(t) || []).concat(e)); });      // 28 Dec: only buttons that share a row are side by side; stacked list rows (linked items) differ in height by their text
    rows.forEach(g => { if (g.length < 2) return; const hs = g.map(e => Math.round(e.getBoundingClientRect().height));
      if (Math.max(...hs) - Math.min(...hs) > 1) bad.push(nm(k) + ' buttons differ in height: ' + g.map((e, i) => (e.innerText || e.getAttribute('aria-label') || '?').trim().slice(0, 12) + '=' + hs[i]).join(', ')); }); });
  return { n: btns.length, bad }; }"""


def overlay_buttons(pg):
    """open every overlay this page has (Guide menu and card, More sheet, Filter popover, ticket panel, Retrospectives name dialog) and measure its buttons; the Leave editor and any toast on screen are measured in place"""
    n = 0; bad = []; phone = pg.evaluate("innerWidth") <= 720

    def measure(label, root):
        nonlocal n
        try: m = pg.evaluate(OV_MEASURE, root)
        except Exception as e: bad.append(label + ": measure crashed " + str(e)[:60]); return
        if not m: return
        n += m["n"] + 1; bad.extend(label + ": " + b for b in m["bad"][:3])

    def esc(): pg.keyboard.press("Escape"); pg.wait_for_timeout(120)
    pg.mouse.move(1, 1)
    # Guide: the start menu, then one tour card
    if pg.evaluate("typeof startGuide === 'function' && !!document.getElementById('guidebtn') && typeof GD !== 'undefined' && !GD"):
        try:
            pg.evaluate("startGuide()"); pg.wait_for_selector("#gdp .gdsecs", timeout=2000); pg.wait_for_timeout(120); measure("Guide menu", "#gdp")
            pg.evaluate("document.querySelector('[data-gdsec]').click()"); pg.wait_for_timeout(420); measure("Guide card", "#gdp")
        except Exception as e: bad.append("Guide did not open: " + str(e)[:60])
        finally: pg.evaluate("if (typeof GD !== 'undefined' && GD) endGuide()"); pg.wait_for_timeout(120)
    # More sheet (phone)
    if phone and pg.evaluate("!!document.getElementById('tabmore') && !!document.getElementById('moresheet')"):
        pg.evaluate("document.getElementById('tabmore').click()"); pg.wait_for_timeout(260); measure("More sheet", "#moresheet.on"); esc()
        if pg.evaluate("document.getElementById('moresheet').classList.contains('on')"): pg.evaluate("document.getElementById('tabmore').click()"); pg.wait_for_timeout(200)
    # Filter popover
    for btn, pop, nm in (("cvfb", "#cvpop", "Filter popover"), ("bkfb", "#bkpop", "Backlog filter")):
        if pg.evaluate("id => { const e = document.getElementById(id); return !!e && e.getBoundingClientRect().width > 0; }", btn):
            pg.evaluate("id => document.getElementById(id).click()", btn); pg.wait_for_timeout(260); measure(nm, pop + ":not([hidden])")
            if not phone:      # a popover opens right under its own button, flush with its right edge (27 Dec 2026: the Backlog one opened 700 px below it)
                g = pg.evaluate("([b, p]) => { const a = document.getElementById(b).getBoundingClientRect(), q = document.querySelector(p + ':not([hidden])'); if (!q) return null; const r = q.getBoundingClientRect(); return [Math.round(r.top - a.bottom), Math.round(r.right - a.right)]; }", [btn, pop])
                if g and (g[0] < 0 or g[0] > 24 or abs(g[1]) > 2): bad.append("%s opens %dpx below and %dpx off its button" % (nm, g[0], g[1]))
            if pg.evaluate("p => { const e = document.querySelector(p); return !!e && !e.hidden; }", pop): pg.evaluate("id => document.getElementById(id).click()", btn); pg.wait_for_timeout(160)
    # ticket panel
    if pg.evaluate("!!document.querySelector('section[id^=v-]:not([hidden]) .pdet')"):
        pg.evaluate("document.querySelector('section[id^=v-]:not([hidden]) .pdet').click()"); pg.wait_for_timeout(420); measure("Ticket panel", "#drawer.on"); esc()
        pg.evaluate("if (typeof closeD === 'function') closeD(); document.getElementById('drawer').innerHTML = ''"); pg.wait_for_timeout(120)      # the audit leaves the page as it found it
    # Retrospectives: the name dialog
    if pg.evaluate("typeof rtAsk === 'function' && !!document.getElementById('rtlist')"):
        pg.evaluate("void rtAsk('Who is adding this?', 'Add')")      # the dialog answers with a promise that settles only when it closes: never wait for it; pg.wait_for_timeout(200); measure("Name dialog", ".rtask"); esc()
        pg.evaluate("document.querySelectorAll('.rtask').forEach(e => e.remove())")
    # in place: the Leave editor, toasts
    if pg.evaluate("!!document.getElementById('lvedit')"): measure("Leave editor", "#lvedit")
    if pg.evaluate("!!document.querySelector('#stack .toast')"): measure("Toast", "#stack")
    return n, bad[:8]


# ---------------------------------------------------------------- copy audits (text only; rules live in copyrules.py, vocabulary in vocab.yml)
COPY_JS = """() => {
  const data = new Set(); const walk = (o, d) => { if (d > 5 || o == null) return; if (typeof o === 'string') { if (o.length >= 5) data.add(o.trim()); return; } if (typeof o !== 'object') return; for (const k in o) walk(o[k], d + 1); };
  try { if (typeof D !== 'undefined') walk(D, 0); } catch (e) {} try { if (typeof BK !== 'undefined') walk(BK, 0); } catch (e) {} try { if (typeof DOCS !== 'undefined') walk(DOCS, 0); } catch (e) {}
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const root = document.querySelector('section[id^=v-]:not([hidden])') || document.body, items = [], seen = new Set();
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const t = w.currentNode.textContent.replace(/\\s+/g, ' ').trim(); if (!t) continue; const p = w.currentNode.parentElement;
    if (!p || p.closest('script,style,[hidden],svg,#gtip,#stack,select,option,textarea') || !vis(p)) continue; if (data.has(t) || /^PROD-\\d+$/.test(t)) continue;
    const head = p.closest('h1,h2,h3,h4,.pgtitle,.bkh'), ctl = p.closest('button,th,label,.btn,[role=tab],.fl'), cell = p.closest('td,th,.kk,.k,a,button,.bkid,[data-pkey],.chip,.tchip,.kb');
    items.push({ t, kind: head ? 'head' : ctl ? 'ctl' : 'text', cell: !!cell, sec: root.id || 'page' }); }
  root.querySelectorAll('button, a[href], input:not([type=hidden]), select, [role=button]').forEach(e => { if (e.closest('[hidden],#gtip') || !vis(e)) return;
    const txt = (e.innerText || e.textContent || e.value || '').trim(), nm = e.getAttribute('aria-label') || e.getAttribute('title') || e.getAttribute('placeholder') || (e.labels && e.labels.length ? 'label' : '') || (e.closest('label') ? 'label' : '') || (e.id && document.querySelector('label[for="' + e.id + '"]') ? 'label' : '');
    items.push({ t: txt, kind: 'ctl-probe', empty: !txt && !nm, desc: (e.tagName + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\\s+/)[0] : '')), sec: root.id || 'page' }); });
  return items; }"""
COPY_TIP_JS = """() => { const t = document.getElementById('gtip'); if (!t || getComputedStyle(t).display === 'none' || t.getBoundingClientRect().height === 0) return [];
  return [...t.querySelectorAll('.ttd, .tpl, .ttp, .ttnote, .tf, .tsy + td')].filter(e => e.getBoundingClientRect().height > 0).map(e => ({ t: e.innerText.replace(/\\s+/g, ' ').trim(), kind: 'tip', cell: false, sec: 'gtip' })).filter(x => x.t); }"""


def _copy_items(pg):
    c = getattr(pg, "_copy_cache", None)
    if c is None: c = pg._copy_cache = pg.evaluate(COPY_JS)
    return c


def _copy(rule):
    def run(pg):
        import copyrules
        items = _copy_items(pg)
        if rule != "empty_label": items = [i for i in items if i["kind"] != "ctl-probe"]      # a control's own text is already counted as text; links that hold a ticket title are data
        if rule == "term_variants": return copyrules.term_variants(items, phone=pg.evaluate("innerWidth") <= 720)
        return getattr(copyrules, rule)(items)
    return run


copy_plural, copy_leak_tokens, copy_repeated_in_group, copy_term_variants = _copy("plural"), _copy("leak_tokens"), _copy("repeated_in_group"), _copy("term_variants")
copy_date_format, copy_units, copy_case, copy_em_dash = _copy("date_format"), _copy("units"), _copy("case"), _copy("em_dash")
copy_dangling_key, copy_empty_label = _copy("dangling_key"), _copy("empty_label")


def copy_stops(pg):
    """open the first two info boxes and check that every sentence in them ends with a full stop"""
    import copyrules
    n = pg.evaluate(POP_OPEN); items = []; phone = pg.evaluate("innerWidth") <= 720
    for i in range(min(n, 2)):
        loc = pg.locator('[data-gp="%d"]' % i)
        try:
            (loc.tap if phone else loc.hover)(timeout=2000); pg.wait_for_timeout(260); items += pg.evaluate(COPY_TIP_JS)
        except Exception: continue
        try: pg.mouse.click(2, 2) if phone else pg.mouse.move(1, 1)
        except Exception: pass
        pg.wait_for_timeout(60)
    return copyrules.stops(items)


# ---------------------------------------------------------------- running and the vacuity rule
def run_page(pg, only=None):
    """run every applicable audit on the page as it is now; returns {audit_id: (n, [bad])}; n = -1 means 'not applicable at this width'"""
    out = {}; pg._copy_cache = None
    for a in AUDITS:
        if only and a["id"] not in only: continue
        try:
            if a.get("js"):
                r = pg.evaluate("() => {" + JS[a["js"]] + "}"); out[a["id"]] = (r["n"], r["bad"])
            else:
                phone = pg.evaluate("innerWidth") <= 720
                out[a["id"]] = globals()[a["py"]](pg)
        except Exception as e:      # an audit that crashes is a failure, never a pass
            out[a["id"]] = (0, ["audit crashed: " + str(e)[:120]])
    return out


def vacuous(totals):
    """totals: {audit_id: examined elements over the whole run}. Returns the audits that proved nothing."""
    return [f"{a['id']}: examined {totals.get(a['id'], 0)} elements, needs at least {a['min_total']}" for a in AUDITS if totals.get(a["id"], 0) < a["min_total"]]


# ---------------------------------------------------------------- synthetic pages for the self-check
CSS = "body{margin:0;font:14px Arial}section{padding:8px}.row>*{margin:2px}"
VARS = ":root{--epic:#fdeef5;--epicInk:#8c1a52;--epicLine:#f3c3d9;--story:#e9f6ee;--storyInk:#0f6029;--storyLine:#bfe3cb;--task:#e8f0fe;--taskInk:#1967d2;--taskLine:#c4d6fb}"
def _page(body, css=""): return f"<!doctype html><meta name=viewport content='width=device-width'><style>{CSS}{VARS}{css}</style><main><section id='v-x'>{body}</section></main>"
BTN = "<div class=row><button style='height:44px'>A</button><button style='height:44px'>B</button><button style='height:%s'>C</button></div>"
TEXT = "".join("<p>word</p>" for _ in range(3))
SYNTH = {   # audit id -> (good html, bad html, viewport width)
    "inline_error_text": (_page("<div id=toasts><div class=tst role=alert>Not saved</div></div><button>Save</button>"), _page("<div id=toasts></div><button>Save</button><span class=err role=alert>Could not save. Try again.</span>"), 1280),
    "role_height": (_page(BTN % "44px"), _page(BTN % "30px"), 1280),
    "short_chart_labels": (_page("<div class=key><span><i></i>Capacity after leave</span><span><i></i>Original estimate</span></div>"), _page("<div class=key><span><i></i>Capacity after leave (9 capacity days x 8 h = 72 h per person; Sprint Planning is not capacity)</span></div>"), 1280),
    "repeated_label": (_page("<div class=mp><p>Capacity</p><p>Estimate left</p><p>Logged hours</p></div>"), _page("<div class=mp><p>Capacity left</p><p>Capacity left</p><p>Capacity left</p></div>"), 1280),
    "clipped_by_ancestor": (_page("<div style='overflow:hidden;width:200px;height:60px'><div style='height:40px;width:150px'>fits</div></div>"), _page("<div style='overflow:hidden;width:200px;height:60px'><div style='height:90px;width:150px'>cut</div></div>"), 1280),
    "tap_target_44": (_page("<button style='width:48px;height:48px'>ok</button><button style='width:60px;height:46px'>ok</button>"), _page("<button style='width:30px;height:24px'>x</button><button style='width:60px;height:46px'>ok</button>"), 390),
    "text_11px_phone": (_page("<p style='font-size:13px'>readable text</p>"), _page("<p style='font-size:9px'>tiny text</p>"), 390),
    "no_horizontal_scroll": (_page("<div style='width:300px'>fits</div>"), _page("<div style='width:900px'>too wide</div>"), 390),
    "one_colour_per_level": (_page("<div class='epic' style='color:var(--epicInk);background:var(--epic)'>E</div>"), _page("<div class='epic' style='color:var(--storyInk);background:var(--epic)'>E</div>"), 1280),
    "info_statuses_exist": (
        "<!doctype html><script>var D={epics:[{s:'Done'}],stories:[{s:'In Progress',tasks:[{s:'Done',ty:'Sub-task'}]}]};var jiraTab='open';function jiraPop(){return '<div class=ttg><div class=ttgl>Epic</div><span class=tchip>Done</span></div>'}</script>",
        "<!doctype html><script>var D={epics:[{s:'Done'}],stories:[{s:'In Progress',tasks:[{s:'Done',ty:'Sub-task'}]}]};var jiraTab='open';function jiraPop(){return '<div class=ttg><div class=ttgl>Epic</div><span class=tchip>Spec_Completed</span></div>'}</script>", 1280),
    "font_scale": (_page("<table><tr><td>PROD-1</td><td>Capacity</td><td>47</td><td><b>Aditi</b></td></tr></table>"), _page("<table><tr><td class=fit>PROD-1</td><td class=fit>47</td></tr></table>", ".fit{font-size:24px;font-weight:700}"), 1280),
    "corner_clip": (_page("<div style='width:200px;height:80px;border:2px solid #c0306e;border-radius:16px'><div style='height:76px;background:#fff;border-radius:14px'></div></div>"), _page("<div style='width:200px;height:80px;border:2px solid #c0306e;border-radius:16px'><div style='height:76px;background:#fff'></div></div>"), 1280),
    "table_shell": (
        _page("<table style='border-collapse:separate;border-spacing:0;width:300px'><thead><tr><th style='background:#d6deec;box-shadow:1px 0 0 #d6deec;border-radius:10px 0 0 0;border-bottom:1px solid #999;text-align:left'>A</th><th style='background:#d6deec;border-radius:0 10px 0 0;border-bottom:1px solid #999;text-align:left'>B</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>"),
        _page("<table style='border-collapse:separate;border-spacing:0;width:300px'><thead><tr><th style='background:#d6deec;border-left:1px solid red;border-radius:10px;border-bottom:1px solid #999;text-align:left'>A</th><th style='background:#d6deec;border-radius:10px;border-bottom:1px solid #999;text-align:left'>B</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>"), 1280),
    "focus_blue": (_page("<select><option>a</option></select><input type=text><script>addEventListener('pointerdown',()=>document.documentElement.dataset.input='mouse',true);addEventListener('keydown',()=>document.documentElement.dataset.input='key',true)</script>", ":focus-visible{outline:2px solid #101828;outline-offset:2px}html[data-input=mouse] :focus{outline:none}"), _page("<select><option>a</option></select><input type=text>", "select:focus,input:focus{outline:2px solid #2251ff}"), 1280),
    "one_loading_sign": (_page("<span class=bootspin style='display:inline-block;width:10px;height:10px'></span>"), _page("<span class=bootspin style='display:inline-block;width:10px;height:10px'></span><div class=btn><span class=rtspin style='display:inline-block;width:10px;height:10px'></span></div>"), 1280),
    "hover_only_interactive": (_page("<div class=card style='width:200px;height:60px;border:1px solid #ccc'>static</div>", ".card:hover{}"), _page("<div class=card style='width:200px;height:60px;border:1px solid #ccc'>static</div>", ".card{transition:none}.card:hover{box-shadow:0 8px 20px #0006;transform:translateY(-3px)}"), 1280),
    "popover_size_and_place": (
        _page("<button class=ibtn data-tip=1 style='margin-top:200px' onclick=\"var t=document.getElementById('gtip');t.style.display='block'\">i</button><div id=gtip style='display:none;position:fixed;left:10px;top:20px;width:150px;height:60px;background:#eee'>tip</div>"),
        _page("<button class=ibtn data-tip=1 style='margin-top:200px' onclick=\"var t=document.getElementById('gtip');t.style.display='block'\">i</button><div id=gtip style='display:none;position:fixed;left:0;top:150px;width:300px;height:500px;background:#eee'>tip</div>"), 390),
}

SYNTH["word_break"] = (_page("<div style='width:200px'>Plain words wrap at spaces only, BLOB_<wbr>READ_WRITE and cron-job.org</div>"), _page("<div style='width:40px;overflow-wrap:anywhere'>BLOB_READ_WRITE_TOKEN</div>"), 1280)

_CP = lambda *t: _page("".join(t))
SYNTH.update({
    "overlay_buttons": (
        _page("<div id=lvedit style='width:300px'><div><button style='height:44px;width:120px'>Save leave</button> <button style='height:44px;width:120px'>Remove leave</button></div></div>"),
        _page("<div id=lvedit style='width:300px'><div><button style='height:44px;width:120px'>Save leave</button> <button style='height:30px;width:40px;overflow:hidden;white-space:nowrap'>Remove leave</button></div></div>"), 1280),
})
SYNTH.update({
    "copy_plural": (_CP("<p>1 task open</p><p>3 tasks open</p><p>1 of 3 tasks</p>"), _CP("<p>1 tasks open</p><p>3 tasks open</p>"), 1280),
    "copy_leak_tokens": (_CP("<p>Logged 8 h today</p>"), _CP("<p>Logged undefined h today</p>"), 1280),
    "copy_repeated_in_group": (_CP("<h3>Moved out of Sprint 22</h3>", "".join("<p>Taken out on %d Nov by the team</p>" % i for i in range(1, 5))), _CP("<h3>Moved out of Sprint 22</h3>", "".join("<p>Not finished in Sprint 22; taken out on %d Nov.</p>" % i for i in range(1, 5))), 1280),
    "copy_term_variants": (_CP("<p>Moved out on 6 Nov</p>"), _CP("<p>Taken out on 6 Nov</p>"), 1280),
    "copy_date_format": (_CP("<p>Updated 13 Nov, 4:34 PM IST</p>"), _CP("<p>Updated 2026-11-13, 4:34 pm IST</p>"), 1280),
    "copy_units": (_CP("<p>Logged 8 h of 12 hours</p>"), _CP("<p>Logged 8h of 12 hrs</p>"), 1280),
    "copy_case": (_CP("<h3>Time logged each day</h3>"), _CP("<h3>Time Logged Each Day</h3>"), 1280),
    "copy_em_dash": (_CP("<p>Sprint 24 – 10 working days</p>"), _CP("<p>Sprint 24 \u2014 10 working days</p>"), 1280),
    "copy_dangling_key": (_CP("<p>The reason is in PROD-3981 (Care Advantage) for now</p>"), _CP("<p>The reason is in PROD-3981 for now</p>"), 1280),
    "copy_empty_label": (_CP("<button aria-label='Close'><svg width=8 height=8></svg></button><button>Save</button>"), _CP("<button><svg width=8 height=8></svg></button><button>Save</button>"), 1280),
    "copy_stops": (
        _page("<button class=ibtn data-tip=1 onmouseover=\"var t=document.getElementById('gtip');t.style.display='block'\">i</button><div id=gtip style='display:none;position:fixed;left:200px;top:300px;width:300px'><small class=ttd>Any other status, such as Backlog.</small><small class=ttd>Work has not begun yet.</small></div>"),
        _page("<button class=ibtn data-tip=1 onmouseover=\"var t=document.getElementById('gtip');t.style.display='block'\">i</button><div id=gtip style='display:none;position:fixed;left:200px;top:300px;width:300px'><small class=ttd>Any other status, such as Backlog.</small><small class=ttd>Work has not begun yet</small></div>"), 1280),
})


def synth_run(browser, audit_id, which):
    good, bad, w = SYNTH[audit_id]; c = browser.new_context(viewport={"width": w, "height": 844}, has_touch=w < 700, is_mobile=w < 700)
    try:
        pg = c.new_page(); pg.set_content(good if which == "good" else bad); pg.wait_for_timeout(60)
        if audit_id in ("popover_size_and_place", "copy_stops"): pg.evaluate("document.querySelector('.ibtn').style.marginTop='300px'")
        return run_page(pg, only=[audit_id])[audit_id]
    finally: c.close()
