"""Use the live Task/PyPubSub/Tk path, not fake reminder events."""

import tkinter as tk
from types import SimpleNamespace

import pytest

from taskcoachlib import config
from taskcoachlib.config import arguments


@pytest.fixture
def reminders(monkeypatch):
    monkeypatch.setattr(arguments, "CURRENT_GUI", "tk")
    from taskcoachlib.domain import date, effort, task
    from taskcoachlib.guitk import remindercontrollertk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        if "display" not in str(exc).lower():
            raise
        pytest.skip(str(exc))
    root.withdraw()
    # The application's art provider uses Tk's default interpreter.
    monkeypatch.setattr(tk, "_default_root", root)
    controller = None
    efforts = None
    try:
        monkeypatch.setattr(config.Settings, "migrateConfigurationFiles", lambda self: None)
        settings = config.Settings(load=False)
        settings.set("feature", "notifier", "Task Coach")
        settings.setboolean("feature", "sayreminder", False)
        monkeypatch.setattr(task.Task, "settings", settings, raising=False)

        child = task.Task(subject="Sous-tâche")
        parent = task.Task(subject="Tâche parente", children=[child])
        tasks = task.TaskList()
        tasks.append(parent)
        assert parent in tasks and child in tasks
        efforts = effort.EffortList(tasks)
        controller = remindercontrollertk.ReminderControllerTk(
            root, tasks, efforts, settings
        )
        yield SimpleNamespace(
            controller=controller, parent=parent, child=child,
            date=date, root=root, now=date.DateTime.now(),
        )
    finally:
        if controller is not None:
            controller.shutdown()
        if efforts is not None:
            efforts.removeInstance()
        root.destroy()


def test_schedule_change_and_clear_reminder_for_a_real_task(reminders):
    c, item = reminders.controller, reminders.parent
    due = reminders.now + reminders.date.TimeDelta(minutes=30)
    moved = due + reminders.date.TimeDelta(minutes=30)
    c.showReminderMessages(due)
    assert not c._dialogs

    item.setReminder(due)
    c.showReminderMessages(due)
    window = c._dialogs[item]
    assert window.winfo_exists()

    item.setReminder(moved)
    assert not window.winfo_exists()
    assert not c._dialogs
    c.showReminderMessages(due)
    assert not c._dialogs
    c.showReminderMessages(moved)
    window = c._dialogs[item]
    assert window.winfo_exists()

    item.setReminder()
    assert not window.winfo_exists()
    c.showReminderMessages(moved)
    assert not c._dialogs
    assert item.reminder() is None


def test_child_update_preserves_parent_dialog_and_real_snooze_remains_pending(reminders):
    c, parent, child = reminders.controller, reminders.parent, reminders.child
    to = reminders.date.TimeDelta
    due = reminders.now + to(minutes=10)
    parent.setReminder(due)
    c.showReminderMessages(due)
    window = c._dialogs[parent]
    selected_delay = next(
        i for i in range(len(window.snoozeOptions._durations))
        if window.snoozeOptions._durations[i] > to()
    )
    window.snoozeOptions.SetSelection(selected_delay)
    delay = window.snoozeOptions.selectedDuration()

    child.setReminder(due + to(hours=1))
    assert c._dialogs[parent] is window
    assert window.winfo_exists()
    assert window.snoozeOptions.selectedDuration() == delay
    assert parent.reminder(recursive=False) == due

    before_snooze = reminders.date.DateTime.now()
    window.okButton.invoke()
    snoozed_until = parent.reminder(recursive=False)
    assert before_snooze + delay <= snoozed_until
    assert snoozed_until <= reminders.date.DateTime.now() + delay
    assert not window.winfo_exists()
    assert not c._dialogs
    c.showReminderMessages(snoozed_until - to(seconds=10))
    assert not c._dialogs
    c.showReminderMessages(snoozed_until)
    assert c._dialogs[parent].winfo_exists()


def test_deadline_changed_while_tk_is_constructing_reminder_dialog(reminders):
    c, item = reminders.controller, reminders.parent
    due = reminders.now + reminders.date.TimeDelta(minutes=30)
    moved = due + reminders.date.TimeDelta(minutes=30)
    item.setReminder(due)
    # ReminderDialog._center runs update_idletasks at construction.
    reminders.root.after_idle(item.setReminder, moved)
    c.showReminderMessages(due)
    assert item.reminder() == moved
    assert not c._dialogs
    assert not any(isinstance(widget, tk.Toplevel) for widget in reminders.root.winfo_children())

    c.showReminderMessages(moved)
    assert c._dialogs[item].winfo_exists()
