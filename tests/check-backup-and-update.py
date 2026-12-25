#!/usr/bin/env python3
"""Backs up an installed RIPPLE server, spoils it, restores it, then updates it: once properly, once with an update that
fails, and once with the power cut half way. Everything goes through the control panel, as a facilitator would do it.

    sudo python3 tests/check-backup-and-update.py --wipe

Only for a new test server, installed from this copy of the repository with platform-build/provision/install.sh.
"""
import http.cookiejar, imaplib, json, os, pathlib, re, shutil, smtplib, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from email.message import EmailMessage

if "--wipe" not in sys.argv or os.geteuid() != 0:
    sys.exit(__doc__)
P = pathlib.Path
REPO = P(__file__).resolve().parent.parent
WORK = P(tempfile.mkdtemp(dir="/var/tmp"))
direct = urllib.request.ProxyHandler({})
tally = {"PASS": 0, "FAIL": 0}
login = ["ripple", "ripple"]
web = None


def check(name, good, detail=""):
    word = "PASS" if good else "FAIL"
    tally[word] += 1
    print(word, name, "" if good else f"-> {detail}", flush=True)


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw).stdout.strip()


def ask(path, body=None, raw=None):
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1/control/api/" + path, data, {"Host": "ripple.rpl", "X-Ripple": "1", "Content-Type": "application/octet-stream"})
    try:
        return json.load((web or urllib.request.build_opener(direct)).open(req, timeout=300))
    except urllib.error.HTTPError as e:
        try:
            return dict(json.load(e), code=e.code)
        except ValueError:
            return {"ok": False, "code": e.code}
    except OSError as e:
        return {"ok": False, "code": 0, "error": str(e)}


def sign_in():
    global web
    web = urllib.request.build_opener(direct, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    return ask("login", {"username": login[0], "password": login[1]}).get("ok")


def wait(minutes=15):
    """Until the job is over, then signs in again. Returns how it ended."""
    end = time.time() + minutes * 60
    steps = []
    time.sleep(1)
    while time.time() < end:
        s = ask("session")
        if "authed" in s and not s["care"]:
            break
        now = (s.get("care") or {}).get("step") or "(the panel is off)"
        if now not in steps:
            steps.append(now)
        time.sleep(1)
    print("    steps:", " > ".join(steps))
    if not s.get("authed"):
        check("signing in again", sign_in(), login)
    return ask("status")["care"]


def page(host, path="/"):
    try:
        with urllib.request.build_opener(direct).open(urllib.request.Request("http://127.0.0.1" + path, headers={"Host": host}), timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def settled():
    for _ in range(300):
        s = ask("status")
        if s["team_setup"]["status"] != "working":
            return s
        time.sleep(1)
    return s


def inbox(user, password):
    try:
        m = imaplib.IMAP4("127.0.0.1")
        m.login(user, password)
        m.select("INBOX")
        out = [m.fetch(i, "(BODY[HEADER.FIELDS (SUBJECT)])")[1][0][1].decode() for i in m.search(None, "ALL")[1][0].split()]
        m.logout()
        return out
    except imaplib.IMAP4.error as e:
        return [f"can't sign in: {e}"]


def social_login(user, password):
    req = urllib.request.Request("http://127.0.0.1/api/login", json.dumps({"platform": "why", "username": user, "password": password}).encode(), {"Host": "why.rpl", "Content-Type": "application/json"})
    try:
        return urllib.request.build_opener(direct).open(req).status == 200
    except urllib.error.HTTPError:
        return False


def panel_opens(user, password):
    req = urllib.request.Request("http://127.0.0.1/control/api/login", json.dumps({"username": user, "password": password}).encode(), {"Host": "ripple.rpl", "X-Ripple": "1"})
    try:
        return urllib.request.build_opener(direct).open(req).status == 200
    except urllib.error.HTTPError:
        return False


def share_opens(share, user, password):
    r = subprocess.run(["smbclient", f"//127.0.0.1/{share}", "-U", f"{user}%{password}", "-c", "ls"], capture_output=True, text=True)
    return r.returncode == 0 and "note.txt" in r.stdout


CTF = P("/opt/ripple/ctfd/compose.yaml").exists()
wp = lambda host, *a: sh("runuser", "-u", "www-data", "--", "wp", f"--path=/var/www/html/{host}", *a, cwd="/")
ctf_sql = lambda q: sh("docker", "compose", "-f", "/opt/ripple/ctfd/compose.yaml", "--env-file", "/opt/ripple/ctfd/.env", "exec", "-T", "db", "sh", "-c",
                       'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -uroot -N ctfd -e "$1"', "sh", q)

# --- set up something worth keeping
check("panel sign-in", sign_in())
check("visitors can't see backups", urllib.request.build_opener(direct) and page("ripple.rpl", "/control/api/care")[0] == 401)
check("a team can't reach them", page("team.rpl", "/api/care")[0] == 200 and "backups" not in page("team.rpl", "/api/care")[1])
version = ask("care")["version"]
login[1] = "backup-test-1"
check("the login is changed", ask("password", {"current": "ripple", "username": "ripple", "new": login[1]}).get("ok"))
ask("exercise/select", {"id": "water-ot-dosing"})
settled()
ask("teams", {"teams": [{"name": "Blue"}, {"name": "Red"}]})
st = settled()
check("two teams are ready", st["team_setup"]["status"] == "ready", st["team_setup"])
ask("settings", {"config": {"wifi_name": "Kept Wi-Fi", "platform_name": "Kept"}, "server": {"time_zone": "Pacific/Auckland", "share_password": "Kept-share-1"}})
helper = ask("people", {"do": "add", "name": "Kept Helper", "role": "co"})["login"]
made = ask("builder/create", {"title": "Kept exercise", "start": "copy", "from": "water-ot-dosing"})["id"]
blue = next(t for t in st["teams"] if t["id"] == "blue")
box = next(p for p in ask("status")["participants"] if p["team"] == "blue")
msg = EmailMessage()
msg["From"], msg["To"], msg["Subject"] = "a@ripple.rpl", box["email"], "Kept message"
msg.set_content("Test")
smtplib.SMTP("127.0.0.1").send_message(msg)
SITE = "blue.aquaflow-water.rpl"
wp(SITE, "option", "update", "blogname", "Kept water company")
P("/srv/ripple/shares/injects/note.txt").write_text("kept")
P("/srv/ripple/shares/teams/blue/files/note.txt").write_text("kept")
sh("mariadb", "-e", "INSERT INTO why_db.posts(user_id, content, created_at) SELECT id, 'KEPT POST', 1 FROM why_db.users WHERE username = 'aquaflow_water_blue'")
own = P("/var/www/html/made-by-hand.rpl")   # a site a facilitator added
own.mkdir(exist_ok=True)
(own / "index.html").write_text("made by hand")
P("/etc/nginx/sites-available/made-by-hand.rpl").write_text("server {\n    include snippets/ripple-listen.conf;\n    server_name made-by-hand.rpl;\n    root /var/www/html/made-by-hand.rpl;\n}\n")
link = P("/etc/nginx/sites-enabled/made-by-hand.rpl")
link.is_symlink() or link.symlink_to("/etc/nginx/sites-available/made-by-hand.rpl")
sh("systemctl", "reload", "nginx")
if CTF:
    ctf_sql("INSERT INTO pages(title, route, content, draft, hidden, auth_required) VALUES ('Kept', 'kept', 'KEPT CTF PAGE', 0, 0, 0)")
time.sleep(3)


def everything(when):
    s = settled()
    creds = P("/root/ripple/credentials.txt").read_text()
    admin = re.search(r"^Social why: .*administrator: admin / (\S+)", creds, re.M)
    good = {
        "settings": s["config"]["wifi_name"] == "Kept Wi-Fi" and s["config"]["platform_name"] == "Kept",
        "co-facilitator's login": panel_opens(helper["username"], helper["password"]),
        "time zone": os.readlink("/etc/localtime").endswith("Pacific/Auckland"),
        "exercise": (s["exercise"] or {}).get("id") == "water-ot-dosing" and made in [e["id"] for e in s["exercises"]],
        "teams": [t["id"] for t in s["teams"]] == ["blue", "red"] and s["team_setup"]["status"] == "ready",
        "email": any("Kept message" in x for x in inbox(box["email"], box["password"])),
        "website": page(SITE)[0] == 200 and "Kept water company" in page(SITE)[1],
        "website's other pages": page(SITE, "/contact/")[0] == 200 and page(SITE, "/wp-login.php")[0] == 200,
        "team's social account": social_login("aquaflow_water_blue", blue["password"]),
        "social post": "KEPT POST" in sh("mariadb", "-N", "-e", "SELECT content FROM why_db.posts"),
        "social administrator": bool(admin) and social_login("admin", admin[1]),
        "shared files": share_opens("injects", "participant", "Kept-share-1") and share_opens("blue", blue["username"], blue["password"]),
        "site made by hand": page("made-by-hand.rpl") == (200, "made by hand"),
        "slides": page("ripple.rpl", "/audience")[0] == 200 and "ex_water-ot-dosing" in page("ripple.rpl", "/api/state")[1],
        "webmail": page("mail.rpl")[0] == 200,
        "news": page("things.rpl", "/api/articles")[0] == 200,
        "list of passwords": len(re.findall(r"^Social why: ", creds, re.M)) == 1 and "Kept-share-1" in creds,
    }
    if CTF:
        for _ in range(60):
            code, text = page("ctf.rpl", "/kept")
            if code not in (0, 502, 503):
                break
            time.sleep(3)
        good["CTF"] = "KEPT CTF PAGE" in text
    check(when, all(good.values()), [k for k, v in good.items() if not v])


everything("everything is there to begin with")

# --- a backup
check("a backup starts", ask("care", {"do": "backup"}).get("ok"))
end = wait()
check("and finishes", end["state"] == "done" and end["file"], end)
backup = end["file"]
care = ask("care")
check("it's listed, with its exercise", [b["name"] for b in care["backups"]] == [backup] and care["backups"][0]["exercise"] and not care["backups"][0]["problem"], care)
data = web.open(urllib.request.Request(f"http://127.0.0.1/control/api/care/download?file={backup}", headers={"Host": "ripple.rpl"})).read()
check("it downloads whole", data == P(f"/var/lib/ripple/backups/{backup}").read_bytes() and len(data) > 100_000, len(data))
check("only this server's root can read it", oct(P(f"/var/lib/ripple/backups/{backup}").stat().st_mode)[-3:] == "600")
check("a visitor can't download it", page("ripple.rpl", f"/control/api/care/download?file={backup}")[0] == 401)
for bad in ("../../../../etc/shadow", "/etc/shadow", "../control-panel/config.json"):
    check(f"nor can anyone download {bad}", ask("care/download?file=" + urllib.parse.quote(bad)).get("code") == 400)
check("WordPress itself isn't in it", "wp-admin" not in sh("tar", "-tzf", f"/var/lib/ripple/backups/{backup}"))

# --- a USB stick (a file that behaves like one)
stick = WORK / "stick.img"
with open(stick, "wb") as f:
    f.truncate(200_000_000)
sh("modprobe", "vfat") if shutil.which("modprobe") else None
fat = "vfat" in P("/proc/filesystems").read_text()
sh(*(("mkfs.vfat", "-n") if fat else ("mkfs.ext4", "-qL")), "MYSTICK", stick)
loop = sh("losetup", "--show", "-f", stick)
if loop:
    env = dict(os.environ, RIPPLE_CARE_TEST_DISKS=loop)
    r = subprocess.run(["ripple-care", "copy", backup, loop], env=env, capture_output=True, text=True)
    seen = json.loads(sh("ripple-care", "usb", env=env) or "[]")
    check("a backup copies to a USB stick, and is found there", r.returncode == 0 and seen and seen[0]["name"] == "MYSTICK" and [i["name"] for i in seen[0]["items"]] == [backup], (r.stderr[-300:], seen))
    check("the stick is let go of afterwards", loop not in sh("mount"))
    check("a disk that isn't a USB stick is never touched", loop not in sh("ripple-care", "usb") and subprocess.run(["ripple-care", "copy", backup, loop], capture_output=True).returncode == 1)
    sh("losetup", "-d", loop)
else:
    print("SKIP the USB stick: this machine has no loop devices")

# --- files that can't be used
upload = lambda name, raw: ask("care/upload?name=" + urllib.parse.quote(name), raw=raw)
check("a damaged backup is refused", upload("broken.ripple-backup", b"x" * 5000).get("problem", "").startswith("This isn't a RIPPLE backup"))
check("so is another kind of file", not upload("holiday.jpg", b"x" * 5000).get("ok"))
half = upload("half.ripple-backup", data[: len(data) // 2])
check("a backup that's cut short is accepted, because its start is fine", half.get("ok") and not half["problem"], half)
ask("care", {"do": "restore", "file": half["file"]})
end = wait()
check("but restoring it stops before anything changes", end["state"] == "failed" and "damaged" in end["message"], end)
everything("nothing changed")
for f in (half["file"],):
    ask("care", {"do": "delete", "file": f})
visitor = {subprocess.run(["curl", "-s", "--noproxy", "*", "-o", "/dev/null", "-w", "%{http_code}", "-H", "Host: ripple.rpl", "-H", "X-Ripple: 1", "--data-binary", "@-",
                           "http://127.0.0.1/control/api/care/upload?name=a.ripple-backup"], input=b"x" * 3_000_000, capture_output=True).stdout.decode()
           for _ in range(20)}  # the answer used to get lost most of the time
check("a visitor can't upload anything", visitor == {"401"}, visitor)

# --- spoil the server. New passwords for its databases as well, as another server would have
sh("mariadb", "-e", "DELETE FROM why_db.posts; DROP DATABASE linkup_db")
ask("teams", {"teams": [], "confirm": True})
settled()
ask("exercise/select", {"id": "ransomware--energy", "confirm": True})
settled()
ask("builder/delete", {"id": made})
ask("people", {"do": "delete", "id": ask("status")["people"][0]["id"]})
ask("settings", {"config": {"wifi_name": "Other", "platform_name": "Other"}, "server": {"time_zone": "UTC", "share_password": "Other-share-1"}})
ask("password", {"current": login[1], "username": "ripple", "new": "something-else-1"})
shutil.rmtree(own)
link.unlink()
shutil.rmtree("/var/mail/vhosts/blue.ripple.rpl", ignore_errors=True)
env_file = P("/etc/ripple/social.env")
env_file.write_text(re.sub(r"PASS=.*", "PASS=0123456789abcdef", env_file.read_text()))
if CTF:
    ctf_sql("DELETE FROM pages WHERE route = 'kept'")
P(f"/var/lib/ripple/backups/{backup}").unlink()

r = upload("from my laptop.ripple-backup", data)
check("the downloaded backup uploads again", r.get("ok") and not r["problem"], r)
login_then, login[1] = login[1], "something-else-1"
check("a restore starts", ask("care", {"do": "restore", "file": r["file"]}).get("ok"))
login[1] = login_then   # the login goes back too
began = time.time()
end = wait()
print(f"    took {time.time() - began:.0f} seconds")
check("the restore finishes", end["state"] == "done", end)
everything("the restore brings everything back")
check("a backup of what was there is kept", [b["why"] for b in ask("care")["backups"]].count("restore") == 1, ask("care")["backups"])
check("the result is shown until someone has seen it", not end["seen"] and ask("care", {"do": "seen"}).get("ok") and ask("status")["care"]["seen"])

# --- updates, made from this copy of the repository
PROVISION = REPO / "platform-build/provision"
KEY = P("/usr/local/lib/ripple/update-key.pem")
signing_key = subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"], check=True, capture_output=True, text=True).stdout
settings = dict(x.split("=", 1) for x in P("/opt/ripple-installer/build.env").read_text().splitlines())


def make_update(number, change=lambda folder: None, key=signing_key):
    folder = WORK / "provision"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(PROVISION, folder)
    change(folder)
    name = f"2099.01.01-{number}"
    subprocess.run(["bash", "-c", 'set -a; source /opt/ripple-installer/build.env; RIPPLE_VERSION="$1"; UBUNTU_VERSION=26.04.1; RIPPLE_TLD=changed; RIPPLE_ENABLE_SOCIAL=0; bash "$2" "$3" /opt/ripple/cache "$4"',
                    "bash", name, REPO / "platform-build/images/lib/build-update.sh", folder, WORK], check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, RIPPLE_SIGNING_KEY=key))
    return name, (WORK / f"ripple-{name}.ripple-update").read_bytes()


def add_words(folder):
    f = folder / "files/control-panel/ui.html"
    f.write_text(f.read_text().replace("<title>", "<!-- NEWER --><title>", 1))
    pack = folder / "files/control-panel/exercises/water-ot-dosing/exercise.json"
    pack.write_text(pack.read_text().replace('"summary": "', '"summary": "NEWER. ', 1))


def install_update(raw, number):
    r = upload(f"ripple-{number}.ripple-update", raw)
    if not r.get("ok"):
        return r
    return ask("care", {"do": "update", "file": r["file"]})


KEY.unlink(missing_ok=True)   # as on a server from before updates were signed
number, raw = make_update(1, add_words)
r = upload("first.ripple-update", raw)
check("before its first signed version, a server says it can't check", r.get("ok") and not r["problem"] and r["checked"] is False, r)
ask("clock", {"action": "start"})
r = install_update(raw, number)
check("an update waits until the exercise is over", not r.get("ok") and "End the exercise" in r.get("error", ""), r)
ask("clock", {"action": "end"})
r = install_update(raw, number)
check("then it starts", r.get("ok"), r)
began = time.time()
end = wait()
print(f"    took {time.time() - began:.0f} seconds")
check("the update finishes", end["state"] == "done" and ask("care")["version"] == number, (end, ask("care")["version"]))
check("the new version is running", "NEWER" in page("ripple.rpl", "/control/")[1])
check("exercises that come with RIPPLE are the new ones", ask("status")["exercise"]["summary"].startswith("NEWER"), ask("status")["exercise"]["summary"])
everything("the update keeps everything, and this server's own choices")
check("the first signed version brings the key", KEY.exists() and "PUBLIC KEY" in KEY.read_text())
for what, key in (("isn't signed", ""), ("someone else signed", subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"], capture_output=True, text=True).stdout)):
    r = upload("other.ripple-update", make_update(4, add_words, key)[1])
    check(f"from then on, one that {what} is refused", "is genuine" in str(r.get("problem")), r)
make_update(4)
with tempfile.TemporaryDirectory() as d:   # a genuine one, with one script changed afterwards
    sh("tar", "-xzf", WORK / "ripple-2099.01.01-4.ripple-update", "-C", d)
    script = P(d, "ripple/provision/scripts/57-viruspartial.sh")
    script.write_text(script.read_text() + "\ntouch /root/changed-update-ran\n")
    first = ["ripple/" + n for n in ("SHA256SUMS", "SHA256SUMS.sig", "VERSION", "build.env", "provision/config/packages.list")]
    sh("tar", "-czf", WORK / "changed", "-C", d, *first, "ripple")
r = install_update((WORK / "changed").read_bytes(), 4)
end = wait()
check("a genuine one that was changed afterwards is refused, before anything on the server changes", end["state"] == "failed" and "changed" in end["message"]
      and ask("care")["version"] == number and not P("/root/changed-update-ran").exists() and not P("/opt/ripple-installer/new").exists(), (r, end))
ask("care", {"do": "seen"})
check("an older version is refused", "older version" in str(upload("old.ripple-update", make_update(0)[1])))
check("one that needs software this server doesn't have is refused", "new software" in str(
    upload("more.ripple-update", make_update(5, lambda f: (f / "config/packages.list").open("a").write("\ncowsay\n"))[1])))


def break_it(folder):
    f = folder / "scripts/55-social.sh"
    f.write_text(f.read_text() + "\nmariadb -e 'DROP DATABASE why_db'\nexit 1\n")


r = install_update(make_update(2, break_it)[1], "2099.01.01-2")
check("an update that doesn't work starts", r.get("ok"), r)
end = wait()
check("the server goes back by itself", end["state"] == "undone" and ask("care")["version"] == number, (end, ask("care")["version"]))
everything("with everything as it was")

# --- the power goes off half way through one
last, raw = make_update(3, add_words)
r = install_update(raw, last)
for _ in range(600):
    if "55-social" in sh("systemctl", "status", "ripple-care", "--no-pager"):
        break
    time.sleep(.2)
sh("systemctl", "kill", "--signal=KILL", "ripple-care")
time.sleep(2)
sh("systemctl", "stop", "ripple-control-panel")
check("it was stopped half way", r.get("ok") and P("/var/lib/ripple/care/journal.json").exists(), r)
sh("systemctl", "start", "ripple-care-resume")   # as the server does when it starts
end = wait()
check("the update finishes when the server starts again", end["state"] == "done" and ask("care")["version"] == last, (end, ask("care")["version"]))
everything("and everything is still there")
check("only the last two automatic backups are kept", len([b for b in ask("care")["backups"] if b["why"] in ("update", "restore")]) == 2, ask("care")["backups"])
check("nothing is left lying around", not any(P(p).exists() for p in ("/opt/ripple-installer/new", "/opt/ripple-installer/previous", "/var/lib/ripple/care/stage", "/var/lib/ripple/care/journal.json"))
      and not list(P("/var/lib/ripple/backups").glob(".work*")), sh("ls", "-a", "/opt/ripple-installer", "/var/lib/ripple/care", "/var/lib/ripple/backups"))

shutil.rmtree(WORK)
print(f"\n{tally['PASS']} passed, {tally['FAIL']} failed")
sys.exit(tally["FAIL"] > 0)
