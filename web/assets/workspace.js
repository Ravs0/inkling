'use strict';
/* ---------- basics ---------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const docEl = $('#doc');
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const short = s => { s = String(s).trim(); return s.length > 60 ? s.slice(0, 57) + '…' : s; };
const nid = () => 'b' + crypto.getRandomValues(new Uint32Array(3)).join('-');
const blocks = () => [...docEl.children].filter(n => n.tagName === 'P');
const blockById = id => blocks().find(b => b.dataset.id === id) || null;
const textOf = b => b.textContent.replace(/ /g, ' ');

/* ---------- defined terms ---------- */
function buildTerms() {
  const full = blocks().map(textOf).join('\n');
  const set = new Set();
  for (const m of full.matchAll(/[“"]([A-Z][A-Za-z0-9&\-]*(?:\s+[A-Z][A-Za-z0-9&\-]*){0,4})[”"]/g)) set.add(m[1].replace(/^The\s+(?=[A-Z])/, ''));
  const first = blocks().find(b => textOf(b).trim());
  if (first && /\bagreement\b/i.test(textOf(first)) || /\bthis Agreement\b/.test(full)) set.add('Agreement');
  state.undefinedTerms = [];
  for (const R of ROLE_SET) {
    const C = R[0].toUpperCase() + R.slice(1); if (set.has(C) || /s$/.test(R)) continue;
    if ((full.match(new RegExp('\\bthe ' + C + '\\b', 'g')) || []).length >= 3) { set.add(C); state.undefinedTerms.push(C); }
  }
  const terms = [...set].filter(t => t.length > 2);
  // Whole-document context (brain.py's context="contract"): inside an agreement, a short sentence such as
  // "The buyer must pay." is contract language even though it carries few legal words of its own.
  state.docContract = !!(first && looksTitle(textOf(first).trim())) || set.has('Agreement')
    || (full.match(new RegExp(LEGAL_MARK.source, 'gi')) || []).length >= 3;
  const key = terms.slice().sort().join('|');
  if (key === state.termKey) return;
  state.termKey = key; state.terms = terms;
  const DET = '(this|the|such|each|either|both|other|neither|these|those|that)';
  state.termRules = terms.flatMap(T => [termRule(T, DET)].concat(ROLE_SET.has(T.toLowerCase()) && !state.undefinedTerms.includes(T) ? [bareRoleRule(T), articleRule(T)] : []));
}
// "Employer shall pay" -> "The Employer shall pay": a defined party takes "the"
function articleRule(T) {
  const re = new RegExp('(?<![“"‘\'\\w-])(?<!\\b(?:the|this|each|a|an|any|such|either|neither|both|said|other|every|no|our|its|The|This|Each|Any|Such|Either|Neither|Both|Every|No|Our|Its)\\s)(' + reEsc(T) + ')\\b(?![”"\'-]|’(?!s\\b))(?!\\s+(?:Agreement|Obligations|Policy|Policies|Handbook|Rules|Name|Signature|Code)\\b)', 'g');
  return { group: 'terms', id: 'term-the-' + T, re, why: `“the ${T}”: a defined party takes “the”`, quiet: false, rep: (m, g, off, whole, ctx) => {
    if (ctx && /^(h|t|sig)$/.test(ctx.kind || '')) return m;
    const before = whole.slice(0, off).trimEnd();
    return (!before || /[.:;(]$/.test(before) || /^\s*(?:\(?[A-Za-z0-9]{1,3}[.)])$/.test(before) ? 'The ' : 'the ') + T;
  } };
}
function bareRoleRule(T) {
  const P = plural(T), forms = reEsc(T.toLowerCase());  // singular only: "current employees" is generic
  const re = new RegExp('(?<!\\b(?:a|an|bare|as|any|every|no|group|holding|parent|other|another|third|private|public|limited|sub|co)[\\s-])(?<![“"‘\'\\w-])(' + forms + ')\\b(?![”"’\'-])', 'g');
  return { group: 'terms', id: 'term-' + T, re, why: `“${T}” is a defined term`, quiet: false, rep: () => T };
}
function termRule(T, DET) {
  {
    const P = plural(T); const forms = T === P || T === 'Agreement' ? reEsc(T) : reEsc(T) + '|' + reEsc(P);  // "the agreements and conditions" are not this Agreement
    const multi = /\s/.test(T);
    const re = multi ? new RegExp('(?<![“"])\\b(' + forms + ')\\b', 'gi') : new RegExp('\\b' + DET + '\\s+(' + forms + ')\\b(?![”"])', 'gi');
    return { group: 'terms', id: 'term-' + T, re, why: `“${T}” is a defined term`, quiet: false,
      rep: (m, g) => { const w = multi ? g[0] : g[1]; if (w.length > 1 && w === w.toUpperCase()) return m; const canon = w.toLowerCase() === T.toLowerCase() ? T : P; if (w === canon) return m; return multi ? canon : g[0] + ' ' + canon; } };
  }
}

/* ---------- Inkling (the creature): floating companion ---------- */
const crit = $('#critter'), bubble = $('#bubble'), hit = $('#critHit'), cv = $('#critCanvas'), g2 = cv.getContext('2d');
const CW = 280, OX = 140, OY = 150, TAU = Math.PI * 2;
let px = innerWidth - 170, py = innerHeight - 220, vx = 0, vy = 0, theta = 0, jet = 0, T = 0;
let tx = px, ty = py, lookX = px - 200, lookY = py, nextJet = 0, mode = 'follow', modeUntil = 0, lastTyped = 0, blinkAt = 3;
let pinned = store.get('pinBody', null), sayT = 0, moodT = 0, idleT = 0, drag = null, moodName = 'idle', mouse = null;
let PEN = '#1E2232', PUPIL = '#1E2232', HALO = 'rgba(255,255,255,.6)', BODYFILL = 'rgba(250,247,239,.55)', ARMFILL = 'rgba(250,247,239,.35)', EYEFILL = '#FCF9EE', RISKC = '#C53A3A';
function readInk() {
  const cs = getComputedStyle(document.documentElement), v = (n, d) => cs.getPropertyValue(n).trim() || d;
  PEN = v('--pen', PEN); PUPIL = v('--pupil', PUPIL); HALO = v('--halo', HALO); BODYFILL = v('--body-fill', BODYFILL);
  ARMFILL = v('--arm-fill', ARMFILL); EYEFILL = v('--eye-fill', EYEFILL); RISKC = v('--risk', RISKC);
}
readInk();
try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', readInk); } catch (e) {}
new MutationObserver(readInk).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
function sizeCanvas() { const d = devicePixelRatio || 1; cv.width = CW * d; cv.height = CW * d; g2.setTransform(d, 0, 0, d, 0, 0); }
sizeCanvas();
function rgba(hex, a) { let h = hex.replace('#', ''); if (h.length === 3) h = h.split('').map(c => c + c).join(''); const n = parseInt(h, 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; }
const lerpAngle = (a, b, k) => a + (((b - a + Math.PI) % TAU + TAU) % TAU - Math.PI) * k;
function smoothPath(pts) {
  g2.beginPath(); g2.moveTo(pts[0][0], pts[0][1]);
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
    g2.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]);
  }
}
function bez(p0, c1, c2, p1, n) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1), u = 1 - t;
    out.push([u * u * u * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * p1[0], u * u * u * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * p1[1]]);
  }
  return out;
}
// One pen stroke: a jittered line over a faint halo, plus a lighter second pass over part of it.
function pen(pts, w, col, halo = true, alpha = 1) {
  g2.lineCap = 'round'; g2.lineJoin = 'round';
  if (halo) { g2.globalAlpha = alpha; smoothPath(pts); g2.strokeStyle = HALO; g2.lineWidth = w + 3; g2.stroke(); }
  g2.globalAlpha = alpha; smoothPath(pts); g2.strokeStyle = col; g2.lineWidth = w; g2.stroke();
  g2.globalAlpha = 1;
}
function toWorld(x, y) { const c = Math.cos(theta), s = Math.sin(theta); return [px + c * x - s * y, py + s * x + c * y]; }
class Arm {
  constructor(k) {
    this.k = k; this.n = 13;
    const phi = Math.PI * (.06 + .88 * k / 7);
    this.rx = -Math.cos(phi) * 20; this.ry = 9 + Math.sin(phi) * 4;
    this.seg = Array.from({ length: 13 }, (_, i) => 12.8 * (1 - .5 * i / 13));
    this.curl = (Math.random() < .5 ? -1 : 1) * (.7 + Math.random() * .55);
    this.phase = Math.random() * TAU; this.front = [1, 3, 4, 6].includes(k);
    const [x, y] = toWorld(this.rx, this.ry);
    this.P = []; this.Q = [];
    for (let i = 0; i < 13; i++) { this.P.push([x, y + i * 9]); this.Q.push([x, y + i * 9]); }
  }
  step(spread, activity, curlmul) {
    const [rx, ry] = toWorld(this.rx, this.ry), P = this.P, Q = this.Q;
    P[0] = [rx, ry]; Q[0] = [rx, ry];
    for (let i = 1; i < this.n; i++) {
      const ux = (P[i][0] - Q[i][0]) * .86, uy = (P[i][1] - Q[i][1]) * .86;
      Q[i] = [P[i][0], P[i][1]]; P[i][0] += ux; P[i][1] += uy + .05;
    }
    let a = -((this.k - 3.5) / 3.5) * spread, x = rx, y = ry;
    const dx = -Math.sin(theta), dy = Math.cos(theta);
    for (let i = 1; i < this.n; i++) {
      const u = i / (this.n - 1);
      a += this.curl * curlmul * .24 * u * u + Math.sin(T * 1.6 - i * .5 + this.phase) * .07 * activity * (.35 + u);
      const ca = Math.cos(a), sa = Math.sin(a);
      x += (dx * ca - dy * sa) * this.seg[i - 1]; y += (dx * sa + dy * ca) * this.seg[i - 1];
      const s = .2 * Math.pow(1 - u, 1.5) + .02;
      P[i][0] += (x - P[i][0]) * s; P[i][1] += (y - P[i][1]) * s;
    }
    for (let it = 0; it < 2; it++) for (let i = 1; i < this.n; i++) {
      const ax = P[i - 1][0], ay = P[i - 1][1], ddx = P[i][0] - ax, ddy = P[i][1] - ay, d = Math.hypot(ddx, ddy) || 1e-6, L = this.seg[i - 1];
      P[i][0] = ax + ddx / d * L; P[i][1] = ay + ddy / d * L;
    }
  }
}
const ARMS = Array.from({ length: 8 }, (_, k) => new Arm(k));
function drawArm(arm, ox, oy, alpha) {
  const pts = arm.P.map(([x, y]) => [x - ox, y - oy]), n = pts.length, L = [], Rt = [], W = [];
  for (let i = 0; i < n; i++) {
    const u = i / (n - 1), w = 7.4 * Math.pow(1 - u, 1.1) + .55, a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, n - 1)];
    const dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy) || 1, nx = -dy / d, ny = dx / d;
    W.push([w, nx, ny]); L.push([pts[i][0] + nx * w / 2, pts[i][1] + ny * w / 2]); Rt.push([pts[i][0] - nx * w / 2, pts[i][1] - ny * w / 2]);
  }
  g2.globalAlpha = alpha; smoothPath(L.concat(Rt.slice().reverse())); g2.closePath(); g2.fillStyle = ARMFILL; g2.fill(); g2.globalAlpha = 1;
  pen(L, 1.15, PEN, true, alpha);
  pen(Rt.concat([L[n - 1]]), 1.15, PEN, true, alpha);
  const side = arm.curl > 0 ? 1 : -1;
  g2.strokeStyle = PEN; g2.globalAlpha = alpha * .6; g2.lineWidth = .65; g2.beginPath();
  for (let i = 2; i < n - 2; i++) {
    const [w, nx, ny] = W[i], r = Math.max(.9, w * .22);
    const sx = pts[i][0] + nx * side * w * .28, sy = pts[i][1] + ny * side * w * .28;
    g2.moveTo(sx + r, sy); g2.ellipse(sx, sy, r, r * .85, 0, 0, TAU);
  }
  g2.stroke(); g2.globalAlpha = 1;
}
function drawBody() {
  const b = Math.sin(T * 2.1) * .03, W = 1 + b - .17 * jet, Lf = 1 + .09 * jet - b * .5;
  const ink = moodName === 'worried' ? RISKC : PEN;
  const sil = new Path2D();
  sil.moveTo(-19, -4); sil.bezierCurveTo(-31 * W, -26 * Lf, -27 * W, -74 * Lf, 4, -77 * Lf); sil.bezierCurveTo(30 * W, -79 * Lf, 34 * W, -27 * Lf, 19, -4);
  sil.bezierCurveTo(24, 2, 22, 9, 16, 12); sil.quadraticCurveTo(0, 16, -16, 12); sil.bezierCurveTo(-22, 9, -24, 2, -19, -4); sil.closePath();
  g2.fillStyle = BODYFILL; g2.fill(sil);
  const wash = g2.createRadialGradient(-10, -58 * Lf, 0, -10, -58 * Lf, 70);
  wash.addColorStop(0, 'rgba(255,255,255,.8)');
  wash.addColorStop(.48, 'rgba(115,240,217,.24)');
  wash.addColorStop(1, 'rgba(24,138,162,.54)');
  g2.fillStyle = wash; g2.fill(sil);
  for (let k = 0; k < 7; k++) { const a = ARMS[k], c = ARMS[k + 1]; pen([[a.rx, a.ry + 2], [(a.rx + c.rx) / 2, (a.ry + c.ry) / 2 + 7], [c.rx, c.ry + 2]], .7, PEN, false, .43); }
  pen([[-16,-46],[-14,-59],[-6,-67],[3,-69]], 3, 'rgba(255,255,255,.82)', false);
  const mant = bez([-19, -4], [-31 * W, -26 * Lf], [-27 * W, -74 * Lf], [4, -77 * Lf], 15).concat(bez([4, -77 * Lf], [30 * W, -79 * Lf], [34 * W, -27 * Lf], [19, -4], 15).slice(1));
  pen(mant, 1.5, ink);
  pen([[19, -4], [23.5, 1], [22.5, 7.5], [16, 12]], 1.3, ink);
  pen([[-19, -4], [-23.5, 1], [-22.5, 7.5], [-16, 12]], 1.3, ink);
  pen([[-18, -6], [-7, -2.5], [7, -2.5], [18, -6]], .85, PEN, false, .6);
  pen([[-6, -9], [0, -8], [7, -10]], .6, PEN, false, .35);
  pen([[21, 3], [27, 4.5], [31, 8]], 1, PEN);
  pen([[21, 8], [26.5, 9], [29.5, 11.5]], .9, PEN);
}
function drawExpression() {
  const ink = PEN;
  const smile = moodName === 'happy', worry = moodName === 'worried', busy = moodName === 'fixing';
  g2.save(); g2.scale(1.2,1.2);
  if (smile) {
    for (const side of [-1,1]) {
      g2.fillStyle = '#ee9383'; g2.beginPath(); g2.ellipse(side*14,6,3,1.7,0,0,TAU); g2.fill();
      pen([[side*29,-57],[side*29,-46]],1.6,ink);
      pen([[side*24,-51],[side*34,-51]],1.6,ink);
    }
  }
  const mouth = worry ? [[-4,10],[0,5],[4,10]] : busy ? [[-3,9],[1,9],[4,7]] : [[-4,7],[0,smile ? 14 : 10],[4,7]];
  pen(mouth,1.6,ink);
  g2.restore();
  // eyes: raised brow, lidded almond, horizontal slit pupil that stays level with the horizon
  const shut = (T > blinkAt && T < blinkAt + .14) || moodName === 'sleepy';
  let lx = lookX - px, ly = lookY - py; const ld = Math.hypot(lx, ly) || 1; lx /= ld; ly /= ld;
  const c = Math.cos(-theta), s = Math.sin(-theta), llx = c * lx - s * ly, lly = s * lx + c * ly;
  for (const side of [-1, 1]) {
    const ex = 13 * side, ey = .5, lift = worry ? -4 : busy ? side * 2 : 0;
    pen([[ex - 7 * side, ey - 1.5], [ex - 2 * side, ey - 7 + lift], [ex + 4 * side, ey - 6.5 + lift * .3], [ex + 8 * side, ey - 1]], 1.2, ink);
    if (shut || smile) { pen([[ex - 5, ey], [ex, ey + (smile ? -5 : 1.2)], [ex + 5, ey]], 1.4, PEN); continue; }
    const top = [[ex - 5, ey + .4], [ex - 2, ey - 3], [ex + 2, ey - 3.2], [ex + 5, ey + .2]];
    const bot = [[ex - 5, ey + .4], [ex - 1.5, ey + 3], [ex + 2, ey + 2.8], [ex + 5, ey + .2]];
    g2.save(); smoothPath(top.concat(bot.slice().reverse().slice(1))); g2.closePath(); g2.fillStyle = EYEFILL; g2.fill(); g2.clip();
    g2.strokeStyle = PUPIL; g2.globalAlpha = .3; g2.lineWidth = .55; g2.beginPath();
    for (let i = -6; i <= 6; i += 2) { g2.moveTo(ex + i - 2, ey + 4); g2.lineTo(ex + i + 2, ey - 4); }
    g2.stroke(); g2.globalAlpha = 1;
    g2.translate(ex + llx * 1.2, ey + lly * .7); g2.rotate(-theta);
    g2.beginPath(); g2.arc(0,0,3,0,TAU); g2.fillStyle='#d8a35c'; g2.fill();
    g2.beginPath(); g2.moveTo(-3.2, 0); g2.quadraticCurveTo(0, -1.5, 3.2, 0); g2.quadraticCurveTo(0, 1.5, -3.2, 0); g2.fillStyle = PUPIL; g2.fill();
    g2.restore();
    pen(top, 1.45, PEN); pen(bot, .8, PEN, false, .67);
  }
}
function drawJet(ox, oy) {
  const [sx, sy] = toWorld(30, 10), sp = Math.hypot(vx, vy) || 1, bx = -vx / sp, by = -vy / sp;
  for (const k of [-1, 0, 1]) {
    const pts = [];
    for (let i = 0; i < 5; i++) { const d = 6 + i * 7, wob = Math.sin(i * 1.7 + k) * 2.2; pts.push([sx - ox + bx * d - by * (k * 4 + wob), sy - oy + by * d + bx * (k * 4 + wob)]); }
    pen(pts, .8, PEN, false, .55 * jet);
  }
}
function render() {
  g2.clearRect(0, 0, CW, CW);
  const ox = px - OX, oy = py - OY;
  for (const a of ARMS) if (!a.front) drawArm(a, ox, oy, .62);
  g2.save(); g2.translate(OX, OY); g2.rotate(theta); drawBody(); g2.restore();
  for (const a of ARMS) if (a.front) drawArm(a, ox, oy, 1);
  g2.save(); g2.translate(OX, OY); g2.rotate(theta); drawExpression(); g2.restore();
  if (jet > .25) drawJet(ox, oy);
}

// ---- behaviour: swims in jet pulses beside your caret while you type, roams the page when you pause
function caretRect() {
  const sel = getSelection(); if (!sel.rangeCount) return null;
  const r = sel.getRangeAt(0); if (!docEl.contains(r.startContainer)) return null;
  const rr = r.cloneRange(); rr.collapse(true);
  const rect = rr.getClientRects()[0];
  if (rect && rect.height) return rect;
  let n = r.startContainer; while (n && n.parentNode !== docEl) n = n.parentNode;
  return n && n.getBoundingClientRect ? n.getBoundingClientRect() : null;
}
function followTarget() {
  if (innerWidth < 900) { tx = innerWidth - 74; ty = innerHeight - 150; return; }
  const rc = caretRect(), paper = $('.paper').getBoundingClientRect(), rail = $('.rail').getBoundingClientRect(), top = $('.bar').getBoundingClientRect().bottom;
  const space = rail.left - paper.right;
  tx = space > 120 ? paper.right + Math.min(70, space / 2) : paper.right - 34;
  ty = clamp((rc ? rc.top : paper.top + 80) + 10, top + 95, innerHeight - 130);
}
function pickWander() {
  const top = $('.bar').getBoundingClientRect().bottom;
  if (Math.random() < .25) { mode = 'rest'; modeUntil = T + 8 + Math.random() * 12; return; }
  mode = 'wander'; modeUntil = T + 6 + Math.random() * 7;
  tx = 80 + Math.random() * Math.max(10, innerWidth - 160);
  ty = top + 100 + Math.random() * Math.max(10, innerHeight - top - 230);
}
function physics() {
  T += 1 / 30;
  if (mode !== 'drag') {
    if (pinned) { tx = clamp(pinned.x, 40, innerWidth - 40); ty = clamp(pinned.y, 90, innerHeight - 70); }
    else if (mode === 'follow') followTarget();
    else if (T > modeUntil) pickWander();
    if (mode === 'follow' && !pinned && T - lastTyped > 14 && innerWidth >= 900) pickWander();
    const dx = tx - px, dy = ty - py, dist = Math.hypot(dx, dy);
    if (reduced) { px = tx; py = ty; vx = vy = 0; }
    else {
      if (dist > 26 && T >= nextJet && mode !== 'rest') {
        const push = clamp(dist * .032, 2.2, mode === 'follow' ? 8 : 5.5);
        vx += dx / dist * push; vy += dy / dist * push; jet = 1;
        nextJet = T + (mode === 'follow' ? .5 + Math.random() * .3 : .9 + Math.random() * .8);
      }
      vx += Math.sin(T * .61) * .02; vy += Math.cos(T * .47) * .02;
      const k = mode === 'rest' ? .88 : .935; vx *= k; vy *= k; px += vx; py += vy;
    }
    px = clamp(px, 40, innerWidth - 40); py = clamp(py, 90, innerHeight - 70);
  }
  const sp = Math.hypot(vx, vy);
  theta = sp > 1.1 ? lerpAngle(theta, Math.atan2(vx, -vy), .09) : lerpAngle(theta, reduced ? 0 : Math.sin(T * .5) * .1, .04);
  jet *= .9;
  if ((T - lastTyped > 8 || mode !== 'follow') && mouse && Math.hypot(mouse[0] - px, mouse[1] - py) < 420) { lookX = mouse[0]; lookY = mouse[1]; }
  const rest = mode === 'rest' || moodName === 'sleepy', glide = sp > 1.6;
  const spread = (glide ? .55 : .9) - .4 * jet + (rest ? .45 : 0) - (moodName === 'worried' ? .25 : 0);
  const curl = (rest ? 2.6 : glide ? 1 : 1.8) * (1 - .8 * jet);
  for (const a of ARMS) a.step(spread, rest ? .35 : 1, curl);
  if (T > blinkAt + .14) blinkAt = T + 2.5 + Math.random() * 3.5;
}
let swimFrame, acc = 0, lastTs = performance.now();
function loop(ts) {
  if (crit.hidden) return;
  ts = ts || performance.now();
  acc += Math.min(.1, Math.max(0, (ts - lastTs) / 1000)); lastTs = ts;
  let n = 0; while (acc >= 1 / 30 && n < 4) { physics(); acc -= 1 / 30; n++; }
  if (!n) { swimFrame = requestAnimationFrame(loop); return; }
  crit.style.transform = `translate(${(px - OX).toFixed(1)}px, ${(py - OY).toFixed(1)}px)`;
  crit.classList.toggle('flip', px < innerWidth * .42);
  placeBubble();
  render();
  if (!crit.hidden) swimFrame = requestAnimationFrame(loop);
}
addEventListener('pointermove', e => { mouse = [e.clientX, e.clientY]; }, { passive: true });
const companion = $('#companion'), portrait = $('#portrait'), message = $('#message');
const compactScreen = matchMedia('(max-width:900px)');
let roaming = store.get('roam', Boolean(pinned)), messageTimer;
function arrangeCompanion() {
  const compact = compactScreen.matches;
  const home = compact ? $('.layout') : $('.rail');
  if (companion.parentElement !== home) home.prepend(companion);
  const writing = $('.app').dataset.view === 'write';
  const wasDocked = crit.hidden;
  crit.hidden = writing && (compact || !roaming);
  if (wasDocked && !crit.hidden) { cancelAnimationFrame(swimFrame); swimFrame = requestAnimationFrame(loop); }
  portrait.hidden = !crit.hidden;
  $('#roam').textContent = roaming ? 'Dock' : 'Roam';
  $('#roam').setAttribute('aria-pressed', String(roaming));
  if (!crit.hidden) {
    lastTs = performance.now();
    px = innerWidth - 185; py = 210; theta = vx = vy = 0;
    wake();
  }
}
compactScreen.addEventListener('change', arrangeCompanion);
$('#roam').onclick = () => {
  roaming = !roaming; store.set('roam', roaming);
  if (roaming) { pinned = null; store.set('pinBody', null); }
  arrangeCompanion();
  if (roaming) say('Drag me to pin me. Double-click to swim again.');
  else { clearTimeout(messageTimer); summaryNote(); }
};
portrait.onclick = poke;
function summaryNote() {
  const flags = state.flags.length, edits = state.fixes.filter(f => !f.undone).length;
  message.dataset.tone = 'info';
  message.textContent = flags ? flags + (flags === 1 ? ' item needs' : ' items need') + ' your review. Select To check to see them.'
    : edits ? 'Review my edits in Fixes. You can undo each one.' : 'Start typing or paste a clause. I’ll check it as you write.';
}
function mood(m, ms) {
  companion.dataset.feeling = m;
  $('#feeling').textContent = ({idle:'Ready to help',fixing:'Working on it…',happy:'Nice work!',worried:'Worth a look',sleepy:'Resting'})[m] || 'Inkling';
  moodName = m; crit.dataset.mood = m;
  if (m === 'fixing') nextJet = Math.min(nextJet, T);
  if (m === 'happy' && !reduced) vy -= 3;
  clearTimeout(moodT); if (ms) moodT = setTimeout(() => mood('idle'), ms);
}
let paperBox = null, paperAt = 0;
function placeBubble() {
  // where would the note land? Never over the sheet you type on
  const now = performance.now();
  if (!paperBox || now - paperAt > 500) { const p = document.querySelector('.paper'); paperBox = p ? p.getBoundingClientRect() : null; paperAt = now; }
  let right = false, up = false;
  if (paperBox && innerWidth >= 900) {
    const w = Math.min(260, bubble.offsetWidth || 240);
    const leftEdge = px - 46 - w, rightEdge = px + 46 + w;
    const overPaperIfLeft = leftEdge < paperBox.right && px > paperBox.left;
    if (crit.classList.contains('flip')) {
      up = rightEdge > paperBox.left && px < paperBox.left && px + 46 < paperBox.right;
    } else if (overPaperIfLeft) {
      if (rightEdge < innerWidth - 8) right = true; else up = true;
    }
  }
  crit.classList.toggle('say-right', right && !up);
  crit.classList.toggle('say-up', up);
}
function say(html, tone = 'info', ms = 4200) {
  message.innerHTML = html; message.dataset.tone = tone;
  clearTimeout(messageTimer); messageTimer = setTimeout(summaryNote, ms);
  bubble.innerHTML = html; bubble.dataset.tone = tone; crit.classList.add('talk');
  clearTimeout(sayT); sayT = setTimeout(() => crit.classList.remove('talk'), ms);
}
function wake() {
  lastTyped = T;
  if (!pinned && mode !== 'drag' && mode !== 'follow') { mode = 'follow'; nextJet = T; }
  if (moodName === 'sleepy') mood('idle');
  clearTimeout(idleT); idleT = setTimeout(() => mood('sleepy'), 45000);
}
function track() {
  const rc = caretRect();
  if (rc) { lookX = rc.left; lookY = rc.top + rc.height / 2; }
}
function zap(el) {
  if (crit.hidden || !el || reduced || !el.getBoundingClientRect) return;
  const r = el.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight) return;
  const sx = px, sy = py + 18, ex = r.left + Math.min(r.width, 60) / 2, ey = r.top + r.height / 2;
  const d = document.createElement('div'); d.className = 'ink'; document.body.appendChild(d);
  const a = d.animate([
    { transform: `translate(${sx}px,${sy}px) scale(.6)`, opacity: .9 },
    { transform: `translate(${(sx + ex) / 2}px,${Math.min(sy, ey) - 50}px) scale(1.1)`, opacity: .9, offset: .5 },
    { transform: `translate(${ex}px,${ey}px) scale(.3)`, opacity: 0 }
  ], { duration: 560, easing: 'cubic-bezier(.3,.7,.4,1)' });
  a.onfinish = () => d.remove();
}
hit.addEventListener('mousedown', e => e.preventDefault());
hit.addEventListener('pointerdown', e => { e.preventDefault(); drag = { sx: e.clientX, sy: e.clientY, ox: px, oy: py, moved: false }; hit.setPointerCapture(e.pointerId); });
hit.addEventListener('pointermove', e => {
  if (!drag) return; const dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
  if (!drag.moved && Math.hypot(dx, dy) > 5) drag.moved = true;
  if (drag.moved) { mode = 'drag'; px = drag.ox + dx; py = drag.oy + dy; vx = vy = 0; }
});
hit.addEventListener('pointerup', () => {
  if (!drag) return; const moved = drag.moved; drag = null;
  if (moved) { pinned = { x: px, y: py }; store.set('pinBody', pinned); mode = 'follow'; say('I’ll stay here. Double-click me to let me roam again.'); }
  else poke();
});
hit.addEventListener('dblclick', () => { pinned = null; store.set('pinBody', null); mode = 'follow'; lastTyped = T; say('Roaming again.'); });
function poke() {
  mood(state.flags.length ? 'worried' : 'happy', 1800);
  const live = state.fixes.filter(f => !f.undone).length, risks = state.flags.filter(f => f.sev === 'risk').length, fills = state.flags.filter(f => f.sev === 'fill').length;
  const miss = state.checklist.filter(c => !c.ok).length;
  const parts = [`<b>${live}</b> fix${live === 1 ? '' : 'es'} so far`];
  if (risks) parts.push(`<b>${risks}</b> legal risk${risks === 1 ? '' : 's'}`);
  if (fills) parts.push(`<b>${fills}</b> blank${fills === 1 ? '' : 's'}`);
  if (miss) parts.push(`<b>${miss}</b> clause${miss === 1 ? '' : 's'} missing`);
  const tab = state.flags.length ? 'issues' : miss ? 'checklist' : 'fixes';
  $('[data-open="' + tab + '"]').click();
  say(parts.join(' · ') + '<span class="why">Review my notes before signing.</span>');
}
addEventListener('resize', () => { sizeCanvas(); track(); });
$('#desk').addEventListener('scroll', track, { passive: true });
addEventListener('scroll', track, { passive: true });

// Each draft has its own key so edits in another tab cannot replace the whole library.
const library = $('#library'), prefix = 'inkling.draft.';
let draftId = store.get('active', null) || nid(), saveTimer, dirty = false;
const readDraft = id => store.get('draft.' + id, null);
let currentDraft = readDraft(draftId);
let migratingLegacy = !currentDraft && Array.isArray(store.get('doc', null));
function saveDraft() {
  clearTimeout(saveTimer);
  const data = snap().blocks;
  const title = data.find(b => b.text.trim())?.text.trim().slice(0, 64) || 'Untitled draft';
  try {
    const latest = readDraft(draftId);
    if (latest?.updated !== currentDraft?.updated) draftId = nid();
    const entry = { title, blocks: data, updated: Date.now() };
    localStorage.setItem(prefix + draftId, JSON.stringify(entry));
    currentDraft = entry;
    localStorage.setItem('inkling.active', JSON.stringify(draftId));
    if (migratingLegacy) { localStorage.removeItem('inkling.doc'); migratingLegacy = false; }
    dirty = false;
    $('#draftStatusLocal').textContent = 'Saved locally';
    return true;
  } catch {
    $('#draftStatusLocal').textContent = 'Unsaved · Export a copy';
    return false;
  }
}
function scheduleSave() {
  dirty = true;
  $('#draftStatusLocal').textContent = 'Saving…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveDraft, 450);
}
addEventListener('pagehide', () => { if (dirty) saveDraft(); });
function beginDraft() {
  if ((dirty || !currentDraft) && !saveDraft()) {
    toast('Storage unavailable. Export this draft before switching.');
    return false;
  }
  draftId = nid(); currentDraft = null;
  state.srvSug?.clear();
  state.srvDoc = [];
  state.docContract = false;
  state.flash.clear();
  for (const status of ['#reviewStatus', '#draftStatus', '#redraftStatus', '#askClause']) {
    const field = $(status);
    if (field && 'value' in field) field.value = '';
    else if (field) field.textContent = '';
  }
  clearTimeout(commitT); hist = []; hi = -1;
  state.sweeping = false;
  clearTimeout(messageTimer); mood('idle');
  return true;
}
function listDrafts() {
  const list = $('#draftList');
  list.replaceChildren();
  const query = $('#findDraft').value.trim().toLowerCase();
  const entries = Object.keys(localStorage).filter(k => k.startsWith(prefix))
    .map(k => k.slice(prefix.length)).map(id => ({id, ...readDraft(id)}))
    .filter(d => d.blocks && d.title.toLowerCase().includes(query))
    .sort((a,b) => b.updated - a.updated);
  for (const d of entries) {
    const row = document.createElement('div');
    const active = d.id === draftId;
    row.innerHTML = '<button class="draftOpen"><strong></strong><small></small></button>';
    row.querySelector('strong').textContent = d.title;
    row.querySelector('small').textContent = (active ? 'Current · ' : '') + new Date(d.updated).toLocaleString();
    row.firstChild.onclick = () => {
      if (active) return library.close();
      if (!readDraft(d.id)) return listDrafts();
      if (dirty && !saveDraft()) return;
      store.set('active', d.id);
      location.reload();
    };
    if (!active) {
      const remove = document.createElement('button');
      remove.className = 'btn small';
      remove.textContent = 'Delete';
      remove.onclick = () => {
        if (confirm('Delete “' + d.title + '” from this browser?')) {
          localStorage.removeItem(prefix + d.id); listDrafts();
        }
      };
      row.append(remove);
    }
    list.append(row);
  }
  if (!entries.length) list.textContent = 'No matching drafts.';
}
$('#findDraft').oninput = listDrafts;
$('#draftLibrary').onclick = () => {
  if ((dirty || !currentDraft) && !saveDraft()) return toast('Local storage unavailable. Export a copy.');
  $('#findDraft').value = '';
  listDrafts(); library.showModal();
};
$('#forkDraft').onclick = () => {
  if (!beginDraft()) return;
  state.fixes = []; renderFixes();
  commit(); scheduleSave(); library.close();
  toast('Editing a separate copy. Change the first line to rename it.');
};
function delayedSweep(ms) {
  const id = draftId;
  setTimeout(() => { if (draftId === id) sweep(); }, ms);
}

function loadLines(lines) {
  loadBlocks(lines.map(text => ({text})));
}

function loadBlocks(list) {
  docEl.replaceChildren();
  for (const item of list.length ? list : [{text:''}]) {
    const p = document.createElement('p');
    p.dataset.id = nid();
    if (item.set) p.dataset.set = item.set;
    p.textContent = item.text;
    docEl.appendChild(p);
  }
  state.seenRisk.clear();
  Object.assign(state, {
    fixes: [], flags: [], review: [], flagSig: '', termKey: null, terms: [],
    termRules: [], undefinedTerms: [], activeId: null, docContract: false
  });
  buildTerms();
  renderFixes();
  renderReview();
  classify();
  renderAll();
  updateBlank();
}

/* ---------- whole-draft review and clause requests ---------- */
$('#reviewBtn').addEventListener('click', async () => {
  const requestedDraft = draftId;
  const st = $('#reviewStatus');
  if (!sampleFn) { claudeOff(); return; }
  const text = plainText();
  if (text.trim().length < 120) { st.textContent = 'Write a little more first.'; return; }
  $('#reviewBtn').disabled = true; st.textContent = 'Claude is reading your draft. This takes about half a minute.';
  mood('fixing', 0); say('Reading the whole draft with Claude…');
  const prompt = `You are a senior Indian contracts lawyer reviewing a draft. Indian law applies unless the draft says otherwise. Find concrete legal and drafting errors: unenforceable or void terms (Indian Contract Act 1872 and other statutes), missing protections inside clauses that exist, ambiguous wording, inconsistent defined terms or party names, wrong statute names or years, broken cross-references, and grammar. Ignore placeholders in [brackets] and do not repeat purely stylistic preferences.

Reply with ONLY a JSON array (at most 12 items, most serious first) of objects:
{"quote": "exact text copied verbatim from the draft, 5 to 220 characters, from a single paragraph", "replacement": "the corrected text to put in its place, or null if the drafter must decide", "type": "error" | "risk" | "style", "reason": "one plain sentence", "law": "short statute or case reference, or empty string"}

Example: [{"quote":"shall be paid within a reasonable time","replacement":"shall be paid within thirty (30) days of receipt of a valid invoice","type":"risk","reason":"An undefined payment period invites disputes.","law":""}]

DRAFT:
<<<
${text.slice(0, 60000)}
>>>`;
  try {
    const res = await sampleFn.json(prompt, { modelTier: 'default' });
    if (requestedDraft !== draftId) return;
    if (text !== plainText()) {
      st.textContent = 'The draft changed during review. Run the review again for the current wording.';
      mood('idle');
      return;
    }
    const items = Array.isArray(res) ? res : (res && Array.isArray(res.issues) ? res.issues : []);
    state.review = items.filter(x => x && typeof x.quote === 'string' && x.quote.trim().length > 2).slice(0, 15).map((x, i) => ({ ...x, rid: 'r' + i, applied: false }));
    st.textContent = state.review.length ? `${state.review.length} suggestion${state.review.length === 1 ? '' : 's'} from Claude.` : 'Claude found nothing further to change.';
    renderReview(); mood(state.review.length ? 'worried' : 'happy', 2500);
    say(state.review.length ? `Claude found <b>${state.review.length}</b> more things. They’re in “Ask Claude”.` : 'Claude found nothing further. Nice draft.');
  } catch (e) { if (requestedDraft === draftId) { sampleErr(e, st); mood('idle'); } }
  finally { if (sampleFn) $('#reviewBtn').disabled = false; }
});
function findQuote(q) {
  const norm = s => s.replace(/[“”]/g, '"').replace(/[‘’]/g, "'");
  for (const b of blocks()) { const t = textOf(b); let i = t.indexOf(q); if (i < 0) i = norm(t).indexOf(norm(q)); if (i >= 0) return { b, i, len: q.length }; }
  return null;
}
function renderReview() {
  const lab = { error: ['Error', 'risk'], risk: ['Risk', 'check'], style: ['Style', 'fill'] };
  $('#reviewList').innerHTML = state.review.map(x => { const [l, c] = lab[x.type] || lab.error; return `<li class="card${x.applied ? ' undone' : ''}">
    <div class="row"><span class="chip sev-${c}">${l}</span>${x.applied ? '<time>Applied</time>' : ''}</div>
    <div class="quote">${esc(short(x.quote))}</div>
    ${x.replacement != null && x.replacement !== '' ? `<div class="repl">${esc(x.replacement)}</div>` : x.replacement === '' ? '<div class="repl">Delete this text</div>' : ''}
    <p class="why">${esc(x.reason || '')}</p>${x.law ? `<p class="law">${esc(x.law)}</p>` : ''}
    <div class="acts"><button class="link" data-rshow="${x.rid}">Show in draft</button>${x.replacement != null && !x.applied ? `<button class="link" data-rapply="${x.rid}">Apply</button>` : ''}</div></li>`; }).join('');
}
$('#reviewList').addEventListener('click', e => {
  const id = e.target.dataset.rshow || e.target.dataset.rapply; if (!id) return;
  const x = state.review.find(r => r.rid === id); if (!x) return;
  const hit = findQuote(x.quote);
  if (!hit) { toast('That text has changed since the review.'); return; }
  if (e.target.dataset.rshow) { hit.b.scrollIntoView({ block: 'center', behavior: reduced ? 'auto' : 'smooth' }); docEl.focus(); selectIn(hit.b, hit.i, hit.i + hit.len); return; }
  commit();
  const t = textOf(hit.b); const rep = String(x.replacement);
  hit.b.textContent = (t.slice(0, hit.i) + rep + t.slice(hit.i + hit.len)).replace(/ {2,}/g, ' ');
  classify(); renderBlock(hit.b, [rep]);
  report([{ ruleId: 'claude', group: 'claude', before: x.quote, after: rep || '(deleted)', why: x.reason || 'Claude review', key: 'claude|' + x.quote.toLowerCase(), noUndo: true }], hit.b);
  x.applied = true; renderReview(); commit(); analyse(); scheduleSave();
});
$('#draftBtn').addEventListener('click', async () => {
  const requestedDraft = draftId;
  const st = $('#draftStatus'), ask = $('#askClause').value.trim();
  if (!sampleFn) { claudeOff(); return; }
  if (ask.length < 6) { st.textContent = 'Describe the clause in a few words first.'; return; }
  $('#draftBtn').disabled = true; st.textContent = 'Drafting…'; mood('fixing', 0); say('Drafting that clause with Claude…');
  const titleB = blocks().find(b => b.dataset.kind === 't');
  const prompt = `Draft one clause for a contract governed by Indian law.
Request: ${ask}
Contract title: ${titleB ? textOf(titleB).trim() : 'Agreement'}
Defined terms already used (use them exactly, capitalised): ${state.terms.join(', ') || 'Agreement, Party, Parties'}
Style: use "shall" for obligations; write numbers as words with figures, e.g. thirty (30) days; amounts as INR 1,00,000 (Indian Rupees One Lakh only); keep it enforceable under the Indian Contract Act, 1872 (for example, no post-termination non-compete). Use [brackets] for facts the drafter must supply.
Reply with ONLY JSON: {"heading": "short heading", "paragraphs": ["each sub-clause as its own string; lettered items start with (a), (b) ..."]}`;
  try {
    const res = await sampleFn.json(prompt, { modelTier: 'default', cache: false });
    if (requestedDraft !== draftId) return;
    const paras = Array.isArray(res && res.paragraphs) ? res.paragraphs.filter(p => typeof p === 'string' && p.trim()) : [];
    if (!paras.length) throw { code: 'invalid_json' };
    const list = [{ set: 'h', text: String(res.heading || 'Additional Terms').trim() }].concat(paras.map(p => /^\s*\(([a-z]{1,4})\)\s*/i.test(p) ? { set: 's', text: p.replace(/^\s*\([a-z]{1,4}\)\s*/i, '') } : { set: 'c', text: p.trim() }));
    insertBlocks(list, 'beforeSig');
    st.textContent = 'Inserted above the signatures.'; $('#askClause').value = '';
    say(`Added <b>${esc(list[0].text)}</b>. Check the [brackets].`);
  } catch (e) { if (requestedDraft === draftId) { sampleErr(e, st); mood('idle'); } }
  finally { if (sampleFn) $('#draftBtn').disabled = false; }
});
