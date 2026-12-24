"""Each team's own log: what happened, what they decided and what they did, written by the note takers they choose.

A team opens it at team.rpl/log with the code from its team sheet, whether or not the online sheets are on. Entries go into the
report of the exercise that's running (exercise_report.py) with the exercise time, so they're kept through a reset.
A team only ever sees its own. The facilitator reads them all on the Report tab, and picks what goes in the main part.
"""
import secrets
import time
from html import escape

from exercise_report import LOG_KINDS, Problem, clock, text
from team_sheets import PLAIN

MAX_ENTRIES, MAX_TEXT, MAX_TAKERS = 600, 2000, 120


class TeamLog:
    def __init__(self, panel):
        self.p = panel
        self._count = (None, {})

    def address(self) -> str:
        base = self.p.sheets.address()
        return f"{base}/log" if base else ""

    def takers(self, team: str) -> str:
        return self.p.state["note_takers"].get(team, "")

    def _report(self, team: str):
        """The report this team is writing to, or None when no exercise has started."""
        try:
            r = self.p.reports.read(self.p.reports.current())
        except Problem:
            return None
        return r if team in ([t["id"] for t in r["teams"]] or [""]) else None

    def brief(self) -> list:
        """For the Run tab: who keeps each team's log, and how much they've written."""
        if not self.address():
            return []
        P, now = self.p, (self.p.reports.current(), self.p.reports.rev)
        with P.lock:
            if self._count[0] != now:
                n = {}
                try:
                    for e in P.reports.read(now[0])["log"] if now[0] else []:
                        n[e["team"]] = n.get(e["team"], 0) + 1
                except Problem:
                    pass
                self._count = (now, n)
            return [{"name": t["name"], "takers": self.takers(t["id"]), "entries": self._count[1].get(t["id"], 0)} for t in P.state["teams"] or [{"id": "", "name": ""}]]

    # ---- what a team sends
    def change(self, team: str, form: dict) -> None:
        one = lambda k: (form.get(k) or [""])[0]
        P = self.p
        with P.lock:
            r = self._report(team)
            if "takers" in form:
                names = " ".join(text(one("takers"), 400).split())[:MAX_TAKERS]
                if not names:
                    raise Problem("Type the name of at least one person.")
                P.state["note_takers"][team] = names
                P.save_state()
                if r:
                    r["takers"][team] = names
                    P.reports.write(r)
                return
            words = text(one("text"), MAX_TEXT)
            if not r:
                raise Problem("The log opens when the exercise starts.")
            if not self.takers(team):
                raise Problem("Choose who keeps the log first.")
            if not words:
                raise Problem("Write something first.")
            kind = one("kind") if one("kind") in LOG_KINDS else "happened"
            mine = [e for e in r["log"] if e["team"] == team]
            if one("item"):
                e = next((e for e in mine if e["id"] == one("item")), None)
                if not e:
                    raise Problem("That entry isn't in your team's log.")
                if (e["text"], e["kind"]) != (words, kind):
                    e.update(text=words, kind=kind, edited=True)
            elif mine and (mine[-1]["text"], mine[-1]["kind"]) == (words, kind) and time.time() - mine[-1]["t"] < 15:
                return  # sent twice
            elif len(mine) >= MAX_ENTRIES:
                raise Problem("The log is full. Tell your facilitator.")
            else:
                r["log"].append({"id": secrets.token_hex(4), "el": round(P.elapsed()), "t": time.time(), "team": team, "kind": kind, "text": words, "pick": False})
            P.reports.write(r)

    # ---- the page
    def code_page(self, wrong: bool = False):
        body = ('<h1>Open your team\'s log</h1><p>Type the code from your team sheet.</p>'
                + ('<p class="wrong" role="alert">That code didn\'t work. Check it and try again.</p>' if wrong else "")
                + '<form method="post" action="log"><label for="code">Team code</label><input id="code" name="code" maxlength="20" '
                  'autocomplete="off" autocapitalize="none" spellcheck="false" autofocus required><button>Open</button></form>')
        return self.p.sheets._page("Team log", f'<main class="ask">{self.p.sheets._logo(False)}{body}</main>', PLAIN)

    def entries(self, team: str) -> str:
        """The part of the page that refreshes itself. data-state changes when the rest of the page needs to."""
        with self.p.lock:
            r, takers = self._report(team), self.takers(team)
        state = escape(f"{r['id'] if r else ''}|{takers}")
        if not r:
            return f'<div id="entries" data-state="{state}"><p class="more">You can write in the log once the exercise starts.</p></div>'
        mine = [e for e in reversed(r["log"]) if e["team"] == team]
        rows = "".join(f'<li><b class="at">{clock(e["el"])}</b><div><p class="kind {e["kind"]}">{LOG_KINDS[e["kind"]]}</p><p class="said">{escape(e["text"])}</p></div>'
                       f'<a href="log?edit={e["id"]}" aria-label="Change the entry from {clock(e["el"])}">Change</a></li>' for e in mine)
        return (f'<div id="entries" data-state="{state}"><h2>What you\'ve written</h2>' + (f"<ol>{rows}</ol>" if rows else '<p class="more">Nothing yet.</p>') + "</div>")

    def page(self, team: dict, query: dict, problem: str = "", typed: dict = None):
        """typed: what somebody sent that couldn't be saved, so they don't lose it."""
        S, tid = self.p.sheets, team["id"]
        with self.p.lock:
            r, takers = self._report(tid), self.takers(tid)
        wrong = f'<p class="wrong" id="problem" role="alert">{escape(problem)}</p>'
        edit = next((e for e in r["log"] if e["team"] == tid and e["id"] == (typed or query).get("item" if typed else "edit", [""])[0]), None) if r else None
        if not takers or "takers" in query or typed and "takers" in typed:
            main = (f'{wrong}<form method="post" action="log" id="who"><h2>Who keeps your log?</h2><p>Choose one or two people to write down what happens, what your team decides and what it does. '
                    'It goes in the report at the end, with the time.</p>'
                    f'<label for="takers">Their names</label><input id="takers" name="takers" maxlength="{MAX_TAKERS}" autocomplete="off" required value="{escape(takers)}">'
                    f'<button>Save</button></form>')
            return S._page(f"Log: {S._title(team)}", self._frame(team, main))
        main = f'<p class="who-keeps">Kept by <b>{escape(takers)}</b> <a href="log?takers">Change</a></p>{wrong}'
        if r:
            kind, words = (typed.get("kind", [""])[0], typed.get("text", [""])[0]) if typed else (edit["kind"], edit["text"]) if edit else ("happened", "")
            main += (f'<form method="post" action="log" id="write">{f"<h2>Change the entry from {clock(edit["el"])}</h2>" if edit else ""}'
                     + '<fieldset><legend>Kind of entry</legend>' + "".join(f'<label><input type="radio" name="kind" value="{k}" {"checked" if k == kind else ""}> {v}</label>' for k, v in LOG_KINDS.items())
                     + f'</fieldset><label for="text">What do you want to record?</label><textarea id="text" name="text" rows="4" maxlength="{MAX_TEXT}" required>{escape(words)}</textarea>'
                     + (f'<input type="hidden" name="item" value="{edit["id"]}">' if edit else "")
                     + f'<div class="send"><button>{"Save the change" if edit else "Add to the log"}</button>{"<a href=log>Cancel</a>" if edit else ""}</div></form>')
        main += self.entries(tid)
        return S._page(f"Log: {S._title(team)}", self._frame(team, main), code=LIVE)

    def _frame(self, team: dict, main: str) -> str:
        S = self.p.sheets
        title = "Our log" if not team["name"] else f"{S._title(team)}: log"
        back = '<a href="./">Team sheet</a>' if self.p.state["sheets_online"] else ""
        return f'<style>{LOG_CSS}</style><header class="bar2"><div><h1>{escape(title)}</h1>{back}</div>{S._logo(True)}</header><main class="log">{main}</main>'


# Sends without leaving the page, so nothing typed is lost if the network drops, and shows what the other note taker adds
LIVE = """
const $ = s => document.querySelector(s), box = $("#text"), form = $("#write"), note = $("#problem");
async function refresh(){
  try{
    const html = await (await fetch("log?list")).text(), got = new DOMParser().parseFromString(html, "text/html").querySelector("#entries"), now = $("#entries");
    if(!got || got.dataset.state !== now.dataset.state){ if(!box || box.value === box.defaultValue) location.reload(); return; }
    if(got.innerHTML !== now.innerHTML) now.innerHTML = got.innerHTML;
  }catch(e){}
}
setInterval(refresh, 4000);
form?.addEventListener("submit", async e => {
  e.preventDefault();
  const button = form.querySelector("button"), data = new URLSearchParams(new FormData(form));
  button.disabled = true;
  try{
    const r = await fetch("log", {method: "POST", body: data, headers: {"X-Ripple": "1"}});
    note.textContent = r.ok ? "" : await r.text();
    if(r.ok){ if(data.get("item")) return location.replace("log"); box.value = ""; await refresh(); }
  }catch(x){ note.textContent = "That wasn't sent. Your words are still here. Check the Wi-Fi, then try again."; }
  button.disabled = false; box.focus();
});
"""
LOG_CSS = """
.bar2{background:var(--dark);color:#fff;display:flex;justify-content:space-between;align-items:center;gap:16px;padding:18px max(16px,calc(50vw - 360px))}.bar2 h1{font-size:1.7rem;overflow-wrap:anywhere}.bar2 a{color:#fff}.bar2 .logo{max-height:46px;max-width:130px}
.log{max-width:752px;margin:0 auto;padding:18px 16px 60px}.log form{background:#fff;border-radius:12px;padding:18px;display:grid;gap:10px;margin:12px 0 26px}.log label{font-weight:600}.log a{display:inline-block;padding:6px 0}
.log input[name=takers],.log textarea{font:inherit;width:100%;padding:11px 12px;border:1px solid #98a3af;border-radius:8px}.log textarea{resize:vertical}.log h2{margin:0 0 4px}
.log fieldset{border:0;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:8px}.log legend{font-weight:600;margin-bottom:6px}.log fieldset label{font-weight:500;display:flex;align-items:center;gap:8px;border:1px solid #c5ccd4;border-radius:8px;padding:10px 14px;cursor:pointer}
.log fieldset label:has(:checked){border-color:var(--brand);background:var(--tint)}.log input[type=radio]{width:19px;height:19px;margin:0}.send{display:flex;gap:18px;align-items:center}.log .wrong:empty{display:none}
.log ol{list-style:none;margin:10px 0 0;padding:0}.log li{display:grid;grid-template-columns:3.2rem 1fr auto;gap:10px;background:#fff;border-radius:10px;padding:12px 14px;margin-bottom:8px}.at{font-variant-numeric:tabular-nums}
.kind{font-size:.85rem;font-weight:600;color:#55606c}.kind.decision{color:#1f4fb4}.kind.action{color:#176b3a}.said{white-space:pre-wrap;overflow-wrap:anywhere}
"""
