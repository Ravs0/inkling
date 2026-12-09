// Second clip: upload a messy contract PDF to the hosted Inkling app (cloud/, still in development) and get the
// corrected PDF back. The before/after pages shown at the end are rendered with pdftoppm from the original fixture
// and from the exact file the app returned for download. Usage: INKLING_APP=http://127.0.0.1:8791/ node record-pdf.js
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { OVERLAY } = require('./overlay');

const APP = process.env.INKLING_APP || 'http://127.0.0.1:8791/';
const PDF = path.resolve(__dirname, '../../desktop/tests/fixtures/leave-and-licence.pdf');
const OUT = __dirname, FR = path.join(OUT, '.frames-pdf'), TMP = path.join(OUT, '.pdf-tmp');
const W = 1920, H = 1080;

const COMPARE_CSS = `
#cmp{position:fixed;inset:0;z-index:2147482900;background:#E3E9ED;display:grid;grid-template-columns:1fr 1fr;gap:36px;padding:28px 60px 130px;opacity:0;transition:opacity .5s;font-family:Figtree,system-ui,sans-serif}
#cmp.on{opacity:1}
#cmp .col{display:grid;grid-template-rows:auto 1fr;gap:10px;min-height:0}
#cmp h2{margin:0;font:700 20px/1.2 Figtree,system-ui,sans-serif;color:#1B2530}
#cmp h2 span{font-weight:500;color:#5A6875;font-size:16px;margin-left:8px}
#cmp .win{overflow:hidden;border-radius:6px;box-shadow:0 1px 2px rgba(20,40,50,.06),0 8px 28px rgba(20,40,50,.12);background:#fff;min-height:0}
#cmp img{display:block;width:100%;transition:transform 5s ease-in-out}`;

function render(pdf, prefix) {  // both pages, 860 px wide, stacked into one tall data: URI image each
  execFileSync('pdftoppm', ['-png', '-scale-to-x', '860', '-scale-to-y', '-1', pdf, path.join(TMP, prefix)]);
  return fs.readdirSync(TMP).filter(f => f.startsWith(prefix + '-')).sort().map(f => 'data:image/png;base64,' + fs.readFileSync(path.join(TMP, f)).toString('base64'));
}

(async () => {
  fs.rmSync(TMP, { recursive: true, force: true }); fs.mkdirSync(TMP, { recursive: true });
  fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
  fs.mkdirSync(path.join(OUT, 'stills'), { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light', acceptDownloads: true });
  const page = await ctx.newPage();
  const log = [];
  page.on('pageerror', e => log.push('pageerror: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') log.push('console.error: ' + m.text()); });
  const frames = [];
  const cdp = await ctx.newCDPSession(page);
  cdp.on('Page.screencastFrame', f => { cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {}); frames.push({ data: f.data, ts: f.metadata.timestamp }); });
  const health = await (await fetch(new URL('/api/health', APP))).json();
  await page.goto(APP);
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: W, maxHeight: H });
  await page.evaluate(OVERLAY);
  await page.evaluate(css => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); }, COMPARE_CSS);
  await page.evaluate(() => { document.getElementById('demo-tag').textContent = 'Live recording · hosted Inkling (in development)'; });
  await page.evaluate(() => window.__card('<h1>Fix a PDF</h1><p>Upload a messy contract PDF. Get the corrected PDF back, in the same layout.</p><small>Hosted version of Inkling (in development), running the full desktop engine on the server.</small>'));
  await page.waitForTimeout(3500);
  const t0 = Date.now() / 1000 - 3.0;
  const now = () => +(Date.now() / 1000 - t0).toFixed(2);
  const timeline = [], mark = (id, what) => timeline.push({ t: now(), id, what });
  const wait = ms => page.waitForTimeout(ms), cap = h => page.evaluate(x => window.__cap(x), h);
  const still = name => page.screenshot({ path: path.join(OUT, 'stills', name + '.png') });
  async function pointAt(sel) {
    const b = await page.locator(sel).first().boundingBox(); const x = b.x + b.width / 2, y = b.y + b.height / 2;
    await page.evaluate(([x, y]) => window.__ptr(x, y), [x, y]); await wait(850); return [x, y];
  }
  await page.evaluate(() => window.__ptr(1300, 500, false));
  await page.evaluate(() => window.__card('')); await wait(800);

  mark('upload', 'upload the PDF');
  await cap('A rough licence agreement PDF: <b>Rs 45000</b>, <b>01/04/2026</b>, “will pay”, “a interest”…');
  const [x, y] = await pointAt('#uploadBtn');
  await wait(1200);
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), (async () => { await page.evaluate(() => window.__ping()); await page.mouse.click(x, y); })()]);
  await chooser.setFiles(PDF);
  await page.evaluate(() => window.__ptr(0, 0, false));
  await page.waitForSelector('#upDownload', { timeout: 90000 });
  mark('result', 'what changed');
  await cap('Back in about a second: <b>every change listed</b>, and the legal points to check.');
  await wait(3200);
  await still('07-pdf-upload-result');
  await wait(1500);
  await cap('Download the corrected PDF.');
  const [dx, dy] = await pointAt('#upDownload');
  const [dl] = await Promise.all([page.waitForEvent('download'), (async () => { await page.evaluate(() => window.__ping()); await page.mouse.click(dx, dy); })()]);
  const fixed = path.join(TMP, 'fixed.pdf'); await dl.saveAs(fixed);
  const before = render(PDF, 'before'), after = render(fixed, 'after');
  await wait(500);
  const [cx, cy] = await pointAt('#upClose');
  await page.evaluate(() => window.__ping()); await page.mouse.click(cx, cy);
  await page.evaluate(() => window.__ptr(0, 0, false));

  mark('compare', 'before / after pages');
  await page.evaluate(([b, a, name]) => {
    const c = document.createElement('div'); c.id = 'cmp';
    c.innerHTML = `<div class="col"><h2>Before <span>leave-and-licence.pdf</span></h2><div class="win"><img id="cmpB" src="${b[0]}"></div></div>
                   <div class="col"><h2>After <span>${name}, as downloaded</span></h2><div class="win"><img id="cmpA" src="${a[0]}"></div></div>`;
    document.body.appendChild(c); requestAnimationFrame(() => c.classList.add('on'));
  }, [before, after, dl.suggestedFilename()]);
  await cap('Same layout and fonts. <b>Only paragraphs that needed a fix</b> are re-set.');
  await wait(4500);
  await still('08-pdf-before-after');
  await page.evaluate(() => { for (const id of ['cmpB', 'cmpA']) document.getElementById(id).style.transform = 'translateY(-34%)'; });
  await cap('Table amounts stay as figures. Points to check become <b>PDF comments</b>.');
  await wait(5600);
  await cap('');
  mark('end', 'closing card');
  await page.evaluate(() => window.__card('<h1>Inkling</h1><p>Contract PDFs corrected in place: layout, fonts, clause numbers, tables and signatures kept.</p><small>The same engine runs in the Windows app (Ctrl+Alt+F on an open PDF).</small>'));
  await wait(3800);
  const tEnd = now();
  await cdp.send('Page.stopScreencast').catch(() => {});
  await ctx.close(); await browser.close();
  const n = Math.round(tEnd * 30); let j = -1, last = -2, lastFile = null;
  for (let k = 0; k < n; k++) {
    const t = t0 + k / 30; while (j + 1 < frames.length && frames[j + 1].ts <= t) j++;
    const i = Math.max(j, 0), file = path.join(FR, String(k).padStart(6, '0') + '.jpg');
    if (i === last) fs.linkSync(lastFile, file); else fs.writeFileSync(file, Buffer.from(frames[i].data, 'base64'));
    last = i; lastFile = file;
  }
  fs.copyFileSync(fixed, path.join(OUT, 'pdf-after-hosted-app.pdf'));
  fs.rmSync(TMP, { recursive: true, force: true });
  const info = { app: APP, engines: health.engines, duration: tEnd, frames: frames.length, timeline, log };
  fs.writeFileSync(path.join(OUT, 'timeline-pdf.json'), JSON.stringify(info, null, 2));
  console.log(JSON.stringify(info, null, 2));
})();
