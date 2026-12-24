#!/usr/bin/env python3
"""Two teams and then one group keep their logs, and the facilitator puts entries in the report.

    python3 apps/control-panel/tests/team_log.py

Needs Playwright and Chrome. Changes nothing outside a temporary folder. Leaves pictures and a PDF there to look at.
"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-team-log-"))
APP, PASSWORD = TMP / "app", "facilitator-1"
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
HOME = f"http://127.0.0.1:{PORT}/"
shutil.copytree(SRC, APP, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "reports", "__pycache__"))
(APP / "config.json").write_text(json.dumps({"sheets_url": HOME + "team", "setup_done": True, "site_looks_dir": str(SRC.parents[1] / "wordpress-sites")}))
subprocess.run([sys.executable, str(APP / "ripple_panel.py"), "--set-password-stdin"], input=PASSWORD, text=True, check=True, stdout=subprocess.DEVNULL)
panel = subprocess.Popen([sys.executable, str(APP / "ripple_panel.py"), "--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], cwd=APP, stdout=subprocess.DEVNULL)
for _ in range(200):
    try:
        socket.create_connection(("127.0.0.1", PORT), 1).close()
        break
    except OSError:
        time.sleep(.1)
saved = lambda: json.loads(sorted((APP / "reports").glob("*.json"))[-1].read_text(encoding="utf-8"))
log = lambda team=None: [(e["team"], e["kind"], e["text"]) for e in saved()["log"] if team is None or e["team"] == team]


def send(form, code):
    """A request made by hand, without the page: (status, words)."""
    req = urllib.request.Request(HOME + "team/log", urllib.parse.urlencode(form).encode(), {"Cookie": "rp_team=" + code.replace("-", ""), "X-Ripple": "1"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


try:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        errors = []

        def device(**kw):
            page = browser.new_context(**kw).new_page()
            page.set_default_timeout(12000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            return page

        def until(what, true):
            for _ in range(80):
                if true():
                    return check(what, True)
                fac.wait_for_timeout(100)
            check(what, False, log() if (APP / "reports").exists() else "")

        fac = device(viewport={"width": 1200, "height": 900})
        fac.goto(HOME)
        fac.fill("#loginUser", "ripple")
        fac.fill("#loginPw", PASSWORD)
        fac.click("#loginBtn")
        fac.wait_for_selector("#tabs button")
        post = lambda path, body: fac.evaluate("""async ([p, b]) => (await fetch(p, {method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)})).json()""", [path, body])
        codes = lambda: {t["id"]: t["code"] for t in fac.request.get(HOME + "api/sheets").json()["teams"]}
        post("api/exercise/select", {"id": "third-party-breach--water"})
        post("api/teams", {"teams": [{"name": "Blue"}, {"name": "Red"}]})
        post("api/auto", {"enabled": False})
        code = codes()

        # --- before the exercise: the code opens it, and the team chooses its note takers
        paper = fac.context.new_page()
        paper.goto(HOME + "api/sheets/print")
        first = paper.locator(".sheet").nth(0).inner_text()
        check("the team sheet says to choose a note taker, and how, with the online sheets off", "note takers" in first and "/team/log" in first and code["blue"] in first and code["red"] not in first, first)
        blue = device(**dict(p.devices["Pixel 7"]))
        blue.goto(HOME + "team/log")
        blue.fill("#code", "nope-nope")
        blue.click("text=Open >> nth=-1")
        blue.wait_for_selector("text=That code didn't work")
        blue.fill("#code", code["blue"].upper())
        blue.click("button")
        blue.wait_for_selector("text=Who keeps your log?")
        check("a code opens its team's log", "Blue team" in blue.inner_text("h1"))
        check("nothing can be written before the note takers are named", blue.locator("#text").count() == 0 and send({"text": "Hi"}, code["blue"])[0] == 400)
        blue.fill("#takers", "Ana & <b>Ben</b>")
        blue.click("text=Save")
        blue.wait_for_selector("text=Kept by Ana & <b>Ben</b>")
        check("the log waits for the exercise", blue.locator("#text").count() == 0 and "once the exercise starts" in blue.content())
        fac.click('#tabs [data-tab="run"]')
        fac.wait_for_selector("#logLine >> text=Ana & <b>Ben</b>")
        check("the Run tab shows who is missing", "Red: nobody yet" in fac.inner_text("#logLine"), fac.inner_text("#logLine"))

        # --- during it
        post("api/clock", {"action": "start"})
        blue.wait_for_selector("#text")
        check("the page opens by itself when the exercise starts", True)
        post("api/clock", {"action": "adjust", "seconds": 1380})
        blue.fill("#text", "Cut the supplier's <i>connection</i>\nCEO agreed by phone")
        blue.check('[name=kind][value=decision]')
        blue.click("text=Add to the log")
        until("an entry is saved with the exercise time", lambda: log() == [("blue", "decision", "Cut the supplier's <i>connection</i>\nCEO agreed by phone")] and saved()["log"][0]["el"] // 60 == 23)
        until("the box is empty again, and the entry is listed", lambda: blue.input_value("#text") == "" and blue.locator("#entries li").count() == 1)
        red = device(viewport={"width": 1000, "height": 800})
        red.goto(HOME + "team/log/" + code["red"])
        check("a link with the code works, and hides it from the address bar", red.url == HOME + "team/log", red.url)
        red.fill("#takers", "Cy")
        red.click("text=Save")
        red.wait_for_selector("#text")
        red.fill("#text", "Red team's secret plan")
        red.click("text=Add to the log")
        red.wait_for_selector("#entries li")
        until("both teams write in the same report", lambda: len(log()) == 2 and saved()["takers"] == {"blue": "Ana & <b>Ben</b>", "red": "Cy"})
        check("a team sees only its own log", "supplier's" not in red.content() and "Ana" not in red.inner_text("body"), red.inner_text("body"))
        entry = saved()["log"][0]["id"]
        check("and can't change another's", send({"text": "x", "item": entry}, code["red"])[0] == 400 and "Cut the" not in urllib.request.urlopen(
            urllib.request.Request(HOME + "team/log?edit=" + entry, headers={"Cookie": "rp_team=" + code["red"].replace("-", "")})).read().decode())
        check("without a code there's nothing", send({"text": "x"}, "aaaaaaaa")[0] == 403 and "secret" not in urllib.request.urlopen(HOME + "team/log?list").read().decode())

        second = device(viewport={"width": 1000, "height": 800})
        second.goto(HOME + "team/log/" + code["blue"])
        second.fill("#text", "Half a sentence")
        blue.fill("#text", "Rang the regulator")
        blue.check('[name=kind][value=action]')
        blue.click("text=Add to the log")
        second.wait_for_selector("#entries >> text=Rang the regulator")
        check("the other note taker sees it, and keeps what they're typing", second.input_value("#text") == "Half a sentence")
        blue.locator("#entries li", has_text="regulator").locator("a").click()
        blue.wait_for_selector("text=Change the entry from")
        blue.fill("#text", "Rang the regulator at 10")
        blue.click("text=Save the change")
        until("an entry can be corrected, and keeps its time", lambda: ("blue", "action", "Rang the regulator at 10") in log() and [e.get("edited") for e in saved()["log"]] == [None, None, True])
        blue.wait_for_url(HOME + "team/log")

        blue.fill("#text", "Written while the Wi-Fi was down")
        blue.context.set_offline(True)
        blue.click("text=Add to the log")
        blue.wait_for_selector("text=That wasn't sent")
        check("if the network drops, the words stay", blue.input_value("#text") == "Written while the Wi-Fi was down")
        blue.context.set_offline(False)
        blue.click("text=Add to the log")
        until("and can be sent again", lambda: "Written while the Wi-Fi was down" in [t for _, _, t in log("blue")])
        send({"text": "Twice", "kind": "action"}, code["blue"]); send({"text": "Twice", "kind": "action"}, code["blue"])
        send({"text": "y" * 9000, "kind": "nonsense"}, code["blue"])
        check("a repeat, a long entry and a made-up kind are handled", [t for _, _, t in log("blue")].count("Twice") == 1 and log("blue")[-1][1] == "happened" and len(log("blue")[-1][2]) == 2000)
        until("entries sent from elsewhere turn up", lambda: blue.locator("#entries li").count() == 5)
        blue.evaluate("scrollTo(0, 0)")
        blue.screenshot(path=TMP / "log-phone.png")
        check("it fits a phone", blue.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        second.screenshot(path=TMP / "log-laptop.png")

        # --- the facilitator reads them all, and picks
        fac.screenshot(path=TMP / "run.png")
        fac.click('#tabs [data-tab="report"]')
        fac.wait_for_selector(".rp-logs >> text=Red team's secret plan")
        fac.select_option("#rpLogOf", "blue")
        check("one team's log can be shown by itself", "secret plan" not in fac.inner_text(".rp-logs") and "Cut the supplier's <i>" in fac.inner_text(".rp-logs"))
        fac.click('.rp-note:has-text("Cut the supplier") [data-act="rp-pick"]')
        until("an entry is picked for the report", lambda: [e["text"][:7] for e in saved()["log"] if e["pick"]] == ["Cut the"])
        fac.wait_for_selector("text=✓ In the report")
        fac.wait_for_timeout(1500)
        fac.eval_on_selector(".rp-logs", "e => e.scrollIntoView()")  # in one step, because the page redraws itself
        fac.screenshot(path=TMP / "facilitator.png")
        paper.goto(HOME + "api/report/print?id=" + saved()["id"])
        words = paper.inner_text("body")
        main, _, rest = words.partition("The teams' logs in full")
        check("only that goes in the main part", main.count("Cut the supplier's <i>connection</i>") == 2 and "secret plan" not in main and "From the teams' own logs" in main and "(team's log)" in main, main)
        check("the full logs are at the end, by team", "secret plan" in rest and "kept by Ana & <b>Ben</b>" in rest and "Rang the regulator at 10" in rest, rest)
        paper.pdf(path=TMP / "report.pdf", prefer_css_page_size=True, format="A4")
        fac.click("#rpFull")
        until("they can be left out", lambda: saved()["full_log"] is False)
        paper.reload()
        check("and then they are", "secret plan" not in paper.inner_text("body"))

        # --- afterwards
        post("api/clock", {"action": "end"})
        red.fill("#text", "A last thought")
        red.click("text=Add to the log")
        until("a team can finish its log after the end", lambda: "A last thought" in [t for _, _, t in log("red")])
        was = saved()
        post("api/reset", {"steps": ["run"], "confirm": "RESET"})
        check("a reset keeps the logs with the report", saved()["log"] == was["log"] and saved()["takers"] == was["takers"])
        red.wait_for_selector("text=Who keeps your log?")
        check("and the next group starts empty, and chooses its own note takers", "secret" not in red.content() and "Cy" not in red.inner_text("body"))
        check("nothing more can be added to the old one", send({"text": "Late", "takers": ""}, code["red"])[0] == 400 and saved()["log"] == was["log"])
        old = code["red"]
        post("api/sheets", {"new_codes": True})
        check("an old code stops working when new ones are made", send({"takers": "Zed"}, old)[0] == 403)

        # --- one group, no teams
        post("api/teams", {"teams": [], "confirm": True})
        solo = codes()[""]
        one = device(viewport={"width": 1000, "height": 800})
        one.goto(HOME + "team/log/" + solo)
        one.fill("#takers", "Dana")
        one.click("text=Save")
        one.wait_for_selector("text=Kept by Dana")
        post("api/clock", {"action": "start"})
        one.wait_for_selector("#text")
        one.fill("#text", "Only one team")
        one.click("text=Add to the log")
        until("a single group has a log too", lambda: log() == [("", "happened", "Only one team")] and saved()["takers"] == {"": "Dana"})
        post("api/report", {"do": "log-pick", "item": saved()["log"][0]["id"], "on": True})
        paper.goto(HOME + "api/report/print?id=" + saved()["id"])
        check("and it's in the report", "Only one team" in paper.inner_text("body") and "kept by Dana" in paper.inner_text("body"))

        # --- a report from before there were logs
        r = saved()
        for k in ("log", "takers", "full_log"):
            del r[k]
        (APP / "reports" / f"{r['id']}.json").write_text(json.dumps(r))
        check("an older report still opens", fac.request.get(HOME + "api/report?id=" + r["id"]).ok and fac.request.get(HOME + "api/report/print?id=" + r["id"]).ok)
        check("no errors in the pages", not errors, errors)
        browser.close()
finally:
    panel.terminate()
print("Pictures:", TMP)
print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
