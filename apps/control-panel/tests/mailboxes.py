#!/usr/bin/env python3
"""Chooses mailboxes for roles or for people on the Participants tab, in a browser. Changes nothing on this computer.

    python3 apps/control-panel/tests/mailboxes.py

Needs Playwright and Chrome. Leaves pictures in a temporary folder to look at.
"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-mailboxes-"))
PORT, PASSWORD, failed = 8197, "facilitator-1", 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


app = TMP / "panel"
shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
(app / "config.json").write_text(json.dumps({"white_cell_address": "facilitator@ripple.rpl"}))
subprocess.run([sys.executable, "ripple_panel.py", "--set-password-stdin"], input=PASSWORD, text=True, check=True, stdout=subprocess.DEVNULL, cwd=app)
server = subprocess.Popen([sys.executable, "ripple_panel.py", "--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], cwd=app, stdout=subprocess.DEVNULL)
try:
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            break
        except OSError:
            time.sleep(.1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1280, "height": 1000})
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        asked, agree = [], True
        page.on("dialog", lambda d: (asked.append(d.message), d.accept() if agree else d.dismiss()))
        addresses = lambda: [p["email"] for p in page.request.get(f"http://127.0.0.1:{PORT}/api/status").json()["participants"]]
        page.goto(f"http://127.0.0.1:{PORT}/")
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.click('[data-tab="participants"]')
        page.wait_for_selector("text=come from the roles in the exercise")  # the panel's first answer can take a moment
        check("without an exercise it says to choose one", True)
        page.click('[data-tab-go="exercises"]')
        page.click('[data-act="ex-select"][data-id="water-ot-dosing"]')
        page.wait_for_selector("#bigClock")
        page.click('[data-tab="participants"]')
        page.wait_for_selector("text=Roles in this exercise")
        check("a new server has a mailbox for each role", sorted(addresses()) == [f"{n}@ripple.rpl" for n in ("comms", "engineering", "exec", "legal", "security")], addresses())
        page.uncheck('[data-mbrole="legal & risk"]')
        page.wait_for_selector("text=4 mailboxes")
        check("a role can be unticked", "legal@ripple.rpl" not in addresses())
        for name in ("Blue", "Red"):
            page.fill("#teamNew", name)
            page.press("#teamNew", "Enter")
            page.wait_for_selector(f'[data-act="team-del"][data-id="{name.lower()}"]')
        page.uncheck('[data-mbrole="ot engineering"][data-team="red"]')
        page.wait_for_selector("text=9 mailboxes")
        check("each team has its own ticks", "engineering@blue.ripple.rpl" in addresses() and "engineering@red.ripple.rpl" not in addresses(), addresses())
        page.wait_for_timeout(5500)  # the messages at the side go away
        page.screenshot(path=TMP / "roles.png", full_page=True)
        page.click("text=Addresses and passwords")
        page.wait_for_selector("text=security@red.ripple.rpl")
        page.wait_for_timeout(2500)  # the panel refreshes itself meanwhile
        check("the list of passwords stays open", page.get_by_text("security@red.ripple.rpl").is_visible())
        page.screenshot(path=TMP / "passwords.png", full_page=True)
        page.check('[name="mbMode"][value="people"]')
        page.wait_for_selector('[data-act="p-add"]')
        page.click('[data-act="p-add"]')
        page.fill('[data-pi="0"][data-pf="name"]', "Ana Smith")
        page.fill('[data-pi="0"][data-pf="role"]', "Exec")
        page.select_option('[data-pi="0"][data-pf="team"]', "blue")
        page.click('[data-act="p-save"]')
        page.wait_for_function("document.querySelector('[data-pi=\"0\"][data-pf=\"email\"]')?.value === 'ana.smith@blue.ripple.rpl'")
        check("named people can be used instead", addresses() == ["ana.smith@blue.ripple.rpl"], addresses())
        page.check('[name="mbMode"][value="roles"]')
        page.wait_for_selector("text=9 mailboxes")
        page.check('[name="mbMode"][value="people"]')
        page.wait_for_selector('[data-pi="0"]')
        check("changing back and forth loses nothing", page.input_value('[data-pi="0"][data-pf="name"]') == "Ana Smith")

        # --- changing the exercise after it has run
        status = lambda: page.request.get(f"http://127.0.0.1:{PORT}/api/status").json()
        page.check('[name="mbMode"][value="roles"]')
        page.wait_for_selector("text=9 mailboxes")
        page.click('[data-tab="run"]')
        page.click('[data-act="clock"][data-a="start"]')
        page.click('[data-act="clock"][data-a="end"]')
        page.click('[data-act="clock"][data-a="rewind"]')
        page.click('[data-tab="exercises"]')
        asked.clear()
        agree = False
        page.click('[data-act="ex-select"][data-id="business-paid-in-full"]')
        page.wait_for_selector("text=Nothing was changed")
        check("it warns that the last run's work goes, and saying no changes nothing", "can't be undone" in asked[-1] and status()["exercise"]["id"] == "water-ot-dosing", asked)
        agree = True
        page.click('[data-act="ex-select"][data-id="business-paid-in-full"]')
        page.wait_for_selector("#bigClock")
        check("saying yes changes it, and asks only once", status()["exercise"]["id"] == "business-paid-in-full" and len([a for a in asked if "undone" in a]) == 2, asked)
        check("no page errors", not errors, errors)
        browser.close()
finally:
    server.terminate()
print(f"\nPictures are in {TMP}")
print("All checks passed." if not failed else f"{failed} failed.")
sys.exit(bool(failed))
