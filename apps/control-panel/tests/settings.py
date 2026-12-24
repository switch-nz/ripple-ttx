#!/usr/bin/env python3
"""The Settings tab in a real browser, against a rehearsal (dry-run) panel.

    python3 apps/control-panel/tests/settings.py

Needs Playwright and Chrome. Changes nothing on this computer.
"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp())
SHOTS = pathlib.Path(tempfile.gettempdir())
PORT = 8196
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


app = TMP / "panel"
shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
(TMP / "why").mkdir()
(app / "config.json").write_text(json.dumps({"setup_command": "ripple-setup-apply", "websites": [f"why | http://why.rpl | {TMP}/why"]}))
command = [sys.executable, str(app / "ripple_panel.py")]
subprocess.run(command + ["--set-password-stdin"], input="ripple", text=True, check=True)
config = lambda: json.loads((app / "config.json").read_text())
panel = subprocess.Popen(command + ["--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], stdout=subprocess.DEVNULL)
try:
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            break
        except OSError:
            time.sleep(.1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        page, errors, asked = browser.new_page(viewport={"width": 1200, "height": 1000}), [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (asked.append(d.message), d.accept()))

        def sign_in(user, password):
            page.goto(f"http://127.0.0.1:{PORT}/")
            page.fill("#loginUser", user)
            page.fill("#loginPw", password)
            page.click("#loginBtn")

        def said(text):
            page.locator(".toast", has_text=text).last.wait_for(timeout=5000)

        def post(path, body):
            return page.evaluate("""async ([p, b]) => (await fetch('api/' + p, {method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)})).json()""", [path, body])

        sign_in("admin", "ripple")
        said("Wrong username or password")
        sign_in(" Ripple ", "ripple")
        page.wait_for_selector("#view .card")  # the panel's first answer has arrived
        check("every new server opens with ripple / ripple, and asks for a new login", page.is_visible("#defaultLogin .alert"))
        check("the clock notice stays away when the clock is right", not page.is_visible("#clockWrong .alert"))

        # --- the everyday settings
        page.click('[data-tab="settings"]')
        page.wait_for_selector('[data-srv="share_password"]')
        page.screenshot(path=SHOTS / "settings.png", full_page=True)
        check("the technical settings are out of the way", not page.is_visible('[data-section="set-mail"]'))
        page.fill('[data-cfg="wifi_name"]', "Harbour & Room")
        page.fill('[data-cfg="wifi_password"]', "short")
        page.locator('[data-act="settings-save"]').first.click()
        said("A Wi-Fi password needs")
        check("nothing is saved when one setting is wrong", config().get("wifi_name") == "RIPPLE", config().get("wifi_name"))
        page.fill('[data-cfg="wifi_password"]', "drip-drop-26")
        page.select_option('[data-srv="time_zone"]', "Pacific/Auckland")
        page.fill('[data-srv="share_password"]', "Shared-files-1")
        page.locator("label.switch", has=page.locator('[data-cfg="social_signup"]')).locator("i").click()
        page.locator('[data-act="settings-save"]').first.click()
        said("Settings saved")
        saved = config()
        check("the everyday settings are saved together", (saved["wifi_name"], saved["wifi_password"], saved["social_signup"]) == ("Harbour & Room", "drip-drop-26", False), saved)
        check("the file share password isn't kept in the panel's settings", "Shared-files-1" not in json.dumps(saved))
        page.click("text=Advanced settings")
        page.locator('[data-section="set-mail"] summary').click()
        check("the technical settings are still there", page.is_visible('[data-cfg="smtp_host"]') and page.input_value('[data-cfg="smtp_host"]') == "127.0.0.1")
        for bad in ({"config": {"wifi_name": "x" * 33}}, {"config": {"platform_name": ""}}, {"server": {"time_zone": "../../etc/passwd"}}, {"server": {"share_password": "short"}}):
            check(f"refused: {bad}", post("settings", bad)["ok"] is False)
        check("the login can't be changed from the settings", post("settings", {"config": {"admin_user": "x", "admin_password_hash": ""}})["ok"] and config()["admin_user"] == "ripple")

        # --- where the Wi-Fi details go
        post("participants/save", {"participants": [{"name": "Ana", "role": "Comms"}]})
        sheet = page.evaluate("async () => (await fetch('api/sheets/print')).text()")
        check("they're on the team sheets", "Harbour &amp; Room" in sheet and "drip-drop-26" in sheet)
        page.click('[data-tab="participants"]')
        page.wait_for_function("S.st.participants.length === 1")
        page.evaluate("window.print = () => {}; printCreds()")
        check("and on the login slips", all(x in page.inner_html("#print") for x in ("Harbour &amp; Room", "drip-drop-26")))
        page.evaluate("document.querySelector('#print').innerHTML = ''")

        # --- the login
        page.click('[data-act="login-change"]')
        check("the reminder goes to the login", page.evaluate("document.activeElement.id") == "pwCur")
        page.fill("#pwUser", "tim")
        page.fill("#pwCur", "ripple")
        page.click('[data-act="pw-change"]')
        said("Choose a new password too")
        page.fill("#pwNew", "a better one")
        page.fill("#pwNew2", "a better 1")
        page.click('[data-act="pw-change"]')
        said("don't match")
        page.fill("#pwNew2", "a better one")
        page.click('[data-act="pw-change"]')
        said("Login changed")
        page.wait_for_selector("#defaultLogin .alert", state="detached")
        check("the reminder goes once the login is changed", True)
        check("and the starting password can't come back", post("password", {"current": "a better one", "new": "ripple"})["ok"] is False)
        check("a username can change by itself", post("password", {"current": "a better one", "username": "sam", "new": ""})["ok"])
        page.click("text=Sign out")
        sign_in("ripple", "ripple")
        said("Wrong username or password")
        sign_in("sam", "a better one")
        page.wait_for_selector("#appView:not(.hidden)")

        # --- the server itself
        page.click('[data-tab="settings"]')
        page.click('[data-do="shutdown"]')
        said("shutting down")
        check("shutting down asks first", any("Shut down the server?" in a for a in asked), asked)
        post("exercise/select", {"id": "water-ot-dosing"})
        post("clock", {"action": "start"})
        check("not during an exercise", post("server/power", {"action": "restart"})["ok"] is False and post("server/clock", {"time": time.time()})["ok"] is False)
        post("clock", {"action": "pause"})
        check("the clock can be set while it's paused", post("server/clock", {"time": time.time()})["ok"])
        check("not to nonsense", post("server/clock", {"time": 5})["ok"] is False and post("server/power", {"action": "; reboot"})["ok"] is False)
        page.evaluate("Date.now = (real => () => real() + 3 * 3600e3)(Date.now)")
        page.wait_for_selector("#clockWrong .alert", timeout=8000)
        check("a wrong server clock is pointed out", "3 hours behind this device" in page.inner_text("#clockWrong"), page.inner_text("#clockWrong"))

        page.set_viewport_size({"width": 375, "height": 740})
        page.click('[data-tab="settings"]')
        wide = page.evaluate("[...document.querySelectorAll('#view .card, #view .btn, .notice .alert')].filter(e => e.getBoundingClientRect().right > 375).length")
        narrow = page.evaluate("[...document.querySelectorAll('#view .card')].filter(e => e.getBoundingClientRect().width < 280).length")
        check("Settings fits a phone", wide == 0 and narrow == 0, (wide, narrow))
        page.screenshot(path=SHOTS / "settings-phone.png")
        check("no page errors", not errors, errors)
        browser.close()
finally:
    panel.terminate()
    panel.wait()
    shutil.rmtree(TMP)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
