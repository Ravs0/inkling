// End to end in a real browser: start the server (and a stand-in for Claude), sign in, type a messy clause and watch
// the server's corrections land, redraft with "Claude", upload a PDF and a Word file and download the corrected
// files, export .docx, and take screenshots at desktop and phone width in light and dark.
//
//   node tests/e2e.js [screenshot folder]          (from the cloud folder; needs Node's playwright and python3)
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path'), net = require('net');

const CLOUD = path.resolve(__dirname, '..'), ROOT = path.dirname(CLOUD);
const OUT = path.resolve(process.argv[2] || path.join(os.tmpdir(), 'inkling-e2e'));
fs.mkdirSync(OUT, { recursive: true });
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'inkling-e2e-'));
const results = [];
const ok = (name, cond, extra = '') => { results.push([name, !!cond, extra]); console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${extra ? '  (' + extra + ')' : ''}`); };
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const port = await freePort(), cport = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const fake = spawn('python3', [path.join(__dirname, 'fake_claude.py'), String(cport)], { cwd: WORK, stdio: 'inherit' });
  const env = Object.assign({}, process.env, { INKLING_DB: path.join(WORK, 'licences.db'), ADMIN_PASSWORD: 'e2e-admin', DEMO_MODE: '0',
    ANTHROPIC_API_KEY: 'test-key', ANTHROPIC_BASE_URL: `http://127.0.0.1:${cport}`, INKLING_WORK: path.join(WORK, 'files') });
  const srv = spawn('python3', ['-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', String(port), '--no-access-log'], { cwd: CLOUD, env, stdio: 'inherit' });
  const stop = () => { try { srv.kill(); } catch (e) {} try { fake.kill(); } catch (e) {} };
  process.on('exit', stop);
  let browser;
  try {
    // ---- the server comes up and answers while the models load
    let h = null; const t0 = Date.now();
    while (Date.now() - t0 < 120000) { try { h = await (await fetch(base + '/api/health')).json(); if (h.engines.ready) break; } catch (e) {} await sleep(300); }
    ok('server ready with the full engine', h && h.engines.ready && h.engines.neural && h.engines.parser && h.engines.grammar, `${((Date.now() - t0) / 1000).toFixed(1)} s to load`);
    const key = (await (await fetch(base + '/api/admin/licences', { method: 'POST', headers: { 'X-Admin-Password': 'e2e-admin', 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'Iyer & Rao Advocates', daily: 50 }) })).json()).key;
    ok('licence key created through the admin API', /^INK-/.test(key));

    // a Word file to upload
    const docx = path.join(WORK, 'Licence draft.docx');
    execFileSync('python3', ['-c', `from docx import Document
d = Document()
for p in ["leave and licence aggreement", "This agreement is made on 01/04/2026 at Pune.", 'Ravi Kumar (the "Licensee").', "Payment",
          "the licensee will pay Rs 45000 per month within 7 days.", "Dispute Resolution", "any dispute shall be referred to arbitation."]:
    d.add_paragraph(p)
d.save(${JSON.stringify(docx)})`]);

    browser = await chromium.launch({channel: process.env.INKLING_BROWSER});
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true, colorScheme: 'light' });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => { console.error(e); errors.push('pageerror: ' + e.message); });
    page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource: the server responded with a status of 401/.test(m.text())) errors.push(m.text()); });
    let proofCalls = 0; page.on('request', r => { if (r.url().endsWith('/api/proofread')) proofCalls++; });
    let thirdParty = []; page.on('request', r => { const u = r.url(); if (!u.startsWith(base) && !u.startsWith('data:') && !u.startsWith('blob:') && !/fonts\.(googleapis|gstatic)\.com/.test(u)) thirdParty.push(u); });

    // ---- sign in
    await page.goto(base + '/');
    await page.waitForSelector('#signin:not([hidden])', { timeout: 10000 });
    ok('sign-in screen shown without a key', await page.isVisible('#signinKey'));
    await page.screenshot({ path: path.join(OUT, 'signin-desktop-light.png') });
    ok('no proof requests before sign-in', proofCalls === 0);
    await page.fill('#signinKey', 'INK-WRONG-KEY');
    await page.click('#signinGo');
    await page.waitForFunction(() => document.querySelector('#signinErr').textContent.length > 0);
    ok('a wrong key is refused with a message', /isn.t valid/.test(await page.textContent('#signinErr')));
    await page.fill('#signinKey', key);
    await page.click('#signinGo');
    await page.waitForSelector('#signin', { state: 'hidden', timeout: 10000 });
    ok('signed in', (await page.textContent('#acctName')).includes('Iyer'));
    await page.waitForFunction(() => document.querySelector('#metaEngine').dataset.tone === 'on', null, { timeout: 30000 });
    ok('page shows the full engine', (await page.textContent('#metaEngine')) === 'Full engine');
    // the sample sweep, then the server's deep pass over the whole document
    await page.waitForFunction(() => /and shall deliver/.test(document.querySelector('#doc').textContent), null, { timeout: 90000 }).catch(() => {});
    const sampleText = await page.evaluate(() => [...document.querySelectorAll('#doc > p')].map(p => p.textContent).join('\n'));
    ok('sample tidied by the server (second "will" in the Services clause)', /shall provide the Services with best efforts and shall deliver/.test(sampleText));
    await page.screenshot({ path: path.join(OUT, 'editor-desktop-light.png') });

    // ---- type a messy clause and a casual line on a fresh page
    await page.click('#newBtn');
    await page.click('#doc');
    const typeLine = async (s) => { await page.keyboard.type(s, { delay: 12 }); };
    await typeLine('Leave and Licence Agreement'); await page.keyboard.press('Enter');
    await typeLine('Ravi Kumar, residing at Pune (the "Licensee").'); await page.keyboard.press('Enter');
    const before = proofCalls, tType = Date.now();
    await typeLine('the licensee will pay Rs 45000 per month within 7 days and the parties agrees that he did not signed the deed.');
    await page.keyboard.press('Enter');
    let got = '';
    try {
      await page.waitForFunction(() => { const t = document.querySelector('#doc > p:nth-child(3)').textContent; return /agree that/.test(t) && /did not sign the/.test(t); }, null, { timeout: 15000 });
    } catch (e) {}
    got = await page.evaluate(() => document.querySelector('#doc > p:nth-child(3)').textContent);
    ok('server corrections landed in the clause', got === 'The Licensee shall pay INR 45,000 (Indian Rupees Forty-Five Thousand only) per month within seven (7) days and the Parties agree that he did not sign the deed.'
       || (/shall pay INR 45,000/.test(got) && /agree that/.test(got) && /did not sign the deed/.test(got)), got);
    ok('the editor asked the server (not the browser) for grammar', proofCalls > before, `${proofCalls - before} requests, ${Date.now() - tType} ms incl. typing`);
    await typeLine('I will call you tomorrow about the draft.'); await page.keyboard.press('Enter');
    await sleep(2500);
    const casual = await page.evaluate(() => document.querySelector('#doc > p:nth-child(4)').textContent);
    ok('a casual sentence gets no drafting changes', casual === 'I will call you tomorrow about the draft.', casual);
    const fixesShown = await page.evaluate(() => [...document.querySelectorAll('#fixList .card')].map(c => c.textContent).join(' | '));
    ok('fixes listed with reasons', /agrees/.test(fixesShown) && /signed/.test(fixesShown));
    await page.screenshot({ path: path.join(OUT, 'typed-desktop-light.png') });

    // ---- redraft a selection with Claude (the stand-in)
    await page.evaluate(() => { const p = document.querySelector('#doc > p:nth-child(3)'); const r = document.createRange(); r.selectNodeContents(p); const s = getSelection(); s.removeAllRanges(); s.addRange(r); });
    await page.waitForSelector('#selPill:not([hidden])', { timeout: 5000 });
    await page.screenshot({ path: path.join(OUT, 'redraft-pill-desktop-light.png') });
    await page.click('#selPill');
    await page.waitForFunction(() => /fifth day of each calendar month/.test(document.querySelector('#doc > p:nth-child(3)').textContent), null, { timeout: 20000 });
    const red = await page.evaluate(() => document.querySelector('#doc > p:nth-child(3)').textContent);
    ok('redraft replaced the selection, then house style applied', red === 'The Licensee shall pay the monthly licence fee of INR 45,000 (Indian Rupees Forty-Five Thousand only) on or before the fifth day of each calendar month.', red);
    const reqs = fs.readFileSync(path.join(WORK, 'fake_claude_requests.jsonl'), 'utf8').trim().split('\n').map(JSON.parse);
    const last = reqs[reqs.length - 1];
    ok('Claude called with Opus 5.5, high effort, server-side fallbacks', last.body.model === 'claude-opus-5-5' && last.body.output_config.effort === 'high' && last.body.fallbacks === 'default' && /server-side-fallback-2026-07-01/.test(last.headers['anthropic-beta']));

    // ---- Ask Claude: deep review through the server
    await page.click('#tab-claude');
    await page.click('#reviewBtn').catch(() => {});
    await page.evaluate(async () => { for (let i = 0; i < 6; i++) document.querySelector('#doc').insertAdjacentHTML('beforeend', `<p data-id="pad${i}">The Licensee shall use the Premises only for residential purposes and shall not make any structural alterations without consent.</p>`); });
    await page.click('#reviewBtn');
    await page.waitForFunction(() => document.querySelectorAll('#reviewList .card').length > 0 || /Write a little more/.test(document.querySelector('#reviewStatus').textContent), null, { timeout: 15000 });
    ok('deep review answered through the server', (await page.$$('#reviewList .card')).length > 0);
    await page.screenshot({ path: path.join(OUT, 'ask-claude-desktop-light.png') });

    // ---- upload the fixture PDF and get a corrected PDF back
    await page.setInputFiles('#uploadFile', path.join(ROOT, 'desktop', 'tests', 'fixtures', 'leave-and-licence.pdf'));
    const tUp = Date.now();
    await page.waitForSelector('#upDownload', { timeout: 180000 });
    const upMs = Date.now() - tUp;
    const sumText = await page.textContent('#upBody');
    ok('PDF summary shows fixes and things to check', /fixes?/.test(sumText) && /To check/i.test(sumText), `${upMs} ms`);
    await page.screenshot({ path: path.join(OUT, 'upload-pdf-desktop-light.png') });
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#upDownload')]);
    const pdfOut = path.join(WORK, await dl.suggestedFilename()); await dl.saveAs(pdfOut);
    const head = fs.readFileSync(pdfOut).subarray(0, 4).toString();
    ok('corrected PDF downloaded', head === '%PDF' && /\(Inkling\)\.pdf$/.test(pdfOut), path.basename(pdfOut));
    const pdfText = execFileSync('python3', ['-c', `import pypdfium2 as p, sys
d = p.PdfDocument(sys.argv[1]); print(" ".join(" ".join(d[i].get_textpage().get_text_range().split()) for i in range(len(d))))`, pdfOut]).toString();
    ok('the PDF carries the corrections', /The Licensee shall pay a monthly licence fee of INR 45,000 \(Indian Rupees Forty-Five Thousand only\)/.test(pdfText));
    await page.click('#upClose');

    // ---- upload a Word file
    await page.setInputFiles('#uploadFile', docx);
    await page.waitForFunction(() => !document.querySelector('#upDownload'));
    await page.waitForSelector('#upDownload', { timeout: 180000 });
    const [dl2] = await Promise.all([page.waitForEvent('download'), page.click('#upDownload')]);
    const docxOut = path.join(WORK, await dl2.suggestedFilename()); await dl2.saveAs(docxOut);
    const docxText = execFileSync('python3', ['-c', `from docx import Document; import sys; print("\\n".join(p.text for p in Document(sys.argv[1]).paragraphs))`, docxOut]).toString();
    ok('corrected Word file downloaded', /INR 45,000 \(Indian Rupees Forty-Five Thousand only\)/.test(docxText) && /1 April 2026/.test(docxText) && /arbitration/.test(docxText), path.basename(docxOut));
    await page.screenshot({ path: path.join(OUT, 'upload-docx-desktop-light.png') });
    await page.click('#upOpen');
    await page.waitForFunction(() => /Payment/i.test(document.querySelector('#doc').textContent), null, { timeout: 10000 });
    const heads = await page.evaluate(() => [...document.querySelectorAll('#doc > p[data-kind="h"]')].map(p => (p.dataset.num || '') + ' ' + p.textContent));
    ok('uploaded Word file opens in the editor, numbered', heads.some(h => /^1\.? Payment/i.test(h.trim())) && heads.some(h => /^2\.? Dispute Resolution/i.test(h.trim())), heads.join(' / '));
    await sleep(3000);

    // ---- export .docx from the editor
    const [dl3] = await Promise.all([page.waitForEvent('download'), page.click('#exportBtn')]);
    const exp = path.join(WORK, 'export.docx'); await dl3.saveAs(exp);
    ok('Export .docx downloads a Word file', fs.readFileSync(exp).subarray(0, 2).toString() === 'PK', await dl3.suggestedFilename());

    // ---- From a conversation, and Merge two drafts (Claude through the server)
    await page.click('.modes button[data-view="talk"]');
    await page.click('#talkSample');
    await page.click('#talkDraft');
    await page.waitForSelector('#talkOpen', { timeout: 20000 });
    await page.waitForFunction(() => /Legal check/.test(document.querySelector('#talkResult').textContent), null, { timeout: 20000 });
    ok('draft from a conversation, with the legal check', true);
    await page.screenshot({ path: path.join(OUT, 'conversation-desktop-light.png') });
    await page.click('#talkOpen');
    await page.waitForFunction(() => /shall prepare the monthly analysis/.test(document.querySelector('#doc').textContent), null, { timeout: 20000 }).catch(() => {});
    ok('the conversation draft opens in the editor and is tidied', /shall prepare the monthly analysis/.test(await page.textContent('#doc')));
    await page.click('.modes button[data-view="merge"]');
    await page.click('#mergeSample');
    await page.click('#mergeBtn');
    await page.waitForSelector('#mergeOpen', { timeout: 20000 });
    ok('merge two drafts answered', (await page.$$('#mergeResult .topic')).length > 0);
    await page.screenshot({ path: path.join(OUT, 'merge-desktop-light.png') });
    await page.click('#mergeOpen');
    await page.waitForFunction(() => location.hash === '#write' && document.querySelectorAll('#doc > p').length > 3, null, { timeout: 10000 });
    ok('the merged contract opens in the editor', true);
    await sleep(2000);

    // ---- screenshots: desktop dark, phone light and dark, the other views
    await page.click('#tab-issues');
    await page.screenshot({ path: path.join(OUT, 'to-check-desktop-light.png') });
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.click('#tab-fixes');
    await page.screenshot({ path: path.join(OUT, 'editor-desktop-dark.png') });
    await page.click('#uploadBtn').catch(() => {});
    await page.setInputFiles('#uploadFile', path.join(ROOT, 'desktop', 'tests', 'fixtures', 'loan-overflow.pdf'));
    await page.waitForSelector('#upDownload', { timeout: 180000 });
    await page.screenshot({ path: path.join(OUT, 'upload-pdf-desktop-dark.png') });
    await page.click('#upClose');
    await page.click('.modes button[data-view="talk"]');
    await page.screenshot({ path: path.join(OUT, 'conversation-desktop-dark.png') });
    await page.click('.modes button[data-view="write"]');

    for (const scheme of ['light', 'dark']) {
      const pctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, colorScheme: scheme });
      await pctx.addCookies([{ name: 'inkling_key', value: key, url: base }]);
      const ph = await pctx.newPage();
      ph.on('pageerror', e => errors.push('phone pageerror: ' + e.message));
      await ph.goto(base + '/');
      await ph.waitForFunction(() => document.querySelector('#metaEngine').dataset.tone === 'on', null, { timeout: 30000 });
      await sleep(5000);
      const overflow = await ph.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      ok(`phone ${scheme}: no sideways scrolling`, overflow <= 0, `${overflow}px`);
      await ph.screenshot({ path: path.join(OUT, `editor-phone-${scheme}.png`) });
      await ph.screenshot({ path: path.join(OUT, `editor-phone-${scheme}-full.png`), fullPage: true });
      if (scheme === 'light') {
        await ph.setInputFiles('#uploadFile', path.join(ROOT, 'desktop', 'tests', 'fixtures', 'leave-and-licence.pdf'));
        await ph.waitForSelector('#upDownload', { timeout: 180000 });
        await ph.screenshot({ path: path.join(OUT, 'upload-phone-light.png') });
      }
      await pctx.close();
    }
    // the sign-in screen on a phone, dark
    const sctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, colorScheme: 'dark' });
    const sp = await sctx.newPage(); await sp.goto(base + '/'); await sp.waitForSelector('#signin:not([hidden])');
    await sp.screenshot({ path: path.join(OUT, 'signin-phone-dark.png') }); await sctx.close();

    ok('no other sites contacted besides Google Fonts', !thirdParty.length, thirdParty.slice(0, 3).join(' '));
    ok('no errors in the browser console', !errors.length, errors.slice(0, 3).join(' | '));
  } catch (e) {
    ok('e2e run completed', false, e.message.split('\n')[0]);
  } finally {
    if (browser) await browser.close();
    stop();
    const failed = results.filter(r => !r[1]).length;
    console.log(`\n${results.length - failed}/${results.length} checks passed. Screenshots: ${OUT}`);
    process.exit(failed ? 1 : 0);
  }
})();
