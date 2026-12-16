// Smoke test for the real Manifest V3 package. Selection permissions still
// require a user click on the toolbar, so this test exercises the paste path.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const test = require('node:test');

test('unpacked popup opens the original in its own offline workspace', async () => {
  const dir = path.resolve(__dirname, '../build/inkling-extension');
  const context = await chromium.launchPersistentContext('', {
    channel:'chromium',
    args:['--disable-extensions-except=' + dir, '--load-extension=' + dir],
  });
  try {
    const page = context.pages()[0];
    await page.goto('chrome://extensions/');
    const item = page.locator('extensions-item').filter({hasText:'Inkling'});
    const id = await item.getAttribute('id');
    assert.match(id, /^[a-p]{32}$/);
    const errors = [];
    context.on('weberror', error => errors.push(error.error().message));
    await page.goto('chrome-extension://' + id + '/popup.html');
    const source = 'The client will pay Rs 50000 within 30 days.';
    await page.fill('textarea',source);
    await page.click('#review');
    assert.match(await page.innerText('#changes'),/shall pay INR 50,000/);
    const opened = context.waitForEvent('page');
    await page.click('#draft');
    const editor = await opened;
    await editor.waitForSelector('#doc > p');
    assert.equal(await editor.textContent('#doc'),source);
    assert.equal(await editor.locator('#portrait svg').count(),1);
    await editor.reload();
    assert.equal(await editor.textContent('#doc'),source);
    assert.deepEqual(errors,[]);
  } finally {
    await context.close();
  }
});
