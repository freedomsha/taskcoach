"""
Task Coach - Your friendly task manager
Copyright (C) 2011 Task Coach developers <developers@taskcoach.org>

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

Surveillance périodique des modifications externes.
"""
import logging
import os
import threading

from taskcoachlib.filesystem import base

log = logging.getLogger(__name__)


class FilesystemPollerNotifier(base.NotifierBase, threading.Thread):
    """Un seul thread par surveillant, avec arrêt explicite et secours atexit."""

    interval = 10
    stop_timeout = 2

    def __init__(self):
        super().__init__()
        self.lock = threading.RLock()
        self._stop_lock = threading.Lock()
        self._generation = 0
        self.cancelled = self.join_called = False
        self.evt = threading.Event()
        self.daemon = True
        self.name = f"TaskCoach-poller-{id(self):x}"
        try:
            self.start()
        except BaseException:
            self._unregister_exit()
            raise

    def setFilename(self, filename):
        with self.lock:
            self._generation += 1
            super().setFilename(filename)

    def saved(self):
        with self.lock:
            self._generation += 1
            super().saved()

    def _check_once(self):
        with self.lock:
            path, generation = self._filename, self._generation
        if not path:
            return
        try:
            stamp = os.stat(path).st_mtime
        except FileNotFoundError:
            return
        except OSError:
            log.warning("Lecture de la date de modification impossible", exc_info=True)
            return
        with self.lock:
            if generation != self._generation or self.evt.is_set():
                return
            if self.stamp is not None and stamp <= self.stamp:
                return
            self.stamp = stamp
            # Le transport Tk dépose un message sans appeler Tcl sur ce thread.
            self.onFileChanged()

    def run(self):
        try:
            while not self.evt.is_set():
                try:
                    self._check_once()
                except Exception:
                    log.exception("Erreur de surveillance de fichier")
                self.evt.wait(self.interval)
        finally:
            self._unregister_exit()

    def stop(self):
        """Réveiller immédiatement, ne jamais attendre son propre thread."""
        self.cancelled = True
        self.evt.set()
        if threading.current_thread() is self:
            return
        with self._stop_lock:
            if self.join_called:
                return
            self.join(timeout=self.stop_timeout)
            if self.is_alive():
                raise TimeoutError(f"{self.name} encore actif après {self.stop_timeout} s")
            self.join_called = True
            log.info("Surveillance arrêtée | %s | actif=False", self.name)

    def onFileChanged(self):
        raise NotImplementedError
