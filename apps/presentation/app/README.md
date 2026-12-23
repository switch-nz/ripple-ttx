# RIPPLE presentations v2.0

A self-contained, offline-capable live presentation system. The presenter controls slides; every audience member's browser follows in real time via WebSocket — no internet required.

## Requirements

- Node.js 16 or newer
- No npm install needed — zero external dependencies

## Quick start

```bash
cd app
node server/server.js
```

Then open:

| Role       | URL                              |
|------------|-----------------------------------|
| Presenter  | http://localhost:3000/presenter?key=… (printed at startup) |
| Audience   | http://localhost:3000/audience   |

For a projector, open the Audience page on the computer connected to it and click **Full screen** (Esc leaves). Slides fill whatever screen they're on, and their text shrinks if there's a lot of it. On a phone the slide takes the shape of the screen, and scrolls if it's still too long.

Share the **Audience** URL with participants on the same network (swap `localhost` for your machine's IP, shown at startup).

### Protecting the speaker view

The speaker (presenter) view — slide editing, speaker notes, and control of what the audience sees — is password protected. Opening `/presenter` without the password shows a password prompt and nothing else; the server sends no slides, notes, or library data until the password is accepted.

**Set your own password** by copying `config.example.json` to `config.json` (next to `package.json`) and editing it:

```json
{ "presenterPassword": "something-long-and-hard-to-guess" }
```

Restart the server after changing it. `config.json` is git-ignored so the password isn't committed; point `SLIDESYNQ_CONFIG=/path/to/config.json` elsewhere if you prefer. A password you set is never printed to the console.

**If you don't set one**, a random key is generated on first run, stored in `data/presenter-key`, and printed at startup as a ready-to-use link (`/presenter?key=…`). `RIPPLE_KEY=…` overrides both (`SLIDESYNQ_KEY` still works, and is what the platform installer sets).

The browser remembers the password after it's accepted. After 10 wrong attempts within a minute, that device is refused for a minute.

Custom port: `PORT=8080 node server/server.js`

Your presentations are saved to `data/library.json` (next to `server/`) and restored when the server starts. Set `DATA_DIR=/some/path` to keep them elsewhere. Back up that folder to keep your decks.

## What's new in v2.0

Joins the two lines that split in July 2026: SlideSynq v1.4 (November) and Ripple v1.8 (July). v1.4 is the base.

**From v1.8:** RIPPLE branding, eight deck themes, the custom theme builder, per-slide title and body colours, the
"Saved" indicator, a total image limit per presentation (~22 MB), and carrying on from the same bullet after a restart.

**Kept from v1.4:** the presenter password and lockout, speaker notes never sent to participants, editing one slide at a time,
error messages when a change is refused, and GIF and transparent image handling.

**New in the merge:** a new slide starts in its presentation's theme, and Auto text colour follows a slide's background when
you change it.

Presentations saved or exported by either earlier version open as they are.

### Themes
Click a swatch above the slide to restyle every slide. The last, rainbow swatch opens the theme builder: background, alternate
background and accent, plus optional title and body text colours. **Auto** picks light or dark text to suit the background.
Any slide can be recoloured afterwards in the slide editor.

## What's new in v1.2

### Multiple presentations
The presenter now opens on a **Library** screen — a grid of every presentation you've created. Click a card to open and present it; whatever you open becomes what the audience sees. From the library you can:

- **+ New Presentation** — create a blank deck
- **Open** — make a deck active and start editing/presenting it
- **⧉ Duplicate** — clone a deck (handy as a template)
- **✎ Rename** — click the presentation's name (in the library or inside the editor's title bar)
- **× Delete** — remove a deck (you must always keep at least one)

### Animated transitions
Each presentation has its own transition style, set from the picker in the editor's sub-bar:

- **None** — instant cut
- **Fade** — crossfade
- **Slide** — slides push in the direction of navigation (reversed on Prev)
- **Zoom** — soft scale + fade

The animation plays for both the presenter's preview and every connected audience screen, and correctly reverses direction when going backwards. Switching between presentations or editing slide content never triggers an animation — only actually stepping through the deck does.

### Import / Export
All fully client-side — no server round-trip, works offline:

- **Export** (per card) — downloads that presentation as a `.json` file
- **Export All** — downloads your whole library as one file
- **Import** — pick a `.json` file; it accepts a single presentation, or a full library export, and adds each as a new presentation in your library

**File format** (what gets exported / what import expects):

```json
{
  "name": "My Presentation",
  "transition": "fade",
  "slides": [
    {
      "title": "Slide title",
      "body": "Line one\nLine two",
      "bg": "#0f172a",
      "accent": "#2563eb",
      "layout": "title",
      "animation": "fade-in",
      "image": "data:image/png;base64,...",
      "imagePosition": "right",
      "titleColor": null,
      "bodyColor": null,
      "notes": "Speaker notes, never shown to the audience"
    }
  ],
  "theme": "midnight"
}
```

`theme` is one of `midnight` / `ocean` / `forest` / `sunset` / `plum` / `crimson` / `slate` / `paper` / `custom` (with `customTheme`: `bg`, `bgAlt`, `accent`, `titleColor`, `bodyColor`). `titleColor` and `bodyColor` are hex colours, or `null` for Auto. `layout` is one of `title` / `bullets` / `center`. `transition` is one of `none` / `fade` / `slide` / `zoom`. `animation` (per-slide content reveal) is one of `none` / `fade-in` / `rise` / `zoom-in`. `image` must be a `data:image/(png|jpeg|gif|webp);base64,...` URL under ~3.3MB decoded, or omitted/`null`; `imagePosition` is one of `left` / `right` / `top` / `background`. Anything malformed or missing falls back to a sane default — the server sanitizes every imported field, so a hand-edited or partial file won't break the app.

A "library export" (from **Export All**) wraps multiple presentations as `{ "presentations": [...] }`; importing that file adds all of them at once.

## What's new in v1.4

### Click-to-build content reveals (PowerPoint-style)
Bullets no longer all pop in together when a slide appears. Now each body line is its own "build" step, revealed one at a time:

- Press **Next** (or → / ↓ / Space): if the current slide has bullets still hidden, the next one pops in using the slide's chosen animation style. Only once every bullet is showing does **Next** actually move to the next slide.
- Press **Prev** (or ← / ↑): un-reveals the last bullet you showed. Once nothing's left to un-reveal, **Prev** goes back a slide — landing on it fully built, exactly as if you'd already clicked through it (matching how PowerPoint's "Previous" behaves).
- **Jumping directly** to a slide — via a thumbnail, or opening/switching presentations — always shows it fully built. Builds are a click-through experience for stepping *forward and backward* through a live talk, not something you have to redo every time you jump around while editing.
- The title, divider, and any image on a slide are never gated behind a click — they show immediately when the slide appears, only the bullet points build one at a time.
- A small **"N/M bullets shown"** counter next to the slide counter shows how many are left to reveal.

This is fully synced: the audience sees each bullet pop in the instant the presenter clicks, same as slide changes always have been.

## What's new in v1.3

### Content animations
Independent from the deck-level transition (which animates *between* slides), each slide now has its own **Content Animation** — how its title, divider, and body lines reveal themselves the moment the slide appears:

- **None** — everything appears at once
- **Fade In** — a simple crossfade
- **Rise** — elements drift up into place
- **Zoom In** — elements grow in from slightly smaller

Elements cascade in with a short stagger (title, then divider, then each line), rather than all animating simultaneously. Set it per-slide in the editor, next to Layout.

### Images
Each slide can now carry an image, placed one of four ways:

- **Left / Right** — image fills one half of the slide, text sits in the other
- **Top** — image banner across the top, text below
- **Background** — image fills the whole slide behind the text, with a dark gradient overlay for legibility (and always gets a subtle built-in zoom-reveal regardless of the slide's animation setting)

Upload from the **Image** field in the slide editor. Images are automatically downscaled (capped at 1400px on the long edge) and re-encoded client-side via canvas before they're ever sent anywhere — so a multi-megabyte phone photo doesn't bloat the sync payload. Images with transparency are saved as PNG (or WebP if the PNG would be too big); opaque images are re-encoded as JPEG; if the result is still too large, it's re-tried at lower quality and smaller sizes. GIFs are stored untouched so they keep animating, and must be under ~2.5 MB. The server independently validates and caps image size on its end too, so a malformed or oversized import can't break anything.

## Other features

- **Real-time sync** — WebSocket broadcast; changes appear instantly on all screens
- **Server-authoritative state** — presenter sends commands, server validates and confirms, everyone receives the same truth
- **Speaker notes** — visible only in Presenter view
- **Keyboard navigation** — Arrow keys or Space to advance (while the editor screen is open)
- **Auto-reconnect** — exponential backoff with a live connection indicator
- **Heartbeat** — dead connections are detected and evicted automatically
- **Zero dependencies** — pure Node.js built-ins only (`http`, `crypto`, `fs`, `net`, `os`)
- **Fully offline** — no CDN, no external fonts, nothing phoned home

## Architecture

```
app/
├── server/
│   ├── server.js       # HTTP + WebSocket server, presentation library & ops
│   └── websocket.js    # RFC-6455 WebSocket implementation (no 'ws' package)
├── public/
│   └── index.html      # Entire client — HTML + CSS + JS, fully self-contained
├── config.example.json  # copy to config.json to set the presenter password
├── package.json
└── README.md
```

### Sync protocol

State is a single **library** object:

```js
{
  presentations: [
    { id, name, slides: [...], transition, currentIndex, createdAt, updatedAt }
  ],
  activeId: "id-of-the-presentation-being-shown",
  lastUpdated: 1699999999999
}
```

The presenter sends commands over its socket; the server validates, mutates the library, and broadcasts the result to every connected client (presenter and audience alike). Each client gets the full `state` once when it connects, then only what changed: `nav` (`{ id, currentIndex, buildStep }`, plus the slide or its text for participants) for Next/Prev/jumps, `deck` (one presentation, plus `activeId`) when a deck is added or edited, `remove` when one is deleted, and `active` when a different deck is selected. Clients never mutate state locally — they always wait for the server's echo, which is what keeps navigation, edits, and deck switches perfectly in sync across every screen.

Commands (`{ type:'cmd', op, payload }`):

| op | payload | effect |
|---|---|---|
| `nav` | `{ currentIndex }` | jump within the active presentation (lands fully built) |
| `advance` / `retreat` | `{}` | Next / Prev, revealing or hiding one bullet at a time |
| `selectPresentation` | `{ id }` | make a presentation active |
| `createPresentation` | `{ name }` | create + activate a blank deck |
| `deletePresentation` | `{ id }` | delete a deck (blocked if it's the last one) |
| `renamePresentation` | `{ id, name }` | rename a deck |
| `duplicatePresentation` | `{ id }` | clone a deck |
| `setTransition` | `{ id, transition }` | change a deck's animation style |
| `setTheme` | `{ id, theme, colors? }` | restyle every slide; `theme: 'custom'` takes `colors` |
| `updateSlides` | `{ id, slides, currentIndex? }` | replace a deck's slide array |
| `updateSlide` | `{ id, slide }` | replace one slide (matched by `slide.id`) |
| `addSlide` | `{ id, slide }` | append a slide and jump to it |
| `deleteSlide` | `{ id, slideId }` | delete one slide; the slide on screen stays on screen |
| `moveSlide` | `{ id, slideId, dir }` | swap a slide with its neighbour (`dir` -1 or 1) without changing what's on screen |
| `importPresentation` | `{ presentation }` | sanitize & add an imported deck (doesn't change what the audience sees) |
| `loadPresentation` | `{ presentation, restart? }` | show a deck under its own `id`, adding it if it isn't here yet; `restart` goes to its first slide |
| `showSlide` | `{ id, slideId }` | show a slide by its id, if that deck is the one on screen |
| `setLogo` | `{ image, tone }` | put a logo on every slide of every deck: a PNG data URL, and `dark`, `light` or `solid` to say what it needs behind it. An empty `image` removes it |

Add a `reqId` (number or string) to a command and the server replies to that socket with `{ type:'result', reqId, ok, error?, warnings }`. Warnings report anything the sanitizer dropped, such as an invalid image. REST responses carry the same `ok` / `error` / `warnings` fields.

- `GET /presenter` and `GET /audience` both serve `index.html`; the client reads `location.pathname` to render the right view
- `ws://host/ws/presenter?key=KEY` — may send commands (`KEY` is the presenter password or generated key); a missing or wrong key is closed with code 4401, and code 4429 after too many wrong attempts
- `ws://host/ws/audience` — read-only, receives `state` broadcasts containing only the slide on screen. Speaker notes, other slides and unrevealed bullets are never sent, so nobody can read ahead. In place of an unrevealed bullet there's filler of about the same length, so the text can be sized for the whole slide
- `GET /api/state` / `POST /api/state` (`{ op, payload }`) — REST fallback for scripted control. Without the key, `GET` returns the same audience view as `/ws/audience`; a wrong key gets 401, and 429 after too many wrong attempts. Send the key as `Authorization: Bearer KEY` (or `X-Ripple-Key: KEY`); POSTs must be `Content-Type: application/json`. No CORS headers are sent, and WebSocket upgrades or POSTs from another origin are refused.

```bash
curl -H "Authorization: Bearer KEY" -H "Content-Type: application/json" -d '{"op":"advance"}' http://localhost:3000/api/state
```
