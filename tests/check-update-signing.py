#!/usr/bin/env python3
"""That only a genuine, complete update is accepted. Makes small ones with the image builder's own scripts and a key that's thrown
away, changes them in the ways someone might, and asks ripple-care about each. Changes nothing on this computer.

    python3 tests/check-update-signing.py
"""
import importlib.machinery, importlib.util, io, os, pathlib, shutil, subprocess, sys, tarfile, tempfile

P = pathlib.Path
LIB = P(__file__).resolve().parent.parent / "platform-build/images/lib"
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("care", str(LIB.parent.parent / "provision/config/bin/ripple-care"))
care = importlib.util.module_from_spec(importlib.util.spec_from_loader("care", loader))
loader.exec_module(care)
TMP = P(tempfile.mkdtemp())
failed = 0


def check(name, good, detail=""):
    global failed
    failed += not good
    print("PASS" if good else "FAIL", name, "" if good else f"-> {detail}")


def make_key():
    return subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"], check=True, capture_output=True, text=True).stdout


# A small stand-in for the installer, with the real common.sh, and empty downloads
source, downloads = TMP / "provision", TMP / "downloads"
shutil.copytree(LIB.parent.parent / "provision/config", source / "config")
(source / "scripts").mkdir()
(source / "scripts/00-base.sh").write_text("echo hello\n")
downloads.mkdir()
settings = {k: v for k, v in (x.split("#")[0].strip().split("=", 1) for x in (LIB.parent / "defaults.env").read_text().splitlines() if "=" in x and x[0] != "#")}
for n in ("wp-cli.phar", "wordpress-latest.tar.gz", f"roundcubemail-{settings['ROUNDCUBE_VERSION']}-complete.tar.gz", f"CyberChef_v{settings['CYBERCHEF_VERSION']}.zip"):
    (downloads / n).write_text(n)


def make(key, ok=True):
    env = dict(os.environ, **settings, RIPPLE_VERSION="2099.01.01-1", RIPPLE_GIT_SHA="abc")
    env.pop("RIPPLE_SIGNING_KEY", None)
    if key:
        env["RIPPLE_SIGNING_KEY"] = key
    r = subprocess.run(["bash", LIB / "build-update.sh", source, downloads, TMP], env=env, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(r.stderr)
    check("the key isn't in what the build prints", not key or key.splitlines()[len(key.splitlines()) // 2] not in r.stdout + r.stderr)
    return (TMP / "ripple-2099.01.01-1.ripple-update").read_bytes() if ok else r


def changed(raw, change):
    """The same update with its files changed. change gets {name: contents}, and may return more members to add."""
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        files = {m.name: t.extractfile(m).read() for m in t if m.isfile()}
    more = change(files) or []
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        first = [n for n in ("ripple/SHA256SUMS", "ripple/SHA256SUMS.sig", "ripple/VERSION", "ripple/build.env", "ripple/provision/config/packages.list") if n in files]
        for n in first + [n for n in files if n not in first]:
            m = tarfile.TarInfo(n)
            m.size = len(files[n])
            t.addfile(m, io.BytesIO(files[n]))
        for m, data in more:
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))
    return out.getvalue()


def answer(raw):
    """(what the panel is told, whether ripple-care then installs it), without the checks that need a real server."""
    f = TMP / "x.ripple-update"
    f.write_bytes(raw)
    care.version = lambda: "2026.01.01-1"
    told = care.describe(f)["problem"]
    new = TMP / "new"
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    with tarfile.open(f) as t:
        t.extractall(new, filter="fully_trusted")
    try:
        care.check_all(new / "ripple")
        return told, ""
    except care.Refused as e:
        return told, str(e)


def refused(name, raw, told=None, why=None):
    a = answer(raw)
    check(name, a[1] and (why is None or a[1] == why) and (told is None or a[0] == told), a)


def text(name, more):
    def change(files):
        files["ripple/" + name] += more
    return change


ours, theirs = make_key(), make_key()
good, unsigned, other = make(ours), make(None), make(theirs)
fine = "This server was set up before"   # what a computer without RIPPLE says about an update that has nothing wrong with it
elsewhere = ("This version runs on a different release", fine)

print("--- a server that has the key")
care.KEY = TMP / "key.pem"
care.KEY.write_text(subprocess.run(["openssl", "pkey", "-pubout"], input=ours, check=True, capture_output=True, text=True).stdout)
a = answer(good)
check("a genuine update is accepted", a[0].startswith(elsewhere) and not a[1], a)
with tarfile.open(fileobj=io.BytesIO(good)) as t:
    check("the key's public half goes with it", t.extractfile("ripple/provision/config/update-key.pem").read().decode() == care.KEY.read_text())
    check("and its private half doesn't", not any(b"PRIVATE KEY" in t.extractfile(m).read() for m in t if m.isfile()))
G, C = care.NOT_GENUINE, care.CHANGED
refused("one that isn't signed is refused", unsigned, G, G)
refused("one signed by someone else is refused", other, G, G)
refused("one with a script changed is refused", changed(good, text("provision/scripts/00-base.sh", b"rm -rf /\n")), None, C)
refused("one with its version changed is refused at once", changed(good, lambda f: f.update({"ripple/VERSION": f["ripple/VERSION"].replace(b"2099", b"2100")})), C, C)
refused("one with its list changed is refused at once", changed(good, text("SHA256SUMS", b"0" * 64 + b"  provision/scripts/99-more.sh\n")), G, G)
refused("one with a file added is refused", changed(good, lambda f: f.update({"ripple/provision/scripts/99-more.sh": b"echo bad\n"})), None, C)
refused("one with a file missing is refused", changed(good, lambda f: f.pop("ripple/provision/scripts/00-base.sh") and None), None, C)
refused("one with a second copy of a file is refused", changed(good, lambda f: [(tarfile.TarInfo("ripple/provision/scripts/00-base.sh"), b"echo bad\n")]), None, C)
refused("one with a nonsense signature is refused", changed(good, lambda f: f.update({"ripple/SHA256SUMS.sig": b"not base64!"})), G, G)


def link(files):
    m = tarfile.TarInfo("ripple/provision/scripts/99-link.sh")
    m.type, m.linkname = tarfile.SYMTYPE, "/etc/hostname"
    return [(m, b"")]


refused("one with a link in it is refused", changed(good, link), None, C)

print("--- a server that has never had a signed version")
care.KEY = TMP / "none.pem"
for name, raw in (("one that isn't signed", unsigned), ("a signed one", good)):
    a = answer(raw)
    check(f"{name} is accepted", a[0].startswith(elsewhere) and not a[1], a)
check("the panel is told it can't be checked", care.describe(TMP / "x.ripple-update")["checked"] is False)
refused("a damaged one is still refused", changed(good, text("provision/scripts/00-base.sh", b"?")), None, C)
a = answer(changed(unsigned, lambda f: f.pop("ripple/SHA256SUMS") and None))
check("one from before there was a list is accepted", a[0].startswith(elsewhere) and not a[1], a)

print("--- building")
r = make("nonsense", ok=False)
check("a key that isn't one stops the build", r.returncode and "isn't a private key" in r.stderr, r.stderr)
shutil.copy(TMP / "key.pem", source / "config/update-key.pem")
check("the wrong key for the one in the repository stops it too", make(theirs, ok=False).returncode)
check("the right one doesn't", make(ours))

print("--- downloads")
common = f'set -euo pipefail; source "{LIB.parent.parent}/provision/config/lib/common.sh"; '
(TMP / "file").write_text("hello\n")
SUM = "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03"


def fetch(dest, checksum, **env):
    return subprocess.run(["bash", "-c", common + 'fetch "$1" "$2" "$3"', "bash", f"file://{TMP}/file", TMP / dest, checksum], capture_output=True, text=True, env=dict(os.environ, **env))


check("a download that matches is kept", fetch("a", SUM).returncode == 0 and (TMP / "a").read_text() == "hello\n")
r = fetch("b", "0" * 64)
check("one that doesn't isn't", r.returncode and not list(TMP.glob("b*")) and SUM in r.stderr, r.stderr)
check("one without a checksum isn't downloaded", fetch("c", "").returncode and not (TMP / "c").exists())
(TMP / "d").write_text("an older version")
check("offline, the wrong file isn't used", fetch("d", SUM, RIPPLE_OFFLINE="1").returncode)
check("online, it's replaced", fetch("d", SUM).returncode == 0 and (TMP / "d").read_text() == "hello\n")

shutil.rmtree(TMP)
print("\nAll passed." if not failed else f"\n{failed} failed.")
sys.exit(failed > 0)
