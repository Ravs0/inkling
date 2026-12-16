// Exercise the popup with a simulated active tab. No browser permissions required.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const test = require('node:test');
const path = require('node:path');
const base = path.resolve(__dirname, '../build/inkling-extension');
for (const type of ['textarea','password','page']) {
  test('Selection and workspace handoff for ' + type, async () => {
    const elements = {}, data = new Map(), opened = [];
    const get = id => elements[id] ??= {value:'', click() { this.onclick(); }};
    const document = {
      getElementById:get, querySelector:get,
      activeElement:{matches:s => type === 'password' ? s === 'input' : type === 'textarea' && s.includes('textarea'),
        value:'abcSelectedxyz',selectionStart:3,selectionEnd:11}
    };
    const chrome = {
      tabs:{query:async () => [{id:5}], create:({url}) => opened.push(url)},
      scripting:{executeScript:async ({target,func}) => {
        assert.equal(target.tabId,5);
        return [{result:func()}];
      }}
    };
    const context = vm.createContext({chrome,document,crypto,window:{getSelection:() => 'Page text'},
      localStorage:{setItem:(key,value) => data.set(key, JSON.parse(value))}});
    for (const file of ['assets/rules.js','popup.js'])
      await vm.runInContext(fs.readFileSync(path.join(base,file),'utf8'),context);
    const expected = {textarea:'Selected',password:'',page:'Page text'}[type];
    assert.equal(get('textarea').value,expected);
    assert.equal(data.size,0);
    get('draft').click();
    assert.equal(data.get('inkling.draft.' + data.get('inkling.active')).blocks[0].text,expected);
    assert.deepEqual(opened,['index.html']);
  });
}
