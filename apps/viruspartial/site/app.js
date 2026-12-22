'use strict';
const main = document.getElementById('main');
const again = document.querySelector('.again');
const dropping = document.querySelector('.dropping');
const CHUNK = 4 * 1024 * 1024;
const HASH_RE = /^(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64})$/;
const VERDICTS = { malicious: 'Malicious', suspicious: 'Suspicious', clean: 'Nothing found', unsupported: "Can't read this type" };

let chosen = null;  // { name, size, hash } of the file picked on this device
let job = 0;        // goes up when something newer starts, so old work stops

// Everything from a result file goes in as text, never as markup.
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  n.append(...kids.flat(Infinity).filter(x => x !== null && x !== undefined && x !== false));
  return n;
}

function show(title, ...nodes) {
  document.title = title ? `${title} - VirusPartial` : 'VirusPartial';
  main.replaceChildren(...nodes);
  again.hidden = !location.hash.slice(1);
  window.scrollTo(0, 0);
}

function sizeText(n) {
  if (!Number.isFinite(n)) return '';
  if (n < 1024) return `${n} bytes`;
  const u = ['KB', 'MB', 'GB']; let i = -1;
  do { n /= 1024; i++; } while (n >= 1024 && i < 2);
  return `${n.toFixed(n < 10 ? 1 : 0)} ${u[i]}`;
}

// ── Start page ───────────────────────────────────────────────────────────────
function home(message) {
  const file = el('input', { type: 'file', id: 'file', class: 'visually-hidden', onchange: e => e.target.files[0] && check(e.target.files[0]) });
  const hash = el('input', { id: 'hash', type: 'text', autocomplete: 'off', spellcheck: 'false', autocapitalize: 'off', 'aria-describedby': 'hash-help' });
  const help = el('p', { id: 'hash-help', class: 'help', 'aria-live': 'polite' }, 'MD5, SHA-1 or SHA-256.');
  const form = el('form', {
    class: 'lookup',
    onsubmit: e => {
      e.preventDefault();
      const v = hash.value.trim().toLowerCase();
      if (HASH_RE.test(v)) { chosen = null; location.hash = v; return; }
      help.textContent = v ? `That has ${v.length} characters. A hash has 32, 40 or 64, using only 0-9 and a-f.` : 'Paste a hash first.';
      help.classList.add('bad');
      hash.setAttribute('aria-invalid', 'true');
      hash.focus();
    },
  }, el('label', { for: 'hash' }, 'Or look up a hash'), el('div', { class: 'pair' }, hash, el('button', { type: 'submit' }, 'Look up')), help);

  show('', el('div', { class: 'wrap home' },
    el('h1', {}, 'Check a suspicious file'),
    message && el('p', { class: 'problem', role: 'alert' }, message),
    el('div', { class: 'tray' }, file,
      el('label', { for: 'file' }, el('span', { class: 'button' }, 'Choose a file'), el('span', { class: 'or' }, 'or drop it anywhere on this page')),
      strip(null)),
    form));
}

// ── Reading the file ─────────────────────────────────────────────────────────
async function check(f) {
  const mine = ++job;
  const bar = el('progress', { max: 1, value: 0, 'aria-label': 'Reading the file' });
  show('Reading file', el('div', { class: 'wrap' }, el('h1', { class: 'name' }, f.name), el('p', { role: 'status' }, `Reading ${sizeText(f.size)} to work out its hash.`), bar));
  again.hidden = false;
  try {
    const sha = new Sha256();
    for (let at = 0; at < f.size; at += CHUNK) {
      sha.update(new Uint8Array(await f.slice(at, at + CHUNK).arrayBuffer()));
      if (mine !== job) return;
      bar.value = Math.min(1, (at + CHUNK) / f.size);
      await new Promise(r => setTimeout(r));
    }
    chosen = { name: f.name, size: f.size, hash: sha.hex() };
  } catch (_) {
    if (mine === job) { history.replaceState(null, '', location.pathname); home(`"${f.name}" couldn't be read. If it's a folder, choose a single file. If it's open in another program, close it and try again.`); }
    return;
  }
  if (location.hash.slice(1) === chosen.hash) route(); else location.hash = chosen.hash;
}

// ── Results ──────────────────────────────────────────────────────────────────
async function getResult(hash) {
  for (let hop = 0; hop < 2; hop++) {
    const r = await fetch(`results/${hash}.json`, { cache: 'no-store' });
    if (r.status === 404) return null;
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    if (!data.see) return data;
    if (!HASH_RE.test(data.see)) return null;
    hash = data.see;  // an MD5 or SHA-1 pointing at its SHA-256
  }
  return null;
}

async function route() {
  const hash = decodeURIComponent(location.hash.slice(1)).toLowerCase();
  const mine = ++job;
  if (!hash) { chosen = null; home(); return; }
  if (!HASH_RE.test(hash)) { home("That link doesn't contain a valid hash."); return; }
  const file = chosen && chosen.hash === hash ? chosen : null;
  show('Checking', el('div', { class: 'wrap' }, el('p', { role: 'status' }, 'Checking for results.')));
  let data;
  try { data = await getResult(hash); } catch (_) {
    if (mine === job) show('Not available', el('div', { class: 'wrap' }, el('h1', {}, "Results can't be loaded"), el('p', {}, 'The connection to VirusPartial failed. Check your network, then try again.'), el('button', { type: 'button', onclick: route }, 'Try again')));
    return;
  }
  if (mine !== job) return;
  if (data) report(data, file); else nothing(hash, file);
  main.focus({ preventScroll: true });
}

function copyable(value) {
  const code = el('code', {}, value);
  const btn = el('button', { type: 'button', class: 'copy' }, 'Copy');
  btn.addEventListener('click', () => {
    // navigator.clipboard is also switched off on http:// sites.
    const s = getSelection(), r = document.createRange();
    r.selectNodeContents(code); s.removeAllRanges(); s.addRange(r);
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (_) {}
    btn.textContent = ok ? 'Copied' : 'Press Ctrl+C';
    setTimeout(() => { btn.textContent = 'Copy'; }, 1800);
  });
  return el('span', { class: 'copyable' }, code, btn);
}

function nothing(hash, file) {
  show('No results', el('div', { class: 'wrap' },
    el('h1', {}, 'No results for this file'),
    el('p', { class: 'lede' }, "Nobody has submitted it before. That doesn't mean it's safe."),
    el('dl', { class: 'facts' },
      file && [el('dt', {}, 'File'), el('dd', {}, `${file.name} (${sizeText(file.size)})`)],
      el('dt', {}, { 32: 'MD5', 40: 'SHA-1', 64: 'SHA-256' }[hash.length]), el('dd', {}, copyable(hash))),
    el('p', {}, 'If you expected a match, make sure you have the original file. Opening and saving it again, or zipping it, gives it a different hash.')));
}

// One band per engine. Height carries the verdict as well as colour.
function strip(engines) {
  if (!engines) return el('div', { class: 'strip blank', 'aria-hidden': 'true' }, Array.from({ length: 28 }, () => el('i')));
  return el('div', { class: 'strip', 'aria-hidden': 'true' }, engines.map(e => el('i', { class: e.verdict, title: `${e.name}: ${VERDICTS[e.verdict]}` })));
}

function section(title, ...body) { return el('section', {}, el('h2', {}, title), ...body); }

function report(d, file) {
  const rank = { malicious: 0, suspicious: 1, clean: 2, unsupported: 3 };
  const engines = (d.engines || []).filter(e => e && e.name).map(e => ({ ...e, verdict: e.verdict in rank ? e.verdict : 'unsupported' }))
    .sort((a, b) => rank[a.verdict] - rank[b.verdict] || a.name.localeCompare(b.name));
  const count = v => engines.filter(e => e.verdict === v).length;
  const bad = count('malicious'), sus = count('suspicious'), able = engines.length - count('unsupported');
  const flagged = bad + sus;
  const tone = bad ? 'malicious' : sus ? 'suspicious' : 'clean';
  const name = file ? file.name : d.name || 'Unnamed file';
  const facts = [
    ['Known as', d.name && d.name !== name ? d.name : null], ['Type', d.type], ['Size', sizeText(d.size)],
    ['First submitted', d.firstSeen], ['Last checked', d.lastChecked], ...Object.entries(d.details || {}),
  ].filter(([, v]) => v);
  const hashes = [['SHA-256', d.sha256], ['SHA-1', d.sha1], ['MD5', d.md5]].filter(([, v]) => v);

  show(name, el('div', { class: 'wrap report' },
    el('h1', { class: 'name' }, name),
    el('p', { class: `verdict ${tone}` }, flagged ? `${flagged} of ${able} engines flag this file` : `None of ${able} engines flag this file`),
    strip(engines),
    el('ul', { class: 'key' }, ['malicious', 'suspicious', 'clean', 'unsupported'].filter(count).map(v => el('li', { class: v }, `${VERDICTS[v]}: ${count(v)}`))),
    d.summary && el('p', { class: 'lede' }, d.summary),
    el('div', { class: 'cols' },
      el('div', {},
        section('Engine results', el('table', {},
          el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Engine'), el('th', { scope: 'col' }, 'Result'))),
          el('tbody', {}, engines.map(e => el('tr', { class: e.verdict }, el('th', { scope: 'row' }, e.name), el('td', {}, e.label ? `${VERDICTS[e.verdict]}: ${e.label}` : VERDICTS[e.verdict]))))))),
      el('div', {},
        section('File', el('dl', { class: 'facts' }, facts.map(([k, v]) => [el('dt', {}, k), el('dd', {}, String(v))]), hashes.map(([k, v]) => [el('dt', {}, k), el('dd', {}, copyable(v))]))),
        (d.behaviour || []).length > 0 && section('What it does', el('ul', { class: 'plain' }, d.behaviour.map(b => el('li', {}, b)))),
        (d.network || []).length > 0 && section('Where it connects', el('dl', { class: 'sites' }, d.network.map(n => [el('dt', {}, copyable(n.value)), el('dd', {}, n.note || '')]))),
        (d.notes || []).length > 0 && section('Comments', d.notes.map(n => el('blockquote', {}, el('p', {}, n.text), el('footer', {}, [n.author, n.date].filter(Boolean).join(', ')))))))));
}

// ── Drop a file anywhere ─────────────────────────────────────────────────────
let depth = 0;
const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
addEventListener('dragenter', e => { if (hasFiles(e)) { depth++; dropping.hidden = false; } });
addEventListener('dragleave', e => { if (hasFiles(e) && --depth <= 0) { depth = 0; dropping.hidden = true; } });
addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
addEventListener('drop', e => {
  if (!hasFiles(e)) return;
  e.preventDefault(); depth = 0; dropping.hidden = true;
  if (e.dataTransfer.files.length > 1) { history.replaceState(null, '', location.pathname); home('Drop one file at a time.'); return; }
  if (e.dataTransfer.files[0]) check(e.dataTransfer.files[0]);
});
document.addEventListener('click', e => {
  if (e.target.closest('.skip')) { e.preventDefault(); main.focus(); return; }  // keep the hash in the address
  const a = e.target.closest('a[href="#"]');
  if (!a) return;
  e.preventDefault(); job++;
  if (location.hash) location.hash = ''; else home();
});
addEventListener('hashchange', route);
route();
