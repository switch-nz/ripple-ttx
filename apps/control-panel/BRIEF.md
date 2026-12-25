# Facilitator control panel

Runs an exercise: clock, scheduled and manual injects (email, files, websites, social media posts, news stories), participant accounts, website defacement and outage, soft reset.
Python and one web page, no dependencies. Code is in `src/`; `src/README.md` is the full manual.
Includes 24 exercise packs, across five sectors and seven incident types. `exercises/README.md` lists them.

**Run safely:** `python3 ripple_panel.py --dry-run`, then http://localhost:8088. Dry-run changes nothing on the system.

**Plugs in:** `platform-build/provision/scripts/80-control-panel.sh`, at ripple.rpl/control/ (127.0.0.1:8090, prefix stripped).
`ripple-panel-setup` writes its first settings.

- **It runs as root, on purpose.** It creates mail accounts, changes websites and resets the platform. Its logins are the only protection.
  Every new server starts with ripple / ripple, so it's easy to begin. That gives whoever has it the whole server, so the wizard offers to change it
  first and every tab shows a reminder until it's changed. The new password needs 8 characters, so the first one can't come back.
- **Settings, exercise packs and scenario pages** are in `/var/lib/ripple/control-panel`, so an update keeps them.
- **Mail accounts:** it writes `/etc/ripple/participants.list` and runs `ripple-mail-sync`, which joins that with the platform's own list.
- **A mailbox for each role** is the default. `role_mailboxes()` works out short addresses from the exercise's roles ("IT Security" is `security@`, "Legal & Risk" is
  `legal@`) that never clash with a character's. The list follows the exercise and the teams, and an address keeps its password. The facilitator can untick roles for
  each team, or list named people instead. An inject for a role that nobody has goes to everyone in the team. Saving a list of people switches to named people.
- **Facilitator's mailbox:** participants can write to `facilitator@ripple.rpl`, and replies to any character in the exercise go there,
  including outside ones such as journalists. The address is on participants' slips.
- **Exercise builder** (`exercise_builder.py`, `builder.js`): on the Exercises tab, facilitators create, copy, edit, share and delete
  exercises, and upload the files they use. What it makes are ordinary packs in the data folder, named `my-…` and marked `made_here`. Shipped
  exercises can only be copied. One marked `draft` can't be selected and isn't offered by the wizard. New ones can start from
  `exercise_template/`. Exercises come from other people as `.ripple.zip` files and the panel is root, so everything goes through
  `clean()`: **a new field in exercise.json has to be added there, or the builder drops it.**
- **Slides:** each pack's `slides.json` is its deck. Choosing the exercise puts the deck on screen, sending an inject shows its slide, and
  ending shows the debrief. It talks to the presentation system at `slides_url` with the presenter password from `slides_key_file`, and
  `ripple-panel-setup` sets the address if that app is installed. Without it, or if it's stopped, everything else carries on. A switch on
  the Run tab turns it off, and a presenter who has opened another deck keeps the screen.
- **Ready to start?** (`ready_check.py`, `ready.js`): a button on the Run tab that tries what the exercise needs the way participants will, and says what to fix, with a button for
  it where there is one. It emails every mailbox and signs in to find the message, looks names up in the server's DNS, opens every website, opens the shares with the participants' password
  (`smbclient`), and asks what's on the slides. It deletes what it made: test messages are found by their `X-Ripple-Check` header. It can't see the Wi-Fi or the projector, so it lists those for the
  facilitator. It doesn't run during an exercise or stop one from starting, and its result is forgotten when the panel restarts. **A new part of an exercise should get a check here too.**
- **Settings:** the General card holds what a facilitator might change: name, Wi-Fi, time zone, file share password, sign-up on the social sites and
  rehearsal mode. Paths and commands are under Advanced. A setting that belongs to the server goes as JSON to `setup_command`, like the wizard's.
- **Wi-Fi name and password** are only printed: on team sheets, login slips and the wizard's last page. The router is set up by hand.
- **This server:** shut down, restart, and set the clock from the facilitator's device. A Raspberry Pi's clock can be wrong after every start with no
  internet, so a notice appears when it's more than two minutes out. None of these work while the exercise clock is running.
- **Backups and updates** (`care.py`, `care.js`): on the Settings tab, through `care_command` (`ripple-care` in `platform-build/provision/config/bin`). It runs in its own service,
  because a restore and an update stop this panel. The page then waits, and says how it went after signing in again. Neither can start until the exercise has ended. An update can also
  come from the new version's installer on a USB stick. **New data that must survive a move to another server** has to be in a folder that `ripple-care` copies (`FOLDERS` and `SETTINGS` there).
  A backup holds passwords and commands that run as root, so only trusted ones should be restored.
  Updates are signed. `ripple-care` refuses one that isn't genuine, and tells the page in `checked` whether this server has the key to check with.
- **Exercises that come with RIPPLE** are replaced by their newer versions in an update, unless someone changed the files by hand. `came_with.json` in the data folder is how it knows.
- **Network address:** Settings shows it and can fix it, through `network_command` (`ripple-net`). A new address is on trial for 5 minutes: unless
  someone signs in at it and keeps it, `ripple-net` puts the old settings back by itself, even if the panel or the server stops meanwhile. The router
  steps beside it use TP-Link's menu names. Reserving the address on the router is the better way, so the steps come first.
- **Logo:** Settings has one for the whole server. The browser turns the picture into a small PNG, kept in `logo.json` beside the state file. It's
  on the sign-in page, the top bar, login slips and, through the presentation system's `setLogo`, every slide. If that app is stopped, the panel
  keeps trying. The exercise's fictional sites and emails never show it.
- **Teams:** made on the Participants tab, for groups doing the exercise side by side on one server. Each has its own copy of the organisations' websites,
  a mail domain and file shares. A team's address is the usual one with the team in front: `blue.aquaflow-water.rpl`, `sam@blue.ripple.rpl`, `\\ripple.rpl\blue`. Everyone shares one clock and one deck, so an inject's slide waits until every team has the inject. Exercises
  need nothing special: addresses in messages, senders and web actions become the team's own as they're sent, so **always write the ordinary address in a pack**.
- **Social media and news are shared** at their ordinary addresses, so teams see and answer each other's posts. On social media each team runs its own account for
  the organisation, such as `aquaflow_water_blue` (`social_login()`), shown as "AquaFlow Water Services (Blue)". The facilitator updates the one news site.
- **Posts and stories as injects:** an inject can have `social` (a list of `site`, `name`, `text`, `likes`, `comments`, `shares`) and `news` (a list of `title`, `category`, `summary`,
  `body`, `byline`). They're sent to `social_command` (`ripple-social`) as JSON on standard input, once, however many teams there are. "+ Social post" and "+ News story" on
  the Run tab do the same for one that isn't in the exercise. Every shipped exercise has pressure from the public: `P01` to `P03` and `N01`, `N02`.
- **Report** (`exercise_report.py`, `report.js`): starting the clock from zero begins one, a file in the `reports` folder beside the state file. What's sent goes in by itself.
  On the Report tab the facilitators add notes, a result for each objective and team, agreed actions and a summary, then print it. Objectives come from the numbered lines under
  "Key learning objectives:" in the exercise's briefing. Rewinding, resetting or changing exercise never touches a report. One is deleted only on the Report tab, or if a run lasted
  under two minutes and nobody wrote anything. A new kind of action in the panel should call `reports.event()`. Nothing in it may stop an exercise, and participants can never open one.
- **Quick notes:** the Run tab has "Went well" and "To improve" for each team. One tap saves a note with the exercise time and no words (`quick` in `_note()`). The words can come later, and a note without any is left
  out of the printed report.
- **First responses** (`first_responses.py`): the report records by itself when each team first replied to each email, first posted on social media and first changed its website. Every 10 seconds while the clock
  runs, it looks for the ids of emails it sent in the replies in the facilitator's mailbox (`mail_replies_command`), and asks `posts_command` (`ripple-team-posts`) for the rest. It only sees Reply, the organisation's own account
  and the team's website login, so anything that shows this must say that "not seen" doesn't mean "not done".
- **Team logs** (`team_log.py`): each team keeps its own at `team.rpl/log`, opened with the code from its team sheet, whether or not the online sheets are on. It has to name its
  note takers before it can write, but anyone with the team's code can add an entry. Entries (what happened, a decision, an action) take the exercise time and go into the report file.
  A team can only read and change its own. The Report tab shows them all; the ones the facilitator picks go in the main part of the report, and the full logs can go at the end.
  A reset clears the names for the next group and leaves the finished logs with their report. Every pack's "How this works" slide tells teams to choose note takers.
- **Feedback form:** at `team.rpl/feedback`, off until the facilitator opens it, and closed when the next exercise starts. It needs no sign-in and keeps no name, address or time.
- **Making a team's things** is `teams_command` (`ripple-teams` in `platform-build/provision/config/bin`). It gets the full list as JSON on standard input whenever
  the teams or the exercise change, with teams or without, makes what's missing and deletes what's no longer needed. The clock can't start until it has finished.
- **Team logins:** each team shares one, such as `team-blue`, for its file shares, its organisation's website and social media accounts. With one group it's
  `team`, for the website and social media. It never opens other teams' sites, suppliers' or the criminals' sites, or this panel.
- **Facilitator's mail by team:** every 10 seconds, what a team sent moves from the inbox to a folder with the team's name.
- **Resetting one team** leaves the others alone, and the clock, injects and slides as they are.
- **Team sheets** (`team_sheets.py`, `sheets.js`): one page for each team, to print or to open online. Everything on them comes from `teams_access()`,
  which must only ever return what that team may see. It leaves out White Cell and other facilitator roles. Colours, lettering and pictures come
  from the website content in `site_looks_dir`, for the first site in the exercise that is an organisation. Without it, they're RIPPLE blue.
- **Online team sheets:** at `team.rpl` (`sheets_url`), which nginx sends to the panel's `/team/` pages and nothing else. They're off until the
  facilitator turns them on, and each team needs its own code. A reset keeps the codes. **Make new codes** is for when a different group takes over.
- **Writing on websites:** `site_content_command` is run with `save` when the clock starts from zero and `restore` on a reset. The installer sets it to
  `ripple-wp-rewind`. If the copy fails, the log says so and the reset doesn't offer that step.
- **CTF scores:** the reset runs `ctf_reset_command`, which the installer sets to `ripple-ctf-reset`. It clears scores and keeps challenges, accounts and teams. The CTF's teams
  aren't linked to the panel's, so resetting one team leaves the scores alone.
- **Files:** each role's files go in `\\ripple.rpl\injects\<role>`. The reset empties `injects` and `team`.
- **Only what the exercise needs is on the server.** Choosing an exercise makes its organisations' websites, mailboxes and social media accounts, and deletes
  the last exercise's. The websites it can make are in `sites_list_file`. CyberChef, social media, news and sites a facilitator added always stay. A new sector in the
  wizard does the same, even if several exercises fit and none is chosen yet. With teams, only the teams' copies exist, not the original.
- **Nothing a group did is lost without asking.** After an exercise has run, changing it, or going between one group and teams, runs the reset and makes the
  websites again. The API answers `{"ok": false, "confirm": "why"}` until it's sent again with `"confirm": true`. While the clock runs, neither can change.
- **Websites on and off:** a site that an inject turns on is made with the others, but stays off until then. The Websites tab can switch any site.
  A site is on when it's linked from nginx's `sites-enabled`. Social sites and sites you add are never turned off by an exercise.
- **Protected:** injects can't take down ctf.rpl, mail.rpl or the panel's own address.
- **First-start wizard:** a new server's config has `setup_done: false`, so the first sign-in asks for a login, sector, incident type, name, Wi-Fi details, time zone and
  file share password. The answers go in `config.json`; server settings go as JSON to `setup_command` (`ripple-setup-apply`).
  Settings has a button to run it again.
- **Sectors and incident types** come from each pack's `sector` and `incident_type`. Adding a pack is all it takes for the wizard to offer
  a new one. If one pack fits both answers, the wizard selects it.
- **Shared storylines:** packs named `<type>--<sector>` are made by `scenarios/build.py` from a storyline and a sector's details. Edit those
  parts, not the packs. The server only ever sees finished packs, and `scenarios/` isn't installed.
- **Logins:** facilitators can see `credentials.txt` (`logins_file`) after signing in, without the server's own account or database passwords.
- **Other people's logins** (`people.py`, `people.js`): optional ones for co-facilitators, who run the exercise but can't touch the server, and observers, who watch and write notes.
  They're in `admin_people` in `config.json`, so backups and updates keep them. **Every address the panel answers has to be in one of the lists in `people.py`**: until then only the main login
  can use it, and `tests/people.py` fails. A new button is hidden from observers until its `data-act` is allowed in `ui.html`'s styles, and anything secret in the status has to be taken out in `People.view()`.
  A note keeps its writer's name and login (`by`, `by_id`). Both are blank for the main login.
- **Links must be relative** (`api/...`, not `/api/...`), or they break under `/control/`.

**Test:** `python3 tests/exercise_packs.py` rehearses every pack, `python3 tests/teams.py` runs them with two teams, `python3 tests/mailboxes.py` tries the choice of mailboxes in a browser, and `python3 tests/slides.py` runs them with the real presentation system. `python3 tests/builder.py` tries the builder in a browser. `python3 tests/logo.py` tries the logo. `python3 tests/settings.py` tries the settings. `python3 tests/people.py` tries co-facilitators' and observers' logins. `python3 tests/team_sheets.py` prints team sheets and opens them with a code. `python3 tests/report.py` writes notes, collects feedback and prints a report. `python3 tests/quick_notes.py` makes quick notes and records first responses. `python3 tests/team_log.py` keeps the logs of two teams and puts them in a report. `python3 tests/ready_check.py` breaks things on purpose and tries the ready check. `python3 tests/care.py` tries backups and updates. `python3 tests/setup_wizard.py` tries the wizard in a browser and changes nothing. `tests/check-installed-server.py` at the top of
the repository, on a test server only, runs a whole exercise, resets it and finishes the wizard.

## What's left
1. Decide about shared files: every participant can open every role's folder in `injects`. Separate shares would keep roles apart.
2. Let the reset empty the platform's own mailboxes too.
3. Add exercise packs for ports and airports, whose websites are already in `sites.list`.
4. Teams can open each other's public websites and write to each other, because they are on one network. Nothing tells them not to.
