const feel = mood => { document.querySelector('header').dataset.feeling = mood; };
const el = id => document.getElementById(id);
const input = document.querySelector('textarea');
const statusLine = el('status'), preview = el('changes');
input.oninput = () => {
  feel(input.value ? 'fixing' : 'idle');
  preview.hidden = el('copy').hidden = true;
  statusLine.textContent = 'Only the text shown here will be reviewed.';
};
el('octo').onclick = el('review').onclick = () => {
  if (!input.value.trim()) {
    feel('worried'); statusLine.textContent = 'Paste or select a clause first.'; return input.focus();
  }
  const fixes = [];
  preview.textContent = input.value.split('\n').map(line => applyRules(line, fixes, {typing:false})).join('\n');
  const unchanged = preview.textContent === input.value;
  feel(unchanged ? 'happy' : 'worried');
  preview.hidden = el('copy').hidden = unchanged;
  statusLine.textContent = unchanged ? 'No drafting changes suggested.' : 'Suggested revision · Check before copying';
};
el('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(preview.textContent);
    feel('happy'); statusLine.textContent = 'Revision copied.';
  } catch { statusLine.textContent = 'Select the revision and copy it manually.'; }
};
el('workspace').onclick = () => chrome.tabs.create({url:'index.html'});
el('draft').onclick = () => {
  const id = crypto.randomUUID();
  const blocks = input.value.split(/\r?\n/).map(text => ({text, id:crypto.randomUUID()}));
  const title = input.value.trim().split('\n')[0].slice(0,64) || 'Untitled draft';
  try {
    localStorage.setItem('inkling.draft.' + id, JSON.stringify({blocks, title, updated:Date.now()}));
    localStorage.setItem('inkling.active', JSON.stringify(id));
    el('workspace').click();
  } catch { statusLine.textContent = 'Storage full. Copy your text before closing.'; }
};
(async () => {
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    const [selection] = await chrome.scripting.executeScript({
      target:{tabId:tab.id},
      func:() => {
        const field = document.activeElement;
        if (field?.matches('textarea,input[type=text],input:not([type])'))
          return field.value.slice(field.selectionStart,field.selectionEnd);
        if (field?.matches('input')) return '';
        return window.getSelection().toString();
      }
    });
    if (!input.value && selection.result) input.value = selection.result;
  } catch { statusLine.textContent = 'Selection unavailable here. Paste a clause to review.'; }
})();
