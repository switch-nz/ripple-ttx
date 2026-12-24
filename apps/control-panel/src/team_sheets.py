"""Team sheets: one page for each team with its people, logins and addresses, on paper and on the team's own screens.

The sheets look like the organisation in the chosen exercise. Its colours, lettering and pictures come from the
website content on this server (site_looks_dir), and without that they fall back to RIPPLE's own.

A team opens its online sheet with a code. The codes are the only thing keeping one team out of another's sheet,
so they are random, never sent to anyone who hasn't given one, and stop working when the facilitator turns the
page off or makes new ones.
"""
import base64
import hmac
import json
import re
import secrets
from html import escape
from pathlib import Path

BASE = Path(__file__).resolve().parent
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
MAX_NOTE = 600
FACILITATORS = {"white cell", "facilitator", "exercise control"}  # roles that never go on a team's sheet
PLAIN = {"brand": "#2b57bd", "brand-dark": "#16264d", "accent": "#8cc1f6", "tint": "#eef4fb",
         "name": "", "icon": "", "hero": "", "fonts": {}}
# Teams named after a colour get a stripe in it
COLOURS = {"red": "#d62f2f", "blue": "#2469d6", "green": "#1f9254", "yellow": "#f2c21a", "orange": "#ee7a1b", "purple": "#7b45c4",
           "pink": "#e0559a", "black": "#1b1b1b", "white": "#ffffff", "gold": "#cf9d1c", "silver": "#aab2bb", "teal": "#12908e"}
# What each app on the platform is, for the ones that are installed
APPS = [("social", "why", "Social media"), ("social", "fakebook", "Social media"), ("social", "linkup", "Social media"),
        ("social", "things", "News"), ("other", "viruspartial", "Check a suspicious file"), ("other", "cyberchef", "Decode and convert data")]


def data_uri(path: Path, kind: str) -> str:
    try:
        return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode() if path.stat().st_size < 400_000 else ""
    except OSError:
        return ""


class Sheets:
    def __init__(self, panel):
        self.p = panel
        self._look = ("", PLAIN)

    # ---- what goes on a sheet
    def teams_access(self) -> list:
        """One entry for each team, holding only what that team may see. Everything on a sheet comes from here.

        id and name are blank when the server has no teams, and everyone is on one sheet. In "places", a blank
        username or password isn't shown. kind is wifi, website, email, files, social or other. "manage" is where to sign in to run a website.
        """
        P = self.p
        with P.lock:
            teams = [dict(t) for t in P.state["teams"]] or [{"id": "", "name": ""}]
            everyone = [dict(p) for p in P.state["participants"] if p.get("role", "").strip().lower() not in FACILITATORS]
        sites = P.web_sites()
        return [{"id": t["id"], "name": t["name"], "places": self._places(t["id"], sites),
                 "people": [{k: p.get(k, "") for k in ("name", "role", "email", "password")} for p in everyone if p.get("team", "") == t["id"]]}
                for t in teams]

    def _places(self, team: str, sites: list) -> list:
        P, cfg, places = self.p, self.p.cfg, []
        front = team + "." if team else ""  # goes before every address that's the team's own
        shared = P.team_login(team)
        here = {s["host"] for s in sites}

        def add(kind, label, url, username="", password="", note="", manage=""):
            places.append({"kind": kind, "label": label, "url": url, "username": username, "password": password, "note": note, "manage": manage})
        if cfg.get("wifi_name"):
            add("wifi", "Wi-Fi", cfg["wifi_name"], password=cfg["wifi_password"])
        org = self.organisation()
        runs = shared if shared["password"] and org and org["host"] in P.team_sites(P.active())[1] else None  # can it sign in to its website?
        if org and front + org["host"] in here:
            if runs:
                add("website", "Your organisation's website", f"http://{front}{org['host']}", **runs, manage=f"http://{front}{org['host']}/wp-admin",
                    note="Publish news and change any page. News in the Alerts category shows on every page.")
            else:
                add("website", "Your organisation's website", f"http://{front}{org['host']}")
        add("email", "Email", cfg.get("webmail_url", ""))
        domain = cfg.get("nginx_panel_vhost", "")
        login = next((x["text"] for x in P.logins() if x["label"] == "File shares"), "")
        m = re.search(r"\buser (\S+) / (\S.*)$", login)
        if m and team:
            for share in (team, f"{team}-injects"):
                add("files", "Your team's own files", f"\\\\{domain}\\{share}", **shared,
                    note=f"Only your team can open these. Save work in {team}. Files sent to you arrive in {team}-injects.")
        elif m:
            add("files", "Shared files", f"\\\\{domain}\\team", m[1], m[2],
                f"Everyone can save here. Files sent to you arrive in \\\\{domain}\\injects, in the folder for your role.")
        if cfg.get("slides_url") and domain:
            add("other", "Follow the slides", f"http://{domain}/audience")
        tld = domain.partition(".")[2]
        served = P.sys_path(cfg.get("nginx_sites_available", "")).parent / "sites-enabled"
        # One set of social sites for everyone, where each team has an account of its own
        social = P.social_login(team)
        for kind, name, label in APPS:
            host = f"{name}.{tld}"
            if not tld or not (served / host).exists():
                continue
            if label == "Social media" and social["password"]:
                add(kind, label, f"http://{host}", **social, note="Your team's account. Every team uses these sites, and can see and answer what you post.")
            else:
                add(kind, label, f"http://{host}")
        return places

    # ---- the look
    def _looks(self) -> Path:
        d = Path(self.p.cfg.get("site_looks_dir") or "-")
        return d if d.is_dir() else BASE.parents[1] / "wordpress-sites"  # as laid out in the repository

    def organisation(self):
        """The organisation the teams play in the chosen exercise: its address, and the folder with its look."""
        ex = self.p.active()
        for host in (ex or {}).get("sites", []):
            folder = self._looks() / "content" / host.split(".")[0]
            try:
                about = json.loads((folder / "site.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if about.get("kind") == "organisation":
                return {"host": host, "folder": folder, "about": about}
        return None

    def look(self) -> dict:
        org = self.organisation()
        if not org:
            return PLAIN
        if self._look[0] == str(org["folder"]):
            return self._look[1]
        look = dict(PLAIN, name=str(org["about"].get("title", "")), fonts={},
                    icon=data_uri(org["folder"] / "art/icon.svg", "image/svg+xml"),
                    hero=data_uri(org["folder"] / "art/hero.svg", "image/svg+xml"))
        try:
            css = (org["folder"] / "site.css").read_text(encoding="utf-8")
        except OSError:
            css = ""
        for k in ("brand", "brand-dark", "accent", "tint"):
            m = re.search(rf"--{k}:(#[0-9a-fA-F]{{3,6}})\b", css)
            if m:
                look[k] = m[1]
        for use in ("head", "body"):
            name = str(org["about"].get(f"font_{use}", ""))
            if re.fullmatch(r"[a-z0-9-]+", name):
                look["fonts"][use] = data_uri(self._looks() / f"theme/fonts/{name}.woff2", "font/woff2")
        self._look = (str(org["folder"]), look)
        return look

    # ---- codes and settings
    def codes(self, teams: list) -> dict:
        """Each team's code. Makes missing ones, and forgets teams that are gone."""
        with self.p.lock:
            have = self.p.state["sheet_codes"]
            codes = {t["id"]: have.get(t["id"]) or self._new_code() for t in teams}
            if codes != have:
                self.p.state["sheet_codes"] = codes
                self.p.save_state()
            return codes

    @staticmethod
    def _new_code() -> str:
        return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(2))

    def address(self) -> str:
        """Where teams open their sheet, or blank on a panel that has no address of its own for it."""
        return self.p.cfg.get("sheets_url", "").strip().rstrip("/")

    def overview(self) -> dict:
        """For the panel's Team sheets tab."""
        teams = self.teams_access()
        codes = self.codes(teams)
        with self.p.lock:
            return {"ok": True, "online": self.p.state["sheets_online"], "note": self.p.state["sheets_note"],
                    "address": self.address(), "organisation": self.look()["name"],
                    "teams": [{"id": t["id"], "name": t["name"], "people": len(t["people"]), "code": codes[t["id"]]} for t in teams]}

    def change(self, d: dict) -> dict:
        teams = self.teams_access()
        with self.p.lock:
            st = self.p.state
            if "online" in d:
                st["sheets_online"] = bool(d["online"])
                self.p.log("info", f"Online team sheets {'ON' if st['sheets_online'] else 'OFF'}")
            if "note" in d:
                st["sheets_note"] = str(d["note"]).strip()[:MAX_NOTE]
            if d.get("new_codes"):
                st["sheet_codes"] = {}
                self.codes(teams)
                self.p.log("info", "New codes made for the online team sheets")
            self.p.save_state()
        return self.overview()

    def team_for(self, code: str, always: bool = False):
        """The team this code opens, or None. Capitals, spaces and dashes don't matter. always: even while the online sheets are off."""
        def plain(s):
            return re.sub(r"[^a-z0-9]", "", str(s).lower())
        given = plain(code)
        if not given or not (always or self.p.state["sheets_online"]):
            return None
        teams = self.teams_access()
        codes = self.codes(teams)
        return next((t for t in teams if hmac.compare_digest(plain(codes[t["id"]]), given)), None)

    # ---- pages. Each returns (html, content security policy)
    def print_page(self, team_id=None):
        teams = [t for t in self.teams_access() if team_id is None or t["id"] == team_id]
        codes = self.codes(teams) if team_id is None else self.codes(self.teams_access())
        online = self.p.state["sheets_online"] and self.address()
        link = "" if online else ("<span>The online sheets are off, so these don't show the square that opens them. To add it, turn them on "
                                  "in the Team sheets tab, then reload this page.</span>")
        bar = f'<div class="bar"><button onclick="print()">Print</button>{link}</div>'
        return self._page("Team sheets", bar + "".join(self._sheet(t, codes[t["id"]] if online else "", codes[t["id"]]) for t in teams), script="print()")

    def team_page(self, team: dict):
        out = '<form class="bar" method="post" action="./"><button name="leave" value="1">Close this sheet</button></form>'
        return self._page(self._title(team), out + self._sheet(team, ""))

    def code_page(self, wrong: bool = False):
        if not self.p.state["sheets_online"]:
            body = "<h1>Team sheets aren't open yet</h1><p>Your facilitator will tell you when they are. Then reload this page.</p>"
        else:
            body = ('<h1>Open your team sheet</h1><p>Type the code your facilitator gave your team.</p>'
                    + ('<p class="wrong" role="alert">That code didn\'t work. Check it and try again.</p>' if wrong else "")
                    + '<form method="post" action="./"><label for="code">Team code</label><input id="code" name="code" maxlength="20" '
                      'autocomplete="off" autocapitalize="none" spellcheck="false" autofocus required><button>Open</button></form>')
        # Plain on purpose: it's shown to anyone on the network, whichever team they are in
        return self._page("Team sheet", f'<main class="ask">{self._logo(False)}{body}</main>', PLAIN)

    # ---- drawing
    def _title(self, team: dict) -> str:
        name = team["name"].strip()
        return "Team sheet" if not name else name if name.lower().endswith("team") else f"{name} team"

    def _logo(self, dark: bool) -> str:
        """The facilitator's logo, on a panel if it would be lost against what's behind it."""
        logo = self.p.logo
        if not logo["image"]:
            return ""
        panel = " on-light" if dark and logo["tone"] == "dark" else " on-dark" if not dark and logo["tone"] == "light" else ""
        return f'<img class="logo{panel}" src="{escape(logo["image"])}" alt="">'

    def _sheet(self, team: dict, code: str, log_code: str = "") -> str:
        """code: shown with a square that opens this sheet. log_code: the same code, for the team's log, which is open even when the online sheets aren't."""
        look, cfg, ex = self.look(), self.p.cfg, self.p.active()
        title = self._title(team)
        stripe = COLOURS.get(re.sub(r"\s*team$", "", team["name"].strip().lower()), "")
        exercise = ex["title"].split(" - ")[0] if ex else cfg.get("platform_name", "")
        note = self.p.state["sheets_note"]
        helper = cfg.get("white_cell_address", "")

        def where(url):
            text = escape(re.sub(r"^http://", "", url))
            return f'<a href="{escape(url)}">{text}</a>' if re.match(r"https?://", url) else f"<code>{text}</code>"

        def sign_in(x):
            rows = "".join(f"<dt>{k}</dt><dd><code>{escape(x[f])}</code></dd>" for k, f in (("Username", "username"), ("Password", "password")) if x[f])
            return f"<dl>{rows}</dl>" if rows else ""

        def place(x):
            return (f'<li class="{escape(x["kind"])}"><h3>{escape(x["label"])}</h3><p class="where">{"".join(f"<span>{where(u)}</span>" for u in x["urls"])}</p>'
                    + sign_in(x) + (f'<p class="more">{escape(x["note"])}</p>' if x["note"] else "") + "</li>")
        # A mailbox for a role, such as comms@, has the role as its name, or none
        def own_name(p):
            return "" if p["name"].strip().lower() == p["role"].strip().lower() else p["name"]
        named = any(map(own_name, team["people"]))
        heading = "Your team" if named or not team["people"] else "Your team's mailboxes"
        use = "Sign in with your own address and password." if named else "Share these out. More than one person can use the same mailbox."
        who = "<th>Name</th><th>Role</th>" if named else "<th>Role</th>"
        people = "".join((f'<tr><td><b>{escape(own_name(p))}</b></td><td>{escape(p["role"])}</td>' if named else f'<tr><td><b>{escape(p["role"])}</b></td>')
                         + f'<td data-is="Email"><code>{escape(p["email"])}</code></td>'
                         f'<td data-is="Password"><code>{escape(p["password"])}</code></td></tr>' for p in team["people"])
        # Places that differ only in their address share a box, so that a sheet for a whole server still fits on a page
        boxes, mail, website, wifi = {}, "", "", ""
        for x in team["places"]:
            if x["kind"] == "wifi":  # a line of its own at the top, because nothing else works without it
                key = f'password <code>{escape(x["password"])}</code>' if x["password"] else "no password"
                wifi = f'<p class="wifi"><b>First, join the {escape(x["label"])}:</b> <code>{escape(x["url"])}</code>, {key}</p>'
            elif x["kind"] == "email":
                mail += f'<p class="mail">{escape(x["label"])} is at {where(x["url"])}. {escape(x["note"] or use)}</p>'
            elif x.get("manage"):
                website += (f'<section class="website"><div><div><h2>{escape(x["label"])}</h2><p class="where">{where(x["url"])}</p><p class="more">{escape(x["note"])}</p></div>'
                            f'<div><h3>Sign in to manage it</h3><p class="where">{where(x["manage"])}</p>{sign_in(x)}</div></div></section>')
            else:
                boxes.setdefault(tuple(x[k] for k in ("kind", "label", "username", "password", "note")), dict(x, urls=[]))["urls"].append(x["url"])
        full = [x for x in boxes.values() if x["username"] or x["password"] or x["note"]]
        short = [x for x in boxes.values() if x not in full]
        lists = "".join(f'<ul class="places{more}">{"".join(map(place, some))}</ul>' for more, some in (("", full), (" short", short)) if some)
        log = ""
        if self.address():
            how = f", with the code <code>{escape(log_code)}</code>" if log_code else ""
            log = f'<p class="wifi"><b>Choose one or two note takers.</b> They keep your team\'s log at {where(self.address() + "/log")}{how}.</p>'
        open_here = ""
        if code:
            url = f"{self.address()}/{code}"
            open_here = (f'<div class="online">{qr_svg(url)}<div><h3>This sheet on your screen</h3><p>Join the exercise network, then scan this or open '
                         f'<b>{escape(self.address())}</b> and type</p><p class="code">{escape(code)}</p></div></div>')
        return f"""<article class="sheet">
<header>{f'<img class="hero" src="{look["hero"]}" alt="">' if look["hero"] else ""}
<div class="who">{f'<p class="org"><img src="{look["icon"]}" alt="">{escape(look["name"])}</p>' if look["name"] else ""}
<h1>{escape(title)}</h1><p class="ex">{escape(exercise)}</p></div>{self._logo(True)}</header>
{f'<i class="stripe" style="background:{stripe}"></i>' if stripe else ""}
{f'<section class="note"><h2>From your facilitator</h2><p>{escape(note)}</p></section>' if note else ""}
{wifi}<section><h2>{heading}</h2>{mail}{f'<table><thead><tr>{who}<th>Email address</th><th>Email password</th></tr></thead><tbody>{people}</tbody></table>' if people else '<p>Nobody has been added yet.</p>'}</section>
{log}{website}
<section><h2>Where to go</h2>{lists}</section>
<footer>{open_here}<div class="help">{f'<h3>Need help?</h3><p>Email your facilitator at <code>{escape(helper)}</code>.</p>' if helper else ""}</div>
<p class="fiction">For a training exercise with made-up organisations. These logins work only on the exercise network. Keep this sheet inside your team.</p></footer>
</article>"""

    def _page(self, title: str, body: str, look: dict = None, script: str = "", code: str = ""):
        """script: what the button that carries it does. code: a script of its own, which can only talk to this server."""
        look = look or self.look()
        faces = "".join(f'@font-face{{font-family:{use};src:url({uri}) format("woff2");font-weight:100 900}}' for use, uri in look["fonts"].items() if uri)
        css = f":root{{--brand:{look['brand']};--dark:{look['brand-dark']};--accent:{look['accent']};--tint:{look['tint']}}}{faces}{CSS}"
        html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<meta name="robots" content="noindex"><title>{escape(title)}</title><style>{css}</style></head><body>{body}</body></html>')
        nonce = secrets.token_urlsafe(16)
        if script:
            html = html.replace(f' onclick="{script}"', ' id="go"', 1).replace(
                "</body>", f'<script nonce="{nonce}">document.getElementById("go").onclick=()=>{script}</script></body>')
        if code:
            html = html.replace("</body>", f'<script nonce="{nonce}">{code}</script></body>')
        policy = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        return html, policy + (f"; script-src 'nonce-{nonce}'" if script or code else "") + ("; connect-src 'self'" if code else "")


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e6e9ed;color:#1c2530;font:16px/1.45 body,system-ui,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%}
h1,h2,h3{font-family:head,system-ui,"Segoe UI",Roboto,sans-serif;line-height:1.15;margin:0}
p{margin:0}a{color:var(--brand)}
code{font:600 .95em/1.35 ui-monospace,"SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace;user-select:all;-webkit-user-select:all;overflow-wrap:anywhere}
.bar{max-width:210mm;margin:16px auto 0;padding:0 12px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
button{font:600 1rem/1.2 system-ui,sans-serif;background:var(--brand);color:#fff;border:0;border-radius:8px;padding:12px 24px;cursor:pointer}
button:focus-visible,input:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.sheet{max-width:210mm;margin:16px auto;background:#fff;overflow:hidden}
.sheet header{position:relative;display:flex;align-items:center;justify-content:space-between;gap:20px;min-height:176px;padding:26px 30px;background:var(--dark);color:#fff;
 overflow:hidden;print-color-adjust:exact;-webkit-print-color-adjust:exact}
.hero{position:absolute;right:0;top:0;height:100%;width:62%;object-fit:cover;object-position:50% 72%;-webkit-mask:linear-gradient(90deg,transparent,#000 75%);mask:linear-gradient(90deg,transparent,#000 75%)}
.who{position:relative;max-width:62%}
.org{display:flex;align-items:center;gap:10px;font:600 1.05rem/1.2 head,system-ui,sans-serif;margin-bottom:14px}
.org img{width:34px;height:34px;background:#fff;border-radius:7px;padding:4px}
.sheet h1{font-size:2.7rem;overflow-wrap:anywhere}.ex{margin-top:8px;font-size:1.05rem}
.logo{position:relative;max-height:68px;max-width:170px;flex:none}
.logo.on-light{background:#fff;padding:8px 10px;border-radius:8px}.logo.on-dark{background:#0f172a;padding:8px 10px;border-radius:8px}
.stripe{display:block;height:12px;border-bottom:1px solid #0002;print-color-adjust:exact;-webkit-print-color-adjust:exact}
section{padding:22px 30px 0}
h2{font-size:1.3rem;color:var(--dark);margin-bottom:10px}
.note{background:var(--tint);padding-bottom:20px;print-color-adjust:exact;-webkit-print-color-adjust:exact}.note p{white-space:pre-wrap;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:.85rem;font-weight:600;color:#55606c;padding:0 10px 6px 0}
td{border-top:1px solid #d5dae0;padding:8px 10px 8px 0;vertical-align:top}td:last-child{white-space:nowrap}
.places{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:0 30px}
.website{background:var(--tint);margin-top:22px;padding-bottom:20px;break-inside:avoid;print-color-adjust:exact;-webkit-print-color-adjust:exact}
.website>div{display:grid;grid-template-columns:1fr 1fr;gap:12px 30px}
.places:not(.short){display:block;columns:2;column-gap:30px}
.places.short{grid-template-columns:repeat(4,auto)}.places.short .where{font-size:1rem}
.wifi{padding:18px 30px 0;font-size:1.08rem}.mail{margin-bottom:12px}.mail a{font-weight:600}
.places li{border-top:1px solid #d5dae0;padding:9px 0 11px;break-inside:avoid}
h3{font-size:.95rem;font-weight:600}
.where{font-weight:600;font-size:1.08rem;overflow-wrap:anywhere}
.where span{display:inline-block;margin-right:14px}
.more{font-size:.9rem;color:#47525e;margin-top:3px}
dl{display:grid;grid-template-columns:auto 1fr;gap:1px 12px;margin:5px 0 0}dt{color:#55606c;font-size:.9rem}dd{margin:0}
footer{display:flex;flex-wrap:wrap;gap:12px 30px;align-items:center;padding:22px 30px 26px;margin-top:14px;break-inside:avoid}
.online{flex:1.25;display:flex;gap:16px;align-items:center}.online svg{width:112px;height:112px;flex:none}.online p{font-size:.95rem}
.online .code{font:700 1.5rem/1.3 ui-monospace,"SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace;white-space:nowrap}
.help{flex:1}.fiction{flex:0 0 100%;font-size:.85rem;color:#55606c}
.ask{max-width:420px;margin:9vh auto;padding:30px;background:#fff;border-radius:14px}.ask h1{font-size:1.6rem;margin-bottom:8px}.ask .logo{margin-bottom:20px}
.ask form{display:grid;gap:8px;margin-top:20px}.ask label{font-weight:600}
.ask input{font:600 1.4rem ui-monospace,Menlo,Consolas,monospace;padding:10px 12px;border:1px solid #98a3af;border-radius:8px;width:100%}
.ask button{margin-top:6px}.wrong{color:#b3261e;font-weight:600;margin-top:12px}
@media screen and (max-width:640px){
 .sheet{margin:12px 0 0}.sheet header{min-height:150px;padding:20px 16px}section{padding:20px 16px 0}.wifi{padding:18px 16px 0}.sheet h1{font-size:2.1rem}
 .who{max-width:70%}.logo{max-height:46px;max-width:96px}
 .website>div{grid-template-columns:1fr}.places:not(.short){columns:1}.places.short{grid-template-columns:1fr}footer{flex-direction:column;flex-wrap:nowrap;align-items:stretch;padding:20px 16px 26px}
 thead{display:none}tr{display:block;border-top:1px solid #d5dae0;padding:9px 0}td{display:block;border:0;padding:1px 0}td b:empty{display:none}
 td[data-is]::before{content:attr(data-is);display:inline-block;width:5.2rem;font-size:.9rem;color:#55606c}
}
@page{margin:9mm}
@media print{
 html{font-size:15px}body{background:#fff;font-size:10pt}.bar{display:none}
 .sheet{margin:0;max-width:none;break-after:page;overflow:visible}.sheet:last-of-type{break-after:auto}
 .sheet header{min-height:17mm;padding:2.5mm 5mm}.sheet h1{font-size:21pt}.org{margin-bottom:1mm}.ex{margin-top:.5mm}.stripe{height:2.5mm}section{padding:2.5mm 0 0}.wifi{padding:1.5mm 0 0;font-size:9.5pt}.note,.website{padding:2.2mm 5mm;margin-top:2.2mm}footer{padding:2mm 0 0;margin-top:0}.online svg{width:22mm;height:22mm}
 h2{font-size:13pt;break-after:avoid;margin-bottom:1.5mm}tr{break-inside:avoid}td{padding:.6mm 3mm .6mm 0}.fiction{font-size:8pt}.places{gap:0 8mm}.places:not(.short){column-gap:8mm}.mail{margin-bottom:1mm}.places li{padding:1.3mm 0 1.6mm}
 a{color:inherit;text-decoration:none}
}
"""


# --------------------------------------------------------------------------- QR codes
# Just enough for a short address: bytes, one block, one mask. (size, data codewords, error correction codewords, level)
QR_SIZES = [(29, 44, 26, 0b00), (33, 80, 20, 0b01), (37, 108, 26, 0b01)]  # versions 3-M, 4-L and 5-L


def qr_matrix(text: str) -> list:
    data = text.encode()
    fit = next((s for s in QR_SIZES if len(data) + 2 <= s[1]), None)
    if not fit:
        return []
    size, n_data, n_ecc, level = fit
    bits = "0100" + f"{len(data):08b}" + "".join(f"{b:08b}" for b in data) + "0000"
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(n_data - len(words))]
    # Reed-Solomon over GF(256)
    exp, x = [], 1
    for _ in range(255):
        exp.append(x)
        x = x << 1 ^ (0x11D if x & 0x80 else 0)
    log = {v: i for i, v in enumerate(exp)}

    def mul(a, b):
        return exp[(log[a] + log[b]) % 255] if a and b else 0
    gen = [1]
    for i in range(n_ecc):
        gen = [a ^ mul(b, exp[i]) for a, b in zip(gen + [0], [0] + gen)]
    rest = words + [0] * n_ecc
    for i in range(n_data):
        lead = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= mul(g, lead)
    stream = "".join(f"{w:08b}" for w in words + rest[n_data:])

    grid = [[None] * size for _ in range(size)]
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < size and 0 <= left + c < size:
                    ring = max(abs(r - 3), abs(c - 3))
                    grid[top + r][left + c] = ring in (0, 1, 3)
    for r in range(-2, 3):
        for c in range(-2, 3):
            grid[size - 7 + r][size - 7 + c] = max(abs(r), abs(c)) != 1
    for i in range(8, size - 8):
        grid[6][i] = grid[i][6] = i % 2 == 0
    fmt = level << 3  # mask 0
    rem = fmt << 10
    for i in range(14, 9, -1):
        if rem >> i & 1:
            rem ^= 0x537 << i - 10
    fmt = (fmt << 10 | rem) ^ 0x5412
    near = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    far = [(size - 1 - i, 8) for i in range(7)] + [(8, size - 8 + i) for i in range(8)]
    for i in range(15):
        for r, c in (near[i], far[i]):
            grid[r][c] = bool(fmt >> 14 - i & 1)
    grid[size - 8][8] = True
    at, up = iter(stream), True
    for right in [*range(size - 1, 6, -2), *range(5, 0, -2)]:
        for r in range(size - 1, -1, -1) if up else range(size):
            for c in (right, right - 1):
                if grid[r][c] is None:
                    grid[r][c] = (next(at, "0") == "1") != ((r + c) % 2 == 0)
        up = not up
    return grid


def qr_svg(text: str) -> str:
    grid = qr_matrix(text)
    n = len(grid) + 8
    path = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r, row in enumerate(grid) for c, on in enumerate(row) if on)
    return (f'<svg viewBox="0 0 {n} {n}" role="img" aria-label="Scan to open this sheet" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{n}v{n}H0z"/><path d="{path}"/></svg>') if grid else ""
