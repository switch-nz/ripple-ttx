# Presentation system

Live slides: the presenter clicks and every participant's browser follows. Node.js, no dependencies. Code is in `app/`.

Version 2.0 joins SlideSynq v1.4 (access control, safe editing) with Ripple v1.8 (branding, themes). `app/README.md` lists what
came from where. Don't go back to v1.8: it sent speaker notes to every participant's browser.

**Run:** `PORT=3000 node app/server/server.js`. The presenter link, with its key, is printed at startup. Participants use `/audience`.

**Test:** `python3 tests/end_to_end.py` (needs Playwright for Python and Chrome at `/usr/bin/google-chrome`). It covers sign-in,
screen sizes, themes, live updates, restart and export.

**Plugs in:** ripple.rpl, port 8080, `DATA_DIR`, and the presenter password in `SLIDESYNQ_KEY`. The installer still calls the
service and folder `slidesynq`; renaming them is optional.

**The control panel changes its slides** with `loadPresentation` and `showSlide` on `/api/state`, using the same password. Participants are
only ever sent the slide on screen, so an exercise's later slides can't be read early. Keep it that way.

**Slides fit the screen they're on.** `fitSlide` sizes the text to the slide, so anything drawn on a slide should be a multiple of `--u`, not `rem`
or `px`. Windows with no room for a readable 16:9 slide, such as phones, get a slide the shape of the screen.

**The logo** in the corner of every slide is one setting for the whole server, set with `setLogo` on `/api/state`. The control panel does
that. It isn't part of a deck, so exporting or sharing a deck doesn't carry it.

## What's left
1. Test with 30-40 participants on a Raspberry Pi 4.
2. Optionally rename the `slidesynq` service, folder and settings to match the RIPPLE name.
3. Add a logo button here, for servers without the control panel. Today they have to send `setLogo` themselves.
4. Consider using the exact RIPPLE logo and fonts from `apps/ctf/`, so all the apps match.
