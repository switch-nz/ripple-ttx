# RIPPLE Control Panel v2

Facilitator console for the RIPPLE offline TTX platform. Python and one web page, no dependencies, no internet. Runs on Raspberry Pi (ARM) and x86 with Python 3.8+.

## What it does

| Tab | For the facilitator |
|---|---|
| **Run** | Big exercise clock (start / pause / resume / end, ±1/5 min nudges), next-inject countdown, full inject timeline with *Send now*, *Hold*, *Skip*, *Re-send*, preview with facilitator notes, and emails, social media posts and news stories that aren't in the exercise. Auto-send can be switched off so every inject waits for you. Before a run, **Check everything** tries the emails, websites, shared files and slides, and says what to fix. |
| **Participants** | A new server has one mailbox for each role in the chosen exercise, such as `comms@ripple.rpl` and `security@ripple.rpl`, or `comms@blue.ripple.rpl` in a team. Untick the roles a team doesn't have, and their messages go to everyone in it. Or choose a mailbox for each person: add people one at a time or paste a list; usernames and passwords fill themselves in. *Save & apply* rewrites the Dovecot passwd-file and Postfix vmailbox map, then runs postmap/reload. Prints credential slips. |
| **Report** | Begins by itself when an exercise starts, and records what was sent and when. *+ Note* here and on the Run tab keeps the exercise time. Add a result for each objective, agreed actions and a summary, open a short feedback form for participants, then *View and print* (or save as a PDF). *Quick notes* on the Run tab save "went well" or "to improve" for a team in one tap, and you can add the words later. It also records when each team first replied to each email, posted on social media and changed its website. Each team also keeps its own log, written by note takers it chooses: read them all here, and choose which entries go in the main part of the report. Every run keeps its own report, and a reset leaves them alone. |
| **Teams** | On the Participants tab. Several groups can do the exercise side by side, each with its own organisation's website, email addresses, file shares and login. They share the social media and news sites, where each has its own account for the organisation. Send an inject to every team or one, see one team's websites, sort replies by team and reset one team alone. Needs a command that makes them (*Settings → Teams*), which RIPPLE's installer sets up. |
| **Team sheets** | Prints a page for each team with its people, logins and addresses, in the colours of the exercise's organisation. A switch lets teams open the same page on their own screens, with a code for each team. The same code opens the team's log. |
| **Exercises** | Lists every exercise pack, flags missing files or bad JSON, selects the exercise to run, shows the facilitator briefing. Create and edit your own here: see "Making your own exercise". |
| **Websites** | Simulate a defacement or an outage on the platform's hosted sites by swapping in an `index.html`, with one-click restore. See below. |
| **Reset** | Soft reset with a checklist: rewind run, empty mailboxes (`doveadm expunge`), clear shares, restore websites, undo what was written on them since the exercise started, clear the CTF scores, empty extra state paths, run restart commands. Type `RESET` to confirm. |
| **Settings** | Name, Wi-Fi details for team sheets, time zone, file share password, social media sign-up, logo and facilitator login. Make logins for co-facilitators and observers. Shut down or restart the server. Every path and command is under Advanced. |
| **Log** | Everything that happened, with wall-clock and exercise time. |

### Co-facilitators and observers

Optional, under *Settings → Other people's logins*. Type a name, choose what they can do, and hand over the username and password it shows. Each person's name goes on the notes they write.

| | Main login | Co-facilitator | Observer |
|---|---|---|---|
| Follow the exercise, read and print the report, write notes | Yes | Yes | Yes, and change only their own notes |
| Run the clock, send injects, change websites | Yes | Yes | No |
| Choose or edit exercises, teams, mailboxes, team sheets, reset | Yes | Yes | No |
| See participants' and teams' passwords | Yes | Yes | No |
| Settings, logins, logo, shutting down, backups, updates | Yes | No | No |

A new password or removing a login signs that person out straight away. Lost passwords can't be looked up: make a new one.

## Try it safely first

```bash
python3 ripple_panel.py --dry-run
# open http://localhost:8088, choose a login, pick "Murky Waters"
```

Dry-run runs no commands, writes emails as `.eml` files to `./outbox/`, and redirects every system path (Dovecot, Postfix, shares, reset paths) into `./sandbox/`. Inspect those folders to see exactly what live mode would do.

To see the first-start wizard, open Settings and choose **Run set-up again**. RIPPLE's installer writes `"setup_done": false` in
`config.json`, so it opens by itself on a new server.

## Install on a server that isn't RIPPLE

RIPPLE's installer sets the panel up for you. These steps are for running it by itself.

```bash
sudo mkdir -p /opt/ripple-panel && sudo cp -r . /opt/ripple-panel
cd /opt/ripple-panel
sudo python3 ripple_panel.py --set-password      # or set it on first visit
sudo cp ripple-panel.service /etc/systemd/system/
sudo systemctl enable --now ripple-panel
```

It runs as root because it writes `/etc/dovecot/users` and `/etc/postfix/vmailbox` and calls `postmap`, `systemctl` and `doveadm`. Bind it to your facilitator interface with `listen_host` if participants share the network.

### Mail server expectations

* **Dovecot** `passdb { driver = passwd-file; args = /etc/dovecot/users }`. Hashes are `{SSHA512}`. Default line is `{email}:{hash}` (suits a static userdb); change *Dovecot line template* if your userdb reads uid/gid/home from the same file, e.g. `{email}:{hash}:5000:5000::/var/mail/vhosts/{domain}/{local}::`.
* **Postfix** `virtual_mailbox_maps = hash:/etc/postfix/vmailbox`.
* The panel **owns** both files. It keeps their existing owner and permissions when it rewrites them. Back up the originals before the first save.
* **Persona replies (optional).** Set *White cell mailbox* and *Postfix virtual alias map* (e.g. `/etc/postfix/virtual`, wired up as `virtual_alias_maps`), and add `postmap /etc/postfix/virtual` to *Commands after saving accounts*. Replies to everyone the exercise sends mail as, including outside characters such as journalists (`*.example`), then arrive in the white cell mailbox. A participant with the same address keeps their own mail. Don't give a character the address of a real mailbox on the server, because its mail would go to the white cell too.

### File shares

Dropped files land in `share_path_template` (default `/srv/ripple/shares/{role}`). Point your Samba shares at those folders. Use `{role_slug}` instead of `{role}` if you want folder names without spaces or `&`. Files are chmod 664; set *Owner for dropped files* if Samba needs a specific owner.

## Website incident simulation

The platform's hosted sites all run WordPress, which serves `index.php`. Apache's default `DirectoryIndex` serves `index.html` **ahead** of `index.php`, so dropping an `index.html` into a site's document root overrides the live site without touching WordPress — and deleting it hands control straight back. That's the whole mechanism; it's instant and fully reversible.

### Finding the sites: auto-discovery + protection

Set **Auto-discover sites under** (`vhosts_root`, default `/var/www/html` — the folder that holds one directory per site) and the panel scans it on every refresh. Only folders whose name looks like a host — `<name>.<tld>`, i.e. containing a dot (`viruspartial.rpl`, `ctf.rpl`, …) — are treated as sites, so stray non-site folders (`cgi-bin`, backups, `lost+found`, a default `html`) are skipped. Tune this with `vhosts_match` (the folder-name regex) and `vhosts_ignore` (exact names to drop even if they match). For each site it:

- picks the document root — the folder itself, or an auto-detected `httpdocs` / `public_html` / `public` sub-folder (override with `vhosts_docroot_subdir`);
- finds the matching nginx vhost by scanning `nginx_sites_available` for a config whose **filename, `server_name`, or `root` directive** matches the site (the `root` match catches generically-named configs like `000-default`), so the **503 (nginx)** action lights up automatically. You can point `nginx_sites_available` at either `sites-available` or `sites-enabled` — symlinks are followed, and the sibling directory is scanned too. When a config is reached via a `sites-enabled` symlink, the 503 edits the real file in `sites-available` and keeps its backup there, so nothing extra ever ends up in `sites-enabled`;
- builds the URL as `http://<host>`.

Discovered sites are tagged *discovered* on the Websites tab. You don't have to hand-list anything — but you still can (see "Extra / override sites" below) when discovery can't infer the URL or config, or to add a site that lives elsewhere.

**If discovery shows nothing**, the Websites tab prints a diagnostic panel: the exact folder it scanned, whether it could read it, how many sub-folders it saw, how many it kept as sites, and which it skipped and why (ignored, or didn't match the name rule). That tells you at a glance whether the path is wrong, unreadable, or your folders simply aren't matching the `<domain>.<tld>` rule.

**Protected sites (exclude from impact).** List hosts or globs in **Protected sites** (`websites_protected`) — e.g. `ctf.rpl`, `*.scoring.rpl` — and they can **never** be defaced, taken offline, or 503'd, by a manual click *or* a scheduled inject. On the Websites tab they show 🔒 Protected with the controls removed; the API refuses them too. The panel's own vhost (`nginx_panel_vhost`, default `ripple.rpl`) is always protected on top of that list. This is how you keep the CTF scoreboard, auth portals, and the panel itself out of the blast radius while the rest of the sites are fair game.

### Adding or overriding sites manually

Discovery is additive — to add a site by hand, or override a discovered one (same host) with an explicit URL or config, use **Extra / override sites** (`websites`), one per line:

```
Label | http://host | /var/www/site | /etc/nginx/sites-available/site
public-web | http://water.ripple.rpl | /var/www/public | /etc/nginx/sites-available/public
Staff Portal | http://portal.ripple.rpl | /var/www/portal
```

Field 3 is the document root. Field 4 (optional) is the site's nginx vhost config — only needed for the nginx 503 action below. A manual line with the same name as a discovered site overrides it. Then on the **Websites** tab each site has:

- **Deface** — drops the scenario page you pick from the dropdown.
- **Offline (page)** — drops the built-in `outage.html`. The site returns HTTP 200 with a 503-styled page — a content-layer outage, no config touched.
- **503 (nginx)** — swaps the site's vhost for one that returns a real **HTTP 503** at the server level (see below). Only shown when field 4 is set.
- **Restore** — reverts both layers: removes the page (restoring any original `index.html` from `<root>/.ripple-web-backup/`) and puts the original nginx config back.

Scenario pages live in `web_pages/` (set by `web_pages_dir`). Two ship built-in: `defacement.html` and `outage.html`. Drop any other `*.html` in there and it appears in the dropdown — its `<title>` is the label. All pages carry a visible "TTX simulation / training only" footer.

### nginx 503 (server-level outage)

This is the realistic "the site is down" that the `index.html` page swap can't give you — participants get a true 503 status code, which is what their monitoring/curl will show. It's scoped to one site, so other sites and webmail keep serving.

How it works: the panel backs up the site's vhost to `<conf>.ripple-orig`, writes a minimal `server { … return 503; }` block (reusing the original `server_name`/`listen`, dropping a styled 503 body from `outage.html`), runs **`nginx -t`**, and only reloads if the test passes. **If the test fails it rolls straight back — a broken config is never reloaded.** Restore puts the original vhost back, tests, and reloads again.

**About `.htaccess`:** on nginx + php-fpm `.htaccess` is ignored (it's an Apache mechanism), so editing it wouldn't change what participants see. The two mechanisms above are the nginx-native equivalents: `index.html` for the content layer, the vhost swap for the server layer.

### The panel is proxied too (ripple.rpl)

The panel is a standalone Python server on its own port, so no nginx action can stop the **process**. But if you reach it at `ripple.rpl` through nginx, protect your way in:

- The panel **refuses to apply a 503 to its own vhost** — set `nginx_panel_vhost` (default `ripple.rpl`) and any site matching that host or config filename is blocked, in the UI and on the API.
- `nginx -t` gates every reload, so a scoped per-site 503 never breaks the panel's proxy block.
- **Keep the out-of-band route handy:** `http://<box-ip>:<port>` (default 8088) reaches the Python server directly, bypassing nginx entirely. Bookmark it — it's your lifeline if nginx ever misbehaves.

**Permissions.** The panel writes files as the user it runs as (root), page chmod 644. If php-fpm/nginx needs the dropped page owned by the web user, set **Owner for the dropped page** to e.g. `www-data:www-data`. The `.ripple-web-backup` folder and `*.ripple-orig` files are created next to the originals, and removed again on restore.

**Firing from an exercise.** Add a `web` action to any inject so a website change lands on the timeline like any other inject:

```json
{
  "id": "W01", "title": "Public website defaced", "at_min": 55,
  "web": [{ "site": "public-web", "action": "deface", "page": "files/deface_hacktivist.html" }],
  "notes": "Site id must match a site configured on the Websites tab."
}
```

`action` is `deface`, `outage`, `nginx503`, `restore`, `on` or `off`. `on` and `off` switch the whole site, such as a criminals' leak site that appears partway through. It stays off until then, and the reset puts it back. `page` (deface/outage only) is a file inside the pack, as with `drop`; omit it to use the built-in default. `site` is the site's id — the slug of its label (`public-web` → `public-web`, `Staff Portal` → `staff_portal`), shown on the Websites tab. The sample "Murky Waters" pack includes W01 (defacement) and W02 (nginx 503) as manual injects; they use the platform's `aquaflow-water.rpl` site.

## Making your own exercise

On the **Exercises** tab:

1. Choose **Create an exercise** and start from the framework (two hours of coordination, public messages and media pressure, with
   `[Fill in: …]` where your story goes) or empty. To start from an exercise you have, choose **Copy and edit** on its card.
2. Work through the steps: **About**, **People** (roles, and the characters you play), **Files**, **Timeline** (what happens, and when),
   **Slides** and **Check**. Save as often as you like. It stays a draft, and can't be selected yet.
3. Choose **Finish and make available**. If something is missing, Check lists it with a button that takes you there.

**Files** can be anything: logs, letters, pictures, web pages. Use them as email attachments, in a role's shared folder, as a website's
replacement front page (one `.html` file) or, for pictures up to 3 MB, on a slide. One exercise holds 55 MB, and one email 35 MB.

**Sharing:** **Save to a file** makes a `.ripple.zip` with everything in it. **Add from a file** adds one to this server. The file holds the
whole story and the facilitator's notes, so don't give it to participants. Only add exercises from people you trust: they can show pages on
your exercise websites.

Exercises that came with RIPPLE can't be changed, only copied. A running exercise can't be changed until it ends. The builder writes plain-text
emails: copying a hand-written pack turns `body_html` into plain text.

## Writing an exercise pack by hand

The builder makes these for you.

```
exercises/
  my-exercise/
    exercise.json
    files/           # attachments and artefacts to drop
```

```json
{
  "title": "...", "sector": "Ports", "incident_type": "Ransomware", "duration_min": 90, "summary": "...",
  "briefing": "Facilitator-only notes shown on the Exercises tab",
  "roles": ["Exec", "IT Security", "OT Engineering", "Comms"],
  "personas": { "soc": { "name": "Managed SOC", "email": "soc@{domain}" } },
  "injects": [
    {
      "id": "I01", "title": "Short name for the timeline", "at_min": 10,
      "from": "soc", "to_roles": ["IT Security"], "to": ["extra@{domain}"],
      "subject": "...", "body": "Plain text. {clock} {time} {date} {domain} {exercise} are filled in.",
      "priority": "high",
      "attachments": ["files/evidence.log"],
      "drop": ["files/evidence.log", { "file": "files/note.txt", "as": "README.txt" }],
      "drop_roles": ["IT Security"],
      "notes": "Facilitator notes, never sent",
      "hold": false
    }
  ]
}
```

* Every pack should practise crisis communication, coordination inside the team and media pressure. `tests/exercise_packs.py` checks for a
  shared incident log, a situation report, a holding statement form and two reporters (`media`, and `tv` or `radio`).
* `sector` and `incident_type` decide who sees the pack. The first-start wizard offers every one that has a pack. Leave either empty for a pack that suits everyone.
* `slides.json`, next to `exercise.json`, is optional: `{ "name", "theme", "slides": [{ "id", "title", "body", "layout" }] }`. A slide whose `id`
  is an inject's id is shown when that inject is sent, `debrief` is shown when the exercise ends, and the first slide is shown when the
  exercise is chosen or reset. The facilitator notes of the inject become the speaker notes. Everyone in the room sees the slides, so don't
  put in them what only some roles should know. A deck that's already in the presentation system is kept, with any edits: to load a
  changed `slides.json`, delete the deck there and choose the exercise again. The builder does that for you when you change slides in it.
* `incident_type` is shown with the exercise. `sites` lists the websites it needs from the start, as host names. Sites that its injects change are added for you. Choosing the exercise turns them on, and turns off other organisations' sites that came with RIPPLE. A character with `"reporter": true` counts as
  media when the builder checks the exercise. A slide's `image_file` is a picture in the pack.
* `made_here` and `draft` are the builder's own marks. Leave them out of packs that ship with RIPPLE.
* `at_min: null` makes an inject manual-only.
* `to_roles: ["all"]` sends to everyone. File drops for `all` go to every role in `roles`.
* `social` posts on the shared social sites and `news` publishes on the news site. Everyone sees them, so they need no roles, and with several teams they're posted once:
  `"social": [{"site": "why", "name": "Nell Baxter", "text": "Is the water safe?", "likes": 264, "comments": 141}]` (`why`, `fakebook` or `linkup`) and
  `"news": [{"title": "…", "category": "National", "summary": "…", "body": "One paragraph.\n\nAnother.", "byline": "Jo Matthews, Harbour Herald"}]`. A name with no account gets one.
* An inject with a subject/body is an email; with `drop` it also drops files; with a `web` action it changes a website (see above); with none of these it is a facilitator-delivered prompt (*Mark delivered*). An inject can combine channels — e.g. email the SOC *and* deface the public site at the same moment.
* Click **Reload from disk** on the Exercises tab after editing a pack.

## Shared storylines

Packs named `<type>--<sector>` are made from parts in the repository's `apps/control-panel/scenarios/`, so one story works for every sector:

* `incidents/<type>/incident.json` is the story: injects, slides and evidence files, with gaps such as `{{data_kind}}`.
* `sectors/<sector>.json` fills the gaps: the organisation and its people, then one section for each incident type.

To add a sector to a story, add a section with the story's name to that sector's file. To add a story, add a folder to `incidents/`, then a
section to each sector it suits. Run `python3 apps/control-panel/scenarios/build.py`, then `tests/exercise_packs.py`. The script stops and
names anything it can't fill in. Don't edit the finished packs, because the next run replaces them. To change one for your own use, copy its folder
under a new name without `--`.

## Files the panel creates

`config.json` (settings, wizard answers and password hash, mode 600), `logo.json` (the facilitator's logo), `state.json` (participants, team sheet codes, run state, website state, log), `web_pages/` (scenario pages), and in dry-run `outbox/` and `sandbox/` (where all system paths — mail files, shares, website roots — are redirected so nothing real is touched). Participant passwords are stored in `state.json` so slips can be reprinted — treat the box accordingly.
