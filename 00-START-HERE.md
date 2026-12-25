# RIPPLE platform

RIPPLE is a portable, offline platform for cyber security tabletop exercises, built for anyone to use. It is modular: people build
their own server and add only the parts they want. One Ubuntu Server 26.04 box serves a whole
exercise network. This folder holds the instructions to build it and the code for each application on it.

## Layout

| Folder | What it holds |
|---|---|
| `platform-build/` | Build instructions and the installer. Start with `docs/BUILD-GUIDE.md` |
| `apps/` | One folder per application. Each has a `BRIEF.md`: what it is, how to run it, how it plugs in, what's left |
| `exercises/` | Scenario packs for general release |
| `.github/`, `tests/` | The GitHub workflows, and the checks they run |
| `CLAUDE.md` | Rules that apply to every thread |
| `PROJECT-INSTRUCTIONS.md` | Text to paste into the Claude project's settings |

## Applications

| App | Folder | Address | State |
|---|---|---|---|
| Presentation system | `apps/presentation/` | ripple.rpl | In the installer. Tested on 26.04 |
| Facilitator control panel | `apps/control-panel/` | ripple.rpl/control/ | In the installer. Ran a whole exercise on 26.04 |
| Social media: why, fakebook, linkup | `apps/social-sites/` | why.rpl, fakebook.rpl, linkup.rpl | In the installer. Tested on 26.04 |
| News outlet: things | `apps/news-outlet/` | things.rpl | In the installer. Tested on 26.04 |
| CTF (CTFd theme and admin skin) | `apps/ctf/` | ctf.rpl | In the installer. Installs on 26.04; the theme needs a look there |
| Webmail themes (Outlook, Gmail) | `apps/webmail/` | mail.rpl | Both skins load on Roundcube 1.7. Plugin not in the installer |
| VirusPartial, a pretend file checker | `apps/viruspartial/` | viruspartial.rpl | In the installer. Tested on 26.04 |
| Water plant OT simulator | `apps/ot-simulator/` | not set | Later. Code missing, see its brief |
| WordPress exercise sites | `apps/wordpress-sites/` | <site>.rpl | In the installer. 14 sites with their own look and pages. Choosing an exercise makes the ones it needs |

DNS, mail, file shares and CyberChef have no app folder. They are set up entirely by `platform-build/`.

## Working in threads

Run one thread per app, plus one for the platform build. Open each with:

> Read CLAUDE.md and apps/<app>/BRIEF.md. Work only in apps/<app>/. Start with the first item under "What's left".

For the build thread:

> Read CLAUDE.md and platform-build/docs/BUILD-GUIDE.md. Work only in platform-build/.

A change to how an app plugs in (port, address, data folder, permissions) affects both sides. Make the app change in its
thread, record it in the app's BRIEF.md, then have the build thread update the installer.

## The plan

**The goal right now is a complete, working platform.** New exercises and the OT simulator wait until that's done.

It's working when someone can install it from an image on a clean machine, every address loads, the control panel can run an exercise from
start to finish and reset it, and GitHub builds all of that without help.

1. **GitHub:** merge the first pull request, and get a first image from Release.
   See `platform-build/docs/COMPUTER-SETUP.md`.
2. **First full install:** put that image on a VM, work through the validation checklist in the build guide, and fix what fails. The
   installer runs from start to finish on 26.04 in Checks, but no image has been built or started yet.
3. **Webmail:** install the theme plugin, and tidy both themes for Roundcube 1.7.
4. **One full exercise with people:** run the water exercise from the control panel, then reset. `tests/check-installed-server.py` does this
   without people and passes.
5. **Real hardware:** repeat on a PC and a Raspberry Pi, with 30-40 devices connected.
6. **Setup wizard:** built into the control panel. Try it from a real image, on a screen and a phone.
7. **Public release:** work through "Before a public release" below.

**Later:** the OT simulator, and exercise packs for more sectors (ports and airports next).

## Where this is heading

People can build their own server and add the components they want, and each release also ships a
ready-to-run ISO or VM image. On first start, a setup wizard asks a few questions, such as the organisation's sector and the kind of incident to practise, and shows
the exercises that match. It offers only what has an exercise: five sectors (water, energy, healthcare, business and public
sector), each with a third-party breach, ransomware, an insider threat and an AI-driven attack, and some with one more. The installer can build ISO, Raspberry Pi and VirtualBox images.

## Known gaps

- **OT simulator:** see `apps/ot-simulator/BRIEF.md`.
- **Platform mailboxes:** the panel's reset empties participants' mailboxes, not the ones in `mail-users.list`.
- **Never run:** an image build, a first start from an image, and anything on a Raspberry Pi or ARM64.

## Before a public release

This repository is public, so these matter before you publish a release for others to use.

- The control panel starts as `ripple` / `ripple` on every server, and that login controls the whole server. It asks for a new one until it's changed.
- The participants' file share password in `platform-build/images/defaults.env` is the same on every server until someone finishes the
  setup wizard. All the other passwords are generated.
- Don't publish the VirtualBox image as it is. It is set up before it's shared, so every copy would have the same generated passwords.
  The ISO and Raspberry Pi images are fine, because they set themselves up on first start.
- Add the key that updates are signed with, before anyone else has a server: see "Signing updates" in `platform-build/images/README.md`.
- Choose a licence. The webmail plugin is GPLv3+ and the CTFd theme is Apache 2.0, so check they fit it.
- Decide whether to keep names and looks close to real products: the names Fakebook and VirusPartial, and
  the Outlook and Gmail webmail themes.
- Build an image from a clean copy and check it holds no private scenario data.
