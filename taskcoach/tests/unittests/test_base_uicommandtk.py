"""Tests de la base Tk, sans modèle Task Coach. Lancer sous xvfb-run.

Le module audité est importé avec des stubs des dépendances applicatives.
Les menus, boutons, variables, bindings et timers sont de vrais objets Tk.
"""
import importlib.util
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
import types
import unittest
from unittest.mock import patch


def load_base():
    modules = {}
    for name in ('taskcoachlib', 'taskcoachlib.i18n', 'taskcoachlib.guitk',
                 'taskcoachlib.guitk.artprovidertk', 'taskcoachlib.application',
                 'taskcoachlib.application.tkapplication'):
        modules[name] = types.ModuleType(name)
    modules['taskcoachlib.i18n']._ = lambda text: text
    modules['taskcoachlib.guitk.artprovidertk'].getIcon = lambda name, size: None
    modules['taskcoachlib.application.tkapplication'].TkinterApplication = type(
        'TkinterApplication', (), {'getInstance': staticmethod(lambda: None)})
    path = Path(__file__).with_name('base_uicommandtk_audite.py')
    if not path.exists():
        path = Path(__file__).with_name('base_uicommandtk.py')
    spec = importlib.util.spec_from_file_location('audited_base', path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


base = load_base()


class Command(base.UICommand):
    def __init__(self, **kwargs):
        self.active = True
        self.calls = []
        super().__init__(**kwargs)

    def enabled(self, event=None):
        return super().enabled(event) and self.active

    def doCommand(self, event=None):
        self.calls.append(self._isMenuItemChecked() if self.kind != 'normal' else event)
        return 'executed'


class TkTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.menu = tk.Menu(self.root, tearoff=False)
        self.bar = tk.Frame(self.root)
        self.bar.pack()
        self.commands = []

    def command(self, **kw):
        c = Command(**kw)
        c.setMainWindow(self.root)
        self.commands.append(c)
        return c

    def tearDown(self):
        for c in self.commands:
            c.stop_ui_binding()
            c.unbind()
        self.root.destroy()

    def test_insert_duplicate_labels_and_remove(self):
        a, b = self.command(menuText='&Same\tCtrl+A'), self.command(menuText='&Same')
        self.assertEqual(a.addToMenu(self.menu, self.root), 0)
        self.assertEqual(b.addToMenu(self.menu, self.root, 0), 0)
        self.assertEqual(a.menuIndices(self.menu), [1])
        a.updateMenuText('R&&D &test\tF5')
        self.assertEqual(self.menu.entrycget(1, 'label'), 'R&D test')
        self.assertEqual(int(self.menu.entrycget(1, 'underline')), 4)
        self.assertEqual(self.menu.entrycget(1, 'accelerator'), 'F5')
        a.removeFromMenu(self.menu)
        self.assertEqual(self.menu.index('end'), 0)
        self.assertEqual(b.menuIndices(self.menu), [0])

    def test_empty_and_tearoff(self):
        self.command().removeFromMenu(self.menu)
        menu = tk.Menu(self.root, tearoff=True)
        a = self.command()
        self.assertEqual(a.addToMenu(menu, self.root, 0), 1)
        self.assertEqual(a.addToMenu(menu, self.root, 'end'), 2)
        self.assertEqual(a.menuIndices(menu), [1, 2])

    def test_cascade_insert(self):
        c = self.command(menuText='&More')
        child = tk.Menu(self.menu, tearoff=False)
        c.getMenu = lambda: child
        self.assertEqual(c.addToMenu(self.menu, self.root, 0), 0)
        self.assertEqual(self.menu.type(0), 'cascade')
        self.assertEqual(self.menu.entrycget(0, 'menu'), str(child))
        c.active = False
        c.onUpdateUI()
        self.assertEqual(self.menu.entrycget(0, 'state'), 'disabled')

    def test_normal_activation_and_state(self):
        c = self.command(menuText='&Open\tCtrl+O')
        index = c.addToMenu(self.menu, self.root)
        button = c.appendToToolBar(self.bar)
        self.assertIs(c._widget, button)
        self.assertEqual(c(), 'executed')
        self.menu.invoke(index)
        button.invoke()
        self.assertEqual(len(c.calls), 3)
        c.active = False
        c.onUpdateUI()
        self.assertEqual(button.cget('state'), 'disabled')
        self.assertEqual(self.menu.entrycget(index, 'state'), 'disabled')
        c()
        self.assertEqual(len(c.calls), 3)

    def test_check_menu_toolbar_keyboard_one_toggle(self):
        c = self.command(kind='checkbutton', is_checked=False)
        i = c.addToMenu(self.menu, self.root)
        w = c.appendToToolBar(self.bar)
        self.assertIsInstance(w, tk.Checkbutton)
        self.menu.invoke(i)
        w.invoke()
        c.onCommandActivate()
        self.assertEqual(c.calls, [True, False, True])
        self.assertTrue(c._variable.get())

    def test_shared_radio_group(self):
        group = tk.StringVar(self.root, 'a')
        a = self.command(kind='radiobutton')
        b = self.command(kind='radiobutton')
        for command, value in ((a, 'a'), (b, 'b')):
            command.value, command._variable = value, group
            command.addToMenu(self.menu, self.root)
        button = b.appendToToolBar(self.bar)
        self.assertIsInstance(button, tk.Radiobutton)
        button.invoke()
        self.assertEqual(group.get(), 'b')
        a.onCommandActivate()
        self.assertEqual(group.get(), 'a')
        self.assertEqual(a.calls, [True])

    def test_timer_idempotent_and_destruction(self):
        c = self.command()
        w = c.appendToToolBar(self.bar)
        first = c._after_id
        self.assertIsNotNone(first)
        c.update_ui_binding()
        c.onUpdateUI()
        self.assertEqual(c._after_id, first)
        w.destroy()
        self.assertIsNone(c._after_id)
        self.assertIsNone(c._widget)
        self.assertNotIn('button', c._kwargs)

    def test_deleted_menu_entry(self):
        c = self.command()
        c.addToMenu(self.menu, self.root)
        self.menu.delete(0)
        c.onUpdateUI()
        self.assertEqual(c.menuItems, [])

    def test_menu_refresh_on_post_no_timer(self):
        calls = []
        self.menu.configure(postcommand=lambda: calls.append('previous'))
        c = self.command()
        index = c.addToMenu(self.menu, self.root)
        self.assertIsNone(c._after_id)
        c.active = False
        self.menu.post(20, 20)
        self.assertEqual(self.menu.entrycget(index, 'state'), 'disabled')
        self.assertEqual(calls, ['previous'])
        self.menu.unpost()
        self.menu.delete(0)
        c2 = self.command()
        c2.addToMenu(self.menu, self.root)
        self.menu.post(20, 20)
        self.assertEqual(c.menuItems, [])
        self.assertEqual(calls, ['previous', 'previous'])
        self.menu.unpost()

    def test_menu_dynamic_postcommand(self):
        c = self.command()
        def rebuild():
            self.menu.delete(0, 'end')
            c.addToMenu(self.menu, self.root)
        self.menu.configure(postcommand=rebuild)
        c.addToMenu(self.menu, self.root)
        c.active = False
        for _ in range(3):
            self.menu.post(20, 20)
            self.assertEqual(self.menu.entrycget(0, 'state'), 'disabled')
            self.assertEqual(c.menuIndices(self.menu), [0])
            self.menu.unpost()

    def test_multiple_toolbars_and_readonly(self):
        c = self.command()
        w1 = c.appendToToolBar(self.bar)
        bar2 = tk.Frame(self.root)
        w2 = ttk.Combobox(bar2, state='readonly')
        c._ensure_toolwidget(bar2, w2)
        c.active = False
        c.onUpdateUI()
        self.assertTrue(w2.instate(['disabled']))
        self.assertEqual(w1.cget('state'), 'disabled')
        c.active = True
        c.onUpdateUI()
        self.assertTrue(w2.instate(['readonly', '!disabled']))
        w2.destroy()
        c.onUpdateUI()
        self.assertIs(c._widget, w1)

    def test_tooltip(self):
        c = self.command(menuText='&Text')
        button = c.appendToToolBar(self.bar)
        event = types.SimpleNamespace(widget=button)
        c._show_tooltip(event, 'Text')
        self.assertTrue(button._tooltip.winfo_exists())
        c._hide_tooltip(event)
        self.assertIsNone(button._tooltip)

    def test_accelerators_and_scoped_unbind(self):
        c = self.command(menuText='Open\tCtrl+Shift+N')
        self.assertEqual(c.accelerators(), ['<Control-Shift-N>'])
        self.assertEqual(c._convert_accelerator('Ctrl:ENTER'), '<Control-Return>')
        self.assertEqual(c._convert_accelerator('F5'), '<F5>')
        self.assertEqual(c._convert_accelerator('DEL'), '<Delete>')
        c.updateMenuText('Open\tCtrl+ENTER')
        self.assertEqual(c.accelerators(), ['<Control-Return>', '<Control-KP_Enter>'])
        seq = '<Control-Return>'
        unrelated = self.root.bind(seq, lambda e: None, add='+')
        c.bind(self.root)
        c.bind(self.root)
        self.assertEqual(len(c._bindings), 2)
        c.unbind(self.root)
        self.assertIn(unrelated, self.root.bind(seq))

    def test_no_argument_do_command_and_return(self):
        c = self.command()
        c.doCommand = lambda: 42
        self.assertEqual(c(), 42)

    def test_safe_focus(self):
        c = self.command()
        self.assertIsNone(c._safe_focus_get(None))
        self.assertIsNone(c._safe_focus_get(types.SimpleNamespace(focus_get=lambda: {}['menu'])))

    def test_enabled_failure_is_disabled(self):
        c = self.command()
        c.enabled = lambda event=None: 1 / 0
        with self.assertLogs(base.log, level='ERROR'):
            button = c.appendToToolBar(self.bar)
        self.assertEqual(button.cget('state'), 'disabled')
        self.assertIsNone(c())


if __name__ == '__main__':
    unittest.main(verbosity=2)
