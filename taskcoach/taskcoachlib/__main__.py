"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""

import logging
import os
from taskcoach.taskcoach import configure_logging, start

log = logging.getLogger(__name__)


def main():
    """Point d’entrée commun au script et au paquet."""
    os.environ.setdefault("XLIB_SKIP_ARGB_VISUALS", "1")
    configure_logging()
    log.info(
        "Lancement du programme Task Coach via taskcoach.py et les arguments d'ArgumentParser."
    )
    try:
        start()
    except Exception:
        log.exception("Arrêt inattendu de Task Coach")
        raise
    else:
        log.info("Fin de Task Coach")