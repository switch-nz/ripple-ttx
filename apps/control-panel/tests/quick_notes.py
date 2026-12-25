#!/usr/bin/env python3
"""Makes one-tap notes about two teams, and records when each first replied, posted and changed its website.

    python3 apps/control-panel/tests/quick_notes.py

Needs Playwright and Chrome. Changes nothing outside a temporary folder: two small scripts stand in for the mailbox and the websites.
tests/check-installed-server.py tries the real ones. Leaves pictures there to look at.
"""
import json, pathlib, re, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-quick-"))
APP, PASSWORD = TMP / "app", "facilitator-1"
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}", flush=True)


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
HOME = f"http://127.0.0.1:{PORT}/"
shutil.copytree(SRC, APP, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "reports", "__pycache__"))
mail, public, asked = TMP / "mail.txt", TMP / "public.json", TMP / "asked.json"
mail.write_text("")
public.write_text("{}")
(TMP / "mail.py").write_text(f"import sys; print(open({str(mail)!r}).read()); sys.exit('no such user' if sys.argv[1] != 'facilitator@ripple.rpl' else 0)")
(TMP / "public.py").write_text(f"import sys; open({str(asked)!r}, 'w').write(sys.stdin.read()); print(open({str(public)!r}).read())")
(APP / "config.json").write_text(json.dumps({
    "site_looks_dir": str(SRC.parents[1] / "wordpress-sites"), "sites_list_file": str(SRC.parents[2] / "platform-build/provision/config/sites.list"),
    "sheets_url": HOME + "team", "setup_done": True, "white_cell_address": "facilitator@ripple.rpl",
    "mail_replies_command": f"{sys.executable} {TMP / 'mail.py'} {{to}}", "posts_command": f"{sys.executable} {TMP / 'public.py'}"}))
subprocess.run([sys.executable, str(APP / "ripple_panel.py"), "--set-password-stdin"], input=PASSWORD, text=True, check=True, stdout=subprocess.DEVNULL)
panel = subprocess.Popen([sys.executable, str(APP / "ripple_panel.py"), "--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], cwd=APP, stdout=subprocess.DEVNULL)
for _ in range(200):
    try:
        socket.create_connection(("127.0.0.1", PORT), 1).close()
        break
    except OSError:
        time.sleep(.1)
saved = lambda: json.loads(sorted((APP / "reports").glob("*.json"))[-1].read_text(encoding="utf-8"))


def message_id(subject, to):
    """The id of an email that the panel sent, from the rehearsal's outbox."""
    for f in (APP / "outbox").glob("*.eml"):
        text = f.read_text(encoding="utf-8", errors="replace")
        if subject in text and to in text.split("\n\n")[0]:
            return re.search(r"^Message-ID: *\s*(<\S+>)", text, re.M | re.I)[1]


def until(what, true, seconds=5):
    for _ in range(seconds * 10):
        if true():
            return check(what, True)
        time.sleep(.1)
    check(what, False, saved()["firsts"] or saved()["notes"])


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
        post("api/exercise/select", {"id": "water-ot-dosing"})
        post("api/teams", {"teams": [{"name": "Blue"}, {"name": "Kākāpō"}]})
        post("api/auto", {"enabled": False})
        page.wait_for_timeout(1500)
        check("there are no quick notes before the exercise starts", page.locator("#quickNotes").count() == 0)
        post("api/clock", {"action": "start"})
        post("api/clock", {"action": "adjust", "seconds": 1500})
        inject = next(i for i in json.loads((SRC / "exercises/water-ot-dosing/exercise.json").read_text(encoding="utf-8"))["injects"] if i.get("subject"))
        post("api/inject/fire", {"id": inject["id"]})

        # --- one tap
        tap = lambda kind, team: page.click(f'[data-act="rp-quick"][data-kind="{kind}"][data-team="{team}"]')
        page.wait_for_selector("#quickNotes")
        tap("improve", "blue")
        until("one tap makes a note, with the team and the exercise time", lambda: [(n["team"], n["kind"], n["text"], n["el"] // 60) for n in saved()["notes"]] == [("blue", "improve", "", 25)])
        page.dblclick('[data-act="rp-quick"][data-kind="well"][data-team="kakapo"]')
        page.wait_for_timeout(700)
        check("a double tap makes one", len(saved()["notes"]) == 2, saved()["notes"])
        page.wait_for_selector('.rp-noted >> nth=1')
        page.screenshot(path=TMP / "run.png", full_page=False)
        page.click('.rp-noted.k-well [data-act="rp-undo"]')
        until("it can be undone", lambda: [n["team"] for n in saved()["notes"]] == ["blue"])
        tap("well", "kakapo")
        page.click('.rp-noted.k-improve [data-act="rp-note"]')
        page.wait_for_selector(f'#modal >> text=Just before this: {inject["title"]}')
        page.fill("#rpText", "Waited for someone else to decide")
        page.click('[data-act="rp-save"]')
        until("detail can be added on the Run tab", lambda: saved()["notes"][0]["text"] == "Waited for someone else to decide" and saved()["notes"][0]["el"] // 60 == 25)
        check("an ordinary note still needs words", "error" in post("api/report", {"do": "note", "text": " "}))

        # --- first replies
        first, other = message_id(inject["subject"], "blue.ripple.rpl"), message_id(inject["subject"], "kakapo.ripple.rpl")
        check("each team gets its own copy to reply to", first and other and first != other, (first, other))
        post("api/clock", {"action": "adjust", "seconds": 600})
        mail.write_text(f"hdr.in-reply-to: {first}\n")
        public.write_text(json.dumps({"kakapo": {"posts": [{"site": "why", "text": "The water is <b>safe</b>\nto drink"}], "page": {"host": "kakapo.aquaflow-water.rpl", "title": "Service update"}}}))
        until("a team's first reply, post and website change are recorded", lambda: len(saved()["firsts"]) == 3, 15)
        got = {f["kind"]: f for f in saved()["firsts"]}
        check("for the right teams", {k: f["team"] for k, f in got.items()} == {"reply": "blue", "post": "kakapo", "site": "kakapo"}, got)
        check("moving the clock doesn't make a reply look slow", got["reply"]["after"] < 60 and got["reply"]["el"] >= 2100, got["reply"])
        post("api/inject/adhoc-public", {"social": [{"site": "why", "name": "AquaFlow Water Services (Blue)", "text": "Posted by the facilitator"}]})
        public.write_text(json.dumps({"blue": {"posts": [{"site": "why", "text": "Posted by the facilitator"}]}, "kakapo": {"posts": [{"site": "linkup", "text": "A second post"}]}}))
        post("api/inject/fire", {"id": inject["id"], "teams": ["blue"]})  # again, and it's answered again
        mail.write_text("\n".join(re.search(r"(?mi)^Message-ID:.*$", t)[0] for t in (f.read_text(errors="replace") for f in (APP / "outbox").glob("*.eml")) if "blue.ripple.rpl" in t))
        page.wait_for_timeout(11500)
        check("only the first counts, and not what the facilitator posted", len(saved()["firsts"]) == 3, saved()["firsts"])
        want = {t["id"]: t for t in json.loads(asked.read_text())["teams"]}
        check("it stops looking once a team has done both", list(want) == ["blue"] and want["blue"]["account"].endswith("_blue") and want["blue"]["login"] == "team-blue" and want["blue"]["sites"] and all(h.startswith("blue.") for h in want["blue"]["sites"]), want)
        page.wait_for_selector("#quickNotes >> text=Replied to 1 email, last at 0:35")
        check("the Run tab shows it", "First posted at 0:35 · First changed its website at 0:35" in page.inner_text("#quickNotes"), page.inner_text("#quickNotes"))
        page.locator("#quickNotes").screenshot(path=TMP / "quick.png")
        phone = browser.new_context(**dict(p.devices["Pixel 7"]), storage_state=page.context.storage_state()).new_page()
        phone.goto(HOME)
        phone.wait_for_selector("#quickNotes")
        box = phone.locator("#quickNotes").bounding_box()
        check("it fits a phone", box["x"] >= 0 and box["x"] + box["width"] <= phone.viewport_size["width"], box)
        phone.locator("#quickNotes").screenshot(path=TMP / "phone.png")

        # --- the report
        page.click('#tabs [data-tab="report"]')
        page.wait_for_selector("#rpBlank >> text=1 quick note has no detail yet")
        page.screenshot(path=TMP / "report-tab.png", full_page=True)
        paper = page.context.new_page()
        paper.goto(HOME + "api/report/print?id=" + saved()["id"])
        words = paper.inner_text("body")
        title = inject["title"]
        for part in ("Waited for someone else to decide", "First responses", f"Reply to “{title}”", "under a minute later", "at 0:35", "Not seen", f'Blue. First reply to "{title}", under a minute after it was sent (recorded automatically)',
                     'Kākāpō. First post on social media, on why: "The water is <b>safe</b> to drink" (recorded automatically)', "Service update"):
            check(f"the report has “{part}”", part in words, words)
        check("a note that nobody finished isn't printed", "What went well" not in words and "Went well" not in words)
        paper.screenshot(path=TMP / "print.png", full_page=True)
        page.click('.rp-note:has-text("No detail yet") [data-act="rp-note"]')
        page.fill("#rpText", "Warned customers early")
        page.click('[data-act="rp-save"]')
        page.wait_for_selector("#rpBlank", state="detached")
        paper.reload()
        check("until it is", "Warned customers early" in paper.inner_text("body"))

        # --- a mailbox that can't be read, and older reports
        (TMP / "mail.py").write_text("import sys; sys.exit('mailbox is broken')")
        page.wait_for_timeout(21000)
        said = [x["msg"] for x in page.evaluate("async () => (await (await fetch('api/status')).json()).log") if "mailbox is broken" in x["msg"]]
        check("a problem is logged once, and the exercise carries on", len(said) == 1 and post("api/clock", {"action": "pause"}).get("ok"), said)
        post("api/clock", {"action": "end"})
        f = sorted((APP / "reports").glob("*.json"))[-1]
        old = saved()
        del old["firsts"]
        f.write_text(json.dumps(old))
        check("a report from before this still opens", page.evaluate("async () => (await (await fetch('api/report')).json()).report.firsts.length") == 0 and "First responses" not in page.evaluate(f"async () => (await fetch('api/report/print?id={old['id']}')).text()"))
        check("no errors in the page", not errors, errors)
        browser.close()
finally:
    panel.terminate()
print("Pictures:", TMP)
print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
