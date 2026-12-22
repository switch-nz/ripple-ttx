# Loading a scenario into the social sites

Adds your scenario's organisations to why, Fakebook and LinkUp, each with an account, a profile and posts from before the incident.
On LinkUp each organisation is a company page. No scenario is included; a small example shows the format.

## Set up a scenario
1. In each of `why/data/`, `fakebook/data/` and `linkup/data/`, copy `social-seed.example.json` to `social-seed.json`.
2. Edit it. Each organisation needs an entry in `accounts` and `profiles`, matched by `username`. `org` is a short code shown on
   its logo, and `colours` sets the logo colour for each code.
3. Set up the databases, then load the scenario:

```bash
./run-all.sh setup
./run-all.sh import
```

Passwords are generated and written to `data/credentials.csv` in each app. To issue new ones, run
`php import-exercise.php --regenerate-passwords` in that app's folder. Importing twice is safe.

## Between exercises

```bash
./run-all.sh reset --yes --seed   # remove everything participants did, restore the starting point
./run-all.sh status               # count accounts and posts
```

Reset never touches administrator accounts. Issued passwords stay the same.

## Good to know
- `data/social-seed.json` and `data/credentials.csv` are ignored by Git, so a private scenario isn't published by accident.
  They are still copied into any image you build, so remove them before building one for release.
- **`credentials.csv` holds passwords.** The platform's nginx setup blocks `/data/`. On any other web server, block it yourself.
- Followers, likes, comments and shares in the file are starting counts, and real activity adds to them. Opening "36 comments" shows only
  real ones. Shares are stored but not shown.
- Times are read as UTC. Change `EXERCISE_TZ` in `import-exercise.php` if you need local time.
- To use a real logo, replace `uploads/crest-<org>.svg`, keeping the file name.
