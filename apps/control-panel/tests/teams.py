#!/usr/bin/env python3
"""Runs exercises with two teams side by side, in rehearsal. Changes nothing on this computer.

    python3 apps/control-panel/tests/teams.py

Needs only Python. Checks each team gets its own messages, files, websites and reset, and never sees the other's.
"""
import contextlib, email, email.policy, io, json, pathlib, re, shutil, sys, tempfile, threading

HERE = pathlib.Path(__file__).resolve()
SRC, REPO = HERE.parent.parent / "src", HERE.parents[3]
WHITE_CELL = "facilitator@ripple.rpl"
tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(SRC, tmp / "panel", ignore=shutil.ignore_patterns("config.json", "state.json", "sandbox", "outbox", "__pycache__"))
sys.path.insert(0, str(tmp / "panel"))
sys.dont_write_bytecode = True
import ripple_panel  # noqa: E402  (the copy, so its files land in the temporary folder)

BOX, OUTBOX = tmp / "panel/sandbox", tmp / "panel/outbox"
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def quietly(call, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return call(*args, **kw)


def mail():
    """What was sent since the last time, as (from, to, text)."""
    out = []
    for p in sorted(OUTBOX.glob("*.eml")):
        m = email.message_from_bytes(p.read_bytes(), policy=email.policy.default)
        out.append((m["From"].addresses[0].addr_spec, [a.addr_spec for a in m["To"].addresses], m["Subject"] + "\n" + m.get_body().get_content()))
        p.unlink()
    return out


try:
    social = ["why.rpl", "things.rpl"]
    for line in (REPO / "platform-build/provision/config/sites.list").read_text().splitlines():
        host = line.split("|")[0]
        about = REPO / "apps/wordpress-sites/content" / host.split(".")[0] / "site.json"
        if "|" in line and not line.startswith("#") and about.exists():
            d = json.loads(about.read_text())
            (BOX / "var/www/html" / host).mkdir(parents=True)
            (BOX / "var/www/html" / host / ".ripple-site.json").write_text(json.dumps({"title": d["title"], "kind": d["kind"], "emails": [d["email"]] if "email" in d else []}))
    hosts = [p.name for p in (BOX / "var/www/html").iterdir()]
    (BOX / "etc/nginx/sites-available").mkdir(parents=True)
    for host in hosts + social:
        (BOX / "etc/nginx/sites-available" / host).write_text(f"server {{ listen 80; server_name {host}; }}\n")
    for host in social:
        (BOX / "var/www" / host.split(".")[0]).mkdir()
    (tmp / "panel/config.json").write_text(json.dumps({
        "white_cell_address": WHITE_CELL, "postfix_virtual_file": "/etc/postfix/virtual", "dry_run": True, "site_looks_dir": str(REPO / "apps/wordpress-sites"), "share_path_template": "{shares_root}/injects/{role}",
        "websites": [f"{h.split('.')[0]} | http://{h} | /var/www/{h.split('.')[0]} | /etc/nginx/sites-available/{h}" for h in social]}))
    P = quietly(ripple_panel.Panel, tmp / "panel/config.json", False)
    site = lambda host: next((s for s in P.web_sites() if s["host"] == host), None)
    status = lambda host: P.state["site_state"].get(site(host)["id"], {}).get("status", "normal")
    row = lambda name, role, team="": {"name": name, "role": role, "team": team, "password": "pw-" + name.lower()}

    # ---- a mailbox for each role, which is how a new server starts
    boxes = lambda t="": {p["email"].split("@")[0]: p["password"] for p in P.state["participants"] if p["team"] == t}
    check("before an exercise is chosen, there are no mailboxes", not P.state["participants"] and P.role_mailboxes() == [])
    for ex_id, ex in P.exercises.items():
        quietly(P.select_exercise, ex_id)
        names = {p["email"] for p in P.state["participants"]}
        clash = names & {P.persona(ex, k)[1] for k in list(ex["personas"]) + [""] + [i["from"] for i in ex["injects"]]}
        check(f"{ex_id}: a mailbox for each role, with a short address", len(names) == len(ex["roles"]) and {"exec@ripple.rpl", "security@ripple.rpl", "comms@ripple.rpl", "legal@ripple.rpl"} <= names
              and not clash and all(len(n.split("@")[0]) < 13 for n in names), (names, clash))
    quietly(P.select_exercise, "water-ot-dosing")
    first = boxes()
    quietly(P.select_exercise, "business-paid-in-full")
    quietly(P.select_exercise, "water-ot-dosing")
    check("passwords stay the same when the exercise changes and comes back", boxes() == first and len(set(first.values())) == 5)
    accounts = (BOX / "etc/dovecot/users").read_text()
    check("the mail server is told", all(f"{n}@ripple.rpl:" in accounts for n in first), accounts)
    quietly(P.save_teams, [{"name": "Blue"}, {"name": "Red"}])
    check("each team gets its own", set(boxes("blue")) == set(boxes("red")) == set(first) and boxes("blue") != boxes("red") and not boxes())
    for role in ("OT Engineering", "Legal & Risk"):
        ok, msg, _ = quietly(P.change_mailboxes, {"team": "red", "role": role.lower(), "on": False})
    check("a team can go without a role", ok and set(boxes("red")) == {"exec", "security", "comms"} and len(boxes("blue")) == 5, boxes("red"))
    ex = P.active()
    mail()
    results = {i["id"]: quietly(P.fire, i["id"]) for i in ex["injects"]}
    check("every inject still reaches both teams", all(ok for ok, _ in results.values()), results)
    alone = next(i for i in ex["injects"] if i["to_roles"] == ["OT Engineering"] and "email" in i["channels"])
    quietly(P.fire, alone["id"])
    sent = {tuple(sorted(m[1])) for m in mail()}
    check("one for a role the team doesn't have goes to all of it", ("comms@red.ripple.rpl", "exec@red.ripple.rpl", "security@red.ripple.rpl") in sent and ("engineering@blue.ripple.rpl",) in sent, sent)
    check("and the result says so", "nobody has the role OT Engineering" in P.state["injects"][alone["id"]]["detail"], P.state["injects"][alone["id"]])
    for role in ("exec", "it security"):
        quietly(P.change_mailboxes, {"team": "red", "role": role, "on": False})
    check("a team keeps at least one", not quietly(P.change_mailboxes, {"team": "red", "role": "comms", "on": False})[0] and set(boxes("red")) == {"comms"})
    check("unknown roles and teams are refused", not quietly(P.change_mailboxes, {"team": "red", "role": "x"})[0] and not quietly(P.change_mailboxes, {"team": "", "role": "comms"})[0])
    quietly(P.change_mailboxes, {"team": "red", "role": "exec", "on": True})
    was = boxes("blue")
    quietly(P.change_mailboxes, {"new_passwords": True})
    check("new passwords can be made", set(boxes("blue")) == set(was) and not set(boxes("blue").values()) & set(was.values()))
    quietly(P.save_participants, [row("Ana", "Exec", "Blue")])
    check("listing people replaces the roles' mailboxes", [p["email"] for p in P.state["participants"]] == ["ana@blue.ripple.rpl"] and P.state["mailboxes"] == "people")
    quietly(P.change_mailboxes, {"mode": "roles"})
    check("going back brings back each team's choice", set(boxes("red")) == {"comms", "exec"} and len(boxes("blue")) == 5, boxes("red"))
    quietly(P.save_teams, [{"id": "red"}])
    quietly(P.change_mailboxes, {"mode": "people"})
    check("the list of people is kept meanwhile, and follows the teams", [(p["email"], p["team"]) for p in P.state["participants"]] == [("ana@ripple.rpl", "")], P.state["participants"])
    quietly(P.change_mailboxes, {"mode": "roles"})
    quietly(P.save_teams, [])
    check("without teams it's one set again", set(boxes()) == set(first), boxes())
    old = json.loads((tmp / "panel/state.json").read_text())
    old.update(participants=[row("Old", "Exec")])
    for k in ("mailboxes", "roles_off", "role_passwords", "named_people"):
        del old[k]
    (tmp / "panel/state.json").write_text(json.dumps(old))
    check("a server that already lists people keeps them", P._load_state()["mailboxes"] == "people")
    P.save_state()
    quietly(P.reset, ["run", "mail", "shares", "web"])
    shutil.rmtree(BOX / "srv/ripple/shares")

    # ---- making teams
    quietly(P.select_exercise, "water-ot-dosing")
    ok, msg = quietly(P.save_teams, [{"name": "Blue"}, {"name": "Kākāpō"}])
    check("teams are made, and get plain addresses", ok and [t["id"] for t in P.state["teams"]] == ["blue", "kakapo"], msg)
    keep = [{"id": "blue"}, {"id": "kakapo"}]
    for bad in ("", "!!!", "Injects", "Sent", "blue", "a/b", "St. Kilda", "-x", "x" * 31, "Blue-injects"):
        ok, msg = quietly(P.save_teams, keep + [{"name": bad}])
        check(f"a team can't be called {bad!r}", not ok and len(P.state["teams"]) == 2, msg)
    check("no more teams than the server can hold", not quietly(P.save_teams, [{"name": f"Team {n}"} for n in range(13)])[0])
    check("each team has its own login", len({(P.team_login(t)["username"], P.team_login(t)["password"]) for t in ("blue", "kakapo")}) == 2)
    check("each team's website is on, and the original is off", site("blue.aquaflow-water.rpl")["on"] and site("kakapo.aquaflow-water.rpl")["on"] and not site("aquaflow-water.rpl")["on"])
    check("social media and news are shared", not [s["host"] for s in P.web_sites() if s["team"] and s["host"].split(".", 1)[1] in social] and site("why.rpl") and site("things.rpl"))
    check("with an account for each team that people can tell apart", [P.social_login(t)["username"] for t in ("blue", "kakapo")] == ["aquaflow_water_blue", "aquaflow_water_kakapo"]
          and P.social_login("blue")["password"] == P.team_login("blue")["password"])
    check("the panel says the websites match the exercise", set(P.snapshot()["exercise"]["sites"]) <= {s["host"] for s in P.web_sites() if s["on"]})

    # ---- people
    people = [row("Ana", "Exec", "Blue"), row("Ben", "Comms", "blue"), row("Kim", "Exec", "kakapo"), row("Kai", "Comms", "Kākāpō"),
              dict(row("Out", "Comms", "blue"), email="out@partner.example"), row("Fay", "White Cell")]
    ok, errors, _ = quietly(P.save_participants, people)
    at = {p["name"]: p["email"] for p in P.state["participants"]}
    check("addresses follow the team, and outside ones are left alone",
          at == {"Ana": "ana@blue.ripple.rpl", "Ben": "ben@blue.ripple.rpl", "Kim": "kim@kakapo.ripple.rpl", "Kai": "kai@kakapo.ripple.rpl",
                 "Out": "out@partner.example", "Fay": "fay@ripple.rpl"}, (at, errors))
    check("a team that doesn't exist is refused", not quietly(P.save_participants, people + [row("Lee", "Exec", "Green")])[0])
    moved = [dict(p, team="kakapo") if p["name"] == "Ben" else p for p in P.state["participants"]]
    quietly(P.save_participants, moved)
    check("moving someone moves their address", "ben@kakapo.ripple.rpl" in [p["email"] for p in P.state["participants"]])
    quietly(P.save_participants, people)
    routed = lambda: dict(x.split() for x in (BOX / "etc/postfix/virtual").read_text().splitlines() if x and x[0] != "#")

    # ---- every exercise, with both teams
    for name in P.exercises:
        quietly(P.select_exercise, name)
        ex = P.active()
        quietly(P.save_participants, [row(f"{t} {n}", r, t) for t in ("blue", "kakapo") for n, r in enumerate(ex["roles"])] + [row("Fay", "White Cell")])
        team_of = {p["email"]: p["team"] for p in P.state["participants"]}
        mail()
        problems = {i["id"]: r[1] for i in ex["injects"] for r in [quietly(P.fire, i["id"])] if not r[0]}
        check(f"{name}: every inject reaches both teams", not problems, problems)
        sent = mail()
        mixed = [m for m in sent if len({team_of[a] for a in m[1]}) != 1]
        check(f"{name}: no message goes to two teams", sent and not mixed, mixed[:2])
        copied = [s["host"].split(".", 1)[1] for s in P.web_sites() if s["team"] == "blue"]
        wrong = [(t, x) for frm, to, text in sent for t in [team_of[to[0]]] for x in
                 re.findall(rf"(?<![\w.-])(?:(?:{'blue' if t == 'kakapo' else 'kakapo'}\.)[\w.-]+|{'|'.join(map(re.escape, copied))}|ripple\.rpl(?=/|\b))", frm + "\n" + text) if x != "ripple.rpl"]
        check(f"{name}: addresses in messages are the team's own", not wrong, wrong[:4])
        lost = {m[0] for m in sent if routed().get(m[0].lower()) != WHITE_CELL}
        check(f"{name}: every reply reaches the facilitator", not lost, lost)
        shares = BOX / "srv/ripple/shares"
        files = {t: {p.relative_to(shares / "teams" / t) for p in (shares / "teams" / t).rglob("*") if p.is_file()} for t in ("blue", "kakapo")}
        check(f"{name}: each team gets the files, and nobody else does", files["blue"] and files["blue"] == files["kakapo"] and not (shares / "injects").exists(), files)
        touched = {w["site"] for i in ex["injects"] for w in i["web"]}
        check(f"{name}: website changes happen to the teams' copies, not the original",
              not touched & set(P.state["site_state"]) and all(site(f"{t}.{h}") for t in ("blue", "kakapo") for h in touched & set(hosts)), touched)
        report = quietly(P.reset, ["run", "mail", "shares", "web"])
        check(f"{name}: the reset clears it all", all(r["ok"] for r in report) and not [p for p in shares.rglob("*") if p.is_file()]
              and all(status(s["host"]) == "normal" for s in P.web_sites()) and (shares / "teams/blue/injects").is_dir(), report)

    # ---- one team at a time
    quietly(P.select_exercise, "water-ot-dosing")
    ex = P.active()
    quietly(P.save_participants, people)
    team_of = {p["email"]: p["team"] for p in P.state["participants"]}
    slides = []
    P.show_slide = lambda i: slides.append(i) or ""
    inj = next(i for i in ex["injects"] if i["to_roles"] == ["all"] and "email" in i["channels"])["id"]
    mail()
    quietly(P.fire, inj, teams=["blue"])
    st = P.state["injects"][inj]
    check("an inject can go to one team", {team_of[a] for m in mail() for a in m[1]} == {"blue"} and st["status"] == "pending", st)
    check("its slide waits for the others", not slides)
    quietly(P.fire, inj)
    check("sending it then reaches only the rest", {team_of[a] for m in mail() for a in m[1]} == {"kakapo"} and st["status"] == "fired", st)
    check("and shows the slide", slides == [inj], slides)
    quietly(P.fire, inj, teams=["blue"])
    check("a second copy for one team doesn't move the slides", slides == [inj] and st["status"] == "fired", slides)
    check("an unknown team is refused", not quietly(P.fire, inj, teams=["green"])[0] and st["status"] == "fired", st)
    real, P.send_mail = P.send_mail, lambda *a, **k: (_ for _ in ()).throw(OSError("no")) if any("kakapo" in x for x in a[2]) else real(*a, **k)
    P.set_inject(inj, "requeue")
    ok, _ = quietly(P.fire, inj)
    check("a failure for one team is shown", not ok and st["status"] == "failed" and st["teams"]["blue"]["status"] == "fired", st)
    P.send_mail = real
    mail()
    quietly(P.fire, inj)
    check("and trying again doesn't bother the other", {team_of[a] for m in mail() for a in m[1]} == {"kakapo"} and st["status"] == "fired", st)

    letter = {"from_name": "Boss", "from_email": "boss@ripple.rpl", "to_roles": ["all"], "subject": "Hi", "body": "See aquaflow-water.rpl"}
    quietly(P.adhoc, dict(letter, teams=["blue"]))
    sent = mail()
    check("a one-off email can go to one team, from its own domain", len(sent) == 1 and sent[0][0] == "boss@blue.ripple.rpl" and "blue.aquaflow-water.rpl" in sent[0][2], sent)
    quietly(P.adhoc, dict(letter, to_emails="extra@ripple.rpl"))
    check("one for everyone is a separate message for each", sorted(len(m[1]) for m in mail()) == [1, 2, 3])

    # ---- resetting one team
    inj = next(i for i in ex["injects"] if any(w["action"] == "deface" for w in i["web"]) or any(w["action"] == "outage" for w in i["web"]))
    host = inj["web"][0]["site"]
    P.set_site(f"blue.{host}", "deface")
    P.set_site(f"kakapo.{host}", "deface")
    drop = next(i for i in ex["injects"] if i["drop"])["id"]
    quietly(P.fire, drop)
    asked = []
    P.run = lambda cmd, **kw: (asked.append(" ".join(ripple_panel.fmt_tokens(cmd, **kw))), (True, ""))[1]
    P.cfg.update(site_content_command="rewind", team_reset_commands=["social-reset {team}"])
    P.state["site_content_at"] = 5
    before = json.dumps(P.state["injects"])
    report = quietly(P.reset, [s["id"] for s in P.reset_preview("blue") if not s.get("disabled")], "blue")
    left = {p.relative_to(BOX / "srv/ripple/shares/teams").parts[0] for p in (BOX / "srv/ripple/shares/teams").rglob("*") if p.is_file()}
    check("resetting one team leaves the other alone", all(r["ok"] for r in report) and status(f"blue.{host}") == "normal"
          and status(f"kakapo.{host}") == "defaced" and left == {"kakapo"}, (report, left))
    check("its mail, writing and posts are cleared", {"rewind restore blue", "social-reset blue"} <= set(asked) and any("ana@blue" in a for a in asked)
          and not any("kakapo" in a or "Kākāpō" in a or "Fay" in a or "fay@" in a for a in asked), asked)
    check("the clock and injects stay as they are", json.dumps(P.state["injects"]) == before and P.state["site_content_at"] == 5)

    # ---- the facilitator's mailbox
    asked.clear()
    P.cfg["dry_run"] = False
    P.sort_mail()
    P.cfg["dry_run"] = True
    check("mail is sorted into a folder for each team", "doveadm move -u facilitator@ripple.rpl Blue mailbox INBOX HEADER From @blue.ripple.rpl" in asked
          and any(a.endswith("From out@partner.example") and " Blue " in a for a in asked), asked)
    check("the facilitator can be reached at the team's own domain", routed().get("facilitator@blue.ripple.rpl") == WHITE_CELL)

    # ---- the sheets
    sheets = {t["id"]: t for t in P.sheets.teams_access()}
    blue = json.dumps(sheets["blue"])
    check("a team's sheet has its own login and people", P.team_login("blue")["password"] in blue and "ana@blue" in blue and "http://blue.aquaflow-water.rpl" in blue, blue)
    check("and nothing of the other's", "kakapo" not in blue and P.team_login("kakapo")["password"] not in blue and "Fay" not in blue)

    # ---- starting, and taking teams away
    P.state["team_setup"]["status"] = "working"
    check("the clock waits until the teams' websites are ready", not P.clock_action("start")[0])
    P.state["team_setup"]["status"] = "ready"
    quietly(P.clock_action, "start")
    check("teams can't change while an exercise runs", not quietly(P.save_teams, [])[0])
    quietly(P.clock_action, "end")
    pw = P.team_login("blue")["password"]
    quietly(P.save_teams, [{"id": "blue"}])
    at = {p["name"]: (p["email"], p["team"]) for p in P.state["participants"]}
    check("a team that's taken away goes completely", not site("kakapo.aquaflow-water.rpl") and not [k for k in P.state["site_state"] if k.startswith("kakapo.")])
    check("its people stay on the list", at["Kim"] == ("kim@ripple.rpl", ""), at)
    check("the other keeps its login", P.team_login("blue")["password"] == pw)
    quietly(P.save_teams, [])
    check("without teams, the original website is back on", site("aquaflow-water.rpl")["on"] and not site("blue.aquaflow-water.rpl"), (P.state["team_setup"], [(s["host"], s["on"]) for s in P.web_sites()], P.state["log"][-4:]))
    mail()
    quietly(P.fire, next(i for i in ex["injects"] if i["to_roles"] == ["all"])["id"])
    check("and one message goes to everyone", len(mail()) == 1)
    check("and the organisation's account has its plain name", P.social_login()["username"] == "aquaflow_water", P.social_login())

    # ---- websites are only here while the exercise needs them
    quietly(P.reset, [s["id"] for s in P.reset_preview()])
    check("a full reset leaves nothing to warn about", not P.state["used"] and not P.clear_warning("business-paid-in-full") and not P.clear_warning(teams=[1]))
    quietly(P.change_mailboxes, {"mode": "roles"})
    mine = "our-own-site.rpl"
    (BOX / "var/www/html" / mine).mkdir()
    (BOX / "etc/nginx/sites-available" / mine).write_text(f"server {{ listen 80; server_name {mine}; }}\n")
    P.cfg["sites_list_file"] = str(REPO / "platform-build/provision/config/sites.list")
    here = lambda: {s["host"] for s in P.web_sites()} - {mine, *social}
    uses = lambda: set(P.exercise_uses(P.active()))
    always = lambda: {mine, *social} <= {s["host"] for s in P.web_sites()}
    choose = lambda ex_id, **kw: quietly(ripple_panel.Handler.route, type("H", (), {"panel": P})(), "/api/exercise/select", dict(kw, id=ex_id), "")
    check("the list of websites is read", len(P.catalogue()) == 14 and all(s["title"] and s["kind"] for s in P.catalogue()), P.catalogue())
    for ex_id in ("business-paid-in-full", "ransomware--water", "water-ot-dosing"):
        choose(ex_id)
        check(f"{ex_id}: only its own websites are on the server, and the shared ones stay", here() == uses() and always(), here() ^ uses())
        check(f"{ex_id}: the ones it starts with are on", {h for h in here() if site(h)["on"]} == set(P.exercise_sites(P.active())), here())
    check("messages to the addresses on its websites reach the facilitator", f"hello@aquaflow-water.rpl {WHITE_CELL}" in (BOX / "etc/postfix/virtual").read_text())
    check("the builder still offers every website", {s["host"] for s in P.known_sites()} == {s["host"] for s in P.catalogue()} | {mine, *social})
    quietly(P.save_teams, [{"name": "Blue"}, {"name": "Red"}])
    check("with teams, only their copies are here", here() == {f"{t}.{h}" for t in ("blue", "red") for h in uses()} and always(), here())
    was = P.social_login("blue")
    quietly(P.save_teams, [{"id": "blue"}, {"id": "red"}, {"name": "Green"}])
    check("a team can be added later", here() == {f"{t}.{h}" for t in ("blue", "red", "green") for h in uses()} and P.social_login("blue") == was, here())
    choose("business-paid-in-full")
    check("another exercise replaces every team's websites", here() == {f"{t}.{h}" for t in ("blue", "red", "green") for h in uses()} and not site("blue.aquaflow-water.rpl"), here())
    quietly(P.save_teams, [])
    check("one group is back at the ordinary addresses", here() == uses(), here())

    # ---- and nothing a group did is lost without asking
    choose("water-ot-dosing")
    quietly(P.clock_action, "start")
    quietly(P.fire, next(i for i in ex["injects"] if i["drop"])["id"])
    check("an exercise can't be changed while it runs", not choose("business-paid-in-full", confirm=True)["ok"] and P.active()["id"] == "water-ot-dosing")
    quietly(P.clock_action, "end")
    quietly(P.set_site, "aquaflow-water.rpl", "deface")
    dropped = lambda: [p for p in (BOX / "srv/ripple/shares").rglob("*") if p.is_file()]
    r = choose("business-paid-in-full")
    check("after it has run, changing it warns first and changes nothing", not r["ok"] and "can't be undone" in r["confirm"] and P.active()["id"] == "water-ot-dosing" and dropped() and here() == uses(), r)
    check("so does adding teams", "Adding teams" in P.clear_warning(teams=[{"name": "Blue"}]))
    check("choosing the same one doesn't", choose("water-ot-dosing")["ok"] and dropped())
    old_site = BOX / "var/www/html/aquaflow-water.rpl/changed"
    old_site.write_text("x")
    r = choose("ransomware--water", confirm=True)
    check("once confirmed, everything is cleared", r["ok"] and not dropped() and here() == uses() and not P.state["used"], (r, dropped(), here()))
    check("and a website both exercises use is made again", site("aquaflow-water.rpl") and not old_site.exists() and status("aquaflow-water.rpl") == "normal")
    P.state["used"] = True
    old_site.write_text("x")
    quietly(P.save_teams, [{"name": "Blue"}])
    check("teams start with websites nobody has changed", here() == {f"blue.{h}" for h in uses()} and not (BOX / "var/www/html/blue.aquaflow-water.rpl/changed").exists() and not P.state["used"])
    quietly(P.save_teams, [])
    answers = {"platform_name": "RIPPLE", "sector": "Water", "incident_type": ""}
    P.state["used"] = True
    check("the wizard doesn't warn when the exercise still fits", not P.setup_warning(answers))
    check("it does when the sector changes", "can't be undone" in P.setup_warning(dict(answers, sector="Energy")))
    ok, msg = quietly(P.finish_setup, dict(answers, sector="Energy"), "")
    check("changing the sector clears the last sector's websites and mailboxes", ok and not P.active() and not here() and always() and not P.state["participants"] and not P.social_login()["username"], (msg, here()))
    check("the wizard only asks about the shared websites and your own", all(s["host"] in (mine, *social) for s in P.setup_options()["websites"]), P.setup_options()["websites"])
    quietly(P.finish_setup, dict(answers, sector="Energy", incident_type="Ransomware"), "")
    check("and makes the new one's when one exercise fits", P.active()["sector"] == "Energy" and here() == uses() and P.state["participants"], here())
    choose("water-ot-dosing")

    # ---- the command that makes everything on a real server
    script = tmp / "make-teams"
    script.write_text("#!/usr/bin/env python3\nimport json, pathlib, sys\n"
                      f"d = json.load(sys.stdin)\npathlib.Path({str(tmp / 'asked.json')!r}).write_text(json.dumps(d))\nsys.exit('disk is full' if d['teams'] else 0)\n")
    script.chmod(0o755)
    P.cfg["dry_run"], P.sys_path = False, lambda p: BOX / str(p).lstrip("/")
    P.cfg.update(teams_command=str(script), after_account_change=[], nginx_test_cmd="true", nginx_reload_cmd="true", site_content_command="")
    wait = lambda: [t.join(20) for t in threading.enumerate() if t is not threading.current_thread()]
    quietly(P.set_up_teams)
    wait()
    d = json.loads((tmp / "asked.json").read_text())
    check("one group still gets a login for its own website", d["own"] == ["aquaflow-water.rpl"] and d["teams"] == [] and d["single"]["password"] and P.state["team_setup"]["status"] == "ready", (d, P.state["team_setup"]))
    quietly(P.save_teams, [{"name": "Blue"}])
    wait()
    check("a problem is shown to the facilitator", P.state["team_setup"]["status"] == "failed" and "disk is full" in P.state["team_setup"]["msg"], P.state["team_setup"])
finally:
    shutil.rmtree(tmp)

print("All passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
