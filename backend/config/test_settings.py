"""Settings for pytest: the normal settings, with development-only extras switched off."""

import os

os.environ["APP_ENV"] = "test"
os.environ["DEV_AUTO_LOGIN_USER"] = ""

from config.settings import *  # noqa: E402, F403
