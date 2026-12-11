"""Integration of the Tk prerequisite checkbox with commands and the task file."""

import tkinter as tk
from types import SimpleNamespace

import pytest

from taskcoachlib import config, patterns
from taskcoachlib.config import arguments


@pytest.fixture
def prerequisite_page(monkeypatch, tmp_path):
    monkeypatch.setattr(arguments, "CURRENT_GUI", "tk")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        if "display" not in str(error).lower():
            raise
        pytest.skip(f"Tk requires a display: {error}")

    # Import in application order, without starting the main window or its timers.
    from taskcoachlib.guitk import artprovidertk, mainwindowtk  # noqa: F401
    from taskcoachlib.application.tkapplication import TkinterApplication
    from taskcoachlib.domain.task import Task
    from taskcoachlib.guitk.dialog.editor import PrerequisitesPage
    from taskcoachlib.persistence import TaskFile

    # The catalog caches Tk images; keep them local to this interpreter.
    monkeypatch.setattr(artprovidertk, "_icon_cache", {})

    callback_errors = []

    def report_error(exc_type, error, traceback):
        callback_errors.append(error.with_traceback(traceback))

    root.report_callback_exception = report_error
    root.geometry("1000x640")
    monkeypatch.setattr(config.Settings, "migrateConfigurationFiles", lambda self: None)
    settings = config.Settings(load=False)
    monkeypatch.setattr(Task, "settings", settings, raising=False)
    root.settings = settings
    # Commands may look up the main window. Reuse this test's Tk interpreter.
    app = SimpleNamespace(mainwindow=root, settings=settings)
    monkeypatch.setattr(TkinterApplication, "getInstance", lambda: app)

    task_file = TaskFile()
    path = str(tmp_path / "prerequisites.tsk")
    task_file.setFilename(path)
    task, prerequisite = Task(subject="Tâche A"), Task(subject="Tâche B")
    task_file.tasks().extend([task, prerequisite])
    history = patterns.CommandHistory()
    history.clear()

    page = PrerequisitesPage(
        [task], root, task_file, settings, "prerequisiteviewerintaskeditor"
    )
    page.pack(fill="both", expand=True)
    try:
        page.selected()
        root.update()
        yield SimpleNamespace(
            root=root, page=page, tree=page.viewer.widget, task=task,
            prerequisite=prerequisite, history=history, task_file=task_file,
            path=path, callback_errors=callback_errors, event_time=1000
        )
        if callback_errors:
            raise callback_errors[0]
    finally:
        try:
            page.close()
        finally:
            history.clear()
            task_file.close()
            root.destroy()


def _click_checkbox(ui):
    tree = ui.tree
    iid = tree.itemForObject(ui.prerequisite)
    assert iid and tree.GetItemType(iid) == 1
    x, y, width, height = tree.bbox(iid, "#0")
    midpoint = y + height // 2
    xs = [
        pixel for pixel in range(x, x + width)
        if "image" in tree.identify_element(pixel, midpoint).lower()
    ]
    assert xs, "La case à cocher doit être visible et cliquable"
    # Space synthetic clicks so Tk doesn't interpret them as a double-click.
    ux = xs[len(xs) // 2]
    tree.event_generate("<ButtonPress-1>", x=ux, y=midpoint, time=ui.event_time)
    tree.event_generate("<ButtonRelease-1>", x=ux, y=midpoint, time=ui.event_time + 40)
    ui.event_time += 1000
    ui.root.update()
    if ui.callback_errors:
        raise ui.callback_errors[0]


def _assert_link(ui, checked):
    assert ui.task.prerequisites() == ({ui.prerequisite} if checked else set())
    assert ui.prerequisite.dependencies() == ({ui.task} if checked else set())
    iid = ui.tree.itemForObject(ui.prerequisite)
    assert iid and ui.tree.GetItemCheckState(iid) is checked


def test_prerequisite_check_uncheck_undo_and_xml_roundtrip(prerequisite_page):
    ui = prerequisite_page
    own_iid = ui.tree.itemForObject(ui.task)
    assert own_iid and ui.tree.GetItemType(own_iid) == 0
    assert ui.tree.itemPopupMenu is not None
    assert ui.tree.columnPopupMenu is not None
    _assert_link(ui, False)

    _click_checkbox(ui)
    _assert_link(ui, True)
    _click_checkbox(ui)
    _assert_link(ui, False)
    ui.history.undo()
    ui.root.update()
    _assert_link(ui, True)
    ui.history.redo()
    ui.root.update()
    _assert_link(ui, False)
    ui.history.undo()
    ui.root.update()
    _assert_link(ui, True)

    from taskcoachlib.persistence import TaskFile
    from taskcoachlib.persistence.xml.writer import XMLWriter

    # Exercise XML persistence separately from TaskFile.mergeDiskChanges().
    with open(ui.path, "w", encoding="utf-8") as output:
        XMLWriter(output).write(
            ui.task_file.tasks(), ui.task_file.categories(), ui.task_file.notes(),
            ui.task_file.syncMLConfig(), ui.task_file.guid(),
        )
    with_file = TaskFile()
    try:
        with_file.load(ui.path)
        by_id = {task.id(): task for task in with_file.tasks()}
        task = by_id[ui.task.id()]
        prerequisite = by_id[ui.prerequisite.id()]
        assert task.prerequisites() == {prerequisite}
        assert prerequisite.dependencies() == {task}
    finally:
        with_file.close()


def test_non_final_checkbox_notification_does_not_change_model(prerequisite_page):
    from taskcoachlib.widgetstk.treectrltk import TreeCheckEvent

    ui = prerequisite_page
    iid = ui.tree.itemForObject(ui.prerequisite)
    ui.tree.checkCommand(TreeCheckEvent(ui.tree, iid, ui.prerequisite, True), final=False)
    _assert_link(ui, False)
    assert not ui.history.hasHistory()
