# What's planned

**First, a complete platform that works on real hardware.** New kinds of exercise come after that.

## Next
- Install an image on a real PC and a Raspberry Pi, with 30 to 40 devices connected. The PC image has only been installed on a virtual machine.
  The ARM64 and Raspberry Pi images are built but have never been started.
- Run a whole exercise with people.
- Webmail themes: a stray flag and bin icon appear under the message list. Reading, writing, settings, dark mode and phones need checking.

## Later
- **OT simulator:** a pretend water plant, with an operator screen that shows normal readings while the real process drifts.
- **More sectors:** ports and airports. Their websites are ready, but no exercise uses them.
- **CTF challenges:** none are included yet.
- **VirusPartial:** results that come with an exercise, or are released by a timed inject.
- **Webmail:** a different theme for different mailboxes.
- **Presentations:** a logo button for servers without the control panel.

## Known limits
- Every participant can open every role's folder in the `injects` share.
- The reset empties participants' mailboxes, not the platform's own ones in `mail-users.list`.
- Teams can reach each other's websites and mailboxes, because they're on one network.
- Run by themselves, outside RIPPLE, the social and news sites use well-known passwords unless `ADMIN_PASSWORD` and `DEMO_PASSWORD` are set.

## Before a public release
- Choose a licence. The CTFd theme is Apache 2.0, and the webmail themes are Creative Commons BY-SA 3.0.
- Add the key that updates are signed with, before anyone else has a server.
- Decide whether to keep names and looks that are close to real products: Fakebook, VirusPartial, and the Outlook and Gmail webmail themes.
- Don't publish the VirtualBox image as it is. It's set up before it's shared, so every copy would have the same passwords. The ISO and
  Raspberry Pi images are fine, because they set themselves up on first start.
- Remember that the control panel starts as `ripple` / `ripple`, and that login controls the whole server. The file share password is also the
  same everywhere until the set-up wizard is finished.
