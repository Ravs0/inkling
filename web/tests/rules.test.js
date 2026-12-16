const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../assets/rules.js'), 'utf8');
const apply = vm.runInNewContext(source + '\ntext => applyRules(text, [], {typing:false})');
test('impossible dates are preserved across input formats', () => {
  for (const date of ['31/02/2026', '29/02/1900', '31 Apr 2026', 'February 29, 2025', 'the 31st day of April 2026']) {
    assert.equal(apply('Signed on ' + date), 'Signed on ' + date);
  }
});
test('valid leap years still format', () => {
  for (const year of [2000, 2024]) {
    assert.equal(apply('Signed on 29/02/' + year), 'Signed on 29 February ' + year);
  }
});

const timeline = vm.runInNewContext(source + "\n" + fs.readFileSync(path.join(__dirname, '../assets/timeline.js'), 'utf8') + '\ntimelineNotes');
test('offline timeline flags conflicting clauses and respects the anchor', () => {
  const payment = 'Pay each invoice within thirty (30) days of the invoice date.';
  const suspension = 'Suspend services if an invoice remains unpaid fifteen (15) days after the invoice date.';
  const interest = 'Late payments carry interest after 10 days from the invoice date.';
  const cure = 'Either Party may terminate if a breach is not cured within 30 days of notice.';
  const end = 'Terminate on 15 days’ notice if the Client fails to pay an invoice when due.';
  const lock = 'The minimum term is twelve (12) months.';
  const exit = 'Either party may terminate on one (1) month’s notice.';
  assert.equal(timeline([payment,suspension,interest,cure,end,lock,exit]).length,4);
  assert.equal(timeline([payment,suspension.replace('invoice date','due date'),cure,end.replace('15','30'),lock,'After the lock-in, ' + exit]).length,0);
  assert.equal(timeline([payment.replace('thirty', 'ten'),suspension]).length,0);
  assert.equal(timeline([payment,suspension.replace('fifteen (15)', '31.5')]).length,0);
  assert.equal(timeline([payment,payment,suspension]).length,0);
  assert.equal(timeline([lock,exit.replace('month','week')]).length,0);
});
