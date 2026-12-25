#!/usr/bin/env python3
"""
RIPPLE Control Panel  v2
Facilitator console for the RIPPLE offline TTX platform.

  * Python 3.8+ standard library only - no pip, no CDN, no internet.
  * Runs on Raspberry Pi (ARM) and x86.
  * Manages Postfix + Dovecot (passwd-file) accounts, exercise selection,
    scheduled/manual injects (email + file-share drops) and soft reset.

Usage
  sudo python3 ripple_panel.py                 # live, uses ./config.json
  python3 ripple_panel.py --dry-run            # safe test mode (nothing touches the system)
  python3 ripple_panel.py --set-password       # set facilitator password from the terminal
"""
from __future__ import annotations

import argparse
import base64
import fnmatch
import getpass
import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import smtplib
import socket
import string
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import exercise_builder
from care import CHUNK, Care, CareProblem
from exercise_builder import SOCIAL_SITES, Builder, Refused
from exercise_report import Problem, Reports
from first_responses import FirstResponses
from people import People, PeopleProblem, admin_hash, admin_verify, gen_password
from ready_check import ReadyCheck
from team_log import TeamLog
from team_sheets import Sheets

VERSION = "2.2"
BASE = Path(__file__).resolve().parent

DEFAULT_CONFIG = {
    # General
    "platform_name": "RIPPLE",
    "wifi_name": "RIPPLE",                # the exercise's Wi-Fi, for team sheets and login slips. The router is set up by hand. Blank = no Wi-Fi
    "wifi_password": "rippleripple",      # Wi-Fi passwords need 8 characters or more. Blank = an open network
    "webmail_url": "http://mail.rpl",
    "listen_host": "0.0.0.0",
    "listen_port": 8088,
    "dry_run": False,
    # First-start wizard
    "setup_done": True,                   # the platform's installer writes False on a new server, so the wizard opens
    "sector": "",                         # show this sector's exercises (blank = all of them)
    "incident_type": "",                  # show exercises about this kind of incident (blank = all of them)
    "setup_command": "",                  # applies the wizard's server settings: gets them as JSON on standard input
    "network_command": "",                # shows and changes the server's address (ripple-net). Blank = no address settings
    "care_command": "",                   # makes backups, restores them and updates RIPPLE (ripple-care). Blank = not on this server
    "logins_file": "",                    # "Label: details" lines, shown to signed-in facilitators
    # Mail
    "mail_domain": "ripple.rpl",
    "accounts_list_file": "",             # set: write email|password|name here and let after_account_change build the mail files
    "smtp_host": "127.0.0.1",
    "smtp_port": 25,
    "white_cell_address": "",
    "dovecot_passwd_file": "/etc/dovecot/users",
    "dovecot_line_template": "{email}:{hash}",
    "postfix_vmailbox_file": "/etc/postfix/vmailbox",
    "postfix_vmailbox_template": "{email} {domain}/{local}/",
    "postfix_virtual_file": "",
    "after_account_change": [
        "postmap /etc/postfix/vmailbox",
        "systemctl reload postfix",
        "systemctl reload dovecot",
    ],
    "mail_wipe_commands": ["doveadm expunge -u {email} mailbox * all"],
    # Teams: each has its own copy of the organisations' websites, a mail domain and file shares. They share the social and news sites
    "teams_command": "",                  # makes them: gets the list as JSON on standard input. Blank = no teams on this server
    "team_share_path_template": "{shares_root}/teams/{team}/injects/{role}",
    "team_reset_commands": [],            # run when one team is reset. Placeholder: {team}
    "mail_folder_command": "doveadm mailbox create -s -u {to} {folder}",  # a folder for each team in the facilitator's mailbox
    "mail_sort_command": "doveadm move -u {to} {folder} mailbox INBOX HEADER From {sender}",
    "mail_replies_command": "",           # prints which messages the mail in the facilitator's mailbox answers, to record each team's first replies. Blank = don't
    "mail_folder_wipe_command": "doveadm expunge -u {to} mailbox {folder} all",
    # File shares
    "shares_root": "/srv/ripple/shares",
    "share_path_template": "{shares_root}/{role}",
    "share_owner": "",
    "reset_shares_mode": "contents",
    # Slides (the presentation system)
    "slides_url": "",                     # e.g. http://127.0.0.1:8080; blank = the panel leaves slides alone
    "slides_key_file": "/etc/ripple/slidesynq.env",  # holds the presenter password
    # Websites (incident simulation: swap the WordPress root index.html)
    "websites": [],                       # one per line:  Label | http://host | /var/www/site | /etc/nginx/sites-available/site
    "web_pages_dir": "web_pages",         # reusable scenario pages the facilitator can pick
    "web_index_name": "index.html",       # nginx/Apache serve this ahead of index.php
    "web_owner": "",                      # optional user:group for the dropped page, e.g. www-data:www-data
    # nginx server-level faults (optional 4th field above = the site's vhost config file)
    "nginx_test_cmd": "nginx -t",         # must pass before any reload - a broken config is never applied
    "nginx_reload_cmd": "nginx -s reload",# graceful reload; the panel process is unaffected either way
    "nginx_panel_vhost": "ripple.rpl",  # the panel's own proxied host - faults are refused against it
    # Auto-discovery + protection
    "vhosts_root": "/var/www/html",       # scanned to auto-discover participant sites, one folder each (blank = off)
    "vhosts_match": "",                   # folder name must match this regex to count as a site; blank = built-in <domain>.<tld>
    "vhosts_ignore": ["html", "cgi-bin"], # folder names never treated as sites even if they match
    "vhosts_docroot_subdir": "",          # per-site docroot subdir, e.g. httpdocs; blank = auto-detect, else the dir itself
    "nginx_sites_available": "/etc/nginx/sites-available",  # scanned to match each vhost to its config file
    "websites_protected": [],             # hosts or globs injects must NEVER touch, e.g. ctf.rpl, *.scoring.rpl
    # Team sheets
    "sheets_url": "",                     # where teams open their sheet online, e.g. http://team.rpl; blank = printed sheets only
    "sites_list_file": "",          # the websites that come with RIPPLE, made when an exercise needs them. Blank = all are here already
    "site_looks_dir": "/opt/ripple/wordpress",  # the websites' colours and pictures, for the look of the sheets
    # Social media and news
    "social_command": "",                 # run with "publish" to post an inject's posts and stories, and "refresh" when an exercise starts. Blank = none on this server
    "posts_command": "",                  # finds each team's first post and first change to its website (ripple-team-posts). Blank = not recorded
    # Reset
    "site_content_command": "",           # run with "save" when an exercise starts and "restore" on a reset, to undo what was written on websites
    "ctf_reset_command": "",              # clears the CTF's scores on a reset. Blank = no CTF on this server
    "reset_extra_paths": [],
    "reset_commands": [],
    # System
    "services": ["postfix", "dovecot", "nginx"],
    "service_status_command": "systemctl is-active {service}",
    "exercises_dir": "exercises",
    "state_file": "state.json",
    "outbox_dir": "outbox",
    "social_signup": True,                # whether participants can make their own accounts on the social sites
    "admin_user": "ripple",
    "admin_password_hash": "",
    "admin_people": [],                   # co-facilitators' and observers' logins (people.py)
}
EDITABLE = [k for k in DEFAULT_CONFIG if not k.startswith("admin_")]
DEFAULT_PASSWORD = "ripple"  # every new server's, by the project owner's choice. The panel asks for a new one until it's changed

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DEFAULT_VHOST_MATCH = r"^[a-z0-9_-]+(\.[a-z0-9_-]+)+$"  # a <name>.<tld>-style folder, at least one dot
# Lines of the logins file that stay on the server: its own account, and what only its software uses
PRIVATE_LOGINS = re.compile(r"^(Server sign-in|Control panel)\b|\bdbpass=")
SESSION_TTL = 12 * 3600
LOGO_RE = re.compile(r"data:image/png;base64,[A-Za-z0-9+/]+={0,2}")
MAX_LOGO_CHARS = 1_200_000
RESERVED_TEAMS = {"team", "teams", "injects", "www", "mail", "webmail", "ripple", "control", "global", "homes", "printers", "print",
                  "inbox", "sent", "drafts", "junk", "spam", "trash", "archive"}  # the last few are mailbox folders
MAX_TEAMS = 12
NOT_TEAM_ROLES = {"white cell", "facilitator", "exercise control"}
NO_LOGO = {"image": "", "tone": "solid", "on_slides": True}


# --------------------------------------------------------------------------- helpers
WEB_ACTIONS = ("deface", "outage", "restore", "nginx503", "on", "off")


def now() -> float:
    return time.time()


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_") or "x"


def ssha512(pw: str) -> str:
    """Dovecot {SSHA512} scheme: base64(sha512(pw + salt) + salt)."""
    salt = os.urandom(8)
    digest = hashlib.sha512(pw.encode("utf-8") + salt).digest()
    return "{SSHA512}" + base64.b64encode(digest + salt).decode("ascii")


def atomic_write(path: Path, data: str, default_mode: int = 0o644) -> None:
    """Write via temp file + rename, preserving mode/owner of an existing file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if path.exists():
        st = path.stat()
        os.chmod(tmp, st.st_mode & 0o7777)
        if hasattr(os, "chown") and os.geteuid() == 0:
            try:
                os.chown(tmp, st.st_uid, st.st_gid)
            except OSError:
                pass
    else:
        os.chmod(tmp, default_mode)
    os.replace(tmp, path)


def team_id(name: str) -> str:
    """What goes in front of a team's addresses: "Kākāpō team" is kakapo-team."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain)[:16].strip("-")


def role_mailbox(role: str) -> str:
    """The short address a role's mailbox gets: "IT Security" is security, "Legal & Risk" is legal."""
    words = team_words(role.split("&")[0]) or team_words(role)
    return "-".join([w for w in words if w not in ("it", "ot", "operations", "management", "services")] or words)[:40] or "role"


def team_words(text: str) -> list:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def fmt_tokens(cmd: str, **kw) -> list:
    out = []
    for t in shlex.split(cmd):
        try:
            out.append(t.format(**kw))
        except (KeyError, IndexError, ValueError):
            out.append(t)
    return out


def safe_fill(text: str, values: dict) -> str:
    """Replace {known} placeholders only, leaving any other braces untouched."""
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


# --------------------------------------------------------------------------- core
class Panel:
    def __init__(self, config_path: Path, cli_dry: bool):
        self.lock = threading.RLock()
        self.config_path = config_path
        self.cli_dry = cli_dry
        self.cfg = dict(DEFAULT_CONFIG, admin_people=[])
        if config_path.exists():
            self.cfg.update(json.loads(config_path.read_text(encoding="utf-8")))
        else:
            self.save_config()
        self.sessions: dict = {}  # {cookie: {"until": time, "id": whose it is, blank for the main login}}
        self.people = People(self)
        self._default_login = ("", False)  # a password hash, and whether it's the default password
        self.services: dict = {}
        self.net: dict = {}  # the server's address, whether it's fixed, and when a change that isn't kept will be undone
        self.exercises: dict = {}
        self.builder = Builder(self)
        self.sheets = Sheets(self)
        self.reports = Reports(self)
        self.team_log = TeamLog(self)
        self.firsts = FirstResponses(self)
        self.ready = ReadyCheck(self)
        self.care = Care(self)
        self._catalogue = (None, [])
        self.state = self._load_state()
        self.logo = self._load_logo()
        self.mail_jobs = threading.Lock()
        self.team_jobs, self.team_run, self.sorting = threading.Lock(), 0, True
        self.tidy, self.fresh = False, False  # what the next run of _set_up_teams should clear away
        self.load_exercises()

    # ---- config / state
    @property
    def dry(self) -> bool:
        return self.cli_dry or bool(self.cfg.get("dry_run"))

    def save_config(self) -> None:
        atomic_write(self.config_path, json.dumps(self.cfg, indent=2), 0o600)

    def _fresh_state(self) -> dict:
        return {
            "participants": [],    # who gets mail: the roles' mailboxes, or the people the facilitator lists
            "mailboxes": "roles",  # or "people"
            "roles_off": {},       # roles a team doesn't have: {team id, or "" with no teams: ["finance"]}
            "role_passwords": {},  # {address: password}, kept so that sheets already printed still work
            "named_people": [],    # the list of people, while roles' mailboxes are in use
            "teams": [],           # [{"id": "blue", "name": "Blue", "password": "..."}]. An id never changes. Empty = one group
            "team_password": "",   # for the shared login when there are no teams
            "team_setup": {"status": "ready", "msg": ""},  # making the teams' sites: working, ready or failed
            "active_exercise": None,
            "clock": {"status": "ready", "started_at": 0, "elapsed_before": 0},
            "auto_fire": True,
            "auto_slides": True,
            "injects": {},
            "adhoc": [],
            "dropped_files": [],
            "site_state": {},
            "site_switched": {},   # sites an inject turned on or off, and what they were before
            "used": False,         # an exercise was run, or an inject sent, since everything was last cleared
            "site_content_at": 0,  # when the websites' content was last copied, for the reset to go back to
            "old_decks": [],
            "sheet_codes": {},     # team id: the code that opens its online sheet
            "sheets_online": False,
            "sheets_note": "",
            "report": "",          # the report that this run is written to
            "awaiting": {},        # emails sent in this run that a team hasn't replied to yet: {message id: which, to whom and when}
            "own_posts": [],       # what the panel posted on social media in this run
            "care_seen": 0,        # the backup, restore or update whose result the facilitator has seen
            "note_takers": {},     # team id: the people that team chose to keep its log
            "feedback_open": "",   # the report that participants' feedback goes in, while the form is open
            "log": [],
        }

    def _load_state(self) -> dict:
        st = self._fresh_state()
        p = self.local_path(self.cfg["state_file"])
        if p.exists():
            try:
                saved = json.loads(p.read_text(encoding="utf-8"))
                if saved.get("participants"):  # from before there were mailboxes for roles
                    saved.setdefault("mailboxes", "people")
                saved.setdefault("used", bool(saved.get("injects")) or saved.get("clock", {}).get("status", "ready") != "ready")
                st.update(saved)
            except Exception as e:  # corrupt state should never stop the panel starting
                print(f"! state file unreadable ({e}); starting fresh", file=sys.stderr)
        if st["team_setup"]["status"] == "working":
            st["team_setup"] = {"status": "failed", "msg": "The control panel restarted while the teams' websites were being made"}
        # a crash mid-send leaves 'sending' behind; surface it as failed
        for v in st["injects"].values():
            if v.get("status") == "sending":
                v["status"], v["detail"] = "failed", "Interrupted (panel restarted while sending)"
        return st

    def save_state(self) -> None:
        with self.lock:
            atomic_write(self.local_path(self.cfg["state_file"]), json.dumps(self.state, indent=1), 0o600)

    @staticmethod
    def write_private(path: Path, data: str) -> None:
        atomic_write(path, data, 0o600)

    def log(self, level: str, msg: str) -> None:
        with self.lock:
            self.state["log"].append({"t": now(), "el": self.elapsed(), "level": level, "msg": msg})
            self.state["log"] = self.state["log"][-1000:]
        print(f"[{time.strftime('%H:%M:%S')}] {level.upper():5} {msg}", flush=True)

    # ---- paths & commands
    def local_path(self, p) -> Path:
        p = Path(p)
        return p if p.is_absolute() else BASE / p

    def sys_path(self, p) -> Path:
        """System paths are redirected into ./sandbox in dry-run mode."""
        p = self.local_path(p)
        if self.dry:
            return BASE / "sandbox" / str(p).lstrip("/\\")
        return p

    def run(self, cmd: str, **kw):
        argv = fmt_tokens(cmd, **kw)
        shown = " ".join(shlex.quote(a) for a in argv)
        if self.dry:
            return True, f"[dry-run] {shown}"
        try:
            r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
            out = (r.stdout + r.stderr).strip()
            return r.returncode == 0, f"{shown} -> exit {r.returncode}" + (f": {out[:300]}" if out else "")
        except FileNotFoundError:
            return False, f"{shown} -> command not found"
        except subprocess.TimeoutExpired:
            return False, f"{shown} -> timed out"

    # ---- services
    def refresh_services(self) -> None:
        res = {}
        for svc in self.cfg.get("services", []):
            if self.dry:
                res[svc] = "dry-run"
                continue
            argv = fmt_tokens(self.cfg["service_status_command"], service=svc)
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=5)
                res[svc] = (r.stdout.strip() or r.stderr.strip() or f"exit {r.returncode}").splitlines()[0]
            except Exception as e:
                res[svc] = f"unknown ({type(e).__name__})"
        self.services = res

    # ---- exercises
    def load_exercises(self) -> None:
        exdir = self.local_path(self.cfg["exercises_dir"])
        exdir.mkdir(parents=True, exist_ok=True)
        found = {}
        for d in sorted(exdir.iterdir()):
            f = d / "exercise.json"
            if d.is_dir() and f.exists() and not d.name.startswith("."):
                ex = self._parse_exercise(d, f)
                found[ex["id"]] = ex
        with self.lock:
            self.exercises = found

    def _parse_exercise(self, d: Path, f: Path) -> dict:
        errors, warnings = [], []
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            raw = {}
            errors.append(f"exercise.json could not be parsed: {e}")
        ex = {
            "id": d.name,
            "path": str(d),
            "title": raw.get("title") or d.name,
            "sector": raw.get("sector", ""),
            "incident_type": raw.get("incident_type", ""),
            "sites": [str(h).strip().lower() for h in (raw.get("sites") or []) if str(h).strip()],
            "duration_min": raw.get("duration_min") or 0,
            "summary": raw.get("summary", ""),
            "briefing": raw.get("briefing", ""),
            "roles": [str(r) for r in raw.get("roles", [])],
            "personas": raw.get("personas", {}) or {},
            "injects": [],
            "slides": None,
            "made_here": bool(raw.get("made_here")),  # by the builder, which can change it
            "draft": bool(raw.get("draft")),
            "errors": errors,
            "warnings": warnings,
        }
        seen = set()
        for i, r in enumerate(raw.get("injects", [])):
            inj = self._norm_inject(r, i)
            if inj["id"] in seen:
                errors.append(f"Duplicate inject id {inj['id']}")
            seen.add(inj["id"])
            if inj["from"] and inj["from"] not in ex["personas"] and "@" not in inj["from"]:
                warnings.append(f"{inj['id']}: unknown persona '{inj['from']}'")
            for rel in inj["attachments"] + [x["file"] for x in inj["drop"]]:
                if not self.ex_file(ex, rel):
                    warnings.append(f"{inj['id']}: file not found '{rel}'")
            for p in inj["social"]:
                if p["site"] not in SOCIAL_SITES:
                    warnings.append(f"{inj['id']}: unknown social site '{p['site']}'")
            for w in inj["web"]:
                if not w["site"]:
                    warnings.append(f"{inj['id']}: web inject has no site id")
                if w["action"] not in WEB_ACTIONS:
                    warnings.append(f"{inj['id']}: unknown web action '{w['action']}'")
                if w["page"] and not self.ex_file(ex, w["page"]):
                    warnings.append(f"{inj['id']}: web page not found '{w['page']}'")
            ex["injects"].append(inj)
        self._parse_slides(ex, d / "slides.json")
        ex["injects"].sort(key=lambda x: (x["at_min"] is None, x["at_min"] or 0))
        return ex

    @staticmethod
    def _parse_slides(ex: dict, f: Path) -> None:
        """The pack's optional deck. A slide with an inject's id is shown when that inject is sent."""
        if not f.exists():
            return
        try:
            deck = json.loads(f.read_text(encoding="utf-8"))
            slides = [dict(s) for s in deck["slides"]]
            ids = [s["id"] for s in slides]
        except Exception as e:
            ex["warnings"].append(f"slides.json could not be used: {type(e).__name__}: {e}")
            return
        if not slides:
            return
        for i in sorted({i for i in ids if ids.count(i) > 1}):
            ex["warnings"].append(f"slides.json: more than one slide has the id {i}")
        injects = {i["id"]: i for i in ex["injects"]}
        for s in slides:  # presenters see the facilitator's notes; participants are never sent them
            inj = injects.get(s["id"])
            if inj and not s.get("notes"):
                s["notes"] = f"{inj['id']}: {inj['title']}\n\n{inj['notes']}".strip()
        ex["slides"] = {"id": "ex_" + re.sub(r"[^A-Za-z0-9_-]", "-", ex["id"])[:60], "name": deck.get("name") or ex["title"],
                        "theme": deck.get("theme", "midnight"), "transition": deck.get("transition", "fade"), "slides": slides}

    @staticmethod
    def _norm_inject(r: dict, i: int) -> dict:
        def as_list(v):
            if v is None:
                return []
            return [v] if isinstance(v, str) else list(v)

        at = r.get("at_min")
        try:
            at = None if at in (None, "", "manual") else float(at)
        except (TypeError, ValueError):
            at = None
        drop = []
        for item in as_list(r.get("drop")):
            drop.append(item if isinstance(item, dict) else {"file": item})
        web = []
        for item in as_list(r.get("web")):
            if isinstance(item, str):
                item = {"site": item}
            web.append({"site": str(item.get("site", "")).strip(),
                        "action": (item.get("action") or "deface").strip().lower(),
                        "page": item.get("page", "")})
        inj = {
            "id": str(r.get("id") or f"I{i + 1:02d}"),
            "title": r.get("title") or "Untitled inject",
            "at_min": at,
            "to_roles": as_list(r.get("to_roles")) or ["all"],
            "to": as_list(r.get("to")),
            "from": r.get("from", ""),
            "subject": r.get("subject", ""),
            "body": r.get("body", ""),
            "body_html": r.get("body_html", ""),
            "priority": r.get("priority", "normal"),
            "attachments": as_list(r.get("attachments")),
            "drop": drop,
            "drop_roles": as_list(r.get("drop_roles")),
            "web": web,
            "social": [dict(p, site=str(p.get("site", "")).strip().lower()) for p in as_list(r.get("social")) if isinstance(p, dict)],
            "news": [p for p in as_list(r.get("news")) if isinstance(p, dict)],
            "notes": r.get("notes", ""),
            "hold": bool(r.get("hold", False)),
        }
        ch = []
        if inj["subject"] or inj["body"]:
            ch.append("email")
        if inj["drop"]:
            ch.append("files")
        if inj["web"]:
            ch.append("web")
        ch += [k for k in ("social", "news") if inj[k]]
        inj["channels"] = ch or ["facilitator"]
        return inj

    @staticmethod
    def ex_file(ex: dict, rel: str):
        root = Path(ex["path"]).resolve()
        p = (root / rel).resolve()
        return p if (root in p.parents and p.is_file()) else None

    def active(self):
        return self.exercises.get(self.state.get("active_exercise") or "")

    def persona(self, ex: dict, key: str, team: str = ""):
        dom = self.domain(team)
        p = (ex or {}).get("personas", {}).get(key)
        if p:
            return p.get("name", key), p.get("email", "").replace("{domain}", dom)
        if "@" in (key or ""):
            return "", key.replace("{domain}", dom)
        return "Exercise Control", f"control@{dom}"

    def clear_warning(self, ex_id: str = None, teams: list = None) -> str:
        """What the facilitator should know before choosing this exercise, or these teams, wipes what a group did. Blank if nothing is lost."""
        st = self.state
        if not st["used"] or st["clock"]["status"] in ("running", "paused"):
            return ""  # while it's running, the change is refused
        if teams is None:
            if not self.active() or ex_id == st["active_exercise"]:
                return ""
            why = "Changing the exercise"
        else:
            if bool(teams) == bool(st["teams"]):
                return ""
            why = "Adding teams" if teams else "Going back to one group"
        return (f"{why} clears what the last run left behind: messages in the mailboxes, shared files, changes to the exercise's websites, "
                "social media posts and accounts, " + ("CTF scores, " if self.cfg.get("ctf_reset_command") else "") + "and news stories. This can't be undone. Copy anything you want to keep first. The run's report is kept.")

    def clear_last_run(self) -> None:
        """Nothing of the last group's is left for the next one. The exercise's websites are made again too."""
        report = self.reset(["run", "mail", "shares", "web", "content", "ctf", "paths", "commands"])
        with self.lock:
            if all(r["ok"] for r in report):
                self.state["used"] = False
            self.fresh = True

    def clear_exercise(self) -> None:
        """No exercise is chosen any more, so what was made for the last one goes."""
        if self.state["used"]:
            self.clear_last_run()
        with self.lock:
            self.state["active_exercise"] = None
            self._rewind()
            self.log("info", "No exercise selected")
            self.save_state()
        self.tidy = True
        self.exercise_changed()

    def select_exercise(self, ex_id: str):
        with self.lock:
            if self.state["clock"]["status"] in ("running", "paused"):
                return False, "Stop (end) the current run before switching exercise."
            if ex_id not in self.exercises:
                return False, "Unknown exercise"
            if self.exercises[ex_id]["draft"]:
                return False, "This exercise is a draft. Finish it in the builder first."
            clear = self.state["used"] and self.active() and self.state["active_exercise"] != ex_id
        if clear:  # before the mailboxes change, or the old ones couldn't be emptied
            self.clear_last_run()
        with self.lock:
            self.state["active_exercise"] = ex_id
            self._rewind()
            self.log("info", f"Exercise selected: {self.exercises[ex_id]['title']}")
            self.save_state()
        if not self.cfg.get("teams_command"):  # otherwise once its websites are made
            self.match_sites(self.exercises[ex_id])
        self.exercise_changed()
        return True, "Exercise selected"

    def exercise_changed(self) -> None:
        """The selected exercise is a different one, or was edited."""
        if self.set_role_mailboxes() or (self.cfg.get("postfix_virtual_file") and self.cfg.get("white_cell_address")):
            self.sync_accounts()  # persona aliases depend on the exercise
        self.load_slides(restart=True)
        self.set_up_teams()

    # ---- teams
    def domain(self, team: str = "") -> str:
        return f"{team}.{self.cfg['mail_domain']}" if team else self.cfg["mail_domain"]

    def team_name(self, tid: str) -> str:
        return next((t["name"] for t in self.state["teams"] if t["id"] == tid), "")

    def team_login(self, tid: str = "") -> dict:
        """The login a team shares, for its website, social accounts and file shares."""
        pw = next((t["password"] for t in self.state["teams"] if t["id"] == tid), "") if tid else self.state["team_password"]
        return {"username": f"team-{tid}" if tid else "team", "password": pw}

    def social_login(self, tid: str = "") -> dict:
        """The account a team runs for its organisation on the shared social sites, named as ripple-teams names it."""
        ex, login = self.active(), self.team_login(tid)
        own = self.team_sites(ex)[1] if ex else []
        if not own or not login["password"]:
            return {"username": "", "password": ""}
        return {"username": "_".join(x for x in (own[0].split(".")[0], tid) if x).replace("-", "_"), "password": login["password"]}

    def exercise_uses(self, ex: dict) -> list:
        """Every website an exercise touches, including those an inject turns on later."""
        return list(dict.fromkeys(self.exercise_sites(ex) + [w["site"].lower() for i in ex["injects"] for w in i["web"] if w["site"]]))

    def team_sites(self, ex: dict) -> tuple:
        """The websites each team gets its own copy of, and the ones of those it runs itself: its organisation's."""
        used = set(self.exercise_uses(ex)) if ex else set()
        copy = [s for s in self.known_sites() if not s["team"] and s.get("kind") and (s["host"] in used or s["id"] in used)]
        copy.sort(key=lambda s: (s["kind"] != "organisation", s["host"]))  # its social accounts are named after the first
        return [s["host"] for s in copy], [s["host"] for s in copy if s["kind"] in ("organisation", "own")]

    def save_teams(self, rows: list):
        """rows: [{"id": "blue"}] keeps a team, [{"name": "Green"}] adds one. A team that isn't listed is deleted."""
        with self.lock:
            if self.state["clock"]["status"] in ("running", "paused"):
                return False, "End the exercise before changing the teams."
            if self.state["team_setup"]["status"] == "working":
                return False, "The websites are still being made. Try again in a minute."
            if not (self.cfg.get("teams_command") or self.dry):
                return False, "This server isn't set up for teams."
            old = {t["id"]: t for t in self.state["teams"]}
            teams, seen = [], set()
            for r in rows:
                if r.get("id") in old:
                    team = old[r["id"]]
                else:
                    name = " ".join(str(r.get("name", "")).split())
                    tid = team_id(name)
                    if not tid or len(name) > 30 or re.search(r"^\W|[./|\\\"*%\x00-\x1f]", name):
                        return False, "Give each team a short name made of letters or numbers."
                    if tid in RESERVED_TEAMS or tid.endswith("-injects"):
                        return False, f"“{name}” is used by the platform. Choose another name."
                    team = {"id": tid, "name": name, "password": gen_password()}
                if team["id"] in seen or (r.get("id") not in old and team["id"] in old):
                    return False, f"There is already a team called {team['name']}."
                seen.add(team["id"])
                teams.append(team)
            if len(teams) > MAX_TEAMS:
                return False, f"One server can have up to {MAX_TEAMS} teams."
        if self.state["used"] and bool(teams) != bool(old):
            self.clear_last_run()  # from ordinary addresses to the teams' own, or back
        with self.lock:
            gone = [i for i in old if i not in seen]
            self.state["teams"] = teams
            named = self.state["named_people" if self.state["mailboxes"] == "roles" else "participants"]
            taken = {p["email"] for p in named if p.get("team") not in gone}
            for p in named:  # people from a deleted team stay on the list, with an ordinary address
                if p.get("team") in gone:
                    was, p["team"] = p["team"], ""
                    p["email"] = self._home_address(p["email"], "", gone)
                    if p["email"] in taken:
                        p["email"] = p["email"].replace("@", f".{was}@", 1)
                    taken.add(p["email"])
            for key in ("site_state", "site_switched"):
                for sid in [s for s in self.state[key] if s.split(".")[0] in gone]:
                    self.state[key].pop(sid)
            for tid in gone:
                self.state["roles_off"].pop(tid, None)
                self.state["note_takers"].pop(tid, None)
                self.state["role_passwords"] = {a: p for a, p in self.state["role_passwords"].items() if not a.endswith("@" + self.domain(tid))}
            for st in self.state["injects"].values():
                st.pop("teams", None)
            self.set_role_mailboxes()
            self.log("info", "Teams: " + (", ".join(t["name"] for t in teams) or "none, everyone is in one group"))
            self.save_state()
        self.sync_accounts()
        self.set_up_teams()
        return True, "Teams saved"

    def set_up_teams(self) -> None:
        """Makes the websites, logins and accounts this exercise needs, for each team, and deletes the last exercise's.
        It can take minutes, so it runs in the background."""
        if not (self.cfg.get("teams_command") or self.dry):
            return
        with self.lock:
            self.team_run += 1
            if not self.state["team_password"]:
                self.state["team_password"] = gen_password()
            self.state["team_setup"] = {"status": "working", "msg": ""}
            self.save_state()
        if self.dry:
            self._set_up_teams()
        else:
            threading.Thread(target=self._set_up_teams, daemon=True).start()

    def _set_up_teams(self) -> None:
        with self.team_jobs:  # one at a time; each takes the latest teams and exercise
            with self.lock:
                run, tidy, fresh = self.team_run, self.tidy, self.fresh
                self.tidy = self.fresh = False
                ex, teams = self.active(), [dict(t) for t in self.state["teams"]]
                copy, own = self.team_sites(ex)
                want = {"teams": teams, "single": {"password": self.state["team_password"]}, "copy": copy, "own": own,
                        "mail_domain": self.cfg["mail_domain"], "fresh": fresh,
                        # Never while it's running, in case it's being edited: a team may be using the site
                        "tidy": (tidy or bool(ex)) and self.state["clock"]["status"] not in ("running", "paused")}
                if fresh:
                    self._forget_sites()
            if self.dry:
                ok, msg = self._rehearse_teams(want)
            else:
                try:
                    r = subprocess.run(shlex.split(self.cfg["teams_command"]), input=json.dumps(want), capture_output=True, text=True, timeout=1800)
                    ok, msg = r.returncode == 0, (r.stderr.strip() or r.stdout.strip())[-600:]
                except (OSError, subprocess.SubprocessError) as e:
                    ok, msg = False, type(e).__name__
            with self.lock:
                if run != self.team_run:
                    self.tidy, self.fresh = self.tidy or tidy, self.fresh or fresh and not ok
                    return  # changed meanwhile, so another run is waiting to start
                self._forget_sites({s["host"] for s in self.web_sites()})
            if ex:
                good, why = self.match_sites(ex)
                ok, msg = ok and good, msg if good else f"{msg} {why}".strip()
            if ex:
                self.sync_accounts()  # the addresses on the websites
                for t in teams:
                    if self.cfg.get("white_cell_address") and self.cfg.get("mail_folder_command"):
                        self.run(self.cfg["mail_folder_command"], to=self.cfg["white_cell_address"], folder=t["name"])  # fails if it's there
            with self.lock:
                self.state["team_setup"] = {"status": "ready" if ok else "failed", "msg": "" if ok else msg}
                if not ok:
                    self.tidy, self.fresh = self.tidy or tidy, self.fresh or fresh  # for when they try again
                    self.log("error", f"Setting up the exercise: {msg}")
                elif teams:
                    self.log("ok", f"Each team's websites are ready ({', '.join(t['name'] for t in teams)})")
                elif copy:
                    self.log("ok", f"The exercise's websites are ready ({', '.join(copy)})")
                self.save_state()

    def _forget_sites(self, here: set = ()) -> None:
        """A website that's been deleted, or is about to be, isn't defaced or switched any more."""
        ours, ids = {s["host"] for s in self.catalogue()}, [t["id"] + "." for t in self.state["teams"]]
        for key in ("site_state", "site_switched"):
            for sid in list(self.state[key]):
                if sid not in here and (sid in ours or any(sid.startswith(i) and sid[len(i):] in ours for i in ids)):
                    self.state[key].pop(sid)

    def _rehearse_teams(self, want: dict):
        """In rehearsal, the exercise's sites are empty folders in the sandbox."""
        teams, copy, ids = want["teams"], want["copy"], {t["id"] for t in want["teams"]}
        ours = {s["host"]: s for s in self.catalogue()}
        root, conf = self.sys_path(self.cfg["vhosts_root"]), self.sys_path(self.cfg["nginx_sites_available"])

        def base(s):
            return s["host"][len(s["team"]) + 1:] if s["team"] else s["host"]

        def drop(s):
            shutil.rmtree(self.sys_path(s["root"]), ignore_errors=True)
            (conf / s["host"]).unlink(missing_ok=True)
            (conf.parent / "sites-enabled" / s["host"]).unlink(missing_ok=True)

        for s in self.web_sites():
            unused = want["tidy"] and (want["fresh"] or base(s) not in copy)
            if s["team"] and (s["team"] not in ids or unused) or s["host"] in ours and unused:
                drop(s)
        for host in [h for h in copy if h in ours and not (root / h).exists()]:
            (root / host).mkdir(parents=True)
            conf.mkdir(parents=True, exist_ok=True)
            (root / host / ".ripple-site.json").write_text(json.dumps({k: ours[host][k] for k in ("title", "about", "kind", "emails")}), encoding="utf-8")
            (conf / host).write_text(f"server {{ listen 80; server_name {host}; }}\n", encoding="utf-8")
        for t in ids:
            for host in copy:
                new = root / f"{t}.{host}"
                if not new.exists():
                    new.mkdir()
                    about = json.loads((root / host / ".ripple-site.json").read_text(encoding="utf-8"))
                    about.update(team=t, emails=[e.replace("@" + host, f"@{t}.{host}") for e in about.get("emails", [])])
                    (new / ".ripple-site.json").write_text(json.dumps(about), encoding="utf-8")
                    (conf / f"{t}.{host}").write_text(f"server {{ listen 80; server_name {t}.{host}; }}\n", encoding="utf-8")
        for s in self.web_sites() if ids else []:
            if s["host"] in ours:
                drop(s)
        return True, ""

    def for_team(self, text: str, team: str, sites: list) -> str:
        """Addresses in a message become the team's own: aquaflow-water.rpl is blue.aquaflow-water.rpl."""
        for host in [s["host"][len(team) + 1:] for s in sites if team and s["team"] == team]:
            text = re.sub(rf"(?<![\w.-]){re.escape(host)}(?![\w-])", f"{team}.{host}", text)
        return text

    def sort_mail(self) -> None:
        """Moves what each team sent from the facilitator's inbox into the team's folder."""
        to, cmd = self.cfg.get("white_cell_address"), self.cfg.get("mail_sort_command")
        with self.lock:
            teams, people = list(self.state["teams"]), [dict(p) for p in self.state["participants"]]
        if not (to and cmd) or self.dry:
            return
        works = True
        for t in teams:
            home = "@" + self.domain(t["id"])
            for sender in [home] + [p["email"] for p in people if p.get("team") == t["id"] and not p["email"].endswith(home)]:
                ok, msg = self.run(cmd, to=to, folder=t["name"], sender=sender)
                if not ok and self.cfg.get("mail_folder_command"):  # the folder is missing, if making it failed or someone deleted it
                    made, why = self.run(self.cfg["mail_folder_command"], to=to, folder=t["name"])
                    ok, msg = self.run(cmd, to=to, folder=t["name"], sender=sender) if made else (False, f"{msg} {why}")
                if not ok and self.sorting:
                    self.log("error", f"Can't sort the facilitator's mail by team, so it stays in the inbox: {msg}")
                works &= ok
        self.sorting = works

    # ---- slides (the presentation system). A problem here is logged, and never stops an inject.
    def _slides_send(self, op: str, payload: dict):
        if self.dry:
            return True, f"[dry-run] {op}"
        try:
            text = Path(self.cfg["slides_key_file"]).read_text(encoding="utf-8")
            named = re.search(r"^(?:RIPPLE_KEY|SLIDESYNQ_KEY)=(.+)$", text, re.M)
            key = (named.group(1) if named else text).strip()
            req = urllib.request.Request(self.cfg["slides_url"].rstrip("/") + "/api/state",
                                         data=json.dumps({"op": op, "payload": payload}).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=4):
                return True, "ok"
        except urllib.error.HTTPError as e:
            return False, {400: "another presentation is on screen, or that slide was removed" if op == "showSlide" else "the presentation system refused it",
                           401: "the presenter password was refused"}.get(e.code, f"the presentation system answered {e.code}")
        except Exception as e:
            return False, f"the presentation system can't be reached ({type(e).__name__})"

    def slides_ready(self) -> bool:
        ex = self.active()
        return bool(self.cfg.get("slides_url") and ex and ex["slides"])

    def slides_follow(self) -> bool:
        return self.slides_ready() and bool(self.state.get("auto_slides", True))

    def load_slides(self, restart: bool = False) -> None:
        """Put the exercise's deck on screen. A deck the presenter has edited is kept."""
        if not self.slides_follow():
            return
        if self.logo["image"]:
            self.send_logo()  # puts it back if the presentation system has lost it
        ex = self.active()
        if ex["slides"]["id"] in self.state["old_decks"]:
            # Not there is fine too. If it can't be reached, loading fails as well, and it's tried again next time.
            self._slides_send("deletePresentation", {"id": ex["slides"]["id"]})
        ok, msg = self._slides_send("loadPresentation", {"presentation": self._deck_with_pictures(ex), "restart": restart})
        if ok:
            self.state["old_decks"] = [i for i in self.state["old_decks"] if i != ex["slides"]["id"]]
        self.log("ok" if ok else "error", "Slides: the exercise's slides are on screen" if ok else f"Slides not loaded: {msg}")
        self.save_state()

    def slides_changed(self, ex: dict) -> None:
        """The builder changed this exercise's slides, so the copy in the presentation system is out of date."""
        if ex["slides"] and ex["slides"]["id"] not in self.state["old_decks"]:
            self.state["old_decks"].append(ex["slides"]["id"])

    def _deck_with_pictures(self, ex: dict) -> dict:
        slides = []
        for s in ex["slides"]["slides"]:
            s = dict(s)
            f = self.ex_file(ex, s.pop("image_file", "") or "")
            kind = exercise_builder.IMAGE_TYPES.get(f.suffix.lower()) if f else None
            if kind and f.stat().st_size <= exercise_builder.MAX_SLIDE_IMAGE:
                s["image"] = f"data:{kind};base64,{base64.b64encode(f.read_bytes()).decode()}"
            slides.append(s)
        return dict(ex["slides"], slides=slides)

    def show_slide(self, slide_id: str) -> str:
        """Show one slide, if the deck has it. Returns what happened, or nothing if there was nothing to do."""
        if not self.slides_follow():
            return ""
        deck = self.active()["slides"]
        if slide_id not in [s["id"] for s in deck["slides"]]:
            return ""
        ok, msg = self._slides_send("showSlide", {"id": deck["id"], "slideId": slide_id})
        return "Slide shown" if ok else f"Slide not changed: {msg}"

    def set_auto_slides(self, on: bool) -> None:
        with self.lock:
            self.state["auto_slides"] = on
            self.log("info", f"Slides {'follow' if on else 'no longer follow'} the injects")
            self.save_state()
        self.load_slides()

    # ---- the facilitator's logo: kept beside the state file, so updates and resets leave it alone
    def _logo_file(self) -> Path:
        return self.local_path(self.cfg["state_file"]).with_name("logo.json")

    def _load_logo(self) -> dict:
        try:
            return dict(NO_LOGO, **json.loads(self._logo_file().read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return dict(NO_LOGO)

    def _save_logo(self, logo: dict) -> None:
        atomic_write(self._logo_file(), json.dumps(logo), 0o600)
        self.logo = logo

    def set_logo(self, image, tone):
        """The browser makes every picture a small PNG first. An empty image removes the logo."""
        image = str(image or "")
        if image:
            if len(image) > MAX_LOGO_CHARS:
                return False, "That picture is too big. Try a smaller one."
            if not LOGO_RE.fullmatch(image) or not image.split(",", 1)[1].startswith("iVBORw0KGgo"):
                return False, "That isn't a picture the panel can use. Try a PNG or JPG."
        with self.lock:
            self._save_logo({"image": image, "tone": tone if tone in ("dark", "light") else "solid", "on_slides": False})
        done = "Logo saved" if image else "Logo removed"
        self.log("info", done)
        if not self.cfg.get("slides_url"):
            self.save_state()
            return True, done
        ok, msg = self.send_logo()
        if not ok:
            self.log("error", f"Logo not changed on the slides: {msg}")
        self.save_state()
        return True, done if ok else f"{done}, but the slides haven't changed: {msg}. The panel will keep trying."

    def send_logo(self):
        """Give the presentation system the current logo. The scheduler tries again if this fails."""
        if self.dry:
            return False, "rehearsal mode is on"
        logo = self.logo
        ok, msg = self._slides_send("setLogo", {"image": logo["image"], "tone": logo["tone"]})
        with self.lock:
            if ok and logo is self.logo and not logo["on_slides"]:
                self._save_logo(dict(logo, on_slides=True))
        return ok, msg

    # ---- clock
    def elapsed(self) -> float:
        c = self.state["clock"]
        e = c.get("elapsed_before", 0)
        if c.get("status") == "running":
            e += now() - c.get("started_at", now())
        return max(0.0, e)

    def clock_action(self, action: str, seconds: float = 0):
        ok, msg = self._clock_action(action, seconds)
        if ok:
            what = {"pause": "Exercise paused", "resume": "Exercise carried on", "end": "Exercise ended",
                    "adjust": f"Clock moved {'on' if seconds >= 0 else 'back'} {abs(int(seconds)) // 60} min"}.get(action)
            if action == "adjust":
                self.firsts.clock_moved(seconds)
            if action == "start":
                self.reports.begin(self.active())
            elif what:
                self.reports.event("end" if action == "end" else "clock", what)
        if ok and action in ("start", "rewind"):
            self.load_slides(restart=action == "rewind")
            if action == "start" and self.cfg.get("site_content_command"):
                threading.Thread(target=self.save_site_content, daemon=True).start()  # takes seconds, so the clock doesn't wait
            if action == "start" and self.cfg.get("social_command"):
                threading.Thread(target=self.refresh_public, daemon=True).start()
        elif ok and action == "end":
            threading.Thread(target=self.firsts.look, daemon=True).start()  # for a reply sent in the last few seconds
            shown = self.show_slide("debrief")
            if shown:
                self.log("info", shown)
        return ok, msg

    def save_site_content(self) -> None:
        """Copy what's on the websites as the exercise starts, for the reset to go back to."""
        with self.lock:
            self.state["site_content_at"] = 0
        ok, msg = self.run(self.cfg["site_content_command"] + " save")
        with self.lock:
            self.state["site_content_at"] = now() if ok else 0
            if not ok:
                self.log("error", f"Couldn't copy the websites' content, so a reset won't undo news and pages written from now on: {msg}")
            self.save_state()

    def _clock_action(self, action: str, seconds: float = 0):
        with self.lock:
            c = self.state["clock"]
            st = c["status"]
            if action == "start" and st == "ready":
                if not self.active():
                    return False, "Select an exercise first"
                if self.state["team_setup"]["status"] == "working":
                    return False, "The websites are still being made. Try again in a minute."
                self.state["used"] = True
                c.update(status="running", started_at=now(), elapsed_before=0)
                self.log("info", "Exercise started")
            elif action == "pause" and st == "running":
                c.update(status="paused", elapsed_before=self.elapsed())
                self.log("info", "Exercise paused")
            elif action == "resume" and st == "paused":
                c.update(status="running", started_at=now())
                self.log("info", "Exercise resumed")
            elif action == "end" and st in ("running", "paused"):
                c.update(elapsed_before=self.elapsed(), status="ended")
                self.log("info", "Exercise ended")
            elif action == "adjust" and st in ("running", "paused"):
                c["elapsed_before"] = max(0.0, self.elapsed() + float(seconds))
                c["started_at"] = now()
                self.log("info", f"Clock adjusted {'+' if seconds >= 0 else ''}{int(seconds // 60)} min")
            elif action == "rewind" and st in ("ready", "ended"):
                self._rewind()
                self.log("info", "Run rewound to T+00:00")
            else:
                return False, f"Can't '{action}' while {st}"
            self.save_state()
            return True, "ok"

    def _rewind(self) -> None:
        self.state["clock"] = {"status": "ready", "started_at": 0, "elapsed_before": 0}
        self.state["injects"] = {}
        self.state["adhoc"] = []
        self.state["awaiting"] = {}
        self.state["report"] = ""  # it's kept, but nothing more is written to it by itself

    # ---- injects
    def inject_state(self, inj: dict) -> dict:
        st = dict(self.state["injects"].get(inj["id"], {}))
        st.setdefault("status", "pending")
        st.setdefault("hold", inj["hold"])
        return st

    def set_inject(self, inj_id: str, action: str, value=None):
        with self.lock:
            ex = self.active()
            inj = next((i for i in (ex or {}).get("injects", []) if i["id"] == inj_id), None)
            if not inj:
                return False, "Unknown inject"
            st = self.state["injects"].setdefault(inj_id, {})
            if st.get("status") == "sending":
                return False, "Inject is sending"
            if action == "hold":
                st["hold"] = bool(value)
                self.log("info", f"{inj_id} {'held' if value else 'released'}")
            elif action == "skip":
                st["status"] = "skipped"
                self.log("info", f"{inj_id} skipped")
                self.reports.event("inject", f"Not sent: {inj['title']}")
            elif action == "requeue":
                st.update(status="pending", detail="", teams={}, posted=False)
                self.log("info", f"{inj_id} re-queued")
            else:
                return False, "Unknown action"
            self.save_state()
            return True, "ok"

    def _resolve(self, roles, emails, participants, team=""):
        want = {r.strip().lower() for r in roles}
        people = [p for p in participants if ("all" in want or p.get("role", "").strip().lower() in want)
                  and (not team or p.get("team") == team)]
        if not people and want - NOT_TEAM_ROLES:  # a small team may not have the role, so everyone in it gets the message
            people = [p for p in participants if p.get("role", "").strip().lower() not in NOT_TEAM_ROLES and (not team or p.get("team") == team)]
        extra = [e.replace("{domain}", self.domain(team)) for e in emails if e]
        return people, extra

    def _pick_teams(self, teams):
        """The team ids asked for, or every team. One blank id when there are no teams."""
        ids = [t["id"] for t in self.state["teams"]]
        if not ids:
            return [""]
        return [i for i in ids if i in teams] if teams else ids

    def fire(self, inj_id: str, mode: str = "manual", claimed: bool = False, teams: list = None):
        """Sends an inject. With teams set up, that's every team that hasn't had it, or everyone again if they all have,
        or just the teams asked for."""
        with self.lock:
            ex = self.active()
            inj = next((i for i in (ex or {}).get("injects", []) if i["id"] == inj_id), None)
            if not inj:
                return False, "Unknown inject"
            st = self.state["injects"].setdefault(inj_id, {})
            if st.get("status") == "sending" and not claimed:
                return False, "Already sending"
            targets = self._pick_teams(teams)
            if not targets:
                return False, "Unknown team"
            had = st.get("teams") or {}
            # Everyone shares the social and news sites, so a post goes up with the first team's copy, and again only if everyone gets the inject again
            every_team = all(had.get(t["id"], {}).get("status") == "fired" for t in self.state["teams"])
            post = not st.get("posted") or (every_team and not teams)
            if not teams:
                targets = [t for t in targets if had.get(t, {}).get("status") != "fired"] or targets
            before = "pending" if claimed else st.get("status", "pending")
            st["status"] = "sending"
            self.state["used"] = True
            participants = [dict(p) for p in self.state["participants"]]
            el = self.elapsed()
        results = {}
        for team in targets:
            good, details = True, []
            try:
                if "email" in inj["channels"]:
                    ok, msg = self._send_inject_email(ex, inj, participants, el, team)
                    good &= ok
                    details.append(msg)
                if "files" in inj["channels"]:
                    ok, msg = self._drop_files(ex, inj, participants, team)
                    good &= ok
                    details.append(msg)
            except Exception as e:
                good = False
                details.append(f"Error: {type(e).__name__}: {e}")
            results[team] = (good, details)
        notes, web_ok, posted = [], True, False
        try:
            if "web" in inj["channels"]:
                web_ok, msg = self._apply_web(ex, inj, mode, targets)
                notes.append(msg)
        except Exception as e:
            web_ok = False
            notes.append(f"Error: {type(e).__name__}: {e}")
        if post and (inj["social"] or inj["news"]):
            posted, msg = self._publish(inj["social"], inj["news"], self._placeholders(ex, el))
            web_ok &= posted
            notes.append(msg)
        if inj["channels"] == ["facilitator"]:
            notes.append("Facilitator-delivered (no automated channel)")
        ok = web_ok and all(good for good, _ in results.values())
        with self.lock:
            every = [t["id"] for t in self.state["teams"]]
            if every:
                had = dict(had, **{t: {"status": "fired" if good and web_ok else "failed", "at": el} for t, (good, _) in results.items()})
                states = [had.get(t, {}).get("status") for t in every]
                status = ("fired" if all(x == "fired" for x in states) else "failed" if "failed" in states
                          else "skipped" if before == "skipped" else "pending")
            else:
                status = "fired" if ok else "failed"
            # several due at once finish in any order: the latest one's slide wins
            later = mode == "auto" and any(i["at_min"] is not None and i["at_min"] > inj["at_min"]
                                           and self.state["injects"].get(i["id"], {}).get("status") in ("sending", "fired")
                                           for i in ex["injects"])
            # Everyone sees the slides, so one waits until every team has the inject. Sending it again doesn't take the slides back.
            show = status == "fired" and not st.get("slide") and not later
            if status == "fired":
                self.state["injects"].setdefault(inj_id, {})["slide"] = True
        if show:
            shown = self.show_slide(inj_id)
            if shown:
                notes.append(shown)
        parts = [f"{self.team_name(t)}: {', '.join(d)}" if t else " | ".join(d) for t, (_, d) in results.items() if d]
        text = " | ".join(parts + notes)
        with self.lock:
            st = self.state["injects"].setdefault(inj_id, {})
            if inj["social"] or inj["news"]:
                st["posted"] = st.get("posted") or posted
            st.update(status=status, fired_at=el, fired_wall=now(), mode=mode, detail=text, count=st.get("count", 0) + 1, teams=had)
            to = " to " + ", ".join(self.team_name(t) for t in targets) if every and len(targets) < len(every) else ""
            self.log("ok" if ok else "error", f"{inj_id} {inj['title']} ({mode}){to}: {text}")
            self.reports.event("inject", inj["title"] + ("" if ok else " (not everything was sent)"), [self.team_name(t) for t in targets] if to else [])
            self.save_state()
        return ok, text

    def _placeholders(self, ex, el, team=""):
        m, s = divmod(int(el), 60)
        h, m = divmod(m, 60)
        return {"domain": self.domain(team), "exercise": ex.get("title", ""),
                "clock": f"T+{h:02d}:{m:02d}:{s:02d}", "date": time.strftime("%d %B %Y"),
                "time": time.strftime("%H:%M")}

    def _send_inject_email(self, ex, inj, participants, el, team=""):
        people, extra = self._resolve(inj["to_roles"], inj["to"], participants, team)
        to = [formataddr((p.get("name", ""), p["email"])) for p in people] + extra
        if not to:
            return False, "Email: no recipients match " + ", ".join(inj["to_roles"])
        name, addr = self.persona(ex, inj["from"], team)
        ph, sites = self._placeholders(ex, el, team), self.web_sites() if team else []
        fill = lambda text: self.for_team(safe_fill(text, ph), team, sites)
        attachments = []
        for rel in inj["attachments"]:
            p = self.ex_file(ex, rel)
            if not p:
                return False, f"Email: attachment missing {rel}"
            attachments.append(p)
        want = [r for r in inj["to_roles"] if r.strip().lower() != "all"]
        have = {p.get("role", "").strip().lower() for p in people}
        instead = f", to everyone because nobody has the role {' or '.join(want)}" if people and want and not have & {r.strip().lower() for r in want} else ""
        sent = self.send_mail(name, addr, to, fill(inj["subject"]), fill(inj["body"]), fill(inj["body_html"]), attachments, inj["priority"])
        self.firsts.sent(sent, inj["id"], inj["title"], team)
        return True, f"Email to {len(to)} recipient(s)" + instead + (f" + {len(attachments)} attachment(s)" if attachments else "")

    def send_mail(self, from_name, from_addr, to, subject, body, body_html="", attachments=(), priority="normal") -> str:
        """Returns the message's id, which a reply to it will name."""
        msg = EmailMessage()
        msg["From"] = formataddr((from_name, from_addr))
        msg["To"] = ", ".join(to)
        msg["Subject"] = subject or "(no subject)"
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=self.cfg["mail_domain"])
        if priority == "high":
            msg["X-Priority"] = "1"
            msg["Importance"] = "High"
        msg.set_content(body or "")
        if body_html:
            msg.add_alternative(body_html, subtype="html")
        for p in attachments:
            ctype, _ = mimetypes.guess_type(p.name)
            maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
        if self.dry:
            out = self.local_path(self.cfg["outbox_dir"])
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(subject)[:40]}-{secrets.token_hex(2)}.eml").write_bytes(bytes(msg))
            return msg["Message-ID"]
        with smtplib.SMTP(self.cfg["smtp_host"], int(self.cfg["smtp_port"]), timeout=20) as s:
            s.send_message(msg)
        return msg["Message-ID"]

    def share_dir(self, role: str, team: str = "") -> Path:
        role = re.sub(r"[/\\\x00]", "_", role).lstrip(".") or "_"  # exercises can come from other people: stay in the share
        try:
            p = self.cfg["team_share_path_template" if team else "share_path_template"].format(
                shares_root=self.cfg["shares_root"], role=role, role_slug=slug(role), team=team)
        except (KeyError, IndexError, ValueError):
            p = f"{self.cfg['shares_root']}/teams/{team}/injects/{role}" if team else f"{self.cfg['shares_root']}/{role}"
        return self.sys_path(p)

    def _drop_files(self, ex, inj, participants, team=""):
        roles = inj["drop_roles"] or inj["to_roles"]
        if any(r.strip().lower() == "all" for r in roles):
            roles = ex["roles"] or sorted({p.get("role", "") for p in participants if p.get("role")})
        if not roles:
            return False, "Files: no target roles"
        copied, errs = 0, []
        for item in inj["drop"]:
            src = self.ex_file(ex, item["file"])
            if not src:
                errs.append(f"missing {item['file']}")
                continue
            for role in roles:
                ddir = self.share_dir(role, team)
                ddir.mkdir(parents=True, exist_ok=True)
                dest = ddir / (Path(str(item.get("as") or "")).name or src.name)
                shutil.copy2(src, dest)
                os.chmod(dest, 0o664)
                owner = self.cfg.get("share_owner", "")
                if owner and not self.dry:
                    u, _, g = owner.partition(":")
                    try:
                        shutil.chown(dest, user=u or None, group=g or None)
                    except (LookupError, PermissionError) as e:
                        errs.append(f"chown {dest.name}: {e}")
                copied += 1
                with self.lock:
                    self.state["dropped_files"].append(str(dest))
        msg = f"Files: {copied} copied into {len(roles)} share(s)"
        return (not errs), msg + (f" (problems: {'; '.join(errs)})" if errs else "")

    # ---- websites (incident simulation)
    DEFAULT_WEB_PAGE = {"deface": "defacement.html", "outage": "outage.html"}

    DOCROOT_SUBDIRS = ("httpdocs", "public_html", "public", "htdocs", "www")

    def _manual_sites(self) -> list:
        out = []
        for line in self.cfg.get("websites", []):
            parts = [x.strip() for x in str(line).split("|")]
            if not parts or not parts[0]:
                continue
            out.append({"label": parts[0], "url": parts[1] if len(parts) > 1 else "",
                        "root": parts[2] if len(parts) > 2 else "", "conf": parts[3] if len(parts) > 3 else "",
                        "source": "manual"})
        return out

    @staticmethod
    def _norm_path(p: str) -> str:
        return str(p).strip().strip('"').rstrip("/")

    def _nginx_conf_dirs(self):
        """(physical, logical) dir pairs to scan - the configured one plus its sibling enabled/available."""
        sa = str(self.cfg.get("nginx_sites_available", "")).strip()
        if not sa:
            return []
        pairs, seen = [], set()
        parent = sa.rsplit("/", 1)[0] if "/" in sa else ""
        candidates = [sa] + [f"{parent}/{sib}" if parent else sib for sib in ("sites-available", "sites-enabled")]
        for logical in candidates:
            phys = self.sys_path(logical)
            key = str(phys)
            if key in seen:
                continue
            try:
                if phys.is_dir():
                    seen.add(key)
                    pairs.append((phys, logical))
            except OSError:
                pass
        return pairs

    def _nginx_conf_index(self):
        """Index vhost configs by host (filename / server_name) and by root directive."""
        by_host, by_root, seen_real = {}, {}, set()
        for phys, logical in self._nginx_conf_dirs():
            try:
                files = sorted(f for f in phys.iterdir() if f.is_file())  # follows symlinks in sites-enabled
            except OSError:
                continue
            for f in files:
                try:
                    real = str(f.resolve())
                except OSError:
                    real = str(f)
                if real in seen_real:
                    continue
                seen_real.add(real)
                cpath = f"{logical.rstrip('/')}/{f.name}"
                name = f.name.lower()
                by_host.setdefault(name, cpath)
                by_host.setdefault(name[:-5] if name.endswith(".conf") else name, cpath)
                try:
                    txt = f.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    txt = ""
                for m in re.finditer(r"(?i)\bserver_name\s+([^;{]+);", txt):
                    for tok in m.group(1).split():
                        if tok not in ("_",):
                            by_host.setdefault(tok.strip().lower(), cpath)
                for m in re.finditer(r"(?i)\broot\s+([^;{]+);", txt):
                    by_root.setdefault(self._norm_path(m.group(1)), cpath)
        return by_host, by_root

    def _match_conf(self, by_host, by_root, host, root_cfg, docroot):
        c = by_host.get(host.lower())
        if c:
            return c
        for key in (self._norm_path(docroot), self._norm_path(f"{root_cfg.rstrip('/')}/{host}")):
            if key in by_root:
                return by_root[key]
        return ""

    def _logical_docroot(self, root_cfg: str, host: str) -> str:
        base = f"{root_cfg.rstrip('/')}/{host}"
        sub = str(self.cfg.get("vhosts_docroot_subdir", "")).strip()
        if sub:
            return f"{base}/{sub}"
        phys = self.sys_path(base)
        for s in self.DOCROOT_SUBDIRS:
            try:
                if (phys / s).is_dir():
                    return f"{base}/{s}"
            except OSError:
                pass
        return base

    def discover_vhosts(self) -> list:
        rep = {"root": "", "scanned": "", "exists": False, "seen": 0, "kept": 0,
               "skipped": [], "error": "", "nginx_dirs": [], "nginx_hosts": 0}
        self._disc_report = rep
        root_cfg = str(self.cfg.get("vhosts_root", "")).strip()
        rep["root"] = root_cfg
        if not root_cfg:
            rep["error"] = "discovery is off (no folder set)"
            return []
        base = self.sys_path(root_cfg)
        rep["scanned"] = str(base)
        try:
            entries = list(base.iterdir())
        except FileNotFoundError:
            rep["error"] = "folder not found"
            return []
        except OSError as e:
            rep["error"] = f"can't read folder: {type(e).__name__}: {e}"
            return []
        rep["exists"] = True
        names = []
        for d in entries:  # one unreadable entry must not abort the whole scan
            try:
                if d.is_dir() and not d.name.startswith("."):
                    names.append(d.name)
            except OSError:
                continue
        names.sort()
        rep["seen"] = len(names)
        try:
            pat = re.compile(str(self.cfg.get("vhosts_match", "")).strip() or DEFAULT_VHOST_MATCH, re.I)
        except re.error:
            pat = re.compile(DEFAULT_VHOST_MATCH, re.I)
        ignore = {str(x).strip().lower() for x in self.cfg.get("vhosts_ignore", []) if str(x).strip()}
        kept = []
        for h in names:
            if h.lower() in ignore:
                rep["skipped"].append(f"{h} (ignored)")
            elif not pat.search(h):
                rep["skipped"].append(f"{h} (no dot / no pattern match)")
            else:
                kept.append(h)
        rep["kept"] = len(kept)
        by_host, by_root = self._nginx_conf_index()
        rep["nginx_dirs"] = [l for _, l in self._nginx_conf_dirs()]
        rep["nginx_hosts"] = len(by_host)
        out = []
        for h in kept:
            docroot = self._logical_docroot(root_cfg, h)
            out.append(dict(self._site_about(self.sys_path(docroot)), label=h, url=f"http://{h}", root=docroot,
                            conf=self._match_conf(by_host, by_root, h, root_cfg, docroot), source="discovered"))
        return out

    @staticmethod
    def _site_about(root: Path) -> dict:
        """What ripple-wp-content says about a site: whose it is, and the email addresses on its pages."""
        try:
            d = json.loads((root / ".ripple-site.json").read_text(encoding="utf-8"))
            return {"title": str(d.get("title", "")), "about": str(d.get("about", "")), "kind": str(d.get("kind", "")),
                    "team": str(d.get("team", "")), "emails": [str(e).lower() for e in d.get("emails", [])]}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def _protected(self, site: dict):
        pats = [self.cfg.get("nginx_panel_vhost", "")] + list(self.cfg.get("websites_protected", []))
        host = (urlparse(site.get("url", "")).hostname or site.get("label", "")).lower()
        confname = Path(site.get("conf", "")).name.lower()
        sid = site.get("id", "")
        for p in pats:
            p = str(p).strip().lower()
            if not p:
                continue
            if p in (host, sid) or (confname and (p == confname or fnmatch.fnmatch(confname, p))) or fnmatch.fnmatch(host, p):
                return p
        return None

    def web_sites(self) -> list:
        """Discovered vhosts merged with manual 'websites' lines (manual overrides discovered)."""
        merged, order = {}, []
        for s in self.discover_vhosts() + self._manual_sites():
            sid = slug(s["label"]).lower()
            if sid in merged:
                for k in ("url", "root", "conf"):
                    if s.get(k):
                        merged[sid][k] = s[k]
                merged[sid]["source"] = "manual+discovered"
            else:
                merged[sid] = dict(s, id=sid)
                order.append(sid)
        out = [merged[i] for i in order]
        for s in out:
            pr = self._protected(s)
            s["team"] = s.get("team", "")
            s["protected"], s["protect_reason"] = bool(pr), (pr or "")
            s["host"] = (urlparse(s.get("url", "")).hostname or s["label"]).lower()
            link = self._site_link(s)
            s["switchable"] = bool(link) and not pr
            s["on"] = not link or link.exists()
        return out

    def catalogue(self) -> list:
        """The websites that come with RIPPLE. Each is only on the server while the exercise uses it."""
        path, looks = self.cfg.get("sites_list_file", ""), Path(self.cfg.get("site_looks_dir") or "-") / "content"
        try:
            text = Path(path).read_text(encoding="utf-8") if path else ""
        except OSError:
            text = ""
        if self._catalogue[0] != (text, looks):
            out = []
            for line in text.splitlines():
                host, title, folder = ([x.strip() for x in line.split("|")] + ["", ""])[:3]
                about = looks / (folder or host.split(".")[0]) / "site.json"
                if not host or host.startswith("#") or not about.is_file():
                    continue
                d = json.loads(about.read_text(encoding="utf-8"))
                out.append({"id": slug(host).lower(), "host": host, "label": host, "title": str(d.get("title") or title), "about": str(d.get("about", "")),
                            "kind": str(d.get("kind", "")), "emails": [d["email"]] if d.get("email") else [], "team": "", "protected": False, "switchable": False, "on": False})
            self._catalogue = ((text, looks), out)
        return [dict(s) for s in self._catalogue[1]]

    def known_sites(self, sites: list = None) -> list:
        """The websites on this server, and those an exercise could have made."""
        sites = self.web_sites() if sites is None else sites
        here = {s["host"] for s in sites}
        return sites + [s for s in self.catalogue() if s["host"] not in here]

    # ---- turning sites on and off: nginx serves the ones linked from sites-enabled
    def _site_link(self, site: dict):
        """The site's place in sites-enabled, or None if this panel can't switch it."""
        sa, conf = str(self.cfg.get("nginx_sites_available", "")).strip().rstrip("/"), Path(site.get("conf", "")).name
        if not sa or not conf or not self.sys_path(f"{sa}/{conf}").is_file():
            return None
        link = self.sys_path(str(Path(sa).parent / "sites-enabled")) / conf
        return link if link.is_symlink() or not link.exists() else None  # a real file there isn't ours to remove

    def switch_sites(self, want: dict, mode: str = "manual"):
        """want: {site id: on or off}. Changes them together, with one nginx reload, or not at all."""
        with self.lock:
            done, sites = [], {s["id"]: s for s in self.web_sites()}
            for sid, on in want.items():
                site = sites.get(sid)
                if not site:
                    return False, f"Site '{sid}' is not on this server"
                if site["on"] == bool(on):
                    continue
                if not site["switchable"]:
                    return False, f"{site['label']} can't be turned on or off from here"
                done.append((site, self._site_link(site), bool(on)))
            before = self.state["site_switched"]
            if mode in ("manual", "exercise", "reset"):  # what is chosen now is what a reset goes back to
                for sid in want:
                    before.pop(sid, None)
            if not done:
                return True, "Nothing to change"

            def put(link, on):
                link.unlink(missing_ok=True)
                if on:
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.symlink_to(self.sys_path(self.cfg["nginx_sites_available"]).resolve() / link.name)

            try:
                for _, link, on in done:
                    put(link, on)
                ok, msg = self._nginx_test_reload()
            except OSError as e:
                ok, msg = False, f"{type(e).__name__}: {e}"
            if not ok:
                for _, link, on in done:
                    put(link, not on)
                self._nginx_test_reload()
                self.log("error", f"Websites not switched: {msg}")
                self.save_state()
                return False, f"The websites couldn't be switched, so nothing changed. ({msg})"
            if mode not in ("manual", "exercise", "reset"):
                for site, _, on in done:
                    before.setdefault(site["id"], site["on"])
            names = {v: ", ".join(s["host"] for s, _, on in done if on is v) for v in (True, False)}
            text = "; ".join(f"turned {'on' if v else 'off'} {n}" for v, n in names.items() if n)
            self.log("ok", f"Websites ({mode}): {text}")
            self.save_state()
        return True, text[:1].upper() + text[1:]

    def exercise_sites(self, ex: dict, sites: list = None) -> list:
        """Host names of the sites an exercise needs from the start: the ones it lists, and any its injects change.
        A site that an inject turns on isn't needed until then."""
        hosts = {s["id"]: s["host"] for s in self.known_sites(sites)}
        uses = [(hosts.get(w["site"], w["site"].lower()), w["action"]) for i in ex["injects"] for w in i["web"] if w["site"]]
        later = {h for h, action in uses if action == "on"}
        return list(dict.fromkeys(ex["sites"] + [h for h, _ in uses if h not in later]))

    def needed_hosts(self, ex: dict, sites: list = None) -> list:
        """The addresses that should be on. With teams, each has its own, and the original is off so nobody opens it by mistake."""
        sites, need = self.web_sites() if sites is None else sites, self.exercise_sites(ex, sites)
        if not self.state["teams"]:
            return need
        copied = {s["host"] for s in self.known_sites(sites) if not s["team"] and s.get("kind")}
        return [h for host in need for h in ([f"{t['id']}.{host}" for t in self.state["teams"]] if host in copied else [host])]

    def match_sites(self, ex: dict):
        """Turns on the sites an exercise needs, and turns off the other organisations' sites that came with RIPPLE.
        The social sites, and any site made on this server, are never turned off."""
        sites = self.web_sites()
        need = self.needed_hosts(ex, sites)
        if not need:
            return True, "This exercise doesn't say which websites it needs"
        missing = [h for h in need if h not in {s["host"] for s in sites}]
        if missing:
            self.log("info", f"Websites this exercise uses that aren't on this server: {', '.join(missing)}")
        shared = set(self.exercise_sites(ex, sites)) if self.state["teams"] else set()
        want = {s["id"]: s["host"] in need for s in sites
                if s["switchable"] and (s["host"] in need or s["host"] in shared or (s["team"] and s.get("kind"))
                                        or s.get("kind") in ("organisation", "supplier", "criminal"))}
        return self.switch_sites(want, "exercise")

    def web_site(self, sid: str):
        return next((s for s in self.web_sites() if s["id"] == sid), None)

    @staticmethod
    def _html_title(path: Path) -> str:
        try:
            m = re.search(r"<title[^>]*>(.*?)</title>", path.read_text(encoding="utf-8", errors="ignore")[:4000], re.I | re.S)
            return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
        except Exception:
            return ""

    def web_pages(self) -> list:
        d = self.local_path(self.cfg["web_pages_dir"])
        d.mkdir(parents=True, exist_ok=True)
        return [{"id": f.name, "title": self._html_title(f) or f.stem} for f in sorted(d.glob("*.html"))]

    def web_page_path(self, name: str):
        if not name:
            return None
        d = self.local_path(self.cfg["web_pages_dir"]).resolve()
        p = (d / name).resolve()
        return p if (d == p.parent and p.is_file()) else None

    def _site_root(self, site: dict) -> Path:
        raw = str(site.get("root", "")).strip()
        if not raw:
            raise ValueError(f"{site['label']}: no document root configured")
        p = self.sys_path(raw)
        if self.dry:
            p.mkdir(parents=True, exist_ok=True)
        rp = p.resolve()
        if len(rp.parts) < 3:
            raise ValueError(f"web root {rp} is too close to the filesystem root")
        if not rp.is_dir():
            raise ValueError(f"{site['label']}: document root not found ({rp})")
        return rp

    def set_site(self, sid: str, action: str, page: str = None, page_path: Path = None, mode: str = "manual"):
        site = self.web_site(sid)
        if not site and action in ("on", "off"):  # WordPress was left out: the rest of the inject still works
            return True, f"{sid} isn't on this server, so there was nothing to turn {action}"
        if not site:
            return False, f"Site '{sid}' is not configured (Settings - Websites)"
        if action not in WEB_ACTIONS:
            return False, f"Unknown website action '{action}'"
        if action != "restore":
            pr = self._protected(site)
            if pr:
                return False, f"{site['label']}: protected site (matches '{pr}') - excluded from inject impact"
        if action in ("on", "off"):
            good, msg = self.switch_sites({sid: action == "on"}, "inject")
            return good, f"{site['label']}: {msg}"
        if action != "restore" and not site["on"]:  # nobody would see it
            good, msg = self.switch_sites({sid: True}, "inject")
            if not good:
                return False, msg
        try:
            if action == "restore":
                good, msg, new = self._restore_site(site)
            elif action == "nginx503":
                good, msg, new = self._nginx_503(site)
            else:
                good, msg, new = self._apply_page(site, action, page, page_path)
        except Exception as e:
            return False, f"{site['label']}: {type(e).__name__}: {e}"
        if not good:
            return False, f"{site['label']}: {msg}"
        with self.lock:
            self.state["site_state"][sid] = new
            self.log("ok", f"Website {site['label']}: {action} ({mode}) - {msg}")
            self.save_state()
        return True, f"{site['label']}: {msg}"

    def _apply_page(self, site, action, page, page_path):
        root = self._site_root(site)
        idx = root / self.cfg.get("web_index_name", "index.html")
        bkdir = root / ".ripple-web-backup"
        bk = bkdir / idx.name
        with self.lock:
            prev = dict(self.state["site_state"].get(site["id"], {}))
        if page_path is None:
            page_path = self.web_page_path(page) or self.web_page_path(self.DEFAULT_WEB_PAGE.get(action, ""))
        if page_path is None:
            return False, f"scenario page not found: {page or self.DEFAULT_WEB_PAGE.get(action, '(none)')}", None
        if not prev.get("page_on"):
            created = not idx.exists()
            if idx.exists():
                bkdir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(idx, bk)
        else:
            created = prev.get("created_index", False)
        shutil.copy2(page_path, idx)
        os.chmod(idx, 0o644)
        warn = ""
        owner = self.cfg.get("web_owner", "")
        if owner and not self.dry:
            u, _, g = owner.partition(":")
            try:
                shutil.chown(idx, user=u or None, group=g or None)
            except (LookupError, PermissionError) as e:
                warn = f" (chown failed: {e})"
        status = {"deface": "defaced", "outage": "outage"}.get(action, action)
        new = dict(prev, status=status, page=(page or page_path.name), created_index=created,
                   page_on=True, since=now())
        return True, f"{action} page live{warn}", new

    def _restore_site(self, site):
        msgs, ok = [], True
        gok, gmsg = self._nginx_restore(site)
        ok &= gok
        if gmsg:
            msgs.append(gmsg)
        try:
            root = self._site_root(site)
            idx = root / self.cfg.get("web_index_name", "index.html")
            bkdir = root / ".ripple-web-backup"
            bk = bkdir / idx.name
            with self.lock:
                prev = dict(self.state["site_state"].get(site["id"], {}))
            if bk.exists():
                if idx.exists():
                    idx.unlink()
                shutil.move(str(bk), str(idx))
                msgs.append("original page restored")
            elif idx.exists() and (prev.get("created_index") or prev.get("page_on")):
                idx.unlink()
                msgs.append("exercise page removed")
            try:
                if bkdir.is_dir() and not any(bkdir.iterdir()):
                    bkdir.rmdir()
            except OSError:
                pass
        except ValueError:
            pass  # no document root configured - nothing on the page layer to undo
        if not msgs:
            msgs.append("already normal, nothing to restore")
        return ok, "; ".join(msgs), {"status": "normal"}

    # ---- nginx server-level faults
    def _nginx_test_reload(self):
        ok, msg = self.run(self.cfg.get("nginx_test_cmd", "nginx -t"))
        if not ok:
            return False, f"config test failed: {msg}"
        return self.run(self.cfg.get("nginx_reload_cmd", "nginx -s reload"))

    @staticmethod
    def _parse_vhost(text, site):
        sn = re.search(r"\bserver_name\s+([^;]+);", text or "")
        ln = re.search(r"\blisten\s+([^;]+);", text or "")
        server_name = (sn.group(1).strip() if sn else "") or (urlparse(site.get("url", "")).hostname or site["id"])
        listen_raw = ln.group(1).strip() if ln else "80"
        # keep only the address/port token, and never try to reproduce TLS in the simulated block
        listen = listen_raw.split()[0] if listen_raw else "80"
        if "ssl" in listen_raw or listen in ("443",):
            listen = "80"
        return server_name, listen

    def _nginx_503(self, site):
        conf = str(site.get("conf", "")).strip()
        if not conf:
            return False, "no nginx config path set (Settings - Websites, 4th field: Label | url | root | conf)", None
        guard = self.cfg.get("nginx_panel_vhost", "").strip().lower()
        host = (urlparse(site.get("url", "")).hostname or "").lower()
        if guard and (guard == host or guard in Path(conf).name.lower()):
            return False, f"refusing to fault the panel's own vhost ({guard}); reach the panel at its direct port instead", None
        cpath = self.sys_path(conf)
        if self.dry:
            cpath.parent.mkdir(parents=True, exist_ok=True)
            if not cpath.exists():
                cpath.write_text(f"server {{\n    listen 80;\n    server_name {host or site['id']};\n    root {site.get('root','/var/www/'+site['id'])};\n}}\n", encoding="utf-8")
        # act on the real file, not an enabled/ symlink, so our *.ripple-orig backup
        # doesn't land in sites-enabled/ where nginx would include it as a duplicate block
        if cpath.is_symlink():
            cpath = cpath.resolve()
        if not cpath.is_file():
            return False, f"nginx config not found: {cpath}", None
        orig = cpath.with_name(cpath.name + ".ripple-orig")
        original = cpath.read_text(encoding="utf-8", errors="ignore")
        if not orig.exists():
            orig.write_text(original, encoding="utf-8")
        server_name, listen = self._parse_vhost(original, site)
        docroot, page_ref = "", ""
        try:
            root = self._site_root(site)
            src = self.web_page_path("outage.html")
            if src:
                shutil.copy2(src, root / "ripple_503.html")
                docroot, page_ref = str(root), "/ripple_503.html"
        except Exception:
            pass
        cpath.write_text(self._nginx_503_block(server_name, listen, docroot, page_ref), encoding="utf-8")
        ok, msg = self._nginx_test_reload()
        if not ok:
            shutil.move(str(orig), str(cpath))  # never leave a failing config in place
            self._nginx_test_reload()
            return False, f"{msg} - rolled back, site unchanged", None
        with self.lock:
            prev = dict(self.state["site_state"].get(site["id"], {}))
        new = dict(prev, status="nginx503", nginx_on=True, since=now())
        return True, "nginx returning 503 (real status code)", new

    @staticmethod
    def _nginx_503_block(server_name, listen, docroot, page_ref):
        body = f"# RIPPLE TTX - SIMULATED OUTAGE. Original saved alongside as *.ripple-orig; restore from the panel.\nserver {{\n    listen {listen};\n    server_name {server_name};\n"
        if docroot and page_ref:
            body += f"    root {docroot};\n    error_page 503 {page_ref};\n    location = {page_ref} {{ internal; }}\n"
        body += "    location / { return 503; }\n}\n"
        return body

    def _nginx_restore(self, site):
        conf = str(site.get("conf", "")).strip()
        if not conf:
            return True, ""
        cpath = self.sys_path(conf)
        if cpath.is_symlink():
            cpath = cpath.resolve()
        orig = cpath.with_name(cpath.name + ".ripple-orig")
        if not orig.exists():
            return True, ""  # nginx layer was never touched
        shutil.move(str(orig), str(cpath))
        ok, msg = self._nginx_test_reload()
        try:
            self._site_root(site).joinpath("ripple_503.html").unlink()
        except Exception:
            pass
        return ok, "nginx config restored" if ok else f"nginx restore reload issue: {msg}"

    def _apply_web(self, ex, inj, mode, teams=("",)):
        results, ok_all, here = [], True, {s["id"] for s in self.web_sites()}
        for w in inj["web"]:
            pp = self.ex_file(ex, w["page"]) if (w["action"] != "restore" and w["page"]) else None
            if w["action"] != "restore" and w["page"] and pp is None:
                results.append(f"{w['site']}: page missing '{w['page']}'")
                ok_all = False
                continue
            # Each team's own copy, or the one site they share
            for sid in dict.fromkeys(f"{t}.{w['site']}" if t and f"{t}.{w['site']}" in here else w["site"] for t in teams):
                good, msg = self.set_site(sid, w["action"], page=w["page"] or None, page_path=pp, mode=mode)
                ok_all &= good
                results.append(msg)
        return ok_all, "Web: " + " | ".join(results)

    # ---- social media and news, which every team shares
    def _publish(self, social: list, news: list, values: dict):
        """Puts posts and stories on the public sites. Returns whether it worked, and what happened."""
        fill = lambda d: {k: safe_fill(v, values) if isinstance(v, str) else v for k, v in d.items()}
        what = {"social": [fill(p) for p in social], "news": [fill(p) for p in news]}
        self.firsts.posted([p["text"] for p in what["social"]])
        done = " and ".join(f"{len(v)} {word if len(v) == 1 else words}" for v, word, words in ((social, "post", "posts"), (news, "news story", "news stories")) if v)
        if self.dry:
            out = self.local_path(self.cfg["outbox_dir"])
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{time.strftime('%Y%m%d-%H%M%S')}-public-{secrets.token_hex(2)}.json").write_text(json.dumps(what, indent=1, ensure_ascii=False), encoding="utf-8")
            return True, f"[dry-run] {done}"
        if not self.cfg.get("social_command"):
            return True, f"Not posted, because this server has no social media or news sites ({done}). Read it out instead."
        try:
            r = subprocess.run(shlex.split(self.cfg["social_command"]) + ["publish"], input=json.dumps(what), capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return False, f"Social media and news: {type(e).__name__}"
        said = [x for x in (r.stderr.strip()[-300:], r.stdout.strip()[-300:]) if x]
        return r.returncode == 0, f"Posted {done}" + (f" ({'; '.join(said)})" if said else "") if r.returncode == 0 else f"Social media and news: {'; '.join(said)}"

    def refresh_public(self) -> None:
        """What was on the social and news sites from the start still looks recent, however long ago the server was installed."""
        ok, msg = self.run(self.cfg["social_command"] + " refresh")
        if not ok:
            self.log("error", f"The default posts and news stories may look old: {msg}")
            self.save_state()

    def adhoc_public(self, data: dict):
        """A post or a news story that isn't in the exercise."""
        d = exercise_builder.clean_inject({k: data.get(k) for k in ("social", "news")}, 0)
        problem = exercise_builder.public_problem(d)
        if problem:
            return False, problem
        if not (d.get("social") or d.get("news")):
            return False, "Write something first"
        el = self.elapsed()
        self.state["used"] = True
        ok, msg = self._publish(d.get("social", []), d.get("news", []), self._placeholders(self.active() or {}, el))
        with self.lock:
            for p in d.get("social", []) if ok else []:
                self.state["adhoc"].append({"t": now(), "el": el, "subject": p["text"][:80], "to": SOCIAL_SITES[p["site"]], "from": p["name"], "kind": "social"})
            for p in d.get("news", []) if ok else []:
                self.state["adhoc"].append({"t": now(), "el": el, "subject": p["title"], "to": "the news site", "from": p.get("byline", ""), "kind": "news"})
            self.log("ok" if ok else "error", f"Ad-hoc {'post' if d.get('social') else 'news story'}: {msg}")
            for p in d.get("social", []) if ok else []:
                self.reports.event("adhoc", f"Extra post on {SOCIAL_SITES[p['site']]} by {p['name']}: {p['text']}")
            for p in d.get("news", []) if ok else []:
                self.reports.event("adhoc", f"Extra news story: {p['title']}")
            self.save_state()
        return ok, msg

    def adhoc(self, data: dict):
        ex = self.active() or {}
        with self.lock:
            participants = [dict(p) for p in self.state["participants"]]
            el = self.elapsed()
        roles = data.get("to_roles") or []
        emails = [e.strip() for e in re.split(r"[,;\s]+", data.get("to_emails", "")) if e.strip()]
        teams = self._pick_teams(data.get("teams"))
        sites, sent, problems = self.web_sites() if teams != [""] else [], 0, []
        # One message for each team, so they don't see each other's addresses. Typed addresses get their own.
        batches = [(t, [formataddr((p.get("name", ""), p["email"])) for p in self._resolve(roles, [], participants, t)[0]]) for t in teams]
        extra = self._resolve([], emails, participants)[1]
        if teams == [""]:
            batches = [("", batches[0][1] + extra)]
        elif extra:
            batches.append(("", extra))
        batches = [(t, to) for t, to in batches if to]
        if not batches:
            return False, "No recipients selected"
        self.state["used"] = True
        key = "extra-" + secrets.token_hex(4)
        for team, to in batches:
            from_addr = (data.get("from_email") or "").strip().replace("{domain}", self.cfg["mail_domain"])
            if team and from_addr.endswith("@" + self.cfg["mail_domain"]):
                from_addr = from_addr.split("@")[0] + "@" + self.domain(team)
            if not EMAIL_RE.match(from_addr):
                return False, "Sender address is not valid"
            ph = self._placeholders(ex, el, team)
            fill = lambda text: self.for_team(safe_fill(text, ph), team, sites)
            subject = fill(data.get("subject", ""))
            try:
                message_id = self.send_mail(data.get("from_name", ""), from_addr, to, subject, fill(data.get("body", "")),
                                            priority="high" if data.get("high") else "normal")
                if team or teams == [""]:  # typed addresses can be anybody's
                    self.firsts.sent(message_id, key, subject, team)
                sent += len(to)
            except Exception as e:
                problems.append(f"{self.team_name(team)}: {e}" if team else str(e))
        if problems:
            self.log("error", f"Ad-hoc email failed: {'; '.join(problems)}")
            return False, f"Send failed: {'; '.join(problems)}"
        with self.lock:
            self.state["adhoc"].append({"t": now(), "el": el, "subject": subject, "to": sent, "from": from_addr})
            self.log("ok", f"Ad-hoc email '{subject}' to {sent} recipient(s)")
            self.reports.event("adhoc", f"Extra email from {data.get('from_name') or from_addr}: {subject}", [self.team_name(t) for t in teams if t] if len(teams) < len(self.state["teams"]) else [])
            self.save_state()
        return True, f"Sent to {sent} recipient(s)"

    def scheduler_loop(self) -> None:
        tick = 0
        while True:
            time.sleep(1)
            tick += 1
            if tick % 10 == 1:
                try:
                    self.refresh_services()
                    self.refresh_network()
                except Exception:
                    pass
            if tick % 10 == 3 and self.state["teams"]:
                threading.Thread(target=self.sort_mail, daemon=True).start()
            if tick % 10 == 6 and self.state["clock"]["status"] in ("running", "paused") and self.reports.current():
                threading.Thread(target=self.firsts.look, daemon=True).start()
            if tick % 30 == 5 and not self.logo["on_slides"] and self.cfg.get("slides_url"):
                threading.Thread(target=self.send_logo, daemon=True).start()  # never holds up an inject
            due = []
            with self.lock:
                if self.state["clock"]["status"] != "running" or not self.state.get("auto_fire"):
                    continue
                ex = self.active()
                if not ex:
                    continue
                el = self.elapsed()
                for inj in ex["injects"]:
                    if inj["at_min"] is None:
                        continue
                    st = self.inject_state(inj)
                    if st["status"] == "pending" and not st["hold"] and inj["at_min"] * 60 <= el:
                        self.state["injects"].setdefault(inj["id"], {})["status"] = "sending"
                        due.append(inj["id"])
            for inj_id in due:
                threading.Thread(target=self.fire, args=(inj_id, "auto", True), daemon=True).start()

    # ---- participants & accounts
    def role_mailboxes(self) -> list:
        """One mailbox for each role in the chosen exercise: comms@ripple.rpl, or comms@blue.ripple.rpl in a team."""
        ex = self.active()
        if not ex:
            return []
        roles, taken = {}, {a.split("@")[0].lower() for k in list(ex["personas"]) + [""] for a in [self.persona(ex, k)[1]] if a.endswith("@" + self.domain())}
        taken |= {self.cfg.get("white_cell_address", "").split("@")[0].lower(), "postmaster", "abuse"}
        for role in ex["roles"] + [r for i in ex["injects"] for r in i["to_roles"]]:
            key = role.strip().lower()
            if key and key != "all" and key not in NOT_TEAM_ROLES and key not in roles:
                name = next(n for n in [role_mailbox(role), "-".join(team_words(role)), *(f"{role_mailbox(role)}-{n}" for n in range(2, 99))] if n and n not in taken)
                taken.add(name)
                roles[key] = (role.strip(), name)
        return [{"role": role, "key": key, "name": name, "off": [t for t, off in self.state["roles_off"].items() if key in off]}
                for key, (role, name) in roles.items()]

    def set_role_mailboxes(self) -> bool:
        """Fills the participant list from the exercise's roles. Does nothing while the facilitator lists people."""
        with self.lock:
            if self.state["mailboxes"] != "roles":
                return False
            out, kept = [], self.state["role_passwords"]
            for t in [x["id"] for x in self.state["teams"]] or [""]:
                boxes = self.role_mailboxes()
                # Another exercise has other roles. If a team has none of them, it gets them all
                for b in [b for b in boxes if t not in b["off"]] or boxes:
                    email = f"{b['name']}@{self.domain(t)}"
                    out.append({"email": email, "name": b["role"], "role": b["role"], "team": t, "password": kept.setdefault(email, gen_password())})
            self.state["participants"] = out
            self.save_state()
            return True

    def change_mailboxes(self, d: dict):
        """{"mode": "roles" or "people"}, {"team", "role", "on"} or {"new_passwords": true}."""
        with self.lock:
            st = self.state
            if "mode" in d:
                if d["mode"] not in ("roles", "people"):
                    return False, "Choose roles or people", []
                if st["clock"]["status"] in ("running", "paused"):
                    return False, "End the exercise before changing this.", []
                if d["mode"] != st["mailboxes"]:
                    if d["mode"] == "roles":
                        st["named_people"] = st["participants"]
                    else:  # people who were listed before teams changed get today's addresses
                        ids = {t["id"] for t in st["teams"]}
                        st["participants"] = [p for p in st["named_people"] if p.get("team", "") in ids | {""}]
                        st["named_people"] = []
                    st["mailboxes"] = d["mode"]
                    self.log("info", "One mailbox for each role" if d["mode"] == "roles" else "A mailbox for each person")
            elif st["mailboxes"] != "roles":
                return False, "This server has a mailbox for each person, not for each role.", []
            elif d.get("new_passwords"):
                st["role_passwords"] = {}
                self.log("info", "New passwords made for the roles' mailboxes")
            else:
                team, key, boxes = str(d.get("team", "")), str(d.get("role", "")).strip().lower(), self.role_mailboxes()
                if team not in ([t["id"] for t in st["teams"]] or [""]) or key not in [b["key"] for b in boxes]:
                    return False, "Unknown team or role", []
                off = set(st["roles_off"].get(team, [])) - {key} | (set() if d.get("on") else {key})
                if all(b["key"] in off for b in boxes):
                    return False, "A team needs at least one mailbox.", []
                st["roles_off"][team] = sorted(off)
            self.set_role_mailboxes()
            self.save_state()
        report = self.sync_accounts()
        return True, "Mailboxes saved", report

    def _home_address(self, email: str, team: str, gone: list = ()) -> str:
        """Someone's address follows their team: sam@ripple.rpl is sam@blue.ripple.rpl in Blue. Other domains are left alone."""
        local, _, dom = email.partition("@")
        ours = {self.domain(t) for t in ["", *gone, *(t["id"] for t in self.state["teams"])]}
        return f"{local}@{self.domain(team)}" if not dom or dom in ours else email

    def normalise_participants(self, rows: list):
        ids = {k: t["id"] for t in self.state["teams"] for k in (t["name"].lower(), t["id"])}
        out, errors, seen = [], [], set()
        for n, r in enumerate(rows, 1):
            email = str(r.get("email", "")).strip().lower()
            name = str(r.get("name", "")).strip()
            if not email and name:
                email = re.sub(r"[^a-z0-9.]+", ".", name.lower()).strip(".")
            wanted = str(r.get("team", "")).strip()
            team = ids.get(wanted.lower(), "")
            if wanted and ids and not team:
                errors.append(f"Row {n}: there is no team called {wanted}")
                continue
            if email:
                email = self._home_address(email, team)
            if not EMAIL_RE.match(email):
                errors.append(f"Row {n}: '{email or '(blank)'}' is not a valid address")
                continue
            if email in seen:
                errors.append(f"Row {n}: duplicate {email}")
                continue
            password = str(r.get("password", "")).strip()
            if re.search(r"[|\x00-\x1f]", password + name):
                errors.append(f"Row {n}: names and passwords can't contain | or line breaks")
                continue
            seen.add(email)
            out.append({
                "email": email,
                "name": name or email.split("@")[0].replace(".", " ").title(),
                "role": str(r.get("role", "")).strip() or "Participant",
                "team": team,
                "password": password or gen_password(),
            })
        return out, errors

    def save_participants(self, rows: list):
        people, errors = self.normalise_participants(rows)
        if errors:
            return False, errors, []
        with self.lock:
            self.state["participants"], self.state["mailboxes"], self.state["named_people"] = people, "people", []
            self.log("info", f"Participant list saved ({len(people)} accounts)")
            self.save_state()
        report = self.sync_accounts()
        return all(r["ok"] for r in report), [], report

    def sync_accounts(self) -> list:
        with self.mail_jobs:  # one at a time, or two could mix up the mail server's files
            return self._sync_accounts()

    def _sync_accounts(self) -> list:
        report = []
        with self.lock:
            people = [dict(p) for p in self.state["participants"]]
            ex = self.active()
        head = "# Managed by RIPPLE Control Panel - edits here are overwritten on save\n"
        listed = self.cfg.get("accounts_list_file", "").strip()
        if listed:
            try:
                path = self.sys_path(listed)
                atomic_write(path, head + "".join(f"{p['email']}|{p['password']}|{p['name']}\n" for p in people), 0o600)
                report.append({"ok": True, "msg": f"Accounts: {len(people)} written to {path}"})
            except Exception as e:
                report.append({"ok": False, "msg": f"Accounts list: {e}"})
        else:
            self._write_mail_files(people, head, report)
        self._write_aliases(people, ex, head, report)
        for cmd in self.cfg.get("after_account_change", []):
            ok, msg = self.run(cmd)
            report.append({"ok": ok, "msg": msg})
        bad = [r for r in report if not r["ok"]]
        self.log("error" if bad else "ok", f"Accounts synced ({len(people)})" + (f" with {len(bad)} problem(s)" if bad else ""))
        with self.lock:
            self.save_state()
        return report

    def _write_mail_files(self, people, head, report):
        """Standalone servers: the panel writes the Dovecot and Postfix files itself."""
        try:
            lines = []
            for p in people:
                local, _, pdom = p["email"].partition("@")
                lines.append(safe_fill(self.cfg["dovecot_line_template"], {
                    "email": p["email"], "hash": ssha512(p["password"]), "local": local, "domain": pdom}))
            path = self.sys_path(self.cfg["dovecot_passwd_file"])
            atomic_write(path, head + "\n".join(lines) + "\n", 0o640)
            report.append({"ok": True, "msg": f"Dovecot users: {len(lines)} written to {path}"})
        except Exception as e:
            report.append({"ok": False, "msg": f"Dovecot users file: {e}"})
        try:
            lines = []
            for p in people:
                local, _, pdom = p["email"].partition("@")
                lines.append(safe_fill(self.cfg["postfix_vmailbox_template"], {
                    "email": p["email"], "local": local, "domain": pdom}))
            path = self.sys_path(self.cfg["postfix_vmailbox_file"])
            atomic_write(path, head + "\n".join(lines) + "\n", 0o644)
            report.append({"ok": True, "msg": f"Postfix vmailbox: {len(lines)} written to {path}"})
        except Exception as e:
            report.append({"ok": False, "msg": f"Postfix vmailbox: {e}"})

    def _write_aliases(self, people, ex, head, report):
        """Send replies to anyone the facilitator plays, inside or outside the mail domain, to the white cell mailbox."""
        wc = self.cfg.get("white_cell_address", "").strip()
        vfile = self.cfg.get("postfix_virtual_file", "").strip()
        if vfile:
            try:
                aliases, ids = [], [t["id"] for t in self.state["teams"]]
                if wc:  # the facilitator's own address works with a team in front too
                    aliases += [f"{wc.split('@')[0]}@{self.domain(t)} {wc}" for t in ids]
                if wc and ex:
                    have = {p["email"] for p in people}
                    senders = list(ex["personas"]) + [i["from"] for i in ex["injects"]]
                    # a sender that isn't a persona is an address, or blank for Exercise Control
                    for addr in {self.persona(ex, key, t)[1].strip().lower() for key in senders for t in ["", *ids]}:
                        if EMAIL_RE.match(addr) and addr not in have and addr != wc.lower():
                            aliases.append(f"{addr} {wc}")
                if wc:  # and to the addresses printed on the organisations' websites
                    have = {p["email"] for p in people}
                    aliases += [f"{a} {wc}" for s in self.web_sites() for a in s.get("emails", [])
                                if EMAIL_RE.match(a) and a not in have and a != wc.lower()]
                path = self.sys_path(vfile)
                atomic_write(path, head + "\n".join(sorted(set(aliases))) + "\n", 0o644)
                report.append({"ok": True, "msg": f"Persona aliases: {len(set(aliases))} routed to {wc or '(no white cell set)'}"})
            except Exception as e:
                report.append({"ok": False, "msg": f"Postfix virtual: {e}"})

    # ---- reset
    def reset_preview(self, team: str = "") -> list:
        if team:
            return self._team_reset_preview(team)
        n = len(self.state["participants"])
        cmds = self.cfg.get("mail_wipe_commands", [])
        extra = self.cfg.get("reset_extra_paths", [])
        rcmds = self.cfg.get("reset_commands", [])
        public = rcmds and all("ripple-social-reset" in c for c in rcmds)
        mode = self.cfg.get("reset_shares_mode", "contents")
        kept = self.cfg.get("site_content_command") and self.state.get("site_content_at")
        when = time.strftime("%d %B at %H:%M", time.localtime(kept)).lstrip("0") if kept else ""
        sites = self.web_sites()
        altered = sum(1 for s in sites if self.state["site_state"].get(s["id"], {}).get("status", "normal") != "normal"
                      or s["id"] in self.state["site_switched"])
        shares = (f"Delete everything inside each folder under {self.cfg['shares_root']} (folders kept)"
                  if mode == "contents" else
                  f"Delete the {len(self.state['dropped_files'])} file(s) the panel dropped this run")
        return [
            {"id": "run", "label": "Rewind the exercise run", "default": True,
             "detail": "Clock back to T+00:00, all injects back to pending, ad-hoc history cleared."
                       + (" The exercise's slides go back to the first one." if self.slides_follow() else "")},
            {"id": "mail", "label": "Empty participant mailboxes", "default": True, "disabled": n == 0,
             "detail": f"{n} mailbox(es)" + (f" via: {'; '.join(cmds)}" if cmds else " (no wipe command set)")
                       + (" - dry-run also clears the outbox folder" if self.dry else "")},
            {"id": "shares", "label": "Clear file shares", "default": True, "detail": shares},
            {"id": "web", "label": "Restore defaced / offline websites", "default": altered > 0, "disabled": not sites,
             "detail": (f"{altered} of {len(sites)} site(s) currently altered — put them back to normal"
                        if sites else "No websites configured (Settings - Websites)")},
            {"id": "content", "label": "Undo everything changed on the websites", "default": bool(kept), "disabled": not kept,
             "detail": (f"Puts each website's news, pages, pictures, settings and accounts back as they were when the exercise started, {when}. "
                        "Anything written or added since then is deleted." if kept else
                        "Nothing to undo: no exercise has started since the last reset" if self.cfg.get("site_content_command") else
                        "Not available on this server")},
            *([{"id": "ctf", "label": "Clear the CTF scores", "default": True,
                "detail": "Every team starts again from zero. Challenges, and the accounts and teams people made, are kept."}]
              if self.cfg.get("ctf_reset_command") else []),
            {"id": "paths", "label": "Clear extra state paths", "default": bool(extra), "disabled": not extra,
             "detail": ", ".join(extra) if extra else "None configured (Settings - Reset)"},
            {"id": "commands", "default": True,
             "label": "Put social media and the news back to their starting posts and stories",
             "detail": "Everything posted, commented or published since is deleted, along with any accounts people made. That includes stories you wrote "
                       "on the news site yourself: to keep one, add it to an exercise first."} if public else
            {"id": "commands", "label": "Run reset commands", "default": bool(rcmds), "disabled": not rcmds,
             "detail": "; ".join(rcmds) if rcmds else "None configured (Settings - Reset)"},
            {"id": "log", "label": "Clear the event log", "default": False, "detail": "Start the next run with an empty log."},
        ]

    def _wipe_contents(self, path: Path) -> int:
        rp = path.resolve()
        if len(rp.parts) < 3 or rp == Path.home().resolve():
            raise ValueError(f"refusing to wipe {rp} (too close to the filesystem root)")
        if not rp.exists():
            return 0
        if rp.is_file():
            rp.unlink()
            return 1
        n = 0
        for child in rp.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
            n += 1
        return n

    def _team_reset_preview(self, team: str) -> list:
        name, n = self.team_name(team), sum(p.get("team") == team for p in self.state["participants"])
        kept, cmds = self.cfg.get("site_content_command") and self.state.get("site_content_at"), self.cfg.get("team_reset_commands", [])
        altered = sum(s["team"] == team and (self.state["site_state"].get(s["id"], {}).get("status", "normal") != "normal"
                      or s["id"] in self.state["site_switched"]) for s in self.web_sites())
        return [
            {"id": "mail", "label": f"Empty {name}'s mailboxes", "default": True, "detail": f"{n} mailbox(es), and {name}'s folder in the facilitator's mailbox."},
            {"id": "shares", "label": f"Clear {name}'s files", "default": True, "detail": "Everything in the team's two shared folders."},
            {"id": "web", "label": f"Restore {name}'s defaced or offline websites", "default": altered > 0, "disabled": not altered,
             "detail": f"{altered} site(s) currently altered."},
            {"id": "content", "label": f"Undo everything {name} changed on its websites", "default": bool(kept), "disabled": not kept,
             "detail": "Pages, news, settings and accounts go back to how they were when the exercise started." if kept
                       else "Nothing to undo: no exercise has started since the last reset."},
            {"id": "commands", "label": f"Remove {name}'s social media posts", "default": bool(cmds), "disabled": not cmds,
             "detail": "Its organisation's account goes back to its starting posts. Other teams' posts, the news and any accounts people made themselves stay." if cmds else "Not available on this server."},
        ]

    def reset(self, steps: list, team: str = "") -> list:
        """With a team, only what belongs to it. The clock, injects and slides are everyone's, so they stay as they are."""
        report = []
        if team:
            steps = [s for s in steps if s in ("mail", "shares", "web", "content", "commands")]
        steps = set(steps)
        everything = {s["id"] for s in self.reset_preview() if s["default"] and not s.get("disabled")} <= steps and not team
        with self.lock:
            if self.state["clock"]["status"] == "running" and not team:
                self._clock_action("end")
                self.reports.event("end", "Exercise ended")
            people = [dict(p) for p in self.state["participants"] if not team or p.get("team") == team]
            teams = [t for t in self.state["teams"] if not team or t["id"] == team]
        if "run" in steps:
            with self.lock:
                self._rewind()
                self.state["note_takers"] = {}  # the next group chooses its own
            self.load_slides(restart=True)
            report.append({"step": "Run", "ok": True, "msg": "Clock and injects rewound"})
        if "mail" in steps:
            fails = 0
            for p in people:
                for cmd in self.cfg.get("mail_wipe_commands", []):
                    ok, msg = self.run(cmd, email=p["email"], local=p["email"].split("@")[0], domain=p["email"].split("@")[1])
                    if not ok:
                        fails += 1
                        report.append({"step": "Mail", "ok": False, "msg": msg})
            wc, wipe = self.cfg.get("white_cell_address"), self.cfg.get("mail_folder_wipe_command")
            for t in teams if wc and wipe else []:
                ok, msg = self.run(wipe, to=wc, folder=t["name"])
                if not ok:
                    fails += 1
                    report.append({"step": "Mail", "ok": False, "msg": msg})
            if self.dry and not team:
                try:
                    self._wipe_contents(self.local_path(self.cfg["outbox_dir"]))
                except Exception as e:
                    report.append({"step": "Mail", "ok": False, "msg": f"outbox: {e}"})
            report.append({"step": "Mail", "ok": fails == 0, "msg": f"{len(people)} mailbox(es) processed, {fails} failure(s)"})
        if "shares" in steps:
            try:
                if self.cfg.get("reset_shares_mode") == "dropped":
                    n = 0
                    for f in [f for f in self.state["dropped_files"] if not team or f"/teams/{team}/" in f]:
                        try:
                            Path(f).unlink()
                            n += 1
                        except FileNotFoundError:
                            pass
                    report.append({"step": "Shares", "ok": True, "msg": f"{n} dropped file(s) removed"})
                else:
                    root = self.sys_path(self.cfg["shares_root"])
                    n = 0
                    own = [d for t in (root / "teams").iterdir() if not team or t.name == team for d in t.iterdir()] if (root / "teams").is_dir() else []
                    if root.exists():
                        for child in own + ([] if team else [c for c in root.iterdir() if c.name != "teams"]):
                            if child.is_dir() and not child.is_symlink():
                                n += self._wipe_contents(child)   # keep the role folder itself
                            else:
                                child.unlink()
                                n += 1
                    report.append({"step": "Shares", "ok": True, "msg": f"{n} item(s) removed under {root}"})
                with self.lock:
                    self.state["dropped_files"] = [f for f in self.state["dropped_files"] if team and f"/teams/{team}/" not in f]
            except Exception as e:
                report.append({"step": "Shares", "ok": False, "msg": str(e)})
        if "web" in steps:
            done, fails = 0, 0
            sites = [s for s in self.web_sites() if not team or s["team"] == team]
            for s in sites:
                if self.state["site_state"].get(s["id"], {}).get("status", "normal") != "normal":
                    good, msg = self.set_site(s["id"], "restore", mode="reset")
                    done += 1
                    if not good:
                        fails += 1
                        report.append({"step": "Websites", "ok": False, "msg": msg})
            known = {s["id"] for s in sites}
            back = {sid: on for sid, on in self.state["site_switched"].items() if sid in known}
            if back:  # sites that injects turned on or off
                good, msg = self.switch_sites(back, "reset")
                done, fails = done + len(back), fails + (not good)
                if not good:
                    report.append({"step": "Websites", "ok": False, "msg": msg})
            report.append({"step": "Websites", "ok": fails == 0, "msg": f"{done} site(s) restored, {fails} failure(s)"})
        if "content" in steps and self.cfg.get("site_content_command") and self.state.get("site_content_at"):
            ok, msg = self.run(self.cfg["site_content_command"] + " restore" + (f" {team}" if team else ""))
            if ok and not team:
                with self.lock:
                    self.state["site_content_at"] = 0
            report.append({"step": "News and pages", "ok": ok, "msg": "Back as they were when the exercise started" if ok else msg})
        if "ctf" in steps and self.cfg.get("ctf_reset_command"):
            ok, msg = self.run(self.cfg["ctf_reset_command"])
            report.append({"step": "CTF", "ok": ok, "msg": "Scores cleared" if ok and not self.dry else msg})
        if "paths" in steps:
            for p in self.cfg.get("reset_extra_paths", []):
                try:
                    n = self._wipe_contents(self.sys_path(p))
                    report.append({"step": "Paths", "ok": True, "msg": f"{p}: {n} item(s) removed"})
                except Exception as e:
                    report.append({"step": "Paths", "ok": False, "msg": f"{p}: {e}"})
        if "commands" in steps:
            for cmd in self.cfg.get("team_reset_commands" if team else "reset_commands", []):
                ok, msg = self.run(cmd, team=team)
                report.append({"step": "Command", "ok": ok, "msg": msg})
        with self.lock:
            if "log" in steps:
                self.state["log"] = []
            bad = sum(1 for r in report if not r["ok"])
            if everything and not bad:
                self.state["used"] = False
            self.log("error" if bad else "ok", f"Soft reset complete{' for ' + self.team_name(team) if team else ''} ({', '.join(sorted(steps))})" + (f" - {bad} problem(s)" if bad else ""))
            self.save_state()
        return report

    # ---- settings
    def check_basics(self, d: dict) -> str:
        """What's wrong with the everyday settings in d, in plain words. Settings that aren't in d aren't checked."""
        name, wifi, key = (str(d.get(k, "")) for k in ("platform_name", "wifi_name", "wifi_password"))
        zone, share = str(d.get("time_zone", "")), str(d.get("share_password", ""))
        plain = set(string.ascii_letters + string.digits + string.punctuation)
        if "platform_name" in d and not 1 <= len(name.strip()) <= 40:
            return "Give the platform a name of up to 40 characters."
        if len(wifi.strip().encode()) > 32 or not wifi.isprintable():
            return "A Wi-Fi name can have up to 32 characters."
        if key and not (8 <= len(key) <= 63 and set(key) <= plain):
            return "A Wi-Fi password needs 8 to 63 letters, numbers or symbols, with no spaces. Leave it empty if the Wi-Fi has no password."
        if zone and zone not in self.time_zones():
            return "Choose a time zone from the list."
        if share and not self.has_shares():
            return "This server has no file shares."
        if share and (len(share) < 8 or not set(share) <= plain):
            return "The file share password needs at least 8 letters, numbers or symbols, with no spaces."
        return ""

    def save_settings(self, incoming: dict, server: dict = None):
        """server holds the settings that belong to the server and not the panel: time_zone and share_password."""
        server = {k: str(v) for k, v in (server or {}).items() if k in ("time_zone", "share_password") and v}
        problem = self.check_basics({**incoming, **server})
        if problem:
            return False, problem
        if server.get("time_zone") == self.current_time_zone():
            del server["time_zone"]
        changed = []
        for k, v in incoming.items():
            if k not in EDITABLE:
                continue
            d = DEFAULT_CONFIG[k]
            try:
                if isinstance(d, bool):
                    v = bool(v)
                elif isinstance(d, int):
                    v = int(v)
                elif isinstance(d, list):
                    if isinstance(v, str):
                        v = v.splitlines()
                    v = [str(x).strip() for x in v if str(x).strip()]
                else:
                    v = str(v).strip()
            except (TypeError, ValueError):
                return False, f"Invalid value for {k}"
            if self.cfg.get(k) != v:
                self.cfg[k] = v
                changed.append(k)
        if "social_signup" in changed and self.cfg["setup_command"]:
            server["social_signup"] = "open" if self.cfg["social_signup"] else "closed"
        self.save_config()
        if "exercises_dir" in changed:
            self.load_exercises()
        if changed:
            self.log("info", f"Settings changed: {', '.join(changed)}")
            self.save_state()
        if server:
            ok, msg = self.apply_to_server(server)
            self.log("info" if ok else "error", f"Server settings changed: {', '.join(server)}" if ok else f"Server settings: {msg}")
            self.save_state()
            if not ok:
                if "social_signup" in server:
                    self.cfg["social_signup"] = not self.cfg["social_signup"]
                    self.save_config()
                return False, f"The {' and '.join(k.replace('_', ' ') for k in server)} couldn't be changed. Try again. ({msg})"
            changed += [k for k in server if k not in changed]
        return True, changed

    # ---- the machine itself
    def set_clock(self, to: float):
        """A Raspberry Pi has no battery for its clock, and with no internet nothing corrects it."""
        if not 1735689600 <= to < 4102444800:  # 2025 to 2099
            return False, "This device's own date looks wrong. Correct it, then try again."
        if self.state["clock"]["status"] == "running":
            return False, "Pause the exercise first, or its clock would jump."
        before, steady = now(), time.monotonic()
        ok, msg = self.apply_to_server({"clock": int(to)})
        if not ok:
            return False, f"The clock couldn't be set. ({msg})"
        jump = now() - before - (time.monotonic() - steady)
        for tok in self.sessions:
            self.sessions[tok]["until"] += jump  # or a big correction would sign everyone out
        self.log("info", "Server's clock set")
        self.save_state()
        return True, "The server's clock is set"

    def refresh_network(self) -> None:
        cmd = self.cfg.get("network_command")
        if self.dry:
            self.net = self.net or {"address": "192.168.0.100", "prefix": 24, "gateway": "192.168.0.1", "mac": "02:00:00:00:00:01", "fixed": False, "trial_ends": 0}
        elif cmd:
            r = subprocess.run(shlex.split(cmd) + ["info"], capture_output=True, text=True, timeout=10)
            self.net = json.loads(r.stdout) if r.returncode == 0 else {}

    def net_run(self, *args):
        """Runs network_command. In rehearsal, it only pretends."""
        if self.dry:
            if args[0] == "try":
                self.net_before = self.net
                self.net = dict(self.net, trial_ends=now() + 300, fixed=args[1] == "static", address=args[2].split("/")[0] if args[1] == "static" else self.net["address"])
            else:
                self.net = dict(self.net if args[0] == "keep" else self.net_before, trial_ends=0)
            return True, ""
        try:
            r = subprocess.run(shlex.split(self.cfg["network_command"]) + list(args), capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return False, type(e).__name__
        return r.returncode == 0, (r.stderr.strip() or r.stdout.strip())[:300]

    def change_network(self, d: dict):
        """A new address is only on trial. Unless a facilitator reaches the panel at it and keeps it, ripple-net puts the old one back."""
        do = d.get("action")
        if not (self.cfg.get("network_command") or self.dry):
            return False, "This server's address can't be changed here."
        self.refresh_network()
        on_trial = bool(self.net.get("trial_ends"))
        if do in ("keep", "undo"):
            if not on_trial:
                return False, "There is no address change waiting. It may have gone back already."
            if do == "undo" and not self.dry:  # the answer has to leave before the address changes
                threading.Timer(2, self.net_run, ["undo"]).start()
                ok, msg = True, ""
            else:
                ok, msg = self.net_run(do)
            if ok:
                self.log("info", f"Network address {self.net.get('address')} kept" if do == "keep" else "Network address going back to the earlier one")
                self.save_state()
                self.refresh_network()
            return ok, msg or ("The address is kept" if do == "keep" else "Going back to the earlier address")
        if on_trial:
            return False, "Keep the last address change or go back first."
        if self.state["clock"]["status"] == "running":
            return False, "Pause or end the exercise first."
        address = ""
        if do == "auto":
            ok, msg = self.net_run("try", "dhcp")
        elif do == "fix":
            try:
                ip = ipaddress.IPv4Address(str(d.get("address", "")).strip())
            except ValueError:
                return False, "That isn't a network address. It should look like 192.168.0.100."
            here = ipaddress.ip_network(f"{self.net['address']}/{self.net['prefix']}", strict=False) if self.net.get("address") else None
            net = here if here and ip in here else ipaddress.ip_network(f"{ip}/24", strict=False)
            if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                return False, "Use a private address. They start with 192.168, 10, or 172.16 to 172.31."
            if ip in (net.network_address, net.broadcast_address):
                return False, "That address is reserved for the network itself. Choose a last number from 1 to 254."
            gateway = self.net.get("gateway", "")
            if str(ip) == gateway:
                return False, "That's the router's own address."
            address = str(ip)
            keep_gateway = [gateway] if gateway and ipaddress.ip_address(gateway) in net else []
            ok, msg = self.net_run("try", "static", f"{address}/{net.prefixlen}", *keep_gateway)
        else:
            return False, "Choose a fixed address, or let the router choose."
        if not ok:
            return False, msg or "The address couldn't be changed."
        self.log("info", f"Trying network address {address or 'from the router'}. It goes back in 5 minutes unless it's kept")
        self.save_state()
        return True, "The address is changing"

    def power(self, action: str):
        if action not in ("restart", "shutdown"):
            return False, "Choose restart or shutdown."
        if self.state["clock"]["status"] == "running":
            return False, "Pause or end the exercise first."
        self.log("info", "Server restarting" if action == "restart" else "Server shutting down")
        self.save_state()
        ok, msg = self.apply_to_server({"power": action})
        return ok, msg if not ok else "The server is restarting. This page will work again in a few minutes." if action == "restart" \
            else "The server is shutting down. Wait a minute before you unplug it."

    # ---- first-start wizard
    @staticmethod
    def time_zones() -> list:
        try:
            rows = Path("/usr/share/zoneinfo/zone.tab").read_text(encoding="utf-8").splitlines()
        except OSError:
            return ["UTC"]
        return sorted({r.split("\t")[2].strip() for r in rows if r and r[0] != "#"} | {"UTC"})

    @staticmethod
    def current_time_zone() -> str:
        try:
            return os.readlink("/etc/localtime").split("zoneinfo/", 1)[1]
        except (OSError, IndexError):
            return ""

    def has_shares(self) -> bool:
        return bool(self.cfg.get("setup_command")) and (self.dry or any(x["label"] == "File shares" for x in self.logins()))

    def server_address(self) -> str:
        """The first IPv4 address, for the instructions about the exercise's router."""
        if self.dry:
            return ""
        try:
            out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
        return next((a for a in out.split() if "." in a), "")

    def matching_exercises(self, sector: str = "", incident: str = "") -> list:
        """Usable packs for a sector and incident type. A pack without one of them suits every choice."""
        def suits(value: str, want: str) -> bool:
            return not want.strip() or value.strip().lower() in ("", want.strip().lower())
        return [e for e in self.exercises.values()
                if not e["errors"] and not e["draft"] and suits(e["sector"], sector) and suits(e["incident_type"], incident)]

    def choices(self, key: str) -> list:
        """The sectors or incident types that have an exercise, so adding a pack is all it takes to offer a new one."""
        names = {}
        for e in self.exercises.values():
            if e[key].strip() and not e["errors"] and not e["draft"]:
                names.setdefault(e[key].strip().lower(), e[key].strip())
        return sorted(names.values())

    def setup_options(self) -> dict:
        server = bool(self.cfg.get("setup_command"))
        sites, ours = [s for s in self.web_sites() if not s["team"]], {s["host"] for s in self.catalogue()}
        return {
            "ok": True,
            "first_time": not self.cfg.get("setup_done"),
            "default_login": self.default_login(),
            "username": self.cfg["admin_user"],
            "wifi_name": self.cfg["wifi_name"],
            "wifi_password": self.cfg["wifi_password"],
            "platform_name": self.cfg["platform_name"],
            "sector": self.cfg.get("sector", ""),
            "sectors": self.choices("sector"),
            "incident_type": self.cfg.get("incident_type", ""),
            "incident_types": self.choices("incident_type"),
            "exercises": [dict({k: e[k] for k in ("id", "title", "sector", "incident_type")}, sites=self.exercise_sites(e, sites))
                          for e in self.matching_exercises()],
            "websites": [{k: s.get(k, "") for k in ("id", "host", "title", "about", "kind", "on")} for s in sites
                         if s["switchable"] and s["host"] not in ours and not self.state["teams"]],  # the others follow the exercise
            "time_zones": self.time_zones() if server else [],
            "time_zone": self.current_time_zone(),
            "shares": self.has_shares(),
            "social": server and any(s["id"] in ("why", "fakebook", "linkup") for s in sites),
            "address": self.server_address(),
            "suggested_share_password": gen_password(),
        }

    def apply_to_server(self, settings: dict):
        """Hands settings to setup_command. Standard input, so passwords never show in the process list."""
        cmd = self.cfg.get("setup_command", "")
        if not cmd or not settings:
            return True, ""
        if self.dry:
            return True, f"[dry-run] {cmd}"
        try:
            r = subprocess.run(shlex.split(cmd), input=json.dumps(settings), capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            return False, f"{cmd}: {type(e).__name__}"
        if hasattr(time, "tzset"):
            time.tzset()  # this process keeps the old time zone otherwise
        return r.returncode == 0, (r.stderr.strip() or r.stdout.strip())[:300]

    def default_login(self) -> bool:
        """Whether the password is still the one every new server has. Checking takes a moment, so the answer is kept."""
        stored = self.cfg.get("admin_password_hash", "")
        if self._default_login[0] != stored:
            self._default_login = (stored, admin_verify(DEFAULT_PASSWORD, stored))
        return self._default_login[1]

    def check_login(self, user: str, pw: str) -> str:
        """What's wrong with a new username and password. An empty password keeps the one there is."""
        if not 1 <= len(user) <= 40 or not user.isprintable():
            return "Choose a username of up to 40 characters."
        if pw and len(pw) < 8:
            return "Choose a password with at least 8 characters."
        if not pw and user != self.cfg["admin_user"] and self.default_login():
            return "Choose a new password too."
        if self.people.taken(user):
            return "Someone else's login has that username. Choose another."
        return ""

    def set_login(self, user: str, pw: str, keep_session: str) -> None:
        """Also signs out everyone else who used it, because every new server starts with the same login."""
        self.cfg["admin_user"] = user
        if pw:
            self.cfg["admin_password_hash"] = admin_hash(pw)
        self.save_config()
        self.people.sign_out("", keep_session)

    def finish_setup(self, d: dict, session: str):
        """Checks every answer before changing anything."""
        opts = self.setup_options()
        first = opts["first_time"]
        password = str(d.get("password", "")) if first else ""
        user = str(d.get("username", self.cfg["admin_user"])).strip() if first else self.cfg["admin_user"]
        name = " ".join(str(d.get("platform_name", "")).split())
        sector, incident = str(d.get("sector", "")).strip(), str(d.get("incident_type", "")).strip()
        zone, share = str(d.get("time_zone", "")), str(d.get("share_password", ""))
        basics = {k: str(d[k]).strip() for k in ("wifi_name", "wifi_password") if k in d}
        problem = self.check_login(user, password) or self.check_basics(dict(basics, platform_name=name, time_zone=zone, share_password=share))
        if problem:
            return False, problem
        if sector and sector not in opts["sectors"]:
            return False, "There is no exercise for that sector on this server."
        if incident and (incident not in opts["incident_types"] or not self.matching_exercises(sector, incident)):
            return False, "There is no exercise for that kind of incident in that sector on this server."
        offered = [s["id"] for s in opts["websites"]]
        chosen = d.get("sites")
        if chosen is not None and (not isinstance(chosen, list) or not all(s in offered for s in chosen)):
            return False, "One of those websites isn't on this server."
        with self.lock:
            self.cfg.update(basics, platform_name=name, sector=sector, incident_type=incident)
            self.save_config()
        if password:
            self.set_login(user, password, session)
        server = {}
        if zone:
            server["time_zone"] = zone
        if share:
            server["share_password"] = share
        if password:
            server["panel_password_changed"] = True
        ok, msg = self.apply_to_server(server)
        if not ok:
            self.log("error", f"Set-up: {msg}")
            self.save_state()
            return False, f"Some settings couldn't be applied. Try again. ({msg})"
        # One exercise fits: choose it. Several: leave it to the facilitator. Never disturb a run.
        with self.lock:
            fits = [e["id"] for e in self.matching_exercises(sector, incident)]
            idle = self.state["clock"]["status"] not in ("running", "paused")
        if idle and len(fits) == 1 and self.state.get("active_exercise") not in fits:
            self.select_exercise(fits[0])
        elif idle and self.active() and self.active()["id"] not in fits:
            self.clear_exercise()  # it was for another sector or incident
        if idle and chosen is not None:  # after the exercise, which picks its own
            ok, msg = self.switch_sites({s: s in chosen for s in offered})
            if not ok:
                return False, msg
        with self.lock:
            self.cfg["setup_done"] = True
            self.save_config()
            self.log("ok", f"Set-up finished (sector: {sector or 'all'}, incident: {incident or 'all'})")
            self.save_state()
        return True, "Set-up finished"

    def setup_warning(self, d: dict) -> str:
        """clear_warning, for the exercise that these answers in the wizard lead to."""
        fits = [e["id"] for e in self.matching_exercises(str(d.get("sector", "")), str(d.get("incident_type", "")))]
        return "" if self.state.get("active_exercise") in fits else self.clear_warning(fits[0] if len(fits) == 1 else "")

    def logins(self) -> list:
        f = self.cfg.get("logins_file", "")
        if not f or self.dry:
            return []
        try:
            lines = Path(f).read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            label, sep, text = line.partition(": ")
            if sep and not line.startswith("#") and not PRIVATE_LOGINS.search(line):
                out.append({"label": label, "text": re.sub(r"\s{2,}", "  ", text.strip())})
        return out

    # ---- status snapshot for the UI
    def snapshot(self) -> dict:
        with self.lock:
            ex = self.active()
            sites = self.web_sites()
            ex_view = None
            if ex:
                ex_view = {k: v for k, v in ex.items() if k != "path"}
                ex_view["personas"] = {k: {"name": self.persona(ex, k)[0], "email": self.persona(ex, k)[1]} for k in ex["personas"]}
                ex_view["sites"] = self.needed_hosts(ex, sites)
                ex_view["injects"] = [dict(i, state=self.inject_state(i)) for i in ex["injects"]]
            return {
                "version": VERSION,
                "dry_run": self.dry,
                "username": self.cfg["admin_user"],
                "default_login": self.default_login(),
                "server_time": now(),
                "clock": {"status": self.state["clock"]["status"], "elapsed": self.elapsed()},
                "auto_fire": self.state.get("auto_fire", True),
                "slides_ready": self.slides_ready(),
                "auto_slides": self.state.get("auto_slides", True),
                "exercise": ex_view,
                "exercises": [{"id": e["id"], "title": e["title"], "sites": self.exercise_sites(e, sites), "sector": e["sector"], "incident_type": e["incident_type"], "summary": e["summary"],
                               "duration_min": e["duration_min"], "roles": e["roles"], "inject_count": len(e["injects"]),
                               "slide_count": len(e["slides"]["slides"]) if e["slides"] else 0,
                               "made_here": e["made_here"], "draft": e["draft"],
                               "errors": e["errors"], "warnings": e["warnings"]} for e in self.exercises.values()],
                "participants": self.state["participants"],
                "mailboxes": self.state["mailboxes"],
                "role_mailboxes": self.role_mailboxes(),
                "teams": [dict(t, **self.team_login(t["id"]), social=self.social_login(t["id"])["username"]) for t in self.state["teams"]],
                "teams_ready": bool(self.cfg.get("teams_command") or self.dry),
                "team_setup": self.state["team_setup"],
                "team_login": dict(self.team_login(), social=self.social_login()["username"]),
                "website_choices": [{k: s.get(k, "") for k in ("id", "host", "label", "title", "kind", "protected")} for s in self.known_sites(sites) if not s["team"]],
                "websites": [dict(s, state=self.state["site_state"].get(s["id"], {"status": "normal"})) for s in sites],
                "web_discovery": getattr(self, "_disc_report", {}),
                "web_pages": self.web_pages(),
                "adhoc": self.state["adhoc"][-50:],
                "report": self.reports.brief(),
                "team_logs": self.team_log.brief(),
                "ready_check": self.ready.view(),
                "config": {k: self.cfg.get(k) for k in EDITABLE},
                "own_sites": self.team_sites(ex)[1] if ex else [],
                "services": self.services,
                "network": self.net,
                "care": self.care.brief(),
                "log": self.state["log"][-300:],
            }


# --------------------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    panel: Panel = None  # set at startup
    server_version = "RIPPLEPanel/" + VERSION

    def log_message(self, fmt, *args):
        pass

    # helpers
    def send_json(self, obj, code=200, headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, name, body, view=False):
        """Always a download, except pictures. A page someone uploaded must never run as part of this panel."""
        kind = exercise_builder.IMAGE_TYPES.get(Path(name).suffix.lower()) if view else None
        self.send_response(200)
        self.send_header("Content-Type", kind or "application/octet-stream")
        self.send_header("Content-Disposition", ("inline" if kind else "attachment") + f"; filename*=UTF-8''{quote(name)}")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_big_file(self, path):
        """A download, a piece at a time."""
        with open(path, "rb") as f:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(path.name)}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
            self.end_headers()
            shutil.copyfileobj(f, self.wfile, CHUNK)

    who = None  # who's asking, once session() has found out

    def session(self):
        cookie = self.headers.get("Cookie", "")
        m = re.search(r"rp_session=([A-Za-z0-9_-]+)", cookie)
        if not m:
            return None
        found = self.panel.sessions.get(m.group(1))
        self.who = self.panel.people.get(found["id"]) if found and found["until"] >= now() else None
        if not self.who:
            self.panel.sessions.pop(m.group(1), None)
            return None
        return m.group(1)

    def kept_out(self, path) -> bool:
        """Answers for a request from someone who isn't signed in, or whose login can't do that."""
        if not self.session():
            self.send_json({"ok": False, "error": "Not signed in"}, 401)
        elif not self.panel.people.may(self.who, path):
            self.send_json({"ok": False, "error": "Your login can't do that. Ask whoever has the main login."}, 403)
        else:
            return False
        return True

    def new_session_headers(self, who=""):
        tok = secrets.token_urlsafe(32)
        self.panel.sessions[tok] = {"until": now() + SESSION_TTL, "id": who}
        return {"Set-Cookie": f"rp_session={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_TTL}"}

    # GET
    def do_GET(self):
        path = urlparse(self.path).path
        page = {"/": ("ui.html", "text/html"), "/index.html": ("ui.html", "text/html"), "/builder.js": ("builder.js", "text/javascript"),
                "/sheets.js": ("sheets.js", "text/javascript"), "/report.js": ("report.js", "text/javascript"),
                "/ready.js": ("ready.js", "text/javascript"), "/people.js": ("people.js", "text/javascript"),
                "/care.js": ("care.js", "text/javascript")}.get(path)
        if page:
            body = (BASE / page[0]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", page[1] + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/team/feedback":
            m = re.search(r"rp_feedback=([a-z0-9-]+)", self.headers.get("Cookie", ""))
            return self.send_page(*self.panel.reports.feedback_page(m[1] if m else ""))
        if path == "/team/log" or path.startswith("/team/log/"):
            return self.log_page(path[len("/team/log/"):])
        if path == "/team" or path.startswith("/team/"):
            return self.team_sheet(path[len("/team/"):])
        if path == "/api/session":
            return self.send_json({"authed": bool(self.session()),
                                   "needs_setup": not self.panel.cfg.get("admin_password_hash"),
                                   "platform_name": self.panel.cfg.get("platform_name"),
                                   "care": self.panel.care.progress(),
                                   "logo": {k: self.panel.logo[k] for k in ("image", "tone")}})
        if self.kept_out(path):
            return
        if path == "/api/status":
            return self.send_json(self.panel.people.view(self.panel.snapshot(), self.who))
        if path == "/api/setup/options":
            return self.send_json(self.panel.setup_options())
        if path == "/api/logins":
            return self.send_json({"ok": True, "logins": self.panel.logins(), "address": self.panel.server_address()})
        if path in ("/api/builder/open", "/api/builder/file", "/api/builder/export"):
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            try:
                if path == "/api/builder/open":
                    return self.send_json(self.panel.builder.open(q.get("id", "")))
                if path == "/api/builder/export":
                    return self.send_file(*self.panel.builder.export(q.get("id", "")))
                f = self.panel.builder.file(q.get("id", ""), q.get("path", ""))
                return self.send_file(f.name, f.read_bytes(), view=bool(q.get("view")))
            except Refused as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
        if path in ("/api/care", "/api/care/download"):
            try:
                if path == "/api/care":
                    return self.send_json(self.panel.care.overview())
                return self.send_big_file(self.panel.care.path(parse_qs(urlparse(self.path).query).get("file", [""])[0]))
            except CareProblem as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
        if path == "/api/sheets":
            return self.send_json(self.panel.sheets.overview())
        if path == "/api/sheets/print":
            q = parse_qs(urlparse(self.path).query, keep_blank_values=True)
            return self.send_page(*self.panel.sheets.print_page(q["team"][0] if "team" in q else None))
        if path in ("/api/report", "/api/report/print", "/api/report/sign"):
            rid, R = parse_qs(urlparse(self.path).query).get("id", [""])[0], self.panel.reports
            if path == "/api/report":
                return self.send_json(R.view(rid))
            try:
                return self.send_page(*(R.sign() if path.endswith("sign") else R.print_page(rid)))
            except Problem as e:
                return self.send_json({"ok": False, "error": str(e)}, 404)
        if path == "/api/reset/preview":
            team = parse_qs(urlparse(self.path).query).get("team", [""])[0]
            if team and not self.panel.team_name(team):
                return self.send_json({"ok": False, "error": "Unknown team"}, 400)
            return self.send_json({"ok": True, "steps": self.panel.reset_preview(team)})
        self.send_json({"ok": False, "error": "Not found"}, 404)

    # The page participants open. It needs a team's code, and never the facilitator's sign-in.
    def team_sheet(self, code="", posted=None):
        sheets = self.panel.sheets
        wrong = False
        if posted is not None:
            code = posted.get("code", [""])[0]
        if code or posted is not None:
            team = sheets.team_for(code)
            if team or posted is not None and "leave" in posted:
                self.send_response(303)
                self.send_header("Location", "./")
                self.send_header("Set-Cookie", f"rp_team={re.sub('[^A-Za-z0-9]', '', code)}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_TTL}" if team
                                 else "rp_team=; Path=/; Max-Age=0")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            time.sleep(1)  # slows down guessing
            wrong = True
        m = re.search(r"rp_team=([A-Za-z0-9-]+)", self.headers.get("Cookie", ""))
        team = sheets.team_for(m[1]) if m and not wrong else None
        self.send_page(*(sheets.team_page(team) if team else sheets.code_page(wrong)))

    # A team's log. The code opens it, as it does the team's sheet, and a team only ever reaches its own.
    def log_page(self, code="", posted=None):
        L, sheets = self.panel.team_log, self.panel.sheets
        code = code or (posted or {}).get("code", [""])[0]
        if code:
            team = sheets.team_for(code, always=True)
            if not team:
                time.sleep(1)  # slows down guessing
                return self.send_page(*L.code_page(wrong=True))
            return self.go_to("log" if posted else "../log", f"rp_team={re.sub('[^A-Za-z0-9]', '', code)}")
        m = re.search(r"rp_team=([A-Za-z0-9-]+)", self.headers.get("Cookie", ""))
        team, live = sheets.team_for(m[1], always=True) if m else None, self.headers.get("X-Ripple") == "1"
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        if posted is None or not team:
            if team and "list" in query:
                return self.send_page(L.entries(team["id"]), "default-src 'none'")
            if live:
                return self.send_text("Your team's code has changed. Copy your words, then reload this page.", 403)
            return self.send_page(*(L.page(team, query) if team else L.code_page()))
        try:
            L.change(team["id"], posted)
        except Problem as e:
            return self.send_text(str(e), 400) if live else self.send_page(*L.page(team, query, str(e), posted))
        except OSError as e:
            self.panel.log("error", f"A team's log couldn't be saved: {e}")
            return self.send_text("The server couldn't save that. Tell your facilitator.", 500)
        return self.send_text("Saved") if live else self.go_to("log")

    def send_text(self, words, status=200):
        body = words.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def go_to(self, where, cookie=""):
        self.send_response(303)
        self.send_header("Location", where)
        if cookie:
            self.send_header("Set-Cookie", f"{cookie}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_TTL}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def feedback(self, form):
        m = re.search(r"rp_feedback=([a-z0-9-]+)", self.headers.get("Cookie", ""))
        again = m and m[1] == self.panel.state.get("feedback_open")  # one lot of answers from each browser
        done = m[1] if again else self.panel.reports.answer(form)
        self.send_response(303)
        self.send_header("Location", "feedback")
        if done:
            self.send_header("Set-Cookie", f"rp_feedback={done}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_TTL}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_page(self, html, policy):
        body = html.encode()
        self.send_response(200)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": policy,
                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Length": str(len(body))}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    # POST
    def do_POST(self):
        path = urlparse(self.path).path
        if path in ("/team/", "/team/feedback", "/team/log"):
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 60_000 if path != "/team/" else 1000)
            except ValueError:
                n = 0
            form = parse_qs(self.rfile.read(max(n, 0)).decode("utf-8", "replace"))
            if path.endswith("log"):
                return self.log_page(posted=form)
            return self.feedback(form) if path.endswith("feedback") else self.team_sheet(posted=form)
        if self.headers.get("X-Ripple") != "1":
            return self.send_json({"ok": False, "error": "Bad request"}, 400)
        if path in ("/api/builder/upload", "/api/builder/import", "/api/care/upload"):
            self.receive_care_file() if path == "/api/care/upload" else self.receive_file(path)
            return self.hang_up()
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n > 5_000_000:
                return self.send_json({"ok": False, "error": "Request too large"}, 413)
            data = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self.send_json({"ok": False, "error": "Invalid JSON"}, 400)
        P = self.panel

        if path == "/api/setup":
            if P.cfg.get("admin_password_hash"):
                return self.send_json({"ok": False, "error": "Already set up"}, 400)
            user, pw = str(data.get("username", P.cfg["admin_user"])).strip(), str(data.get("password", ""))
            problem = P.check_login(user, pw) if pw else "Choose a password."
            if problem:
                return self.send_json({"ok": False, "error": problem}, 400)
            P.set_login(user, pw, "")
            P.log("info", "Facilitator login set")
            return self.send_json({"ok": True}, headers=self.new_session_headers())
        if path == "/api/login":
            who = P.people.sign_in(str(data.get("username", "")), str(data.get("password", "")))
            if who:
                if who["role"] == "main":
                    P._default_login = (P.cfg["admin_password_hash"], data["password"] == DEFAULT_PASSWORD)
                return self.send_json({"ok": True}, headers=self.new_session_headers(who["id"]))
            time.sleep(1)
            return self.send_json({"ok": False, "error": "Wrong username or password"}, 403)
        tok = self.session()
        if not tok:
            return self.send_json({"ok": False, "error": "Not signed in"}, 401)
        if path == "/api/logout":
            P.sessions.pop(tok, None)
            return self.send_json({"ok": True}, headers={"Set-Cookie": "rp_session=; Path=/; Max-Age=0"})
        if self.kept_out(path):
            return

        try:
            res = self.route(path, data, tok)
        except Exception as e:
            P.log("error", f"{path}: {type(e).__name__}: {e}")
            return self.send_json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 500)
        if res is None:
            return self.send_json({"ok": False, "error": "Not found"}, 404)
        self.send_json(res, 200 if res.get("ok", True) else 400)

    def hang_up(self):
        """Ends an upload that may have been refused part way. Closing with some of it unread would reset the connection,
        and the answer could be lost: the browser would get a server error instead of "Not signed in"."""
        self.close_connection = True
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(5)
            end = time.monotonic() + 15
            while time.monotonic() < end and self.rfile.read1(CHUNK):
                pass
        except OSError:
            pass  # they've gone

    def receive_file(self, path):
        """The file itself is the request's body, because JSON would make it a third bigger."""
        if self.kept_out(path):
            return
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = -1
        if not 0 <= n <= exercise_builder.MAX_FILES_TOTAL + exercise_builder.MB:
            return self.send_json({"ok": False, "error": "That file is too big."}, 413)
        data = self.rfile.read(n)
        if len(data) != n:
            return self.send_json({"ok": False, "error": "The upload was cut off. Try again."}, 400)
        B = self.panel.builder
        try:
            self.send_json(B.add_from_file(data) if path.endswith("import") else B.add_file(q.get("id", ""), q.get("name", ""), data))
        except Refused as e:
            self.send_json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            self.panel.log("error", f"{path}: {type(e).__name__}: {e}")
            self.send_json({"ok": False, "error": "The file couldn't be saved. The Log tab says why."}, 500)

    def receive_care_file(self):
        """A backup or an update. Refused before any of it is read, unless it comes from the main login."""
        if self.kept_out("/api/care/upload"):
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            self.send_json(self.panel.care.receive(parse_qs(urlparse(self.path).query).get("name", [""])[0], size, self.rfile))
        except (CareProblem, ValueError) as e:
            self.send_json({"ok": False, "error": str(e)}, 400)
        except OSError as e:
            self.panel.log("error", f"Upload: {e}")
            self.send_json({"ok": False, "error": "The file couldn't be saved. The Log tab says why."}, 500)

    def route(self, path, d, tok):
        P = self.panel
        if path == "/api/people":
            try:
                return P.people.change(d)
            except PeopleProblem as e:
                return {"ok": False, "error": str(e)}
        if path == "/api/care":
            try:
                return P.care.change(d)
            except CareProblem as e:
                return {"ok": False, "error": str(e)}
        if path in ("/api/clock", "/api/server/power", "/api/server/network", "/api/exercise/select", "/api/teams", "/api/reset", "/api/setup/finish") and P.care.running():
            return {"ok": False, "error": "Wait until the backup, restore or update has finished."}
        if path.startswith("/api/builder/"):
            B = P.builder
            do = {"create": B.create, "save": B.save, "check": B.check_unsaved, "delete": lambda d: B.delete(d.get("id")),
                  "remove-file": lambda d: B.remove_file(d.get("id"), d.get("path"))}.get(path[len("/api/builder/"):])
            try:
                return do(d) if do else None
            except Refused as e:
                return {"ok": False, "error": str(e)}
        if path in ("/api/setup/finish", "/api/exercise/select", "/api/teams") and not d.get("confirm"):
            lost = P.setup_warning(d) if path == "/api/setup/finish" else P.clear_warning(d.get("id", "")) if path == "/api/exercise/select" else P.clear_warning(teams=d.get("teams") or [])
            if lost:
                return {"ok": False, "confirm": lost, "error": lost}
        if path == "/api/setup/finish":
            ok, msg = P.finish_setup(d, tok)
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/report":
            try:
                return P.reports.change(d, self.who)
            except Problem as e:
                return {"ok": False, "error": str(e)}
        if path == "/api/ready":
            try:
                device = float(d.get("time") or 0)
            except (TypeError, ValueError):
                device = 0
            ok, msg = P.ready.fix(d["fix"]) if d.get("fix") else (True, "")
            ok, msg = P.ready.start(device) if ok else (ok, msg)
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/clock":
            ok, msg = P.clock_action(d.get("action", ""), float(d.get("seconds", 0)))
            return {"ok": ok, "error": None if ok else msg}
        if path == "/api/auto":
            with P.lock:
                P.state["auto_fire"] = bool(d.get("enabled"))
                P.log("info", f"Auto-fire {'ON' if P.state['auto_fire'] else 'OFF'}")
                P.save_state()
            return {"ok": True}
        if path == "/api/slides":
            P.set_auto_slides(bool(d.get("enabled")))
            return {"ok": True}
        if path == "/api/exercise/select":
            ok, msg = P.select_exercise(d.get("id", ""))
            return {"ok": ok, "error": None if ok else msg}
        if path == "/api/exercise/reload":
            P.load_exercises()
            P.log("info", f"Exercises reloaded ({len(P.exercises)} found)")
            return {"ok": True}
        if path == "/api/inject/fire":
            ok, msg = P.fire(d.get("id", ""), "manual", teams=d.get("teams"))
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path in ("/api/inject/hold", "/api/inject/skip", "/api/inject/requeue"):
            ok, msg = P.set_inject(d.get("id", ""), path.rsplit("/", 1)[1], d.get("hold"))
            return {"ok": ok, "error": None if ok else msg}
        if path == "/api/inject/adhoc-public":
            ok, msg = P.adhoc_public(d)
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/inject/adhoc":
            ok, msg = P.adhoc(d)
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/web/set":
            ok, msg = P.set_site(d.get("site", ""), d.get("action", ""), page=d.get("page") or None)
            done = {"deface": "defaced", "outage": "taken down", "nginx503": "taken down", "restore": "put back to normal"}.get(d.get("action"))
            if ok and done:
                P.reports.event("web", f"Website {d['site']} {done} by the facilitator")
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/web/switch":
            want = d.get("sites")
            if not isinstance(want, dict):
                return {"ok": False, "error": "Choose the websites to turn on or off."}
            ok, msg = P.switch_sites({str(k): bool(v) for k, v in want.items()})
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/web/match":
            ex = P.active()
            ok, msg = P.match_sites(ex) if ex else (False, "Choose an exercise first.")
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/teams":
            if not isinstance(d.get("teams"), list) or not all(isinstance(t, dict) for t in d["teams"]):
                return {"ok": False, "error": "Send the list of teams"}
            ok, msg = P.save_teams(d["teams"])
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/teams/retry":
            P.set_up_teams()
            return {"ok": True}
        if path == "/api/participants/save":
            ok, errors, report = P.save_participants(d.get("participants", []))
            if errors:
                return {"ok": False, "error": errors[0], "errors": errors}
            return {"ok": True, "report": report, "participants": P.state["participants"], "warn": not ok}
        if path == "/api/mailboxes":
            ok, msg, report = P.change_mailboxes(d)
            return {"ok": ok, "message": msg, "error": None if ok else msg, "report": report}
        if path == "/api/participants/sync":
            report = P.sync_accounts()
            return {"ok": True, "report": report}
        if path == "/api/sheets":
            return P.sheets.change(d)
        if path == "/api/reset":
            if d.get("confirm") != "RESET":
                return {"ok": False, "error": "Type RESET to confirm"}
            team = str(d.get("team") or "")
            if team and not P.team_name(team):
                return {"ok": False, "error": "Unknown team"}
            return {"ok": True, "report": P.reset(d.get("steps", []), team)}
        if path == "/api/settings":
            ok, changed = P.save_settings(d.get("config", {}), d.get("server"))
            return {"ok": ok, "changed": changed, "error": None if ok else changed}
        if path == "/api/server/clock":
            ok, msg = P.set_clock(float(d.get("time", 0)))
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/server/network":
            ok, msg = P.change_network(d)
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/server/power":
            ok, msg = P.power(d.get("action", ""))
            return {"ok": ok, "message": msg, "error": None if ok else msg}
        if path == "/api/logo":
            ok, msg = P.set_logo(d.get("image"), d.get("tone"))
            return {"ok": ok, "message": msg, "error": None if ok else msg, "logo": {k: P.logo[k] for k in ("image", "tone")}}
        if path == "/api/password":
            if not admin_verify(d.get("current", ""), P.cfg.get("admin_password_hash", "")):
                return {"ok": False, "error": "Current password is wrong"}
            user, new = str(d.get("username", P.cfg["admin_user"])).strip(), str(d.get("new", ""))
            problem = P.check_login(user, new)
            if problem:
                return {"ok": False, "error": problem}
            if not new and user == P.cfg["admin_user"]:
                return {"ok": False, "error": "Type a new username or a new password."}
            P.set_login(user, new, tok)
            if new:
                P.apply_to_server({"panel_password_changed": True})
            P.log("info", "Facilitator login changed")
            return {"ok": True}
        return None


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="RIPPLE Control Panel")
    ap.add_argument("--config", default=str(BASE / "config.json"))
    ap.add_argument("--dry-run", action="store_true", help="simulate: no commands, mail to ./outbox, files to ./sandbox")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--set-password", action="store_true")
    ap.add_argument("--set-password-stdin", action="store_true", help="read the new password from standard input (for installers)")
    a = ap.parse_args()

    panel = Panel(Path(a.config), a.dry_run)
    if a.set_password_stdin:
        pw = sys.stdin.readline().strip()
        if len(pw) < 8 and pw != DEFAULT_PASSWORD:
            sys.exit("The password must be at least 8 characters.")
        panel.cfg["admin_password_hash"] = admin_hash(pw)
        panel.save_config()
        return
    if a.set_password:
        pw = getpass.getpass("New facilitator password: ")
        if len(pw) < 8 or pw != getpass.getpass("Again: "):
            sys.exit("Passwords must match and be at least 8 characters.")
        panel.cfg["admin_password_hash"] = admin_hash(pw)
        panel.save_config()
        print("Password saved.")
        return

    Handler.panel = panel
    panel.refresh_services()
    try:
        panel.refresh_network()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # the panel works without it, and tries again in a few seconds
    if not panel.state["participants"] and panel.active() and panel.set_role_mailboxes():
        panel.sync_accounts()  # updated from a version without mailboxes for roles
    if panel.cfg.get("teams_command") and (panel.state["team_setup"]["status"] == "failed" or not panel.state["team_password"]):
        panel.set_up_teams()  # stopped half way last time, or this server was updated to have teams
    threading.Thread(target=panel.scheduler_loop, daemon=True).start()
    host = a.host or panel.cfg["listen_host"]
    port = a.port or int(panel.cfg["listen_port"])
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    panel.log("info", f"Panel v{VERSION} started on {host}:{port}" + (" [DRY-RUN]" if panel.dry else ""))
    panel.save_state()
    print(f"\n  {panel.cfg['platform_name']} Control Panel  ->  http://{'localhost' if host in ('0.0.0.0', '') else host}:{port}\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")


if __name__ == "__main__":
    main()
