# RIPPLE

**Realistic Incident Platform for Practice, Learning and Exercises.** A portable, offline platform for cyber security tabletop exercises.
One Ubuntu Server 26.04 machine runs a whole pretend internet for the people in the room: email, social media, news, company websites,
file shares and more. Nothing needs a real internet connection.

> **In development.** The parts work together, but no release has been published yet. Don't use it for a real exercise.

## What's in it

| Part | Address | What it does |
|---|---|---|
| Control panel | `ripple.rpl/control/` | Runs the exercise: clock, timed events, participants, website attacks, reset |
| Presentations | `ripple.rpl` | Live slides on every participant's screen |
| Webmail | `mail.rpl` | Email for every participant |
| why, fakebook, linkup | `why.rpl` and so on | Three social networks |
| things | `things.rpl` | A news site |
| VirusPartial | `viruspartial.rpl` | A pretend file checker with prepared results |
| CTF | `ctf.rpl` | CTFd with a RIPPLE theme |
| CyberChef | `cyberchef.rpl` | Decoding and analysis tools |
| Company websites | `<name>.rpl` | WordPress sites for fictional organisations, their suppliers and a criminal group. Each exercise turns on the ones it needs |

It also provides DNS and file shares. All the organisations and people in it are fictional.

## Install it

On a clean Ubuntu Server 26.04 machine with an internet connection for the setup only:

```bash
git clone https://github.com/switch-nz/ripple-ttx
cd ripple-ttx
bash platform-build/load-apps.sh
sudo platform-build/provision/install.sh
sudo cat /root/ripple/credentials.txt
```

To leave parts out, use for example `install.sh --without ctf,shares`. You can add them later.

This takes over the whole machine, so use one kept for RIPPLE. The [build guide](platform-build/docs/BUILD-GUIDE.md) covers networking,
Raspberry Pi and ready-to-install images.

**Only use it on a closed exercise network.** It has no encryption, and some default passwords are public.

## Exercises

19 fictional exercises come with it, for water, energy, healthcare, business and the public sector. [exercises/](exercises/README.md)
lists them. Change them to suit your group, or make your own, in the control panel.

## Work on it

[CONTRIBUTING.md](CONTRIBUTING.md) says what's where and how to test a change. [ROADMAP.md](ROADMAP.md) lists what's planned and what
isn't finished.
