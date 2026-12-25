# Presentation system

Live slides: the presenter clicks and every participant's browser follows. Node.js, no dependencies. Code is in `app/`.

`app/README.md` is the manual. Speaker notes must never be sent to a participant's browser.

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
