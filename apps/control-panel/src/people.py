"""Logins for the people who help: co-facilitators, who run the exercise, and observers, who watch and write notes.

The main login (admin_user in config.json) can do everything, and is the only one that can change this server. The others are
optional and kept beside it, in admin_people, so backups and updates bring them along. Only a hash of each password is kept.

Anything that isn't listed below is refused, so a new address in the panel works only for the main login until someone adds
it here. tests/people.py fails until it's in one of the three lists.
"""
import hashlib
import hmac
import re
import secrets
import unicodedata

PW_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
MAIN = {"id": "", "name": "", "role": "main"}
ROLES = {"co": "co-facilitator", "observer": "observer"}
MAX_PEOPLE = 30

# Watching, and writing notes. Reports.change() decides what an observer may do to a report
OBSERVER_MAY = {"/api/status", "/api/report", "/api/report/print", "/api/report/sign"}
# Getting an exercise ready, running it and clearing up after it
CO_MAY = OBSERVER_MAY | {
    "/api/clock", "/api/auto", "/api/slides", "/api/ready", "/api/exercise/select", "/api/exercise/reload",
    "/api/inject/fire", "/api/inject/hold", "/api/inject/skip", "/api/inject/requeue", "/api/inject/adhoc", "/api/inject/adhoc-public",
    "/api/web/set", "/api/web/switch", "/api/web/match", "/api/teams", "/api/teams/retry", "/api/participants/save", "/api/participants/sync",
    "/api/mailboxes", "/api/sheets", "/api/sheets/print", "/api/reset", "/api/reset/preview",
    "/api/builder/open", "/api/builder/file", "/api/builder/export", "/api/builder/upload", "/api/builder/import", "/api/builder/create",
    "/api/builder/save", "/api/builder/check", "/api/builder/delete", "/api/builder/remove-file"}
# The server itself: settings, passwords, backups and updates
MAIN_ONLY = {"/api/people", "/api/password", "/api/settings", "/api/setup/options", "/api/setup/finish", "/api/logins", "/api/logo",
             "/api/server/clock", "/api/server/network", "/api/server/power", "/api/care", "/api/care/download", "/api/care/upload"}
# The settings the page needs in order to work. The rest are commands and folders on the server
SHOWN = ("platform_name", "wifi_name", "wifi_password", "sector", "incident_type", "setup_done", "dry_run", "mail_domain", "webmail_url", "white_cell_address",
         "postfix_virtual_file", "nginx_panel_vhost", "sheets_url", "social_signup", "exercises_dir", "web_pages_dir", "care_command")


def gen_password() -> str:
    return "-".join("".join(secrets.choice(PW_ALPHABET) for _ in range(4)) for _ in range(3))


def admin_hash(pw: str) -> str:
    salt, it = secrets.token_hex(16), 200_000
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), it).hex()
    return f"pbkdf2_sha256${it}${salt}${h}"


def admin_verify(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), int(it)).hex()
        return hmac.compare_digest(calc, h)
    except Exception:
        return False


class PeopleProblem(Exception):
    """Something to tell the facilitator."""


class People:
    def __init__(self, panel):
        self.p = panel

    def _all(self) -> list:
        return self.p.cfg.setdefault("admin_people", [])

    def listed(self) -> list:
        """For the Settings tab, without the passwords' hashes."""
        return [{k: x[k] for k in ("id", "name", "username", "role")} for x in self._all()]

    def get(self, pid: str):
        """Who a session belongs to. None once their login is removed."""
        return MAIN if pid == "" else next(({k: x[k] for k in MAIN} for x in self._all() if x["id"] == pid), None)

    def sign_in(self, username: str, password: str):
        want, cfg = username.strip().casefold(), self.p.cfg
        if want == cfg["admin_user"].casefold():
            return MAIN if admin_verify(password, cfg.get("admin_password_hash", "")) else None
        x = next((x for x in self._all() if x["username"] == want), None)
        return self.get(x["id"]) if x and admin_verify(password, x["hash"]) else None

    def taken(self, username: str) -> bool:
        return username.strip().casefold() in [x["username"] for x in self._all()]

    @staticmethod
    def may(who: dict, path: str) -> bool:
        return who["role"] == "main" or path in {"co": CO_MAY, "observer": OBSERVER_MAY}.get(who["role"], ())

    def sign_out(self, pid: str, keep: str = "") -> None:
        for tok, s in list(self.p.sessions.items()):
            if s["id"] == pid and tok != keep:
                self.p.sessions.pop(tok, None)

    # ---- the Settings tab
    def change(self, d: dict) -> dict:
        """Add, change or remove one login. A new password is in the answer, once, and never kept."""
        do, role, new = d.get("do"), d.get("role"), None
        with self.p.lock:
            people = self._all()
            x = next((x for x in people if x["id"] == d.get("id")), None)
            if do != "add" and not x:
                raise PeopleProblem("That login has already been removed.")
            if do in ("add", "role") and role not in ROLES:
                raise PeopleProblem("Choose what they can do.")
            if do == "add":
                name = " ".join(str(d.get("name", "")).split())
                if not 1 <= len(name) <= 40 or not name.isprintable():
                    raise PeopleProblem("Type their name, up to 40 characters.")
                if len(people) >= MAX_PEOPLE:
                    raise PeopleProblem(f"There can be up to {MAX_PEOPLE} extra logins. Remove one first.")
                x = {"id": secrets.token_hex(4), "name": name, "username": self._username(name), "role": role, "hash": ""}
                people.append(x)
                said = f"Login made for {name} ({ROLES[role]})"
            elif do == "role":
                x["role"] = role
                said = f"{x['name']} is now {'an' if role == 'observer' else 'a'} {ROLES[role]}"
            elif do == "password":
                said = f"New password made for {x['name']}"
            elif do == "delete":
                people.remove(x)
                said = f"Login removed for {x['name']}"
            else:
                raise PeopleProblem("Unknown change")
            if do in ("add", "password"):
                password = gen_password()
                x["hash"] = admin_hash(password)
                new = {"name": x["name"], "username": x["username"], "password": password, "role": x["role"]}
            if do in ("password", "delete"):
                self.sign_out(x["id"])
            self.p.save_config()
            self.p.log("info", said)
            self.p.save_state()
        return {"ok": True, "message": said, "login": new}

    def _username(self, name: str) -> str:
        """Short enough to type on a phone: Ana Smith is ana, and the next Ana is ana2."""
        words = re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())
        base, n = (words or ["helper"])[0][:20], 1
        while True:
            u = base if n == 1 else f"{base}{n}"
            if u != self.p.cfg["admin_user"].casefold() and not self.taken(u):
                return u
            n += 1

    # ---- what each of them sees
    def view(self, snap: dict, who: dict) -> dict:
        """The panel's status, without what this person's login can't use. It copies what it changes, because snap shares lists with the panel."""
        snap["me"] = who
        if who["role"] == "main":
            return dict(snap, people=self.listed())
        snap.update(username="", default_login=False, config={k: snap["config"].get(k) for k in SHOWN}, network=dict(snap["network"], trial_ends=0))
        if who["role"] == "observer":
            def without(x):
                return {k: v for k, v in x.items() if k != "password"}
            snap["config"]["wifi_password"] = ""
            snap.update(participants=[without(x) for x in snap["participants"]], teams=[without(x) for x in snap["teams"]], team_login=without(snap["team_login"]),
                        services={}, network={}, web_discovery={}, log=[], ready_check=None)
        return snap
