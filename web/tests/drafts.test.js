// Junior-style Indian drafts go in; the result must read the way a senior advocate would mark them up.
// Pastes each draft into the editor, runs "Tidy the whole document now", and checks what must and must not appear.
// Run: node web/tests/drafts.test.js   (Playwright with Chromium)
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const EDITOR = process.env.INKLING_EDITOR || 'file://' + path.resolve(__dirname, '..', 'index.html');
const CASES = {
  'leave-and-licence.txt': {
    has: ['LEAVE AND LICENCE AGREEMENT', 'made at Pune on 1 April 2026 between', 'aged about 52 years', 'Pune (the “Licensor”) (which', '(the “Licensee”) of the OTHER PART',
      'NOW THIS AGREEMENT WITNESSETH', 'The Licensor shall give', 'eleven (11) months from 1 April 2026', 'INR 45,000 (Indian Rupees Forty-Five Thousand only)',
      'licence fees on or before the 5th day of each month', 'interest-free security deposit which will be refunded at', 'deducting dues, if any',
      'The Licensee shall pay the electricity bills', 'The Licensee shall not sub-let', 'If the Licensee fails to pay the licence fees for two consecutive months, the Licensor may terminate',
      'and shall use the same', 'Either party may terminate', 'one month’s notice', 'failing which the Licensee shall pay INR 5,000', 'society charges; the Licensee shall not',
      'borne by both parties equally', 'The Licensee shall allow', 'exclusive jurisdiction of the courts at Pune.'],
    not: ['months’ notice', 'THIS Agreement', 'refunded back', 'w.e.f.', 'hereinafter', 'shall have to', 'is not allowed', 'then the'],
  },
  // Andhra Pradesh Law Department template (published on startupindia.gov.in), blanks filled with dummy details.
  'ap-govt-leave-licence.txt': {
    has: ['made at Hyderabad on 10 July 2026 between Mr. K. Ramesh (the “Licensor”) of one part and Ms. P. Lakshmi (the “Licensee”) of the other part',
      'Hyderabad (the “Licensed Premises”)', 'And whereas, the Licensor has sufficient', 'And whereas, the Licensee is desirous', 'for a period of eleven (11) months',
      'The Licensor and the Licensee agree that the Licensee shall use', 'as licence only', 'INR 60,000 (Indian Rupees Sixty Thousand only)',
      'licence fee of INR 20,000 (Indian Rupees Twenty Thousand only) per month', 'during the subsistence of this Agreement shall pay',
      'acknowledges that the Licensor has allowed the Licensee to use', 'neighbouring premises', 'previous consent of the Licensor in writing'],
    not: ['hereinafter', 'referredhereto', 'Licenser', 'in words rupees', 'this present agreement', 'this 10th day', 'the licensee', 'the licensor'],
  },
  // Andhra Pradesh Law Department employment template (startupindia.gov.in), blanks filled with dummy details.
  'ap-govt-employment.txt': {
    has: ['THIS AGREEMENT made on 1 August 2026', 'for a period of three (3) years from 1 August 2026', 'parties hereto hereby agree',
      'The Employee shall at all times faithfully', 'the Employee shall perform the following duties', 'INR 75,000 (Indian Rupees Seventy-Five Thousand only)',
      'The Employee shall be entitled to vacations in the amount of eighteen (18) days', 'the appraisal will be reviewed', 'two weeks’ written notice',
      'payment in lieu of notice', 'The Employee shall return any property', 'NON-COMPETITION', 'any current employees of the Employer', 'bye-laws',
      'if any article or part thereof of this Agreement is held to be unenforceable or invalid, the article'],
    not: ['may vacations', '(1) It is', '(2) It is', 'instead of notice', 'agrees that he will', 'said appraisal', 'here to hereby', '1st day of August', 'current Employees'],
    flags: ['“Employee” is never defined'],
  },
  // Andhra Pradesh Law Department partnership deed (startupindia.gov.in), blanks filled with dummy details.
  // Runs after the Sample is loaded, so it also checks that New clears the last document's defined terms.
  'ap-govt-partnership.txt': {
    sample: true,
    has: ['made at Vijayawada on 5 September 2026 between: Shri A. Srinivas', 'Vijayawada (the “First Party”)', '(the “Second Party”) which expression shall, unless repugnant to the context, mean and include',
      '(the “Third Party”)', 'the parties to this deed have been carrying on', 'The partnership business has been', 'as on 31 March 2026', 'twelve per cent (12%) per annum',
      'decided by the partners hereto mutually', 'closed on 31 March each year', 'Indian Partnership Act, 1932', 'Arbitration and Conciliation Act, 1996 then in force'],
    not: ['Hereinafter', 'Shri.', 'as on dated', 'here to mutually', '31st day of March', 'That the', 'the Parties', 'mean and includes'],
    flags: ['No seat of arbitration', '“and/or” is ambiguous'],
  },
  // Andhra Pradesh Law Department hire-purchase template (startupindia.gov.in), blanks filled with dummy details.
  // The original has real defects: 'the Surety" quotes, "the" inside the quotes, a lead-in typed as "3.", a proviso, an unfinished clause 9.
  'ap-govt-hire-purchase.txt': {
    has: ['made at Guntur on 12 October 2026', 'Brodipet, Guntur (the “Owner”)', 'Autonagar, Guntur (the “Hirer”)', 'Arundelpet, Guntur (the “Surety”)', 'the Hirer has by his letter dated',
      'by cheque No. 456123 dated 20 September 2026', 'On execution of this Agreement, the Hirer shall pay', 'INR 55,000 (Indian Rupees Fifty-Five Thousand only)',
      'During the continuance of the Agreement, the Hirer shall:', 'fifteen (15) days’ notice', 'all hire charges up to the date', 'any instalments payable',
      'under the agreements and conditions hereinbefore expressed', 'The Hirer shall bear and incur'],
    not: ['“The Owner”', 'The Owner of the', 'DURING THE CONTINUANCE', ' vide ', 'these presents', 'upto', 'installments', 'the Hirer shall.'],
    flags: ['This clause may be unfinished'],
  },
  // Andhra Pradesh Law Department basic hiring contract (startupindia.gov.in): loose wording, no governing law.
  'ap-govt-hiring.txt': {
    has: ['Kaveri Foods Private Limited (the “Employer”)', 'Anjali Reddy (the “Employee”)', 'conditions for the Employee’s employment',
      'The Employee shall hold the position', 'The Employer shall pay the Employee salary of INR 45,000', 'The Employer shall provide the Employee with the following benefits:'],
    not: ['known as', 'and/vs', 'Employer will', 'Employee will'],
    flags: ['Vague: “a certain …”', 'No governing law'],
  },
  'service.txt': {
    has: ['Companies Act, 2013', 'on 15 June 2026 between', 'Mumbai (the “Company”) and', 'aged 34 years', 'The Consultant shall provide', 'to the Company in accordance with the scope',
      'The Company shall pay the Consultant a fee of INR 1,20,000', 'The Consultant shall submit the invoice by the 3rd day of each month', 'within fifteen (15) days',
      'The Consultant shall not disclose', 'will belong to the Company', 'The Consultant shall pay all his taxes; the Company shall deduct',
      'If the Consultant commits any breach of this Agreement, the Company may terminate', 'thirty (30) days’ notice', 'The Consultant shall not work', 'two (2) years',
      'The Company shall reimburse', 'governed by the laws of India'],
    not: ['has to', 'can terminate', 'as per', 'a fees', 'hereinafter'],
  },
};
(async () => {
  const b = await chromium.launch({channel: process.env.INKLING_BROWSER}); let bad = 0;
  for (const [file, want] of Object.entries(CASES)) {
    const p = await b.newPage({ viewport: { width: 1366, height: 900 } }); const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(EDITOR); await p.waitForTimeout(3000);
    if (want.sample) { await p.getByRole('button', { name: 'Sample' }).click(); await p.waitForTimeout(1500); }
    await p.getByRole('button', { name: 'New' }).click(); await p.waitForTimeout(500);
    await (await p.$('[contenteditable="true"]')).click({ force: true });
    await p.evaluate(t => { const dt = new DataTransfer(); dt.setData('text/plain', t); document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); },
      fs.readFileSync(path.join(__dirname, 'drafts', file), 'utf8'));
    await p.waitForTimeout(3000);
    await p.locator('summary', { hasText: 'Rules' }).click(); await p.getByText('Tidy the whole document now').click(); await p.waitForTimeout(6000);
    const out = await p.evaluate(() => document.querySelector('[contenteditable="true"]').innerText);
    const titles = await p.evaluate(() => state.flags.map(f => f.title));
    const miss = want.has.filter(s => !out.includes(s)).concat((want.flags || []).filter(t => !titles.includes(t)).map(t => 'flag: ' + t)), wrong = want.not.filter(s => out.includes(s));
    for (const s of miss) console.log(`FAIL  ${file}: missing  «${s}»`);
    for (const s of wrong) console.log(`FAIL  ${file}: still has «${s}»`);
    for (const e of errs) console.log(`FAIL  ${file}: page error ${e}`);
    bad += miss.length + wrong.length + errs.length;
    console.log(`${miss.length + wrong.length + errs.length ? 'FAIL' : 'PASS'}  ${file}  (${want.has.length + want.not.length + (want.flags || []).length} checks)`);
    await p.close();
  }
  await b.close(); process.exit(bad ? 1 : 0);
})();
