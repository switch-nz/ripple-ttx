# News outlet: things

A New Zealand-style news site with articles, a quiz and an editor's console. PHP and MariaDB. `things/README.md` is the manual.

**Run:** set the database login in `config.php`, then `php setup.php` and `php -S 0.0.0.0:8090 router.php`.

**Plugs in:** `platform-build/provision/scripts/55-social.sh`, at things.rpl. Every team reads the same site.

**What's there before an exercise:** general stories in `seed.php`, and local ones about the exercises' region in `local-news.php`.

**During an exercise:** the control panel publishes stories with `publish.php`, through `ripple-social`. The newest leads the front page. The facilitator can also
write one from the control panel's Run tab.

**Reset:** `reset-exercise.php --yes` deletes every story and puts the starting ones back, **including stories somebody wrote or changed in the editor's console**.
Administrators and quizzes stay. To keep a story, put it in an exercise with the exercise builder.
