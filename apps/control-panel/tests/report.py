#!/usr/bin/env python3
"""Runs an exercise with two teams, writes notes, collects feedback and prints the report.

    python3 apps/control-panel/tests/report.py

Needs Playwright and Chrome. Changes nothing outside a temporary folder. Leaves pictures and a PDF there to look at.
"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-report-"))
APP, PASSWORD = TMP / "app", "facilitator-1"
sys.path.insert(0, str(SRC))
sys.dont_write_bytecode = True
from exercise_report import objectives  # noqa: E402
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start():
    process = subprocess.Popen([sys.executable, str(APP / "ripple_panel.py"), "--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], cwd=APP, stdout=subprocess.DEVNULL)
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            return process
        except OSError:
            time.sleep(.1)
    sys.exit("The panel did not start")


def visit(path, form=None, cookie=""):
    """What somebody who isn't signed in gets: (status, page, cookie)."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    req = urllib.request.Request(HOME + path, urllib.parse.urlencode(form).encode() if form is not None else None, {"Cookie": cookie})
    try:
        r = urllib.request.build_opener(Stay).open(req)
    except urllib.error.HTTPError as e:
        r = e
    return r.status, r.read().decode(), (r.headers.get("Set-Cookie") or "").split(";")[0]


for f in sorted((SRC / "exercises").glob("*/exercise.json")):
    found = objectives(json.loads(f.read_text(encoding="utf-8"))["briefing"])
    if not 3 <= len(found) <= 7:
        check(f"{f.parent.name} has objectives for its report", False, found)
check("objectives end where the list does", objectives("Key learning objectives:\n 1. One\n 2) Two\n\nPacing: 1. no") == ["One", "Two"])
check("a briefing without any is fine", objectives("Goals\n1. One") == [])

PORT = free_port()
HOME = f"http://127.0.0.1:{PORT}/"
shutil.copytree(SRC, APP, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "reports", "__pycache__"))
(APP / "config.json").write_text(json.dumps({"sheets_url": HOME + "team", "setup_done": True}))
subprocess.run([sys.executable, str(APP / "ripple_panel.py"), "--set-password-stdin"], input=PASSWORD, text=True, check=True, stdout=subprocess.DEVNULL)
panel = start()
files = lambda: sorted((APP / "reports").glob("*.json"))
saved = lambda: json.loads(files()[-1].read_text(encoding="utf-8"))
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_context(viewport={"width": 1200, "height": 900}, device_scale_factor=2).new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(HOME)
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.wait_for_selector("#tabs button")
        post = lambda path, body: page.evaluate("""async ([p, b]) => (await fetch(p, {method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)})).json()""", [path, body])
        tab = lambda name: page.click(f'#tabs [data-tab="{name}"]')

        def until(what, true):
            for _ in range(50):
                if true():
                    return check(what, True)
                page.wait_for_timeout(100)
            check(what, False, saved() if files() else "no report")

        tab("report")
        page.wait_for_selector("text=There are no reports yet")
        post("api/exercise/select", {"id": "third-party-breach--water"})
        post("api/teams", {"teams": [{"name": "Blue"}, {"name": "Kākāpō"}]})
        post("api/auto", {"enabled": False})
        check("a note needs an exercise", "error" in post("api/report", {"do": "note", "text": "Early"}))

        # --- during the exercise
        post("api/clock", {"action": "start"})
        post("api/clock", {"action": "adjust", "seconds": 1500})
        post("api/inject/fire", {"id": "I01"})
        post("api/inject/fire", {"id": "I02", "teams": ["blue"]})
        post("api/inject/skip", {"id": "I03"})
        post("api/inject/adhoc-public", {"social": [{"site": "why", "name": "Nell Baxter", "text": "Is it safe?"}]})
        said = [e["text"] for e in saved()["events"]]
        check("the report records what happened by itself", said[:2] == ["Exercise started", "Clock moved on 25 min"] and any(x.startswith("Not sent: ") for x in said) and "Extra post on why by Nell Baxter: Is it safe?" in said, said)
        check("and which team, when it wasn't all of them", [e["teams"] for e in saved()["events"]][2:4] == [[], ["Blue"]], saved()["events"])
        tab("run")
        page.click('[data-act="rp-note"]')
        page.fill("#rpText", "Comms <b>asked</b> for a single source of facts")
        page.check('[name=rpKind][value="well"]')
        page.select_option("#rpTeam", "kakapo")
        page.select_option("#rpAbout", index=1)
        page.screenshot(path=TMP / "note.png")
        page.wait_for_timeout(2500)  # the panel fetches its status in between
        check("typing isn't lost when the panel updates", page.input_value("#rpText").startswith("Comms"))
        page.click('[data-act="rp-save"]')
        until("a note from the Run tab keeps the exercise time", lambda: [n["el"] // 60 for n in saved()["notes"]] == [25])
        n = saved()["notes"][0]
        check("its team, kind and objective", (n["team"], n["kind"], n["objective"]) == ("kakapo", "well", saved()["objectives"][0]["id"]), n)
        page.wait_for_selector("#modal .modal", state="detached")

        tab("report")
        page.click('.card >> [data-act="rp-note"]')
        page.fill("#rpText", "Nobody told the regulator")
        page.check('[name=rpKind][value="improve"]')
        page.fill("#rpAt", "soon")
        page.click('[data-act="rp-save"]')
        page.wait_for_selector("text=Write the time as hours and minutes")
        page.fill("#rpAt", "0:12")
        page.click('[data-act="rp-save"]')
        until("a note's time can be changed", lambda: [n["el"] for n in saved()["notes"]][1:] == [720])
        page.wait_for_selector("text=Nobody told the regulator")
        page.click('.rp-note:has-text("regulator") [data-act="rp-note"]')
        page.fill("#rpText", "The regulator heard late")
        page.click('[data-act="rp-save"]')
        until("and so can its words", lambda: [n["text"] for n in saved()["notes"]][1:] == ["The regulator heard late"])
        page.wait_for_selector("#modal .modal", state="detached")

        page.select_option('[data-k="rating"][data-team="blue"] >> nth=0', "met")
        page.select_option('[data-k="rating"][data-team="kakapo"] >> nth=0', "partly")
        page.fill('[data-k="comment"] >> nth=0', "Blue kept a log from the start")
        page.fill("#rpAct", "Print the contact list")   # leaving the comment saves it, and must not lose this
        page.wait_for_timeout(600)
        page.click('[data-act="rp-add"][data-kind="action"]')
        until("results, comments and actions are saved", lambda: saved()["objectives"][0]["ratings"] == {"blue": "met", "kakapo": "partly"} and saved()["objectives"][0]["comment"] and [a["what"] for a in saved()["actions"]] == ["Print the contact list"])
        page.fill('[data-rp="action"][data-k="who"]', "Dana Fox")
        page.fill('[data-rp="action"][data-k="when"]', "End of March")
        page.fill('[data-rp="summary"]', "Two teams dealt with a supplier's breach.\n\nBoth warned customers within the hour.")
        page.keyboard.press("Tab")
        until("so are who, when and the summary", lambda: (saved()["actions"][0]["who"], saved()["actions"][0]["when"]) == ("Dana Fox", "End of March") and "within the hour" in saved()["summary"])
        page.fill("#rpObj", "Share facts with the other team")
        page.keyboard.press("Enter")
        until("an objective can be added", lambda: saved()["objectives"][-1]["text"] == "Share facts with the other team")

        # --- participants' feedback
        check("the form is closed until the facilitator opens it", "isn't open" in visit("team/feedback")[1])
        visit("team/feedback", {"real": "5"})
        check("and takes nothing", saved()["feedback"] == [])
        post("api/clock", {"action": "end"})
        page.click('label.switch:has(#rpOpen)')
        page.wait_for_selector(".rp-open svg")
        phone = browser.new_context(**dict(p.devices["Pixel 7"])).new_page()
        phone.goto(HOME + "team/feedback")
        form = phone.content()
        check("it shows no notes", "regulator" not in form and "contact list" not in form)
        phone.screenshot(path=TMP / "form.png", full_page=True)
        check("it fits a phone", phone.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        phone.check('[name=team][value=blue]')
        phone.check('[name=real][value="4"]')
        phone.check('[name=ready][value="5"]')
        phone.fill("#c-improve", "Know who to <i>ring</i>")
        phone.click("text=Send")
        phone.wait_for_selector("text=Thank you")
        until("answers arrive", lambda: [(a["team"], a["ratings"], a["comments"]) for a in saved()["feedback"]] == [("blue", {"real": 4, "ready": 5}, {"improve": "Know who to <i>ring</i>"})])
        check("without a name, address or time", set(saved()["feedback"][0]) == {"id", "team", "ratings", "comments"}, saved()["feedback"][0])
        status, _, cookie = visit("team/feedback", {"real": "2", "team": "nobody", "ready": "9"})
        visit("team/feedback", {"real": "1"}, cookie)
        got = saved()["feedback"]
        check("made-up answers are left out, and one browser answers once", len(got) == 2 and got[1]["ratings"] == {"real": 2} and got[1]["team"] == "", got)
        visit("team/feedback", {"c-other": "x" * 50000})
        check("a very long answer is cut short", len(saved()["feedback"][-1]["comments"]["other"]) == 1500)
        visit("team/feedback", {})
        check("an empty form isn't counted", len(saved()["feedback"]) == 3)
        page.wait_for_selector("text=3 people have answered")

        # --- who can see what
        for path in ("api/report", f"api/report/print?id={saved()['id']}", "api/report/sign", "team/api/report", f"team/reports/{saved()['id']}.json"):
            code, body, _ = visit(path)
            check(f"{path.split('?')[0]} shows nothing without signing in", "regulator" not in body and (code == 401 or path.startswith("team")), code)
        check("an address can't reach other files", "error" in page.evaluate("async () => (await fetch('api/report/print?id=../state')).json()"))
        check("reports can only be read by the panel's own user", files()[-1].stat().st_mode & 0o77 == 0)

        # --- the printed report
        page.screenshot(path=TMP / "report-tab.png", full_page=True)
        paper = page.context.new_page()
        paper.goto(HOME + "api/report/print?id=" + saved()["id"])
        words = paper.inner_text("body")
        for part in ("Rehearsal report", "Both warned customers", "Partly met", "Comms <b>asked</b> for", "0:12", "25 min", "The regulator heard late", "Dana Fox", "End of March", "3.0 out of 5", "Know who to <i>ring</i>", "Exercise ended", "Blue, Kākāpō"):
            check(f"the report has “{part}”", part in words, words[:1500])
        paper.pdf(path=TMP / "report.pdf", prefer_css_page_size=True, format="A4")
        paper.screenshot(path=TMP / "print.png", full_page=True)
        paper.goto(HOME + "api/report/sign")
        paper.screenshot(path=TMP / "sign.png")

        # --- it outlives the exercise
        first = saved()["id"]
        post("api/clock", {"action": "rewind"})
        post("api/reset", {"steps": ["run"], "confirm": "RESET"})
        post("api/exercise/select", {"id": "council-false-alarm"})
        panel.terminate(); panel.wait()
        panel = start()
        page.reload()
        page.wait_for_selector("#loginPw", state="visible")
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.wait_for_selector("#tabs button")
        tab("report")
        page.wait_for_selector('[data-rp="summary"]')
        check("a rewind, a reset, another exercise and a restart keep it", "within the hour" in page.input_value('[data-rp="summary"]') and [f.stem for f in files()] == [first])
        post("api/clock", {"action": "start"})
        until("another run gets its own report", lambda: len(files()) == 2)
        check("and closes the last one's form", "isn't open" in visit("team/feedback")[1])
        check("a report can't be deleted while its exercise runs", "error" in post("api/report", {"do": "delete", "id": files()[-1].stem}))
        post("api/clock", {"action": "end"})
        post("api/clock", {"action": "rewind"})
        time.sleep(1.1)
        post("api/clock", {"action": "start"})
        check("a false start leaves no empty report", len(files()) == 2 and files()[0].stem == first, files())
        page.wait_for_selector("#rpPick")
        page.select_option("#rpPick", first)
        page.wait_for_selector("text=The regulator heard late")
        page.click('[data-act="rp-delete"]')
        until("an old one can be deleted", lambda: [f.stem for f in files()] != [] and first not in [f.stem for f in files()])

        # --- if it can't be written, the exercise carries on
        shutil.rmtree(APP / "reports")
        (APP / "reports").write_text("in the way")
        check("a problem with the report never stops the exercise", post("api/inject/fire", {"id": "I01"}).get("ok") and post("api/clock", {"action": "pause"}).get("ok"))
        check("no errors in the page", not errors, errors)
        browser.close()
finally:
    panel.terminate()
print("Pictures:", TMP)
print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
