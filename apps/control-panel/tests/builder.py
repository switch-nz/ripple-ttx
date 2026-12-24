#!/usr/bin/env python3
"""The exercise builder: in a real browser, and against awkward files. Uses a rehearsal (dry-run) panel.

    python3 apps/control-panel/tests/builder.py

Needs Playwright and Chrome. Changes nothing on this computer.
"""
import base64, email, email.policy, http.client, io, json, pathlib, shutil, socket, subprocess, sys, tempfile, time, zipfile
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP, SHOTS = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.gettempdir())
APP, PORT, PASSWORD = TMP / "panel", 8194, "a test password"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


shutil.copytree(SRC, APP, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
for site in ("aquaflow-water.rpl", "ctf.rpl"):
    (APP / "sandbox/var/www/html" / site).mkdir(parents=True)
(APP / "config.json").write_text(json.dumps({"websites_protected": ["ctf.rpl"], "white_cell_address": "facilitator@ripple.rpl",
                                             "postfix_virtual_file": "/etc/postfix/virtual"}))
command = [sys.executable, str(APP / "ripple_panel.py")]
subprocess.run(command + ["--set-password-stdin"], input=PASSWORD, text=True, check=True)
process = subprocess.Popen(command + ["--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], stdout=subprocess.DEVNULL)
for _ in range(200):
    try:
        socket.create_connection(("127.0.0.1", PORT), 1).close()
        break
    except OSError:
        time.sleep(.1)

cookie = ""


def call(path, body=None, raw=None, headers=None):
    """(status, headers, bytes) straight from the panel."""
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    c.request("GET" if data is None else "POST", "/api/" + path, data, dict({"X-Ripple": "1", "Cookie": cookie}, **(headers or {})))
    r = c.getresponse()
    return r.status, r.headers, r.read()


def ask(path, body=None, raw=None):
    return json.loads(call(path, body, raw)[2])


def zipped(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content if isinstance(content, (bytes, str)) else json.dumps(content))
    return out.getvalue()


def pack(ex_id):
    return json.loads((APP / "exercises" / ex_id / "exercise.json").read_text(encoding="utf-8"))


def listed(ex_id):
    return next((e for e in ask("status")["exercises"] if e["id"] == ex_id), None)


try:
    for path, body in (("builder/open?id=water-ot-dosing", None), ("builder/export?id=water-ot-dosing", None), ("builder/create", {}), ("builder/upload?id=x&name=y", {})):
        check(f"{path.split('?')[0]} needs a sign-in", call(path, body)[0] == 401)
    cookie = call("login", {"username": "ripple", "password": PASSWORD})[1]["Set-Cookie"].split(";")[0]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        context = browser.new_context(viewport={"width": 1180, "height": 900}, accept_downloads=True)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"http://127.0.0.1:{PORT}/")
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.click('[data-tab="exercises"]')

        def go(step):
            page.click(f'.b-steps [data-k="{step}"]')

        def saved(text="Unsaved changes"):
            page.wait_for_selector(f"#bButtons:not(:has-text('{text}')):not(:has-text('Saving'))", timeout=5000)

        def b(name):
            return f'[data-b="{name}"]'

        # --- from the framework
        page.click('[data-act="b-new"]')
        page.fill("#bnTitle", "The Missing <b>Laptop</b>")
        page.fill("#bnSector", "Education")
        page.fill("#bnType", "Insider threat")
        page.fill("#bnOrg", "Kestrel College")
        page.screenshot(path=SHOTS / "builder-1-new.png")
        page.click("#bNew .primary")
        page.wait_for_selector("#bTitle")
        ID = "my-the-missing-b-laptop-b"
        check("a new exercise opens in the builder", page.inner_text("#bTitle") == "The Missing <b>Laptop</b>", page.inner_text("#bTitle"))
        made = pack(ID)
        check("it's a draft with its sector and incident type", made["draft"] and made["sector"] == "Education" and made["incident_type"] == "Insider threat", made)
        check("the organisation's name is filled in", "Kestrel College" in json.dumps(made) and "{organisation}" not in json.dumps(made))
        check("drafts can't be selected", ask("exercise/select", {"id": ID})["ok"] is False)
        check("drafts don't add a sector to the wizard", "Education" not in ask("setup/options")["sectors"])
        page.click('[data-act="b-ready"]')
        page.wait_for_selector("h2:text-is('To finish first')")
        check("an unfinished framework stays a draft", listed(ID)["draft"] and "Fill in" in page.inner_text("#view"))
        page.screenshot(path=SHOTS / "builder-2-check.png")

        # --- writing one from nothing
        page.click('[data-act="b-close"]')
        page.click('[data-act="b-new"]')
        page.fill("#bnTitle", "Quiet Night")
        page.check('[name="bnStart"][value="blank"]')
        page.click("#bNew .primary")
        page.wait_for_selector("#bTitle:text-is('Quiet Night')")
        ID = "my-quiet-night"
        page.fill(b("ex.duration_min"), "60")
        page.fill(b("ex.summary"), "A quiet night, until it isn't.")
        check("protected websites aren't offered", page.locator(b("site")).count() == 1, page.locator(b("site")).count())
        page.check(b("site"), force=True)
        go("people")
        for n, role in enumerate(("Exec", "Comms", "IT / Security")):
            page.click('[data-act="b-role-add"]')
            page.fill(b(f"role.{n}"), role)
            page.press(b(f"role.{n}"), "Tab")
        page.click('[data-act="b-who-add"]')
        page.fill(b("who.p01.name"), "Zoë Marsh (Night Manager)")
        page.press(b("who.p01.name"), "Tab")
        page.wait_for_function("document.querySelector('[data-b=\"who.p01.email\"]').value")
        check("a character's address is suggested", page.input_value(b("who.p01.email")).endswith("marsh@ripple.rpl"), page.input_value(b("who.p01.email")))
        page.fill(b("who.p01.email"), "zoe.marsh@ripple.rpl")
        page.click('[data-act="b-who-add"]')
        page.fill(b("who.p02.name"), "Jo Matthews")
        page.press(b("who.p02.name"), "Tab")
        page.wait_for_function("document.querySelector('[data-b=\"who.p02.email\"]').value")
        page.keyboard.type("typed")
        check("moving on with Tab keeps the cursor", page.input_value(b("who.p02.email")) == "typed", page.input_value(b("who.p02.email")))
        page.fill(b("who.p02.email"), "jo@herald.example")
        page.check(b("who.p02.reporter"))
        page.screenshot(path=SHOTS / "builder-3-people.png")

        go("files")
        with page.expect_file_chooser() as chooser:
            page.click('[data-act="b-upload"]')
        chooser.value.set_files([{"name": "door log.csv", "mimeType": "text/csv", "buffer": b"time,door\n"},
                                 {"name": "map.png", "mimeType": "image/png", "buffer": PNG},
                                 {"name": "hacked.html", "mimeType": "text/html", "buffer": b"<h1>Ours now</h1>"}])
        page.wait_for_function("document.querySelectorAll('.b-list li').length === 3")
        page.screenshot(path=SHOTS / "builder-4-files.png")

        go("timeline")
        page.click('[data-act="b-inj-add"]')
        page.fill(b("inj.0.title"), "Door alarm")
        page.select_option(b("inj.0.from"), "p01")
        page.check(b("inj.0.to_roles") + '[value="Comms"]', force=True)
        page.check(b("inj.0.to_roles") + '[value="IT Security"]', force=True)
        page.fill(b("inj.0.subject"), "Someone is in the building")
        page.fill(b("inj.0.body"), "The back door opened at 02:14.\nWho should I ring?")
        page.check(b("inj.0.attachments") + '[value="files/door log.csv"]', force=True)
        page.click(f'label:has({b("inj.0.part.files")})')
        with page.expect_file_chooser() as chooser:
            page.click('[data-act="b-upload"][data-into="inj.0.drop"]')
        chooser.value.set_files([{"name": "rota.txt", "mimeType": "text/plain", "buffer": b"Night: Zoe"}])
        page.wait_for_selector(b("inj.0.drop") + '[value="files/rota.txt"]:checked', state="attached")
        check("typing survives an upload", page.input_value(b("inj.0.subject")) == "Someone is in the building")
        check("the slide is written automatically", "A message for Comms and IT Security" in page.inner_text(".b-slide"), page.inner_text(".b-slide"))
        page.fill(b("inj.0.notes"), "Who takes charge?")
        page.locator(".inj-body").screenshot(path=SHOTS / "builder-5-inject.png")
        time.sleep(2.5)  # the panel's own refresh mustn't redraw a form in use
        check("the refresh leaves the form alone", page.input_value(b("inj.0.notes")) == "Who takes charge?")
        page.click('[data-tab="log"]')
        page.click('[data-tab="exercises"]')
        check("looking at another tab keeps the changes", page.input_value(b("inj.0.title")) == "Door alarm")

        page.click('[data-act="b-inj-add"]')
        page.fill(b("inj.1.title"), "The website is defaced")
        check("the next inject is ten minutes later", page.input_value(b("inj.1.at_min")) == "10")
        page.click(f'label:has({b("inj.1.part.email")})')
        page.click(f'label:has({b("inj.1.part.web")})')
        page.select_option(b("inj.1.web.0.site"), "aquaflow-water.rpl")
        page.select_option(b("inj.1.web.0.page"), "files/hacked.html")
        page.uncheck(b("inj.1.autoslide"))
        page.wait_for_selector(b("show.I02.title"))
        page.fill(b("show.I02.title"), "Something has changed on our website")
        page.select_option(b("show.I02.image_file"), "files/map.png")
        go("people")
        page.fill(b("role.2"), "Security")
        page.click('[data-act="b-ready"]')  # straight from the field, which redraws the page when it's left
        saved("Draft")
        check("a complete exercise is made available", page.inner_text("#bButtons").lower().startswith("ready"), page.inner_text("#view"))
        go("check")
        page.wait_for_selector("h2:text-is('Suggestions')")
        page.screenshot(path=SHOTS / "builder-6-ready.png")
        check("it suggests what every exercise should practise", "Nobody from the media" in page.inner_text("#view") and "situation report" in page.inner_text("#view"))
        made = pack(ID)
        check("renaming a role renames it in the injects", made["injects"][0]["to_roles"] == ["Comms", "Security"], made["injects"][0])
        check("an outside character keeps their address", made["personas"]["p02"] == {"name": "Jo Matthews", "email": "jo@herald.example", "reporter": True}, made["personas"])
        check("the mail domain isn't fixed in the exercise", made["personas"]["p01"]["email"] == "zoe.marsh@{domain}", made["personas"])
        check("the websites it needs are listed", made["sites"] == ["aquaflow-water.rpl"], made["sites"])
        check("nothing the builder uses for itself is saved", "_email" not in json.dumps(made) and "_files" not in json.dumps(made))
        deck = {s["id"]: s for s in json.loads((APP / "exercises" / ID / "slides.json").read_text())["slides"]}
        check("the automatic slide follows the renamed role", list(deck) == ["start", "I01", "I02", "debrief"] and deck["I01"]["title"] == "A message for Comms and Security", deck)

        # --- the public and the news
        go("timeline")
        page.click('[data-act="b-inj-add"]')
        page.fill(b("inj.2.title"), "People are talking")
        page.click(f'label:has({b("inj.2.part.email")})')
        page.click(f'label:has({b("inj.2.part.social")})')
        page.click(f'label:has({b("inj.2.part.news")})')
        check("a public inject's slide is written for it", "People are talking online" in page.inner_text(".b-slide"), page.inner_text(".b-slide"))
        page.click('[data-act="b-pub-add"][data-k="social"]')
        page.select_option(b("inj.2.social.1.site"), "linkup")
        for name, text in (("social.0.name", "Nell Baxter"), ("social.0.text", "x" * 281), ("social.1.name", "Rowan <i>Pike</i>"), ("social.1.text", "Who left the door open?"),
                           ("news.0.title", "Night visitor at gallery"), ("news.0.body", "One.\n\nTwo."), ("social.0.likes", "12")):
            page.fill(b("inj.2." + name), text)
        page.locator(".inj-body").screenshot(path=SHOTS / "builder-7-public.png")
        go("check")
        page.wait_for_selector("h2:text-is('To finish first')")
        check("a post that's too long for the site is pointed out", "can have 280 characters" in page.inner_text("#view"), page.inner_text("#view"))
        go("timeline")
        page.fill(b("inj.2.social.0.text"), "Did anyone hear the alarm last night?")
        page.click('[data-act="b-save"]')
        saved()
        made = pack(ID)["injects"][2]
        check("posts and stories are saved", made.get("social") == [{"site": "why", "name": "Nell Baxter", "text": "Did anyone hear the alarm last night?", "likes": 12},
              {"site": "linkup", "name": "Rowan <i>Pike</i>", "text": "Who left the door open?"}] and made["news"][0]["body"] == "One.\n\nTwo." and "subject" not in made, made)

        # --- running it
        page.click('[data-act="b-close"]')
        page.click(f'[data-act="ex-select"][data-id="{ID}"]')
        page.wait_for_selector("#bigClock")
        ask("participants/save", {"participants": [{"name": "Ana", "role": "Comms"}, {"name": "Ben", "role": "Security"}, {"name": "Cy", "role": "Exec"}]})
        r = [ask("inject/fire", {"id": i}) for i in ("I01", "I02")]
        check("its injects are sent", all(x["ok"] for x in r), r)
        mail = [email.message_from_bytes(p.read_bytes(), policy=email.policy.default) for p in (APP / "outbox").glob("*.eml")]
        check("the email has the right sender, people and attachment", len(mail) == 1 and mail[0]["From"].addresses[0].addr_spec == "zoe.marsh@ripple.rpl"
              and {a.username for a in mail[0]["To"].addresses} == {"ana", "ben"} and [a.get_filename() for a in mail[0].iter_attachments()] == ["door log.csv"], mail)
        check("the file reaches each role's folder", (APP / "sandbox/srv/ripple/shares/Security/rota.txt").exists())
        check("the uploaded page replaces the website", "Ours now" in (APP / "sandbox/var/www/html/aquaflow-water.rpl/index.html").read_text())
        page.click('[data-act="adhoc-post"]')
        page.fill("#apName", "Nell Baxter")
        page.fill("#apText", "Is the gallery open today?")
        page.click('[data-act="adhoc-public"]')
        page.wait_for_selector("#apText", state="detached")
        page.click('[data-act="adhoc-news"]')
        page.fill("#apTitle", "Gallery opens late")
        page.fill("#apText", "It opened at noon.")
        page.click('[data-act="adhoc-public"]')
        page.wait_for_selector("#apText", state="detached")
        public = "".join(p.read_text(encoding="utf-8") for p in (APP / "outbox").glob("*-public-*.json"))
        check("the facilitator can add a post and a story from the Run tab", "Is the gallery open today?" in public and "Gallery opens late" in public, public)
        ask("clock", {"action": "start"})
        now = ask(f"builder/open?id={ID}")
        change = lambda **more: dict({"id": ID, "revision": now["revision"], "exercise": now["exercise"], "slides": now["slides"], "ready": True}, **more)
        check("a running exercise can't be changed", ask("builder/save", change())["ok"] is False and ask("builder/delete", {"id": ID})["ok"] is False)
        ask("clock", {"action": "end"})
        now["exercise"]["summary"] = "Changed"
        check("an ended one can", ask("builder/save", change())["ok"])
        check("someone else's changes aren't overwritten", "Someone else" in ask("builder/save", change())["error"])

        # --- copying one that came with RIPPLE
        page.click('[data-tab="exercises"]')
        page.click('[data-act="b-copy"][data-id="water-ot-dosing"]')
        page.click("#bNew .primary")
        page.wait_for_selector("#bTitle:has-text('Murky')")
        copy = next(e["id"] for e in ask("status")["exercises"] if e["made_here"] and "Murky" in e["title"])

        def same(ex):
            """What the panel would make of it: a file on its own and one with settings are the same."""
            injects = [dict(i, to_roles=i.get("to_roles") or [], drop=[d if isinstance(d, dict) else {"file": d} for d in i.get("drop", [])]) for i in ex["injects"]]
            return {k: injects if k == "injects" else v for k, v in ex.items() if v and k not in ("title", "made_here", "draft")}

        check("a copy keeps everything", same(pack(copy)) == same(pack("water-ot-dosing")))
        page.click('[data-act="b-ready"]')
        saved("Draft")
        check("a copy is ready to use as it is", listed(copy)["draft"] is False and not listed(copy)["warnings"], listed(copy))
        check("and still has everything after a save", same(pack(copy)) == same(pack("water-ot-dosing")))
        r = ask("builder/save", dict(change(), id="water-ot-dosing"))
        check("the original can't be changed", "came with RIPPLE" in r["error"] and "came with RIPPLE" in ask("builder/delete", {"id": "water-ot-dosing"})["error"], r)

        # --- to a file and back
        page.click('[data-act="b-close"]')
        with page.expect_download() as d:
            page.click(f'a[href*="export?id={ID}"]')
        check("it saves to a file", d.value.suggested_filename == "quiet-night.ripple.zip", d.value.suggested_filename)
        file = d.value.path().read_bytes()
        with page.expect_file_chooser() as chooser:
            page.click('[data-act="b-import"]')
        chooser.value.set_files([{"name": "quiet-night.ripple.zip", "mimeType": "application/zip", "buffer": file}])
        page.wait_for_selector("h3:text-is('Quiet Night (2)')")
        check("a file adds the exercise, ready to use", listed("my-quiet-night-2")["draft"] is False)
        check("with all its files", (APP / "exercises/my-quiet-night-2/files/door log.csv").read_bytes() == b"time,door\n")
        page.screenshot(path=SHOTS / "builder-7-exercises.png", full_page=True)
        page.click('[data-act="b-edit"][data-id="my-quiet-night-2"]')
        page.click('[data-act="b-delete"]')
        page.wait_for_selector('[data-act="b-new"]')
        check("it can be deleted", listed("my-quiet-night-2") is None and not (APP / "exercises/my-quiet-night-2").exists())

        # --- a phone
        page.set_viewport_size({"width": 375, "height": 740})
        page.click(f'[data-act="b-edit"][data-id="{ID}"]')
        page.wait_for_selector("#bTitle")
        wide = []
        for step in ("about", "people", "files", "timeline", "slides", "check"):
            go(step)
            if step == "timeline":
                page.click(".inj-head")
                page.screenshot(path=SHOTS / "builder-8-phone.png")
            if page.evaluate("Math.max(...[...document.querySelectorAll('#view *')].map(e => e.getBoundingClientRect().right))") > 375:
                wide.append(step)
        check("every step fits a phone", not wide, wide)
        check("no page errors", not errors, errors)
        browser.close()

    # --- files made to cause trouble. The panel runs as root, so nothing may land outside the exercise.
    before = sorted(p.relative_to(TMP) for p in TMP.rglob("*") if "exercises" not in p.parts)
    nasty = {"title": "Nasty\r\nBcc: x@y.z", "duration_min": 10, "roles": ["../../../etc", "Exec"], "personas": {"a": {"name": "A\nB", "email": "a@b.example"}},
             "injects": [{"id": "I01", "title": "x", "at_min": 0, "from": "a", "to_roles": ["../../../etc"], "subject": "s\nBcc: me@x.example", "body": "b",
                          "drop": [{"file": "files/a.txt", "as": "../../../../escaped.txt"}], "notes": "n"}]}
    r = ask("builder/import", raw=zipped(**{"exercise.json": nasty, "../../escaped.txt": "x", "files/a.txt": "a", "/abs.txt": "x", "slides.json": "{}"}))
    check("an awkward file is made safe", r["ok"], r)
    bad = pack(r["id"])
    check("roles, names and headers can't hold paths or line breaks", "/" not in "".join(bad["roles"]) and "\n" not in bad["title"] + bad["injects"][0]["subject"]
          and bad["injects"][0]["drop"][0]["as"] == "escaped.txt", bad)
    after = sorted(p.relative_to(TMP) for p in TMP.rglob("*") if "exercises" not in p.parts)
    check("nothing is written outside the exercise", before == after and not (APP / "escaped.txt").exists(), set(after) - set(before))
    ask("exercise/select", {"id": r["id"]})
    ask("inject/fire", {"id": "I01"})
    check("nor when it's run", not [p for p in TMP.rglob("escaped.txt") if "shares" not in p.parts and "exercises" not in p.parts])
    # A pack put on the server by hand hasn't been through the builder
    hand = APP / "exercises/by-hand"
    (hand / "files").mkdir(parents=True)
    (hand / "files/a.txt").write_text("a")
    (hand / "exercise.json").write_text(json.dumps(nasty))
    ask("exercise/reload", {})
    ask("exercise/select", {"id": "by-hand"})
    ask("inject/fire", {"id": "I01"})
    out = [p for p in TMP.rglob("escaped.txt") if "shares" not in p.parts and "exercises" not in p.parts]
    check("a hand-made exercise can't leave the shared folders either", not out, out)

    bomb = zipped(**{"exercise.json": {"title": "Big", "injects": []}, "files/big.bin": b"\0" * (56 * 1024 * 1024)})
    for name, data, says in (("not a zip", b"hello", "isn't an exercise file"), ("a zip of something else", zipped(**{"a.txt": "a"}), "no exercise"),
                             ("one that unpacks too big", bomb, "too big"), ("broken JSON", zipped(**{"exercise.json": "{"}), "can't be read"),
                             ("a list", zipped(**{"exercise.json": "[]"}), "isn't an exercise"),
                             ("repeated ids", zipped(**{"exercise.json": {"title": "x", "injects": [{"id": "a"}, {"id": "a"}]}}), "same id")):
        r = ask("builder/import", raw=data)
        check(f"refused: {name}", not r["ok"] and says in r["error"], r)
    odd = zipped(**{"exercise.json": {"title": 5, "roles": "Exec", "personas": [1], "injects": [None, "x", {"to_roles": 7, "web": [3], "at_min": "NaN"}]}})
    r = ask("builder/import", raw=odd)
    check("odd values become a draft to finish", r["ok"] and r["draft"] and ask("status")["exercises"], r)
    r = ask("builder/import", raw=zipped(**{"My folder/exercise.json": {"title": "In a folder"}, "My folder/files/a.txt": "a", "__MACOSX/x": "x", "My folder/.DS_Store": "x"}))
    check("a zipped folder works too", r["ok"] and [f["path"] for f in ask(f"builder/open?id={r['id']}")["files"]] == ["files/a.txt"], r)
    check("no half-made exercises are left behind", not list((APP / "exercises").glob(".new-*")))

    r = ask(f"builder/upload?id={ID}&name=..%2F..%2Fup.html", raw=b"<script>alert(1)</script>")
    check("an upload stays in the exercise", r["path"] == "files/up.html", r)
    status, headers, _ = call(f"builder/file?id={ID}&path=files/up.html&view=1")
    check("an uploaded page is only ever downloaded", status == 200 and headers["Content-Disposition"].startswith("attachment") and "sandbox" in headers["Content-Security-Policy"], dict(headers))
    check("other files can't be read", call(f"builder/file?id={ID}&path=../../config.json")[0] == 400 and call(f"builder/file?id={ID}&path=exercise.json")[0] == 400)
    check("a request from another site is refused", call(f"builder/upload?id={ID}&name=a", raw=b"a", headers={"X-Ripple": "0"})[0] == 400)
finally:
    process.terminate()
    process.wait()
    shutil.rmtree(TMP)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
