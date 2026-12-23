#!/usr/bin/env python3
"""The made-up organisations' websites, checked without a server: python3 tests/check-websites.py

Every link leads somewhere, every picture exists, nothing comes from the internet, and phone numbers and addresses are invented.
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT, FONTS = ROOT / "apps/wordpress-sites/content", ROOT / "apps/wordpress-sites/theme/fonts"
listed = [line.split("|") for line in (ROOT / "platform-build/provision/config/sites.list").read_text(encoding="utf-8").splitlines()
          if "|" in line and not line.startswith("#")]
hosts = {(f[2].strip() if len(f) > 2 and f[2].strip() else f[0].split(".")[0]): f[0].strip() for f in listed}
bad = []


def links(value):
    """Every address in the menus of a site.json: pairs of [label, address]."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        if len(value) == 2 and all(isinstance(v, str) for v in value):
            yield value[1]
        for v in value:
            yield from links(v) if isinstance(v, (list, dict)) else ()


folders = sorted(d.name for d in CONTENT.iterdir())
bad += [f"{n} is in content/ but not in sites.list" for n in folders if n not in hosts]
for name in folders:
    d, say = CONTENT / name, lambda text, name=name: bad.append(f"{name}: {text}")
    try:
        site = json.loads((d / "site.json").read_text(encoding="utf-8"))
        for need in ("title", "kind", "about", "tagline", "menu", "pages", "news"):
            if not site.get(need):
                say(f"site.json has no {need}")
        pages = {p["slug"] for p in site["pages"]}
        files = {p.stem for p in (d / "pages").glob("*.html")}
        html = {"home.html": (d / "home.html").read_text(encoding="utf-8"), **{f"pages/{f}.html": (d / f"pages/{f}.html").read_text(encoding="utf-8") for f in files}}
    except (OSError, ValueError, KeyError) as e:
        say(f"{type(e).__name__}: {e}")
        continue
    if site["kind"] not in ("organisation", "supplier", "criminal"):
        say(f"kind can't be {site['kind']}")
    if pages != files:
        say(f"site.json and pages/ differ: {', '.join(pages ^ files)}")
    everything = json.dumps(site, ensure_ascii=False) + "".join(html.values()) + (d / "site.css").read_text(encoding="utf-8")
    going = [h for k in ("menu", "utility", "cta", "footer") for h in links(site.get(k) if k != "cta" else [site.get(k) or []])]
    for where, text in [("site.json", h) for h in going] + [(f, h) for f, t in html.items() for h in re.findall(r'(?:href|action)="([^"]*)"', t)]:
        if not re.fullmatch(r"/(?:(?:%s|news)/)?" % "|".join(map(re.escape, pages)), text):
            say(f"{where} links to {text}, which isn't there")
    art = set(re.findall(r"\{\{art\}\}/([\w.-]+)", everything)) | {p["art"] for p in site.get("products", [])} | {"icon.svg"}
    have = {p.name for p in (d / "art").iterdir()}
    if art - have:
        say(f"missing pictures: {', '.join(art - have)}")
    drawings = "".join((d / "art" / p).read_text(encoding="utf-8") for p in have if p.endswith(".svg"))
    outside = re.findall(r"https?://(?!www\.w3\.org/2000/svg)[^\s\"')<]+", everything + drawings)
    if outside:
        say(f"names an outside address: {outside}")
    if "<script" in everything + drawings:
        say("contains a script")
    phones = {p for p in re.findall(r"\b0[\d][\d ]{6,}\d\b", everything) if not re.fullmatch(r"0800 555 01\d\d", p)}
    if phones:
        say(f"phone numbers that may be real: {phones}")
    if name in hosts:
        wrong = {e for e in re.findall(r"[\w.+-]+@([\w.-]+\w)", everything) if e != hosts[name]}
        if wrong:
            say(f"email addresses at {wrong}, not {hosts[name]}")
    for font in (site.get("font_head"), site.get("font_body")):
        if font and not (FONTS / f"{font}.woff2").is_file():
            say(f"no font called {font}")
    for key, board in site.get("boards", {}).items():
        if any(len(r["cells"]) != len(board["columns"]) or not re.fullmatch(r"[0-2]\d:[0-5]\d", r["at"]) for r in board["rows"]):
            say(f"the {key} board has a row that doesn't fit its columns")
    for word in re.findall(r"\[(\w+)", "".join(html.values())):
        if word not in ("when", "news", "products", "board"):
            say(f"[{word}] isn't one of the theme's building blocks")

print("\n".join(bad) or f"{len(folders)} websites are complete")
sys.exit(bool(bad))
