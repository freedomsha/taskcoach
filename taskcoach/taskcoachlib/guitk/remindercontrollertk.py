# -*- coding: utf-8 -*-
"""Task Coach - Your friendly task manager.
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 3 of the License, or any later version.
This program is distributed WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See <https://www.gnu.org/licenses/>.

Tk reminder controller. Polls on the Tk event loop and owns all changes
made to reminders after a dialog closes.
"""
import logging
import tkinter as tk

from pubsub import pub
from taskcoachlib import meta, notify, patterns
from taskcoachlib.domain import date, task
from taskcoachlib.i18n import _
from .dialog import remindertk

log = logging.getLogger(__name__)


class ReminderControllerTk(patterns.Observer):
    """Schedule reminders and prevent duplicate dialogs for the same task."""

    lastId = 0

    @classmethod
    def nextId(cls):
        """Return a unique legacy identifier (no scheduler jobs are needed)."""
        cls.lastId += 1
        return cls.lastId

    def __init__(self, mainWindow, taskList, effortList, settings):
        """Register model listeners and start a Tk-owned polling loop."""
        super().__init__()
        self.__mainWindow = mainWindow
        self.__tkWindow = mainWindow if isinstance(mainWindow, tk.Misc) else mainWindow.root
        self.settings = settings
        self.taskList = taskList
        self.effortList = effortList
        self.__tasksWithReminders = set()
        self._dialogs = {}
        self._dialog_deadlines = {}
        self._presenting = set()
        self._closed = False
        self._timer = None
        self._destroy_binding = None
        try:
            self.registerObserver(self.onAddTask, eventType=taskList.addItemEventType(), eventSource=taskList)
            self.registerObserver(self.onRemoveTask, eventType=taskList.removeItemEventType(), eventSource=taskList)
            pub.subscribe(self.onSetReminder, task.Task.reminderChangedEventType())
            pub.subscribe(self.onCompletionChanged, task.Task.completionDateTimeChangedEventType())
            self.__registerRemindersForTasks(taskList)
            self._destroy_binding = self.__tkWindow.bind(
                '<Destroy>', self._onWindowDestroyed, add='+'
            )
            self._timer = self.__tkWindow.after(1000, self._tick)
        except Exception:
            self.shutdown()
            raise

    def _tick(self):
        """Check due reminders on the GUI thread and schedule the next tick."""
        self._timer = None
        if self._closed:
            return
        try:
            self.onReminder()
        finally:
            if not self._closed:
                self._timer = self.__tkWindow.after(1000, self._tick)

    def _onWindowDestroyed(self, event):
        """Stop polling when the application window itself is destroyed."""
        if event.widget is self.__tkWindow:
            self.shutdown()

    def onAddTask(self, event):
        """Consider all newly added tasks for future reminders."""
        self.__registerRemindersForTasks(event.values())

    def onRemoveTask(self, event):
        """Forget deleted tasks and dismiss any corresponding dialogs."""
        for item in event.values():
            self.__removeReminder(item)
            self._discardDialog(item)

    def onSetReminder(self, newValue, sender):
        """Refresh pending reminders and dismiss a dialog only if its date changed."""
        # newValue is a date (or None), and may belong to a descendant.
        deadline = sender.reminder(recursive=False)
        if sender in self._dialogs and self._dialog_deadlines[sender] != deadline:
            self._discardDialog(sender)
        self.__removeReminder(sender)
        if sender in self.taskList:
            self.__registerRemindersForTasks([sender])

    def onCompletionChanged(self, newValue, sender):
        """Forget completed tasks and reconsider reopened tasks."""
        if sender not in self.taskList:
            return
        if sender.completed():
            self.__removeReminder(sender)
            self._discardDialog(sender)
        else:
            self.__registerRemindersForTasks([sender])

    def onReminder(self):
        """Check reminders using the current domain time."""
        self.showReminderMessages(date.DateTime.now())

    def showReminderMessages(self, now):
        """Show each due reminder once; failed presentations are retried."""
        if self._closed:
            return
        now += date.TimeDelta(seconds=2)
        for item in tuple(self.__tasksWithReminders):
            if item not in self.__tasksWithReminders:
                continue
            if item.completed() or not item.reminder():
                self.__removeReminder(item)
                self._discardDialog(item)
            elif item not in self._dialogs and item not in self._presenting and item.reminder() <= now:
                try:
                    self.showReminderMessage(item)
                except Exception:
                    log.exception('Unable to present task reminder')

    def showReminderMessage(self, taskWithReminder, ReminderDialog=remindertk.ReminderDialog):
        """Open a non-modal dialog or use the selected external notifier.

        Only the external path applies the configured default immediately.
        Internal dialogs apply their own result in onCloseReminderDialog.
        """
        item = taskWithReminder
        if self._closed or item.completed() or item in self._dialogs or item in self._presenting:
            return None
        self._presenting.add(item)
        try:
            if not self.__useOwnReminderDialog():
                try:
                    self.__showReminderViaNotifier(item)
                except Exception:
                    log.exception('External reminder notifier failed; using internal dialog')
                else:
                    self.__snooze(item)
                    return None
            return self.__showReminderDialog(item, ReminderDialog)
        finally:
            self._presenting.discard(item)

    def __useOwnReminderDialog(self):
        """Return whether the configured notifier is the internal dialog."""
        notifier = self.settings.get('feature', 'notifier')
        return (notifier in ('Task Coach', 'Tkinter notifier Task Coach')
                or notify.AbstractNotifier.get(notifier) is None)

    def __showReminderDialog(self, item, ReminderDialog):
        """Retain the window until its result has been consumed."""
        deadline = item.reminder(recursive=False)
        dialog = ReminderDialog(self.__tkWindow, item, self.taskList,
                                self.effortList, self.settings,
                                on_close=self.onCloseReminderDialog)
        if not dialog._closed:
            if self._closed or item.reminder(recursive=False) != deadline:
                # The constructor can pump Tk events before returning.
                dialog.destroy()
            else:
                self._dialogs[item] = dialog
                self._dialog_deadlines[item] = deadline
        return dialog

    def __showReminderViaNotifier(self, item):
        """Send the optional legacy desktop notification with a Tk handle."""
        from . import artprovidertk
        notifier = notify.AbstractNotifier.get(self.settings.get('feature', 'notifier'))
        notifier.notify(_('%s Reminder') % meta.name, item.subject(),
                        artprovidertk.getIcon('taskcoach', desired_size=(32, 32)),
                        windowId=self.__tkWindow.winfo_id())

    def __snooze(self, item):
        """Apply the default delay for external notifications only."""
        minutes = self.settings.getint('view', 'defaultsnoozetime')
        item.snoozeReminder(date.TimeDelta(minutes=minutes))

    def onCloseReminderDialog(self, dialog, show=True):
        """Consume a closed dialog once and optionally open the task editor."""
        item = dialog.task
        if self._dialogs.get(item) is not dialog:
            return None
        self._dialogs.pop(item)
        self._dialog_deadlines.pop(item, None)
        if self._closed or item not in self.taskList or item.completed():
            self.__removeReminder(item)
            return None
        if not dialog.ignoreSnoozeOption:
            # Zero is meaningful: the domain disables this occurrence.
            item.snoozeReminder(dialog.snooze)
        else:
            self.__removeReminder(item)
        if dialog.openTaskAfterClose:
            return self.openTaskEditor(item, show=show)
        return None

    def _discardDialog(self, item):
        """Destroy a stale window without applying any user action."""
        dialog = self._dialogs.pop(item, None)
        self._dialog_deadlines.pop(item, None)
        if dialog is not None:
            dialog.destroy()

    def requestUserAttention(self):
        """Raise active reminders without forcing focus on the main window."""
        for dialog in tuple(self._dialogs.values()):
            if not dialog._closed:
                dialog.lift()

    def __registerRemindersForTasks(self, tasks):
        """Track pending tasks regardless of whether the date is in the future."""
        for item in tasks:
            if not item.completed() and item.reminder() and item.reminder() < date.DateTime():
                self.__tasksWithReminders.add(item)

    def __removeRemindersForTasks(self, tasks):
        """Remove a sequence of tasks from the pending collection."""
        for item in tasks:
            self.__removeReminder(item)

    def __registerReminder(self, item):
        """Compatibility helper for adding one task to the pending set."""
        self.__registerRemindersForTasks([item])

    def __removeReminder(self, item):
        """Forget one pending task, safely even if it is already absent."""
        self.__tasksWithReminders.discard(item)

    def openTaskEditor(self, taskWithReminder, show=True):
        """Construct the editor using its current Tk constructor signature."""
        from .dialog.editor import TaskEditor
        editor = TaskEditor(self.__tkWindow, [taskWithReminder], self.settings,
                            self.taskList, self.__mainWindow.taskFile, bitmap='edit')
        if show:
            editor.show()
        else:
            editor.withdraw()
        return editor

    def shutdown(self):
        """Cancel polling, unsubscribe from the model and destroy all reminders."""
        if self._closed:
            return
        self._closed = True
        if self._timer is not None:
            try:
                self.__tkWindow.after_cancel(self._timer)
            except tk.TclError:
                pass
            self._timer = None
        if self._destroy_binding is not None:
            try:
                self.__tkWindow.unbind('<Destroy>', self._destroy_binding)
            except tk.TclError:
                pass
            self._destroy_binding = None
        try:
            self.removeInstance()
        finally:
            for item in tuple(self._dialogs):
                self._discardDialog(item)
            self.__tasksWithReminders.clear()
            self._presenting.clear()


# Historical name for callers shared with the wx implementation.
ReminderController = ReminderControllerTk
