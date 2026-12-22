import os
from pathlib import Path

from dotenv import load_dotenv

# Keys can live in your home folder, away from the project and from any folder that syncs to the cloud.
load_dotenv(Path.home() / ".repo-doctor.env")
load_dotenv(Path.home() / ".repo-reviewer.env")  # the name before the project was renamed
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from . import agent  # noqa: E402,F401
