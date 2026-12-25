#!/usr/bin/env python3
"""Rehearses every exercise pack from start to finish. Changes nothing on this computer.

    python3 apps/control-panel/tests/exercise_packs.py

Needs only Python. Sends every inject in dry-run mode, and checks each pack has what an exercise needs:
an incident team, situation reports, crisis communication, media pressure, and somewhere for replies to go.
"""
import contextlib, email, email.policy, hashlib, io, json, pathlib, re, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve()
SRC, REPO = HERE.parent.parent / "src", HERE.parents[3]
WHITE_CELL = "facilitator@ripple.rpl"
tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(SRC, tmp / "panel", ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
sys.path.insert(0, str(tmp / "panel"))
sys.dont_write_bytecode = True
import exercise_builder, ripple_panel  # noqa: E402  (the copy, so its files land in the temporary folder)

failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def quietly(call, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return call(*args, **kw)


try:
    sites = [line.split("|")[0] for line in (REPO / "platform-build/provision/config/sites.list").read_text().splitlines()
             if "|" in line and not line.startswith("#")]
    for site in sites:
        (tmp / "panel/sandbox/var/www/html" / site).mkdir(parents=True)
        about = json.loads((REPO / "apps/wordpress-sites/content" / site.split(".")[0] / "site.json").read_text())
        (tmp / "panel/sandbox/var/www/html" / site / ".ripple-site.json").write_text(json.dumps({"title": about["title"], "kind": about["kind"], "emails": [about["email"]] if "email" in about else []}))
        conf = tmp / "panel/sandbox/etc/nginx/sites-available" / site
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(f"server {{ listen 80; server_name {site}; }}\n")
    config = tmp / "panel/config.json"
    config.write_text(json.dumps({"white_cell_address": WHITE_CELL, "postfix_virtual_file": "/etc/postfix/virtual"}))
    panel = quietly(ripple_panel.Panel, config, True)
    outbox = tmp / "panel/outbox"
    residents = {(s, p["name"]) for s in ripple_panel.SOCIAL_SITES for p in json.loads((REPO / f"apps/social-sites/{s}/data/world.json").read_text(encoding="utf-8"))["people"]}

    for ex in panel.exercises.values():
        name = ex["id"]
        check(f"{name}: no errors or warnings", not ex["errors"] + ex["warnings"], ex["errors"] + ex["warnings"])
        check(f"{name}: has a sector, incident type, summary, briefing and roles", all(ex[k] for k in ("sector", "incident_type", "summary", "briefing", "roles")))
        wanted = {r for i in ex["injects"] for r in i["to_roles"] + i["drop_roles"]} - {"all"}
        check(f"{name}: injects go to roles the pack has", wanted <= set(ex["roles"]), wanted - set(ex["roles"]))
        idle = [r for r in ex["roles"] if not any(r in i["to_roles"] for i in ex["injects"])]
        check(f"{name}: every role gets something of its own", not idle, idle)
        late = [i["id"] for i in ex["injects"] if (i["at_min"] or 0) > ex["duration_min"]]
        check(f"{name}: injects fit the time", not late, late)
        check(f"{name}: injects have facilitator notes", all(i["notes"] for i in ex["injects"]))

        # What every exercise should practise
        timed = [i for i in ex["injects"] if i["at_min"] is not None]
        everyone = [i for i in timed if i["to_roles"] == ["all"]]
        dropped = {d["file"] for i in everyone for d in i["drop"]}
        check(f"{name}: forms an incident team with a log", "files/incident_log.txt" in dropped)
        check(f"{name}: asks for a situation report", any("situation report" in i["body"] for i in everyone))
        check(f"{name}: has a holding statement form", "files/holding_statement.txt" in dropped)
        reporters = {i["from"] for i in timed if i["from"] in ("media", "tv", "radio")}
        check(f"{name}: brings pressure from two reporters", len(reporters) > 1, reporters)

        # Pressure from the public, on the sites every team shares
        public = [i for i in ex["injects"] if i["social"] or i["news"]]
        unclean = [i["id"] for i in public if exercise_builder.public_problem(i) or i["social"] + i["news"] != [
            dict(x) for k in ("social", "news") for x in exercise_builder.clean_inject(i, 0).get(k, [])]]
        check(f"{name}: posts and stories are complete, and the builder keeps all of them", not unclean, unclean)
        check(f"{name}: the public and the news add pressure while it runs", sum(bool(i["social"]) for i in public if i["at_min"] is not None) > 1
              and any(i["news"] for i in public if i["at_min"] is not None))
        asked, story = (min((i["at_min"] for i in timed if pick(i)), default=0) for pick in (lambda i: i["from"] == "media", lambda i: i["news"]))
        check(f"{name}: the reporter has 20 minutes before the story appears", story >= asked + 20, (asked, story))
        strangers = {(p["site"], p["name"]) for i in public for p in i["social"]} - residents
        check(f"{name}: posts come from people who are already on the site", not strangers, strangers)

        # A slide for every inject, giving away nothing meant for some roles only
        deck = {s["id"]: s for s in ex["slides"]["slides"]} if ex["slides"] else {}
        missing = [i["id"] for i in ex["injects"] if i["id"] not in deck]
        check(f"{name}: every inject has a slide", not missing, missing)
        check(f"{name}: has opening and debrief slides", list(deck)[:3] == ["start", "how", "scene"] and "debrief" in deck)
        check(f"{name}: presenters get the facilitator's notes", all(i["notes"] in deck[i["id"]]["notes"] for i in ex["injects"] if i["id"] in deck))
        private = [i["id"] for i in ex["injects"] if i["subject"] and i["to_roles"] != ["all"] and i["id"] in deck
                   and i["subject"].lower() in (deck[i["id"]]["title"] + deck[i["id"]]["body"]).lower()]
        check(f"{name}: slides don't repeat private messages", not private, private)
        long = [s["id"] for s in deck.values() if len(s["title"]) > 60 or len(s["body"].splitlines()) > 5]
        check(f"{name}: slides are short enough to read", not long, long)

        # Two teams at once: two people in each role
        people = [{"name": f"Person {t}{n}", "email": f"person{t}{n}@ripple.rpl", "role": r, "password": "x"}
                  for t in "ab" for n, r in enumerate(ex["roles"])]
        panel.state.update(participants=people, mailboxes="people")
        shutil.rmtree(outbox, ignore_errors=True)
        quietly(panel.select_exercise, name)
        on = lambda: {s["host"] for s in panel.web_sites() if s["on"]}
        need, later = set(panel.exercise_sites(ex)), {w["site"] for i in ex["injects"] for w in i["web"] if w["action"] == "on"}
        check(f"{name}: names its websites, and they come with RIPPLE", need and need | later <= set(sites), (need | later) - set(sites))
        check(f"{name}: only its websites are on", on() == need, on() ^ need)
        problems = {i["id"]: r[1] for i in ex["injects"] for r in [quietly(panel.fire, i["id"])] if not r[0]}
        check(f"{name}: every inject is delivered", not problems, problems)
        check(f"{name}: injects turn on the sites they should", on() == need | later, on() ^ (need | later))
        quietly(panel.reset, ["web"])
        check(f"{name}: the reset puts its websites back", on() == need, on() ^ need)
        mail = [email.message_from_bytes(p.read_bytes(), policy=email.policy.default) for p in outbox.glob("*.eml")]
        text = [m["Subject"] + "\n" + m.get_body().get_content() for m in mail]
        check(f"{name}: no blanks left in the messages", mail and not any(re.search(r"\{\w+\}", t) for t in text))
        shown = ex["title"] + ex["summary"] + ex["briefing"] + json.dumps(ex["slides"]) + "".join(i["notes"] for i in ex["injects"]) + "".join(
            p.read_text(encoding="utf-8") for p in (SRC / "exercises" / name / "files").iterdir() if p.suffix != ".quarantine")
        check(f"{name}: no blanks left in the slides, notes or files", "{{" not in shown)
        posted = "".join(p.read_text(encoding="utf-8") for p in outbox.glob("*-public-*.json"))
        check(f"{name}: no blanks left in the posts and stories", posted and not re.search(r"\{\{|\{\w+\}", posted))
        reached = {a.addr_spec for m in mail for a in m["To"].addresses}
        check(f"{name}: both teams get their messages", reached == {p["email"] for p in people}, reached)
        routed = dict(line.split() for line in (tmp / "panel/sandbox/etc/postfix/virtual").read_text().splitlines()
                      if line and not line.startswith("#"))
        lost = {a for m in mail for a in [m["From"].addresses[0].addr_spec.lower()] if routed.get(a) != WHITE_CELL}
        check(f"{name}: every reply reaches the facilitator", not lost, lost)

        # Files that quote an address must agree with the pretend file checker
        for sample in (SRC / "exercises" / name / "files").glob("*.quarantine"):
            result = REPO / f"apps/viruspartial/site/results/{hashlib.sha256(sample.read_bytes()).hexdigest()}.json"
            check(f"{name}: {sample.name} has a result", result.is_file())
            if result.is_file():
                seen = [n["value"] for n in json.loads(result.read_text())["network"] if re.fullmatch(r"[\d.]+", n["value"])]
                evidence = "".join(p.read_text(encoding="utf-8") for p in sample.parent.iterdir() if p.suffix in (".log", ".csv"))
                check(f"{name}: {sample.name}'s addresses are in the evidence", all(a in evidence for a in seen), seen)

    routed = (tmp / "panel/sandbox/etc/postfix/virtual").read_text()
    check("mail to an address on a website reaches the facilitator", f"hello@aquaflow-water.rpl {WHITE_CELL}" in routed)

    sectors, incidents = panel.choices("sector"), panel.choices("incident_type")
    for offered in (sectors, incidents):
        check("each choice is offered once", len(offered) == len({s.lower() for s in offered}), offered)
        print("Choices:", ", ".join(offered))
    everywhere = ("AI-driven attack", "Insider threat", "Ransomware", "Third-party breach")
    gaps = [(s, i) for s in sectors for i in everywhere if not panel.matching_exercises(s, i)]
    check("every sector has the four main incident types", not gaps, gaps)
    clashes = [(s, i) for s in sectors for i in incidents if len(panel.matching_exercises(s, i)) > 1]
    check("a sector and an incident type lead to one exercise", not clashes, clashes)
    ok, msg = quietly(panel.finish_setup, {"platform_name": "RIPPLE", "sector": "Water", "incident_type": "Email fraud"}, "")
    check("the wizard refuses an incident type the sector doesn't have", not ok and "kind of incident" in msg, msg)
    ok, msg = quietly(panel.finish_setup, {"platform_name": "RIPPLE", "sector": "Water", "incident_type": "Ransomware"}, "")
    check("the wizard chooses the exercise that fits both answers", ok and panel.active()["id"] == "ransomware--water", msg)

    # What people write on the websites: copied as the exercise starts, put back by the reset
    asked, works = [], True
    panel.run = lambda cmd, **kw: (asked.append(cmd), (works, "said no"))[1] if cmd.startswith("rewind-sites") else (True, "")
    step = lambda: next(s for s in panel.reset_preview() if s["id"] == "content")
    check("without a command for it, the reset doesn't offer to undo writing", step()["disabled"] and not step()["default"])
    panel.cfg["site_content_command"] = "rewind-sites"
    check("before an exercise starts, there is nothing to undo", step()["disabled"])
    quietly(panel.save_site_content)
    check("once it starts, the reset offers to undo what was written", asked == ["rewind-sites save"] and step()["default"], asked)
    works = False
    report = quietly(panel.reset, ["content"])
    check("a problem putting it back is reported, and can be tried again", not report[0]["ok"] and step()["default"], report)
    works = True
    report = quietly(panel.reset, ["content"])
    check("the reset puts it back, once", report[0]["ok"] and asked[-1] == "rewind-sites restore" and step()["disabled"], report)
    works = False
    quietly(panel.save_site_content)
    check("if the copy fails, the facilitator is told and nothing is offered", step()["disabled"] and "won't undo" in str(panel.state["log"]))

    # The CTF's scores
    scores = lambda: next((s for s in panel.reset_preview() if s["id"] == "ctf"), None)
    check("without a CTF, the reset doesn't mention its scores", scores() is None and quietly(panel.reset, ["ctf"]) == [])
    panel.cfg["ctf_reset_command"] = "clear-scores"
    panel.run = lambda cmd, **kw: (asked.append(cmd), (works, "said no"))[1]
    report = quietly(panel.reset, ["ctf"])
    check("a problem clearing the scores is reported", scores()["default"] and asked[-1] == "clear-scores" and not report[0]["ok"] and report[0]["msg"] == "said no", report)
    works = True
    check("the reset clears the scores", quietly(panel.reset, ["ctf"])[0]["ok"])
    asked.clear()
    quietly(panel.clear_last_run)
    check("so does changing the exercise", "clear-scores" in asked, asked)
    asked.clear()
    quietly(panel.reset, ["ctf"], "blue")
    check("resetting one team leaves the scores alone", not asked and "ctf" not in [s["id"] for s in panel.reset_preview("blue")], asked)
    panel.cfg["ctf_reset_command"] = ""

    # Social media and news: every team shares them, so each post goes up once
    fake = tmp / "ripple-social"
    fake.write_text(f"#!/bin/sh\necho \"$1 $(cat)\" >> {tmp}/posted\n[ ! -e {tmp}/broken ] || {{ echo 'the site is down' >&2; exit 1; }}\n")
    fake.chmod(0o755)
    del panel.run
    quietly(panel.save_teams, [{"name": "Blue"}, {"name": "Red"}])
    panel.cli_dry, panel.send_mail = False, lambda *a, **k: None
    panel.cfg.update(social_command=str(fake), teams_command="", site_content_command="")
    calls = lambda: [x.split(" ", 1) for x in (tmp / "posted").read_text().splitlines()] if (tmp / "posted").exists() else []
    quietly(panel.fire, "P01", teams=["blue"])
    quietly(panel.fire, "P01", teams=["red"])
    check("a post goes up with the first team's inject, and not again with the second's", len(calls()) == 1, calls())
    sent = json.loads(calls()[0][1])
    check("and the site gets everything it needs", [p["site"] for p in sent["social"]] == ["why", "fakebook"] and all(p["name"] and p["text"] for p in sent["social"]) and sent["news"] == [], sent)
    quietly(panel.fire, "P01")
    check("sending it to everyone again posts it again", len(calls()) == 2)
    (tmp / "broken").touch()
    ok, msg = quietly(panel.fire, "N01")
    check("a problem is shown, and can be tried again", not ok and "the site is down" in msg and panel.state["injects"]["N01"]["status"] == "failed", msg)
    (tmp / "broken").unlink()
    ok, msg = quietly(panel.fire, "N01")
    check("the second try publishes it", ok and "1 news story" in msg and panel.state["injects"]["N01"]["status"] == "fired", msg)
    n = len(calls())
    ok, msg = quietly(panel.adhoc_public, {"social": [{"site": "why", "name": "Nell Baxter", "text": "x" * 281}]})
    check("a post that's too long is refused before it's sent", not ok and "280" in msg and len(calls()) == n, msg)
    ok, msg = quietly(panel.adhoc_public, {"news": [{"title": "New story", "category": "Business", "body": "Text"}]})
    check("the facilitator can publish a story that isn't in the exercise", ok and json.loads(calls()[-1][1])["news"][0]["title"] == "New story" and panel.state["adhoc"][-1]["subject"] == "New story", msg)
    quietly(panel.refresh_public)
    check("starting an exercise makes the default posts look recent", calls()[-1][0] == "refresh")
    panel.cfg["social_command"] = ""
    ok, msg = quietly(panel.fire, "P02")
    check("without social media on this server, the facilitator is told to read it out", ok and "Read it out" in msg, msg)
    panel.cfg["reset_commands"] = ["/usr/local/sbin/ripple-social-reset"]
    step = next(s for s in panel.reset_preview() if s["id"] == "commands")
    check("the reset says in plain words what happens to posts and stories", step["default"] and "starting posts and stories" in step["label"] and "/" not in step["label"], step)
    panel.cli_dry = True

    built = subprocess.run([sys.executable, str(SRC.parent / "scenarios/build.py"), "--check"], capture_output=True, text=True)
    check("the shared storylines and the packs agree", built.returncode == 0, built.stdout + built.stderr)
finally:
    shutil.rmtree(tmp)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
