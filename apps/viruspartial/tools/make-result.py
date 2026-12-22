#!/usr/bin/env python3
"""Write a VirusPartial result for an exercise file. Standard library only.

  make-result.py SAMPLE --flagged 21 --label "Trojan.Kestrel" [options]
  make-result.py --check            check every result in the results folder

Works out the file's hashes and size, spreads the verdicts over the made-up
engines, and writes results/<sha256>.json plus short MD5 and SHA-1 pointers.
Open the .json afterwards to add behaviour, network entries and comments.
Running it again on the same file keeps anything you've written by hand.
"""
import argparse, hashlib, json, pathlib, random, re, sys

RESULTS = pathlib.Path(__file__).resolve().parent.parent / "site" / "results"
# Invented names. Never use real antivirus brands.
ENGINES = ["Aegisline", "Baltrum", "Brackenfold", "Cinderwall", "Corvane", "Dunlinscan", "Ebbtide AV", "Fernlock",
           "Gannetry", "Halyard Scan", "Ironmoss", "Kestavar", "Lanternfin", "Marrowgate", "Nightjarre", "Ostlery",
           "Peatguard", "Quillonex", "Rookwatch", "Saltmarsh AV", "Stoatline", "Tarnfield", "Thrumcap", "Umberlock",
           "Vetchley", "Wharfinger", "Yarrowseal", "Zephyrine"]
VERDICTS = {"malicious", "suspicious", "clean", "unsupported"}
HEX = re.compile(r"^[0-9a-f]+$")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def make(a):
    raw = pathlib.Path(a.sample).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    md5 = hashlib.md5(raw, usedforsecurity=False).hexdigest()
    sha1 = hashlib.sha1(raw, usedforsecurity=False).hexdigest()
    if a.flagged + a.suspicious + a.unsupported > len(ENGINES):
        sys.exit(f"There are only {len(ENGINES)} engines.")
    out = a.out / f"{sha}.json"
    d = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    order = random.Random(sha).sample(ENGINES, len(ENGINES))  # same file, same spread
    labels = a.label or ["Malicious file"]
    engines = []
    for i, name in enumerate(order):
        if i < a.flagged:
            e = {"name": name, "verdict": "malicious", "label": labels[i % len(labels)]}
        elif i < a.flagged + a.suspicious:
            e = {"name": name, "verdict": "suspicious", "label": a.suspicious_label}
        elif i < a.flagged + a.suspicious + a.unsupported:
            e = {"name": name, "verdict": "unsupported"}
        else:
            e = {"name": name, "verdict": "clean"}
        engines.append(e)
    d.update(sha256=sha, sha1=sha1, md5=md5, size=len(raw), engines=sorted(engines, key=lambda e: e["name"]))
    d["name"] = a.name or d.get("name") or pathlib.Path(a.sample).name
    for key, value in (("type", a.type), ("summary", a.summary), ("firstSeen", a.first_seen), ("lastChecked", a.last_checked)):
        if value or key not in d:
            d[key] = value or ""
    for key in ("behaviour", "network", "notes"):
        d.setdefault(key, [])
    a.out.mkdir(parents=True, exist_ok=True)
    write(out, d)
    for h in (md5, sha1):
        write(a.out / f"{h}.json", {"see": sha})
    print(f"{out}\nLink for participants: http://viruspartial.rpl/#{sha}")


def check(folder):
    problems = 0

    def bad(p, msg):
        nonlocal problems
        problems += 1
        print(f"{p.name}: {msg}")

    files = sorted(folder.glob("*.json"))
    for p in files:
        if len(p.stem) not in (32, 40, 64) or not HEX.match(p.stem):
            bad(p, "the file name must be a hash in lower case"); continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            bad(p, f"not valid JSON: {e}"); continue
        if "see" in d:
            if not (folder / f"{d['see']}.json").exists():
                bad(p, "points to a result that doesn't exist")
            continue
        if d.get("sha256") != p.stem:
            bad(p, "sha256 doesn't match the file name")
        if not d.get("engines"):
            bad(p, "has no engines")
        for e in d.get("engines", []):
            if e.get("verdict") not in VERDICTS:
                bad(p, f"{e.get('name')}: verdict must be one of {', '.join(sorted(VERDICTS))}")
        for n in d.get("network", []):
            if not n.get("value"):
                bad(p, "a network entry has no value")
    print(f"{len(files)} files checked, {problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sample", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--flagged", type=int, default=0, help="engines that call it malicious")
    ap.add_argument("--suspicious", type=int, default=0)
    ap.add_argument("--unsupported", type=int, default=0)
    ap.add_argument("--label", action="append", help="detection name; repeat for variety")
    ap.add_argument("--suspicious-label", default="Unusual file")
    ap.add_argument("--name"); ap.add_argument("--type"); ap.add_argument("--summary")
    ap.add_argument("--first-seen"); ap.add_argument("--last-checked")
    ap.add_argument("--out", type=pathlib.Path, default=RESULTS)
    args = ap.parse_args()
    if args.check:
        sys.exit(check(args.out))
    if not args.sample:
        ap.error("give a sample file, or --check")
    make(args)
