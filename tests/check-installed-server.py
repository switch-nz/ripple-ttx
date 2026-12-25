#!/usr/bin/env python3
"""Runs a whole exercise on an installed RIPPLE server, then resets it.

    sudo python3 check-installed-server.py --wipe

Only for a test server: it replaces the participant list, sends every inject,
defaces and restores sites, and runs the reset. It signs in with the password
in /root/ripple/credentials.txt.
"""
import http.client, http.cookiejar, imaplib, json, os, pathlib, re, smtplib, socket, subprocess, sys, time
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
check("wrong password refused", panel("login", {"username": "ripple", "password": "wrong"}).get("code") == 403)
check("status needs a sign-in", panel("status").get("code") == 401)
check("wrong username refused", panel("login", {"username": "admin", "password": PANEL_PW}).get("code") == 403)
check("panel sign-in", panel("login", {"username": "ripple", "password": PANEL_PW}).get("ok"))
check("a new server starts with the published login, and says so", PANEL_PW == "ripple" and panel("status").get("default_login") is True)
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

# --- websites, mailboxes and accounts are only here while an exercise needs them
def settled():
    """Waits until the exercise's websites and logins are made."""
    for _ in range(300):
        s = panel("status")
        if s["team_setup"]["status"] != "working":
            return s
        time.sleep(1)
    return s


ORGANISATIONS = ("organisation", "supplier", "criminal")
its_sites = lambda st: {s["host"] for s in st["websites"] if s.get("kind") in ORGANISATIONS}
uses = lambda pack: set(pack.get("sites", [])) | {w["site"] for i in pack["injects"] for w in i.get("web", [])}
WORDPRESS = os.path.exists("/etc/ripple/wordpress.env")
check("no organisation has a website or mailbox before an exercise is chosen", not its_sites(status) and "water" not in open("/etc/dovecot/users").read(), its_sites(status))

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


def webmail(user, password, subject):
    """Signs in to the webmail as a browser does, finds the message with that subject and opens it. Returns its page."""
    web = urllib.request.build_opener(direct, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    get = lambda query, data=None, **h: web.open(urllib.request.Request("http://127.0.0.1/?" + query, data, {"Host": "mail.rpl", **h}), timeout=60).read().decode()
    token = lambda text: re.search(r'"request_token":"([^"]+)"', text)[1]
    inside = get("_task=login", urllib.parse.urlencode({"_task": "login", "_action": "login", "_token": token(get("_task=login")), "_user": user, "_pass": password}).encode())
    if '"task":"mail"' not in inside:
        return "couldn't sign in"
    found = get("_task=mail&_action=list&_mbox=INBOX&_remote=1", **{"X-Roundcube-Request": token(inside)})
    row = re.search(r"add_message_row\((\d+)", found) if subject in found else None
    return get(f"_task=mail&_action=show&_mbox=INBOX&_uid={row[1]}") if row else "the message isn't in the list: " + found[:300]


msg = EmailMessage()
msg["From"], msg["To"], msg["Subject"] = "ben@aquaflow-water.rpl", "ana@ripple.rpl", "Webmail check"
msg.set_content("Can you read this in a browser?")
smtplib.SMTP("127.0.0.1").send_message(msg)
time.sleep(3)
opened = webmail("ana@ripple.rpl", passwords["ana@ripple.rpl"], "Webmail check")
check("someone can sign in to the webmail and open a message", "Can you read this in a browser?" in opened, opened[-300:])
first = next(line.split("|") for line in open("/etc/ripple/mail-users.list") if "|" in line and line[0] != "#")
check("the platform's own mailboxes still work", can_sign_in(first[0], first[1]))
check("exercise selected", panel("exercise/select", {"id": PACK["id"] if "id" in PACK else "water-ot-dosing"}).get("ok"), panel("status").get("exercises"))
began, status = time.time(), settled()
print(f"    its websites were made in {time.time() - began:.0f} seconds")
check("its websites are made, and no others", status["team_setup"]["status"] == "ready" and its_sites(status) == (uses(PACK) if WORDPRESS else set()), (status["team_setup"], its_sites(status)))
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

# --- the team's own log, which needs the code but not the online sheets
def team_log(form=None, code=code):
    c = http.client.HTTPConnection("127.0.0.1", timeout=20)
    c.request("POST" if form else "GET", "/log", urllib.parse.urlencode(form) if form else None,
              {"Host": "team.rpl", "Cookie": "rp_team=" + code.replace("-", ""), "Content-Type": "application/x-www-form-urlencoded"})
    r = c.getresponse()
    return r.status, r.read().decode()


check("a team chooses its note takers", team_log({"takers": "Ben and Ana"})[0] == 303 and "Ben and Ana" in team_log()[1], team_log())
check("a wrong code doesn't open the log", "Ben and Ana" not in team_log(code="aaaa-aaaa")[1])

# --- "Ready to start?"
def ready():
    """What the check finds that isn't fine, except the starting login, as [(part, what)]."""
    r = panel("ready", {"time": time.time()})
    for _ in range(240):
        now = panel("status")["ready_check"]
        if r.get("ok") and not now["busy"]:
            print("   ", *(f"{p['label']}: {f['text']}" for p in now["parts"] for f in p["found"]), sep="\n      ")
            return [(p["id"], f["text"]) for p in now["parts"] for f in p["found"] if f["status"] != "ok" and f["fix"] != "login"]
        time.sleep(.5)
    return [("", str(r))]


def with_stopped(service):
    sh("systemctl", "stop", service)
    try:
        return ready()
    finally:
        sh("systemctl", "start", service)
        time.sleep(3)


check("the ready check finds nothing to fix", (found := ready()) == [], found)
check("and leaves nothing behind", inbox("ana@ripple.rpl", passwords["ana@ripple.rpl"]) == [] and not any("Test message" in s for s in inbox(first[0], first[1]))
      and sh("find", "/srv/ripple/shares", "-type", "f") == "", sh("find", "/srv/ripple/shares"))
for service, part in (("postfix", "email"), ("dovecot", "email"), ("smbd", "files"), ("ripple-slidesynq", "slides"), ("named", "server"), ("mariadb", "websites")):
    found = with_stopped(service)
    check(f"it notices that {service} has stopped", part in {p for p, _ in found} and not any("couldn't be checked" in t for _, t in found), found)
for _ in range(60):  # the social sites need the database, and CTFd isn't affected
    if page("why.rpl", "/api/config?platform=why")[0] == 200:
        break
    time.sleep(1)
panel("slides", {"enabled": True})
check("and that they all work again", (found := ready()) == [], found)

# --- run every inject
def slide():
    """The slide participants are sent, as (deck, slide id, everything sent)."""
    raw = page("ripple.rpl", "/api/state")[1].decode()
    deck = json.loads(raw)["state"]["presentations"][0]
    return deck["id"], deck["slides"][deck["currentIndex"]].get("id"), raw


check("choosing an exercise shows its first slide", slide()[:2] == ("ex_water-ot-dosing", "start"), slide()[:2])
panel("auto", {"enabled": False})
rows = lambda query: sh("mariadb", "-N", "-e", query).split("\n")
posts = lambda app: rows(f"SELECT u.username, REPLACE(p.content, '\\n', ' ') FROM {app}_db.posts p JOIN {app}_db.users u ON u.id = p.user_id ORDER BY 1, 2")
stories = lambda: rows("SELECT title FROM things_db.articles ORDER BY 1")
start, news_start = {app: posts(app) for app in ("why", "fakebook", "linkup")}, stories()
check("social media and the news have posts and stories before the exercise", all(len(p) > 20 for p in start.values()) and len(news_start) > 20, ({a: len(p) for a, p in start.items()}, len(news_start)))
check("the exercise's organisations have posted, and the others aren't there", all(sum(x.startswith("aquaflow_water\t") for x in p) and not any(x.startswith("northgrid_energy\t") for x in p)
                                                                                 for p in start.values()) and any(x.startswith("kestrel_automation\t") for x in start["linkup"]), start)
check("clock starts", panel("clock", {"action": "start"}).get("ok"))
check("the team writes in its log", team_log({"kind": "decision", "text": "Shut the gate"})[0] == 303 and "Shut the gate" in team_log()[1], team_log())
for inj in PACK["injects"]:
    if "web" not in inj:
        r = panel("inject/fire", {"id": inj["id"]})
        check(f"inject {inj['id']} sent", r.get("ok"), r)
        check(f"inject {inj['id']} changes the slide", slide()[1] == inj["id"], (slide()[1], r))
check("participants aren't sent facilitator notes or later slides", "notes" not in slide()[2] and "debrief" not in slide()[2])
public = [i for i in PACK["injects"] if "web" not in i]
for app in start:
    due, now = [p["text"] for i in public for p in i.get("social", []) if p["site"] == app], sh("mariadb", "-N", "-r", "-e", f"SELECT content FROM {app}_db.posts")
    check(f"the exercise's posts are on {app}", due and all(t in now for t in due), [t for t in due if t not in now])
due = [n["title"] for i in public for n in i.get("news", [])]
check("the exercise's stories are on the news site", due and set(due) <= set(stories()) and due[0] in page("things.rpl", "/api/articles")[1].decode(), due)
r = panel("inject/adhoc-public", {"social": [{"site": "why", "name": "Someone New", "text": "Posted from the Run tab"}]})
check("the facilitator can post something extra", r.get("ok") and any("Posted from the Run tab" in x for x in posts("why")), r)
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
if WORDPRESS:
    needed, offered = set().union(*map(uses, PACKS.values())), {s["host"] for s in status["website_choices"]} | set(sites)
    check("every exercise's website can be made", needed <= offered, needed - offered)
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
    ours, supplier = lambda host, text: text in str(page(host)), lambda: b"Kestrel Automation" in page("kestrel-automation.rpl")[1]
    check("the organisations' sites have their pages", ours("aquaflow-water.rpl", "in your water?") and ours("aquaflow-water.rpl", "ripple-org/site/art/hero.svg"))
    now = {s["host"]: s["on"] for s in panel("status")["websites"]}
    need = panel("status")["exercise"]["sites"]
    check("the exercise's websites are on", all(now[h] for h in need) and supplier(), now)
    r = panel("web/set", {"site": "kestrel-automation.rpl", "action": "off"})
    time.sleep(1.5)
    check("a website that's off can't be opened", r.get("ok") and not supplier(), r)
    r = panel("web/set", {"site": "kestrel-automation.rpl", "action": "on"})
    time.sleep(1.5)
    check("an inject can turn a website on", r.get("ok") and supplier(), r)
    panel("web/set", {"site": "kestrel-automation.rpl", "action": "off"})

# --- reset
if "aquaflow-water.rpl" in sites:  # someone edits the water company's site during the exercise
    wp = lambda *a: sh("runuser", "-u", "www-data", "--", "wp", "--path=/var/www/html/aquaflow-water.rpl", *a)
    written = lambda: (wp("post", "list", "--post_type=post,page", "--post_status=any", "--fields=ID,post_title,post_status"), wp("option", "get", "blogname"))
    was = written()
    wp("post", "create", "--post_title=WRITTEN DURING THE EXERCISE", "--post_status=publish")
    wp("option", "update", "blogname", "CHANGED")
    wp("post", "delete", wp("post", "list", "--post_type=page", "--name=contact", "--field=ID"), "--force")
    check("a site can be edited during the exercise", written() != was and b"WRITTEN DURING" in page("aquaflow-water.rpl", "/news/")[1])
CTF = os.path.exists("/etc/nginx/sites-enabled/ctf.rpl")
if CTF:  # a facilitator adds two challenges, and a team solves them
    def ctf_api(who, path, data=None, method=None):
        nonce = re.search(r"""['"]csrfNonce['"]:\s*"([^"]+)""", who.open("http://127.0.0.1:8000/login" if who is not ctf else "http://127.0.0.1:8000/admin/challenges").read().decode())[1]
        body = json.dumps(data).encode() if data is not None else None
        r = urllib.request.Request("http://127.0.0.1:8000/api/v1/" + path, body, {"CSRF-Token": nonce, "Content-Type": "application/json"}, method=method)
        return json.load(who.open(r))["data"]

    def ctf_form(who, path, **fields):
        fields["nonce"] = re.search(r"""['"]csrfNonce['"]:\s*"([^"]+)""", who.open("http://127.0.0.1:8000" + path).read().decode())[1]
        who.open("http://127.0.0.1:8000" + path, urllib.parse.urlencode(fields).encode()).read()

    def ctf_player(n):
        who = urllib.request.build_opener(direct, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ctf_form(who, "/register", name=f"player{n}", email=f"player{n}@ripple.rpl", password="play-the-ctf")
        ctf_form(who, "/teams/new", name=f"Team {n}", password="play-the-ctf")
        return who

    dynamic = {"type": "dynamic", "initial": 500, "minimum": 100, "decay": 2, "function": "linear"}
    ids = [ctf_api(ctf, "challenges", {"name": n, "category": "Test", "description": "Test", "state": "visible", **kind})["id"]
           for n, kind in (("Fixed", {"type": "standard", "value": 100}), ("Falling", dynamic))]
    for i in ids:
        ctf_api(ctf, "flags", {"challenge_id": i, "content": "RIPPLE{yes}", "type": "static", "data": ""})
    players = [ctf_player(1), ctf_player(2)]
    solve = lambda who, i, flag="RIPPLE{yes}": ctf_api(who, "challenges/attempt", {"challenge_id": i, "submission": flag})["status"]
    solve(players[0], ids[0], "wrong")
    solved = [solve(who, i) for who in players for i in ids]
    worth = lambda: [ctf_api(ctf, f"challenges/{i}")["value"] for i in ids]
    board = lambda: [(t["name"], t["score"]) for t in ctf_api(ctf, "scoreboard")]
    check("teams score in the CTF", solved == ["correct"] * 4 and len(board()) == 2 and worth()[1] < 500, (solved, board(), worth()))
panel("web/set", {"site": "why", "action": "deface"})
sh("mariadb", "-e", "INSERT INTO why_db.posts(user_id, content, created_at) SELECT id, 'PARTICIPANT POST', 1 FROM why_db.users WHERE is_admin = 0 LIMIT 1")
note = panel("report", {"do": "note", "text": "Written during the exercise", "kind": "well"})
check("the report records the exercise", note.get("ok") and len(note["report"]["events"]) > 10 and note["report"]["notes"], note.get("error"))
form = lambda data=None: visitor.open(urllib.request.Request("http://127.0.0.1/feedback", data, {"Host": "team.rpl"})).read().decode()
check("the feedback form is closed at first", "isn't open" in form())
panel("report", {"do": "feedback", "open": True})
check("participants can open it once it's on", "How was the exercise?" in form() and "Written during" not in form())
form(b"real=4&c-well=Clear+roles")
check("and their answers arrive", [a["comments"] for a in panel("report")["report"]["feedback"]] == [{"well": "Clear roles"}])
panel("clock", {"action": "end"})
check("ending the exercise shows the debrief", slide()[1] == "debrief", slide()[1])
steps = [s["id"] for s in panel("reset/preview")["steps"] if s.get("default") and not s.get("disabled")]
r = panel("reset", {"steps": steps, "confirm": "RESET"})
check("reset finishes", r.get("ok") and all(x["ok"] for x in r["report"]), r)
if CTF:
    check("the reset clears the CTF's scores", board() == [] and ctf_api(ctf, "submissions") == [], board())
    check("its challenges stay, worth their full points", worth() == [100, 500], worth())
    check("its teams stay, and can solve them again", solve(players[0], ids[0]) == "correct" and board() == [("Team 1", 100)], board())
time.sleep(1.5)
if "aquaflow-water.rpl" in sites:
    check("the reset turns that website on again", supplier())
    check("what was written on the website is gone, and its own pages are back", written() == was and page("aquaflow-water.rpl", "/contact/")[0] == 200, (was, written()))
    check("and the reset has nothing left to undo", not next(s for s in panel("reset/preview")["steps"] if s["id"] == "content")["default"])
check("the report is still there after the reset", panel("report")["report"]["notes"][0]["text"] == "Written during the exercise")
check("and so is the team's log, while the next group starts without one", [e["text"] for e in panel("report")["report"]["log"]] == ["Shut the gate"] and "Shut the gate" not in team_log()[1])
check("the slides are back at the start", slide()[1] == "start", slide()[1])
check("participant mail is gone", inbox(*ben) == [])
check("shares are empty", sh("find", "/srv/ripple/shares", "-type", "f") == "")
for app in start:
    check(f"{app} is back to its starting posts", posts(app) == start[app], sorted(set(posts(app)) ^ set(start[app])))
check("the news is back to its starting stories", stories() == news_start, sorted(set(stories()) ^ set(news_start)))
check("defaced site is back", b"defaced" not in page("why.rpl")[1].lower() and page("why.rpl")[0] == 200)
demo = sh("mariadb", "-N", "-e", "SELECT pw_hash FROM why_db.users WHERE username = 'maya_dev'")
demo_pw = re.search(r"demo accounts: password (\S+)", CREDS)[1]
check("demo accounts keep this server's password after a reset", sh("php", "-r", "echo password_verify($argv[1], $argv[2]) ? 'y' : 'n';", demo_pw, demo) == "y")
hashed = sh("mariadb", "-N", "-e", "SELECT pw_hash FROM why_db.users WHERE username = 'admin'")
matches = lambda pw: sh("php", "-r", "echo password_verify($argv[1], $argv[2]) ? 'y' : 'n';", pw, hashed) == "y"
check("site admin password is this server's own", matches(re.search(r"why\.rpl/ +administrator: admin / (\S+)", CREDS)[1]) and not matches("admin123"))

# --- two teams side by side
def looks_up(name):
    """Whether the server's own DNS gives this name an address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    s.sendto(b"\0\7\1\0\0\1\0\0\0\0\0\0" + b"".join(bytes([len(x)]) + x.encode() for x in name.split(".")) + b"\0\0\1\0\1", ("127.0.0.1", 53))
    return s.recv(512)[6:8] != b"\0\0"


def website_login(host, user, password):
    """Whether WordPress lets this login in."""
    c = http.client.HTTPConnection("127.0.0.1", timeout=30)
    c.request("POST", "/wp-login.php", urllib.parse.urlencode({"log": user, "pwd": password, "testcookie": 1}),
              {"Host": host, "Content-Type": "application/x-www-form-urlencoded", "Cookie": "wordpress_test_cookie=WP%20Cookie%20check"})
    return c.getresponse().status == 302


def social_login(app, user, password):
    """Whether a social site lets this login in."""
    req = urllib.request.Request("http://127.0.0.1/api/login", json.dumps({"platform": app, "username": user, "password": password}).encode(),
                                 {"Host": f"{app}.rpl", "Content-Type": "application/json"})
    try:
        return visitor.open(req).status == 200
    except urllib.error.HTTPError:
        return False


def share_does(share, login, command):
    r = subprocess.run(["smbclient", f"//127.0.0.1/{share}", "-U", "%".join(login), "-c", command], capture_output=True, text=True)
    return r.returncode == 0 and "NT_STATUS" not in r.stdout + r.stderr


in_folder = lambda folder, subject: sh("doveadm", "search", "-u", "facilitator@ripple.rpl", "mailbox", folder, "subject", subject) != ""
one = settled()
if "aquaflow-water.rpl" in sites:
    check("a single group can sign in to its own website", website_login("aquaflow-water.rpl", one["team_login"]["username"], one["team_login"]["password"]), one["team_setup"])
r = panel("teams", {"teams": [{"name": "Blue"}, {"name": "Kākāpō"}]})
check("two teams are added", r.get("ok"), r)
began, st = time.time(), settled()
print(f"    made in {time.time() - began:.0f} seconds")
check("their websites and logins are made", st["team_setup"]["status"] == "ready", st["team_setup"])
login = {t["id"]: (t["username"], t["password"]) for t in st["teams"]}
r = panel("participants/save", {"participants": [{"name": f"{n} {t}", "email": f"{n}.{t}", "role": role, "team": t, "password": f"Pass-{t}-1"}
                                                 for t in login for n, role in (("ana", "Exec"), ("ben", "IT Security"), ("cy", "Comms"), ("dee", "OT Engineering"), ("eli", "Legal & Risk"))]})
check("their people get addresses at their team's domain", r.get("ok") and not r.get("warn") and can_sign_in("ana.blue@blue.ripple.rpl", "Pass-blue-1"), r)
hosts = ["blue.aquaflow-water.rpl", "kakapo.aquaflow-water.rpl"] if "aquaflow-water.rpl" in sites else []
for h in hosts:
    check(f"{h} can be found and loads", looks_up(h) and page(h)[0] == 200, (looks_up(h), page(h)[0]))
check("so can the teams' mail domains", looks_up("blue.ripple.rpl") and looks_up("kakapo.mail.rpl"))
check("a team that doesn't exist has no website", "in your water?" not in str(page("green.aquaflow-water.rpl")))
if "aquaflow-water.rpl" in sites:
    check("the original website is gone, and only the teams' are here", "in your water?" not in str(page("aquaflow-water.rpl"))
          and its_sites(st) == {f"{t}.{h}" for t in login for h in uses(PACK)} and not sh("mariadb", "-N", "-e", "SHOW DATABASES LIKE 'wp\\_%'"), its_sites(st))
    check("each team can sign in to its own website, and not the other's", website_login("blue.aquaflow-water.rpl", *login["blue"])
          and not website_login("kakapo.aquaflow-water.rpl", *login["blue"]) and not website_login("blue.kestrel-automation.rpl", *login["blue"]))
    for app in ("why", "fakebook", "linkup"):
        named = sh("mariadb", "-N", "-e", f"SELECT username FROM {app}_db.users WHERE username LIKE 'aquaflow%' ORDER BY 1").split()
        check(f"each team's organisation has its own account on {app}", named == ["aquaflow_water_blue", "aquaflow_water_kakapo"], named)
        check(f"which only its own team can sign in to on {app}", social_login(app, "aquaflow_water_blue", login["blue"][1]) and not social_login(app, "aquaflow_water_kakapo", login["blue"][1]))
if subprocess.run(["which", "smbclient"], capture_output=True).returncode == 0:
    check("a team can save in its own share", share_does("blue", login["blue"], "put /etc/hostname mine.txt"))
    check("not in its injects", share_does("blue-injects", login["blue"], "ls") and not share_does("blue-injects", login["blue"], "put /etc/hostname x.txt"))
    check("and can't open the other team's", not share_does("kakapo", login["blue"], "ls") and not share_does("kakapo-injects", login["blue"], "ls"))
check("the ready check opens each team's websites, mailboxes and shares", (found := ready()) == [], found)
check("the clock starts with two teams", panel("clock", {"action": "start"}).get("ok"))
drop = next(i["id"] for i in PACK["injects"] if i.get("drop") and i.get("to_roles") == ["all"])
r = panel("inject/fire", {"id": drop, "teams": ["blue"]})
time.sleep(4)
check("an inject goes to one team only", r.get("ok") and inbox("ana.blue@blue.ripple.rpl", "Pass-blue-1") and not inbox("ana.kakapo@kakapo.ripple.rpl", "Pass-kakapo-1"), r)
r = panel("inject/fire", {"id": drop})
time.sleep(4)
check("then to the rest", r.get("ok") and len(inbox("ana.blue@blue.ripple.rpl", "Pass-blue-1")) == 1 and len(inbox("ana.kakapo@kakapo.ripple.rpl", "Pass-kakapo-1")) == 1, r)
# Blue answers the email and posts, and Kākāpō changes a page, all as people would
m = imaplib.IMAP4("127.0.0.1")
m.login("ana.blue@blue.ripple.rpl", "Pass-blue-1")
m.select("INBOX")
asked = re.search(r"<\S+>", m.fetch("1", "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")[1][0][1].decode())[0]
m.logout()
msg = EmailMessage()
msg["From"], msg["To"], msg["Subject"], msg["In-Reply-To"], msg["References"] = "Ana <ana.blue@blue.ripple.rpl>", "soc@blue.ripple.rpl", "Re: answered", asked, asked
msg.set_content("On it")
smtplib.SMTP("127.0.0.1").send_message(msg)
sh("mariadb", "-e", "INSERT INTO fakebook_db.posts(user_id, content, created_at) SELECT id, 'BLUE SAYS', UNIX_TIMESTAMP() FROM fakebook_db.users WHERE username = 'aquaflow_water_blue'")
if "aquaflow-water.rpl" in sites:
    its = lambda *a: sh("runuser", "-u", "www-data", "--", "wp", "--path=/var/www/html/kakapo.aquaflow-water.rpl", *a)
    its("post", "update", its("post", "list", "--post_type=page", "--name=contact", "--field=ID"), "--post_content=Call us on the new number", "--user=team-kakapo")
want = {("blue", "reply"), ("blue", "post")} | ({("kakapo", "site")} if "aquaflow-water.rpl" in sites else set())
seen = lambda: {(f["team"], f["kind"]) for f in panel("report")["report"]["firsts"]}
for _ in range(40):
    if seen() == want:
        break
    time.sleep(1)
check("the report records each team's first reply, post and website change", seen() == want, (panel("report")["report"]["firsts"], [x["msg"] for x in panel("status")["log"] if "first" in x["msg"]]))
for t, to in (("blue", "facilitator@ripple.rpl"), ("kakapo", "facilitator@kakapo.ripple.rpl"), ("blue", "soc@blue.ripple.rpl")):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = f"Ana <ana.{t}@{t}.ripple.rpl>", to, f"Question from {t}"
    msg.set_content("Test")
    smtplib.SMTP("127.0.0.1").send_message(msg)
time.sleep(25)
check("their messages are sorted into a folder for each team", in_folder("Blue", "Question from blue") and in_folder("Kākāpō", "Question from kakapo")
      and not in_folder("Kākāpō", "Question from blue") and not in_folder("INBOX", "Question from"), (sh("doveadm", "mailbox", "status", "-u", "facilitator@ripple.rpl", "messages", "*"), [x["msg"] for x in panel("status")["log"] if "mail" in x["msg"]]))
for t in login:
    sh("mariadb", "-e", f"INSERT INTO why_db.posts(user_id, content, created_at) SELECT id, 'TEAM POST', 1 FROM why_db.users WHERE username = 'aquaflow_water_{t}'")
    if "aquaflow-water.rpl" in sites:
        panel("web/set", {"site": f"{t}.aquaflow-water.rpl", "action": "outage"})
        sh("runuser", "-u", "www-data", "--", "wp", f"--path=/var/www/html/{t}.aquaflow-water.rpl", "option", "update", "blogname", "CHANGED")
sh("mariadb", "-e", "INSERT INTO why_db.posts(user_id, content, reply_to, created_at) SELECT u.id, 'REPLY', p.id, 1 FROM why_db.users u JOIN why_db.posts p ON p.content = 'TEAM POST' WHERE u.username = 'aquaflow_water_kakapo'")
news = lambda: sh("mariadb", "-N", "-e", "CHECKSUM TABLE " + ", ".join(f"things_db.`{t}`" for t in sorted(sh("mariadb", "-N", "-e", "SHOW TABLES FROM things_db").split()) if t != "sessions"))
news_was = news()
r = panel("reset", {"team": "blue", "confirm": "RESET", "steps": [s["id"] for s in panel("reset/preview?team=blue")["steps"] if s["default"] and not s.get("disabled")]})
check("one team can be reset", r.get("ok") and all(x["ok"] for x in r["report"]), r)
time.sleep(1.5)
posted = lambda t: sh("mariadb", "-N", "-e", f"SELECT content FROM why_db.posts p JOIN why_db.users u ON u.id = p.user_id WHERE p.starter = 0 AND u.username = 'aquaflow_water_{t}' ORDER BY 1").split("\n")
changed = "aquaflow-water.rpl" in sites
down = {s["host"]: s["state"]["status"] for s in panel("status")["websites"]}
check("its website is back up, and the other team's is still down", not changed or (down["blue.aquaflow-water.rpl"], down["kakapo.aquaflow-water.rpl"]) == ("normal", "outage"), down)
if changed:
    panel("web/set", {"site": "kakapo.aquaflow-water.rpl", "action": "restore"})
state = {t: (posted(t), b"CHANGED" in page(f"{t}.aquaflow-water.rpl")[1],
             bool(sh("find", f"/srv/ripple/shares/teams/{t}", "-type", "f")), bool(inbox(f"ana.{t}@{t}.ripple.rpl", f"Pass-{t}-1"))) for t in login}
check("everything it did is undone", state["blue"] == ([""], False, False, False), state)
check("and nothing of the other team's", not changed or state["kakapo"] == (["REPLY", "TEAM POST"], True, True, True), state)
check("the news stays as it was", news_was and news() == news_was)
check("the reset team can still sign in", not changed or website_login("blue.aquaflow-water.rpl", *login["blue"]) and social_login("why", "aquaflow_water_blue", login["blue"][1]))
panel("clock", {"action": "end"})
steps = [s["id"] for s in panel("reset/preview")["steps"] if s.get("default") and not s.get("disabled")]
r = panel("reset", {"steps": steps, "confirm": "RESET"})
check("the full reset works with teams", r.get("ok") and all(x["ok"] for x in r["report"]) and sh("find", "/srv/ripple/shares", "-type", "f") == ""
      and not in_folder("Blue", "Question") and not in_folder("Kākāpō", "Question"), r)
r = panel("mailboxes", {"mode": "roles"})
panel("mailboxes", {"team": "kakapo", "role": "legal & risk", "on": False})
boxes = {p["email"]: p["password"] for p in panel("status")["participants"]}
check("teams can have a mailbox for each role instead", r.get("ok") and len(boxes) == 9 and "legal@kakapo.ripple.rpl" not in boxes
      and all(can_sign_in(a, boxes[a]) for a in ("security@blue.ripple.rpl", "comms@kakapo.ripple.rpl")), (r, list(boxes)))
r = panel("inject/fire", {"id": next(i["id"] for i in PACK["injects"] if i.get("to_roles") == ["IT Security"]), "teams": ["blue"]})
time.sleep(3)
check("and injects arrive there", r.get("ok") and inbox("security@blue.ripple.rpl", boxes["security@blue.ripple.rpl"]) and not inbox("comms@blue.ripple.rpl", boxes["comms@blue.ripple.rpl"]), r)
panel("reset", {"steps": ["run", "mail", "shares"], "confirm": "RESET"})
r = panel("teams", {"teams": []})
check("going back to one group warns that what the teams did is lost", not r.get("ok") and "can't be undone" in r.get("confirm", "") and len(panel("status")["teams"]) == 2, r)
r = panel("teams", {"teams": [], "confirm": True})
st = settled()
check("the teams can be taken away again", r.get("ok") and st["team_setup"]["status"] == "ready", (r, st["team_setup"]))
left = [str(p) for d in ("/var/www/html", "/etc/nginx/sites-available", "/srv/ripple/shares/teams") for p in pathlib.Path(d).glob("*") if p.name.startswith(("blue", "kakapo"))]
check("without leaving anything behind", not left and not sh("mariadb", "-N", "-e", "SHOW DATABASES LIKE 'team\\_%'") and not sh("bash", "-c", "getent passwd | grep ^team-"), left)
check("and the original website is back", not changed or "in your water?" in str(page("aquaflow-water.rpl")))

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

# --- settings that belong to the server
def signs_up(name):
    """Whether a participant can make an account on why.rpl."""
    c = http.client.HTTPConnection("127.0.0.1", timeout=20)
    c.request("POST", "/api/register", json.dumps({"platform": "why", "username": name, "display_name": name, "password": "Sign-up-1"}), {"Host": "why.rpl", "Content-Type": "application/json"})
    return c.getresponse().status in (200, 201)


check("participants can make social media accounts", signs_up("early_bird"))
r = panel("settings", {"config": {"social_signup": False}})
check("until the facilitator turns it off", r.get("ok") and not signs_up("late_bird"), r)
sh("/usr/local/sbin/ripple-social-reset")
check("and a reset keeps it off", not signs_up("later_bird"))
panel("settings", {"config": {"social_signup": True}})
check("it can be turned on again", signs_up("last_bird"))
real, steady = time.time(), time.monotonic()
for c in jar:
    c.expires = None  # a facilitator's own device keeps its time, but this test shares the server's clock
r = panel("server/clock", {"time": real + 86400 * 3})
check("the clock can be set three days ahead, without signing the facilitator out", r.get("ok") and panel("status").get("server_time", 0) - real > 86400 * 2, r)
r = panel("server/clock", {"time": real + time.monotonic() - steady})
check("and back", r.get("ok") and abs(time.time() - real) < 3600, r)

# --- the first-start wizard, last because it changes the password
check("the wizard waits on a new server", panel("status")["config"]["setup_done"] is False)
options = panel("setup/options")
check("the wizard offers every exercise's sector", options["sectors"] == sorted({p["sector"] for p in PACKS.values()}), options["sectors"])
check("the wizard offers every exercise's incident type", options["incident_types"] == sorted({p["incident_type"] for p in PACKS.values()}), options["incident_types"])
check("the wizard offers time zones and file shares", "Pacific/Auckland" in options["time_zones"] and options["shares"], options["shares"])
NEW_PW, SHARE_PW = "chosen-in-the-wizard", "Shared-files-1"
r = panel("setup/finish", {"username": "tester", "password": NEW_PW, "wifi_name": "Test Wi-Fi", "wifi_password": "test-wifi-1", "platform_name": "Test exercise", "sector": "Water", "incident_type": "Third-party breach",
                           "time_zone": "Pacific/Auckland", "share_password": SHARE_PW})
check("the wizard finishes", r.get("ok"), r)
check("the wizard chooses the exercise that fits", panel("status")["exercise"]["id"] == "third-party-breach--water", panel("status")["exercise"]["id"])
check("the first login comes off the server's screen", not os.path.exists("/etc/issue.d/ripple-setup.issue"))
check("the time zone changes", os.readlink("/etc/localtime").endswith("/Pacific/Auckland"), os.readlink("/etc/localtime"))


# --- another sector
its_databases = lambda: {d for d in sh("mariadb", "-N", "-e", "SHOW DATABASES LIKE 'wp\\_%'").split()}
databases = lambda pack: {"wp_" + re.sub(r"[.-]", "_", h) for h in uses(pack)} if WORDPRESS else set()
settled()
panel("clock", {"action": "start"})
panel("clock", {"action": "end"})
energy = {"platform_name": "Test exercise", "sector": "Energy", "incident_type": "Ransomware"}
r = panel("setup/finish", energy)
check("changing the sector after an exercise has run warns first", not r.get("ok") and "can't be undone" in r.get("confirm", "") and panel("status")["exercise"]["sector"] == "Water", r)
r = panel("setup/finish", dict(energy, confirm=True))
st = settled()
pack = PACKS[st["exercise"]["id"]]
check("then the last sector's websites are deleted and the new one's are made", r.get("ok") and pack["sector"] == "Energy" and st["team_setup"]["status"] == "ready"
      and its_sites(st) == (uses(pack) if WORDPRESS else set()) and its_databases() == databases(pack), (r, st["team_setup"], its_sites(st), its_databases()))
if WORDPRESS:
    check("the last sector's website can't be opened", "in your water?" not in str(page("aquaflow-water.rpl")))
    check("the leak site waits until an inject turns it on", "locksmiths.rpl" in its_sites(st) and "We open things" not in str(page("locksmiths.rpl")))
    named = sh("mariadb", "-N", "-e", "SELECT username FROM why_db.users WHERE username LIKE 'aquaflow%' OR username LIKE 'northgrid%'").split()
    check("and its organisation's social media account is replaced", named == ["northgrid_energy"], named)
check("social media, news and CyberChef stay", all(page(f"{a}.rpl")[0] == 200 for a in ("why", "fakebook", "linkup", "things", "cyberchef")))


def share_opens(password):
    return subprocess.run(["smbclient", "//127.0.0.1/injects", "-U", f"participant%{password}", "-c", "ls"],
                          capture_output=True, text=True).returncode == 0


if subprocess.run(["which", "smbclient"], capture_output=True).returncode == 0:
    check("participants open the shares with the new password", share_opens(SHARE_PW))
    check("and not the published one", not share_opens("Exercise1!"))
else:
    print("SKIP the file share password: smbclient isn't installed")
check("the old panel password stops working", panel("login", {"username": "ripple", "password": PANEL_PW}).get("code") == 403)
check("the new one works", panel("login", {"username": "Tester", "password": NEW_PW}).get("ok") and panel("status").get("default_login") is False)
now_recorded = open("/root/ripple/credentials.txt").read()
check("the list of passwords is up to date", SHARE_PW in now_recorded and "Exercise1!" not in now_recorded
      and f"password {PANEL_PW}" not in now_recorded and NEW_PW not in now_recorded)
shown = {x["label"]: x["text"] for x in panel("logins")["logins"]}
check("facilitators can see the logins", {"SlideSynq presenter", "File shares", "CTF"} <= set(shown), list(shown))
check("but not the server's own", not any("dbpass" in t for t in shown.values()) and "Server sign-in" not in shown, list(shown))
check("visitors can't", page("ripple.rpl", "/control/api/logins")[0] == 401)
check("the panel opens by the server's address", b"RIPPLE Control" in page("127.0.0.1", "/control/")[1])

# --- the network address, last of all. It's fixed at what it is now, so this server stays reachable
def network(until):
    """The panel's view of the address, once it shows the change."""
    for _ in range(45):
        n = panel("status").get("network", {})
        if until(n):
            break
        time.sleep(1)
    return n


netplan = lambda: {p.name: p.read_text() for p in pathlib.Path("/etc/netplan").iterdir()}
net, files = network(lambda n: n), netplan()
if net.get("address") and not net["fixed"]:
    r = panel("server/network", {"action": "fix", "address": net["address"]})
    now = network(lambda n: n.get("fixed"))
    check("the address can be fixed", r.get("ok") and now.get("fixed") and now["address"] == net["address"] and now["trial_ends"], (r, now))
    check("the way back is waiting", sh("systemctl", "is-active", "ripple-net-undo.timer") == "active")
    check("names still work", looks_up("why.rpl") and page("why.rpl")[0] == 200)
    r = panel("server/network", {"action": "undo"})
    now = network(lambda n: n.get("address") and not n["trial_ends"])
    check("and it goes back", r.get("ok") and not now["fixed"] and now["address"] == net["address"] and netplan() == files, (r, now, sorted(netplan())))
else:
    print("SKIP the network address:", net)

print(f"\n{tally['PASS']} passed, {tally['FAIL']} failed")
sys.exit(bool(tally["FAIL"]))
