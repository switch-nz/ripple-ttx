"""Notes, participants' feedback and the report for each run of an exercise.

A report begins when the clock starts from zero. What was sent, and when, goes in by itself, and the facilitators add
notes, results and actions. Each is its own file in the reports folder beside the state file, so rewinding,
a reset or choosing another exercise never touches one. Only somebody signed in to the panel can read them.

Participants can answer a few questions at team.rpl/feedback while the facilitator has it open. No names are asked for or kept.
"""
import json
import re
import secrets
import time
from html import escape

from exercise_builder import SOCIAL_SITES
from team_sheets import PLAIN, qr_svg

KINDS = {"well": "Went well", "improve": "To improve", "decision": "Decision", "note": "Note"}
LOG_KINDS = {"happened": "What happened", "decision": "Decision", "action": "Action"}  # in the teams' own logs (team_log.py)
RATINGS = {"met": "Met", "partly": "Partly met", "not": "Not met yet", "untested": "Not tested"}
QUESTIONS = [("real", "The exercise felt realistic"), ("role", "I knew what my role was"), ("pace", "The pace was about right"),
             ("ready", "I feel better prepared for a real incident")]
COMMENTS = [("well", "What went well?"), ("improve", "What should we improve before a real incident?"), ("other", "Anything else?")]
SCALE = ["Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"]
MAX_ANSWERS, MAX_NOTES, MAX_LIST, MAX_EVENTS = 400, 1000, 60, 3000
ID = re.compile(r"\d{8}-\d{6}-[a-z0-9]{4}")


class Problem(Exception):
    """Something to tell the facilitator."""


def objectives(briefing: str) -> list:
    """The numbered lines under "Key learning objectives:" in an exercise's briefing."""
    found, inside = [], False
    for line in briefing.splitlines():
        m = re.match(r"\s*(?:\d{1,2}[.)]|[-*•])\s+(\S.*)", line)
        if re.match(r"\s*(key |learning )*objectives\s*:?\s*$", line, re.I):
            inside = True
        elif inside and m:
            found.append(m[1].strip()[:300])
        elif inside and line.strip():
            break
    return found[:MAX_LIST]


def text(value, limit: int) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(value or "").replace("\r\n", "\n")).strip()[:limit]


def clock(seconds) -> str:
    m = int(max(0, seconds)) // 60
    return f"{m // 60}:{m % 60:02d}"


def new_id() -> str:
    return secrets.token_hex(4)


def in_words(f: dict) -> str:
    """What first_responses.py recorded, in words, to follow the team's name."""
    if f["kind"] == "reply":
        return f"First reply to \"{f['text']}\", {minutes(f['after'])} after it was sent"
    if f["kind"] == "post":
        return f"First post on social media, on {SOCIAL_SITES.get(f['key'], f['key'])}: \"{f['text']}\""
    return f"First change to its website, {f['key']}: \"{f['text']}\""


def minutes(seconds: int) -> str:
    return f"{seconds // 60} min" if seconds >= 60 else "under a minute"


class Reports:
    def __init__(self, panel):
        self.p = panel
        self.rev = 0  # goes up with every change, so open panels know to fetch again
        self._teams = (None, [])

    # ---- files
    def folder(self):
        return self.p.local_path(self.p.cfg["state_file"]).with_name("reports")

    def read(self, rid) -> dict:
        try:
            if not ID.fullmatch(str(rid)):
                raise ValueError
            r = json.loads((self.folder() / f"{rid}.json").read_text(encoding="utf-8"))
            return dict({"log": [], "takers": {}, "full_log": True, "firsts": []}, **r)  # what older reports don't have
        except (OSError, ValueError):
            raise Problem("That report isn't here any more.") from None

    def write(self, r: dict) -> None:
        self.p.write_private(self.folder() / f"{r['id']}.json", json.dumps(r, ensure_ascii=False, indent=1))
        self.rev += 1

    def ids(self) -> list:
        """Newest first."""
        return sorted((f.stem for f in self.folder().glob("*.json") if ID.fullmatch(f.stem)), reverse=True)

    def current(self) -> str:
        """The report of the exercise that's running or has just ended."""
        return self.p.state.get("report", "")

    # ---- filled in by the panel. None of these may ever stop an exercise
    def begin(self, ex: dict) -> None:
        with self.p.lock:
            try:
                self._drop_false_start()
                rid = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
                self.write({"id": rid, "title": ex["title"], "sector": ex.get("sector", ""), "incident_type": ex.get("incident_type", ""), "started": time.time(), "ended": 0, "length": 0,
                            "rehearsal": self.p.dry, "teams": [{"id": t["id"], "name": t["name"]} for t in self.p.state["teams"]], "summary": "",
                            "objectives": [{"id": new_id(), "text": o, "ratings": {}, "comment": ""} for o in objectives(ex.get("briefing", ""))],
                            "actions": [], "notes": [], "events": [], "feedback": [], "log": [], "firsts": [], "takers": dict(self.p.state["note_takers"]), "full_log": True})
                self.p.state.update(report=rid, feedback_open="")
                self.p.firsts.begin()
            except (OSError, Problem) as e:
                self.p.state["report"] = ""
                self.p.log("error", f"This exercise won't have a report: {e}")
            self.p.save_state()
        self.event("clock", "Exercise started")

    def _drop_false_start(self) -> None:
        """The last run was started and stopped within two minutes, and nobody wrote anything."""
        try:
            r = self.read((self.ids() or [""])[0])
        except Problem:
            return
        if max(r["length"], *(e["el"] for e in r["events"]), 0) < 120 and not (r["notes"] or r["firsts"] or r["log"] or r["actions"] or r["feedback"] or r["summary"]
                                                                            or any(o["ratings"] or o["comment"] for o in r["objectives"])):
            (self.folder() / f"{r['id']}.json").unlink(missing_ok=True)

    def event(self, kind: str, what: str, teams: list = ()) -> None:
        """Something happened in the exercise. teams: names, when it wasn't everyone."""
        with self.p.lock:
            if not self.current():
                return
            try:
                r, el = self.read(self.current()), self.p.elapsed()
                if len(r["events"]) < MAX_EVENTS:
                    r["events"].append({"el": round(el), "t": time.time(), "kind": kind, "text": what[:300], "teams": list(teams)})
                r["length"] = max(r["length"], round(el))
                if kind == "end":
                    r["ended"] = time.time()
                self.write(r)
            except (OSError, Problem) as e:
                self.p.state["report"] = ""
                self.p.log("error", f"The report stopped recording: {e}")

    # ---- the Report tab
    def brief(self) -> dict:
        """For the panel's status: enough to know when to fetch again."""
        return {"id": self.current(), "rev": self.rev, "feedback": self.p.state.get("feedback_open", ""), "teams": self.by_team()}

    def by_team(self) -> list:
        """For the Run tab: what each team in this run has been seen to do."""
        with self.p.lock:
            now = (self.current(), self.rev)
            if self._teams[0] != now:
                rows = []
                try:
                    r = self.read(now[0]) if now[0] else None
                except Problem:
                    r = None
                for t in (r["teams"] or [{"id": "", "name": ""}]) if r else []:
                    mine = [f for f in r["firsts"] if f["team"] == t["id"]]
                    replies = [f for f in mine if f["kind"] == "reply"]
                    at = lambda kind: next((f["el"] for f in mine if f["kind"] == kind), None)
                    rows.append({"id": t["id"], "name": t["name"], "replies": len(replies), "reply": replies[-1]["el"] if replies else None, "reply_to": replies[-1]["text"] if replies else "",
                                 "post": at("post"), "site": at("site")})
                self._teams = (now, rows)
            return self._teams[1]

    def view(self, rid: str = "") -> dict:
        with self.p.lock:
            ids = self.ids()
            rid = rid if rid in ids else self.current() if self.current() in ids else (ids or [""])[0]
            past = []
            for i in ids[:200]:
                try:
                    r = self.read(i)
                    past.append({k: r[k] for k in ("id", "title", "started", "rehearsal")})
                except (Problem, KeyError):
                    continue
            address = self.address()
            return {"ok": True, "reports": past, "report": self._shown(rid) if rid else None, "current": self.current(), "kinds": KINDS, "log_kinds": LOG_KINDS, "ratings": RATINGS,
                    "questions": QUESTIONS, "comments": COMMENTS, "feedback_open": self.p.state.get("feedback_open", ""), "address": address, "log_address": self.p.team_log.address(), "qr": self._qr()}

    def _shown(self, rid: str) -> dict:
        r = self.read(rid)
        return dict(r, firsts=[dict(f, said=in_words(f)) for f in r["firsts"]])

    def change(self, d: dict, who: dict = None) -> dict:
        """One change to one report. Each is small, so two facilitators can write at the same time. who: whose login it came from (people.py)."""
        who = who or {"id": "", "name": "", "role": "main"}
        do = {"note": lambda r, d: self._note(r, d, who), "note-delete": self._delete("notes"), "objective": self._objective, "objective-delete": self._delete("objectives"),
              "action": self._action, "action-delete": self._delete("actions"), "summary": self._summary, "log-pick": self._pick, "full-log": self._full_log, "answer-delete": self._delete("feedback")}.get(d.get("do"))
        with self.p.lock:
            rid = str(d.get("id") or self.current())
            r = self.read(rid)
            if who["role"] == "observer":
                if d.get("do") not in ("note", "note-delete"):
                    raise Problem("Observers can only write notes.")
                if d.get("item") and not any(n["id"] == d["item"] and n.get("by_id") == who["id"] for n in r["notes"]):
                    raise Problem("You can only change your own notes.")
            if d.get("do") == "delete":
                if rid == self.current() and self.p.state["clock"]["status"] in ("running", "paused"):
                    raise Problem("End the exercise before deleting its report.")
                (self.folder() / f"{rid}.json").unlink()
                for k in ("report", "feedback_open"):
                    if self.p.state.get(k) == rid:
                        self.p.state[k] = ""
                self.rev += 1
                self.p.save_state()
                return self.view()
            if d.get("do") == "feedback":
                if d.get("open") and not self.address():
                    raise Problem("This server has no address for the feedback form.")
                self.p.state["feedback_open"] = rid if d.get("open") else ""
                self.rev += 1
                self.p.log("info", f"Feedback form {'open' if d.get('open') else 'closed'}")
                self.p.save_state()
                return self.view(rid)
            if not do:
                raise Problem("Unknown change")
            do(r, d)
            self.write(r)
            return self.view(rid)

    @staticmethod
    def _one(items: list, iid, new: dict, most: int) -> dict:
        """The item with this id, or a new one at the end."""
        if iid:
            for x in items:
                if x["id"] == iid:
                    return x
            raise Problem("Someone else has deleted that.")
        if len(items) >= most:
            raise Problem("This report has no room for more of those.")
        items.append(dict(new, id=new_id()))
        return items[-1]

    @staticmethod
    def _delete(where):
        def do(r, d):
            r[where] = [x for x in r[where] if x["id"] != d.get("item")]
        return do

    def _team(self, r, value) -> str:
        return value if value in [t["id"] for t in r["teams"]] else ""

    def _note(self, r, d, who):
        words = text(d.get("text"), 4000)
        if not words and not d.get("quick"):  # a quick note is one tap, and the words can come later
            raise Problem("Write something first.")
        try:
            el = min(max(0, int(d["el"])), 360000)
        except (KeyError, TypeError, ValueError):
            el = round(self.p.elapsed()) if r["id"] == self.current() else r["length"]
        n = self._one(r["notes"], d.get("item"), {"by": who["name"], "by_id": who["id"]}, MAX_NOTES)  # who wrote it stays, whoever edits it
        n.update(el=el, kind=d.get("kind") if d.get("kind") in KINDS else "note", text=words, team=self._team(r, d.get("team")),
                 objective=d.get("objective") if d.get("objective") in [o["id"] for o in r["objectives"]] else "")

    def _objective(self, r, d):
        words = text(d.get("text"), 300)
        if not d.get("item") and not words:
            raise Problem("Write the objective first.")
        o = self._one(r["objectives"], d.get("item"), {"text": "", "ratings": {}, "comment": ""}, MAX_LIST)
        if words:
            o["text"] = words
        if "comment" in d:
            o["comment"] = text(d["comment"], 2000)
        if "rating" in d:
            team = self._team(r, d.get("team"))
            o["ratings"].pop(team, None)
            if d["rating"] in RATINGS:
                o["ratings"][team] = d["rating"]

    def _action(self, r, d):
        if not d.get("item") and not text(d.get("what"), 500):
            raise Problem("Write what needs doing first.")
        a = self._one(r["actions"], d.get("item"), {"what": "", "who": "", "when": ""}, MAX_LIST)
        for k, most in (("what", 500), ("who", 100), ("when", 60)):
            if k in d and (d[k] or k != "what"):
                a[k] = text(d[k], most)

    @staticmethod
    def _summary(r, d):
        r["summary"] = text(d.get("text"), 6000)

    @staticmethod
    def _pick(r, d):
        for e in r["log"]:
            if e["id"] == d.get("item"):
                e["pick"] = bool(d.get("on"))

    @staticmethod
    def _full_log(r, d):
        r["full_log"] = bool(d.get("on"))

    # ---- the feedback form, which anyone on the network can open while it's on
    def address(self) -> str:
        base = self.p.sheets.address()
        return f"{base}/feedback" if base else ""

    def _qr(self) -> str:
        address = self.address()
        return qr_svg(address).replace("Scan to open this sheet", "Scan to open the feedback form") if address else ""

    def feedback_page(self, answered: str = ""):
        """answered: the report this browser has already answered about."""
        rid = self.p.state.get("feedback_open", "")
        try:
            r = self.read(rid) if rid else None
        except Problem:
            r = None
        if not r:
            body = "<h1>The feedback form isn't open</h1><p>Your facilitator will tell you when it is. Then reload this page.</p>"
        elif answered == rid:
            body = "<h1>Thank you</h1><p>Your answers have been sent. You can close this page.</p>"
        else:
            teams = "".join(f'<label><input type="radio" name="team" value="{escape(t["id"])}"> {escape(t["name"])}</label>' for t in r["teams"])
            rate = "".join(f'<fieldset><legend>{q}</legend><div class="scale">'
                           + "".join(f'<label><input type="radio" name="{k}" value="{n}"><span>{word}</span></label>' for n, word in enumerate(SCALE, 1))
                           + "</div></fieldset>" for k, q in QUESTIONS)
            write = "".join(f'<label for="c-{k}">{q}</label><textarea id="c-{k}" name="c-{k}" maxlength="1500" rows="3"></textarea>' for k, q in COMMENTS)
            body = (f'<h1>How was the exercise?</h1><p>{escape(r["title"])}</p><p class="more">Your name isn\'t asked for or recorded. Skip any question you like.</p>'
                    f'<form method="post" action="feedback">{f"<fieldset><legend>Your team</legend>{teams}</fieldset>" if teams else ""}{rate}{write}<button>Send</button></form>')
        return self.p.sheets._page("Feedback", f'<style>{FORM_CSS}</style><main class="ask form">{self.p.sheets._logo(False)}{body}</main>', PLAIN)

    def answer(self, form: dict) -> str:
        """Keeps one person's answers. Returns the report they're in, or blank if the form is closed."""
        one = lambda k: (form.get(k) or [""])[0]
        with self.p.lock:
            rid = self.p.state.get("feedback_open", "")
            try:
                r = self.read(rid) if rid else None
            except Problem:
                r = None
            if not r:
                return ""
            a = {"id": new_id(), "team": self._team(r, one("team")), "ratings": {k: int(one(k)) for k, _ in QUESTIONS if one(k) in ("1", "2", "3", "4", "5")},
                 "comments": {k: text(one(f"c-{k}"), 1500) for k, _ in COMMENTS if text(one(f"c-{k}"), 1500)}}
            if (a["ratings"] or a["comments"]) and len(r["feedback"]) < MAX_ANSWERS:
                r["feedback"].append(a)
                self.write(r)
            return rid

    def sign(self):
        """The form's address, big enough to show on the room's screen."""
        address = self.address()
        shown = re.sub(r"^http://", "", address)
        return self.p.sheets._page("Feedback", f'<style>{SIGN_CSS}</style><main class="sign">{self.p.sheets._logo(False)}<h1>Tell us how it went</h1>'
                                   f'<p>Join the exercise network, then scan this or open</p><p class="to">{escape(shown)}</p>{self._qr()}</main>', PLAIN)

    # ---- the printed report
    def print_page(self, rid: str):
        r = self.read(rid)
        names = {t["id"]: t["name"] for t in r["teams"]}
        many = bool(names)
        para = lambda s: "".join(f"<p>{escape(p)}</p>" for p in re.split(r"\n\s*\n", s) if p.strip())
        day = time.localtime(r["started"])
        facts = [("Date", f"{day.tm_mday} {time.strftime('%B %Y', day)}"), ("Started", time.strftime("%H:%M", day)), ("Length", f"{r['length'] // 3600} h {r['length'] % 3600 // 60} min" if r["length"] >= 3600 else f"{r['length'] // 60} min")]
        if many:
            facts.append(("Teams", ", ".join(names.values())))
        facts += [(k, r[v]) for k, v in (("Sector", "sector"), ("Incident", "incident_type")) if r.get(v)]
        out = "".join(f"<div><dt>{k}</dt><dd>{escape(v)}</dd></div>" for k, v in facts)
        out = (f'<header class="top"><div><p class="kind">{"Rehearsal report" if r["rehearsal"] else "Exercise report"}</p><h1>{escape(r["title"])}</h1></div>{self.p.sheets._logo(False)}</header><dl class="facts">{out}</dl>')
        if r["summary"]:
            out += f"<section><h2>Summary</h2>{para(r['summary'])}</section>"

        if r["objectives"]:
            cols = names or {"": "Result"}
            rows = ""
            for i, o in enumerate(r["objectives"], 1):
                cells = "".join(f'<td class="rate {escape(o["ratings"].get(t, ""))}">{RATINGS.get(o["ratings"].get(t), "Not rated")}</td>' for t in cols)
                rows += f'<tr><td>{i}. {escape(o["text"])}{para(o["comment"]) if o["comment"] else ""}</td>{cells}</tr>'
            out += f'<section><h2>Objectives</h2><table><thead><tr><th>Objective</th>{"".join(f"<th>{escape(n)}</th>" for n in cols.values())}</tr></thead><tbody>{rows}</tbody></table></section>'

        number = {o["id"]: i for i, o in enumerate(r["objectives"], 1)}
        by_time = sorted((n for n in r["notes"] if n["text"]), key=lambda n: n["el"])  # a quick note that nobody finished says nothing to a reader

        def about(n):
            bits = [clock(n["el"])] + ([names[n["team"]]] if n["team"] in names else []) + ([f"objective {number[n['objective']]}"] if n["objective"] in number else [])
            return ", ".join(bits + ([f"noted by {n['by']}"] if n.get("by") else []))
        for kind, title in (("well", "What went well"), ("improve", "What to improve"), ("decision", "Decisions")):
            these = [n for n in by_time if n["kind"] == kind]
            if these:
                out += f"<section><h2>{title}</h2><ul class=\"notes\">" + "".join(f'<li>{para(n["text"])}<span class="more">{escape(about(n))}</span></li>' for n in these) + "</ul></section>"

        if r["firsts"]:
            cols = names or {"": "The team"}
            seen = {(f["team"], f["kind"], f["key"] if f["kind"] == "reply" else ""): f for f in r["firsts"]}
            rows = [(f'Reply to “{f["text"]}”', "reply", f["key"]) for f in {f["key"]: f for f in r["firsts"] if f["kind"] == "reply"}.values()]
            rows += [(title, kind, "") for title, kind in (("Post on social media", "post"), ("Change to its website", "site")) if any(f["kind"] == kind for f in r["firsts"])]

            def cell(f):
                return "Not seen" if not f else f"{minutes(f['after'])} later" if f["kind"] == "reply" else f"at {clock(f['el'])}"
            out += ('<section><h2>First responses</h2><p class="more">Recorded automatically. Only replies made with the Reply button, posts from the organisation\'s own account and changes made with '
                    'the team\'s website login are seen, so “Not seen” doesn\'t mean that a team did nothing.</p><table><thead><tr><th>First</th>' + "".join(f"<th>{escape(n)}</th>" for n in cols.values())
                    + "</tr></thead><tbody>" + "".join(f"<tr><td>{escape(title)}</td>" + "".join(f"<td>{cell(seen.get((t, kind, key)))}</td>" for t in cols) + "</tr>" for title, kind, key in rows)
                    + "</tbody></table></section>")

        def log_of(team, picked):
            these = [e for e in r["log"] if e["team"] == team and (e["pick"] or not picked)]
            kept = f' <span class="more">kept by {escape(r["takers"][team])}</span>' if r["takers"].get(team) else ""
            rows = "".join(f"<tr><td>{clock(e['el'])}</td><td><b>{LOG_KINDS[e['kind']]}.</b> {escape(e['text'])}</td></tr>" for e in these)
            return f'<h3>{escape(names.get(team) or "Everyone")}{kept}</h3><table class="times"><tbody>{rows}</tbody></table>' if these else ""
        picked = "".join(log_of(t, True) for t in names or [""])
        if picked:
            out += f"<section><h2>From the teams' own logs</h2>{picked}</section>"

        if r["actions"]:
            out += ("<section><h2>Agreed actions</h2><table><thead><tr><th>Action</th><th>Who</th><th>By when</th></tr></thead><tbody>"
                    + "".join(f"<tr><td>{escape(a['what'])}</td><td>{escape(a['who'])}</td><td>{escape(a['when'])}</td></tr>" for a in r["actions"]) + "</tbody></table></section>")

        if r["feedback"]:
            people = len(r["feedback"])
            rows = ""
            for k, q in QUESTIONS:
                given = [a["ratings"][k] for a in r["feedback"] if k in a["ratings"]]
                if given:
                    agree = sum(g >= 4 for g in given)
                    rows += f"<tr><td>{q}</td><td>{sum(given) / len(given):.1f} out of 5</td><td>{agree} of {len(given)}</td></tr>"
            out += f"<section><h2>What participants said</h2><p>{people} {'person' if people == 1 else 'people'} answered.</p>"
            if rows:
                out += f"<table><thead><tr><th>Statement</th><th>Average</th><th>Agreed</th></tr></thead><tbody>{rows}</tbody></table>"
            for k, q in COMMENTS:
                said = [a["comments"][k] for a in r["feedback"] if k in a["comments"]]
                if said:
                    out += f'<h3>{q}</h3><ul class="notes">' + "".join(f"<li>{para(s)}</li>" for s in said) + "</ul>"
            out += "</section>"

        what = [(e["el"], 0, escape(e["text"]) + (f' <span class="more">({escape(", ".join(e["teams"]))})</span>' if e["teams"] else "")) for e in r["events"]]
        # Says who wrote each line: the facilitators' notes and a team's own log can disagree
        what += [(n["el"], 1, f'<b>{KINDS[n["kind"]]}{escape(": " + names[n["team"]]) if n["team"] in names else ""}.</b> {escape(n["text"])} <span class="more">({escape(n["by"]) if n.get("by") else "facilitator"}\'s note)</span>') for n in by_time]
        what += [(e["el"], 2, f'<b>{LOG_KINDS[e["kind"]]}{escape(": " + names[e["team"]]) if e["team"] in names else ""}.</b> {escape(e["text"])} <span class="more">(team\'s log)</span>')
                 for e in r["log"] if e["pick"]]
        what += [(f["el"], 3, f'{f"<b>{escape(names[f["team"]])}.</b> " if f["team"] in names else ""}{escape(in_words(f))} <span class="more">(recorded automatically)</span>') for f in r["firsts"]]
        if what:
            out += ('<section><h2>Timeline</h2><table class="times"><thead><tr><th>Time</th><th>What happened</th></tr></thead><tbody>'
                    + "".join(f"<tr><td>{clock(el)}</td><td>{t}</td></tr>" for el, _, t in sorted(what, key=lambda w: w[:2])) + "</tbody></table></section>")
        whole = "".join(log_of(t, False) for t in names or [""]) if r["full_log"] else ""
        if whole:
            out += f'<section class="appendix"><h2>The teams\' logs in full</h2>{whole}</section>'
        bar = '<div class="bar"><button onclick="print()">Print or save as PDF</button></div>'
        fiction = '<p class="fiction">The organisations, people and events in the exercise are made up.</p>'
        return self.p.sheets._page(f"Report: {r['title']}", f"<style>{REPORT_CSS}</style>{bar}<article class=\"report\">{out}{fiction}</article>", PLAIN, script="print()")


FORM_CSS = """
.form{max-width:640px;margin:24px auto}.form form{gap:14px}.form fieldset{border:0;border-top:1px solid #d5dae0;margin:0;padding:12px 0 0;min-width:0}
.form legend{font-weight:600;float:left;width:100%;margin-bottom:8px}.form legend+*{clear:both}.form fieldset label{font-weight:400;display:inline-flex;gap:6px;align-items:center;margin-right:16px;padding:6px 0}
.scale{display:grid;grid-template-columns:repeat(5,1fr);gap:6px}.form .scale label{flex-direction:column;margin:0;padding:10px 4px;border:1px solid #c5ccd4;border-radius:8px;text-align:center;font-size:.85rem;line-height:1.2;cursor:pointer}
.form .scale label:has(:checked){border-color:var(--brand);background:var(--tint)}.form input[type=radio]{width:20px;height:20px;margin:0;padding:0}
.form textarea{font:inherit;width:100%;padding:10px 12px;border:1px solid #98a3af;border-radius:8px}
@media(max-width:560px){.form{margin:0;border-radius:0;padding:22px 16px}.scale{gap:4px}.form .scale label{font-size:.78rem;padding:10px 2px}}
"""
SIGN_CSS = """
body{background:#fff}.sign{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:18px;padding:24px;font-size:1.6rem}
.sign h1{font-size:3.4rem}.sign .to{font-weight:700;font-size:2.8rem;color:var(--brand)}.sign svg{width:min(44vh,80vw);height:min(44vh,80vw)}
"""
REPORT_CSS = """
.report{max-width:210mm;margin:16px auto;background:#fff;padding:34px 38px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;border-bottom:4px solid var(--brand);padding-bottom:18px}
.top h1{font-size:2rem;color:var(--dark)}.kind{color:#55606c;margin-bottom:4px}
.facts{display:flex;flex-wrap:wrap;gap:12px 34px;margin:18px 0 0}.facts dt{font-size:.85rem}.facts dd{font-weight:600}
.report section{padding:26px 0 0}.report h3{margin:16px 0 6px;font-size:1.05rem}.report p+p{margin-top:8px}.report section>p{margin-bottom:8px}
.report td,.report th{white-space:normal!important;padding-right:16px;overflow-wrap:anywhere}.report td p{margin-top:6px;color:#47525e}
.report tr{break-inside:avoid}.rate{font-weight:600;width:7.5rem}.rate.met{color:#176b3a}.rate.partly{color:#8a5300}.rate.not{color:#b3261e}.rate.untested,.rate[class="rate "]{color:#55606c;font-weight:400}
.notes{margin:0;padding-left:20px;overflow-wrap:anywhere}.notes li{margin-bottom:10px;break-inside:avoid}.notes p{white-space:pre-wrap}.times td:first-child{width:4.5rem;font-variant-numeric:tabular-nums;font-weight:600}
.report .fiction{margin-top:30px}.report h3 .more{font-weight:400}.report td{white-space:pre-wrap!important}
@media screen and (max-width:640px){.report{margin:12px 0 0;padding:22px 16px}.report thead{display:none}.report td{padding:3px 0}.rate,.times td:first-child{width:auto}}
@media print{.appendix{break-before:page}.report{margin:0;max-width:none;padding:0}.report section{padding:5mm 0 0}.top h1{font-size:20pt}}
"""
