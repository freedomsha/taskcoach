# -*- coding: utf-8 -*-
"""Task Coach - Your friendly task manager.
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 3 of the License, or any later version.
This program is distributed WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See <https://www.gnu.org/licenses/>.

Non-modal reminder windows. The controller alone applies the snooze result
and opens the task editor. All callbacks must run on the Tk GUI thread.
"""
import logging
import tkinter as tk
from tkinter import ttk

from pubsub import pub
from taskcoachlib import command, meta, patterns, render, speak
from taskcoachlib.domain import date
from taskcoachlib.i18n import _

log = logging.getLogger(__name__)


class SnoozeOptions(ttk.Combobox):
    """Read-only list of configured durations, with a TimeDelta per item."""

    def __init__(self, parent, settings, *args, **kwargs):
        """Populate the list using the domain catalogue and user settings."""
        kwargs['state'] = 'readonly'
        super().__init__(parent, *args, **kwargs)
        self.settings = settings
        self._durations = []
        self._setup_options()

    @staticmethod
    def choices(settings):
        """Return visible (minutes, label) pairs and the initial index.

        Follow the wx behaviour: only enabled durations, plus zero. If the
        default is hidden or invalid, use the first positive visible option.
        """
        wanted = {0}
        try:
            configured = settings.getlist('view', 'snoozetimes')
        except (ValueError, TypeError, SyntaxError):
            configured = []
            log.warning('Invalid snoozetimes preference')
        if not isinstance(configured, (list, tuple, set)):
            log.warning('Invalid snoozetimes list: %r', configured)
            configured = []
        for value in configured:
            try:
                wanted.add(int(value))
            except (TypeError, ValueError, OverflowError):
                log.warning('Invalid snooze duration: %r', value)
        try:
            default = settings.getint('view', 'defaultsnoozetime')
        except (ValueError, TypeError):
            default = None
        choices = [(m, label) for m, label in date.snoozeChoices if m in wanted]
        if not choices:
            choices = [(0, _("Don't snooze"))]
        fallback = next((i for i, (m, _) in enumerate(choices) if m > 0), 0)
        index = next((i for i, (m, _) in enumerate(choices) if m == default), fallback)
        return choices, index

    def _setup_options(self):
        """Refresh both labels and their parallel duration list."""
        choices, index = self.choices(self.settings)
        self._durations = [date.TimeDelta(minutes=m) for m, _label in choices]
        self.configure(values=[label for _m, label in choices])
        self.current(index)

    def GetClientData(self, index):
        """Return the duration at index, or None for an invalid index."""
        return self._durations[index] if 0 <= index < len(self._durations) else None

    @property
    def Selection(self):
        """Compatibility with the historical wx reminder controller."""
        return self.current()

    def GetSelection(self):
        """Return the current index (-1 if no item is selected)."""
        return self.current()

    def SetSelection(self, index):
        """Select an item by index; -1 clears the selection."""
        if index == -1:
            self.set('')
        else:
            self.current(index)

    def selectedDuration(self):
        """Return a TimeDelta, treating a missing selection as no snooze."""
        selected = self.GetClientData(self.current())
        return selected if selected is not None else date.TimeDelta()


class _BooleanVar(tk.BooleanVar):
    """Tk variable retaining the two historical checkbox accessors."""

    def GetValue(self):
        """Return the checkbox value."""
        return self.get()

    def SetValue(self, value):
        """Change the checkbox value."""
        self.set(value)


class ReminderDialog(patterns.Observer, tk.Toplevel):
    """Display one task reminder and expose the user's decision on close.

    ``on_close`` receives this dialog after destruction, exactly once for a
    normal close. Direct destroy() is cancellation (e.g. application exit)
    and never invokes the callback or writes preferences. No grab is taken.
    """

    def __init__(self, parent, task, task_list, effort_list, settings,
                 *args, on_close=None, **kwargs):
        """Build the reminder and subscribe only after controls exist."""
        self.task = task
        self.taskList = task_list
        self.effortList = effort_list
        self.settings = settings
        self.openTaskAfterClose = False
        self.ignoreSnoozeOption = False
        self.snooze = date.TimeDelta()
        self._closed = False
        self._closing = False
        self._on_close_callback = on_close
        self._tracking_image = None
        self._window_image = None
        super().__init__(parent, *args, **kwargs)
        try:
            self.withdraw()
            self.title(_('%(name)s reminder - %(task)s') % {
                'name': meta.name, 'task': task.subject(recursive=True)})
            self._create_widgets()
            self.protocol('WM_DELETE_WINDOW', self.onClose)
            self.bind('<Escape>', self.onOk, add='+')
            self._subscribe()
            self._set_window_icon()
            self._center()
            self.deiconify()
            self.lift()
            self.okButton.focus_set()
            if settings.getboolean('feature', 'sayreminder'):
                try:
                    speak.Speaker().say('"%s: %s"' % (_('Reminder'), task.subject()))
                except Exception:
                    log.exception('Unable to speak reminder')
        except Exception:
            self.destroy()
            raise

    def _subscribe(self):
        """Subscribe to Task Coach removal, completion and effort events."""
        self.registerObserver(self.onTaskRemoved,
                              eventType=self.taskList.removeItemEventType(),
                              eventSource=self.taskList)
        pub.subscribe(self.onTaskCompletionDateChanged,
                      self.task.completionDateTimeChangedEventType())
        pub.subscribe(self.onTrackingChanged, self.task.trackingChangedEventType())

    def _center(self):
        """Position the requested window size within the screen."""
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 2)
        self.geometry(f'+{x}+{y}')

    def _icon(self, name):
        """Load a project icon, falling back to text if unavailable."""
        try:
            from taskcoachlib.guitk import artprovidertk
            return artprovidertk.getIcon(name, desired_size=(16, 16))
        except Exception:
            log.debug('Reminder icon %s unavailable', name, exc_info=True)
            return None

    def _set_window_icon(self):
        """Install the application icon when the provider supplies one."""
        self._window_image = self._icon('taskcoach')
        if self._window_image is not None:
            try:
                self.iconphoto(False, self._window_image)
            except tk.TclError:
                log.debug('Window icon unavailable', exc_info=True)

    def _create_widgets(self):
        """Create all controls with real Tk commands and explicit tab order."""
        frame = ttk.Frame(self, padding=15)
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(1, weight=1)
        # Create OK first so that Tab from the initial focus reaches the task.
        self.okButton = ttk.Button(frame, text=_('OK'), command=self.onOk)
        self.okButton.grid(row=4, column=1, sticky='e', pady=(12, 0))
        ttk.Label(frame, text=_('Task') + ':').grid(row=0, column=0, sticky='w')
        panel = ttk.Frame(frame)
        panel.grid(row=0, column=1, sticky='ew', padx=5, pady=2)
        self.openTask = ttk.Button(panel, text=self.task.subject(recursive=True),
                                   command=self.onOpenTask)
        self.openTask.pack(side='left', fill='x', expand=True)
        self.startTracking = ttk.Button(panel, command=self.onStartOrStopTracking,
                                        compound='left')
        self.startTracking.pack(side='left', padx=(5, 0))
        self.setTrackingIcon()
        ttk.Label(frame, text=_('Reminder Date/time') + ':').grid(row=1, column=0, sticky='w')
        ttk.Label(frame, text=render.dateTime(self.task.reminder())).grid(row=1, column=1, sticky='w', padx=5, pady=2)
        ttk.Label(frame, text=_('Snooze') + ':').grid(row=2, column=0, sticky='w')
        self.snoozeOptions = SnoozeOptions(frame, self.settings)
        self.snoozeOptions.grid(row=2, column=1, sticky='ew', padx=5, pady=2)
        self.replaceDefaultSnoozeTime = _BooleanVar(master=self, value=self.settings.getboolean('view', 'replacedefaultsnoozetime'))
        ttk.Checkbutton(frame, text=_('Also make this the default snooze time for future reminders'), variable=self.replaceDefaultSnoozeTime).grid(row=3, column=1, sticky='w', padx=5, pady=5)
        self.markCompleted = ttk.Button(frame, text=_('Mark task completed'), command=self.onMarkTaskCompleted)
        self.markCompleted.grid(row=4, column=0, sticky='w', pady=(12, 0))
        self._update_completed_state()

    def _update_completed_state(self):
        """Disable completion and tracking for a completed task."""
        state = ['disabled'] if self.task.completed() else ['!disabled']
        self.markCompleted.state(state)
        self.startTracking.state(state)

    def onOpenTask(self, event=None):
        """Ask the controller to open the editor after closing."""
        if not self._closed and not self._closing:
            self.openTaskAfterClose = True
            self.onClose()

    def onStartOrStopTracking(self, event=None):
        """Execute the appropriate undoable effort command."""
        if self._closed or self._closing or self.task.completed():
            return
        if self.task.isBeingTracked():
            command.StopEffortCommand(self.effortList).do()
        else:
            command.StartEffortCommand(self.taskList, [self.task]).do()
        self.setTrackingIcon()

    def onTrackingChanged(self, newValue, sender):
        """Refresh tracking state only for the displayed task."""
        if sender == self.task and not self._closed and not self._closing:
            self.setTrackingIcon()

    def setTrackingIcon(self):
        """Update the tracking action label and optional clock icon."""
        if self._closed:
            return
        tracked = self.task.isBeingTracked()
        self._tracking_image = self._icon('clock_stop_icon' if tracked else 'clock_icon')
        self.startTracking.configure(text=_('Stop Tracking') if tracked else _('Start Tracking'),
                                     image=self._tracking_image or '')

    def onMarkTaskCompleted(self, event=None):
        """Complete the task before closing; leave the window on failure."""
        if self._closed or self._closing or self.task.completed():
            return
        self.ignoreSnoozeOption = True
        try:
            command.MarkCompletedCommand(self.taskList, [self.task]).do()
        except Exception:
            if not self._closed:
                self.ignoreSnoozeOption = False
            raise
        if not self._closed:
            self.onClose()

    def onTaskRemoved(self, event):
        """Discard the result if the underlying task was removed."""
        if not self._closed and self.task in event.values():
            self.ignoreSnoozeOption = True
            self.openTaskAfterClose = False
            self.onClose()

    def onTaskCompletionDateChanged(self, newValue, sender):
        """Close without snoozing when the displayed task is completed."""
        if sender == self.task and not self._closed and not self._closing:
            if self.task.completed():
                self.ignoreSnoozeOption = True
                self.onClose()
            else:
                self._update_completed_state()

    def onClose(self, event=None):
        """Capture the result, persist preferences and notify once."""
        if self._closed or self._closing:
            return
        self._closing = True
        callback = self._on_close_callback
        try:
            self.ignoreSnoozeOption = self.ignoreSnoozeOption or self.task.completed()
            if not self.ignoreSnoozeOption:
                self.snooze = self.snoozeOptions.selectedDuration()
                replace = self.replaceDefaultSnoozeTime.get()
                if replace:
                    self.settings.set('view', 'defaultsnoozetime', str(int(self.snooze.minutes())))
                self.settings.setboolean('view', 'replacedefaultsnoozetime', replace)
        except Exception:
            self._closing = False
            raise
        self.destroy()
        if callback is not None:
            callback(self)

    def onOk(self, event=None):
        """Accept the selected duration; consume keyboard events."""
        self.onClose(event)
        return 'break' if event is not None else None

    def onSnooze(self, event=None):
        """Compatibility alias for accepting the reminder."""
        return self.onOk(event)

    def destroy(self):
        """Release all Task Coach subscriptions and Tk resources once."""
        if self._closed:
            return
        self._closed = True
        self._on_close_callback = None
        try:
            # Observer.removeInstance also removes all PubSub listeners of self.
            self.removeInstance()
        finally:
            super().destroy()
