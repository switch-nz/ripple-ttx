#!/usr/bin/env python3
"""Co-facilitators' and observers' logins, in real browsers, against a rehearsal (dry-run) panel.

    python3 apps/control-panel/tests/people.py

Needs Playwright and Chrome. Changes nothing on this computer.
"""
import json, pathlib, re, shutil, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
TMP = pathlib.Path(tempfile.mkdtemp())
SHOTS = pathlib.Path(tempfile.gettempdir())
PORT = 8199
URL = f"http://127.0.0.1:{PORT}/"
failed = 0
sys.dont_write_bytecode = True
sys.path.insert(0, str(SRC))
from people import CO_MAY, MAIN_ONLY, OBSERVER_MAY  # noqa: E402


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


# --- every address in the panel is in a list, so a new one can't be forgotten
code = (SRC / "ripple_panel.py").read_text(encoding="utf-8")
known = set(re.findall(r'"(/api/[a-z/-]+[a-z])"', code)) - {"/api/session", "/api/setup", "/api/login", "/api/logout", "/api/state"}  # the last is the presentation system's
known |= {"/api/builder/" + x for x in re.findall(r'"([a-z-]+)": (?:B\.|lambda d: B\.)', code)}
check("people.py says who may use every address", known == CO_MAY | MAIN_ONLY, known ^ (CO_MAY | MAIN_ONLY))
check("and none is in two lists", not CO_MAY & MAIN_ONLY and OBSERVER_MAY < CO_MAY)

app = TMP / "panel"
shutil.copytree(SRC, app, ignore=shutil.ignore_patterns("config.json", "state.json", "reports", "sandbox", "outbox", "__pycache__"))
(app / "config.json").write_text(json.dumps({"setup_command": "ripple-setup-apply", "setup_done": True, "sheets_url": "http://team.rpl", "teams_command": "ripple-teams"}))
command = [sys.executable, str(app / "ripple_panel.py")]
subprocess.run(command + ["--set-password-stdin"], input="main password", text=True, check=True)
config = lambda: json.loads((app / "config.json").read_text())


def start():
    p = subprocess.Popen(command + ["--dry-run", "--host", "127.0.0.1", "--port", str(PORT)], stdout=subprocess.DEVNULL)
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            return p
        except OSError:
            time.sleep(.1)
    sys.exit("The panel didn't start")


panel = start()
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        errors = []

        def device(**more):
            page = browser.new_context(**{"viewport": {"width": 1200, "height": 900}, **more}).new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: d.accept())
            return page

        def sign_in(page, user, password, works=True):
            page.goto(URL)
            page.fill("#loginUser", user)
            page.fill("#loginPw", password)
            page.click("#loginBtn")
            if works:
                page.wait_for_selector("#view .card")
            else:
                page.locator(".toast", has_text="Wrong username or password").last.wait_for(timeout=5000)

        def ask(page, path, body=None):
            """(status, answer)"""
            return page.evaluate("""async ([p, b]) => { const r = await fetch(p.slice(1), b === null ? {} : {method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-Ripple': '1'}, body: JSON.stringify(b)}); const t = await r.text();
                try{ return [r.status, JSON.parse(t)] }catch(e){ return [r.status, t] } }""", [path, body])

        def add(name, role):
            tim.click('[data-act="pe-add"]')
            tim.fill("#peName", name)
            tim.locator(f'.pe-pick label:has([value="{role}"])').click()
            tim.click('[data-act="pe-make"]')
            tim.wait_for_selector("#modal .logins")
            shown = dict(line.split("\t") for line in tim.locator("#modal .logins").inner_text().splitlines())
            return shown

        def close():
            tim.click('#modal .primary[data-act="close"]')

        # --- making them
        tim = device()
        sign_in(tim, "ripple", "main password")
        tim.click('[data-tab="settings"]')
        ana = add("Ana Smith", "co")
        tim.screenshot(path=SHOTS / "people-new-login.png")
        check("a co-facilitator's login is short to type, and says where to use it", ana["Username"] == "ana" and ana["Address"].endswith("/control/"), ana)
        close()
        ben = add("Ben", "observer")
        close()
        second = add("Ana Jones", "observer")
        close()
        check("two people with one name get different usernames", second["Username"] == "ana2", second)
        tim.wait_for_function("document.querySelectorAll('[data-pe-role]').length === 3")
        tim.screenshot(path=SHOTS / "people-settings.png", full_page=True)
        saved = json.dumps(config())
        check("no password is kept", not any(x["Password"] in saved for x in (ana, ben, second)))
        check("nor are the hashes sent to a browser", "pbkdf2" not in json.dumps(ask(tim, "/api/status")[1]))
        check("a name is needed", ask(tim, "/api/people", {"do": "add", "name": " ", "role": "co"})[0] == 400)
        check("nobody can be given the main login's role", ask(tim, "/api/people", {"do": "add", "name": "X", "role": "main"})[0] == 400)
        check("the main login can't take someone's username", ask(tim, "/api/password", {"current": "main password", "username": "Ana", "new": ""})[0] == 400)

        # --- what the server allows, whatever the page shows
        co, obs = device(), device()
        sign_in(co, " ANA ", ana["Password"])
        sign_in(obs, "ben", ben["Password"])
        for page, who, may in ((co, "co-facilitator", CO_MAY), (obs, "observer", OBSERVER_MAY)):
            gets = {p: ask(page, p)[0] for p in sorted((CO_MAY | MAIN_ONLY) - may)}
            posts = {p: ask(page, p, {})[0] for p in sorted((CO_MAY | MAIN_ONLY) - may)}
            check(f"an {who} is refused everything else" if who[0] == "o" else f"a {who} is refused everything else", set(gets.values()) | set(posts.values()) == {403}, (gets, posts))
        check("someone who isn't signed in is refused", device().request.get(URL + "api/status").status == 401)
        check("the settings the page needs are all it gets", not any("command" in k and k != "care_command" for k in ask(co, "/api/status")[1]["config"]))

        # --- a co-facilitator runs it
        tabs = lambda page: page.locator("#tabs button:visible").all_inner_texts()
        check("a co-facilitator has every tab except Settings", "Settings" not in tabs(co) and len(tabs(co)) == 8, tabs(co))
        check("and their name is at the top", "Ana Smith, co-facilitator" in co.inner_text("header"), co.inner_text("header"))
        check("they can choose an exercise", ask(co, "/api/exercise/select", {"id": "water-ot-dosing"})[1]["ok"])
        check("add teams", ask(co, "/api/teams", {"teams": [{"name": "Blue"}, {"name": "Green"}]})[1]["ok"])
        co.wait_for_function("S.st.exercise && S.st.teams.length === 2 && S.st.team_setup.status === 'ready'")
        co.click('[data-act="clock"][data-a="start"]')
        co.wait_for_selector('[data-a="pause"]')
        co.locator('.inj [data-act="fire"]').first.click()
        co.wait_for_selector(".inj .st-fired")
        check("start it and send an inject", True)

        # --- an observer watches
        obs.wait_for_function("S.st.clock.status === 'running'")
        obs.locator(".inj-head").first.click()
        obs.wait_for_selector(".inj-body")
        obs.screenshot(path=SHOTS / "people-observer.png")
        check("an observer has two tabs", tabs(obs) == ["Run", "Report"], tabs(obs))
        seen = obs.locator("#appView button[data-act]:visible, #appView a[data-act]:visible").evaluate_all("l => [...new Set(l.map(e => e.dataset.act))].sort()")
        check("and no buttons that change the exercise", seen == ["filter", "logout", "rp-note", "rp-quick", "toggle"], seen)
        check("the switches are locked", obs.locator('[data-act="auto"]').is_disabled())
        status = ask(obs, "/api/status")[1]
        check("the exercise is there to follow, without anyone's passwords", status["exercise"]["injects"] and status["participants"] and status["teams"]
              and '"password"' not in json.dumps(status) and not status["config"]["wifi_password"] and not status["log"], [k for k in status])
        check("while the panel still has them", all(t["password"] for t in ask(tim, "/api/status")[1]["teams"]))

        # --- notes say who wrote them
        def note(page, words):
            page.click('[data-tab="run"]')
            page.click('[data-act="rp-note"]')
            page.fill("#rpText", words)
            page.click('[data-act="rp-save"]')
            page.wait_for_selector("#modal .modal", state="detached")

        note(obs, "Blue rang the regulator early")
        note(co, "Green missed the first email")
        note(tim, "Good energy in the room")
        obs.click('[data-tab="report"]')
        obs.wait_for_selector("text=Good energy in the room")
        by = {n["text"]: n for n in ask(obs, "/api/report")[1]["report"]["notes"]}
        mine, hers = by["Blue rang the regulator early"], by["Green missed the first email"]
        check("a note says who wrote it", (mine["by"], hers["by"], by["Good energy in the room"]["by"]) == ("Ben", "Ana Smith", ""), by)
        check("on the page too", "by Ben" in obs.inner_text("#view") and "by Ana Smith" in obs.inner_text("#view"))
        check("an observer can only edit their own", obs.locator('#view [data-act="rp-note"][data-id]:visible').evaluate_all("l => l.map(e => e.dataset.id)") == [mine["id"]])
        check("and can't fill in the rest of the report", obs.locator("#view [data-rp]:not(:disabled), #rpObj, #rpAct, #rpOpen:not(:disabled)").count() == 0)
        obs.screenshot(path=SHOTS / "people-observer-report.png")
        for body in ({"do": "note", "item": hers["id"], "text": "x"}, {"do": "note-delete", "item": hers["id"]}, {"do": "summary", "text": "x"}, {"do": "delete"}, {"do": "feedback", "open": True},
                     {"do": "objective", "text": "x"}, {"do": "action", "what": "x"}):
            check(f"refused: {body}", ask(obs, "/api/report", body)[0] == 400)
        check("nobody can say they're someone else", ask(obs, "/api/report", {"do": "note", "text": "Mine", "by": "Tim", "by_id": ""})[1]["report"]["notes"][-1]["by"] == "Ben")
        ask(tim, "/api/report", {"do": "note", "item": mine["id"], "text": "Blue rang the regulator at once"})
        check("a note keeps its writer when someone else edits it", next(n for n in ask(tim, "/api/report")[1]["report"]["notes"] if n["id"] == mine["id"])["by"] == "Ben")
        obs.locator('#view [data-act="rp-note"][data-id]:visible').first.click()
        obs.click('#modal [data-act="rp-del"]')
        obs.wait_for_selector("#modal .modal", state="detached")
        check("an observer can delete their own", len(ask(obs, "/api/report")[1]["report"]["notes"]) == 3)
        obs.click('[data-tab="run"]')
        obs.locator('[data-act="rp-quick"]').first.click()
        obs.wait_for_selector('[data-act="rp-undo"]:visible')
        last = ask(obs, "/api/report")[1]["report"]["notes"][-1]
        check("an observer's quick note says who made it", (last["text"], last["by"]) == ("", "Ben"), last)
        obs.click('[data-act="rp-undo"]')
        obs.wait_for_selector('[data-act="rp-undo"]', state="detached")
        check("and can be undone", len(ask(obs, "/api/report")[1]["report"]["notes"]) == 3)
        printed = ask(obs, "/api/report/print?id=" + ask(obs, "/api/report")[1]["report"]["id"])[1]
        check("the printed report names the writers", "(Ana Smith's note)" in printed and "(facilitator's note)" in printed)

        # --- changing and removing them
        tim.click('[data-tab="settings"]')
        ben_id = next(x["id"] for x in config()["admin_people"] if x["name"] == "Ben")
        tim.select_option(f'[data-pe-role="{ben_id}"]', "co")
        obs.wait_for_function("S.st.me.role === 'co'", timeout=8000)
        check("a change of role works straight away, without signing in again", len(tabs(obs)) == 8, tabs(obs))
        tim.click(f'[data-act="pe-password"][data-id="{ben_id}"]')
        tim.wait_for_selector("#modal .logins")
        again = tim.locator("#modal .logins tr").nth(2).inner_text().split("\t")[1]
        close()
        obs.wait_for_selector("#loginView:not(.hidden)", timeout=8000)
        check("a new password signs them out", True)
        sign_in(obs, "ben", ben["Password"], works=False)
        sign_in(obs, "ben", again)
        check("and only the new one works", True)
        ask(tim, "/api/password", {"current": "main password", "new": "another password"})
        check("changing the main login leaves the others signed in", ask(co, "/api/status")[0] == 200 and ask(tim, "/api/status")[0] == 200)
        panel.terminate()
        panel.wait()
        panel = start()
        sign_in(co, "ana", ana["Password"])
        check("the logins are still there after a restart", True)
        tim.goto(URL)
        sign_in(tim, "ripple", "another password")
        tim.click('[data-tab="settings"]')
        tim.click(f'[data-act="pe-delete"][data-id="{next(x["id"] for x in config()["admin_people"] if x["name"] == "Ana Smith")}"]')
        co.wait_for_selector("#loginView:not(.hidden)", timeout=8000)
        sign_in(co, "ana", ana["Password"], works=False)
        check("removing a login signs them out for good", True)
        check("and their notes stay, with their name", any(n["by"] == "Ana Smith" for n in ask(tim, "/api/report")[1]["report"]["notes"]))

        # --- on a phone
        phone = device(viewport={"width": 375, "height": 740})
        sign_in(phone, "ana2", second["Password"])
        wide = phone.evaluate("[...document.querySelectorAll('header .btn, #view .card, #view .btn')].filter(e => e.getBoundingClientRect().right > 376).length")
        check("an observer's page fits a phone, with Sign out in reach", wide == 0, wide)
        phone.screenshot(path=SHOTS / "people-phone.png")
        check("no page errors", not errors, errors)
        browser.close()
finally:
    panel.terminate()
    panel.wait()
    shutil.rmtree(TMP)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
