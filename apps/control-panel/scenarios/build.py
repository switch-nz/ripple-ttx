#!/usr/bin/env python3
"""Turns each incident type and sector into a complete exercise pack. Standard library only.

    python3 apps/control-panel/scenarios/build.py            write the packs
    python3 apps/control-panel/scenarios/build.py --check    only check they're up to date

incidents/<type>/incident.json is a storyline, and sectors/<sector>.json holds what differs: the organisation,
the leaked data, who must be told, and the repercussions. A sector gets each incident type it has a section for.
{{name}} is filled in from that section, then the sector, then the storyline. In "to_roles", @exec, @it, @ops,
@comms and @legal become the sector's own role names.
The packs land in ../src/exercises/<type>--<sector>. Edit the parts here, not the packs: they're replaced each time.
"""
import filecmp, json, pathlib, re, shutil, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
PACKS = HERE.parent / "src" / "exercises"
FIELD = re.compile(r"\{\{(\w+)\}\}")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fill(value, fields, where):
    """Fills in {{names}} all the way down. A field may use other fields."""
    if isinstance(value, dict):
        return {k: fill(v, fields, where) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, fields, where) for v in value]
    if not isinstance(value, str):
        return value
    for _ in range(5):
        missing = [n for n in FIELD.findall(value) if n not in fields]
        if missing:
            sys.exit(f"{where}: nothing to fill in {{{{{missing[0]}}}}}")
        filled = FIELD.sub(lambda m: str(fields[m[1]]), value)
        if filled == value:
            return value
        value = filled
    sys.exit(f"{where}: a field refers to itself in: {value[:80]}")


def build(incident_dir, sector_file, out):
    incident, sector, common = load(incident_dir / "incident.json"), load(sector_file), load(HERE / "shared/common.json")
    where = f"{incident_dir.name} + {sector_file.stem}"
    fields = {k: v for source in (incident, sector, sector[incident_dir.name]) for k, v in source.items() if isinstance(v, str)}
    roles = {"@exec": "Exec", "@it": "IT Security", "@ops": sector["role_ops"], "@comms": "Comms", "@legal": sector["role_legal"]}
    injects = incident["injects"] + common["public_injects"] + common["web_injects"]
    for i in injects:
        for key in ("to_roles", "drop_roles"):
            if key in i:
                i[key] = [roles.get(r, r) for r in i[key]]
    pack = {
        "title": incident["title"], "sector": sector["sector"], "incident_type": incident["incident_type"],
        "duration_min": incident["duration_min"],
        "summary": incident["summary"], "roles": list(roles.values()),
        "sites": [fields[k] for k in ("site", "supplier_site") if k in fields],
        "briefing": incident["briefing"] + "\n\n" + common["briefing_end"],
        "personas": {**common["personas"], **incident["personas"]}, "injects": injects,
    }
    deck = {"name": incident["name"], "theme": incident["theme"], "transition": "fade",
            "slides": common["slides_start"] + incident["slides"] + common["public_slides"] + common["slides_end"]}
    (out / "files").mkdir(parents=True)
    for name, data in (("exercise.json", pack), ("slides.json", deck)):
        (out / name).write_text(json.dumps(fill(data, fields, where), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for src in sorted((HERE / "shared").glob("*.txt")) + sorted((incident_dir / "files").iterdir()):
        if src.suffix == ".quarantine":  # its hash is looked up, so it must stay the same
            shutil.copyfile(src, out / "files" / src.name)
        else:
            text = fill(src.read_text(encoding="utf-8"), fields, f"{where}, {src.name}")
            (out / "files" / src.name).write_text(text, encoding="utf-8", newline="\n")


def same(a, b):
    names = [sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file()) for d in (a, b)]
    return names[0] == names[1] and not any(filecmp.cmpfiles(a, b, names[0], shallow=False)[1:])


def main():
    check, stale = "--check" in sys.argv, []
    with tempfile.TemporaryDirectory() as tmp:
        fresh = pathlib.Path(tmp)
        for incident in sorted((HERE / "incidents").iterdir()):
            for sector in sorted((HERE / "sectors").glob("*.json")):
                if incident.name in load(sector):
                    build(incident, sector, fresh / f"{incident.name}--{sector.stem}")
        wanted = {p.name for p in fresh.iterdir()}
        stale = [n for n in sorted(wanted) if not (PACKS / n).is_dir() or not same(fresh / n, PACKS / n)]
        extra = sorted(p.name for p in PACKS.glob("*--*") if p.name not in wanted)
        if check:
            print("\n".join(f"Out of date: {n}" for n in stale + extra) or f"All {len(wanted)} packs are up to date")
            sys.exit(bool(stale + extra))
        for n in stale + extra:
            shutil.rmtree(PACKS / n, ignore_errors=True)
        for n in stale:
            shutil.copytree(fresh / n, PACKS / n)
    print(f"{len(wanted)} packs, {len(stale)} written, {len(extra)} removed")


if __name__ == "__main__":
    main()
