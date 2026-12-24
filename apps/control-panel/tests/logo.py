#!/usr/bin/env python3
"""A facilitator adds a logo, and it reaches the slides, the panel and the login slips.

    python3 apps/control-panel/tests/logo.py

Needs Playwright, Chrome and Node.js. Changes nothing outside a temporary folder.
"""
import contextlib, json, os, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve()
SRC, SERVER = HERE.parent.parent / "src", HERE.parents[2] / "presentation/app/server/server.js"
TMP, SHOTS = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.gettempdir())
PANEL, SLIDES, KEY, PASSWORD = 8196, 8195, "a-test-password", "facilitator-1"
failed = 0
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# A dark logo, a light one, one on its own background, and one that tries to run a script
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">{}</svg>'
WORD = '<rect x="100" y="70" width="60" height="60" rx="14" fill="{0}"/><path d="M180 75h20v50h-20zM215 75h20v50h-20zM250 75h50v20h-50z" fill="{0}"/>'
LOGOS = {"dark": SVG.format(WORD.format("#12305c")), "light": SVG.format(WORD.format("#ffffff")),
         "solid": SVG.format('<rect width="400" height="200" fill="#d1495b"/>' + WORD.format("#ffffff")),
         "script": SVG.format("<script>parent.hacked=1</script>" + WORD.format("#12305c")).replace("<svg", '<svg onload="parent.hacked=1"')}


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def start(args, port, **env):
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL, env=dict(os.environ, **env))
    for _ in range(200):
        with contextlib.suppress(OSError):
            socket.create_connection(("127.0.0.1", port), 1).close()
            return p
        time.sleep(.1)
    sys.exit(f"The server on port {port} did not start")


def start_slides():
    return start(["node", str(SERVER)], SLIDES, HOST="127.0.0.1", PORT=str(SLIDES), DATA_DIR=str(TMP / "slides"), SLIDESYNQ_KEY=KEY)


def start_panel():
    return start([sys.executable, str(TMP / "panel/ripple_panel.py"), "--host", "127.0.0.1", "--port", str(PANEL)], PANEL)


def slides(op=None, payload=None):
    """What a participant is sent, after an optional command from the presenter."""
    url = f"http://127.0.0.1:{SLIDES}/api/state"
    if op:
        direct.open(urllib.request.Request(url, json.dumps({"op": op, "payload": payload}).encode(),
                                           {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}))
    return json.load(direct.open(url))["state"]


def stop(p):
    p.terminate()
    p.wait()


shutil.copytree(SRC, TMP / "panel", ignore=shutil.ignore_patterns("config.json", "state.json", "logo.json", "sandbox", "outbox", "__pycache__"))
(TMP / "key.env").write_text(f"SLIDESYNQ_KEY={KEY}\n")
(TMP / "panel/config.json").write_text(json.dumps({
    "slides_url": f"http://127.0.0.1:{SLIDES}", "slides_key_file": str(TMP / "key.env"), "state_file": str(TMP / "data/state.json"),
    "after_account_change": [], "shares_root": str(TMP / "shares"), "vhosts_root": "", "services": []}))
(TMP / "data").mkdir()
(TMP / "data/state.json").write_text(json.dumps({"participants": [{"name": "Ana", "email": "ana@ripple.rpl", "role": "Media", "password": "x"}]}))
subprocess.run([sys.executable, str(TMP / "panel/ripple_panel.py"), "--set-password-stdin"], input=PASSWORD, text=True, check=True)
running = {"slides": start_slides(), "panel": start_panel()}
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
        page, room = browser.new_page(viewport={"width": 1200, "height": 850}), browser.new_page(viewport={"width": 1000, "height": 680})
        errors = []
        for p in (page, room):
            p.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.add_init_script("window.print = () => { window.printed = 1 }")

        def upload(name, data=None, mime="image/svg+xml"):
            page.locator(".toast").evaluate_all("all => all.forEach(t => t.remove())")
            page.set_input_files("#logoFile", {"name": name, "mimeType": mime, "buffer": data or LOGOS[name].encode()})
            page.wait_for_selector(".toast")
            return page.inner_text(".toast")

        def on_slide(bg):
            """The logo's own background on a slide of this colour, once it's been drawn."""
            deck = slides()["activeId"]
            slides("updateSlides", {"id": deck, "slides": [{"title": "A slide", "body": "One\nTwo\nThree", "bg": bg}]})
            room.wait_for_function("""bg => { const l = [...document.querySelectorAll('.slide-layer')].pop(), i = l?.querySelector('.slide-logo');
                return getActive().slides[0].bg === bg && i?.complete && i.naturalWidth }""", arg=bg)
            return room.evaluate("getComputedStyle([...document.querySelectorAll('.slide-logo')].pop()).backgroundColor")

        page.goto(f"http://127.0.0.1:{PANEL}/")
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.click('[data-tab="settings"]')
        room.goto(f"http://127.0.0.1:{SLIDES}/audience")
        room.wait_for_selector(".slide-layer")
        check("no logo to begin with", not page.locator(".own-logo").count() and not room.locator(".slide-logo").count())

        said = upload("dark")
        check("the logo is saved", said == "Logo saved", said)
        room.wait_for_selector(".slide-logo", timeout=3000)
        check("it appears on participants' slides by itself", True)
        size = page.evaluate("async () => { const i = new Image(); i.src = S.logo.image; await i.decode(); return [i.width, i.height] }")
        check("its empty margins are trimmed", 3.2 < size[0] / size[1] < 3.4, size)
        check("a dark logo gets a light panel on dark slides only", (on_slide("#0f172a"), on_slide("#f1f5f9")) == ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)"))
        slides("loadPresentation", {"presentation": {"id": "p_test", "name": "Test", "slides": [{"title": "Long", "body": "\n".join(["words " * 30] * 3)}]}})
        room.wait_for_function("getActive().id === 'p_test'")
        apart = room.evaluate("""() => { const l = [...document.querySelectorAll('.slide-layer')].pop(), f = l.getBoundingClientRect(),
            r = l.querySelector('.slide-logo').getBoundingClientRect();
            return r.bottom < f.bottom && r.right < f.right && f.bottom - r.top <= f.width * .07 + 1 }""")
        check("it stays inside the slide's margin, on every deck", apart)
        room.set_viewport_size({"width": 375, "height": 740})
        room.wait_for_selector("#aud-logo img")
        check("on a phone it's under the slide, clear of the text", room.is_visible("#aud-logo img") and not room.is_visible(".slide-logo"))
        room.set_viewport_size({"width": 1000, "height": 680})
        room.wait_for_selector(".slide-logo")
        page.screenshot(path=SHOTS / "logo-settings.png")

        upload("light")
        check("a light logo gets a dark panel on light slides only", (on_slide("#0f172a"), on_slide("#f1f5f9")) == ("rgba(0, 0, 0, 0)", "rgb(15, 23, 42)"))
        upload("solid")
        check("one with its own background gets no panel", (on_slide("#0f172a"), on_slide("#f1f5f9")) == ("rgba(0, 0, 0, 0)",) * 2)
        upload("script")
        check("only a plain picture is kept, never the file", slides()["logo"]["image"].startswith("data:image/png;base64,") and not page.evaluate("window.hacked"))
        before = slides()["logo"]
        said = upload("notes.png", b"not a picture", "image/png")
        check("a file that isn't a picture is refused, in plain words", "isn't a picture" in said, said)
        for bad in ("data:image/svg+xml;base64,AAAA", "data:image/png;base64,AAAA", 'data:image/png;base64,iVBORw0KGgo"onerror=', "http://example.com/x.png"):
            r = page.evaluate("""async i => (await fetch('api/logo', {method: 'POST', headers: {'X-Ripple': '1'}, body: JSON.stringify({image: i})})).status""", bad)
            check(f"the server refuses {bad[:34]}", r == 400, r)
        check("and the old logo stays", slides()["logo"] == before)

        page.evaluate("S.st.participants.length && printCreds()")
        page.wait_for_function("window.printed")
        check("it's on the login slips", page.locator("#print .cred .own-logo").count() == 1)
        page.reload()
        page.wait_for_selector("#hdrLogo .own-logo")
        check("it's at the top of the panel", True)
        fresh = browser.new_page(viewport={"width": 375, "height": 740})
        fresh.goto(f"http://127.0.0.1:{PANEL}/")
        check("and on the sign-in page", fresh.is_visible("#loginLogo .own-logo"))
        status = fresh.evaluate("async () => (await fetch('api/logo', {method: 'POST', headers: {'X-Ripple': '1'}, body: '{}'})).status")
        check("changing it needs a sign-in", status == 401, status)
        fresh.fill("#loginUser", "ripple")
        fresh.fill("#loginPw", PASSWORD)
        fresh.click("#loginBtn")
        fresh.click('[data-tab="settings"]')
        fresh.wait_for_selector("#logoCard")
        check("the top bar fits a phone", fresh.evaluate("document.querySelector('header').scrollWidth <= 375"))

        # --- the presentation system is stopped when the logo changes
        stop(running["slides"])
        page.click('[data-tab="settings"]')
        said = upload("light")
        check("if the slides can't be reached, the panel says so", "haven't changed" in said and "keep trying" in said, said)
        running["slides"] = start_slides()
        for _ in range(45):
            if slides()["logo"]["tone"] == "light":
                break
            time.sleep(1)
        check("and updates them once they're back", slides()["logo"]["tone"] == "light")

        page.evaluate("api('/api/reset', {steps: ['run', 'paths', 'log'], confirm: 'RESET'})")
        for name in ("panel", "slides"):
            time.sleep(1.5)
            stop(running[name])
        running.update(slides=start_slides(), panel=start_panel())
        fresh.goto(f"http://127.0.0.1:{PANEL}/")
        check("it survives a reset and a restart", fresh.is_visible("#loginLogo .own-logo") and slides()["logo"]["tone"] == "light")

        page.goto(f"http://127.0.0.1:{PANEL}/")
        page.fill("#loginUser", "ripple")
        page.fill("#loginPw", PASSWORD)
        page.click("#loginBtn")
        page.click('[data-tab="settings"]')
        room.wait_for_function("wsConnected")
        page.click('[data-act="logo-remove"]')
        page.wait_for_selector(".toast")
        room.wait_for_function("!document.querySelector('.slide-logo, #aud-logo img')", timeout=3000)
        check("removing it takes it off everywhere", slides()["logo"] is None and not page.locator(".own-logo").count())
        check("no page errors", not errors, errors)
        browser.close()
finally:
    for p in running.values():
        stop(p)
    shutil.rmtree(TMP)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
