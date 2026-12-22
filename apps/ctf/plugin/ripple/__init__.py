"""
RIPPLE for CTFd.

Companion plugin to the RIPPLE theme (CTFd/themes/ripple):

* Re-skins the admin panel. CTFd's admin panel cannot be themed like the
  player side, so this replaces admin/base.html with the RIPPLE shell
  (sidebar, top bar, event clock) through override_template(), and swaps
  the admin stylesheet for one rebuilt with the RIPPLE palette. No CTFd
  core files are edited, so CTFd upgrades stay clean.
* Makes "ripple" the theme before the setup wizard runs, so the very first
  page a facilitator sees is already branded.

Everything is served from this folder. Nothing loads from the internet.
"""

import os

from CTFd.plugins import override_template, register_plugin_assets_directory

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
THEME_NAME = "ripple"
__version__ = "1.0.0"


def _read(*parts):
    with open(os.path.join(PLUGIN_DIR, *parts), encoding="utf-8") as f:
        return f.read()


def _default_theme_before_setup(app):
    """Before setup, CTFd falls back to its stock "core" theme, so the setup
    wizard would look stock. Until setup is finished, point it at the RIPPLE
    theme instead (only if that theme is installed). This also covers the
    wizard shown again after Admin > Config > Reset."""
    from CTFd.constants.themes import DEFAULT_THEME
    from CTFd.utils import get_config, set_config
    from CTFd.utils.config import get_themes

    @app.before_request
    def ripple_theme_for_setup():
        try:
            if get_config("setup"):
                return
            if get_config("ctf_theme") in (None, "", DEFAULT_THEME) and THEME_NAME in get_themes():
                set_config("ctf_theme", THEME_NAME)
        except Exception:  # never block a request over cosmetics
            pass


def load(app):
    register_plugin_assets_directory(
        app, base_path="/plugins/ripple/assets/", endpoint="plugins.ripple.assets"
    )
    override_template("admin/base.html", _read("templates", "admin_base.html"))
    app.jinja_env.globals["ripple_version"] = __version__
    _default_theme_before_setup(app)
