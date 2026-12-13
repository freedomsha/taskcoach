"""Tkinter regression tests for taskcoachlib.guitk.toolbarttk.

Run from the Task Coach Python source directory:
    python -m unittest discover -s /path/to/tests -p test_toolbarttk.py -v
Or point TOOLBAR_FILE at a standalone candidate; only in this latter mode
we supply minimal substitutes for the project's container and gear command.
A real Tk display is required (xvfb-run is suitable on Linux).
"""
import importlib.util
import os
import sys
import tkinter as tk
from tkinter import ttk
import types
import unittest
from unittest.mock import patch


def load_candidate():
    path = os.environ.get('TOOLBAR_FILE')
    if not path:
        from taskcoachlib.guitk import toolbarttk
        return toolbarttk
    # Standalone mode: exercise real Tk widgets with a minimal application
    # contract. These substitutes do not claim to test the real UICommand.
    for name in ('taskcoachlib', 'taskcoachlib.guitk',
                 'taskcoachlib.guitk.uicommand', 'taskcoachlib.guitk.dialog'):
        module = types.ModuleType(name)
        module.__path__ = []
        sys.modules[name] = module
    prefix = 'taskcoachlib.guitk.uicommand.'
    container = types.ModuleType(prefix+'uicommandcontainertk')
    class Mixin:
        def __init__(self, parent_window, tearoff=0):
            assert isinstance(parent_window, (tk.Tk, tk.Toplevel))
            self.__window = parent_window
        def mainWindow(self):
            return self.__window
        def appendUICommands(self, *commands):
            for command in commands:
                if command is None:
                    self.add_separator()
                elif isinstance(command, int):
                    self.appendUICommand(command)
                else:
                    self.appendUICommand(command)
    container.UICommandContainerMixin = Mixin
    sys.modules[container.__name__] = container
    commands = types.ModuleType(prefix+'uicommandtk')
    commands.EditToolBarPerspective = Gear
    sys.modules[commands.__name__] = commands
    dialog = types.ModuleType('taskcoachlib.guitk.dialog.toolbartk')
    dialog.ToolBarEditor = object
    sys.modules[dialog.__name__] = dialog
    spec = importlib.util.spec_from_file_location('toolbar_candidate', path)
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    return candidate


class Command:
    def __init__(self, name, kind='button'):
        self.name = self.id = name
        self.kind = kind
        self.calls = 0
        self.widget = None
        self.variable = None
        self.destroyed = 0
        self.fail = False
    def uniqueName(self):
        return self.name
    def activate(self):
        self.calls += 1
    def appendToToolBar(self, toolbar):
        if self.kind == 'check':
            self.variable = tk.BooleanVar(master=toolbar, value=False)
            w = tk.Checkbutton(toolbar, variable=self.variable, command=self.activate)
        elif self.kind == 'ttkcheck':
            self.variable = tk.BooleanVar(master=toolbar, value=False)
            w = ttk.Checkbutton(toolbar, variable=self.variable, command=self.activate)
        elif self.kind == 'radio':
            self.variable = tk.StringVar(master=toolbar, value='other')
            w = tk.Radiobutton(toolbar, variable=self.variable, value='selected', command=self.activate)
        elif self.kind == 'combo':
            w = ttk.Combobox(toolbar, values=['a', 'b'], state='readonly')
        else:
            w = tk.Button(toolbar, text=self.name, command=self.activate)
        self.widget = w
        w.pack(side='left', padx=2, pady=2)
        w.bind('<Destroy>', self.on_destroy, add='+')
        if self.fail:
            raise RuntimeError('deliberate widget failure')
        return w
    def on_destroy(self, event):
        self.destroyed += 1
        self.widget = None


class Gear(Command):
    def __init__(self, toolbar, editor, settings):
        super().__init__('EditToolBarPerspective')


class Separator:
    is_separator = True


class Owner:
    def __init__(self):
        self.a = Command('A')
        self.b = Command('B', 'check')
        self.c = Command('C', 'combo')
        self.commands = [self.a, Separator(), self.b, 1, self.c]
        self.perspective = ''
        self.factories = 0
        self.fail_save = False
    def createToolBarUICommands(self):
        self.factories += 1
        return self.commands
    def getToolBarPerspective(self):
        return self.perspective
    def saveToolBarPerspective(self, value):
        if self.fail_save:
            raise RuntimeError('save failed')
        self.perspective = value
    def settingsSection(self):
        return 'taskviewer'


class Settings:
    def getDefault(self, section, key):
        assert section == 'taskviewer'
        assert key == 'toolbarperspective'
        return 'B, A'


module = load_candidate()


class ToolbarTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.parent = tk.Frame(self.root)
        self.parent.pack()
        self.owner = Owner()
        # The real application's gear command expects a full MainWindow.
        from taskcoachlib.guitk.uicommand import uicommandtk
        self.gear_patch = patch.object(uicommandtk, 'EditToolBarPerspective', Gear)
        self.gear_patch.start()
        self.addCleanup(self.gear_patch.stop)
        self.bar = module.ToolBar(self.parent, self.owner, Settings(), size=(22, 22))
        self.bar.pack()
    def tearDown(self):
        self.root.destroy()
    def test_default_and_root(self):
        self.assertEqual(self.bar.perspective(), 'A,Separator,B,Spacer,C')
        self.assertIs(self.bar.mainWindow(), self.root)
        self.assertIs(self.bar.master, self.parent)
        self.assertEqual(self.bar.GetToolBitmapSize(), (22, 22))
        self.assertEqual(self.bar.GetToolSize(), (22, 22))
        self.assertEqual(self.bar.getToolIdByCommand('EditToolBarPerspective'), 'EditToolBarPerspective')
        self.assertEqual(self.bar.getToolIdByCommand('A'), 'A')
    def test_filter_and_cache(self):
        self.bar.loadPerspective(' B, A, A, Missing, Separator, Separator, Spacer, Spacer ')
        self.assertEqual(self.bar.perspective(), 'B,A,Separator,Separator,Spacer,Spacer')
        self.assertEqual(self.owner.factories, 1)
        self.assertEqual(self.bar.defaultUICommands(), [self.owner.b, self.owner.a])
        self.bar.uiCommands().clear()
        self.assertTrue(self.bar.uiCommands())
    def test_rebuild_keeps_commands_and_calls(self):
        old = self.bar.getToolWidget('A')
        old.invoke()
        self.bar.loadPerspective('A,C')
        self.assertFalse(old.winfo_exists())
        self.assertEqual(self.owner.a.destroyed, 1)
        self.bar.getToolWidget('A').invoke()
        self.assertEqual(self.owner.a.calls, 2)
        self.assertEqual(self.bar.GetToolCount(), len(self.bar.winfo_children()))
    def test_toggle_and_enable(self):
        self.bar.ToggleTool('B', True)
        self.assertTrue(self.bar.GetToolState('B'))
        self.assertTrue(self.owner.b.variable.get())
        self.bar.ToggleTool('B', False)
        self.assertFalse(self.bar.GetToolState('B'))
        self.assertEqual(self.owner.b.calls, 0)
        self.bar.EnableTool('A', False)
        self.assertFalse(self.bar.GetToolEnabled('A'))
        self.bar.getToolWidget('A').invoke()
        self.assertEqual(self.owner.a.calls, 0)
        self.bar.EnableTool('C', False)
        self.bar.EnableTool('C', True)
        self.assertEqual(str(self.bar.getToolWidget('C').cget('state')), 'readonly')
    def test_ttkcheck_and_radio(self):
        for kind in ('ttkcheck', 'radio'):
            command = Command(kind, kind)
            self.bar.appendUICommand(command)
            self.bar.ToggleTool(kind, True)
            self.assertTrue(self.bar.GetToolState(kind))
            self.bar.ToggleTool(kind, False)
            self.assertFalse(self.bar.GetToolState(kind))
            self.assertEqual(command.calls, 0)
    def test_empty_persistence(self):
        self.bar.savePerspective(module.EMPTY_PERSPECTIVE)
        self.assertEqual(self.owner.perspective, module.EMPTY_PERSPECTIVE)
        self.assertEqual(self.bar.visibleUICommands(), [])
        self.bar.loadPerspective(self.owner.perspective)
        self.assertEqual(self.bar.visibleUICommands(), [])
        self.assertIsNotNone(self.bar.getToolWidget('EditToolBarPerspective'))
    def test_save_rollback(self):
        before = self.bar.perspective()
        self.owner.fail_save = True
        with self.assertRaises(RuntimeError):
            self.bar.savePerspective('A')
        self.assertEqual(self.bar.perspective(), before)
        self.assertIsNotNone(self.bar.getToolWidget('C'))
    def test_render_rollback(self):
        bad = Command('Bad')
        bad.fail = True
        self.owner.commands.append(bad)
        before = self.bar.perspective()
        with self.assertRaises(RuntimeError):
            self.bar.loadPerspective('Bad', cache=False)
        self.assertEqual(self.bar.perspective(), before)
        self.assertIsNone(self.bar.getToolWidget('Bad'))
    def test_external_destroy_and_structural_delete(self):
        self.bar.getToolWidget('A').destroy()
        self.assertIsNone(self.bar.getToolWidget('A'))
        self.assertEqual(self.bar.perspective(), 'Separator,B,Spacer,C')
        self.assertTrue(self.bar.DeleteToolByPos(0))
        self.assertEqual(self.bar.perspective(), 'B,Spacer,C')
    def test_clear_detach_and_reload(self):
        self.bar.ClearTools()
        self.assertEqual(self.bar.tools, [])
        self.bar.detach()
        self.bar.detach()
        self.bar.loadPerspective('A', customizable=False)
        self.assertEqual(self.bar.perspective(), 'A')
        self.assertEqual(len(self.bar.winfo_children()), 1)
        self.bar.destroy()
        self.bar.destroy()
    def test_margins(self):
        self.bar.SetMargins(1, 4, 2, 5)
        self.assertEqual(self.bar.GetMargins(), (1, 4, 2, 5))
        self.bar.SetMargins(0, 0)
        self.bar.loadPerspective('A')
    def test_main_toolbar(self):
        main = module.MainToolBar(self.parent, self.owner, Settings(), size=True, customizable=False)
        main.pack()
        main.SetGripperVisible(False)
        self.assertTrue(main.Realize())
        self.assertEqual(main.GetToolBitmapSize(), (32, 32))
        main.destroy()
        self.root.update()
    def test_disabled_bitmap(self):
        image = tk.PhotoImage(master=self.root, width=2, height=2)
        image.put('#ff0000', to=(0,0,1,1))
        gray = self.bar.MakeDisabledBitmap(image)
        if gray is not None:
            self.assertEqual((gray.width(), gray.height()), (2,2))
        self.assertIsNone(self.bar.MakeDisabledBitmap('icon_name'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
