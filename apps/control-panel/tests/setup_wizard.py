#!/usr/bin/env python3
"""The first-start wizard in a real browser, against a rehearsal (dry-run) panel.

    python3 apps/control-panel/tests/setup_wizard.py

Needs Playwright and Chrome. Changes nothing on this computer.
"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp())
SHOTS = pathlib.Path(tempfile.gettempdir())
FIRST, CHOSEN = "ripple", "my own password"  # every new server starts with the first
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def start(port, packs=(), **settings):
    """A new server's panel, with the water exercise and extra packs of (folder, sector, incident type)."""
    app = TMP / str(port)
    shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
    for pack in (app / "exercises").iterdir():
        if pack.name != "water-ot-dosing":
            shutil.rmtree(pack)
    for folder, sector, incident in packs:
        (app / "exercises" / folder).mkdir()
        (app / "exercises" / folder / "exercise.json").write_text(json.dumps(
            {"title": f"Test {folder}", "sector": sector, "incident_type": incident, "injects": [{"id": "I01", "title": "Test"}]}))
    (app / "config.json").write_text(json.dumps(dict({"setup_done": False, "setup_command": "ripple-setup-apply"}, **settings)))
    panel = [sys.executable, str(app / "ripple_panel.py")]
    subprocess.run(panel + ["--set-password-stdin"], input=FIRST, text=True, check=True)
    process = subprocess.Popen(panel + ["--dry-run", "--host", "127.0.0.1", "--port", str(port)], stdout=subprocess.DEVNULL)
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return app, process
        except OSError:
            time.sleep(.1)
    sys.exit("The panel did not start")


def websites(app, *hosts):
    """Pretend that these websites are installed. The last one starts switched off."""
    root = app / "sandbox"
    for folder in ("available", "enabled"):
        (root / f"etc/nginx/sites-{folder}").mkdir(parents=True, exist_ok=True)
    for host, kind in hosts:
        (root / "var/www/html" / host).mkdir(parents=True)
        (root / "var/www/html" / host / ".ripple-site.json").write_text(json.dumps({"title": host.split(".")[0].title(), "kind": kind, "about": "A test"}))
        conf = root / "etc/nginx/sites-available" / host
        conf.write_text(f"server {{ listen 80; server_name {host}; }}")
        if (host, kind) != hosts[-1]:
            (root / "etc/nginx/sites-enabled" / host).symlink_to(conf)


def switched_on(app):
    return sorted(p.name for p in (app / "sandbox/etc/nginx/sites-enabled").iterdir())


def config(app):
    return json.loads((app / "config.json").read_text())


def finish(page, **answers):
    """Sends answers straight to the server, as something other than the wizard could."""
    return page.evaluate("""async a => (await fetch('api/setup/finish', {method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(a)})).json()""", answers)


def sign_in(page, port, password, username="ripple"):
    page.goto(f"http://127.0.0.1:{port}/")
    page.fill("#loginUser", username)
    page.fill("#loginPw", password)
    page.click("#loginBtn")


def step(page, heading):
    page.wait_for_selector(f"#setupView h1:text-is(\"{heading}\")", timeout=5000)


def problem(page):
    return page.inner_text(".problem")


running = []
try:
    one, p1 = start(8191)
    running.append(p1)
    many, p2 = start(8192, packs=[("grid", "Energy", "Ransomware"), ("insider", "Energy", "Insider threat"), ("general", "", ""), ("broken-sector", "Ports", "Flood")])
    running.append(p2)
    (many / "exercises" / "broken-sector" / "exercise.json").write_text("not json")
    grid = many / "exercises" / "grid" / "exercise.json"
    grid.write_text(json.dumps(dict(json.loads(grid.read_text()), sites=["grid.rpl", "meters.rpl"])))
    websites(many, ("aquaflow-water.rpl", "organisation"), ("grid.rpl", "organisation"), ("meters.rpl", "supplier"), ("made-here.rpl", "own"), ("leak.rpl", "criminal"))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        context = browser.new_context(timezone_id="Pacific/Auckland", viewport={"width": 1100, "height": 800})
        page, errors = context.new_page(), []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # --- a new server with one sector
        other = browser.new_context().new_page()   # someone else who read the password off the screen
        sign_in(other, 8191, FIRST)
        step(other, "Welcome to RIPPLE")
        other.click("text=Do this later")
        check("the wizard can wait", other.is_visible("#appView") and not other.is_visible("#setupView"))
        try:
            urllib.request.urlopen("http://127.0.0.1:8191/api/setup/options")
            check("the wizard needs a sign-in", False)
        except urllib.error.HTTPError as e:
            check("the wizard needs a sign-in", e.code == 401, e.code)

        sign_in(page, 8191, FIRST)
        step(page, "Welcome to RIPPLE")
        page.screenshot(path=SHOTS / "setup-1.png")
        page.fill('[data-w="password"]', "short")
        page.click("text=Next")
        check("a short password is refused", "8 characters" in problem(page), problem(page))
        page.fill('[data-w="password"]', CHOSEN)
        page.fill('[data-w="password2"]', CHOSEN + "x")
        page.click("text=Next")
        check("passwords must match", "match" in problem(page), problem(page))
        page.fill('[data-w="password2"]', CHOSEN)
        page.fill('[data-w="username"]', "Tim")
        page.press('[data-w="password2"]', "Enter")

        step(page, "What sector are you in?")
        check("only sectors with an exercise are offered", page.locator('[name="sector"]').count() == 2)
        check("the only sector is suggested", page.is_checked('[value="Water"]'))
        page.screenshot(path=SHOTS / "setup-2.png")
        page.click("text=Next")

        step(page, "What kind of incident?")
        page.click("text=Next")
        check("a kind of incident must be chosen", "Choose one" in problem(page), problem(page))
        page.check('[value="Control system attack"]')
        page.click("text=Next")

        step(page, "Basic settings")
        check("the browser's time zone is suggested", page.input_value('[data-w="time_zone"]') == "Pacific/Auckland")
        check("a file share password is suggested", len(page.input_value('[data-w="share_password"]')) >= 8)
        page.fill('[data-w="share_password"]', "has a space")
        page.click("text=Next")
        check("a file share password with a space is refused", "no spaces" in problem(page), problem(page))
        page.fill('[data-w="share_password"]', "Shared-files-1")
        page.fill('[data-w="platform_name"]', "Tom & <b>Jo</b>")
        check("the usual Wi-Fi details are filled in", page.input_value('[data-w="wifi_name"]') == "RIPPLE" and page.input_value('[data-w="wifi_password"]') == "rippleripple")
        page.fill('[data-w="wifi_password"]', "short")
        page.click("text=Next")
        check("a short Wi-Fi password is refused", "Wi-Fi password" in problem(page), problem(page))
        page.fill('[data-w="wifi_password"]', "harbour-room-9")
        page.screenshot(path=SHOTS / "setup-3.png")
        page.click("text=Next")

        step(page, "Check your answers")
        page.click("text=Back")
        check("going back keeps the answers", page.input_value('[data-w="platform_name"]') == "Tom & <b>Jo</b>")
        page.click("text=Next")
        page.screenshot(path=SHOTS / "setup-4.png")
        check("nothing has changed yet", config(one)["setup_done"] is False)
        page.click("text=Finish")
        step(page, "RIPPLE is set up")
        page.screenshot(path=SHOTS / "setup-5.png")
        check("the last page says how to set the router", "harbour-room-9" in page.inner_text("#setupView"))
        check("the sector's only exercise is chosen", "Murky Waters" in page.inner_text("#setupView"))
        saved = config(one)
        check("the answers are saved", saved["setup_done"] and saved["sector"] == "Water" and saved["incident_type"] == "Control system attack", saved)
        check("the file share password isn't kept in the panel's settings", "Shared-files-1" not in json.dumps(saved))
        page.click("text=Open the control panel")
        check("the name is shown as typed", page.inner_text("#brandword") == "Tom & <b>Jo</b>", page.inner_text("#brandword"))
        check("everyone else is signed out", other.evaluate("async () => (await fetch('api/status')).status") == 401)
        sign_in(other, 8191, FIRST)
        other.wait_for_selector(".toast.err")
        check("the first password stops working", other.is_visible("#loginView"))
        sign_in(other, 8191, CHOSEN)
        other.wait_for_selector(".toast.err")
        check("so does the first username", other.is_visible("#loginView"))
        sign_in(other, 8191, CHOSEN, "tim")
        other.wait_for_selector("#appView:not(.hidden)")
        check("the wizard opens only once", not other.is_visible("#setupView"))

        # --- running it again
        page.click('[data-tab="settings"]')
        page.click('[data-act="setup-again"]')
        step(page, "What sector are you in?")
        page.click("text=Cancel")
        check("it can be opened again, and cancelled", page.is_visible("#appView"))
        r = finish(page, platform_name="RIPPLE", sector="", password="a new password")
        third = browser.new_context().new_page()
        sign_in(third, 8191, CHOSEN, "Tim")
        third.wait_for_selector("#appView:not(.hidden)", timeout=5000)
        check("running it again never changes the password", r["ok"], r)
        for bad, answers in (("sector", {"sector": "Nonsense"}), ("incident", {"incident_type": "Nonsense"}), ("time zone", {"time_zone": "../../etc/passwd"}),
                             ("name", {"platform_name": " "}), ("share password", {"share_password": "two\nlines here"}), ("Wi-Fi password", {"wifi_password": "short"}), ("Wi-Fi name", {"wifi_name": "x" * 33})):
            r = finish(page, **dict({"platform_name": "RIPPLE", "sector": ""}, **answers))
            check(f"a bad {bad} is refused", r["ok"] is False, r)

        # --- several sectors, on a phone
        phone = browser.new_context(viewport={"width": 375, "height": 740}).new_page()
        phone.on("pageerror", lambda e: errors.append(str(e)))
        sign_in(phone, 8192, FIRST)
        step(phone, "Welcome to RIPPLE")
        phone.evaluate("""fetch('api/exercise/reload', {method: 'POST', headers: {'X-Ripple': '1'}, body: '{}'})""")
        phone.reload()
        step(phone, "Welcome to RIPPLE")
        fits = lambda: phone.evaluate("document.documentElement.scrollWidth <= 375")
        check("fits a phone", fits())
        phone.fill('[data-w="username"]', "sam")
        phone.click("text=Next")
        check("a new username needs a new password", "password too" in problem(phone), problem(phone))
        phone.fill('[data-w="username"]', "ripple")
        phone.click("text=Next")
        step(phone, "What sector are you in?")
        names = [i.get_attribute("value") for i in phone.locator('[name="sector"]').all()]
        check("an exercise adds its sector, a broken one doesn't", names == ["Energy", "Water", ""], names)
        phone.click("text=Next")
        check("with several sectors, one must be chosen", "Choose one" in problem(phone), problem(phone))
        phone.check('[value="Energy"]')
        phone.screenshot(path=SHOTS / "setup-6.png", full_page=True)
        check("sectors fit a phone", fits())
        phone.click("text=Next")
        step(phone, "What kind of incident?")
        kinds = lambda: [i.get_attribute("value") for i in phone.locator('[name="incident_type"]').all()]
        check("only the sector's kinds of incident are offered", kinds() == ["Insider threat", "Ransomware", ""], kinds())
        check("incidents fit a phone", fits())
        phone.check('[value="Ransomware"]')
        phone.click("text=Back")
        phone.check('[value="Water"]')
        phone.click("text=Next")
        check("changing the sector clears an incident it doesn't have", kinds() == ["Control system attack", ""]
              and not phone.locator('[name="incident_type"]:checked').count(), kinds())
        phone.click("text=Back")
        phone.check('[value="Energy"]')
        phone.click("text=Next")
        phone.check('[value=""]')
        phone.click("text=Next")
        step(phone, "Which websites do you need?")
        ticked = lambda: sorted(i.get_attribute("data-wsite") for i in phone.locator("[data-wsite]:checked").all())
        check("the exercises' websites are ticked, and your own", ticked() == ["grid.rpl", "made-here.rpl", "meters.rpl"], ticked())
        phone.screenshot(path=SHOTS / "setup-7.png", full_page=True)
        check("websites fit a phone", fits())
        phone.uncheck('[data-wsite="meters.rpl"]')
        phone.click("text=Next")
        step(phone, "Basic settings")
        phone.click("text=Back")
        check("going back keeps the websites you chose", ticked() == ["grid.rpl", "made-here.rpl"], ticked())
        phone.click("text=Next")
        check("no website has changed yet", "leak.rpl" not in switched_on(many) and "aquaflow-water.rpl" in switched_on(many), switched_on(many))
        phone.select_option('[data-w="time_zone"]', "UTC")
        phone.click("text=Next")
        phone.click("text=Finish")
        step(phone, "RIPPLE is set up")
        check("only the chosen websites are on", switched_on(many) == ["grid.rpl", "made-here.rpl"], switched_on(many))
        check("with several suitable exercises, none is chosen", "Choose an exercise" in phone.inner_text("#setupView"))
        check("the last page fits a phone", fits())
        phone.click("text=Open the control panel")
        check("a panel that kept the first login keeps asking for a new one", "starting login" in phone.inner_text("#defaultLogin"))
        check("the reminder fits a phone", phone.evaluate("document.querySelector('#defaultLogin .btn').getBoundingClientRect().right <= 375"))
        phone.click('[data-tab="exercises"]')
        cards = lambda: phone.locator(".ex-card h3").all_inner_texts()
        check("other sectors' exercises are put aside", "Test grid" in cards() and "Test general" in cards()
              and not any("Murky" in c for c in cards()), cards())
        phone.select_option('[data-exfilter="sector"]', "")
        check("and can be shown", any("Murky" in c for c in cards()), cards())
        phone.select_option('[data-exfilter="incident_type"]', "Insider threat")
        check("exercises can be narrowed to one kind of incident", "Test insider" in cards() and "Test grid" not in cards(), cards())
        check("the exercise lists fit a phone", phone.evaluate("[...document.querySelectorAll('[data-exfilter], .ex-card')].every(e => e.getBoundingClientRect().right <= 375)"))
        # --- the Websites tab, and exercises switching sites
        phone.select_option('[data-exfilter="incident_type"]', "")
        phone.locator(".ex-card", has_text="Test grid").locator('[data-act="ex-select"]').click()
        phone.wait_for_selector(".toast")
        check("choosing an exercise turns on its websites", switched_on(many) == ["grid.rpl", "made-here.rpl", "meters.rpl"], switched_on(many))
        phone.wait_for_selector("#bigClock")  # choosing one opens the Run tab, once the page has caught up
        phone.click('[data-tab="websites"]')
        phone.locator("details", has_text="Turned off").locator("summary").click()
        phone.click('[data-act="web-switch"][data-site="aquaflow-water.rpl"]')
        phone.wait_for_selector("text=Match the exercise")
        check("a website can be turned on by hand", "aquaflow-water.rpl" in switched_on(many), switched_on(many))
        check("the Websites tab fits a phone", phone.evaluate("[...document.querySelectorAll('#view .card, #view .btn, #view .site-off')].every(e => e.getBoundingClientRect().right <= 375)"))
        phone.screenshot(path=SHOTS / "setup-8.png", full_page=True)
        phone.click("text=Match the exercise")
        phone.wait_for_selector("text=Match the exercise", state="detached")
        check("one button matches the exercise again", switched_on(many) == ["grid.rpl", "made-here.rpl", "meters.rpl"], switched_on(many))
        r = finish(phone, platform_name="RIPPLE", sector="", sites=["not-here.rpl"])
        check("a website that isn't here is refused", r["ok"] is False, r)
        check("no page errors", not errors, errors)
        browser.close()
finally:
    for process in running:
        process.terminate()
        process.wait()
    shutil.rmtree(TMP)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
