"""The "Ready to start?" check: tries what an exercise needs the way participants will use it, and says in plain English what to fix.

It really sends a test email to every mailbox, opens every website and saves a file in the shares, then deletes what it made.
Each part is a method that returns a list of findings: good(), warn() or problem(). A finding's "fix" names a button in ready.js.
"""
from __future__ import annotations

import http.client
import imaplib
import json
import re
import secrets
import shutil
import smtplib
import socket
import struct
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse

from exercise_builder import SOCIAL_SITES

WEB_PORT, DNS_PORT, IMAP = 80, 53, ("127.0.0.1", 143)
MAIL_WAIT = 40  # seconds for a message to arrive. A Raspberry Pi with many mailboxes needs a few
MARK = "X-Ripple-Check"  # the header that test messages are found by
EXTRAS = {"ctf": "The CTF", "cyberchef": "CyberChef", "viruspartial": "VirusPartial"}  # useful, but no exercise depends on them
PARTS = (("exercise", "Exercise"), ("server", "Server and network"), ("websites", "Websites"), ("email", "Email"), ("files", "Shared files"), ("slides", "Slides"))


def good(text):
    return {"status": "ok", "text": text, "help": "", "fix": ""}


def warn(text, help="", fix=""):
    return {"status": "warn", "text": text, "help": help, "fix": fix}


def problem(text, help="", fix=""):
    return {"status": "problem", "text": text, "help": help, "fix": fix}


def listed(names, most=6):
    names = list(names)
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


class ReadyCheck:
    def __init__(self, panel):
        self.p, self.result, self.lock = panel, None, threading.Lock()

    # ---- running it
    def start(self, device_time=0):
        P = self.p
        with self.lock:
            if P.state["clock"]["status"] in ("running", "paused"):
                return False, "The exercise is running. End it before checking."
            if self.result and self.result["busy"]:
                return False, "The check is already running."
            self.gap = time.time() - device_time if device_time else 0  # how far ahead of the facilitator's device the server's clock is
            self.result = {"busy": True, "at": 0, "about": "", "parts": [{"id": i, "label": label, "status": "waiting", "found": []} for i, label in PARTS]}
        threading.Thread(target=self.work, daemon=True).start()
        return True, "Checking"

    def work(self):
        P = self.p
        began = self.about()
        for part in self.result["parts"]:
            part["status"] = "busy"
            if P.dry and part["id"] != "exercise":
                part.update(status="skipped", found=[])
                continue
            if P.state["clock"]["status"] in ("running", "paused"):  # no test messages once participants have started
                part.update(status="skipped", found=[])
                continue
            try:
                found = getattr(self, part["id"])()
            except Exception as e:  # a check that breaks mustn't look like one that passed
                P.log("error", f"Ready check, {part['label']}: {type(e).__name__}: {e}")
                found = [problem("This part couldn't be checked.", "Run the check again. If it still can't finish, restart the server.", "restart")]
            part["found"] = found
            part["status"] = next((s for s in ("problem", "warn") if any(f["status"] == s for f in found)), "ok" if found else "skipped")
            if part["id"] == "exercise":
                began = self.about()  # the websites may have been finished while this part waited for them
        every = [f for part in self.result["parts"] for f in part["found"]]
        count = {s: sum(f["status"] == s for f in every) for s in ("problem", "warn")}
        P.log("error" if count["problem"] else "ok", "Ready check: " + ("; ".join(f["text"] for f in every if f["status"] != "ok") or "everything works"))
        P.save_state()
        self.result.update(busy=False, at=time.time(), about=began)

    def about(self):
        """What a check depends on. When it changes, the last check no longer counts."""
        st = self.p.state
        with self.p.lock:
            return json.dumps([st["active_exercise"], st["teams"], [(p["email"], p["password"]) for p in st["participants"]], st["team_setup"]["status"],
                               st["auto_slides"], {k: v.get("status") for k, v in st["site_state"].items() if v.get("status", "normal") != "normal"}, self.p.dry])

    def view(self):
        r = self.result
        if not r:
            return None
        return {"busy": r["busy"], "at": r["at"], "parts": r["parts"], "stale": not r["busy"] and r["about"] != self.about()}

    def fix(self, what):
        """The buttons that put something right, then check again."""
        P = self.p
        if P.state["clock"]["status"] in ("running", "paused"):
            return False, "The exercise is running. End it first."
        if self.result and self.result["busy"]:
            return False, "The check is still running."
        ex, ok, msg = P.active(), True, ""
        if what == "mail":
            ok = all(r["ok"] for r in P.sync_accounts())
        elif what == "teams":
            P.set_up_teams()
        elif what == "slides":
            P.state["auto_slides"] = True
            P.load_slides(restart=True)
        elif what == "sites":
            for sid in [k for k, v in P.state["site_state"].items() if v.get("status", "normal") != "normal"]:
                good_, why = P.set_site(sid, "restore")
                ok, msg = ok and good_, msg if good_ else why
            if ex:
                good_, why = P.match_sites(ex)
                ok, msg = ok and good_, msg if good_ else why
        else:
            return False, "Unknown fix"
        return (True, "Checking again") if ok else (False, msg or "That didn't work. The Log tab says why.")

    # ---- helpers
    def installed(self, label):
        """Whether the installer recorded a login for this part of RIPPLE. On other servers there's no list, so nothing is ruled out."""
        return not self.p.cfg.get("logins_file") or any(x["label"].startswith(label) for x in self.p.logins())

    def address(self):
        return self.p.net.get("address") or self.p.server_address()

    def get(self, host, path="/"):
        """The status and body participants get, or 0 if nothing answers."""
        c = http.client.HTTPConnection(self.address() or "127.0.0.1", WEB_PORT, timeout=20)
        try:
            c.request("GET", path, headers={"Host": host})
            r = c.getresponse()
            return r.status, r.read()
        except (OSError, http.client.HTTPException):
            return 0, b""
        finally:
            c.close()

    @staticmethod
    def look_up(server, name):
        """The address the server's DNS gives a name. Blank if there's none, or no answer."""
        ask = b"\0\7\1\0\0\1\0\0\0\0\0\0" + b"".join(bytes([len(x)]) + x.encode() for x in name.split(".")) + b"\0\0\1\0\1"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(3)
            for _ in range(2):
                try:
                    s.sendto(ask, (server, DNS_PORT))
                    r = s.recv(1024)
                except OSError:
                    continue
                at = len(ask)
                for _ in range(struct.unpack(">H", r[6:8])[0]):  # each answer's name is a two-byte pointer to the question
                    kind, size = struct.unpack(">H6xH", r[at + 2:at + 12])
                    if kind == 1:
                        return socket.inet_ntoa(r[at + 12:at + 16])
                    at += 12 + size
                return ""
        return ""

    # ---- the parts
    def exercise(self):
        P = self.p
        while P.state["team_setup"]["status"] == "working":
            time.sleep(1)
        ex, st, out = P.active(), P.state, []
        if P.dry:
            out.append(problem("Rehearsal mode is on, so nothing is really sent.", "Turn it off in Settings, then check again to test everything else.", "settings"))
        if not ex:
            return out + [problem("No exercise is chosen.", "Choose one on the Exercises tab.", "exercises")]
        lost = [w for w in ex["warnings"] if "not found" in w]
        if ex["errors"]:
            out.append(problem("The exercise has mistakes that stop it working.", listed(ex["errors"], 3), "exercises"))
        if lost:
            out.append(problem("Some of the exercise's files are missing.", listed(lost, 3), "exercises"))
        if st["team_setup"]["status"] == "failed":
            out.append(problem(f"Some of the {'teams’' if st['teams'] else 'exercise’s'} websites or logins couldn't be made.", "", "teams"))
        empty = [t["name"] for t in st["teams"] if not any(p.get("team") == t["id"] for p in st["participants"])]
        if not st["participants"]:
            out.append(problem("Nobody has a mailbox yet.", "Add people on the Participants tab, or give each role a mailbox.", "participants"))
        elif empty:
            out.append(problem(f"Nobody is in {listed(empty)}.", "Add people to the team on the Participants tab, or remove the team.", "participants"))
        if st["clock"]["status"] == "ended":
            out.append(problem("The last run has ended, and what that group did is still here.", "Run a reset, so the next group starts fresh.", "reset"))
        elif st["used"]:
            out.append(warn("Messages, posts or files from an earlier run may still be here.", "Run a reset, unless you want to keep them.", "reset"))
        if any(i["social"] or i["news"] for i in ex["injects"]) and not P.cfg.get("social_command") and not P.dry:
            out.append(warn("This server has no social media or news sites, and the exercise uses them.", "Read those posts and stories out when their time comes."))
        teams = f", with {len(st['teams'])} teams" if len(st["teams"]) > 1 else f", with 1 team, {st['teams'][0]['name']}" if st["teams"] else ""
        return out or [good(f"{ex['title']} is ready{teams}.")]

    def server(self):
        P, out, address = self.p, [], self.address()
        if not address:
            out.append(problem("The server isn't on a network.", "Check that its network cable is plugged in and the router is on.", "router"))
        if P.net.get("trial_ends"):
            out.append(warn("The server's address was just changed, and nobody has kept it yet.", "Choose Keep it or Go back at the top of this page."))
        panel = P.cfg.get("nginx_panel_vhost", "")
        if address and panel and {"named", "bind9"} & set(P.cfg.get("services", [])):
            names = [panel, "why." + panel.partition(".")[2], *(P.domain(t["id"]) for t in P.state["teams"][:1])]
            got = {self.look_up(address, n) for n in names}
            if got <= {""}:
                out.append(problem("Names such as ripple.rpl don't work, so nobody can open the websites.", "Restart the server.", "restart"))
            elif got != {address}:
                out.append(problem("Names such as ripple.rpl lead to the wrong address.", "The server's address may have just changed. Wait two minutes and check again. If it's still wrong, restart the server.", "restart"))
        if abs(self.gap) > 120:
            out.append(warn("The server's clock doesn't match this device's.", "Emails and posts would show the wrong time.", "clock"))
        free = shutil.disk_usage("/").free / 1e9
        if free < 3:
            out.append((problem if free < 1 else warn)(f"The server's disk is nearly full, with {free:.1f} GB left.", "Reset the last run, and delete exercises you added but don't need."))
        if P.default_login():
            out.append(warn("The control panel still has its starting login.", "Anyone on the network could use it to take over the server.", "login"))
        return out or [good(f"The server is on the network at {address}.")]

    def websites(self):
        P, ex = self.p, self.p.active()
        sites = {s["host"]: s for s in P.web_sites()}
        used = {p["site"] for i in ex["injects"] for p in i["social"]} | ({"things"} if any(i["news"] for i in ex["injects"]) else set()) if ex else set()
        need = P.needed_hosts(ex, list(sites.values())) if ex else []
        panel, out, pages = P.cfg.get("nginx_panel_vhost", ""), [], []  # pages: (name, host, path, whether an exercise can do without it)
        if panel:
            pages.append(("The slides page" if P.cfg.get("slides_url") else "The front page", panel, "/audience" if P.cfg.get("slides_url") else "/", False))
        if P.cfg.get("webmail_url") and self.installed("Mailbox "):
            pages.append(("Webmail", urlparse(P.cfg["webmail_url"]).hostname or "", "/", False))
        if P.cfg.get("sheets_url"):
            pages.append(("Team sheets", urlparse(P.cfg["sheets_url"]).hostname or "", "/", False))
        altered = [h for h, s in sites.items() if P.state["site_state"].get(s["id"], {}).get("status", "normal") != "normal"]
        if altered:
            out.append(problem(f"Still defaced or taken down from earlier: {listed(altered)}.", "Put them back to normal before you start.", "sites"))
        missing, off = [h for h in need if h not in sites], [h for h in need if h in sites and not sites[h]["on"]]
        if missing:
            made_here = {s["host"] for s in P.catalogue()}
            can = any(h == m or h.endswith("." + m) for h in missing for m in made_here)
            out.append(problem(f"Not made yet: {listed(missing)}.", "", "teams") if can else
                       warn(f"The exercise mentions websites this server doesn't have: {listed(missing)}.", "It still runs, but nobody can open them."))
        apps = {s["label"]: s for s in sites.values() if s["label"] in (*SOCIAL_SITES, "things")}
        off += [s["host"] for name, s in apps.items() if name in used and not s["on"]]
        if off:
            out.append(problem(f"Switched off, but the exercise needs them: {listed(off)}.", "Switch them on, on the Websites tab.", "websites"))
        for h in dict.fromkeys(need):
            if h in sites and h not in altered and h not in off:
                pages.append((h, h, "/", False))
        for name, s in apps.items():
            if s["on"] and s["host"] not in altered:  # these answer from the database, which the page itself doesn't
                pages += [(s["host"], s["host"], "/", name not in used),
                          (s["host"], s["host"], "/api/articles" if name == "things" else f"/api/config?platform={name}", name not in used)]
        served = P.sys_path(P.cfg.get("nginx_sites_available") or "-").parent / "sites-enabled"
        pages += [(label, f"{name}.{panel.partition('.')[2]}", "/", True) for name, label in EXTRAS.items() if panel and (served / f"{name}.{panel.partition('.')[2]}").exists()]
        with ThreadPoolExecutor(4) as pool:  # a Raspberry Pi has four cores
            codes = list(pool.map(lambda p: self.get(p[1], p[2])[0], pages))
        if pages and not any(codes):
            return [problem("None of the websites load, because the web server has stopped.", "Restart the server.", "restart")]
        for optional in (False, True):
            bad = {name: code for (name, _, _, opt), code in zip(pages, codes) if opt is optional and not 200 <= code < 400}
            if bad:
                P.log("error", "Ready check, websites: " + ", ".join(f"{n} answered {c or 'nothing'}" for n, c in bad.items()))
                out.append(warn(f"Not working: {listed(bad)}.", "The exercise doesn't depend on it. If the server has just started, wait two minutes and check again.", "restart") if optional else
                           problem(f"Not working: {listed(bad)}.", "If the server has just started, wait two minutes and check again. If not, restart it.", "restart"))
        return out or [good(f"All {len({p[1] for p in pages})} websites load.")]

    def email(self):
        P, ex = self.p, self.p.active()
        if not self.installed("Mailbox "):
            return [warn("This server has no email, and the exercise uses it.", "Read the messages out, or hand out printed copies.")] if ex and any("email" in i["channels"] for i in ex["injects"]) else []
        people = [(p["email"], p["password"]) for p in P.state["participants"]]
        boss = P.cfg.get("white_cell_address", "")
        boss_pw = next((x["text"] for x in P.logins() if x["label"] == f"Mailbox {boss}"), "") if boss else ""
        boxes = dict(people + ([(boss, boss_pw)] if boss_pw else []))
        if not people:
            return []  # already said under Exercise
        test, want, replies = secrets.token_hex(8), {a: {"all"} for a in boxes}, {}
        if boss_pw and ex:  # a reply to a character the facilitator plays, for each team
            for t in [t["id"] for t in P.state["teams"]] or [""]:
                to = next((a for a in (P.persona(ex, k, t)[1].lower() for k in ex["personas"]) if "@" in a and a not in boxes), "")
                if to:
                    replies[f"reply-{t}"] = to
            want[boss] |= set(replies)
        sender, refused = f"ready-check@{P.cfg['mail_domain']}", {}
        try:
            with smtplib.SMTP(P.cfg["smtp_host"], int(P.cfg["smtp_port"]), timeout=20) as s:
                for part, to in [("all", list(boxes))] + [(k, [a]) for k, a in replies.items()]:
                    m = EmailMessage()
                    m["From"], m["To"], m["Subject"], m[MARK] = sender, "undisclosed-recipients:;", "Test message, please ignore", f"{test}-{part}"
                    m.set_content("The control panel sent this to check that email works. It deletes it again within a minute.\n")
                    try:
                        refused.update(s.send_message(m, sender, to))
                    except smtplib.SMTPRecipientsRefused as e:
                        refused.update(e.recipients)
        except (OSError, smtplib.SMTPException) as e:
            P.log("error", f"Ready check, email: sending failed: {type(e).__name__}: {e}")
            return [problem("Email can't be sent.", "Restart the server.", "restart")]
        ends = time.monotonic() + MAIL_WAIT
        with ThreadPoolExecutor(6) as pool:
            got = dict(zip(boxes, pool.map(lambda a: self.collect(a, boxes[a], test, want[a] if a not in refused else set(), ends), boxes)))
        out = []
        if all(g == "stopped" for g in got.values()):
            return [problem("Mailboxes can't be opened, because the mail server has stopped.", "Restart the server.", "restart")]
        broken = list(dict.fromkeys([a for a, g in got.items() if isinstance(g, str)] + [a for a in refused if a in boxes]))
        if broken:
            out.append(problem(f"These mailboxes don't work: {listed(broken)}.", "Set the mailboxes up again. Their passwords stay the same.", "mail"))
        late = [a for a, g in got.items() if isinstance(g, set) and a not in refused and "all" not in g]
        if late:
            out.append(problem(f"A test message didn't arrive for {listed(late)}.", "Restart the server. If it still happens, open the Log tab.", "restart"))
        if isinstance(got.get(boss), set) and boss not in late and not set(replies) <= got[boss]:
            out.append(problem("Replies to the exercise's characters don't reach the facilitator.", "Set the mailboxes up again.", "mail"))
        if boss and not boss_pw:
            out.append(warn("The facilitator's mailbox wasn't checked.", f"Sign in to webmail as {boss} and look for yourself."))
        n = len(people)
        return out or [good(f"A test message reached {'the mailbox' if n == 1 else f'all {n} mailboxes'}{' and the facilitator' if boss_pw else ''}, and was deleted.")]

    @staticmethod
    def collect(address, password, test, want, ends):
        """Waits for a mailbox's test messages and deletes them, with any that an earlier check left. Returns the ones that came, or why it can't be opened."""
        try:
            m = imaplib.IMAP4(*IMAP, timeout=30)
        except (OSError, imaplib.IMAP4.error):
            return "stopped"
        try:
            try:
                m.login('"' + address.replace("\\", "\\\\").replace('"', '\\"') + '"', password)
            except imaplib.IMAP4.abort:
                return "stopped"
            except imaplib.IMAP4.error:
                return "locked"
            came = set()
            while True:
                m.select("INBOX")
                found = m.uid("SEARCH", "HEADER", MARK, '""')[1][0].split()
                for uid in found:
                    text = b"".join(x[1] for x in m.uid("FETCH", uid.decode(), f"(BODY.PEEK[HEADER.FIELDS ({MARK})])")[1] if isinstance(x, tuple))
                    mark = re.search(rb":\s*(\w+)-([\w-]+)", text)
                    if mark and mark[1].decode() == test:
                        came.add(mark[2].decode())
                if found:
                    uids = b",".join(found).decode()
                    m.uid("STORE", uids, "+FLAGS.SILENT", r"(\Deleted)")
                    m.uid("EXPUNGE", uids)  # only these: someone else's deleted messages stay as they were
                if want <= came or time.monotonic() > ends:
                    return came
                time.sleep(.5)
        except (OSError, imaplib.IMAP4.error):
            return "stopped"
        finally:
            try:
                m.logout()
            except (OSError, imaplib.IMAP4.error):
                pass

    def files(self):
        P, ex = self.p, self.p.active()
        if not self.installed("File shares"):
            return [warn("This server has no shared files, and the exercise uses them.", "Hand those files out another way, such as on a USB stick.")] if ex and any(i["drop"] for i in ex["injects"]) else []
        out, tool = [], shutil.which("smbclient")
        role = next((r for r in (ex["roles"] if ex else []) if r.strip()), "Everyone")
        for team in P.sheets.teams_access():
            whose = f"{team['name']}'s shared files" if team["id"] else "The shared files"
            folder, made = P.share_dir(role, team["id"]), []
            for d in (folder, *folder.parents):
                if d.exists():
                    break
                made.append(d)
            test = folder / f"ripple-check-{secrets.token_hex(4)}.txt"
            text = secrets.token_hex(16)
            try:
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    test.write_text(text, encoding="utf-8")
                    test.chmod(0o664)
                except OSError as e:
                    P.log("error", f"Ready check, files: {e}")
                    out.append(problem(f"{whose} can't be written to, so the exercise's files won't arrive.", "Restart the server. If it still happens, open the Log tab.", "restart"))
                    continue
                place = next((x for x in team["places"] if x["kind"] == "files"), None)
                if not place:
                    continue
                own = place["url"].split("\\")[-1]
                if tool:
                    why = self.open_share(tool, place, f"{own}-injects" if team["id"] else "injects", f"{folder.name}\\{test.name}", text, own)
                else:
                    try:
                        socket.create_connection(("127.0.0.1", 445), 5).close()
                        why = ""
                    except OSError as e:
                        why = str(e)
                if why:
                    P.log("error", f"Ready check, files: {place['url']}: {why}")
                    locked = "LOGON_FAILURE" in why
                    out.append(problem(f"{whose} can't be opened with the {'team' if team['id'] else 'participants’'} password." if locked else f"{whose} can't be opened.",
                                       ("Set the teams up again." if team["id"] else "Type the password again under Settings and save it.") if locked else "Restart the server.",
                                       ("teams" if team["id"] else "settings") if locked else "restart"))
            finally:
                try:
                    test.unlink(missing_ok=True)
                    for d in made:
                        d.rmdir()
                except OSError:
                    pass  # it couldn't be made, or someone else has put a file there meanwhile
        n = len(P.state["teams"])
        return out or [good(f"{'Every team can' if n > 1 else 'The team can' if n else 'Participants can'} open files you send, and save their own." if tool else "The file shares are running.")]

    @staticmethod
    def open_share(tool, login, share, path, text, own):
        """Reads a file as a participant would, then saves one and deletes it. Returns what went wrong, or nothing."""
        with tempfile.TemporaryDirectory() as tmp:
            auth, copy, mine = Path(tmp, "auth"), Path(tmp, "copy"), f"ripple-check-{secrets.token_hex(4)}.txt"
            auth.touch(0o600)
            auth.write_text(f"username = {login['username']}\npassword = {login['password']}\n", encoding="utf-8")
            for where, do in ((share, f'get "{path}" "{copy}"'), (own, f'put "{copy}" {mine}; del {mine}')):
                try:
                    r = subprocess.run([tool, f"//127.0.0.1/{where}", "-A", str(auth), "-c", do], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
                except subprocess.TimeoutExpired:
                    return "no answer"
                said = (r.stdout + r.stderr).strip()
                if r.returncode or "NT_STATUS" in said:
                    return f"{where}: {said[-200:] or r.returncode}"
            return "" if copy.read_text(encoding="utf-8") == text else "the file was not the one that was saved"

    def slides(self):
        P, ex = self.p, self.p.active()
        if not P.cfg.get("slides_url"):
            return []
        if not ex or not ex["slides"]:
            return [good("This exercise has no slides of its own.")] if ex else []
        at = urlparse(P.cfg["slides_url"])
        c = http.client.HTTPConnection(at.hostname, at.port or 80, timeout=10)
        try:
            c.request("GET", "/api/state")
            state = json.loads(c.getresponse().read())["state"]
        except (OSError, http.client.HTTPException, ValueError, KeyError):
            return [problem("The slides have stopped working.", "Restart the server.", "restart")]
        finally:
            c.close()
        if not P.state.get("auto_slides", True):
            return [warn("The slides don't follow the exercise.", "Someone has to change each one by hand. Or let them follow, starting from the first slide.", "slides")]
        deck = (state.get("presentations") or [{}])[0]
        shown = (deck.get("slides") or [{}])[min(deck.get("currentIndex", 0), len(deck.get("slides") or [{}]) - 1)]
        if deck.get("id") != ex["slides"]["id"]:
            return [problem("The screen is showing a different presentation.", "Put this exercise's slides on it.", "slides")]
        ok, msg = P.send_logo()  # the one it has already, so nothing on screen changes. It shows whether the panel's password is accepted
        if not ok:
            P.log("error", f"Ready check, slides: {msg}")
            return [problem("The control panel can't change the slides.", "Restart the server. If it still happens, change the slides by hand.", "restart")]
        if shown.get("id") != ex["slides"]["slides"][0]["id"] and P.state["clock"]["status"] != "ended":  # the reset puts them back
            return [warn("The slides aren't at the first one.", "", "slides")]
        return [good("The exercise's first slide is on screen.")]
