#!/usr/bin/env python3
"""The "Ready to start?" check, in a real browser, with pretend mail, name and web servers that this test breaks on purpose.

    python3 apps/control-panel/tests/ready_check.py

Needs Playwright and Chrome. Changes nothing outside a temporary folder. tests/check-installed-server.py tries it on a real server.
"""
import email, http.server, json, pathlib, re, shutil, socket, socketserver, struct, sys, tempfile, threading, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-ready-"))
SHOTS = pathlib.Path(tempfile.gettempdir())
PASSWORD, BOSS, failed = "facilitator-1", "facilitator@ripple.rpl", 0
sys.dont_write_bytecode = True
shutil.copytree(SRC, TMP / "app", ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "reports", "__pycache__"))
sys.path.insert(0, str(TMP / "app"))
import ready_check, ripple_panel  # noqa: E402


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


# --- the pretend servers. What's in "broken" goes wrong
broken, mailboxes, aliases, lock = set(), {}, {}, threading.Lock()  # mailboxes: {address: {number: message}}


class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        say = lambda text: self.wfile.write(text.encode() + b"\r\n")
        if "smtp" in broken:
            return
        say("220 test")
        to = []
        for line in self.rfile:
            word = line.decode().strip().upper()
            if word.startswith("RCPT"):
                a = re.search(r"<(.+?)>", line.decode())[1]
                if aliases.get(a, a) not in mailboxes:
                    say("550 no such mailbox")
                    continue
                to.append(aliases.get(a, a))
            if word == "DATA":
                say("354 go on")
                text = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    text += part
                with lock:
                    for a in to:
                        if a not in broken:
                            mailboxes[a][max(mailboxes[a], default=0) + 1] = text
                to = []
            say("221 bye" if word == "QUIT" else "250 ok")


class Imap(socketserver.StreamRequestHandler):
    def handle(self):
        say = lambda text: self.wfile.write(text.encode() + b"\r\n")
        if "imap" in broken:
            return
        say("* OK test")
        box, gone = {}, set()
        for line in self.rfile:
            tag, _, rest = line.decode().strip().partition(" ")
            word = rest.upper()
            if word.startswith("CAPABILITY"):
                say("* CAPABILITY IMAP4rev1 UIDPLUS")
            elif word.startswith("LOGIN"):
                who, pw = re.findall(r'"([^"]*)"', rest)
                if pw != passwords().get(who) or who not in mailboxes:
                    say(f"{tag} NO wrong password")
                    continue
                box = mailboxes[who]
            elif word.startswith("SELECT"):
                say(f"* {len(box)} EXISTS")
            elif word.startswith("UID SEARCH"):
                with lock:
                    say("* SEARCH " + " ".join(str(n) for n, m in box.items() if ready_check.MARK in email.message_from_bytes(m)))
            elif word.startswith("UID FETCH"):
                n = int(rest.split()[2])
                head = f"{ready_check.MARK}: {email.message_from_bytes(box[n])[ready_check.MARK]}\r\n\r\n"
                say(f"* 1 FETCH (UID {n} BODY[HEADER] {{{len(head)}}}")
                self.wfile.write(head.encode() + b")\r\n")
            elif word.startswith("UID STORE"):
                gone = {int(n) for n in rest.split()[2].split(",")}
            elif word.startswith("UID EXPUNGE"):
                with lock:
                    for n in gone & {int(n) for n in rest.split()[2].split(",")}:
                        box.pop(n)
            say(f"{tag} OK done")
            if word == "LOGOUT":
                return


class Dns(socketserver.BaseRequestHandler):
    def handle(self):
        ask, s = self.request
        if "dns" not in broken:
            ip = "10.9.9.9" if "address" in broken else "127.0.0.1"
            s.sendto(ask[:2] + b"\x85\x80" + ask[4:6] + b"\0\1\0\0\0\0" + ask[12:] + b"\xc0\x0c\0\1\0\1" + struct.pack(">IH", 300, 4) + socket.inet_aton(ip), self.client_address)


class Web(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(502 if self.headers["Host"] in broken or self.headers["Host"] + self.path in broken else 200)
        self.end_headers()
        self.wfile.write(json.dumps({"state": screen}).encode() if self.path == "/api/state" else b"page")

    def do_POST(self):
        do = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if do["op"] == "loadPresentation":
            screen["presentations"] = [dict(do["payload"]["presentation"], currentIndex=0)]
        self.send_response(401 if "key" in broken else 200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


class Threads(socketserver.ThreadingTCPServer):
    daemon_threads = allow_reuse_address = True


screen = {"presentations": []}
serve = lambda kind, handler: (lambda s: (threading.Thread(target=s.serve_forever, daemon=True).start(), s.server_address[1])[1])(kind(("127.0.0.1", 0), handler))
smtp, imap, web = (serve(Threads, h) for h in (Smtp, Imap, Web))
ready_check.WEB_PORT, ready_check.IMAP, ready_check.DNS_PORT = web, ("127.0.0.1", imap), serve(socketserver.ThreadingUDPServer, Dns)
ready_check.MAIL_WAIT = 3
ready_check.shutil.which = lambda tool: "smbclient"
opened = []
ready_check.ReadyCheck.open_share = staticmethod(lambda tool, login, share, path, text, own: opened.append((login["username"], share, own)) or
                                                 ("NT_STATUS_LOGON_FAILURE" if "shares" in broken else ""))

# --- a server with the water exercise on it
for host in ("aquaflow-water.rpl", "kestrel-automation.rpl", "blue.aquaflow-water.rpl", "blue.kestrel-automation.rpl"):
    (TMP / "www" / host).mkdir(parents=True)
    about = {"title": host, "kind": "organisation" if "aqua" in host else "supplier", "team": "blue" if host.startswith("blue") else ""}
    (TMP / "www" / host / ".ripple-site.json").write_text(json.dumps(about))
for d in ("sites-available", "sites-enabled", "why", "shares"):
    (TMP / d).mkdir()
for host in ("aquaflow-water.rpl", "blue.aquaflow-water.rpl", "why.rpl", "cyberchef.rpl"):
    (TMP / "sites-available" / host).write_text(f"server {{ server_name {host}; }}")
    (TMP / "sites-enabled" / host).symlink_to(TMP / "sites-available" / host)
(TMP / "key").write_text("RIPPLE_KEY=x")
(TMP / "credentials.txt").write_text(f"Mailbox {BOSS}: boss-password\nFile shares: \\\\ripple.rpl\\<share>  user participant / share-password\n")
(TMP / "app/config.json").write_text(json.dumps({
    "smtp_port": smtp, "white_cell_address": BOSS, "accounts_list_file": str(TMP / "people"), "after_account_change": [], "mail_wipe_commands": [], "mail_folder_command": "",
    "teams_command": "true", "vhosts_root": str(TMP / "www"), "nginx_sites_available": str(TMP / "sites-available"), "nginx_test_cmd": "true", "nginx_reload_cmd": "true",
    "websites": [f"why | http://why.rpl | {TMP}/why | {TMP}/sites-available/why.rpl"], "sheets_url": "http://team.rpl", "social_command": "true", "site_looks_dir": str(SRC.parents[1] / "wordpress-sites"),
    "shares_root": str(TMP / "shares"), "share_path_template": "{shares_root}/injects/{role}", "slides_url": f"http://127.0.0.1:{web}", "slides_key_file": str(TMP / "key"),
    "logins_file": str(TMP / "credentials.txt"), "services": ["named"], "service_status_command": "echo active", "setup_command": "true", "admin_password_hash": ripple_panel.admin_hash(PASSWORD)}))
P = ripple_panel.Panel(TMP / "app/config.json", False)
P.net = {"address": "127.0.0.1", "prefix": 24, "gateway": "", "mac": "", "fixed": True, "trial_ends": 0}
passwords = lambda: {**{p["email"]: p["password"] for p in P.state["participants"]}, BOSS: "boss-password"}


def settle():
    """Waits for the websites, then gives the pretend mail server the panel's mailboxes and aliases."""
    while P.state["team_setup"]["status"] == "working":
        time.sleep(.05)
    for a in passwords():
        mailboxes.setdefault(a, {})
    aliases.clear()
    aliases.update({P.persona(P.active(), k, t)[1].lower(): BOSS for k in P.active()["personas"] for t in ("", "blue")})


def run(fix=None):
    """What a check finds that isn't fine, as {part: [(status, words, button)]}."""
    ok, msg = P.ready.fix(fix) if fix else (True, "")
    ok, msg = P.ready.start(time.time()) if ok else (ok, msg)
    if not ok:
        return msg
    while P.ready.result["busy"]:
        time.sleep(.05)
    return {p["id"]: [(f["status"], f["text"], f["fix"]) for f in p["found"] if f["status"] != "ok"] for p in P.ready.result["parts"] if any(f["status"] != "ok" for f in p["found"])}


def breaks(what, part, status, words, fix, *things):
    broken.update(things)
    got = run()
    broken.difference_update(things)
    check(what, list(got) == [part] and len(got[part]) == 1 and got[part][0][0] == status and words in got[part][0][1] and got[part][0][2] == fix, got)


try:
    P.select_exercise("water-ot-dosing")
    settle()
    who = P.state["participants"][0]["email"]
    mailboxes[who][7] = b"Subject: Keep me\r\n\r\nHello"
    mailboxes[who][8] = f"Subject: Old test\r\n{ready_check.MARK}: 1234-all\r\n\r\nLeft behind".encode()
    got = run()
    check("nothing to fix when everything works", got == {}, got)
    check("every test message is deleted, with one an earlier check left, and other mail is kept", {a: list(m) for a, m in mailboxes.items() if m} == {who: [7]}, mailboxes)
    check("nothing is left in the shares", not list((TMP / "shares").iterdir()), list((TMP / "shares").rglob("*")))
    check("the shares are opened as a participant", opened == [("participant", "injects", "team")], opened)

    # --- one thing broken at a time: only that is reported, with the button that puts it right
    breaks("mail that can't be sent", "email", "problem", "can't be sent", "restart", "smtp")
    breaks("mailboxes that can't be opened", "email", "problem", "can't be opened", "restart", "imap")
    breaks("a message that doesn't arrive", "email", "problem", f"didn't arrive for {who}.", "restart", who)
    was = P.state["participants"][0]["password"]
    passwords_now, passwords = passwords, lambda: dict(passwords_now(), **{who: "something else"})
    breaks("a mailbox password that doesn't work", "email", "problem", f"don't work: {who}.", "mail")
    passwords = passwords_now
    kept = mailboxes.pop(who)
    breaks("a mailbox that isn't there", "email", "problem", f"don't work: {who}.", "mail")
    mailboxes[who] = kept
    kept = dict(aliases)
    aliases.clear()
    breaks("replies that don't reach the facilitator", "email", "problem", "Replies to the exercise's characters", "mail")
    aliases.update(kept)
    breaks("names that don't work", "server", "problem", "don't work", "restart", "dns")
    breaks("names that lead to an old address", "server", "problem", "wrong address", "restart", "address")
    breaks("an exercise's website that's down", "websites", "problem", "Not working: aquaflow-water.rpl.", "restart", "aquaflow-water.rpl")
    breaks("a social site whose database is down", "websites", "problem", "Not working: why.rpl.", "restart", "why.rpl/api/config?platform=why")
    breaks("webmail that's down", "websites", "problem", "Not working: Webmail.", "restart", "mail.rpl")
    breaks("an extra that's down is only worth a look", "websites", "warn", "Not working: CyberChef.", "restart", "cyberchef.rpl")
    breaks("a share password that doesn't work", "files", "problem", "can't be opened with the participants’ password", "settings", "shares")
    breaks("slides the panel can't change", "slides", "problem", "can't change the slides", "restart", "key")
    (TMP / "shares").chmod(0o755)
    P.cfg["shares_root"] = str(TMP / "key")
    breaks("a share that can't be written to", "files", "problem", "can't be written to", "restart")
    P.cfg["shares_root"] = str(TMP / "shares")
    P.cfg["slides_url"], url = "http://127.0.0.1:1", P.cfg["slides_url"]
    breaks("slides that have stopped", "slides", "problem", "stopped working", "restart")
    P.cfg["slides_url"] = url

    # --- the buttons that put something right
    P.set_site("aquaflow-water.rpl", "deface")
    breaks("a website that's still defaced", "websites", "problem", "Still defaced or taken down from earlier: aquaflow-water.rpl", "sites")
    check("and the button puts it back", run("sites") == {} and not (TMP / "www/aquaflow-water.rpl/index.html").exists())
    P.switch_sites({"aquaflow-water.rpl": False})
    breaks("a website that's switched off", "websites", "problem", "Switched off, but the exercise needs them: aquaflow-water.rpl", "websites")
    P.switch_sites({"aquaflow-water.rpl": True})
    screen["presentations"] = [{"id": "another", "slides": [{"id": "x"}], "currentIndex": 0}]
    breaks("another presentation on screen", "slides", "problem", "different presentation", "slides")
    P.set_auto_slides(False)
    breaks("slides that don't follow the exercise", "slides", "warn", "don't follow", "slides")
    check("and the button shows the first slide and lets them follow", run("slides") == {} and P.state["auto_slides"] and screen["presentations"][0]["id"] == "ex_water-ot-dosing")

    # --- around a run
    P.state["used"] = True
    breaks("what an earlier run left", "exercise", "warn", "earlier run", "reset")
    P.clock_action("start")
    check("it doesn't run during an exercise", "is running" in run() and "is running" in run("mail"), run())
    P.clock_action("end")
    got = run()
    check("and asks for a reset after one", got["exercise"][0][2] == "reset" and "has ended" in got["exercise"][0][1], got)
    P.clock_action("rewind")
    P.state["used"] = False

    # --- teams
    P.save_teams([{"name": "Blue"}])
    settle()
    P.load_slides(restart=True)
    opened.clear()
    got = run()
    check("a team's own websites, mailboxes and shares are checked", got == {} and [o[:2] for o in opened] == [("team-blue", "blue-injects")], (got, opened))
    breaks("a team's website that's down", "websites", "problem", "Not working: blue.aquaflow-water.rpl.", "restart", "blue.aquaflow-water.rpl")
    P.state["roles_off"], everyone, P.state["participants"] = {}, P.state["participants"], []
    got = run()
    check("nobody to send to", got.get("exercise", [("", "", "")])[0][1:] == ("Nobody has a mailbox yet.", "participants"), got)
    P.state["participants"] = everyone

    # --- in the browser
    ripple_panel.Handler.panel = P
    srv = ripple_panel.ThreadingHTTPServer(("127.0.0.1", 0), ripple_panel.Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    P.ready.result = None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page, errors = browser.new_page(viewport={"width": 1200, "height": 1100}, device_scale_factor=2), []
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"http://127.0.0.1:{srv.server_address[1]}/")
        check("nobody can run it without signing in", page.evaluate("""async () => (await fetch('api/ready', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: '{}'})).status""") == 401)
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.click("text=Check everything")
        page.wait_for_selector("#readyCard >> text=Checking…")
        page.wait_for_selector("#readyCard >> text=Everything works.")
        check("the card says that everything works, and what only a person can check", page.locator(".rc-ok").count() == 6 and "Join a phone" in page.inner_text("#readyCard"), page.inner_text("#readyCard"))
        page.locator("#readyCard").screenshot(path=SHOTS / "ready-ok.png")
        P.set_site("blue.aquaflow-water.rpl", "deface")
        page.wait_for_selector("#readyCard >> text=Something has changed since this check")
        check("a check that's out of date says so", True)
        broken.update({"blue.aquaflow-water.rpl", "cyberchef.rpl", "imap"})
        page.click('[data-act="rc-start"]')
        page.wait_for_selector("#readyCard >> text=2 things need fixing before you start.")
        page.locator("#readyCard").screenshot(path=SHOTS / "ready-problems.png")
        broken.clear()
        page.click('[data-fix="sites"]')
        page.wait_for_selector("#readyCard >> text=Everything works.")
        check("the button puts the website back and checks again", not (TMP / "www/blue.aquaflow-water.rpl/index.html").exists())
        page.evaluate("Date.now = (real => () => real() + 3 * 3600e3)(Date.now)")
        page.click('[data-act="rc-start"]')
        page.wait_for_selector("#readyCard >> text=1 thing to look at")
        check("a clock that's wrong is pointed out", "clock doesn't match" in page.inner_text("#readyCard") and "Nothing is broken" in page.inner_text("#readyCard"), page.inner_text("#readyCard"))
        page.set_viewport_size({"width": 375, "height": 800})
        wide = page.evaluate("[...document.querySelectorAll('#readyCard *')].filter(e => e.getBoundingClientRect().right > 375).length")
        check("it fits a phone", wide == 0, wide)
        page.locator("#readyCard").screenshot(path=SHOTS / "ready-phone.png")
        page.click("text=Start exercise")
        page.wait_for_selector("#readyCard", state="detached")
        check("it's out of the way during the exercise", True)
        check("no page errors", not errors, errors)
        browser.close()

    P.clock_action("end")
    P.cli_dry = True
    P.clock_action("rewind")
    P.state["used"] = False
    got = run()
    check("in rehearsal mode it says nothing is really sent", list(got) == ["exercise"] and "Rehearsal mode" in got["exercise"][0][1] and {p["status"] for p in P.ready.result["parts"][1:]} == {"skipped"}, got)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
