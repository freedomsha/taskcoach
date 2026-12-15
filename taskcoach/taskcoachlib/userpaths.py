"""Chemins utilisateur sans dépendance graphique."""
import os
from pathlib import Path


def xdg_home(variable, fallback, environ=os.environ):
    value = environ.get(variable)
    if value and os.path.isabs(value):
        return Path(value)
    home = environ.get("HOME")
    return (Path(home) if home and os.path.isabs(home) else Path.home()) / fallback


def log_dir():
    override = os.getenv("TASKCOACH_LOG_DIR")
    if override:
        return Path(override).expanduser().absolute()
    return xdg_home("XDG_STATE_HOME", ".local/state") / "taskcoach" / "logs"
