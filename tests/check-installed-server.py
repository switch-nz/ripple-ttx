#!/usr/bin/env python3
"""Runs a whole exercise on an installed RIPPLE server, then resets it.

    sudo python3 check-installed-server.py --wipe

Only for a test server: it replaces the participant list, sends every inject,
defaces and restores sites, and runs the reset. It signs in with the password
in /root/ripple/credentials.txt.
"""
import http.client, http.cookiejar, imaplib, json, os, pathlib, re, smtplib, subprocess, sys, time
import urllib.error, urllib.parse, urllib.request
from email.message import EmailMessage

if "--wipe" not in sys.argv or os.geteuid() != 0:
    sys.exit(__doc__)

CREDS = open("/root/ripple/credentials.txt").read()
PANEL_PW = re.search(r"^Control panel:.*   password (\S+)", CREDS, re.M)
if not PANEL_PW:
    sys.exit("The first-start wizard is finished on this server, so its first password is gone. Use a new test server.")
PANEL_PW = PANEL_PW[1]
PACKS = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path("/opt/ripple/control-panel/exercises").glob("*/exercise.json"))}
PACK = PACKS["water-ot-dosing"]
direct = urllib.request.ProxyHandler({})
jar = http.cookiejar.CookieJar()
session = urllib.request.build_opener(direct, urllib.request.HTTPCookieProcessor(jar))
visitor = urllib.request.build_opener(direct)
tally = {"PASS": 0, "FAIL": 0}


def check(name, good, detail=""):
    word = "PASS" if good else "FAIL"
    tally[word] += 1
    print(word, name, "" if good else f"-> {detail}")


def panel(path, body=None):
    req = urllib.request.Request("http://127.0.0.1/control/api/" + path, headers={"Host": "ripple.rpl", "X-Ripple": "1"},
                                 data=None if body is None else json.dumps(body).encode())
    try:
        return json.load(session.open(req))
    except urllib.error.HTTPError as e:
        return dict(json.load(e), code=e.code)


def page(host, path="/"):
    try:
        r = visitor.open(urllib.request.Request("http://127.0.0.1" + path, headers={"Host": host}))
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def inbox(user, password):
    m = imaplib.IMAP4("127.0.0.1")
    m.login(f'"{user}"' if " " in user else user, password)
    m.select("INBOX")
    out = [m.fetch(i, "(BODY[HEADER.FIELDS (SUBJECT)])")[1][0][1].decode() for i in m.search(None, "ALL")[1][0].split()]
    m.logout()
    return out


def can_sign_in(user, password):
    try:
        inbox(user, password)
        return True
    except Exception as e:
        print("   ", e)
        return False


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


# --- the door
for host in ("ripple.rpl", "mail.rpl", "why.rpl", "fakebook.rpl", "linkup.rpl", "things.rpl", "viruspartial.rpl", "cyberchef.rpl", "team.rpl"):
    code = page(host)[0]
    check(f"{host} loads", code == 200, code)
if os.path.exists("/etc/nginx/sites-enabled/ctf.rpl"):
    code = 0
    for _ in range(40):  # CTFd takes a while to start
        c = http.client.HTTPConnection("127.0.0.1", timeout=20)
        c.request("GET", "/", headers={"Host": "ctf.rpl"})
        code = c.getresponse().status
        if code in (200, 302):
            break
        time.sleep(3)
    check("ctf.rpl loads", code in (200, 302), code)
    c = http.client.HTTPConnection("127.0.0.1", timeout=20)
    c.request("GET", "/setup", headers={"Host": "ctf.rpl"})
    r = c.getresponse()
    check("a visitor can't make themselves CTF administrator", r.status == 302, r.status)
    ctf = urllib.request.build_opener(direct, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    ask = lambda path, data=None: ctf.open(urllib.request.Request("http://127.0.0.1:8000" + path, data)).read().decode()
    nonce = re.search(r"""['"]csrfNonce['"]:\s*"([^"]+)""", ask("/login"))[1]
    pw = re.search(r"^CTF: .*admin / (\S+)", CREDS, re.M)[1]
    ask("/login", urllib.parse.urlencode({"name": "admin", "password": pw, "nonce": nonce}).encode())
    check("the CTF administrator's password works", '"success": true' in ask("/api/v1/configs").replace('":true', '": true'))
check("panel can't be claimed by a visitor", panel("session")["needs_setup"] is False and not panel("setup", {"password": "not-the-owner"}).get("ok"))
check("wrong password refused", panel("login", {"password": "wrong"}).get("code") == 403)
check("status needs a sign-in", panel("status").get("code") == 401)
check("panel sign-in", panel("login", {"password": PANEL_PW}).get("ok"))
status = panel("status")
print("    services:", status.get("services"))

check("the panel shows every service", {"ripple-ctfd", "ripple-slidesynq", "postfix", "smbd"} <= set(status.get("services", {})), status.get("services"))

# --- presenter password, from two participants' addresses
key = re.search(r"presenter\?key=(\w+)", CREDS)[1]


def slides(address, password):
    c = http.client.HTTPConnection("127.0.0.1", timeout=10, source_address=(address, 0))
    c.request("GET", "/api/state", headers={"Host": "ripple.rpl", "X-Ripple-Key": password})
    return c.getresponse().status


for _ in range(10):
    slides("127.0.0.77", "guess")
check("guessing the presenter password locks out the guesser", slides("127.0.0.77", key) == 429)
check("and not the presenter", slides("127.0.0.5", key) == 200)

# --- no published passwords
published = [u for u in (l.split("|")[0] for l in open("/etc/ripple/mail-users.list") if "|" in l and l[0] != "#")
             for p in ("ChangeMe-Ripple1", "Exercise1!", "generate") if f"|{p}|" in open("/etc/ripple/mail-users.list").read()]
check("mailbox passwords are this server's own", not published, published)

# --- accounts and mail
people = [{"name": "Ana Exec", "email": "ana@ripple.rpl", "role": "Exec", "password": "Pass-word-1"},
          {"name": "Ben Security", "email": "ben@aquaflow-water.rpl", "role": "IT Security"},
          {"name": "Cy Comms", "email": "cy@brand-new-domain.rpl", "role": "Comms"},
          {"name": "Dee Engineer", "email": "dee@ripple.rpl", "role": "OT Engineering"}]
r = panel("participants/save", {"participants": people})
check("participant accounts created", r.get("ok") and not r.get("warn"), r)
passwords = {p["email"]: p["password"] for p in r.get("participants", [])}
time.sleep(1)
for user, pw in passwords.items():
    check(f"{user} can sign in to mail", can_sign_in(user, pw))
first = next(line.split("|") for line in open("/etc/ripple/mail-users.list") if "|" in line and line[0] != "#")
check("the platform's own mailboxes still work", can_sign_in(first[0], first[1]))
check("exercise selected", panel("exercise/select", {"id": PACK["id"] if "id" in PACK else "water-ot-dosing"}).get("ok"), panel("status").get("exercises"))
check("persona replies go to the white cell", "soc@ripple.rpl facilitator@ripple.rpl" in open("/etc/postfix/virtual").read())

# --- team sheets
sheets = panel("sheets", {"online": True})
check("team sheets have an address", sheets.get("address") == "http://team.rpl", sheets)
code = sheets["teams"][0]["code"]


def team_sheet(code):
    """What a team sees after typing its code at team.rpl."""
    c = http.client.HTTPConnection("127.0.0.1", timeout=20)
    c.request("POST", "/", "code=" + code, {"Host": "team.rpl", "Content-Type": "application/x-www-form-urlencoded"})
    r = c.getresponse()
    r.read()
    c.request("GET", "/", headers={"Host": "team.rpl", "Cookie": (r.getheader("Set-Cookie") or "").split(";")[0]})
    return c.getresponse().read().decode()


text = team_sheet(code)
wanted = [passwords["ben@aquaflow-water.rpl"], "http://aquaflow-water.rpl", "http://why.rpl", "http://things.rpl", "ripple.rpl\\team", "AquaFlow Water Services", "data:font/woff2"]
check("a team's code opens its sheet, with everything it needs", all(w in text for w in wanted), [w for w in wanted if w not in text])
check("a wrong code doesn't", passwords["ben@aquaflow-water.rpl"] not in team_sheet("aaaa-aaaa"))
check("the panel can't be reached at team.rpl", b"RIPPLE Control" not in page("team.rpl", "/index.html")[1] and b"authed" not in page("team.rpl", "/api/session")[1]
      and b"authed" not in page("team.rpl", "/../api/session")[1] and b"authed" not in page("team.rpl", "/%2e%2e/api/session")[1])
panel("sheets", {"online": False})
check("and closes when it's turned off", passwords["ben@aquaflow-water.rpl"] not in team_sheet(code))

# --- run every inject
def slide():
    """The slide participants are sent, as (deck, slide id, everything sent)."""
    raw = page("ripple.rpl", "/api/state")[1].decode()
    deck = json.loads(raw)["state"]["presentations"][0]
    return deck["id"], deck["slides"][deck["currentIndex"]].get("id"), raw


check("choosing an exercise shows its first slide", slide()[:2] == ("ex_water-ot-dosing", "start"), slide()[:2])
panel("auto", {"enabled": False})
check("clock starts", panel("clock", {"action": "start"}).get("ok"))
for inj in PACK["injects"]:
    if "web" not in inj:
        r = panel("inject/fire", {"id": inj["id"]})
        check(f"inject {inj['id']} sent", r.get("ok"), r)
        check(f"inject {inj['id']} changes the slide", slide()[1] == inj["id"], (slide()[1], r))
check("participants aren't sent facilitator notes or later slides", "notes" not in slide()[2] and "debrief" not in slide()[2])
time.sleep(4)
ben = ("ben@aquaflow-water.rpl", passwords["ben@aquaflow-water.rpl"])
check("injects arrive by email", len(inbox(*ben)) > 2)
check("files land in the injects share", bool(sh("find", "/srv/ripple/shares/injects", "-type", "f")))
msg = EmailMessage()
msg["From"], msg["To"], msg["Subject"] = ben[0], "soc@ripple.rpl", "Reply to the SOC"
msg.set_content("Test")
smtplib.SMTP("127.0.0.1").send_message(msg)
time.sleep(3)
check("a reply to a persona reaches the facilitator", any("Reply to the SOC" in s for s in inbox(first[0], first[1])))

jo = PACK["personas"]["media"]["email"]
for to, subject in ((jo, "Our answer for the journalist"), ("facilitator@ripple.rpl", "A question for the facilitator")):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = ben[0], to, subject
    msg.set_content("Test")
    smtplib.SMTP("127.0.0.1").send_message(msg)
time.sleep(3)
got = inbox(first[0], first[1])
check("a reply to an outside character reaches the facilitator", any("Our answer for the journalist" in s for s in got), got)
check("participants can write to the facilitator", any("A question for the facilitator" in s for s in got), got)

# --- websites
sites = {s["id"]: s for s in status.get("websites", [])}
print("    websites:", ", ".join(sites))
if any(s.endswith("-water.rpl") for s in sites):  # WordPress is installed
    needed = {w["site"] for p in PACKS.values() for i in p["injects"] for w in i.get("web", [])}
    check("every exercise's website is here", needed <= set(sites), needed - set(sites))
for sid, host in (("fakebook", "fakebook.rpl"), ("viruspartial.rpl", "viruspartial.rpl"), ("aquaflow-water.rpl", "aquaflow-water.rpl")):
    if sid not in sites:
        print("SKIP", sid, "isn't installed")
        continue
    before = page(host)
    for action in ("deface", "outage", "nginx503"):
        r = panel("web/set", {"site": sid, "action": action})
        time.sleep(1.5 if action == "nginx503" else 0)  # nginx reloads in the background
        now = page(host)
        check(f"{sid} {action}", r.get("ok") and now != before and (action != "nginx503" or now[0] == 503), (r, now[0]))
    r = panel("web/set", {"site": sid, "action": "restore"})
    time.sleep(1.5)
    check(f"{sid} restored exactly", page(host)[0] == before[0] and (sid == "aquaflow-water.rpl" or page(host) == before), r)
if "aquaflow-water.rpl" in sites:
    ours = lambda host, text: text in str(page(host))
    check("the organisations' sites have their pages", ours("aquaflow-water.rpl", "in your water?") and ours("aquaflow-water.rpl", "ripple-org/site/art/hero.svg"))
    now = {s["host"]: s["on"] for s in panel("status")["websites"]}
    need = panel("status")["exercise"]["sites"]
    check("the exercise's websites are on, and the leak site is off", all(now[h] for h in need) and not now["locksmiths.rpl"], now)
    check("a website that's off can't be opened", not ours("locksmiths.rpl", "We open things"))
    r = panel("web/set", {"site": "locksmiths.rpl", "action": "on"})
    time.sleep(1.5)
    check("an inject can turn a website on", r.get("ok") and ours("locksmiths.rpl", "We open things"), r)

# --- reset
if "aquaflow-water.rpl" in sites:  # someone edits the water company's site during the exercise
    wp = lambda *a: sh("runuser", "-u", "www-data", "--", "wp", "--path=/var/www/html/aquaflow-water.rpl", *a)
    written = lambda: (wp("post", "list", "--post_type=post,page", "--post_status=any", "--fields=ID,post_title,post_status"), wp("option", "get", "blogname"))
    was = written()
    wp("post", "create", "--post_title=WRITTEN DURING THE EXERCISE", "--post_status=publish")
    wp("option", "update", "blogname", "CHANGED")
    wp("post", "delete", wp("post", "list", "--post_type=page", "--name=contact", "--field=ID"), "--force")
    check("a site can be edited during the exercise", written() != was and b"WRITTEN DURING" in page("aquaflow-water.rpl", "/news/")[1])
panel("web/set", {"site": "why", "action": "deface"})
posts = lambda: sh("mariadb", "-N", "-e", "SELECT COUNT(*), SUM(content = 'PARTICIPANT POST') FROM why_db.posts").split()
start = posts()
sh("mariadb", "-e", "INSERT INTO why_db.posts(user_id, content, created_at) SELECT id, 'PARTICIPANT POST', 1 FROM why_db.users WHERE is_admin = 0 LIMIT 1")
panel("clock", {"action": "end"})
check("ending the exercise shows the debrief", slide()[1] == "debrief", slide()[1])
steps = [s["id"] for s in panel("reset/preview")["steps"] if s.get("default") and not s.get("disabled")]
r = panel("reset", {"steps": steps, "confirm": "RESET"})
check("reset finishes", r.get("ok") and all(x["ok"] for x in r["report"]), r)
time.sleep(1.5)
check("the reset turns that website off again", "We open things" not in str(page("locksmiths.rpl")))
if "aquaflow-water.rpl" in sites:
    check("what was written on the website is gone, and its own pages are back", written() == was and page("aquaflow-water.rpl", "/contact/")[0] == 200, (was, written()))
    check("and the reset has nothing left to undo", not next(s for s in panel("reset/preview")["steps"] if s["id"] == "content")["default"])
check("the slides are back at the start", slide()[1] == "start", slide()[1])
check("participant mail is gone", inbox(*ben) == [])
check("shares are empty", sh("find", "/srv/ripple/shares", "-type", "f") == "")
check("participants' posts are gone, demo posts are back", posts() == start, (start, posts()))
check("defaced site is back", b"defaced" not in page("why.rpl")[1].lower() and page("why.rpl")[0] == 200)
demo = sh("mariadb", "-N", "-e", "SELECT pw_hash FROM why_db.users WHERE is_admin = 0 LIMIT 1")
demo_pw = re.search(r"demo accounts: password (\S+)", CREDS)[1]
check("demo accounts keep this server's password after a reset", sh("php", "-r", "echo password_verify($argv[1], $argv[2]) ? 'y' : 'n';", demo_pw, demo) == "y")
hashed = sh("mariadb", "-N", "-e", "SELECT pw_hash FROM why_db.users WHERE username = 'admin'")
matches = lambda pw: sh("php", "-r", "echo password_verify($argv[1], $argv[2]) ? 'y' : 'n';", pw, hashed) == "y"
check("site admin password is this server's own", matches(re.search(r"why\.rpl/ +administrator: admin / (\S+)", CREDS)[1]) and not matches("admin123"))

# --- the exercise builder, through nginx
r = panel("builder/create", {"title": "Server check", "start": "copy", "from": "water-ot-dosing"})
check("the builder copies an exercise", r.get("ok"), r)
if r.get("ok"):
    made, big = r["id"], os.urandom(20_000_000)
    link = "http://127.0.0.1/control/api/builder/"
    send = lambda path, data: json.load(session.open(urllib.request.Request(link + path, data, {"Host": "ripple.rpl", "X-Ripple": "1", "Content-Type": "application/octet-stream"})))
    check("a 20 MB file uploads", send(f"upload?id={made}&name=big.bin", big).get("ok"))
    saved = session.open(urllib.request.Request(link + f"export?id={made}", headers={"Host": "ripple.rpl"})).read()
    again = send("import", saved)
    kept = pathlib.Path("/var/lib/ripple/control-panel/exercises") / again.get("id", "-") / "files/big.bin"
    check("an exercise saved to a file can be added again", again.get("ok") and kept.read_bytes() == big, {k: again.get(k) for k in ("ok", "error")})
    check("both can be deleted", all(panel("builder/delete", {"id": i}).get("ok") for i in (made, again.get("id"))))

# --- the first-start wizard, last because it changes the password
check("the wizard waits on a new server", panel("status")["config"]["setup_done"] is False)
options = panel("setup/options")
check("the wizard offers every exercise's sector", options["sectors"] == sorted({p["sector"] for p in PACKS.values()}), options["sectors"])
check("the wizard offers every exercise's incident type", options["incident_types"] == sorted({p["incident_type"] for p in PACKS.values()}), options["incident_types"])
check("the wizard offers time zones and file shares", "Pacific/Auckland" in options["time_zones"] and options["shares"], options["shares"])
NEW_PW, SHARE_PW = "chosen-in-the-wizard", "Shared-files-1"
r = panel("setup/finish", {"password": NEW_PW, "platform_name": "Test exercise", "sector": "Water", "incident_type": "Third-party breach",
                           "time_zone": "Pacific/Auckland", "share_password": SHARE_PW})
check("the wizard finishes", r.get("ok"), r)
check("the wizard chooses the exercise that fits", panel("status")["exercise"]["id"] == "third-party-breach--water", panel("status")["exercise"]["id"])
check("the time zone changes", os.readlink("/etc/localtime").endswith("/Pacific/Auckland"), os.readlink("/etc/localtime"))


def share_opens(password):
    return subprocess.run(["smbclient", "//127.0.0.1/injects", "-U", f"participant%{password}", "-c", "ls"],
                          capture_output=True, text=True).returncode == 0


if subprocess.run(["which", "smbclient"], capture_output=True).returncode == 0:
    check("participants open the shares with the new password", share_opens(SHARE_PW))
    check("and not the published one", not share_opens("Exercise1!"))
else:
    print("SKIP the file share password: smbclient isn't installed")
check("the old panel password stops working", panel("login", {"password": PANEL_PW}).get("code") == 403)
check("the new one works", panel("login", {"password": NEW_PW}).get("ok"))
now_recorded = open("/root/ripple/credentials.txt").read()
check("the list of passwords is up to date", SHARE_PW in now_recorded and "Exercise1!" not in now_recorded
      and PANEL_PW not in now_recorded and NEW_PW not in now_recorded)
shown = {x["label"]: x["text"] for x in panel("logins")["logins"]}
check("facilitators can see the logins", {"SlideSynq presenter", "File shares", "CTF"} <= set(shown), list(shown))
check("but not the server's own", not any("dbpass" in t for t in shown.values()) and "Server sign-in" not in shown, list(shown))
check("visitors can't", page("ripple.rpl", "/control/api/logins")[0] == 401)
check("the panel opens by the server's address", b"RIPPLE Control" in page("127.0.0.1", "/control/")[1])

print(f"\n{tally['PASS']} passed, {tally['FAIL']} failed")
sys.exit(bool(tally["FAIL"]))
