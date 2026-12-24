"""
The exercise builder: create, copy, edit, share and delete exercises from the control panel.

An exercise made here is an ordinary pack folder (exercise.json, slides.json, files/), marked "made_here" so that
the ones that came with RIPPLE are only ever copied, never changed. It stays a draft, which can't be selected, until
the facilitator says it's ready and the check finds nothing missing.

Exercises also arrive as files from other people, and the panel runs as root, so everything goes through clean()
before it's saved: names can't leave the exercise's own folder, and unknown settings are dropped.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import secrets
import shutil
import unicodedata
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
MB = 1024 * 1024
MAX_FILES_TOTAL = 55 * MB      # one exercise. nginx takes uploads up to 64 MB, so an exported exercise always fits
MAX_FILES = 500
MAX_TEXT = 4 * MB              # exercise.json and slides.json
MAX_ATTACHED = 35 * MB         # one email. The mail server takes 50 MB, and attachments grow by a third
MAX_SLIDE_IMAGE = 3_300_000    # what the presentation system takes
MAX_SLIDE_IMAGES = 20 * MB     # and for a whole deck
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
WEB_ACTIONS = ("deface", "outage", "nginx503", "restore", "on", "off")
SOCIAL_SITES = {"why": "why", "fakebook": "Fakebook", "linkup": "LinkUp"}
MAX_POST = {"why": 280, "fakebook": 5000, "linkup": 3000}
NEWS_SECTIONS = ("National", "World", "Politics", "Business", "Sport", "Entertainment", "Technology", "Life & Style")
LAYOUTS = ("title", "bullets", "center")
ANIMATIONS = ("none", "fade-in", "rise", "zoom-in")
THEMES = ("midnight", "ocean", "forest", "sunset", "plum", "crimson", "slate", "paper")
ADDRESS = re.compile(r"^[A-Za-z0-9._%+'-]+@(\{domain\}|[A-Za-z0-9.-]+\.[A-Za-z]{2,})$")
HOST = re.compile(r"^[a-z0-9_-]+(\.[a-z0-9_-]+)+$")
UNFINISHED = "[Fill in:"       # marks what to replace in the framework


class Refused(Exception):
    """Something the facilitator can put right. The message is shown to them."""


# --------------------------------------------------------------------------- cleaning
def line(v, limit=200) -> str:
    """One line of text: email headers and names can't hold line breaks."""
    return " ".join(str(v if v is not None else "").split())[:limit]


def text(v, limit=50_000) -> str:
    return str(v if v is not None else "").replace("\r\n", "\n").replace("\x00", "")[:limit]


def ident(v) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", str(v or "")).strip("-")[:40]


def file_name(v) -> str:
    """A name that's safe on the server, in an email and on a Windows file share."""
    s = unicodedata.normalize("NFC", str(v or "").encode("utf-8", "ignore").decode()).replace("\\", "/").split("/")[-1]
    s = re.sub(r'[:*?"<>|\x00-\x1f\x7f]', "_", s).strip(" .")
    stem, ext = os.path.splitext(s)
    return stem[:120] + ext[:40]


def file_path(v) -> str:
    parts = [file_name(p) for p in str(v or "").replace("\\", "/").split("/")]
    return "/".join(p for p in parts if p)


def role_name(v) -> str:
    """Roles become folder names on the file share."""
    return line(re.sub(r'[\\/:*?"<>|]', " ", str(v or "")), 40).strip(" .")


def as_list(v) -> list:
    return list(v) if isinstance(v, (list, tuple)) else [] if v in (None, "") else [v]


def number(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return None if n != n or n < 0 or n > 10_000 else int(n) if n == int(n) else round(n, 2)


def clean_inject(r: dict, i: int) -> dict:
    r = r if isinstance(r, dict) else {}
    out = {"id": ident(r.get("id")) or f"I{i + 1:02d}", "title": line(r.get("title"), 120), "at_min": number(r.get("at_min")),
           "to_roles": [x for x in (role_name(x) for x in as_list(r.get("to_roles"))) if x]}
    if any(x.lower() == "all" for x in out["to_roles"]):
        out["to_roles"] = ["all"]
    body = text(r.get("body"))
    if not body and r.get("body_html"):  # the builder writes plain text only
        body = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?i)<br\s*/?>|</p>", "\n", text(r["body_html"])))).strip()
    drop = []
    for d in as_list(r.get("drop")):
        d = d if isinstance(d, dict) else {"file": d}
        item = {"file": file_path(d.get("file"))}
        if file_name(d.get("as")):
            item["as"] = file_name(d["as"])
        if item["file"]:
            drop.append(item)
    web = []
    for w in as_list(r.get("web")):
        w = w if isinstance(w, dict) else {"site": w}
        action = str(w.get("action") or "deface").strip().lower()
        item = {"site": line(w.get("site"), 120), "action": action if action in WEB_ACTIONS else "deface"}
        if w.get("page") and action in ("deface", "outage"):
            item["page"] = file_path(w["page"])
        web.append(item)
    social = []
    for p in as_list(r.get("social"))[:20]:
        p = p if isinstance(p, dict) else {"text": p}
        site = str(p.get("site") or "").strip().lower()
        item = {"site": site if site in SOCIAL_SITES else "why", "name": line(p.get("name"), 60), "text": text(p.get("text"), 5000).strip()}
        item.update({k: v for k, v in dict({"about": line(p.get("about"), 200)}, **{k: int(number(p.get(k)) or 0) for k in ("likes", "comments", "shares")}).items() if v})
        social.append(item)
    news = []
    for p in as_list(r.get("news"))[:20]:
        p = p if isinstance(p, dict) else {"title": p}
        item = {"title": line(p.get("title"), 200), "category": p.get("category") if p.get("category") in NEWS_SECTIONS else NEWS_SECTIONS[0],
                "summary": line(p.get("summary"), 400), "body": text(p.get("body"), 20_000).strip()}
        if line(p.get("byline"), 100):
            item["byline"] = line(p["byline"], 100)
        news.append(item)
    optional = {
        "from": line(r.get("from"), 120), "to": [a for a in (line(a, 200) for a in as_list(r.get("to"))) if a],
        "subject": line(r.get("subject"), 200), "body": body, "priority": "high" if r.get("priority") == "high" else "",
        "attachments": [p for p in (file_path(p) for p in as_list(r.get("attachments"))) if p], "drop": drop,
        "drop_roles": [x for x in (role_name(x) for x in as_list(r.get("drop_roles"))) if x], "web": web, "social": social, "news": news,
        "notes": text(r.get("notes")), "hold": bool(r.get("hold")),
    }
    return dict(out, **{k: v for k, v in optional.items() if v})


def public_problem(i: dict) -> str:
    """What's missing from an inject's posts and news stories, if anything."""
    for p in i.get("social", []):
        if not p["name"] or not p["text"]:
            return "A social media post needs a name and some text."
        if len(p["text"]) > MAX_POST[p["site"]]:
            return f"A post on {SOCIAL_SITES[p['site']]} can have {MAX_POST[p['site']]} characters, and one has {len(p['text'])}."
    for p in i.get("news", []):
        if not p["title"] or not p["body"]:
            return "A news story needs a headline and some text."
    return ""


def clean(raw) -> dict:
    """An exercise.json with only what the panel knows, in the form it expects."""
    if not isinstance(raw, dict):
        raise Refused("That isn't an exercise.")
    personas = {}
    for key, p in (raw.get("personas") if isinstance(raw.get("personas"), dict) else {}).items():
        p = p if isinstance(p, dict) else {}
        if line(key, 120):
            personas[line(key, 120)] = {"name": line(p.get("name"), 120), "email": line(p.get("email"), 200)}
            if p.get("reporter"):
                personas[line(key, 120)]["reporter"] = True
    injects = [clean_inject(r, i) for i, r in enumerate(as_list(raw.get("injects"))[:300])]
    ids = [i["id"] for i in injects]
    if len(set(ids)) != len(ids):
        raise Refused("Two injects in this exercise have the same id, so it can't be used.")
    return {
        "title": line(raw.get("title"), 120), "sector": line(raw.get("sector"), 60),
        "incident_type": line(raw.get("incident_type"), 60), "duration_min": number(raw.get("duration_min")) or 0,
        "summary": text(raw.get("summary"), 2000), "briefing": text(raw.get("briefing")),
        "roles": list(dict.fromkeys(r for r in (role_name(r) for r in as_list(raw.get("roles"))) if r and r.lower() != "all"))[:40],
        "personas": personas, "injects": injects,
        # The websites it needs, as host names. One that an inject changes counts without being listed.
        "sites": list(dict.fromkeys(h for h in (str(h).strip().lower() for h in as_list(raw.get("sites"))) if HOST.match(h)))[:100],
    }


def clean_slides(raw, title: str) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    slides, seen = [], set()
    for s in as_list(raw.get("slides"))[:400]:
        s = s if isinstance(s, dict) else {}
        sid = ident(s.get("id"))
        if not sid or sid in seen:
            continue
        seen.add(sid)
        out = {"id": sid, "title": line(s.get("title"), 200), "body": text(s.get("body"), 4000),
               "layout": s.get("layout") if s.get("layout") in LAYOUTS else "bullets"}
        if s.get("animation") in ANIMATIONS:
            out["animation"] = s["animation"]
        if s.get("notes"):
            out["notes"] = text(s["notes"], 4000)
        if s.get("image_file"):
            out["image_file"] = file_path(s["image_file"])
        if s.get("auto"):  # the builder words this slide itself, from the inject's roles
            out["auto"] = True
        slides.append(out)
    return {"name": line(raw.get("name"), 120) or title, "theme": raw.get("theme") if raw.get("theme") in THEMES else "midnight",
            "transition": raw.get("transition") if raw.get("transition") in ("none", "fade", "slide", "zoom") else "fade", "slides": slides}


# --------------------------------------------------------------------------- the builder
class Builder:
    def __init__(self, panel):
        self.panel = panel

    # ---- folders and files
    def root(self) -> Path:
        return self.panel.local_path(self.panel.cfg["exercises_dir"])

    def folder(self, ex_id: str, change: bool = False) -> Path:
        ex = self.panel.exercises.get(str(ex_id))
        if not ex:
            raise Refused("That exercise isn't on this server any more.")
        if change:
            if not ex["made_here"]:
                raise Refused("This exercise came with RIPPLE. Make a copy, and change that.")
            if self.running(ex["id"]):
                raise Refused("This exercise is running. End it before you change it.")
        return Path(ex["path"])

    def running(self, ex_id: str) -> bool:
        st = self.panel.state
        return st.get("active_exercise") == ex_id and st["clock"]["status"] in ("running", "paused")

    @staticmethod
    def files(folder: Path) -> list:
        out = []
        for p in sorted(folder.rglob("*")):
            rel = p.relative_to(folder)
            if p.is_symlink() or not p.is_file() or str(rel) in ("exercise.json", "slides.json") or any(x.startswith(".") for x in rel.parts):
                continue
            out.append({"path": rel.as_posix(), "size": p.stat().st_size})
        return out

    def file(self, ex_id: str, rel: str) -> Path:
        folder = self.folder(ex_id)
        if rel not in [f["path"] for f in self.files(folder)]:
            raise Refused("That file isn't in this exercise.")
        return folder / rel

    @staticmethod
    def write(path: Path, data: bytes) -> None:
        tmp = path.with_name(f".{secrets.token_hex(6)}.tmp")
        try:
            with open(tmp, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def write_pack(self, folder: Path, ex: dict, deck: dict, draft: bool) -> None:
        ex = dict({"made_here": True, "draft": draft}, **ex)
        self.write(folder / "slides.json", (json.dumps(deck, indent=2, ensure_ascii=False) + "\n").encode())
        self.write(folder / "exercise.json", (json.dumps(ex, indent=2, ensure_ascii=False) + "\n").encode())

    @staticmethod
    def read_json(path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (ValueError, OSError, RecursionError):
            raise Refused(f"{path.name} in this exercise can't be read.")

    @staticmethod
    def revision(folder: Path) -> str:
        h = hashlib.sha256()
        for n in ("exercise.json", "slides.json"):
            h.update((folder / n).read_bytes() if (folder / n).exists() else b"-")
        return h.hexdigest()[:16]

    def add_pack(self, title: str, fill) -> str:
        """A new folder, complete before anyone can see it. The name can't clash with one RIPPLE ships later."""
        root = self.root()
        name = "my-" + (re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", title).lower()).strip("-")[:36].strip("-") or "exercise")
        tmp = root / f".new-{secrets.token_hex(6)}"
        tmp.mkdir(parents=True)
        try:
            fill(tmp)
            with self.panel.lock:
                ex_id, n = name, 2
                while (root / ex_id).exists():
                    ex_id, n = f"{name}-{n}", n + 1
                tmp.rename(root / ex_id)
                self.panel.load_exercises()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return ex_id

    # ---- what the browser asks for
    def open(self, ex_id: str) -> dict:
        folder = self.folder(ex_id)
        raw = self.read_json(folder / "exercise.json")
        ex = clean(raw)
        deck = clean_slides(self.read_json(folder / "slides.json"), ex["title"])
        return {"ok": True, "id": ex_id, "made_here": self.panel.exercises[ex_id]["made_here"], "draft": bool(raw.get("draft")),
                "revision": self.revision(folder), "exercise": ex, "slides": deck, "files": self.files(folder), "running": self.running(ex_id),
                "limits": {"files": MAX_FILES_TOTAL, "slide_image": MAX_SLIDE_IMAGE}}

    def create(self, d: dict) -> dict:
        title, start = line(d.get("title"), 120), d.get("start")
        if not title:
            raise Refused("Give the exercise a name.")
        if start == "copy":
            source = self.folder(d.get("from"))
        elif start == "framework":
            source = BASE / "exercise_template"
        else:
            source = None
        ex = clean(self.read_json(source / "exercise.json") if source else {"duration_min": 60})
        deck = clean_slides(self.read_json(source / "slides.json") if source else {"slides": [
            {"id": "start", "title": title, "body": "We'll start soon", "layout": "title"},
            {"id": "debrief", "title": "The exercise has ended", "body": "What went well?\nWhat surprised you?\nWhat will you change?"}]}, title)
        if start == "framework":
            org = line(d.get("organisation"), 80) or "your organisation"
            names = {"{organisation}": org, "{title}": title}
            ex, deck = (self.fill_in(v, names) for v in (ex, deck))
        if start == "copy" and deck["slides"] and deck["slides"][0]["title"] in (ex["title"], deck["name"]):
            deck["slides"][0]["title"] = title  # the opening slide carries the exercise's name
        ex["title"] = deck["name"] = title
        for key in ("sector", "incident_type"):
            if start != "copy" or line(d.get(key)):
                ex[key] = line(d.get(key), 60)

        def fill(folder):
            for f in self.files(source) if source else []:
                (folder / f["path"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / f["path"], folder / f["path"])
            self.write_pack(folder, ex, deck, draft=True)

        ex_id = self.add_pack(title, fill)
        self.panel.log("info", f"Exercise created: {title}")
        self.panel.save_state()
        return {"ok": True, "id": ex_id}

    @classmethod
    def fill_in(cls, v, names: dict):
        if isinstance(v, str):
            for k, name in names.items():
                v = v.replace(k, name)
            return v
        if isinstance(v, dict):
            return {k: cls.fill_in(x, names) for k, x in v.items()}
        return [cls.fill_in(x, names) for x in v] if isinstance(v, list) else v

    def save(self, d: dict) -> dict:
        P = self.panel
        with P.lock:
            ex_id = d.get("id")
            folder = self.folder(ex_id, change=True)
            if d.get("revision") != self.revision(folder):
                raise Refused("Someone else has saved this exercise since you opened it. Close it and open it again to see their changes.")
            ex = clean(d.get("exercise"))
            if not ex["title"]:
                raise Refused("Give the exercise a name.")
            deck = clean_slides(d.get("slides"), ex["title"])
            old = P.exercises[ex_id]["slides"]
            found = self.check(folder, ex, deck)
            draft = not d.get("ready") or bool(found["problems"])
            self.write_pack(folder, ex, deck, draft)
            P.load_exercises()
            if P.exercises[ex_id]["slides"] != old:
                P.slides_changed(P.exercises[ex_id])
            selected = P.state.get("active_exercise") == ex_id
            if selected and draft:
                P.state["active_exercise"] = None
                P.log("info", f"{ex['title']} is a draft again, so it's no longer selected")
            P.log("info", f"Exercise saved: {ex['title']}{' (draft)' if draft else ''}")
            P.save_state()
            revision = self.revision(folder)
        if selected and not draft:
            P.exercise_changed()
        return {"ok": True, "draft": draft, "revision": revision, "deselected": selected and draft, **found}

    def check_unsaved(self, d: dict) -> dict:
        folder, ex = self.folder(d.get("id")), clean(d.get("exercise"))
        return {"ok": True, **self.check(folder, ex, clean_slides(d.get("slides"), ex["title"]))}

    def delete(self, ex_id: str) -> dict:
        P = self.panel
        with P.lock:
            folder = self.folder(ex_id, change=True)
            title = P.exercises[ex_id]["title"]
            if P.state.get("active_exercise") == ex_id:
                P.state["active_exercise"] = None
            if P.exercises[ex_id]["slides"]:
                P.slides_changed(P.exercises[ex_id])
            shutil.rmtree(folder)
            P.load_exercises()
            P.log("info", f"Exercise deleted: {title}")
            P.save_state()
        return {"ok": True}

    def add_file(self, ex_id: str, name: str, data: bytes) -> dict:
        name = file_name(name)
        if not name:
            raise Refused("That file needs a name.")
        with self.panel.lock:
            folder = self.folder(ex_id, change=True)
            rel = f"files/{name}"
            others = [f for f in self.files(folder) if f["path"] != rel]
            if sum(f["size"] for f in others) + len(data) > MAX_FILES_TOTAL:
                raise Refused(f"There isn't room for {name}. One exercise can hold {MAX_FILES_TOTAL // MB} MB of files.")
            if len(others) >= MAX_FILES:
                raise Refused(f"One exercise can hold {MAX_FILES} files.")
            if shutil.disk_usage(folder).free < len(data) + 200 * MB:
                raise Refused("The server's disk is almost full, so the file wasn't added.")
            (folder / "files").mkdir(exist_ok=True)
            self.write(folder / rel, data)
            self.file_changed(ex_id, rel)
        return {"ok": True, "path": rel, "files": self.files(folder)}

    def remove_file(self, ex_id: str, rel: str) -> dict:
        with self.panel.lock:
            folder = self.folder(ex_id, change=True)
            self.file(ex_id, rel).unlink()
            self.file_changed(ex_id, rel)
        return {"ok": True, "files": self.files(folder)}

    def file_changed(self, ex_id: str, rel: str) -> None:
        self.panel.load_exercises()  # its warnings name missing files
        ex = self.panel.exercises[ex_id]
        if any(s.get("image_file") == rel for s in (ex["slides"] or {}).get("slides", [])):
            self.panel.slides_changed(ex)
            self.panel.save_state()

    # ---- sharing
    def export(self, ex_id: str):
        folder = self.folder(ex_id)
        raw = self.read_json(folder / "exercise.json")
        for mark in ("made_here", "draft"):
            raw.pop(mark, None)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("exercise.json", json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
            if (folder / "slides.json").exists():
                z.write(folder / "slides.json", "slides.json")
            for f in self.files(folder):
                z.write(folder / f["path"], f["path"])
        return re.sub(r"^my-", "", ex_id) + ".ripple.zip", out.getvalue()

    def add_from_file(self, data: bytes) -> dict:
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            names = [i for i in z.infolist() if not i.is_dir() and "__MACOSX" not in i.filename
                     and not any(p.startswith(".") for p in i.filename.replace("\\", "/").split("/"))]
        except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
            raise Refused("That isn't an exercise file. Choose a file ending in .ripple.zip.")
        # Someone may have zipped the folder itself, so look one level down too
        tops = sorted((i.filename for i in names if re.fullmatch(r"([^/]+/)?exercise\.json", i.filename)), key=len)
        if not tops:
            raise Refused("There is no exercise in that file.")
        prefix = tops[0][:-len("exercise.json")]
        names = [i for i in names if i.filename.startswith(prefix)]
        if len(names) > MAX_FILES + 2:
            raise Refused(f"One exercise can hold {MAX_FILES} files.")

        def read(info, limit):
            # The sizes in a zip can lie, so count what comes out
            try:
                with z.open(info) as f:
                    got = f.read(limit + 1)
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, ValueError, zipfile.zlib.error):
                raise Refused(f"{info.filename} in that file is damaged or locked with a password.")
            if len(got) > limit:
                raise Refused(f"That exercise is too big. One exercise can hold {MAX_FILES_TOTAL // MB} MB of files.")
            return got

        def read_text(name):
            info = next((i for i in names if i.filename == prefix + name), None)
            try:
                return json.loads(read(info, MAX_TEXT).decode("utf-8-sig")) if info else {}
            except (ValueError, RecursionError):
                raise Refused(f"{name} in that file can't be read.")

        ex = clean(read_text("exercise.json"))
        ex["title"] = ex["title"] or "Untitled exercise"
        deck = clean_slides(read_text("slides.json"), ex["title"])
        taken = {e["title"].lower() for e in self.panel.exercises.values()}
        base, n = ex["title"], 2
        while ex["title"].lower() in taken:
            ex["title"], n = f"{base} ({n})", n + 1
        if shutil.disk_usage(self.root()).free < MAX_FILES_TOTAL + 200 * MB:
            raise Refused("The server's disk is almost full, so the exercise wasn't added.")
        found = {}

        def fill(folder):
            left = MAX_FILES_TOTAL
            for info in names:
                rel = file_path(info.filename[len(prefix):])
                if not rel or rel in ("exercise.json", "slides.json"):
                    continue
                content = read(info, left)
                left -= len(content)
                try:
                    (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                    (folder / rel).write_bytes(content)
                except OSError:
                    raise Refused(f"{rel} in that file has a name this server can't use.")
            found.update(self.check(folder, ex, deck))
            self.write_pack(folder, ex, deck, draft=bool(found["problems"]))

        ex_id = self.add_pack(ex["title"], fill)
        self.panel.log("info", f"Exercise added from a file: {ex['title']}")
        self.panel.save_state()
        return {"ok": True, "id": ex_id, "title": ex["title"], "draft": bool(found["problems"])}

    # ---- the check
    def check(self, folder: Path, ex: dict, deck: dict) -> dict:
        """What stops the exercise being used, and what would make it better."""
        problems, advice = [], []
        size = {f["path"]: f["size"] for f in self.files(folder)}
        injects, roles = ex["injects"], {r.lower() for r in ex["roles"]}

        def problem(msg, step, inject=None):
            problems.append({"text": msg, "step": step, "inject": inject})

        def suggest(msg, step, inject=None):
            advice.append({"text": msg, "step": step, "inject": inject})

        if not ex["roles"]:
            problem("Add at least one role, so messages have someone to go to.", "people")
        if not injects:
            problem("Add at least one inject.", "timeline")
        if not ex["duration_min"]:
            problem("Say how many minutes the exercise takes.", "about")
        if UNFINISHED in ex["summary"] + ex["briefing"]:
            problem("The summary or briefing still has [Fill in: …] in it.", "about")
        for key, p in ex["personas"].items():
            if not p["name"]:
                problem(f"A character ({p['email'] or key}) has no name.", "people")
            if not ADDRESS.match(p["email"]):
                problem(f"{p['name'] or key} needs an email address, such as name@example.org.", "people")
        for i in injects:
            name, at = f"“{i['title'] or i['id']}”", i["id"]
            email = i.get("subject") or i.get("body")
            if not i["title"]:
                problem(f"Inject {i['id']} has no name.", "timeline", at)
            if UNFINISHED in json.dumps(i, ensure_ascii=False):
                problem(f"{name} still has [Fill in: …] in it.", "timeline", at)
            if email and not (i.get("subject") and i.get("body", "").strip()):
                problem(f"The email in {name} needs both a subject and a message.", "timeline", at)
            if i.get("attachments") and not email:
                problem(f"{name} has attachments but no email to send them with.", "timeline", at)
            if (email and not i["to_roles"] and not i.get("to")) or (i.get("drop") and not i["to_roles"] and not i.get("drop_roles")):
                problem(f"Choose who gets {name}.", "timeline", at)
            unknown = [r for r in i["to_roles"] + i.get("drop_roles", []) if r.lower() not in roles | {"all"}]
            if unknown:
                problem(f"{name} goes to {', '.join(unknown)}, which isn't a role in this exercise.", "timeline", at)
            if email and i.get("from") and i["from"] not in ex["personas"] and not ADDRESS.match(i["from"]):
                problem(f"Choose who {name} comes from.", "timeline", at)
            for a in i.get("to", []):
                if not ADDRESS.match(a):
                    problem(f"“{a}” in {name} isn't an email address.", "timeline", at)
            for f in dict.fromkeys(i.get("attachments", []) + [d["file"] for d in i.get("drop", [])] + [w["page"] for w in i.get("web", []) if w.get("page")]):
                if f not in size:
                    problem(f"{name} uses {f.split('/')[-1]}, which isn't in this exercise's files.", "timeline", at)
            if sum(size.get(f, 0) for f in i.get("attachments", [])) > MAX_ATTACHED:
                problem(f"The attachments in {name} are too big to email ({MAX_ATTACHED // MB} MB at most). Put them in the file share instead.", "timeline", at)
            if any(not w["site"] for w in i.get("web", [])):
                problem(f"Choose which website {name} changes.", "timeline", at)
            if public_problem(i):
                problem(f"{name}: {public_problem(i)}", "timeline", at)
            if i["at_min"] is not None and ex["duration_min"] and i["at_min"] > ex["duration_min"]:
                suggest(f"{name} is sent after the exercise's planned end.", "timeline", at)
            if not i.get("notes"):
                suggest(f"{name} has no facilitator notes. Say what to watch for.", "timeline", at)
        images = 0
        for s in deck["slides"]:
            f = s.get("image_file")
            if UNFINISHED in s["title"] + s["body"]:
                problem(f"The slide “{s['title']}” still has [Fill in: …] in it.", "slides")
            if f:
                images += size.get(f, 0)
                if f not in size or Path(f).suffix.lower() not in IMAGE_TYPES or size[f] > MAX_SLIDE_IMAGE:
                    problem(f"The picture on the slide “{s['title']}” is missing, bigger than 3 MB, or not a PNG, JPEG, GIF or WebP.", "slides")
        if images > MAX_SLIDE_IMAGES:
            problem("The pictures on the slides are too big together. Use smaller ones, up to 20 MB in all.", "slides")

        # A website that isn't on this server fails when it's sent, but the exercise may be meant for another one
        sites = {s["id"]: s for s in self.panel.known_sites()}
        for i in injects:
            for w in i.get("web", []):
                if w["site"] and (w["site"] not in sites or sites[w["site"]]["protected"]):
                    suggest(f"“{i['title']}” changes {w['site']}, which this server doesn't have or won't let exercises change.", "timeline", i["id"])
        wc = str(self.panel.cfg.get("white_cell_address", "")).lower()
        for p in ex["personas"].values():
            if wc and p["email"].replace("{domain}", self.panel.cfg["mail_domain"]).lower() == wc:
                suggest(f"{p['name']} has the facilitator's own address. Give them a different one.", "people")
        for r in ex["roles"]:
            if injects and not any(r in i["to_roles"] for i in injects):
                suggest(f"{r} gets nothing of their own, only what everyone gets.", "timeline")
        if injects:
            words = " ".join(f"{i['title']} {i.get('subject', '')} {i.get('body', '')} {i.get('notes', '')}" for i in injects).lower()
            reporters = {k for k, p in ex["personas"].items() if p.get("reporter") or k in ("media", "tv", "radio")}
            if not any(i.get("from") in reporters for i in injects):
                suggest("Nobody from the media gets in touch. Add a journalist, and an inject from them.", "timeline")
            if "situation report" not in words and "sitrep" not in words:
                suggest("Nobody asks for a situation report. It's a good way to make the team work together.", "timeline")
            if not re.search(r"statement|public|customers|spokes|announce", words):
                suggest("Nothing asks the team to tell the public or customers anything. Add some crisis communication.", "timeline")
            if not any(i.get("social") or i.get("news") for i in injects):
                suggest("Nothing happens on social media or in the news. Add a post from someone affected, or a news story.", "timeline")
        slides = {s["id"]: s for s in deck["slides"]}
        for i in injects:
            s = slides.get(i["id"])
            if s and i["to_roles"] != ["all"] and i.get("subject") and i["subject"].lower() in f"{s['title']} {s['body']}".lower():
                suggest(f"Everyone sees the slide for “{i['title']}”, and it repeats a private message.", "timeline", i["id"])
        return {"problems": problems, "advice": advice}
