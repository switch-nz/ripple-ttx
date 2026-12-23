'use strict';
const http   = require('http');
const fs     = require('fs');
const path   = require('path');
const crypto = require('crypto');
const os     = require('os');
const { WSServer } = require('./websocket');

// ── Config ────────────────────────────────────────────────────────────────────
const PORT   = parsePort(process.env.PORT);
const HOST   = process.env.HOST || '0.0.0.0';
const PUBLIC = path.resolve(__dirname, '..', 'public');
const DATA_DIR = process.env.DATA_DIR ? path.resolve(process.env.DATA_DIR) : path.resolve(__dirname, '..', 'data');
const LIBRARY_FILE = path.join(DATA_DIR, 'library.json');
const SAVE_DEBOUNCE_MS = 1000;
const KEY_FILE = path.join(DATA_DIR, 'presenter-key');
const PING_MS = 25000;

const TRANSITIONS      = ['none', 'fade', 'slide', 'zoom'];
const LAYOUTS           = ['title', 'bullets', 'center'];
const ANIMATIONS        = ['none', 'fade-in', 'rise', 'zoom-in'];
const IMAGE_POSITIONS   = ['left', 'right', 'top', 'background'];
const HEX_RE            = /^#[0-9a-fA-F]{3,8}$/;
const ID_RE             = /^[A-Za-z0-9_-]{1,64}$/;
// ── Deck themes ───────────────────────────────────────────────────────────────
// Applying a theme sets the deck's `theme` id and rewrites every slide's
// bg/accent to the theme palette (alternating bg/bgAlt for visual rhythm).
// Individual slides can still be recoloured afterwards in the slide editor.
const THEMES = {
  midnight: { name: 'Midnight', bg: '#0f172a', bgAlt: '#1e293b', accent: '#2563eb' },
  ocean:    { name: 'Ocean',    bg: '#0c4a6e', bgAlt: '#075985', accent: '#38bdf8' },
  forest:   { name: 'Forest',   bg: '#064e3b', bgAlt: '#065f46', accent: '#34d399' },
  sunset:   { name: 'Sunset',   bg: '#431407', bgAlt: '#7c2d12', accent: '#fb923c' },
  plum:     { name: 'Plum',     bg: '#2e1065', bgAlt: '#4c1d95', accent: '#c4b5fd' },
  crimson:  { name: 'Crimson',  bg: '#450a0a', bgAlt: '#7f1d1d', accent: '#f87171' },
  slate:    { name: 'Slate',    bg: '#1c1917', bgAlt: '#292524', accent: '#facc15' },
  paper:    { name: 'Paper',    bg: '#e2e8f0', bgAlt: '#f1f5f9', accent: '#2563eb', dark: true },
};
const THEME_IDS = Object.keys(THEMES);

// Validates a user-supplied custom theme. Returns a clean object or null.
// Every colour must be a hex value; text colours are optional (null = auto,
// derived from the background's luminance).
function sanitizeCustomTheme(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const hex = v => typeof v === 'string' && HEX_RE.test(v) ? v : null;
  const bg = hex(raw.bg), accent = hex(raw.accent);
  if (!bg || !accent) return null; // bg + accent are the minimum
  return {
    bg,
    bgAlt:      hex(raw.bgAlt) || bg,
    accent,
    titleColor: hex(raw.titleColor), // null = auto
    bodyColor:  hex(raw.bodyColor),  // null = auto
  };
}

// Rough perceived luminance of a #rgb/#rrggbb hex — used to auto-pick a
// light or dark text tone for custom backgrounds when no explicit text
// colour is given.
function hexIsLight(hexColor) {
  let h = hexColor.slice(1);
  if (h.length === 3 || h.length === 4) h = h.split('').map(x => x + x).join('').slice(0, 6);
  const r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) > 150;
}

// Data-URL images only (offline app — no remote image fetching), capped size,
// restricted to a handful of common raster formats.
const DATA_IMAGE_RE     = /^data:image\/(png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=]+$/;
const MAX_IMAGE_CHARS   = 4_500_000; // ~3.3MB decoded — client downscales well below this
const MAX_DECK_IMAGE_CHARS = 30_000_000; // ~22MB decoded across a whole deck

// The facilitator's logo, shown in the corner of every slide of every deck. `tone`
// says what the logo needs behind it to be readable: a dark one gets a light panel
// on dark slides, a light one gets a dark panel on light slides.
const LOGO_RE        = /^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/;
const MAX_LOGO_CHARS = 1_200_000;

function sanitizeLogo(raw) {
  const image = raw?.image;
  if (typeof image !== 'string' || image.length > MAX_LOGO_CHARS || !LOGO_RE.test(image)) return null;
  return { image, tone: ['dark', 'light'].includes(raw.tone) ? raw.tone : 'solid' };
}

function parsePort(value) {
  if (value === undefined || value === '') return 3000;
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1 || n > 65535) {
    console.error(`\n✖  Invalid PORT "${value}" — expected a whole number from 1 to 65535.\n`);
    process.exit(1);
  }
  return n;
}

// ── ID / sanitization helpers ───────────────────────────────────────────────
function genId(prefix = 'id') {
  return `${prefix}_${crypto.randomBytes(6).toString('hex')}`;
}

// `warnings` (optional array) collects anything dropped silently, so the
// sender can be told — e.g. an image that failed validation.
function sanitizeSlide(raw, warnings) {
  const hasValidImage =
    typeof raw?.image === 'string' &&
    raw.image.length > 0 &&
    raw.image.length <= MAX_IMAGE_CHARS &&
    DATA_IMAGE_RE.test(raw.image);
  if (!hasValidImage && typeof raw?.image === 'string' && raw.image && warnings) {
    const title = typeof raw.title === 'string' && raw.title ? `"${raw.title.slice(0, 40)}"` : 'a slide';
    warnings.push(`The image on ${title} was dropped: it must be a PNG, JPEG, GIF or WebP under ~3.3 MB.`);
  }

  return {
    id:     (typeof raw?.id === 'string' && ID_RE.test(raw.id)) ? raw.id : genId('s'),
    title:  typeof raw?.title  === 'string' ? raw.title.slice(0, 300)  : 'Untitled',
    body:   typeof raw?.body   === 'string' ? raw.body.slice(0, 4000)  : '',
    bg:     typeof raw?.bg     === 'string' && HEX_RE.test(raw.bg)     ? raw.bg     : '#0f172a',
    accent: typeof raw?.accent === 'string' && HEX_RE.test(raw.accent) ? raw.accent : '#2563eb',
    layout: LAYOUTS.includes(raw?.layout) ? raw.layout : 'bullets',
    notes:  typeof raw?.notes  === 'string' ? raw.notes.slice(0, 4000)  : '',
    animation: ANIMATIONS.includes(raw?.animation) ? raw.animation : 'fade-in',
    // fg is the automatic text tone; titleColor/bodyColor override it (null = Auto)
    fg:     raw?.fg === 'dark' ? 'dark' : 'light',
    titleColor: typeof raw?.titleColor === 'string' && HEX_RE.test(raw.titleColor) ? raw.titleColor : null,
    bodyColor:  typeof raw?.bodyColor  === 'string' && HEX_RE.test(raw.bodyColor)  ? raw.bodyColor  : null,
    image:  hasValidImage ? raw.image : null,
    imagePosition: hasValidImage && IMAGE_POSITIONS.includes(raw?.imagePosition)
      ? raw.imagePosition
      : (hasValidImage ? 'right' : 'none'),
  };
}

function sanitizeSlides(arr, warnings) {
  if (!Array.isArray(arr)) return [];
  if (arr.length > 500 && warnings) warnings.push(`Only the first 500 of ${arr.length} slides were kept.`);
  // Slide ids must be unique within a deck — the editor finds slides by id.
  const seen = new Set();
  let budget = MAX_DECK_IMAGE_CHARS;
  return arr.slice(0, 500).map(raw => {
    const s = sanitizeSlide(raw, warnings);
    while (seen.has(s.id)) s.id = genId('s');
    seen.add(s.id);
    fitImageBudget(s, budget, warnings);
    if (s.image) budget -= s.image.length;
    return s;
  });
}

// Drops a slide's image if it doesn't fit in what's left of the deck's image
// budget. Without a total, 500 slides of legal images could exhaust memory.
function fitImageBudget(slide, budget, warnings) {
  if (!slide.image || slide.image.length <= budget) return;
  slide.image = null;
  slide.imagePosition = 'none';
  if (warnings) warnings.push(`The image on "${slide.title.slice(0, 40)}" was dropped: this presentation has reached its ~22 MB image limit.`);
}

// Image budget left for one slide, given the deck's other slides.
function imageBudgetFor(p, exceptId) {
  return p.slides.reduce((left, s) => left - (s.id !== exceptId && s.image ? s.image.length : 0), MAX_DECK_IMAGE_CHARS);
}

// Theme fields for a deck restored from disk or imported. Anything invalid
// falls back to the default theme rather than rejecting the deck.
function sanitizeTheme(raw) {
  if (raw.theme === 'custom') {
    const customTheme = sanitizeCustomTheme(raw.customTheme);
    if (customTheme) return { theme: 'custom', customTheme };
  }
  return { theme: THEME_IDS.includes(raw.theme) ? raw.theme : 'midnight' };
}

// Number of PowerPoint-style "build" steps a slide has — one per non-empty body
// line. Title/divider/image are always shown immediately; body lines are gated
// behind clicks via the advance/retreat ops.
function countBuildSteps(slide) {
  if (!slide) return 0;
  return String(slide.body || '').split('\n').filter(Boolean).length;
}

function makeBlankPresentation(name) {
  const now = Date.now();
  const slides = [{ id: genId('s'), title: 'New Slide', body: 'Click ✎ to edit this slide', bg: '#0f172a', accent: '#2563eb', layout: 'title', notes: '', animation: 'fade-in', image: null, imagePosition: 'none' }];
  return {
    id:          genId('p'),
    name:        (String(name || 'Untitled Presentation').trim() || 'Untitled Presentation').slice(0, 120),
    slides,
    transition:  'fade',
    theme:       'midnight',
    currentIndex: 0,
    buildStep:   countBuildSteps(slides[0]), // fresh presentation starts fully built
    createdAt:   now,
    updatedAt:   now,
  };
}

// Shared by import and by restoring the saved library from disk. `restore`
// keeps the deck's identity and position; an import always gets a fresh id.
function sanitizePresentation(raw, { restore = false, warnings } = {}) {
  if (!raw || typeof raw !== 'object') return null;
  const slides = sanitizeSlides(raw.slides, warnings);
  if (slides.length === 0) return null;
  const now = Date.now();
  const keep = restore && typeof raw.id === 'string' && ID_RE.test(raw.id);
  const currentIndex = restore
    ? Math.max(0, Math.min(Math.floor(Number(raw.currentIndex)) || 0, slides.length - 1))
    : 0;
  const totalSteps = countBuildSteps(slides[currentIndex]);
  // After a restart, carry on from the bullet that was showing.
  const buildStep = restore && Number.isFinite(raw.buildStep)
    ? Math.max(0, Math.min(Math.floor(raw.buildStep), totalSteps))
    : totalSteps;
  return {
    id: keep ? raw.id : genId('p'),
    name: (String(raw.name || 'Imported Presentation').trim() || 'Imported Presentation').slice(0, 120),
    slides,
    transition: TRANSITIONS.includes(raw.transition) ? raw.transition : 'fade',
    ...sanitizeTheme(raw),
    currentIndex,
    buildStep,
    createdAt: restore && Number.isFinite(raw.createdAt) ? raw.createdAt : now,
    updatedAt: restore && Number.isFinite(raw.updatedAt) ? raw.updatedAt : now,
  };
}

// ── Presenter key / password ────────────────────────────────────────────────
// Every state-changing request, and the speaker view itself, needs this. In
// order of precedence it comes from:
//   1. RIPPLE_KEY, or SLIDESYNQ_KEY (the name the platform installer uses)
//   2. "presenterPassword" in config.json (next to package.json, or wherever
//      SLIDESYNQ_CONFIG points)
//   3. a random key generated once and kept in DATA_DIR/presenter-key, so
//      bookmarked presenter links survive restarts.
const CONFIG_FILE = process.env.SLIDESYNQ_CONFIG
  ? path.resolve(process.env.SLIDESYNQ_CONFIG)
  : path.resolve(__dirname, '..', 'config.json');

function loadConfigPassword() {
  let raw;
  try {
    raw = fs.readFileSync(CONFIG_FILE, 'utf8');
  } catch (e) {
    if (e.code === 'ENOENT') return null;
    throw e;
  }
  let cfg;
  try { cfg = JSON.parse(raw); } catch (e) {
    // Refuse to start rather than quietly ignoring the password someone set.
    console.error(`\n✖  ${CONFIG_FILE} is not valid JSON (${e.message}).\n`);
    process.exit(1);
  }
  let pw = cfg && cfg.presenterPassword;
  if (pw === undefined || pw === null || pw === '') return null;
  if (typeof pw !== 'string') {
    console.error(`\n✖  "presenterPassword" in ${CONFIG_FILE} must be a string.\n`);
    process.exit(1);
  }
  pw = pw.trim(); // the prompt trims what's typed, so match it
  if (!pw) return null;
  if (pw.length < 8) console.warn(`[auth] warning: the presenter password in ${CONFIG_FILE} is shorter than 8 characters`);
  return pw;
}

function loadPresenterKey() {
  for (const name of ['RIPPLE_KEY', 'SLIDESYNQ_KEY']) {
    if (process.env[name]) return { key: process.env[name], source: name };
  }
  const pw = loadConfigPassword();
  if (pw) return { key: pw, source: path.basename(CONFIG_FILE) };
  return { key: loadGeneratedKey(), source: null };
}

function loadGeneratedKey() {
  try {
    const k = fs.readFileSync(KEY_FILE, 'utf8').trim();
    if (k) return k;
  } catch (_) {}
  const k = crypto.randomBytes(9).toString('base64url');
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(KEY_FILE, k + '\n', { mode: 0o600 });
  } catch (e) {
    console.error('[auth] could not save presenter key:', e.message);
  }
  return k;
}
const { key: PRESENTER_KEY, source: KEY_SOURCE } = loadPresenterKey();

function isPresenterKey(k) {
  if (typeof k !== 'string' || !k) return false;
  const a = crypto.createHash('sha256').update(k).digest();
  const b = crypto.createHash('sha256').update(PRESENTER_KEY).digest();
  return crypto.timingSafeEqual(a, b);
}

// A memorable password can be guessed, so after MAX_AUTH_FAILURES wrong
// attempts from one address within AUTH_WINDOW_MS, that address is refused for
// AUTH_LOCKOUT_MS — even with the right password.
const MAX_AUTH_FAILURES = 10;
const AUTH_WINDOW_MS    = 60_000;
const AUTH_LOCKOUT_MS   = 60_000;
const authFailures = new Map(); // ip → { count, first, lockedUntil }

// Behind nginx every connection comes from this machine, so use the address nginx
// passes on. Otherwise one participant's wrong guesses would lock out the presenter.
// Only believed from this machine: anyone else could make the header up.
function clientAddress(req) {
  const ip = req.socket.remoteAddress || '?';
  const local = ip === '::1' || /^(::ffff:)?127\./.test(ip);
  return (local && req.headers['x-real-ip']) || ip;
}

// → 'ok' | 'missing' | 'wrong' | 'locked'
function checkPresenterKey(req, k) {
  const ip = clientAddress(req);
  const now = Date.now();
  let f = authFailures.get(ip);
  if (f && f.lockedUntil > now) return 'locked';
  if (!k) return 'missing';
  if (isPresenterKey(k)) { authFailures.delete(ip); return 'ok'; }
  if (!f || now - f.first > AUTH_WINDOW_MS) f = { count: 0, first: now, lockedUntil: 0 };
  f.count += 1;
  if (f.count >= MAX_AUTH_FAILURES) {
    f.lockedUntil = now + AUTH_LOCKOUT_MS;
    console.warn(`[auth] ${f.count} wrong presenter passwords from ${ip} — refusing it for ${AUTH_LOCKOUT_MS / 1000}s`);
  }
  authFailures.set(ip, f);
  return 'wrong';
}

setInterval(() => {
  const now = Date.now();
  for (const [ip, f] of authFailures) {
    if (f.lockedUntil <= now && now - f.first > AUTH_WINDOW_MS) authFailures.delete(ip);
  }
}, AUTH_WINDOW_MS).unref();

function requestKey(req) {
  const auth = req.headers.authorization || '';
  if (auth.startsWith('Bearer ')) return auth.slice(7).trim();
  return req.headers['x-ripple-key'] || req.headers['x-slidesynq-key'] || '';
}

// Browsers always send Origin on WebSocket upgrades and cross-site POSTs;
// scripts (curl etc.) usually don't, and are covered by the key instead.
function isSameOrigin(req) {
  const origin = req.headers.origin;
  if (!origin) return true;
  try { return new URL(origin).host === req.headers.host; } catch (_) { return false; }
}

// ── Library (authoritative state) ───────────────────────────────────────────
// Seed content for a first run; replaced by data/library.json when it exists.
let library = {
  presentations: [
    {
      id: 'p_welcome',
      name: 'Welcome to RIPPLE',
      transition: 'fade',
      theme: 'midnight',
      currentIndex: 0,
      buildStep: 2, // seed slide 1 has 2 body lines — start fully built
      createdAt: Date.now(),
      updatedAt: Date.now(),
      slides: [
        {
          id: 's1', title: 'Welcome to RIPPLE',
          body: 'A live, presenter-controlled slide experience.\n\nParticipants join from their own device and follow along in real time.',
          bg: '#0f172a', accent: '#2563eb', layout: 'title',
          notes: 'Greet the audience. Confirm everyone has the URL open on their device before advancing.',
          animation: 'fade-in', image: null, imagePosition: 'none',
        },
        {
          id: 's2', title: 'How it works',
          body: '① Presenter creates slides & speaker notes\n② Participants open the Audience URL\n③ Presenter controls the pace — participants follow automatically',
          bg: '#0f172a', accent: '#2563eb', layout: 'bullets',
          notes: 'Walk through each step slowly. Emphasise that participants cannot jump ahead.',
          animation: 'rise', image: null, imagePosition: 'none',
        },
        {
          id: 's3', title: 'Real-time sync',
          body: 'Every slide change is broadcast instantly via WebSocket.\n\nNo refresh needed. No app to install. Works offline on your local network.',
          bg: '#1e1b4b', accent: '#a78bfa', layout: 'center',
          notes: 'Advance the slide live to prove the point. Say "watch your screens" before clicking.',
          animation: 'zoom-in', image: null, imagePosition: 'none',
        },
        {
          id: 's4', title: 'Thank you',
          body: 'Questions?',
          bg: '#0f172a', accent: '#2563eb', layout: 'title',
          notes: 'Open the floor for Q&A. Budget 10 minutes for discussion.',
          animation: 'fade-in', image: null, imagePosition: 'none',
        },
      ],
    },
  ],
  activeId: 'p_welcome',
  logo: null,
  lastUpdated: Date.now(),
};

// ── Persistence ─────────────────────────────────────────────────────────────
// The library is saved to DATA_DIR/library.json (debounced, write-then-rename
// so a crash mid-write never leaves a truncated file) and restored on startup.
function loadLibrary() {
  let raw;
  try {
    raw = JSON.parse(fs.readFileSync(LIBRARY_FILE, 'utf8'));
  } catch (e) {
    if (e.code === 'ENOENT') return null;
    // Unreadable file: move it aside rather than overwrite it on the next save.
    const aside = `${LIBRARY_FILE}.corrupt-${Date.now()}`;
    try { fs.renameSync(LIBRARY_FILE, aside); } catch (_) {}
    console.error(`[data] could not read ${LIBRARY_FILE} (${e.message}); moved it to ${aside}`);
    return null;
  }
  const seen = new Set();
  const presentations = (Array.isArray(raw?.presentations) ? raw.presentations : [])
    .map(p => sanitizePresentation(p, { restore: true }))
    .filter(Boolean);
  for (const p of presentations) {
    while (seen.has(p.id)) p.id = genId('p');
    seen.add(p.id);
  }
  if (presentations.length === 0) return null;
  return {
    presentations,
    activeId: seen.has(raw.activeId) ? raw.activeId : presentations[0].id,
    logo: sanitizeLogo(raw.logo),
    lastUpdated: Date.now(),
  };
}

let saveTimer = null, saving = false, saveAgain = false;

function scheduleSave() {
  if (saveTimer) return;
  saveTimer = setTimeout(() => { saveTimer = null; saveLibrary(); }, SAVE_DEBOUNCE_MS);
}

function saveLibrary() {
  if (saving) { saveAgain = true; return; }
  saving = true;
  const tmp = LIBRARY_FILE + '.tmp';
  fs.promises.mkdir(DATA_DIR, { recursive: true })
    .then(() => fs.promises.writeFile(tmp, JSON.stringify(library)))
    .then(() => fs.promises.rename(tmp, LIBRARY_FILE))
    .then(() => reportSave(null))
    .catch(e => { console.error('[data] save failed:', e.message); reportSave(e); })
    .finally(() => {
      saving = false;
      if (saveAgain) { saveAgain = false; saveLibrary(); }
    });
}

// Tell presenters whether the last change reached the disk, so a full disk or a
// permissions problem is noticed during the talk and not after it.
function reportSave(err) {
  broadcast(presenters, { type: 'saved', payload: { ok: !err, error: err ? err.message : null } });
}

function saveLibrarySync() {
  clearTimeout(saveTimer); saveTimer = null;
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(LIBRARY_FILE + '.tmp', JSON.stringify(library));
    fs.renameSync(LIBRARY_FILE + '.tmp', LIBRARY_FILE);
  } catch (e) {
    console.error('[data] save failed:', e.message);
  }
}

library = loadLibrary() || library;

function findPres(id) {
  return library.presentations.find(p => p.id === id) || null;
}

// ── Operations ────────────────────────────────────────────────────────────────
// Each op mutates `library` and returns false (rejected) or a change record
// saying what to broadcast:
//   { kind: 'nav',    id }  position/build step of a deck changed
//   { kind: 'deck',   id }  a deck was added or its content changed
//   { kind: 'remove', id }  a deck was deleted
//   { kind: 'active' }      only the active deck changed
//   { kind: 'logo' }        the logo on every slide changed
const nav    = id => ({ kind: 'nav', id });
const bullet = id => ({ kind: 'nav', id, bullet: true }); // same slide, one bullet more or less
const deck   = id => ({ kind: 'deck', id });

const OPS = {
  // Direct jump to an arbitrary slide (thumbnail/dot click) — always lands fully built.
  nav(payload) {
    const p = findPres(library.activeId);
    if (!p) return false;
    const max = p.slides.length - 1;
    p.currentIndex = Math.max(0, Math.min(Number(payload.currentIndex) || 0, max));
    p.buildStep = countBuildSteps(p.slides[p.currentIndex]);
    return nav(p.id);
  },

  // PowerPoint-style "Next": reveal the next bullet on the current slide if any
  // remain, otherwise actually advance to the next slide (landing un-built).
  advance() {
    const p = findPres(library.activeId);
    if (!p) return false;
    const slide = p.slides[p.currentIndex];
    const total = countBuildSteps(slide);
    const step  = p.buildStep || 0;
    if (step < total) {
      p.buildStep = step + 1;
      return bullet(p.id);
    }
    if (p.currentIndex >= p.slides.length - 1) return false; // already at the very end
    p.currentIndex += 1;
    p.buildStep = 0;
    return nav(p.id);
  },

  // PowerPoint-style "Previous": un-reveal the last bullet if any are showing,
  // otherwise go back a slide and land on it fully built.
  retreat() {
    const p = findPres(library.activeId);
    if (!p) return false;
    const step = p.buildStep || 0;
    if (step > 0) {
      p.buildStep = step - 1;
      return bullet(p.id);
    }
    if (p.currentIndex <= 0) return false; // already at the very start
    p.currentIndex -= 1;
    p.buildStep = countBuildSteps(p.slides[p.currentIndex]);
    return nav(p.id);
  },

  selectPresentation(payload) {
    const p = findPres(payload.id);
    if (!p) return false;
    library.activeId = p.id;
    return { kind: 'active' };
  },

  createPresentation(payload) {
    const p = makeBlankPresentation(payload.name);
    library.presentations.push(p);
    library.activeId = p.id;
    return deck(p.id);
  },

  deletePresentation(payload) {
    const idx = library.presentations.findIndex(p => p.id === payload.id);
    if (idx === -1) return false;
    if (library.presentations.length === 1) return false; // always keep ≥1
    library.presentations.splice(idx, 1);
    if (library.activeId === payload.id) {
      library.activeId = library.presentations[0].id;
    }
    return { kind: 'remove', id: payload.id };
  },

  renamePresentation(payload) {
    const p = findPres(payload.id);
    if (!p) return false;
    const name = String(payload.name || '').trim();
    if (!name) return false;
    p.name = name.slice(0, 120);
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  duplicatePresentation(payload) {
    const p = findPres(payload.id);
    if (!p) return false;
    const clone = JSON.parse(JSON.stringify(p));
    clone.id = genId('p');
    clone.name = (p.name + ' (copy)').slice(0, 120);
    clone.currentIndex = 0;
    clone.buildStep = countBuildSteps(clone.slides[0]);
    clone.createdAt = Date.now();
    clone.updatedAt = Date.now();
    library.presentations.push(clone);
    return deck(clone.id);
  },

  setTransition(payload) {
    const p = findPres(payload.id);
    if (!p) return false;
    if (!TRANSITIONS.includes(payload.transition)) return false;
    p.transition = payload.transition;
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Apply a preset theme: records the theme id and recolours every slide to the
  // theme palette (alternating bg/bgAlt), including the text tone for light themes.
  setTheme(payload) {
    const p = findPres(payload.id);
    if (!p) return false;

    let palette;
    if (payload.theme === 'custom') {
      palette = sanitizeCustomTheme(payload.colors);
      if (!palette) return false;
      p.theme = 'custom';
      p.customTheme = palette;
    } else {
      if (!THEME_IDS.includes(payload.theme)) return false;
      const preset = THEMES[payload.theme];
      p.theme = payload.theme;
      delete p.customTheme;
      palette = { bg: preset.bg, bgAlt: preset.bgAlt, accent: preset.accent, titleColor: null, bodyColor: null, _dark: !!preset.dark };
    }

    p.slides.forEach((s, i) => {
      s.bg     = i % 2 === 0 ? palette.bg : palette.bgAlt;
      s.accent = palette.accent;
      // fg drives the automatic text tone; explicit per-slide overrides are
      // cleared so the freshly applied theme reads consistently, then the
      // theme's own text colours (if any) are set as the new overrides.
      s.fg = palette._dark !== undefined
        ? (palette._dark ? 'dark' : 'light')
        : (hexIsLight(s.bg) ? 'dark' : 'light');
      s.titleColor = palette.titleColor;
      s.bodyColor  = palette.bodyColor;
    });
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Replace a whole slide array (REST/scripted use). The editor uses the
  // per-slide ops below so it never has to re-upload every image in the deck.
  updateSlides(payload, warnings) {
    const p = findPres(payload.id);
    if (!p) return false;
    const slides = sanitizeSlides(payload.slides, warnings);
    if (slides.length === 0) return false;
    p.slides = slides;
    if (payload.currentIndex !== undefined) {
      p.currentIndex = Math.max(0, Math.min(Number(payload.currentIndex) || 0, slides.length - 1));
    } else {
      p.currentIndex = Math.min(p.currentIndex, slides.length - 1);
    }
    p.buildStep = countBuildSteps(p.slides[p.currentIndex]); // edits always land fully revealed
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Replace one slide, matched by id.
  updateSlide(payload, warnings) {
    const p = findPres(payload.id);
    if (!p || !payload.slide || typeof payload.slide !== 'object') return false;
    const idx = p.slides.findIndex(s => s.id === payload.slide.id);
    if (idx === -1) return false;
    const slide = sanitizeSlide(payload.slide, warnings);
    fitImageBudget(slide, imageBudgetFor(p, slide.id), warnings);
    p.slides[idx] = slide;
    if (idx === p.currentIndex) p.buildStep = countBuildSteps(p.slides[idx]); // edits land fully revealed
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Append a slide and jump to it. The client may pick the id (so it can open
  // the editor on it straight away); it's replaced if invalid or taken.
  addSlide(payload, warnings) {
    const p = findPres(payload.id);
    if (!p || p.slides.length >= 500) return false;
    const slide = sanitizeSlide(payload.slide, warnings);
    while (p.slides.some(s => s.id === slide.id)) slide.id = genId('s');
    fitImageBudget(slide, imageBudgetFor(p, slide.id), warnings);
    p.slides.push(slide);
    p.currentIndex = p.slides.length - 1;
    p.buildStep = countBuildSteps(slide);
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Delete one slide by id. The audience keeps seeing the slide they were on:
  // deleting an earlier slide shifts the index down instead of moving them on.
  deleteSlide(payload) {
    const p = findPres(payload.id);
    if (!p || p.slides.length <= 1) return false;
    const idx = p.slides.findIndex(s => s.id === payload.slideId);
    if (idx === -1) return false;
    p.slides.splice(idx, 1);
    if (idx < p.currentIndex) {
      p.currentIndex -= 1;
    } else if (idx === p.currentIndex) {
      p.currentIndex = Math.min(p.currentIndex, p.slides.length - 1);
      p.buildStep = countBuildSteps(p.slides[p.currentIndex]);
    }
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  // Swap a slide with its neighbour (dir -1 or +1). The current position follows
  // whatever slide was on screen, so reordering never changes what's shown.
  moveSlide(payload) {
    const p = findPres(payload.id);
    if (!p) return false;
    const idx = p.slides.findIndex(s => s.id === payload.slideId);
    const to  = idx + (payload.dir === -1 ? -1 : 1);
    if (idx === -1 || to < 0 || to >= p.slides.length) return false;
    const currentId = p.slides[p.currentIndex].id;
    [p.slides[idx], p.slides[to]] = [p.slides[to], p.slides[idx]];
    p.currentIndex = p.slides.findIndex(s => s.id === currentId);
    p.updatedAt = Date.now();
    return deck(p.id);
  },

  importPresentation(payload, warnings) {
    const p = sanitizePresentation(payload.presentation, { warnings });
    if (!p) return false;
    library.presentations.push(p);
    return deck(p.id);
  },

  // For the control panel: put an exercise's deck on screen under an id of its
  // own choosing. A deck already here under that id is kept, with any edits.
  // `restart` goes back to the first slide.
  loadPresentation(payload, warnings) {
    const id = payload.presentation?.id;
    if (typeof id !== 'string' || !ID_RE.test(id)) return false;
    let p = findPres(id);
    const added = !p;
    if (added) {
      p = sanitizePresentation(payload.presentation, { restore: true, warnings });
      if (!p) return false;
      library.presentations.push(p);
      // Slides without colours of their own take the theme's
      if (!payload.presentation.slides.some(s => s?.bg)) OPS.setTheme({ id, theme: p.theme });
    }
    if (added || payload.restart) {
      p.currentIndex = 0;
      p.buildStep = countBuildSteps(p.slides[0]);
    }
    library.activeId = id;
    return deck(id);
  },

  // Show a slide by its id, so it's found after slides are added or reordered.
  // Only within the deck on screen: never takes the screen from another one.
  showSlide(payload) {
    const p = findPres(payload.id);
    if (!p || p.id !== library.activeId) return false;
    const idx = p.slides.findIndex(s => s.id === payload.slideId);
    if (idx === -1) return false;
    p.currentIndex = idx;
    p.buildStep = countBuildSteps(p.slides[idx]);
    return nav(p.id);
  },

  // One logo for the whole server, not per deck. An empty image takes it away.
  setLogo(payload) {
    const logo = sanitizeLogo(payload);
    if (!logo && payload.image) return false;
    library.logo = logo;
    return { kind: 'logo' };
  },
};

// Returns { ok, error?, warnings } so the sender can be told what happened.
function applyOp(op, payload) {
  // Own-property lookup only — otherwise ops like "valueOf" or "constructor"
  // resolve to Object.prototype methods and throw.
  if (typeof op !== 'string' || !Object.prototype.hasOwnProperty.call(OPS, op)) {
    return { ok: false, error: `Unknown op "${String(op).slice(0, 40)}"`, warnings: [] };
  }
  const warnings = [];
  const prevActiveId = library.activeId;
  const change = OPS[op](payload && typeof payload === 'object' ? payload : {}, warnings);
  if (!change) return { ok: false, error: `The server rejected "${op}" (invalid payload or nothing to do)`, warnings };
  library.lastUpdated = Date.now();
  scheduleSave();
  broadcastChange(change, prevActiveId);
  return { ok: true, warnings };
}

// ── Client pools ───────────────────────────────────────────────────────────────
const presenters = new Set();
const audience   = new Set();

function broadcast(pool, msg) {
  if (pool.size === 0) return;
  const text = JSON.stringify(msg);
  for (const c of pool) { try { c.send(text); } catch (_) {} }
}

// Bullets that haven't been revealed go out as filler of about the same length,
// rounded up. Screens can then size the text for the whole slide from the start,
// without being given any of it.
const filler = line => Array(Math.ceil(line.length / 20)).fill('nnnn nnnn nnnn nnnn').join(' ');
function shownBody(slide, buildStep) {
  return String(slide.body || '').split('\n').filter(Boolean)
    .map((line, i) => i < buildStep ? line : filler(line)).join('\n');
}

function shownSlide(p) {
  const { notes, ...slide } = p.slides[p.currentIndex];
  return { ...slide, body: shownBody(slide, p.buildStep || 0) };
}

// What audience sockets (and keyless API reads) may see: only the slide being
// shown, without speaker notes. The others are empty, so nobody can read ahead
// in their browser. Same shape as the library so clients share code.
function audienceDeck(p) {
  return { ...p, slides: p.slides.map((_, i) => i === p.currentIndex ? shownSlide(p) : {}) };
}

function audienceView() {
  const p = findPres(library.activeId);
  return {
    presentations: p ? [audienceDeck(p)] : [],
    activeId: p ? p.id : null,
    logo: library.logo,
    lastUpdated: library.lastUpdated,
  };
}

// Send each client only what changed. Full `state` goes out on connect; after
// that a Next press is a small `nav` message instead of the whole library
// (images included) to every screen. The audience's carries the slide it moves
// to, or just the text when only a bullet changed.
function broadcastChange(change, prevActiveId) {
  const activeId = library.activeId;

  if (change.kind === 'nav') {
    const p = findPres(change.id);
    const msg = { type: 'nav', payload: { id: p.id, currentIndex: p.currentIndex, buildStep: p.buildStep } };
    broadcast(presenters, msg);
    if (p.id === activeId) {
      const slide = shownSlide(p);
      broadcast(audience, { type: 'nav', payload: { ...msg.payload, ...(change.bullet ? { body: slide.body } : { slide }) } });
    }
    return;
  }

  if (change.kind === 'deck')        broadcast(presenters, { type: 'deck', payload: findPres(change.id), activeId });
  else if (change.kind === 'remove') broadcast(presenters, { type: 'remove', payload: { id: change.id }, activeId });
  else if (change.kind === 'active') broadcast(presenters, { type: 'active', activeId });
  else if (change.kind === 'logo')   broadcast(presenters, { type: 'logo', payload: library.logo });

  if (activeId !== prevActiveId || change.id === activeId || change.kind === 'logo') {
    broadcast(audience, { type: 'state', payload: audienceView() });
  }
}

function pushCounts() {
  broadcast(presenters, {
    type: 'counts',
    payload: { presenters: presenters.size, audience: audience.size },
  });
}

// ── MIME map ──────────────────────────────────────────────────────────────────
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js':   'application/javascript; charset=utf-8',
  '.css':  'text/css; charset=utf-8',
  '.json': 'application/json',
  '.ico':  'image/x-icon',
  '.png':  'image/png',
  '.svg':  'image/svg+xml',
  '.woff2':'font/woff2',
  '.woff': 'font/woff',
};

// ── Static file serving ───────────────────────────────────────────────────────
function serveStatic(req, res) {
  let urlPath = req.url.split('?')[0];
  if (urlPath === '/' || urlPath === '/presenter' || urlPath === '/audience') {
    urlPath = '/index.html';
  }
  const filePath = path.join(PUBLIC, path.normalize(urlPath));
  if (!filePath.startsWith(PUBLIC + path.sep) && filePath !== PUBLIC) {
    res.writeHead(403); res.end('Forbidden'); return;
  }
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); res.end('Not found'); return; }
    const mime = MIME[path.extname(filePath).toLowerCase()] || 'application/octet-stream';
    res.writeHead(200, {
      'Content-Type': mime,
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      'X-Frame-Options': 'DENY',        // can't be embedded in another page
      'Referrer-Policy': 'no-referrer', // never leak ?key= to another site
    });
    res.end(data);
  });
}

// ── REST API ──────────────────────────────────────────────────────────────────
function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    req.on('data', c => {
      total += c.length;
      if (total > 40 * 1024 * 1024) { req.destroy(); reject(new Error('Too large')); return; }
      chunks.push(c);
    });
    req.on('end',   () => { try { resolve(JSON.parse(Buffer.concat(chunks))); } catch (e) { reject(e); } });
    req.on('error', reject);
  });
}

function sendJSON(res, status, obj) {
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(obj));
}

// No CORS headers on purpose: the bundled client is same-origin, and scripts
// don't need them. Writes require the presenter key.
async function handleAPI(req, res) {
  const urlPath = req.url.split('?')[0];

  if (urlPath === '/api/state' && req.method === 'GET') {
    const auth = checkPresenterKey(req, requestKey(req));
    if (auth === 'locked') return sendJSON(res, 429, { ok: false, error: 'Too many wrong passwords — try again in a minute' });
    if (auth === 'wrong')  return sendJSON(res, 401, { ok: false, error: 'Wrong presenter password' });
    return sendJSON(res, 200, { ok: true, state: auth === 'ok' ? library : audienceView() });
  }

  // Generic op dispatch for scripted/REST control: { op, payload }
  if (urlPath === '/api/state' && req.method === 'POST') {
    if (!isSameOrigin(req)) return sendJSON(res, 403, { ok: false, error: 'Cross-origin request refused' });
    const auth = checkPresenterKey(req, requestKey(req));
    if (auth === 'locked') return sendJSON(res, 429, { ok: false, error: 'Too many wrong passwords — try again in a minute' });
    if (auth !== 'ok')     return sendJSON(res, 401, { ok: false, error: 'Presenter password required' });
    if (!/^application\/json\b/i.test(req.headers['content-type'] || '')) {
      return sendJSON(res, 415, { ok: false, error: 'Content-Type must be application/json' });
    }
    try {
      const body = await readBody(req);
      if (!body || typeof body !== 'object') throw new Error('Body must be a JSON object');
      const result = applyOp(body.op, body.payload);
      if (!result.ok) return sendJSON(res, 400, result);
      sendJSON(res, 200, { ...result, state: library });
    } catch (e) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: false, error: e.message }));
    }
    return;
  }

  res.writeHead(404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ ok: false, error: 'Not found' }));
}

// ── HTTP server ───────────────────────────────────────────────────────────────
const httpServer = http.createServer(async (req, res) => {
  try {
    if (req.url.startsWith('/api/')) await handleAPI(req, res);
    else serveStatic(req, res);
  } catch (e) {
    console.error('[http] error', e);
    if (!res.headersSent) { res.writeHead(500); res.end('Internal error'); }
  }
});

// ── WebSocket server ──────────────────────────────────────────────────────────
const WS_PATHS = ['/ws/presenter', '/ws/audience'];
const wss = new WSServer(httpServer, {
  verifyClient: req => WS_PATHS.includes((req.url || '').split('?')[0]) && isSameOrigin(req),
});

wss.on('connection', (client, req) => {
  const url         = new URL(req.url || '/', 'http://localhost');
  const isPresenter = url.pathname === '/ws/presenter';
  const pool        = isPresenter ? presenters : audience;

  // 4401/4429 tell the client to stop reconnecting and ask for the password.
  if (isPresenter) {
    const auth = checkPresenterKey(req, url.searchParams.get('key'));
    if (auth === 'locked') { client.close(4429, 'Too many wrong passwords'); return; }
    if (auth !== 'ok')     { client.close(4401, auth === 'missing' ? 'Password required' : 'Wrong password'); return; }
  }

  pool.add(client);
  console.log(`[ws] ${isPresenter ? 'presenter' : 'audience '} + (p=${presenters.size} a=${audience.size})`);

  client.send(JSON.stringify({ type: 'state', payload: isPresenter ? library : audienceView() }));
  pushCounts();

  client.on('message', (raw) => {
    if (!isPresenter) return; // audience is read-only
    let msg;
    try { msg = JSON.parse(raw); } catch (_) { return; }
    if (!msg || typeof msg !== 'object' || msg.type !== 'cmd') return;
    // Never let one bad command take the whole server (and every live talk) down.
    let result;
    try {
      result = applyOp(msg.op, msg.payload);
    } catch (e) {
      console.error('[ws] command failed', msg.op, e);
      result = { ok: false, error: 'Internal error', warnings: [] };
    }
    // Commands that carry a reqId get a reply, so the presenter UI can report
    // rejections and warnings instead of failing silently.
    if (typeof msg.reqId === 'number' || typeof msg.reqId === 'string') {
      client.send(JSON.stringify({ type: 'result', reqId: msg.reqId, ...result }));
    }
  });

  const cleanup = () => {
    if (!pool.has(client)) return;
    pool.delete(client);
    console.log(`[ws] ${isPresenter ? 'presenter' : 'audience '} - (p=${presenters.size} a=${audience.size})`);
    pushCounts();
  };

  client.on('close', cleanup);
});

// ── Heartbeat ─────────────────────────────────────────────────────────────────
setInterval(() => {
  for (const c of [...presenters, ...audience]) {
    if (!c.alive) {
      console.log('[ws] evicting unresponsive client');
      c.terminate();
    } else {
      c.alive = false;
      c.ping();
    }
  }
}, PING_MS);

// ── Startup ───────────────────────────────────────────────────────────────────
httpServer.listen(PORT, HOST, () => {
  const ips = Object.values(os.networkInterfaces()).flat()
    .filter(i => i && i.family === 'IPv4' && !i.internal)
    .map(i => i.address);

  const W = 54;
  const row = s => `║  ${s.padEnd(W - 4)}║`;
  console.log('\n╔' + '═'.repeat(W - 2) + '╗');
  console.log(row('RIPPLE Presentations'));
  console.log('╠' + '═'.repeat(W - 2) + '╣');
  console.log(row(`Local:      http://localhost:${PORT}`));
  for (const ip of ips) console.log(row(`Network:    http://${ip}:${PORT}`));
  console.log('╠' + '═'.repeat(W - 2) + '╣');
  // A password the user chose is never echoed to the console; a generated key
  // is, since printing it is the only way to hand it over.
  if (KEY_SOURCE) {
    console.log(row(`Presenter:  http://localhost:${PORT}/presenter`));
    console.log(row(`            (password set in ${KEY_SOURCE})`));
  } else {
    console.log(row(`Presenter:  http://localhost:${PORT}/presenter?key=${PRESENTER_KEY}`));
  }
  console.log(row(`Audience:   http://localhost:${PORT}/audience`));
  console.log('╚' + '═'.repeat(W - 2) + '╝\n');
});

httpServer.on('error', e => {
  if (e.code === 'EADDRINUSE') {
    console.error(`\n✖  Port ${PORT} in use. Try: PORT=3001 node server/server.js\n`);
    process.exit(1);
  }
  throw e;
});

function shutdown() {
  if (saveTimer || saving) saveLibrarySync();
  httpServer.close();
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT',  shutdown);

// Save what we have before an unexpected crash takes the process down; the
// service manager then restarts it where it left off.
function crash(kind, e) {
  console.error(`[fatal] ${kind}:`, e);
  if (saveTimer || saving) saveLibrarySync();
  process.exit(1);
}
process.on('uncaughtException',  e => crash('uncaught exception', e));
process.on('unhandledRejection', e => crash('unhandled rejection', e));
