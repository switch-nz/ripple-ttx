#!/usr/bin/env python3
"""Prints team sheets, opens one online with a team's code, and checks no team can see another's.

    python3 apps/control-panel/tests/team_sheets.py

Needs Playwright and Chrome. Changes nothing outside a temporary folder. Leaves pictures and a PDF there to look at.
"""
import json, pathlib, re, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve()
SRC, LOOKS = HERE.parent.parent / "src", HERE.parents[2] / "wordpress-sites"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ripple-team-sheets-"))
PASSWORD = "facilitator-1"
sys.path.insert(0, str(SRC))
sys.dont_write_bytecode = True
import ripple_panel, team_sheets  # noqa: E402
failed = 0

PEOPLE = [{"name": n, "email": f"{n.split()[0].lower()}@ripple.rpl", "role": r, "password": f"pw-{n.split()[0].lower()}-7788"} for n, r in
          (("Aroha Smith", "Exec"), ("Ben Ng", "IT Security"), ("Chris <b>Ward</b>", "OT Engineering"), ("Dana Fox", "Comms"), ("Eli Stone", "Legal & Risk"),
           ("Fay Control", "White Cell"))]


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def start(port):
    app = TMP / str(port)
    shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
    (app / "config.json").write_text(json.dumps({"white_cell_address": "facilitator@ripple.rpl", "slides_url": "http://127.0.0.1:9", "site_looks_dir": str(LOOKS),
                                                 "sheets_url": f"http://127.0.0.1:{port}/team",
                                                 "websites": ["why | http://why.rpl | /var/www/why | /etc/nginx/sites-available/why.rpl"]}))
    for host in ("aquaflow-water.rpl", "why.rpl", "things.rpl", "viruspartial.rpl"):  # pretend these are installed
        for folder in ("available", "enabled"):
            (app / f"sandbox/etc/nginx/sites-{folder}").mkdir(parents=True, exist_ok=True)
            (app / f"sandbox/etc/nginx/sites-{folder}" / host).write_text(f"server {{ listen 80; server_name {host}; }}")
    site = app / "sandbox/var/www/html/aquaflow-water.rpl"
    site.mkdir(parents=True)
    (site / ".ripple-site.json").write_text('{"title": "AquaFlow Water Services", "kind": "organisation"}')
    (app / "sandbox/var/www/why").mkdir()
    main = app / "ripple_panel.py"
    subprocess.run([sys.executable, str(main), "--set-password-stdin"], input=PASSWORD, text=True, check=True, stdout=subprocess.DEVNULL)
    process = subprocess.Popen([sys.executable, str(main), "--dry-run", "--host", "127.0.0.1", "--port", str(port)], cwd=app, stdout=subprocess.DEVNULL)
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return process
        except OSError:
            time.sleep(.1)
    sys.exit("The panel did not start")


def sign_in(browser, port):
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.set_default_timeout(10000)
    page.goto(f"http://127.0.0.1:{port}/")
    page.fill("#loginUser", "ripple")
    page.fill("#loginPw", PASSWORD)
    page.click("#loginBtn")
    page.wait_for_selector("#tabs button")
    post = lambda path, body: page.evaluate("""async ([p, b]) => (await fetch(p, {method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)})).json()""", [path, body])
    post("api/participants/save", {"participants": PEOPLE})
    return page, post


def file_shares(browser):
    """A rehearsal has no file share login, so this gives the panel one."""
    (TMP / "shares").mkdir()
    (TMP / "shares/config.json").write_text(json.dumps({"exercises_dir": str(SRC / "exercises"), "site_looks_dir": str(LOOKS), "sheets_url": "http://team.rpl",
                                                        "white_cell_address": "facilitator@ripple.rpl"}))
    ripple_panel.BASE = TMP / "shares"  # a rehearsal writes its sandbox here
    P = ripple_panel.Panel(TMP / "shares/config.json", True)
    P.logins = lambda: [{"label": "File shares", "text": r"\\ripple.rpl\<share> user participant / everyones-1"}]
    files = lambda: {t["id"]: [x for x in t["places"] if x["kind"] == "files"] for t in P.sheets.teams_access()}
    check("one group gets the shared folder and login", [(x["url"], x["username"], x["password"]) for x in files()[""]]
          == [(r"\\ripple.rpl\team", "participant", "everyones-1")], files())
    P.state["teams"] = [{"id": t, "name": t.title(), "password": f"only-{t}"} for t in ("green", "red")]
    got = files()
    check("each team gets its own folders and login", all([x["url"] for x in got[t]] == [rf"\\ripple.rpl\{t}", rf"\\ripple.rpl\{t}-injects"]
          and (got[t][0]["username"], got[t][0]["password"]) == (f"team-{t}", f"only-{t}") for t in got), got)
    check("and the sheet says nobody else can open them", all("Only your team can open these" in x["note"] for t in got for x in got[t]))
    P.state["participants"] = [{"name": "" if r == "Exec" else r, "role": r, "email": f"{r.lower()}@green.ripple.rpl", "password": "x", "team": "green"} for r in ("Comms", "Exec")]
    sheet = P.sheets.print_page("green")[0]
    check("mailboxes for roles are listed without names", "Your team's mailboxes" in sheet and "<th>Name</th>" not in sheet and "Share these out" in sheet)
    P.state["participants"][0]["name"] = "Dana Fox"
    sheet = P.sheets.print_page("green")[0]
    check("with a person among them, names are shown", "<th>Name</th>" in sheet and "Dana Fox" in sheet and "exec@green.ripple.rpl" in sheet)
    # A server with everything installed, six mailboxes and a note
    place = lambda kind, label, url, login="", note="", manage="": {"kind": kind, "label": label, "url": url, "username": login, "password": login and "abcd-efgh-jkmn",
                                                                    "note": note, "manage": manage}
    wifi = P.sheets.teams_access()[0]["places"][0]
    check("the Wi-Fi details come first", (wifi["url"], wifi["password"]) == ("RIPPLE", "rippleripple"), wifi)
    P.cfg["wifi_name"] = ""
    check("and are left out when there's no Wi-Fi", all(x["kind"] != "wifi" for x in P.sheets.teams_access()[0]["places"]))
    places = [wifi, place("website", "Your organisation's website", "http://green.northgrid-energy.rpl", "team-green",
                    "Publish news and change any page. News in the Alerts category shows on every page.", "http://green.northgrid-energy.rpl/wp-admin"),
              place("email", "Email", "http://mail.rpl"), *got["green"], place("other", "Follow the slides", "http://ripple.rpl/audience")]
    places += [place("social", "Social media", f"http://{s}.rpl", "northgrid_energy_green",
                     "Your team's account. Every team uses these sites, and can see and answer what you post.") for s in ("why", "fakebook", "linkup")]
    places += [place("other", label, url) for label, url in (("News", "http://things.rpl"), ("Check a suspicious file", "http://viruspartial.rpl"), ("Decode and convert data", "http://cyberchef.rpl"))]
    boxes = [{"name": r, "role": r, "email": f"{r.lower()}@green.ripple.rpl", "password": "abcd-efgh-jkmn"} for r in ("Exec", "Security", "Operations", "Comms", "Legal", "Finance")]
    P.sheets.teams_access = lambda: [{"id": "green", "name": "Green", "people": boxes, "places": places}]
    P.state["sheets_online"], P.state["sheets_note"] = True, "Bring a laptop and your badge.\nWe start at 9.30 in the Harbour Room."
    P.select_exercise("energy-dark-grid")
    page = browser.new_page()
    page.set_content(P.sheets.print_page()[0])
    page.wait_for_timeout(300)
    text = page.inner_text(".website")
    check("where and how to sign in to the website stands on its own", all(x in text for x in ("Sign in to manage it", "green.northgrid-energy.rpl/wp-admin", "team-green", "abcd-efgh-jkmn")), text)
    for size in ("A4", "Letter"):
        n = len(re.findall(rb"/Type\s*/Page\b", page.pdf(path=TMP / f"full-{size}.pdf", format=size)))
        check(f"a sheet with everything on it fits one {size} page", n == 1, n)
    check("the login everyone shares isn't on a team's sheet", "everyones-1" not in str(got) and "participant" not in str(got))


def one_team(browser):
    port = 8187
    page, post = sign_in(browser, port)
    page.click('[data-tab="sheets"]')
    page.wait_for_selector("text=Choose an exercise and the sheets")
    check("without an exercise there is still a sheet", "Team sheet" in page.request.get(f"http://127.0.0.1:{port}/api/sheets/print").text())
    post("api/exercise/select", {"id": "water-ot-dosing"})
    page.wait_for_selector("text=styled for AquaFlow Water Services")
    page.fill("#tsNote", "Wi-Fi: RIPPLE\nPassword: <i>drip-drop</i>")
    page.wait_for_timeout(2500)  # the panel refreshes itself meanwhile
    check("a note being typed is kept", "drip-drop" in page.input_value("#tsNote"))
    page.click('[data-act="ts-note"]')
    page.wait_for_selector("text=Note saved")
    with page.expect_popup() as p:
        page.click("text=View and print")
    sheet = p.value
    sheet.wait_for_selector(".sheet")
    text = sheet.inner_text("body")
    check("it has the people, logins and addresses", all(x in text for x in ("Ben Ng", "ben@ripple.rpl", "pw-ben-7788", "aquaflow-water.rpl", "why.rpl", "things.rpl",
          "viruspartial.rpl", "mail.rpl", "ripple.rpl/audience", "facilitator@ripple.rpl", "AquaFlow Water Services")), text)
    check("it leaves out what isn't installed, and suppliers", not re.search("fakebook|kestrel", text), text)
    check("it leaves out the facilitators", "Fay" not in text and "pw-fay" not in text)
    check("names and notes are shown as typed", "<b>Ward</b>" in text and "<i>drip-drop</i>" in text)
    check("the organisation's colours are used", sheet.evaluate("getComputedStyle(document.querySelector('header')).backgroundColor") == "rgb(7, 63, 89)")
    check("and its lettering", sheet.evaluate("document.fonts.ready.then(() => document.fonts.check('16px head') && [...document.fonts].some(f => f.status === 'loaded'))"))
    check("with the online page off there's no code", sheet.locator(".online").count() == 0)
    page.locator(".switch:has(#tsOnline)").click()
    page.wait_for_selector("text=Teams can open their sheets")
    page.screenshot(path=TMP / "tab.png")
    return post


def two_teams(browser):
    port = 8188
    page, post = sign_in(browser, port)
    post("api/exercise/select", {"id": "water-ot-dosing"})
    # Two teams, made on the Participants tab. One of the facilitators' own is left without a team
    page.on("dialog", lambda d: d.accept())
    page.click('[data-tab="participants"]')
    for name in ("Blue", "Green", "Red"):
        page.fill("#teamNew", name)
        page.press("#teamNew", "Enter")
        page.wait_for_selector(f'[data-act="team-del"][data-id="{name.lower()}"]')
    page.click('[data-act="team-del"][data-id="green"]')
    page.wait_for_selector('[data-act="team-del"][data-id="green"]', state="detached")
    page.click('[data-act="p-bulk"]')
    page.fill("#bulkTxt", "\n".join(f"{p['name']} {t}, {p['name'].split()[0]}.{t}, {p['role']}, {p['password']}-{t}, {t}" for t in ("Blue", "Red") for p in PEOPLE[:5]))
    page.check("#bulkReplace")
    page.click('[data-act="bulk-go"]')
    page.select_option('[data-pi="1"][data-pf="team"]', "")
    page.click('[data-act="p-save"]')
    page.wait_for_selector("text=One person isn't in a team")
    page.select_option('[data-pi="1"][data-pf="team"]', "blue")
    page.click('[data-act="p-save"]')
    page.wait_for_selector("text=One person isn't in a team", state="detached")
    check("people get their team's address", "ben.blue@blue.ripple.rpl" == page.input_value('[data-pi="1"][data-pf="email"]'))
    page.screenshot(path=TMP / "teams.png", full_page=True)
    shared = {t["id"]: t["password"] for t in page.request.get(f"http://127.0.0.1:{port}/api/status").json()["teams"]}
    # Sending to one team, and seeing one team's websites
    page.click('[data-tab="run"]')
    page.click(".inj-head >> nth=0")
    page.click('.inj-body [data-team="blue"]')
    page.wait_for_selector("text=Send to the rest")
    page.screenshot(path=TMP / "run.png")
    page.click('[data-tab="websites"]')
    page.click('.filters >> text=Red')
    check("the Websites tab shows one team's sites", all(h.startswith("http://red.") for h in page.locator(".web-url").all_inner_texts()) and page.locator(".web-url").count() == 1)
    page.screenshot(path=TMP / "websites.png")
    page.click('[data-tab="reset"]')
    page.select_option("#resetTeam", "red")
    page.wait_for_selector("text=Empty Red's mailboxes")
    page.screenshot(path=TMP / "reset.png")
    base = f"http://127.0.0.1:{port}/team/"
    codes = {t["id"]: t["code"] for t in page.request.get(f"http://127.0.0.1:{port}/api/sheets").json()["teams"]}
    check("each team has its own code", len(set(codes.values())) == 2, codes)

    visitor = browser.new_context(viewport={"width": 1100, "height": 900})
    v = visitor.new_page()
    v.set_default_timeout(10000)
    v.goto(base)
    check("closed until the facilitator opens it", "aren't open yet" in v.inner_text("body"))
    v.goto(base + codes["blue"])
    check("even with the right code", v.locator(".sheet").count() == 0 and "pw-" not in v.content())
    post("api/sheets", {"online": True})
    v.goto(base)
    v.screenshot(path=TMP / "code.png")
    check("the first page gives nothing away", not re.search("blue|red team|aquaflow|pw-", v.inner_text("body"), re.I))
    v.fill("#code", "wrong-code")
    v.click("text=Open >> nth=-1")
    v.wait_for_selector("[role=alert]")
    check("a wrong code opens nothing", v.locator(".sheet").count() == 0)
    v.fill("#code", " " + codes["blue"].upper().replace("-", " "))
    v.click("form button")
    v.wait_for_selector(".sheet")
    check("a code works in capitals, without the dash", v.locator("h1").inner_text() == "Blue team")
    check("one team never sees another's details", shared["blue"] in v.content() and not re.search(r"team-red|@red\.|7788-Red|" + shared["red"] + "|" + codes["red"], v.content()))
    v.reload()
    check("it stays open", v.locator(".sheet").count() == 1)
    phone = browser.new_context(viewport={"width": 390, "height": 800}, device_scale_factor=2, is_mobile=True)
    f = phone.new_page()
    f.goto(base + codes["red"])
    f.wait_for_selector(".sheet")
    check("scanning the square opens the right team, and hides the code from the address bar", f.locator("h1").inner_text() == "Red team" and f.url == base, f.url)
    check("nothing is cut off on a phone", f.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    f.screenshot(path=TMP / "phone.png", full_page=True)
    for path in ("api/status", "api/sheets", "api/sheets/print"):
        check(f"a team can't read {path}", v.request.get(f"http://127.0.0.1:{port}/{path}").status == 401)

    page.goto(f"http://127.0.0.1:{port}/api/sheets/print")
    check("all sheets are printed, one for each team", page.locator(".sheet h1").all_inner_texts() == ["Blue team", "Red team"])
    check("with their code and square", page.locator(".online svg").count() == 2 and codes["red"] in page.locator(".sheet").nth(1).inner_text())
    page.screenshot(path=TMP / "sheet.png", full_page=True)
    for size in ("A4", "Letter"):
        pdf = page.pdf(path=TMP / f"{size}.pdf", format=size, print_background=False)
        check(f"each sheet fits one {size} page", len(re.findall(rb"/Type\s*/Page\b", pdf)) == 2, len(re.findall(rb"/Type\s*/Page\b", pdf)))
    page.goto(f"http://127.0.0.1:{port}/api/sheets/print?team=red")
    check("one team can be printed alone", page.locator(".sheet h1").all_inner_texts() == ["Red team"])
    page.goto(f"http://127.0.0.1:{port}/")

    v.click("text=Close this sheet")
    v.wait_for_selector("#code")
    check("a shared computer can close the sheet", v.locator(".sheet").count() == 0)
    post("api/sheets", {"new_codes": True})
    f.reload()
    check("new codes close sheets that are open", f.locator(".sheet").count() == 0)
    state = lambda: json.loads((TMP / str(port) / "state.json").read_text())["sheet_codes"]
    check("the codes are kept for a restart", set(state()) == {"blue", "red"} and state() != codes)


procs = [start(8187), start(8188)]
try:
    check("square codes hold every address that fits", all(team_sheets.qr_matrix("x" * n) for n in (10, 42, 78, 106)) and not team_sheets.qr_matrix("x" * 107))
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome")
        file_shares(chrome)
        one_team(chrome)
        two_teams(chrome)
        chrome.close()
finally:
    for p in procs:
        p.terminate()
print(f"\nPictures are in {TMP}")
print("All checks passed." if not failed else f"{failed} failed.")
sys.exit(bool(failed))
