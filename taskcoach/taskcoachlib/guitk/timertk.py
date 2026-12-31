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

"""
Global application timer for periodic checks.

This module provides a single 1-second timer that handles all periodic
processing in the application, replacing the complex per-event scheduling
system with simple polling.

See docs/SCHEDULERS.md for full architecture documentation.
"""
# Points clés expliqués
# 1.
# Centralisation : Au lieu d'avoir des dizaines de timers dispersés dans l'interface
# (un pour l'heure, un pour les rappels, un pour l'auto-save, etc.),
# il n'y en a plus qu'un seul.
# 2.
# Performance : Appeler datetime.now() coûte du temps CPU.
# Le faire une seule fois par seconde et passer le résultat à tout le monde
# est beaucoup plus efficace que si chaque composant le fait dans son coin.
# 3.
# Stabilité : C'est ce composant qui permet de supprimer la dépendance à Twisted
# (qui causait les crashs à la fermeture) tout en gardant les fonctionnalités périodiques.

from pubsub import pub
from taskcoachlib.domain import date as datemodule
import tkinter as tk


class GlobalTimer:
    """Timer applicatif Tkinter, planifié avec ``after``.

    Il publie ``timer.second`` à chaque tick, ainsi que ``timer.minute`` et
    ``timer.date`` lors des changements correspondants. Un seul objet DateTime
    est construit par tick et transmis aux abonnés.
    """

    INTERVAL_MS = 1000

    def __init__(self, parent):
        """Initialise le timer avec un widget Tk vivant (souvent la racine)."""
        if not hasattr(parent, "after") or not hasattr(parent, "after_cancel"):
            raise TypeError("parent doit être un widget Tkinter compatible avec after()")
        self._parent = parent
        self._after_id = None
        self._running = False
        self._lastDate = None
        self._lastMinute = None

    def start(self):
        """Démarre les ticks, sans créer de planification en double."""
        if self._running:
            return
        self._running = True
        self._schedule_next_tick()

    def _schedule_next_tick(self):
        if not self._running:
            return
        try:
            self._after_id = self._parent.after(self.INTERVAL_MS, self._onTick)
        except tk.TclError:
            self._running = False
            self._after_id = None
            raise

    def stop(self):
        """Annule le prochain tick s'il existe."""
        self._running = False
        after_id, self._after_id = self._after_id, None
        if after_id is not None:
            try:
                self._parent.after_cancel(after_id)
            except tk.TclError:
                # Le widget peut déjà être détruit pendant la fermeture.
                pass

    Stop = stop

    def isRunning(self):
        """Indique si le timer est actif."""
        return self._running

    IsRunning = isRunning

    def _onTick(self):
        """Publie les événements de temps puis programme le tick suivant."""
        if not self._running:
            return

        # Libère l'identifiant du callback qui vient d'être exécuté.
        self._after_id = None
        try:
            now = datemodule.DateTime.now()
            currentDate = (now.year, now.month, now.day)
            currentMinute = (now.hour, now.minute)

            if self._lastDate != currentDate:
                self._lastDate = currentDate
                pub.sendMessage("timer.date", timestamp=now)

            if self._lastMinute != currentMinute:
                self._lastMinute = currentMinute
                pub.sendMessage("timer.minute", timestamp=now)

            pub.sendMessage("timer.second", timestamp=now)
        finally:
            # Si un abonné demande l'arrêt pendant la publication, ne pas
            # relancer le timer. Une exception d'abonné n'empêche pas non plus
            # les ticks ultérieurs.
            if self._running:
                self._schedule_next_tick()


class ReminderChecker:
    """
    Checks for due reminders on each timer tick.

    Optimizations:
    - Tracks shown reminders in set to avoid duplicates (O(1) lookup)
    - Receives timestamp from timer (no DateTime.now() call needed)
    - Batches reminder callbacks to avoid issues during iteration
    """

    def __init__(self, taskList, reminderCallback):
        """
        Initialize reminder checker.

        Args:
            taskList: The task list to check for reminders
            reminderCallback: Function to call when reminder is due: callback(task)
        """
        self._taskList = taskList
        self._reminderCallback = reminderCallback
        self._shownReminders = set()  # Tasks whose reminders have been shown

        # Subscribe to timer
        pub.subscribe(self._onSecond, "timer.second")

    def _onSecond(self, timestamp):
        """
        Check for due reminders.

        Args:
            timestamp: DateTime from global timer (already retrieved, reuse it!)
        """
        # Use the timestamp passed from GlobalTimer - no extra now() call!
        now = timestamp

        tasksToRemind = []

        # Check all tasks with reminders
        for task in self._taskList:
            reminder = task.reminder()
            if reminder and reminder <= now:
                if task not in self._shownReminders:
                    tasksToRemind.append(task)
                    self._shownReminders.add(task)

        # Show reminders (outside loop to avoid modification during iteration)
        for task in tasksToRemind:
            self._reminderCallback(task)

    def clearShownReminder(self, task):
        """
        Clear a task from shown reminders (e.g., when reminder is snoozed).

        Args:
            task: The task to clear
        """
        self._shownReminders.discard(task)

    def shutdown(self):
        """Cleanup subscriptions."""
        pub.unsubscribe(self._onSecond, "timer.second")

