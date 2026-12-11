"""Isolated reminder regression tests, using actual Tk widgets under Xvfb.

Run next to the two proposed modules: xvfb-run -a python -m unittest -v test_remindertk
The domain, event bus and editor are explicit test doubles, not Task Coach.
"""
import datetime
import importlib.util
from pathlib import Path
import sys
import tkinter as tk
import types
import unittest
from unittest.mock import Mock, patch


class Delta(datetime.timedelta):
    def minutes(self):
        return self.total_seconds() / 60


class DateTime(datetime.datetime):
    def __new__(cls, *args, **kwargs):
        return super().__new__(cls, *(args or (9999, 12, 31)), **kwargs)


class Bus:
    def __init__(self):
        self.listeners = []

    def subscribe(self, callback, topic):
        self.listeners.append((callback, topic))

    def send(self, topic, **kwargs):
        for callback, subscribed in self.listeners[:]:
            if topic == subscribed:
                callback(**kwargs)

    def remove(self, owner):
        self.listeners[:] = [(c, t) for c, t in self.listeners if c.__self__ is not owner]


class Settings:
    def __init__(self):
        self.data = {'snoozetimes': ['5', 10, '30', 'bad'], 'defaultsnoozetime': 10,
                     'replacedefaultsnoozetime': False, 'sayreminder': False, 'notifier': 'Task Coach'}

    def get(self, section, key):
        return self.data[key]

    def getlist(self, section, key):
        return self.get(section, key)

    def getint(self, section, key):
        return int(self.get(section, key))

    def getboolean(self, section, key):
        return bool(self.get(section, key))

    def set(self, section, key, value):
        self.data[key] = value

    setboolean = set


class Task:
    def __init__(self, bus, when=None):
        self.bus = bus
        self.when = when or DateTime.now() - Delta(minutes=1)
        self.done = False
        self.tracked = False
        self.snoozes = []

    def subject(self, recursive=False):
        return 'Example task'

    def reminder(self, recursive=False):
        return self.when

    def completed(self):
        return self.done

    def isBeingTracked(self):
        return self.tracked

    @classmethod
    def completionDateTimeChangedEventType(cls):
        return 'completed'

    @classmethod
    def trackingChangedEventType(cls):
        return 'tracking'

    @classmethod
    def reminderChangedEventType(cls):
        return 'reminder'

    def snoozeReminder(self, duration):
        self.snoozes.append(duration)
        self.when = DateTime.now() + duration if duration else None
        self.bus.send('reminder', newValue=self.when, sender=self)


class Tasks(list):
    def addItemEventType(self):
        return 'add'

    def removeItemEventType(self):
        return 'remove'


class Event:
    def __init__(self, *items):
        self.items = items

    def values(self):
        return iter(self.items)


def load_modules(bus, observers):
    """Load production modules with explicit, isolated dependency doubles."""
    class Observer:
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)

        def registerObserver(self, callback, **kwargs):
            observers.append((callback, kwargs))

        def removeInstance(self):
            observers[:] = [(c, k) for c, k in observers if c.__self__ is not self]
            bus.remove(self)

    def complete(tasks, selected):
        for item in selected:
            item.done = True
            bus.send('completed', newValue=True, sender=item)

    def start(tasks, selected):
        for item in selected:
            item.tracked = True
            bus.send('tracking', newValue=True, sender=item)

    def stop(efforts):
        for item in efforts:
            item.tracked = False
            bus.send('tracking', newValue=False, sender=item)

    def factory(fn):
        return lambda *args: types.SimpleNamespace(do=lambda: fn(*args))

    package = types.ModuleType('taskcoachlib')
    package.__path__ = []
    package.patterns = types.SimpleNamespace(Observer=Observer)
    package.meta = types.SimpleNamespace(name='Task Coach')
    package.render = types.SimpleNamespace(dateTime=str)
    package.speak = types.SimpleNamespace()
    package.notify = types.SimpleNamespace(AbstractNotifier=types.SimpleNamespace(get=lambda name: None))
    package.command = types.SimpleNamespace(MarkCompletedCommand=factory(complete),
                                            StartEffortCommand=factory(start), StopEffortCommand=factory(stop))
    domain = types.ModuleType('taskcoachlib.domain')
    domain.date = types.SimpleNamespace(TimeDelta=Delta, DateTime=DateTime,
                                       snoozeChoices=[(0, 'No snooze'), (5, '5 minutes'), (10, '10 minutes'), (30, '30 minutes'), (60, '1 hour')])
    domain.task = types.SimpleNamespace(Task=Task)
    gui = types.ModuleType('taskcoachlib.guitk')
    gui.__path__ = []
    dialogs = types.ModuleType('taskcoachlib.guitk.dialog')
    dialogs.__path__ = []
    pubsub = types.ModuleType('pubsub')
    pubsub.pub = bus
    i18n = types.ModuleType('taskcoachlib.i18n')
    i18n._ = lambda x: x
    modules = {'taskcoachlib': package, 'taskcoachlib.domain': domain, 'taskcoachlib.guitk': gui,
               'taskcoachlib.guitk.dialog': dialogs, 'pubsub': pubsub, 'taskcoachlib.i18n': i18n}
    # Works either in the download directory or in guitk/dialog/.
    here = Path(__file__).resolve().parent
    controller_path = here / 'remindercontrollertk.py'
    if not controller_path.exists():
        controller_path = here.parent / 'remindercontrollertk.py'
    with patch.dict(sys.modules, modules):
        loaded = []
        for name, path in [('taskcoachlib.guitk.dialog.remindertk', here / 'remindertk.py'),
                           ('taskcoachlib.guitk.remindercontrollertk', controller_path)]:
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded.append(module)
    return loaded


class ReminderTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.bus, self.observers = Bus(), []
        self.dialog_module, self.controller_module = load_modules(self.bus, self.observers)
        self.settings = Settings()
        self.task = Task(self.bus)
        self.tasks = Tasks([self.task])
        self.controller = None

    def tearDown(self):
        if self.controller:
            self.controller.shutdown()
        self.root.destroy()

    def dialog(self, callback=None):
        return self.dialog_module.ReminderDialog(self.root, self.task, self.tasks, self.tasks, self.settings, on_close=callback)

    def start_controller(self):
        self.controller = self.controller_module.ReminderControllerTk(self.root, self.tasks, self.tasks, self.settings)
        return self.controller

    def test_configured_durations_and_hidden_default(self):
        self.settings.data['defaultsnoozetime'] = 60
        choices, index = self.dialog_module.SnoozeOptions.choices(self.settings)
        self.assertEqual([0, 5, 10, 30], [m for m, _ in choices])
        self.assertEqual(1, index)

    def test_only_zero(self):
        self.settings.data['snoozetimes'] = []
        d = self.dialog()
        self.assertEqual(0, d.snoozeOptions.Selection)
        self.assertEqual(Delta(), d.snoozeOptions.selectedDuration())

    def test_close_captures_result_once(self):
        results = []
        d = self.dialog(results.append)
        d.snoozeOptions.SetSelection(3)
        d.replaceDefaultSnoozeTime.SetValue(True)
        d.onOk()
        d.onClose()
        self.assertEqual([d], results)
        self.assertEqual(Delta(minutes=30), d.snooze)
        self.assertEqual('30', self.settings.data['defaultsnoozetime'])
        self.assertFalse(self.bus.listeners)
        self.assertFalse(self.observers)

    def test_destroy_is_cancellation(self):
        results = []
        d = self.dialog(results.append)
        d.replaceDefaultSnoozeTime.set(True)
        d.destroy()
        d.destroy()
        self.assertEqual([], results)
        self.assertFalse(self.settings.data['replacedefaultsnoozetime'])
        self.assertFalse(self.bus.listeners)

    def test_tracking_both_directions(self):
        d = self.dialog()
        d.onStartOrStopTracking()
        self.assertTrue(self.task.tracked)
        self.assertEqual('Stop Tracking', d.startTracking.cget('text'))
        d.onStartOrStopTracking()
        self.assertFalse(self.task.tracked)
        self.assertEqual('Start Tracking', d.startTracking.cget('text'))

    def test_completion_and_removal_ignore_snooze(self):
        results = []
        d = self.dialog(results.append)
        d.onMarkTaskCompleted()
        self.assertTrue(self.task.completed())
        self.assertTrue(d.ignoreSnoozeOption)
        self.assertEqual([d], results)
        self.task.done = False
        d = self.dialog(results.append)
        d.onTaskRemoved(Event(self.task))
        self.assertTrue(d.ignoreSnoozeOption)
        self.assertEqual(2, len(results))

    def test_multiple_dialogs_no_grab_and_no_duplicates(self):
        other = Task(self.bus)
        self.tasks.append(other)
        c = self.start_controller()
        c.onReminder()
        c.onReminder()
        self.assertEqual(2, len(c._dialogs))
        self.assertIsNone(self.root.grab_current())
        self.assertEqual([], self.task.snoozes)
        c._dialogs[self.task].snoozeOptions.SetSelection(3)
        c._dialogs[self.task].onOk()
        c.onReminder()
        self.assertEqual([Delta(minutes=30)], self.task.snoozes)
        self.assertEqual(1, len(c._dialogs))

    def test_zero_disables_reminder_and_opens_editor(self):
        c = self.start_controller()
        c.onReminder()
        d = c._dialogs[self.task]
        d.snoozeOptions.SetSelection(0)
        with patch.object(c, 'openTaskEditor') as open_editor:
            d.onOpenTask()
            open_editor.assert_called_once_with(self.task, show=True)
        self.assertEqual([Delta()], self.task.snoozes)
        self.assertIsNone(self.task.reminder())
        c.onReminder()
        self.assertFalse(c._dialogs)

    def test_future_reminder_and_changed_date(self):
        self.task.when = DateTime.now() + Delta(hours=1)
        c = self.start_controller()
        c.onReminder()
        self.assertFalse(c._dialogs)
        c.showReminderMessages(self.task.when)
        d = c._dialogs[self.task]
        self.task.when += Delta(hours=1)
        self.bus.send('reminder', newValue=self.task.when, sender=self.task)
        self.assertTrue(d._closed)
        self.assertFalse(c._dialogs)
        self.assertEqual([], self.task.snoozes)

    def test_completion_controller_no_snooze(self):
        c = self.start_controller()
        c.onReminder()
        d = c._dialogs[self.task]
        d.onMarkTaskCompleted()
        self.assertTrue(d._closed)
        self.assertEqual([], self.task.snoozes)
        self.assertFalse(c._dialogs)

    def test_tk_internal_notifier_name_uses_dialog(self):
        self.settings.data['notifier'] = 'Tkinter notifier Task Coach'
        c = self.start_controller()
        with patch.object(self.controller_module.notify.AbstractNotifier, 'get', return_value=Mock()):
            c.onReminder()
        self.assertIn(self.task, c._dialogs)
        self.assertEqual([], self.task.snoozes)

    def test_external_notifier_snoozes_once(self):
        self.settings.data['notifier'] = 'External'
        c = self.start_controller()
        with patch.object(self.controller_module.notify.AbstractNotifier, 'get', return_value=Mock()), \
             patch.object(c, '_ReminderControllerTk__showReminderViaNotifier') as notify:
            c.onReminder()
            c.onReminder()
            notify.assert_called_once_with(self.task)
        self.assertFalse(c._dialogs)
        self.assertEqual([Delta(minutes=10)], self.task.snoozes)

    def test_remove_task_dismisses_window(self):
        c = self.start_controller()
        c.onReminder()
        d = c._dialogs[self.task]
        self.tasks.remove(self.task)
        c.onRemoveTask(Event(self.task))
        self.assertTrue(d._closed)
        self.assertEqual([], self.task.snoozes)
        c.onReminder()
        self.assertFalse(c._dialogs)

    def test_shutdown_cancels_pending_windows_and_observers(self):
        c = self.start_controller()
        c.onReminder()
        c.shutdown()
        c.shutdown()
        self.assertIsNone(c._timer)
        self.assertFalse(c._dialogs)
        self.assertFalse(self.bus.listeners)
        self.assertFalse(self.observers)
        self.assertEqual([], self.task.snoozes)

    def test_controller_accepts_main_window_wrapper(self):
        main_window = types.SimpleNamespace(root=self.root)
        self.controller = self.controller_module.ReminderControllerTk(
            main_window, self.tasks, self.tasks, self.settings
        )
        self.assertIsNotNone(self.controller._timer)
        self.assertIsNotNone(self.controller._destroy_binding)
        self.controller._onWindowDestroyed(types.SimpleNamespace(widget=self.root))

        self.assertTrue(self.controller._closed)
        self.assertIsNone(self.controller._timer)


if __name__ == '__main__':
    unittest.main()
