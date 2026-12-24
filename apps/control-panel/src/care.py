"""Backups, restoring them, and updating RIPPLE: the control panel's side.

ripple-care (care_command) does the work, in a service of its own, because a restore and an update both stop this
panel for a while. What it's doing is in its status file, which outlasts the panel's restart.
"""
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

DATA = Path("/var/lib/ripple")
KINDS = {".ripple-backup": "backups", ".ripple-update": "updates"}
UNIT = "ripple-care"
JOBS = {"backup": "Making a backup", "restore": "Restoring a backup", "update": "Updating RIPPLE", "copy": "Copying a backup"}
CHUNK = 1024 * 1024


class CareProblem(Exception):
    """Told to the facilitator as it is."""


class Care:
    def __init__(self, panel, data: Path = DATA):
        self.panel, self.data = panel, data
        self._busy = (0.0, False)

    def on(self) -> bool:
        return bool(self.panel.cfg.get("care_command")) and not self.panel.cli_dry

    def folder(self, suffix: str) -> Path:
        return self.data / KINDS[suffix]

    # ---- what's happening
    def running(self) -> bool:
        """Whether its service is at work. Asked often, so the answer is kept for a second."""
        if not self.on():
            return False
        if time.monotonic() - self._busy[0] > 1:
            states = subprocess.run(["systemctl", "is-active", UNIT, f"{UNIT}-resume"], capture_output=True, text=True).stdout.split()
            self._busy = (time.monotonic(), any(s in ("active", "activating", "deactivating") for s in states))
        return self._busy[1]

    def last(self) -> dict:
        try:
            return json.loads((self.data / "care/status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def brief(self) -> dict:
        """The job that's running or the last one, unless the facilitator has seen how it ended."""
        if not self.on():
            return {}
        last, busy = self.last(), self.running()
        if not last:
            return {}
        out = {k: last.get(k, "") for k in ("job", "state", "step", "message", "started", "ended", "file")}
        if out["state"] == "working" and not busy and time.time() - last["started"] > 5:
            out.update(state="failed", ended=last["started"], message="It was cut off before it changed anything, perhaps by the power. Try again.")
        out.update(busy=busy or out["state"] == "working", title=JOBS.get(out["job"], ""))
        out["seen"] = self.panel.state.get("care_seen") == out["started"]
        return out

    def progress(self) -> dict:
        """For the page before anyone has signed in, so it says no more than what's being done."""
        b = self.brief()
        return {k: b[k] for k in ("title", "step", "started")} if b.get("busy") else {}

    # ---- asking ripple-care
    def ask(self, *args) -> object:
        if not self.on():
            raise CareProblem("Backups and updates only work on an installed RIPPLE server.")
        try:
            r = subprocess.run(shlex.split(self.panel.cfg["care_command"]) + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.SubprocessError) as e:
            raise CareProblem(f"The server couldn't do that. ({type(e).__name__})")
        try:
            if r.returncode == 0:
                return json.loads(r.stdout)
        except ValueError:
            pass
        raise CareProblem((r.stderr.strip().splitlines() or ["The server couldn't do that."])[-1][:300])

    def overview(self) -> dict:
        return dict(self.ask("info"), ok=True)

    # ---- doing things
    def why_not(self, do: str) -> str:
        """Why this can't start now, in plain words."""
        P = self.panel
        clock = P.state["clock"]["status"]
        if self.running():
            return "A backup, restore or update is already running."
        if clock == "running" or clock == "paused" and do in ("restore", "update"):
            return "End the exercise first." if do in ("restore", "update") else "Pause or end the exercise first."
        if P.state["team_setup"]["status"] == "working" and do != "copy":
            return "The exercise's websites are still being made. Try again in a minute."
        if do == "update" and any(s.get("status", "normal") != "normal" for s in P.state["site_state"].values()):
            return "The last exercise left some websites defaced or down. Use the Reset tab first."
        return ""

    def path(self, name) -> Path:
        """A backup or an update that's on this server. Never a path from the browser."""
        f = Path(str(name))
        if f.suffix in KINDS and f.name == str(name) and (self.folder(f.suffix) / f.name).is_file():
            return self.folder(f.suffix) / f.name
        raise CareProblem("That file isn't on this server any more.")

    def change(self, d: dict) -> dict:
        do = d.get("do")
        if do == "seen":
            with self.panel.lock:
                self.panel.state["care_seen"] = self.last().get("started")
                self.panel.save_state()
            return {"ok": True}
        if do == "look":
            return {"ok": True, "sticks": self.ask("usb")}
        if do == "delete":
            f = self.path(d.get("file"))
            if self.running():
                raise CareProblem("Wait until the backup, restore or update has finished.")
            f.unlink()
            self.panel.log("info", f"Deleted {f.name}")
            return self.overview()
        if do not in JOBS:
            raise CareProblem("Choose what to do.")
        problem = self.why_not(do)
        if problem:
            raise CareProblem(problem)
        args = []
        if do in ("restore", "update"):
            stick = re.fullmatch(r"usb:/dev/\w+:[^\0]+", str(d.get("file")))
            args = [stick[0] if stick else str(self.path(d.get("file")))]
            about = self.ask("check", *args)
            if about["problem"] or about["kind"] != ("backup" if do == "restore" else "update"):
                raise CareProblem(about["problem"] or "That's the wrong kind of file.")
        if do == "copy":
            if not re.fullmatch(r"/dev/\w+", str(d.get("device"))):
                raise CareProblem("Choose a USB stick.")
            args = [self.path(d.get("file")).name, d["device"]]
        self.start(do, args)
        return {"ok": True}

    def start(self, do: str, args: list) -> None:
        self.panel.log("info", JOBS[do])
        self.panel.save_state()
        before = self.last().get("started")
        subprocess.run(["systemctl", "reset-failed", UNIT], capture_output=True)
        r = subprocess.run(["systemd-run", "--quiet", "--collect", f"--unit={UNIT}", *shlex.split(self.panel.cfg["care_command"]), do, *args], capture_output=True, text=True)
        if r.returncode:
            raise CareProblem("It couldn't be started. " + r.stderr.strip()[-200:])
        self._busy = (time.monotonic(), True)
        for _ in range(50):  # so that the next look at its status is about this job and not the last
            if self.last().get("started") != before:
                break
            time.sleep(.1)

    # ---- files to and from the facilitator's computer
    def receive(self, name: str, size: int, stream) -> dict:
        """Saves an upload a piece at a time, because a backup can be bigger than the memory."""
        name = re.sub(r"[^\w. ()+-]", "_", Path(name.replace("\\", "/")).name).lstrip(".")
        suffix = Path(name).suffix
        if suffix not in KINDS:
            raise CareProblem("Choose a file that ends in .ripple-backup or .ripple-update.")
        folder = self.folder(suffix)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        for old in folder.glob("*.upload"):  # one that was cut off
            if time.time() - old.stat().st_mtime > 600:
                old.unlink()
        if size <= 0 or shutil.disk_usage(folder).free < size + 500 * CHUNK:
            raise CareProblem("There isn't enough free space on this server for that file. Delete old backups, then try again.")
        part = folder / f"{name}.{time.time_ns()}.upload"
        try:
            with open(part, "wb") as f:
                part.chmod(0o600)
                left = size
                while left:
                    piece = stream.read(min(CHUNK, left))
                    if not piece:
                        raise CareProblem("The upload was cut off. Try again.")
                    f.write(piece)
                    left -= len(piece)
            final = folder / name
            n = 2
            while suffix == ".ripple-backup" and final.exists() and final.stat().st_size != size:  # never over another backup
                final, n = folder / f"{Path(name).stem} ({n}){suffix}", n + 1
            part.replace(final)
        finally:
            part.unlink(missing_ok=True)
        about = self.ask("check", str(final))
        if about["problem"] and not about["version"] or suffix == ".ripple-update" and about["problem"]:
            final.unlink()  # no use to anyone
        return dict(about, ok=True, file=final.name)
