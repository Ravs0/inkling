// Caption bar, title card and pointer injected into the recorded page. Overlays only: the product is not changed.
module.exports.OVERLAY = `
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
