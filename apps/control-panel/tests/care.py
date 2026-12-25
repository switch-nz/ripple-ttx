#!/usr/bin/env python3
"""Backups and updates on the Settings tab, in a real browser. A stand-in for ripple-care does the work, so nothing on this
computer changes. tests/check-backup-and-update.py tries the real one on a server.

    python3 apps/control-panel/tests/care.py

Needs Playwright and Chrome.
"""
import json, os, pathlib, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp())
SHOTS = pathlib.Path(tempfile.gettempdir())
PORT = 8197
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


# Stand-ins for ripple-care, systemctl and systemd-run. A job takes two seconds, and "power" stops the panel as a restore does
CARE = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, time
data = pathlib.Path(os.environ["CARE_DATA"]); store = data / "backups"; status = data / "care/status.json"
do, args = sys.argv[1], sys.argv[2:]
about = lambda p: {"name": p.name, "kind": "backup" if p.suffix == ".ripple-backup" else "update", "version": "2026.12.24-30", "checked": b"signed" in p.read_bytes(), "size": p.stat().st_size,
                   "problem": "This isn't a RIPPLE backup, or it's damaged." if b"broken" in p.read_bytes() else "", **({"made": 1798000000, "why": "manual", "exercise": "Troubled Waters", "platform": "RIPPLE", "domain": "ripple.rpl"} if p.suffix == ".ripple-backup" else {})}
if do == "info":
    print(json.dumps({"version": "2026.12.24-29", "free": 9e9, "backups": [about(p) for p in sorted(store.glob("*.ripple-backup"))]}))
elif do == "check":
    print(json.dumps(dict(about(pathlib.Path(args[0])) if not args[0].startswith("usb:") else {"kind": "backup", "problem": "", "version": "2026.12.24-30"}, )))
elif do == "usb":
    print(json.dumps([{"device": "/dev/sdb1", "name": "MY STICK", "size": 16e9, "free": 9e9, "writable": True, "items": [
        {"name": "old.ripple-backup", "kind": "backup", "made": 1797000000, "why": "manual", "exercise": "", "platform": "Harbour", "version": "2026.12.24-20", "problem": "", "size": 5e6, "file": "usb:/dev/sdb1:old.ripple-backup"}]}]))
else:
    d = {"job": do, "state": "working", "step": "Making a backup of how it is now", "started": time.time(), "ended": 0, "message": ""}
    status.write_text(json.dumps(d)); time.sleep(4)
    if do == "backup":
        (store / "ripple-new.ripple-backup").write_bytes(b"new"); d["file"] = "ripple-new.ripple-backup"
    d.update(state="undone" if do == "update" else "done", ended=time.time(), step="", message={"backup": "The backup is ready.", "update": "The update didn't work, so the server is back to how it was before."}.get(do, "Everything is back to how it was."))
    status.write_text(json.dumps(d)); (data / "busy").unlink()
    (data / "did").open("a").write(" ".join([do, *args]) + "\n")
'''
bin_, data = TMP / "bin", TMP / "data"
for d in (bin_, data / "backups", data / "care", data / "updates"):
    d.mkdir(parents=True)
(bin_ / "ripple-care").write_text(CARE)
(bin_ / "systemctl").write_text('#!/bin/sh\ncase "$1" in is-active) [ -f "$CARE_DATA/busy" ] && echo active || echo inactive ;; esac\n')
(bin_ / "systemd-run").write_text('#!/bin/sh\nwhile [ "${1#--}" != "$1" ]; do shift; done\ntouch "$CARE_DATA/busy"\n"$@" >/dev/null 2>&1 &\n')
for f in bin_.iterdir():
    f.chmod(0o755)
app = TMP / "panel"
shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
care = app / "care.py"
care.write_text(care.read_text().replace('DATA = Path("/var/lib/ripple")', f'DATA = Path("{data}")'))
(app / "config.json").write_text(json.dumps({"care_command": "ripple-care", "after_account_change": [], "services": [], "vhosts_root": "", "accounts_list_file": f"{TMP}/people",
                                             "postfix_virtual_file": "", "nginx_test_cmd": "true", "nginx_reload_cmd": "true"}))
env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", CARE_DATA=str(data))
command = [sys.executable, str(app / "ripple_panel.py")]
subprocess.run(command + ["--set-password-stdin"], input="ripple-care-1", text=True, check=True, env=env)
start = lambda: subprocess.Popen(command + ["--host", "127.0.0.1", "--port", str(PORT)], stdout=subprocess.DEVNULL, env=env)


def up():
    for _ in range(200):
        try:
            return socket.create_connection(("127.0.0.1", PORT), 1).close()
        except OSError:
            time.sleep(.1)


def upload_signed_out(path):
    """Sends a file as nginx does: still sending when the answer comes, which it has to be able to read."""
    with socket.create_connection(("127.0.0.1", PORT), 20) as s:
        s.sendall(f"POST {path} HTTP/1.1\r\nHost: ripple.rpl\r\nX-Ripple: 1\r\nContent-Length: 3000000\r\n\r\n".encode())
        try:
            for _ in range(30):
                s.sendall(b"x" * 100_000)
                time.sleep(.02)
            return s.recv(100).split(b"\r\n")[0].decode()
        except OSError as e:
            return repr(e)


panel = start()
try:
    up()
    for path in ("/api/care/upload?name=a.ripple-backup", "/api/builder/upload", "/api/builder/import"):
        answer = upload_signed_out(path)
        check(f"a file sent to {path.split('?')[0]} while signed out gets a clear no", " 401 " in answer, answer)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"))
        page, errors = browser.new_page(viewport={"width": 1200, "height": 1000}), []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())

        def sign_in():
            page.wait_for_selector("#careCover", state="detached")  # it goes when the page loads itself again
            page.wait_for_selector("#loginUser", state="visible")
            page.fill("#loginUser", "ripple")
            page.fill("#loginPw", "ripple-care-1")
            page.click("#loginBtn")
            page.wait_for_selector("#view .card")

        page.goto(f"http://127.0.0.1:{PORT}/")
        sign_in()
        page.click('[data-tab="settings"]')
        page.wait_for_selector("text=no backups on this server yet")
        check("the card says which version this is", "2026.12.24-29" in page.inner_text("#careCard"))

        # --- a backup, while the panel stays in use
        page.click('[data-act="ca-backup"]')
        page.wait_for_selector("#careNote >> text=You can carry on")
        check("the buttons wait while a backup is made", page.is_disabled('[data-act="ca-file"] >> nth=0'))
        page.wait_for_selector("#careNote >> text=The backup is ready")
        page.wait_for_selector("#careCard li")
        check("the new backup is in the list", page.locator("#careCard li").count() == 1)
        with page.expect_download() as got:
            page.click("#careNote >> text=Download it")
        check("it downloads", pathlib.Path(got.value.path()).read_bytes() == b"new" and got.value.suggested_filename == "ripple-new.ripple-backup")
        page.click('[data-act="ca-seen"]')
        page.wait_for_selector("#careNote .alert", state="detached")
        page.screenshot(path=SHOTS / "care-settings.png", full_page=True)

        # --- files that can't be used
        def choose(kind, name, body):
            with page.expect_file_chooser() as fc:
                page.click(f'[data-act="ca-file"][data-kind="{kind}"]')
            fc.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": body})

        choose(".ripple-backup", "photo.jpg", b"x")
        page.wait_for_selector(".toast >> text=Choose a file that ends in .ripple-backup")
        choose(".ripple-backup", "bad.ripple-backup", b"broken")
        page.wait_for_selector(".modal >> text=This isn't a RIPPLE backup")
        page.click('.modal [data-act="close"]')

        # --- a restore: the panel goes away and comes back, and the page follows
        choose(".ripple-backup", "Tuesday's <b>.ripple-backup", b"good")
        page.wait_for_selector(".modal >> text=Restore this backup?")
        check("it says what's in the backup, and that the logins change", all(w in page.inner_text(".modal") for w in ("Troubled Waters", "The logins go back too")))
        page.screenshot(path=SHOTS / "care-restore.png")
        page.click('[data-act="ca-go"]')
        page.wait_for_selector("#careCover >> text=Making a backup of how it is now")
        page.screenshot(path=SHOTS / "care-cover.png")
        other = browser.new_page()
        other.goto(f"http://127.0.0.1:{PORT}/")
        other.wait_for_selector("#careCover >> text=Restoring a backup")
        check("someone who opens the page meanwhile sees what's happening", not other.is_visible("#loginUser"))
        panel.terminate()
        panel.wait()
        page.wait_for_selector("#careCover >> text=The control panel is off while this happens")
        time.sleep(2)
        panel = start()
        up()
        sign_in()
        page.wait_for_selector("#careNote >> text=Everything is back to how it was")
        check("after signing in again, it says how it went", True)
        did = (data / "did").read_text().splitlines()
        check("the right backup was restored", did[-1].startswith("restore ") and "Tuesday_s _b_.ripple-backup" in did[-1], did)
        page.click('[data-act="ca-seen"]')

        # --- an update that didn't work
        choose(".ripple-update", "ripple-2026.12.24-30.ripple-update", b"new version")
        page.wait_for_selector(".modal >> text=Update to RIPPLE 2026.12.24-30?")
        check("a server without the key says it can't check an update", "can't check who made this update" in page.inner_text(".modal"))
        page.click('.modal [data-act="close"]')
        choose(".ripple-update", "ripple-2026.12.24-30.ripple-update", b"new version, signed")
        page.wait_for_selector(".modal >> text=Update to RIPPLE 2026.12.24-30?")
        check("one with it says it will", "checks that the whole update is genuine" in page.inner_text(".modal"))
        page.click('[data-act="ca-go"]')
        page.wait_for_selector("#careCover")
        page.wait_for_selector("#careNote >> text=Nothing was lost, but it didn't work", timeout=20000)
        check("an update that went back says so", "back to how it was" in page.inner_text("#careNote"))
        page.click('[data-act="ca-seen"]')
        page.wait_for_selector("#careNote .alert", state="detached")

        # --- USB sticks
        page.click('[data-act="ca-stick"][data-file="ripple-new.ripple-backup"]')
        page.wait_for_selector(".modal >> text=MY STICK")
        page.click('[data-act="ca-copy"]')
        page.wait_for_selector("#careNote >> text=Copying a backup")
        page.wait_for_selector("#careNote >> text=Copying a backup", state="detached")
        check("a backup is copied to the stick", (data / "did").read_text().splitlines()[-1] == "copy ripple-new.ripple-backup /dev/sdb1")
        page.click('[data-act="ca-stick"]:not([data-file]) >> nth=0')
        page.click('.modal [data-act="ca-ask"]')
        check("one on the stick can be restored", "Restore this backup?" in page.inner_text(".modal"))
        page.click('.modal [data-act="close"]')

        # --- what the page can't do, asked for anyway
        def ask(body, path="care"):
            return page.evaluate("""async ([p, b]) => (await fetch('api/' + p, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)})).json()""", [path, body])
        before = (data / "did").read_text()
        for bad in ({"do": "restore", "file": "../../etc/passwd"}, {"do": "restore", "file": "usb:/etc:x"}, {"do": "copy", "file": "ripple-new.ripple-backup", "device": "/dev/../etc"},
                    {"do": "update", "file": "ripple-new.ripple-backup"}, {"do": "delete", "file": "../panel/config.json"}, {"do": "info; rm"}):
            check(f"refused: {bad}", ask(bad).get("ok") is False)
        check("and nothing was run", (data / "did").read_text() == before)
        ask({"id": "water-ot-dosing"}, "exercise/select")
        for _ in range(50):
            if ask({"action": "start"}, "clock").get("ok"):
                break
            time.sleep(.2)
        check("nothing starts while an exercise is running", "exercise first" in ask({"do": "backup"}).get("error", ""), ask({"do": "backup"}))
        ask({"action": "end"}, "clock")

        phone = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        phone.context.add_cookies(page.context.cookies())
        phone.goto(f"http://127.0.0.1:{PORT}/")
        phone.click('[data-tab="settings"]')
        phone.wait_for_selector("#careCard li")
        phone.locator("#careCard").screenshot(path=SHOTS / "care-phone.png")
        check("it fits a phone", phone.evaluate("document.documentElement.scrollWidth") <= 390, phone.evaluate("document.documentElement.scrollWidth"))
        check("no errors in the page", not errors, errors)
        browser.close()
finally:
    panel.terminate()
    shutil.rmtree(TMP, ignore_errors=True)
print("\nAll good" if not failed else f"\n{failed} failed")
sys.exit(failed > 0)
