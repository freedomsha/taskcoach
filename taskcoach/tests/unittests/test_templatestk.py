"""Tests Tkinter et XML des modèles de Task Coach.

À exécuter depuis le répertoire taskcoach/ (après application du patch) :
    PYTHONPATH=. python /chemin/test_templatestk.py -v
Sous Linux sans écran : PYTHONPATH=. xvfb-run -a python /chemin/test_templatestk.py -v
"""
import io
import os
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from taskcoachlib import config, persistence
from taskcoachlib.domain.task import Task
from taskcoachlib.guitk.dialog import templatestk as module
from taskcoachlib.persistence.templatelist import TemplateList


class MemoryTemplateList:
    """Double de test : aucune écriture réelle, même pendant la validation."""

    def __init__(self, tasks):
        self.roots = list(tasks)
        self.calls = 0
        self.fail = False

    def tasks(self):
        return list(self.roots)

    def replaceTemplates(self, roots):
        self.calls += 1
        if self.fail:
            raise OSError("simulated write failure")
        self.roots = list(roots)


class TemplatesDialogTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.old_settings = getattr(Task, "settings", None)
        Task.settings = config.Settings(load=False)
        self.addCleanup(setattr, Task, "settings", self.old_settings)
        self.a = Task(subject="A")
        self.b = Task(subject="B")
        self.child = Task(subject="Child")
        self.a.addChild(self.child)
        self.backend = MemoryTemplateList([self.a, self.b])
        self.dialog = module.TemplatesDialog(self.root, self.backend, title="Test")
        self.root.update()
        self.tree = self.dialog._template_tree
        self.a_iid, self.b_iid = self.tree.get_children()
        self.child_iid = self.tree.get_children(self.a_iid)[0]

    def select(self, iid):
        self.tree.selection_set(iid)
        self.root.update()

    def test_title_and_no_selection(self):
        self.assertEqual(self.dialog.title(), "Test")
        self.assertTrue(self.dialog._btnDelete.instate(["disabled"]))
        self.assertTrue(self.dialog._subjectCtrl.instate(["disabled"]))

    def test_trace_and_cancel(self):
        self.select(self.a_iid)
        self.dialog._variables["subject"].set("Edited")
        self.dialog._variables["duedatetmpl"].set("Now")
        self.assertEqual(self.tree.item(self.a_iid, "text"), "Edited")
        self.assertEqual(self.a.subject(), "A")
        self.select(self.b_iid)
        self.select(self.a_iid)
        self.assertEqual(self.dialog._subjectCtrl.get(), "Edited")
        self.assertEqual(self.dialog._dueDateTimeCtrl.get(), "Now")
        self.dialog.cancel()
        self.assertEqual(self.backend.calls, 0)
        self.assertEqual(self.a.subject(), "A")

    def test_validation_from_variable_and_hidden_child(self):
        self.select(self.child_iid)
        self.dialog._variables["duedatetmpl"].set("not a time expression!!!")
        self.assertFalse(self.dialog._dueDateTimeCtrl.is_valid)
        self.assertTrue(self.dialog._dueDateTimeCtrl.instate(["invalid"]))
        self.select(self.b_iid)
        with patch.object(module.messagebox, "showerror"):
            self.assertFalse(self.dialog.ok())
        self.assertEqual(self.dialog._GetSelection(), self.child_iid)
        self.assertEqual(self.backend.calls, 0)
        self.dialog._variables["duedatetmpl"].set("Now")
        self.assertTrue(self.dialog._dueDateTimeCtrl.is_valid)

    def test_programmatic_entry_and_buttons(self):
        self.select(self.child_iid)
        self.assertTrue(self.dialog._btnDelete.instate(["disabled"]))
        self.dialog.onDelete()
        self.assertTrue(self.tree.exists(self.child_iid))
        self.select(self.a_iid)
        self.assertTrue(self.dialog._btnUp.instate(["disabled"]))
        self.assertFalse(self.dialog._btnDown.instate(["disabled"]))
        self.dialog._subjectCtrl.delete(0, "end")
        self.dialog._subjectCtrl.insert(0, "Renamed")
        self.assertEqual(self.tree.item(self.a_iid, "text"), "Renamed")

    def test_move_preserves_subtree_and_delete_purges_drafts(self):
        self.select(self.child_iid)
        self.dialog._variables["subject"].set("Draft")
        self.select(self.a_iid)
        self.tree.item(self.a_iid, open=False)
        self.dialog.OnDown()
        self.assertEqual(self.tree.get_children(), (self.b_iid, self.a_iid))
        self.assertEqual(self.tree.get_children(self.a_iid), (self.child_iid,))
        self.assertFalse(self.tree.item(self.a_iid, "open"))
        self.dialog.OnUp()
        self.dialog.onDelete()
        self.assertNotIn(self.child_iid, self.dialog._task_map)
        self.assertNotIn(id(self.child), self.dialog._edits)
        self.assertEqual(self.dialog._GetSelection(), self.b_iid)
        self.assertEqual(self.backend.calls, 0)

    def test_add_and_save(self):
        iid = self.dialog.onAdd()
        new = self.dialog._task_map[iid]
        for name, _, _ in module._DATE_FIELDS:
            self.assertIsNone(getattr(new, name))
        self.dialog._variables["subject"].set("New")
        self.dialog._variables["remindertmpl"].set("Now")
        self.dialog.OnUp()
        self.assertTrue(self.dialog.ok())
        self.assertEqual([t.subject() for t in self.backend.roots], ["A", "New", "B"])
        self.assertEqual(new.remindertmpl, "Now")
        self.assertEqual(self.backend.calls, 1)

    def test_save_failure_then_retry(self):
        self.select(self.a_iid)
        self.dialog._variables["subject"].set("Changed")
        self.backend.fail = True
        with patch.object(module.messagebox, "showerror"):
            self.assertFalse(self.dialog.ok())
        self.assertTrue(self.dialog.winfo_exists())
        self.assertEqual(self.a.subject(), "A")
        self.assertEqual(self.dialog._subjectCtrl.get(), "Changed")
        self.backend.fail = False
        self.assertTrue(self.dialog.ok())
        self.assertEqual(self.a.subject(), "Changed")

    def test_trace_removed_on_destroy(self):
        var = tk.StringVar(master=self.root, value="Now")
        entry = module.TimeExpressionEntry(self.root, textvariable=var)
        self.assertTrue(entry.is_valid)
        self.assertTrue(var.trace_info())
        entry.destroy()
        self.assertFalse(var.trace_info())
        var.set("invalid")


class TemplatePersistenceTest(unittest.TestCase):
    """Tests d'intégration : utilise les vraies classes XML et TemplateList."""

    def setUp(self):
        old = getattr(Task, "settings", None)
        Task.settings = config.Settings(load=False)
        self.addCleanup(setattr, Task, "settings", old)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def make_task(self, subject):
        task = Task(subject=subject)
        for name, _, _ in module._DATE_FIELDS:
            setattr(task, name, None)
        return task

    def test_xml_round_trip_nested_and_all_expressions(self):
        root = self.make_task("Root")
        child = self.make_task("Child")
        root.addChild(child)
        for attr, _, _ in module._DATE_FIELDS:
            setattr(root, attr, "Now")
        child.duedatetmpl = "Tomorrow"
        # output = io.BytesIO()
        output = io.StringIO()
        persistence.TemplateXMLWriter(output).write(root)
        content = output.getvalue()
        for attr, _, _ in module._DATE_FIELDS:
            # self.assertIn((attr + '="Now"').encode(), content)
            self.assertIn(attr + '="Now"', content)
        filename = os.path.join(self.directory.name, "test.tsktmpl")
        # with open(filename, "wb") as stream:
        with open(filename, "w") as stream:
            stream.write(content)
        # with open(filename, "rb") as stream:
        with open(filename, "r") as stream:
            loaded = persistence.TemplateXMLReader(stream).read()
        for attr, _, _ in module._DATE_FIELDS:
            self.assertEqual(getattr(loaded, attr), "Now")
        self.assertEqual(loaded.children()[0].duedatetmpl, "Tomorrow")

    def test_replace_reopen_order_delete_and_clear(self):
        backend = TemplateList(self.directory.name)
        a, b = self.make_task("A"), self.make_task("B")
        a.duedatetmpl = "Now"
        backend.replaceTemplates([a, b])
        first_names = backend.names()
        a.duedatetmpl = None
        backend.replaceTemplates([b, a])
        self.assertEqual(backend.names(), first_names[::-1])
        reopened = TemplateList(self.directory.name)
        self.assertEqual([t.subject() for t in reopened.tasks()], ["B", "A"])
        self.assertIsNone(reopened.tasks()[1].duedatetmpl)
        reopened.replaceTemplates([reopened.tasks()[1]])
        self.assertEqual([t.subject() for t in TemplateList(self.directory.name).tasks()], ["A"])
        self.assertFalse(os.path.exists(os.path.join(self.directory.name, first_names[1])))

    def test_serialization_failure_keeps_files(self):
        backend = TemplateList(self.directory.name)
        a = self.make_task("A")
        backend.replaceTemplates([a])
        def snapshot():
            result = {}
            for name in os.listdir(self.directory.name):
                with open(os.path.join(self.directory.name, name), "rb") as stream:
                    result[name] = stream.read()
            return result
        before = snapshot()
        with patch("taskcoachlib.persistence.templatelist.TemplateXMLWriter.write", side_effect=OSError("test")):
            with self.assertRaises(OSError):
                backend.replaceTemplates([self.make_task("B")])
        self.assertEqual(snapshot(), before)
        self.assertEqual(backend.tasks(), [a])


    def test_publication_failure_restores_xml_and_index(self):
        backend = TemplateList(self.directory.name)
        a, b = self.make_task("A"), self.make_task("B")
        backend.replaceTemplates([a, b])
        def snapshot():
            result = {}
            for name in os.listdir(self.directory.name):
                with open(os.path.join(self.directory.name, name), "rb") as stream:
                    result[name] = stream.read()
            return result
        before = snapshot()
        original_replace = os.replace
        def fail_index(src, dst):
            if os.path.basename(dst) == "list.pickle":
                raise OSError("simulated index publication failure")
            return original_replace(src, dst)
        a.setSubject("Changed")
        with patch("taskcoachlib.persistence.templatelist.os.replace", side_effect=fail_index):
            with self.assertRaises(OSError):
                backend.replaceTemplates([a, self.make_task("C")])
        self.assertEqual(snapshot(), before)
        self.assertEqual(backend.tasks(), [a, b])

    def test_reject_unsafe_legacy_expression(self):
        with self.assertRaises(ValueError):
            persistence.TemplateXMLReader.convert_old_format("__import__('os').getcwd()")


if __name__ == "__main__":
    unittest.main()
