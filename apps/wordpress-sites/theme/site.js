/* Small helpers for the organisations' sites. Everything works from the page itself: nothing is sent anywhere. */
(() => {
  const $$ = (q, el = document) => [...el.querySelectorAll(q)];
  const menu = document.querySelector('button.menu');
  menu?.addEventListener('click', () => {
    const open = document.body.classList.toggle('nav-open');
    menu.setAttribute('aria-expanded', open);
  });

  // <select data-lookup="id">: shows the part of #id whose data-for matches the choice
  $$('select[data-lookup]').forEach(s => {
    const show = () => $$(`#${s.dataset.lookup} [data-for]`).forEach(e => { e.hidden = !e.dataset.for.split('|').includes(s.value); });
    s.addEventListener('change', show);
    show();
  });

  // <form data-track>: a made-up but steady answer for any parcel number
  $$('form[data-track]').forEach(f => f.addEventListener('submit', e => {
    e.preventDefault();
    const n = f.querySelector('input').value.trim().toUpperCase(), out = document.getElementById(f.dataset.track);
    out.hidden = false;
    if (!/^[A-Z0-9-]{6,}$/.test(n)) {
      out.textContent = 'Parcel numbers have at least 6 letters and numbers. Yours is on your delivery message.';
      return;
    }
    const steps = ['Order received', 'Collected from the shop', 'At our Portwick depot', 'Out for delivery'];
    const at = [...n].reduce((a, c) => a * 31 + c.charCodeAt(0) >>> 0, 7) % steps.length;
    out.replaceChildren(Object.assign(document.createElement('b'), {textContent: `Parcel ${n}`}), Object.assign(document.createElement('ol'), {className: 'track'}));
    steps.forEach((s, i) => out.lastChild.append(Object.assign(document.createElement('li'), {textContent: s, className: i < at ? 'done' : i === at ? 'now' : ''})));
  }));

  // The shop's basket, kept in this browser
  const read = () => { try { return JSON.parse(localStorage.basket) || {}; } catch { return {}; } };
  const link = document.querySelector('[data-basket]'), page = document.getElementById('basket');
  const label = link?.textContent;
  const draw = () => {
    const b = read(), count = Object.values(b).reduce((a, x) => a + x.n, 0);
    if (link) link.textContent = count ? `${label} (${count})` : label;
    if (!page) return;
    page.replaceChildren();
    if (!count) { page.textContent = 'Your basket is empty.'; return; }
    const t = document.createElement('table');
    let total = 0;
    for (const [name, x] of Object.entries(b)) {
      total += x.n * x.price;
      const r = t.insertRow();
      [name, `${x.n} × ${x.price.toFixed(2)}`, (x.n * x.price).toFixed(2)].forEach(v => { r.insertCell().textContent = v; });
      const cut = Object.assign(document.createElement('button'), {type: 'button', className: 'plain', textContent: 'Remove'});
      cut.onclick = () => { const c = read(); delete c[name]; localStorage.basket = JSON.stringify(c); draw(); };
      r.insertCell().append(cut);
    }
    const r = t.insertRow();
    r.className = 'total';
    ['Total', '', total.toFixed(2), ''].forEach(v => { r.insertCell().textContent = v; });
    page.append(t);
  };
  $$('[data-add]').forEach(b => b.addEventListener('click', () => {
    const all = read(), k = b.dataset.add;
    all[k] = {n: (all[k]?.n || 0) + 1, price: +b.dataset.price};
    localStorage.basket = JSON.stringify(all);
    draw();
    b.textContent = 'Added';
    setTimeout(() => { b.textContent = 'Add to basket'; }, 1200);
  }));
  if (link || page) draw();
})();
