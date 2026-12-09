// Records the Inkling web editor being used, with an injected caption bar and pointer (overlays only; the
// product itself is not modified). Usage: node record.js [--dry]   (--dry: no video, prints what the editor did)
// Video: Chromium's screencast driven from Playwright (the same frames Playwright's recordVideo uses), saved as
// high-quality JPEG frames with their real timestamps, so make.sh can encode a sharp H.264 MP4 instead of
// recordVideo's low-bitrate VP8. Writes .frames/ (30 fps JPEG sequence), timeline.json and stills/.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const EDITOR = process.env.INKLING_EDITOR || 'file:///home/user/Inkling/web/index.html';
const OUT = __dirname;
const DRY = process.argv.includes('--dry');
const W = 1920, H = 1080;

let seed = 7;
const rand = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };

const OVERLAY = `
(() => {
  const css = document.createElement('style');
  css.textContent = \`
  #demo-cap{position:fixed;left:50%;bottom:36px;transform:translate(-50%,12px);z-index:2147483000;max-width:1100px;
    background:rgba(16,24,30,.92);color:#F3F6F7;border-radius:14px;padding:16px 26px 17px;font:500 25px/1.35 Figtree,system-ui,sans-serif;
    box-shadow:0 10px 34px rgba(0,0,0,.28);opacity:0;transition:opacity .35s,transform .35s;pointer-events:none;text-align:center}
  #demo-cap.on{opacity:1;transform:translate(-50%,0)}
  #demo-cap b{color:#94E7D9;font-weight:700}
  #demo-cap small{display:block;font-size:17px;color:#A9B8C3;margin-top:4px;font-weight:500}
  #demo-tag{position:fixed;left:24px;bottom:24px;z-index:2147483000;font:600 13px/1 Figtree,system-ui,sans-serif;letter-spacing:.06em;
    text-transform:uppercase;color:#5A6875;background:rgba(255,255,255,.85);border:1px solid #D1D9DF;border-radius:999px;padding:7px 12px;pointer-events:none}
  #demo-card{position:fixed;inset:0;z-index:2147483100;background:#0F1A20;color:#F3F6F7;display:grid;place-items:center;opacity:0;
    transition:opacity .5s;pointer-events:none;font-family:Figtree,system-ui,sans-serif}
  #demo-card.on{opacity:1}
  #demo-card .in{max-width:1180px;padding:0 60px}
  #demo-card h1{font:700 84px/1 Caveat,cursive;margin:0 0 18px;color:#94E7D9}
  #demo-card p{font-size:34px;line-height:1.4;margin:0 0 14px;font-weight:500}
  #demo-card small{display:block;font-size:22px;color:#A9B8C3;margin-top:26px;line-height:1.45}
  #demo-card ul{list-style:none;padding:0;margin:8px 0 0;font-size:31px;line-height:1.65}
  #demo-card li::before{content:'';display:inline-block;width:12px;height:12px;border-radius:50%;background:#23AC9C;margin-right:18px;vertical-align:middle}
  #demo-ptr{position:fixed;left:0;top:0;z-index:2147483050;width:28px;height:28px;pointer-events:none;opacity:0;
    transition:transform .75s cubic-bezier(.3,.7,.2,1),opacity .3s}
  #demo-ptr.on{opacity:1}
  #demo-ptr.click::after{content:'';position:absolute;left:-14px;top:-14px;width:30px;height:30px;border-radius:50%;border:3px solid #23AC9C;animation:dping .5s ease-out}
  @keyframes dping{from{transform:scale(.3);opacity:1}to{transform:scale(1.4);opacity:0}}
  \`;
  document.head.appendChild(css);
  const cap = document.createElement('div'); cap.id = 'demo-cap'; document.body.appendChild(cap);
  const tag = document.createElement('div'); tag.id = 'demo-tag'; tag.textContent = 'Live recording · Inkling web editor'; document.body.appendChild(tag);
  const card = document.createElement('div'); card.id = 'demo-card'; card.innerHTML = '<div class="in"></div>'; document.body.appendChild(card);
  const ptr = document.createElement('div'); ptr.id = 'demo-ptr';
  ptr.innerHTML = '<svg viewBox="0 0 24 24" width="28" height="28"><path d="M3 2l7.5 19 2.6-7.6L21 11z" fill="#1B2530" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  document.body.appendChild(ptr);
  window.__cap = (html) => { if (!html) { cap.classList.remove('on'); return; } cap.innerHTML = html; cap.classList.add('on'); };
  window.__card = (html) => { if (!html) { card.classList.remove('on'); return; } card.firstChild.innerHTML = html; card.classList.add('on'); };
  window.__ptr = (x, y, show = true) => { ptr.classList.toggle('on', show); ptr.style.transform = 'translate(' + x + 'px,' + y + 'px)'; };
  window.__ping = () => { ptr.classList.remove('click'); void ptr.offsetWidth; ptr.classList.add('click'); };
})();`;

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({
    viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light'
  });
  const page = await ctx.newPage();
  const FR = path.join(OUT, '.frames');
  const frames = [];
  if (!DRY) {
    fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
    fs.mkdirSync(path.join(OUT, 'stills'), { recursive: true });
    const cdp = await ctx.newCDPSession(page);
    cdp.on('Page.screencastFrame', f => {  // keep frames in memory; written out after the run
      cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {});
      frames.push({ data: f.data, ts: f.metadata.timestamp });
    });
    await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: W, maxHeight: H, everyNthFrame: 1 });
  }
  const tStart = Date.now();
  const log = [];
  page.on('pageerror', e => log.push('pageerror: ' + e.message));
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') log.push('console.' + m.type() + ': ' + m.text()); });

  await page.goto(EDITOR);
  await page.evaluate(OVERLAY);
  await page.evaluate(() => window.__card('<h1>Inkling</h1><p>A drafting assistant for Indian contracts.</p><small>Live screen recording of the web editor. Every change you will see is made by the product while the text is typed.</small>'));
  // Wait for the grammar engine (Harper) and the sample-draft animation to settle, behind the title card.
  await page.waitForFunction(() => document.documentElement.dataset.grammar, null, { timeout: 30000 });
  const grammar = await page.evaluate(() => document.documentElement.dataset.grammar);
  await page.waitForTimeout(4500);
  await page.click('#newBtn');
  await page.waitForTimeout(1500);

  const t0 = (Date.now() - tStart) / 1000 - 3.0;   // keep the last 3 s of the title card in the cut
  const now = () => +((Date.now() - tStart) / 1000 - t0).toFixed(2);
  const still = async name => { if (!DRY) await page.screenshot({ path: path.join(OUT, 'stills', name + '.png') }); };
  const timeline = [];
  const mark = (id, what) => { timeline.push({ t: now(), id, what }); };
  const wait = ms => page.waitForTimeout(ms);
  const cap = html => page.evaluate(h => window.__cap(h), html);

  async function type(text, base = 62) {
    for (const ch of text) {
      await page.keyboard.type(ch);
      let d = base * (0.55 + rand() * 0.9);
      if (ch === ' ' && rand() < 0.10) d += 120 + rand() * 180;
      if (/[,.;)]/.test(ch)) d += 110 + rand() * 140;
      await wait(d);
    }
  }
  async function pointAt(sel, opts = {}) {
    const box = await page.locator(sel).first().boundingBox();
    const x = box.x + (opts.dx ?? box.width / 2), y = box.y + (opts.dy ?? box.height / 2);
    await page.evaluate(([x, y]) => window.__ptr(x, y), [x, y]);
    await wait(850);
    return [x, y];
  }
  async function clickAt(sel, opts) {
    const [x, y] = await pointAt(sel, opts);
    await page.evaluate(() => window.__ping());
    await page.mouse.click(x, y);
    await wait(300);
  }
  async function caretToEnd() {
    await page.evaluate(() => { const b = blocks().at(-1); docEl.focus(); setCaret(b, textOf(b).length); });
  }

  await page.evaluate(() => window.__ptr(1000, 600, false));
  await page.evaluate(() => window.__card(''));
  await wait(900);

  // (a) a messy rent clause becomes a clean one as you type
  mark('a', 'messy rent clause tidied as you type');
  await cap('Type a rough draft. Inkling redrafts it <b>as you type</b>.');
  await caretToEnd();
  await type('leave and licence agreement', 48);
  await page.keyboard.press('Enter'); await wait(500);
  await type('This agreement is made on 01/05/2026 between Asha Rao (the "Licensor") and Vikram Shah (the "Licensee").', 38);
  await wait(700);
  await page.keyboard.press('Enter'); await wait(400);
  await cap('<b>Dates</b> read day-first · <b>defined terms</b> picked up and capitalised');
  await type('the licensee will pay a monthly licence fee of Rs 50000 by the 5th of each month, ', 44);
  await cap('<b>“shall”</b> for a party’s duty · <b>INR</b> in words and figures · <b>thirty (30) days</b>');
  await type('and the licensee must give 30 days notice before vacating the premisses.', 44);
  await wait(1300);
  await still('01-rent-clause');
  await wait(900);
  await page.keyboard.press('Enter'); await wait(300);

  // (b) a casual line stays untouched
  mark('b', 'casual sentence left alone');
  await cap('An everyday sentence is not contract language. <b>Nothing is changed.</b>');
  await type('I will call you tomorrow about the draft.', 51);
  await wait(2400);
  await page.keyboard.press('Enter'); await wait(300);

  // (c) a condition keeps "will"
  mark('c', 'condition keeps will');
  await cap('A condition binds no one, so <b>“will” stays</b>. “Shall” is only for duties.');
  await type('If the Buyer will not pay, the Seller may cancel the order.', 49);
  await wait(2400);
  await still('02-will-kept');
  await page.keyboard.press('Enter'); await wait(300);

  // (d) a risky non-compete gets a red note in "To check"
  mark('d', 'non-compete flagged under s.27');
  await cap('Now a non-compete that runs <b>after</b> the contract ends…');
  await type('the licensee shall not run any competing business for 2 years after termination of this agreement.', 42);
  await wait(1400);
  await cap('…is generally void in India (<b>s.27, Indian Contract Act</b>). It goes to <b>To check</b>.');
  await clickAt('#tab-issues');
  await wait(2200);
  await still('03-noncompete-risk');
  await wait(1200);

  // (e) the Fixes panel, and one Ctrl+Z
  mark('e', 'Fixes panel and Ctrl+Z undo');
  await cap('Every change is listed with <b>what changed and why</b>.');
  await clickAt('#tab-fixes');
  await wait(900);
  await pointAt('#doc', { dy: 40 });
  await page.evaluate(() => window.__ptr(0, 0, false));
  await caretToEnd();
  await page.keyboard.press('Enter'); await wait(300);
  await type('The Licensee shall pay the electricity bill within 7 days ', 47);
  await wait(1700);
  mark('e2', 'Ctrl+Z');
  await cap('Prefer your wording? <b>Ctrl+Z</b> undoes a fix, and Inkling won’t repeat it.');
  await wait(900);
  await page.keyboard.press('Control+z');
  await wait(1600);
  await still('04-undo');
  await type('of receiving it.', 52);
  await wait(1000);
  await still('05-fixes-panel');
  await page.evaluate(() => document.querySelector('[data-panel="fixes"]').scrollTo({ top: 1500, behavior: 'smooth' }));
  await wait(2400);
  await page.evaluate(() => document.querySelector('[data-panel="fixes"]').scrollTo({ top: 0, behavior: 'smooth' }));
  await wait(1600);
  await cap('');
  mark('end', 'closing card');
  await page.evaluate(() => window.__card('<h1>Inkling</h1><ul><li>Drafts the way a senior Indian advocate would, as you type</li><li>Tells a duty from a condition or a chat message</li><li>Flags legal risk under Indian law</li><li>Explains every change; every change can be undone</li></ul><small>Offline drafting rules and grammar engines · web editor and Windows app (Word, PDFs) · optional Claude redrafting</small>'));
  await wait(4000);
  const tEnd = now();

  const result = await page.evaluate(() => ({
    doc: blocks().map(b => textOf(b)),
    fixes: state.fixes.map(f => ({ group: f.group, before: f.before, after: f.after, why: f.why, undone: !!f.undone })),
    flags: state.flags.map(f => ({ sev: f.sev, title: f.title, match: f.match }))
  }));
  await page.close();
  await ctx.close(); await browser.close();
  if (!DRY) {  // resample to a steady 30 fps: for each tick, the newest frame shown by then (repeats are hard links)
    const a = tStart / 1000 + t0, n = Math.round(tEnd * 30);
    let j = -1, last = -2, lastFile = null;
    for (let k = 0; k < n; k++) {
      const t = a + k / 30;
      while (j + 1 < frames.length && frames[j + 1].ts <= t) j++;
      const i = Math.max(j, 0), file = path.join(FR, String(k).padStart(6, '0') + '.jpg');
      if (i === last) fs.linkSync(lastFile, file);
      else fs.writeFileSync(file, Buffer.from(frames[i].data, 'base64'));
      last = i; lastFile = file;
    }
  }
  const info = { editor: EDITOR, grammarEngine: grammar, duration: tEnd, frames: frames.length, fps: +(frames.length / ((frames.at(-1)?.ts ?? 0) - (frames[0]?.ts ?? 0) || 1)).toFixed(1), timeline, result, log };
  fs.writeFileSync(path.join(OUT, DRY ? 'timeline.dry.json' : 'timeline.json'), JSON.stringify(info, null, 2));
  console.log(JSON.stringify(info, null, 2));
})();
