"""Regression tests for editing real Task objects through a Tk tree cell."""

import tkinter as tk
from types import SimpleNamespace

import pytest

from taskcoachlib import config
from taskcoachlib.config import arguments


@pytest.fixture
def editor_tree(monkeypatch):
    monkeypatch.setattr(arguments, "CURRENT_GUI", "tk")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        if "display" not in str(error).lower():
            raise
        pytest.skip(str(error))
    root.geometry("480x250")
    try:
        # Keep the application startup import order, without starting the app.
        from taskcoachlib.application import tkapplication  # noqa: F401
        from taskcoachlib import patterns
        from taskcoachlib.domain import date, task
        from taskcoachlib.guitk.viewer import inplace_editortk, tasktk
        from taskcoachlib.widgetstk import itemctrltk, maskedtk, treectrltk

        monkeypatch.setattr(config.Settings, "migrateConfigurationFiles", lambda self: None)
        settings = config.Settings(load=False)
        monkeypatch.setattr(task.Task, "settings", settings, raising=False)
        monkeypatch.setattr(maskedtk.locale, "localeconv", lambda: {
            "decimal_point": ",", "thousands_sep": "\u202f",
        })
        history = patterns.CommandHistory()
        monkeypatch.setattr(history, "_CommandHistory__history", [])
        monkeypatch.setattr(history, "_CommandHistory__future", [])
        original_due = date.DateTime(2020, 1, 2, 8, 30, 45)
        obj = task.Task(
            subject="Editable task", hourlyFee=1234.56, fixedFee=1234.567,
            budget=date.TimeDelta(hours=2), dueDateTime=original_due,
        )
        assert obj.dueDateTime() == original_due
        viewer = SimpleNamespace(settings=settings)
        columns = [
            itemctrltk.Column(name, name, width=110, settings=settings,
                              editControl=editor,
                              editCallback=getattr(tasktk.Taskviewer, callback).__get__(viewer))
            for name, editor, callback in (
                ("hourlyFee", inplace_editortk.AmountCtrl, "onEditHourlyFee"),
                ("fixedFee", inplace_editortk.AmountCtrl, "onEditFixedFee"),
                ("dueDateTime", tasktk.DueDateTimeCtrl, "onEditDueDateTime"),
                ("budget", inplace_editortk.BudgetCtrl, "onEditBudget"),
            )
        ]
        other = tk.Entry(root)
        other.pack(side="bottom")
        tree = treectrltk.TreeListCtrl(root, viewer, columns)
        row = tree.insert("", "end")
        tree.SetItemPyData(row, obj)
        tree.pack(fill="both", expand=True)
        root.update()
        root.focus_force()
        root.update()
        yield SimpleNamespace(
            root=root, tree=tree, row=row, other=other, task=obj,
            date=date, original_due=original_due, history=history, click_time=1000,
        )
    finally:
        root.destroy()


def open_cell(context, column):
    x, y, w, h = context.tree.bbox(context.row, column)
    for offset in (0, 80):
        time = context.click_time + offset
        context.tree.event_generate(
            "<ButtonPress-1>", x=x + w // 2, y=y + h // 2, time=time,
        )
        context.tree.event_generate(
            "<ButtonRelease-1>", x=x + w // 2, y=y + h // 2, time=time + 20,
        )
    context.click_time += 1000
    context.root.update()
    editor = context.tree._entry
    assert editor is not None
    entry = next(child for child in context.tree._edit_descendants(editor)
                 if child.winfo_class() == "TEntry")
    assert context.root.focus_get() is entry
    return entry


def submit(context, entry, text=None, focus_out=False):
    if text is not None:
        entry.delete(0, "end")
        entry.insert(0, text)
        entry.event_generate("<KeyRelease>", keysym="a")
        assert entry.get() == text
    if focus_out:
        context.other.focus_set()
    else:
        entry.event_generate("<Return>")
    context.root.update()


@pytest.mark.parametrize(
    "column,text,expected,focus_out",
    [
        ("hourlyFee", None, 1234.56, False),
        ("fixedFee", None, 1234.567, True),
        ("hourlyFee", "2 345,70", 2345.70, True),
        ("fixedFee", "0", 0.0, False),
        ("hourlyFee", "1,234.56", None, True),
        ("fixedFee", "NaN", None, False),
        ("hourlyFee", "1 2,00", None, False),
    ],
)
def test_inline_fee_accepts_local_amount_without_overwriting_on_error(
    editor_tree, column, text, expected, focus_out,
):
    ctx = editor_tree
    fee = getattr(ctx.task, column)
    original = fee()
    entry = open_cell(ctx, column)
    assert entry.get() == "1\u202f234,56" or entry.get() == "1\u202f234,57"
    submit(ctx, entry, text, focus_out)
    if expected is None:
        assert fee() == original
        assert ctx.tree._entry is not None
        assert entry.get() == text
    else:
        assert fee() == expected
        assert ctx.tree._entry is None
        if original != expected:
            ctx.history.undo()
            assert fee() == original


@pytest.mark.parametrize("text,focus_out", [
    (None, False), ("25/02/2020 14:15", False), ("26/02/2020 11:00", True),
    ("31/02/2020 08:30", True), ("", False),
])
def test_inline_due_date_reads_current_text_and_uses_domain_date(editor_tree, text, focus_out):
    ctx = editor_tree
    entry = open_cell(ctx, "dueDateTime")
    assert entry.get() == "02/01/2020 08:30"
    submit(ctx, entry, text, focus_out)
    value = ctx.task.dueDateTime()
    if text == "31/02/2020 08:30":
        assert ctx.tree._entry is not None
        assert value == ctx.original_due
        assert entry.get() == text
        return

    assert ctx.tree._entry is None
    assert isinstance(value, ctx.date.DateTime)
    expected = {
        None: ctx.original_due,
        "25/02/2020 14:15": ctx.date.DateTime(2020, 2, 25, 14, 15),
        "26/02/2020 11:00": ctx.date.DateTime(2020, 2, 26, 11),
        "": ctx.date.DateTime(),
    }[text]
    assert value == expected
    if expected != ctx.original_due:
        ctx.history.undo()
        assert ctx.task.dueDateTime() == ctx.original_due


@pytest.mark.parametrize("text,expected", [("03:04:05", 11045), ("3:70:05", None)])
def test_inline_budget_does_not_replace_invalid_input_with_zero(editor_tree, text, expected):
    ctx = editor_tree
    entry = open_cell(ctx, "budget")
    submit(ctx, entry, text)
    if expected is None:
        assert ctx.tree._entry is not None
        assert ctx.task.budget() == ctx.date.TimeDelta(hours=2)
    else:
        assert ctx.tree._entry is None
        assert ctx.task.budget() == ctx.date.TimeDelta(seconds=expected)
