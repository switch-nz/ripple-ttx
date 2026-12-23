#!/usr/bin/env python3
"""The control panel changing the real presentation system's slides. Changes nothing outside a temporary folder.

    python3 apps/control-panel/tests/slides.py

Needs Node.js. Sends no email: only the slides are real.
"""
import base64, contextlib, io, json, os, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.request

HERE = pathlib.Path(__file__).resolve()
SRC, SERVER = HERE.parent.parent / "src", HERE.parents[2] / "presentation/app/server/server.js"
tmp = pathlib.Path(tempfile.mkdtemp())
sys.dont_write_bytecode = True
shutil.copytree(SRC, tmp / "panel", ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
sys.path.insert(0, str(tmp / "panel"))
import ripple_panel  # noqa: E402

KEY, PORT, failed = "a-test-password", 8193, 0
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def quietly(call, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return call(*args, **kw)


def ask(op=None, payload=None, key=KEY):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    data = json.dumps({"op": op, "payload": payload}).encode() if op else None
    return json.load(direct.open(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/state", data, headers)))["state"]


def on_screen():
    """What a participant is sent, as (deck, slide id)."""
    state = ask(key=None)
    deck = state["presentations"][0]
    return deck["id"], deck["slides"][deck["currentIndex"]].get("id")


def start_server():
    p = subprocess.Popen(["node", str(SERVER)], stdout=subprocess.DEVNULL,
                         env=dict(os.environ, HOST="127.0.0.1", PORT=str(PORT), DATA_DIR=str(tmp / "slides"), SLIDESYNQ_KEY=KEY))
    for _ in range(200):
        with contextlib.suppress(OSError):
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            return p
        time.sleep(.1)
    sys.exit("The presentation system did not start")


server = start_server()
try:
    (tmp / "key.env").write_text(f"# settings\nSLIDESYNQ_KEY={KEY}\n")
    config = tmp / "panel/config.json"
    config.write_text(json.dumps({"slides_url": f"http://127.0.0.1:{PORT}", "slides_key_file": str(tmp / "key.env"),
                                  "after_account_change": [], "shares_root": str(tmp / "shares"), "vhosts_root": "", "services": []}))
    panel = quietly(ripple_panel.Panel, config, False)
    panel.send_mail = lambda *a, **k: None
    fire = lambda i, mode="manual": quietly(panel.fire, i, mode)

    for ex in panel.exercises.values():
        panel.state["participants"] = [{"name": r, "email": f"p{n}@ripple.rpl", "role": r} for n, r in enumerate(ex["roles"])]
        quietly(panel.select_exercise, ex["id"])
        deck = ex["slides"]["id"]
        check(f"{ex['id']}: choosing it shows its first slide", on_screen() == (deck, "start"), on_screen())
        wrong = []
        for inj in ex["injects"]:
            if not inj["web"]:
                fire(inj["id"])
                if on_screen() != (deck, inj["id"]):
                    wrong.append((inj["id"], on_screen()))
        check(f"{ex['id']}: every inject changes the slide", not wrong, wrong)
        sent = json.dumps(ask(key=None))
        check(f"{ex['id']}: participants aren't sent notes or other slides",
              not any(json.dumps(i["notes"])[1:-1] in sent for i in ex["injects"]) and '"debrief"' not in sent)

    ids = [i["id"] for i in ex["injects"]]
    fire(ids[1])
    check("sending an old inject again leaves the slides alone", on_screen()[1] != ids[1], on_screen())
    quietly(panel.clock_action, "rewind")
    check("rewinding goes back to the first slide", on_screen() == (deck, "start"), on_screen())
    ask("showSlide", {"id": deck, "slideId": "scene"})
    quietly(panel.clock_action, "start")
    check("starting the clock doesn't move the presenter", on_screen() == (deck, "scene"), on_screen())
    panel.state["injects"][ids[2]] = {"status": "sending"}
    fire(ids[1], "auto")
    check("with several due at once, the latest wins", on_screen()[1] == "scene", on_screen())

    quietly(panel.set_auto_slides, False)
    fire(ids[3])
    check("switched off, slides stay put", on_screen()[1] == "scene", on_screen())
    quietly(panel.set_auto_slides, True)
    ask("selectPresentation", {"id": "p_welcome"})
    ok, detail = fire(ids[4])
    check("another presentation on screen is left alone, and the inject still goes", ok and on_screen()[0] == "p_welcome" and "not changed" in detail, detail)
    ask("selectPresentation", {"id": deck})
    quietly(panel.clock_action, "end")
    check("ending shows the debrief", on_screen() == (deck, "debrief"), on_screen())
    quietly(panel.reset, ["run"])
    check("the reset goes back to the first slide", on_screen() == (deck, "start"), on_screen())

    # --- an exercise made in the builder
    made = quietly(panel.builder.create, {"title": "Copied", "start": "copy", "from": ex["id"]})["id"]
    picture = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    quietly(panel.builder.add_file, made, "map.png", picture)

    def change(title, **more):
        now = panel.builder.open(made)
        now["slides"]["slides"][0].update(title=title, **more)
        return quietly(panel.builder.save, {"id": made, "revision": now["revision"], "exercise": now["exercise"], "slides": now["slides"], "ready": True})

    change("First")
    quietly(panel.select_exercise, made)
    slide = lambda: ask(key=None)["presentations"][0]["slides"][0]
    check("an exercise from the builder shows its slides", slide()["title"] == "First", slide()["title"])
    change("Second", image_file="files/map.png")
    check("changed slides replace the ones on screen, with the picture", slide()["title"] == "Second" and str(slide()["image"]).startswith("data:image/png"), slide())
    server.terminate()
    server.wait()
    change("Third")
    server = start_server()
    quietly(panel.select_exercise, made)
    check("slides changed while it was stopped are replaced too", slide()["title"] == "Third", slide()["title"])
    quietly(panel.select_exercise, ex["id"])

    (tmp / "key.env").write_text("SLIDESYNQ_KEY=wrong\n")
    ok, detail = fire(ids[0])
    check("a wrong password doesn't stop an inject", ok and "password" in detail, detail)
    server.terminate()
    server.wait()
    ok, detail = fire(ids[1])
    check("nor does a stopped presentation system", ok and "can't be reached" in detail, detail)
    panel.cfg["slides_url"] = ""
    ok, detail = fire(ids[2])
    check("without a presentation system, slides aren't mentioned", ok and "lide" not in detail, detail)
finally:
    server.terminate()
    server.wait()
    shutil.rmtree(tmp)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
