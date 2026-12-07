"""Regression coverage for rebuilding the Tk task tree in list and tree modes."""

import tkinter as tk

import pytest

# Initialize the configuration before importing the Tk widgets, as at startup.
from taskcoachlib import config
from taskcoachlib.config import arguments


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError as error:
        if "display" not in str(error).lower():
            raise
        pytest.skip(f"Tk requires a display: {error}")
    window.withdraw()
    try:
        yield window
    finally:
        window.destroy()


@pytest.fixture
def task_tree(monkeypatch):
    monkeypatch.setattr(arguments, "CURRENT_GUI", "tk")
    from taskcoachlib.domain.task import Task
    from taskcoachlib.widgetstk.treectrltk import TreeListCtrl

    # No settings reads or migrations outside the test.
    monkeypatch.setattr(config.Settings, "migrateConfigurationFiles", lambda self: None)
    monkeypatch.setattr(Task, "settings", config.Settings(load=False), raising=False)
    visible_child = Task(subject="Sous-tâche visible")
    hidden_child = Task(subject="Sous-tâche filtrée")
    parent = Task(subject="Parent", children=[visible_child, hidden_child])
    return TreeListCtrl, parent, visible_child


class TaskAdapter:
    """Supply the same root projection as the task viewer in each mode."""

    def __init__(self, parent, child):
        self.parent = parent
        self.child = child
        self.tree_mode = True

    def isTreeViewer(self):
        return self.tree_mode

    def presentation(self):
        return [self.parent, self.child]

    def getRootItems(self):
        return [self.parent] if self.tree_mode else self.presentation()


def test_refresh_switches_between_list_and_tree_without_duplicates(root, task_tree):
    tree_class, parent, child = task_tree
    adapter = TaskAdapter(parent, child)
    tree = tree_class(
        root, adapter, columns=[], show_children=adapter.isTreeViewer
    )

    for index, tree_mode in enumerate((True, False, True)):
        adapter.tree_mode = tree_mode
        tree.RefreshAllItems()

        roots = tree.get_children("")
        if tree_mode:
            (parent_id,) = roots
            (child_id,) = tree.get_children(parent_id)
            assert tree.parent(child_id) == parent_id
        else:
            parent_id, child_id = roots
            assert tree.get_children(parent_id) == ()
            assert tree.parent(child_id) == ""

        assert tree.get_children(child_id) == ()
        if index == 0:
            tree.selection_set(child_id)
        assert tree.selection() == (child_id,)
        assert tree.curselection() == [child]


def test_default_tree_still_filters_children_using_presentation(root, task_tree):
    tree_class, parent, child = task_tree
    tree = tree_class(root, TaskAdapter(parent, child), columns=[])
    tree.RefreshAllItems()

    (parent_id,) = tree.get_children("")
    (child_id,) = tree.get_children(parent_id)
    tree.selection_set(child_id)
    assert tree.curselection() == [child]
