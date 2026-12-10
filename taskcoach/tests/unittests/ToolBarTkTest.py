"""Integration tests for the toolbar editor (run with a Tk display)."""
import tkinter as tk
import unittest
from taskcoachlib.guitk.dialog.toolbartk import ToolBarEditor


class Command:
    def __init__(self, name):
        self.name = name

    def uniqueName(self):
        return self.name

    def getHelpText(self):
        return self.name


class Toolbar:
    def __init__(self):
        self.saved = []

    def visibleUICommands(self):
        return [Command('A'), None, Command('B')]

    def uiCommands(self, cache=False):
        return [Command('A'), Command('B'), 1, Command('C')]

    def savePerspective(self, value):
        self.saved.append(value)


class Settings:
    def getboolean(self, *args):
        return False


class ToolBarTkTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.update()
        self.toolbar = Toolbar()
        self.dialog = ToolBarEditor(self.toolbar, Settings(), self.root, 'Custom title')
        self.root.update()
        self.editor = self.dialog._interior_frame

    def tearDown(self):
        self.root.destroy()

    def select_available(self, index):
        tree = self.editor._remaining
        tree.select(tree.get_children()[index])

    def select_visible(self, index):
        tree = self.editor._tools
        tree.select(tree.get_children()[index])

    def test_title_and_buttons(self):
        self.assertEqual(self.dialog.title(), 'Custom title')
        self.assertTrue(self.dialog._buttons_frame.winfo_exists())

    def test_remove_and_add_by_name(self):
        self.select_available(2)
        self.editor._add()
        self.assertEqual(self.editor.getToolBarPerspective(), 'A, Separator, B')
        self.select_visible(0)
        self.editor._remove()
        self.select_available(2)
        self.editor._add()
        self.assertEqual(self.editor.getToolBarPerspective(), 'Separator, B, A')

    def test_repeated_structural_tools(self):
        for index in (0, 0, 1, 1):
            self.select_available(index)
            self.editor._add()
        self.assertEqual(self.editor.getToolBarPerspective(), 'A, Separator, B, Separator, Separator, Spacer, Spacer')

    def test_move_and_boundaries(self):
        self.select_visible(0)
        self.editor._step(-1)
        self.editor._step(1)
        self.assertEqual(self.editor.getToolBarPerspective(), 'Separator, A, B')
        self.editor._move(2, 0)
        self.assertEqual(self.editor.getToolBarPerspective(), 'B, Separator, A')

    def test_reset_cancel(self):
        self.editor.resetToDefault()
        self.assertEqual(self.editor.getToolBarPerspective(), 'A, B, Spacer, C')
        self.dialog.cancel()
        self.assertEqual(self.toolbar.saved, [])

    def test_save(self):
        self.dialog.ok()
        self.assertEqual(self.toolbar.saved, ['A, Separator, B'])

    def test_clear_references(self):
        tree = self.editor._tools
        tree.delete(tree.get_children()[0])
        self.assertEqual(len(tree._item_to_object), 2)
        tree.clear()
        self.assertEqual(tree._item_to_object, {})

    def test_empty(self):
        for _ in range(3):
            self.select_visible(0)
            self.editor._remove()
        self.assertEqual(self.editor.getToolBarPerspective(), '')
        self.assertTrue(self.editor._hide.instate(['disabled']))


if __name__ == '__main__':
    unittest.main()
