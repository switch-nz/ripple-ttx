"""Records when each team first replied to an email in the exercise, first posted on social media and first changed its website.

A facilitator with several teams can't watch for all of that. It goes into the report by itself (exercise_report.py), and on the Run tab.
Replies are found in the facilitator's mailbox, where everything sent to a character arrives: a reply names the message it answers,
and each team gets its own copy of every email, so that also says which team it was. Posts and website changes come from posts_command.

It only sees what a team does with Reply, its organisation's social media account and its own website login. So nothing recorded
doesn't mean that nothing was done, and what's shown to people has to say so.
"""
import json
import secrets
import shlex
import subprocess
import threading
import time

from exercise_report import Problem

MAX_AWAITING = 2000


class FirstResponses:
    def __init__(self, panel):
        self.p = panel
        self.busy = threading.Lock()
        self.failing = set()   # what couldn't be looked at last time, so the log says so once

    # ---- told by the panel
    def begin(self) -> None:
        self.p.state.update(awaiting={}, own_posts=[])

    def sent(self, message_id: str, key: str, title: str, team: str) -> None:
        """An email went to a team. key: the same for every team's copy."""
        with self.p.lock:
            waiting = self.p.state["awaiting"]
            if self.p.reports.current() and len(waiting) < MAX_AWAITING:
                waiting[message_id] = {"key": key, "title": title[:200], "team": team, "el": self.p.elapsed()}

    def posted(self, texts: list) -> None:
        """What the panel itself put on social media, which can be in the name of a team's organisation."""
        with self.p.lock:
            self.p.state["own_posts"] = (self.p.state["own_posts"] + texts)[-500:]

    def clock_moved(self, seconds: float) -> None:
        """So "8 min later" stays the time the team really had."""
        with self.p.lock:
            for w in self.p.state["awaiting"].values():
                w["el"] += seconds

    # ---- every few seconds while an exercise runs
    def look(self) -> None:
        if not self.busy.acquire(blocking=False):
            return
        try:
            self._replies()
            self._posts()
        finally:
            self.busy.release()

    def _ask(self, what: str, cmd: list, given: str = "") -> str:
        try:
            r = subprocess.run(cmd, input=given, capture_output=True, text=True, errors="replace", timeout=60)
            problem = (r.stderr.strip() or f"exit {r.returncode}")[-300:] if r.returncode else ""
            out = r.stdout  # one site failing doesn't spoil what was found on the others
        except (OSError, subprocess.SubprocessError) as e:
            problem, out = type(e).__name__, ""
        if not problem:
            self.failing.discard(what)
        elif what not in self.failing:
            self.failing.add(what)
            self.p.log("error", f"Can't tell when teams first {what}, so the report may not say: {problem}")
        return out

    def _replies(self) -> None:
        cmd, to = self.p.cfg.get("mail_replies_command"), self.p.cfg.get("white_cell_address")
        with self.p.lock:
            waiting = list(self.p.state["awaiting"])
        if not (cmd and to and waiting):
            return
        found = self._ask("replied", [t.replace("{to}", to) for t in shlex.split(cmd)])
        for message_id in waiting:
            if message_id in found:
                self._answered(message_id)

    def _answered(self, message_id: str) -> None:
        with self.p.lock:
            w = self.p.state["awaiting"].get(message_id)
            if not w:
                return  # the exercise was started again meanwhile
            self._record(w["team"], "reply", w["key"], w["title"], max(0, round(self.p.elapsed() - w["el"])))
            self.p.state["awaiting"] = {m: x for m, x in self.p.state["awaiting"].items() if (x["key"], x["team"]) != (w["key"], w["team"])}
            self.p.save_state()

    def _posts(self) -> None:
        cmd, P = self.p.cfg.get("posts_command"), self.p
        with P.lock:
            rid, ex = P.reports.current(), P.active()
            if not (cmd and rid and ex):
                return
            try:
                r = P.reports.read(rid)
            except Problem:
                return
            done = {(f["team"], f["kind"]) for f in r["firsts"]}
            hosts, teams = P.team_sites(ex)[1], []
            for tid in [t["id"] for t in P.state["teams"]] or [""]:
                teams.append({"id": tid, "account": "" if (tid, "post") in done else P.social_login(tid)["username"], "login": P.team_login(tid)["username"],
                              "sites": [] if (tid, "site") in done else [f"{tid}.{h}" if tid else h for h in hosts]})
        teams = [t for t in teams if t["account"] or t["sites"]]
        if not teams:
            return
        out = self._ask("posted", shlex.split(cmd), json.dumps({"since": r["started"], "teams": teams}))
        try:
            found = json.loads(out or "{}")
        except ValueError:
            return
        with P.lock:
            if P.reports.current() != rid:
                return
            ours = {t.strip() for t in P.state["own_posts"]}
            for t in teams:
                got = found.get(t["id"], {})
                post = next((x for x in got.get("posts", []) if x["text"].strip() not in ours), None)
                if post:
                    self._record(t["id"], "post", post["site"], post["text"])
                if got.get("page"):
                    self._record(t["id"], "site", got["page"]["host"], got["page"]["title"])

    def _record(self, team: str, kind: str, key: str, words: str, after: int = None) -> None:
        """Once for each team, and for replies once for each email."""
        P = self.p
        with P.lock:
            try:
                r = P.reports.read(P.reports.current())
                if any(f["team"] == team and f["kind"] == kind and (kind != "reply" or f["key"] == key) for f in r["firsts"]):
                    return
                r["firsts"].append({"id": secrets.token_hex(4), "el": round(P.elapsed()), "team": team, "kind": kind, "key": key, "text": " ".join(words.split())[:200], "after": after})
                P.reports.write(r)
            except (OSError, Problem) as e:
                P.log("error", f"The report couldn't record a team's first response: {e}")
