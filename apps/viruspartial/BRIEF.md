# VirusPartial

A pretend file checker. A participant chooses a suspicious file from the exercise, or looks up a hash, and sees a prepared result page if
one exists, or "No results" if not. Nothing is really scanned, and a file never leaves the participant's device. For public release.

Built new in December 2026 to replace an earlier version, which copied VirusTotal's look. This one has its own design, and every
engine name is invented. Keep it that way.

| Folder | What it holds |
|---|---|
| `site/` | The website. No build step and no dependencies |
| `site/results/` | One file per result, named by the file's SHA-256 hash. Short MD5 and SHA-1 files point to it |
| `tools/make-result.py` | Writes and checks results |

**Run:** `python3 -m http.server 8000 --directory site`, then http://localhost:8000.

**Plugs in:** `platform-build/provision/scripts/57-viruspartial.sh`, at viruspartial.rpl. It needs only nginx. It lives in
`/var/www/html/viruspartial.rpl/`, where the control panel finds it.

## Add a result
```bash
python3 tools/make-result.py suspicious.exe --flagged 21 --label "Trojan.Example" --type "Windows program" --summary "What it is."
python3 tools/make-result.py --check
```
Then open the new `.json` file to add behaviour, network addresses and comments. Running the tool again keeps what you wrote.
On a running server, copy the new files from `site/results/` to `/var/www/html/viruspartial.rpl/results/`. They work straight away,
so you can release a result partway through an exercise.

- **Use harmless dummy files only.** Never include real malware.
- Make the result from the final file. Changing, re-saving or zipping it changes the hash.
- Use addresses reserved for examples: `203.0.113.x`, `198.51.100.x`, `192.0.2.x` and names ending in `.example`.

## Included example
Two dummy files in the control panel's `water-ot-dosing` exercise, sent by inject M03. One is the attacker's tool, and its result shares
an address with the firewall log. The other is a false alarm.

## Tested
In Chrome against nginx at `http://viruspartial.rpl`: choosing and dropping files, all three hash types, unknown files, direct links, phone
width, and results containing hostile markup. The control panel can deface it, take it offline and restore it.
Not tested: Firefox, Safari, or a full build on Ubuntu 26.04.

## What's left
1. Test it as part of a full platform build.
2. Let an exercise pack carry its own results, so choosing an exercise in the control panel loads them.
3. Let the control panel release a result as a timed inject.
4. Decide whether to keep the name, which is close to VirusTotal's.
