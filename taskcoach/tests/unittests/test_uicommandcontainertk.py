"""Tests du mixin avec de vrais widgets Tk (Xvfb en environnement sans écran).

Le module menutk est remplacé par un adaptateur de test minimal pour isoler
le contrat du mixin, sans importer tout Task Coach.
"""
import sys
import tkinter as tk
from tkinter import ttk
import types
import unittest
from unittest.mock import patch

from taskcoachlib.guitk.uicommand.uicommandcontainertk import UICommandContainerMixin, assert_valid_parent_window


class Command:
    def __init__(self, label="Action"):
        self.label = label
        self.calls = 0

    def activate(self):
        self.calls += 1

    def addToMenu(self, menu, window):
        menu.add_command(label=self.label, command=self.activate)

    def appendToToolBar(self, toolbar):
        button = ttk.Button(toolbar, text=self.label, command=self.activate)
        button.pack(side=tk.LEFT)
        return button


class FailingCommand(Command):
    def addToMenu(self, menu, window):
        raise RuntimeError("command failure")


class Separator:
    is_separator = True
    is_command = False


class Spacer(int):
    is_spacer = True
    is_command = False


class DisabledLabel:
    is_command = False

    def addToMenu(self, menu, window):
        menu.add_command(label="Information", state=tk.DISABLED)


class SubMenu:
    is_command = False

    def __init__(self, menuText, menu):
        self.menuText = menuText
        self.menu = menu


class Menu(UICommandContainerMixin, tk.Menu):
    def __init__(self, parent, parent_mainwindow, tearoff=0):
        UICommandContainerMixin.__init__(self, parent_mainwindow, tearoff)
        tk.Menu.__init__(self, parent, tearoff=tearoff)
        self._submenus = {}
        self._accels = []
        self.received = []
        self.fail_attach = False

    def appendUICommand(self, command):
        self.received.append(command)
        command.addToMenu(self, self.mainWindow())
        self._accels.append(command.label)

    def appendMenu(self, title, submenu):
        assert submenu.mainWindow() is self.mainWindow()
        self._submenus[title] = submenu
        self.add_cascade(label=title, menu=submenu)
        self._accels.extend(submenu._accels)
        if self.fail_attach:
            raise RuntimeError("attach failure")

    def clearMenu(self):
        self.delete(0, tk.END)
        self._submenus.clear()
        self._accels.clear()


class Toolbar(ttk.Frame, UICommandContainerMixin):
    def __init__(self, parent, main):
        ttk.Frame.__init__(self, parent)
        UICommandContainerMixin.__init__(self, main)
        self.received = []

    def appendUICommand(self, command):
        self.received.append(command)
        if isinstance(command, int):
            spacer = ttk.Frame(self)
            spacer.pack(side=tk.LEFT, expand=True, fill=tk.X)
            return spacer
        return command.appendToToolBar(self)


class ContainerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"Écran Tk indisponible : {exc}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        pkg = types.ModuleType("taskcoachlib")
        guitk = types.ModuleType("taskcoachlib.guitk")
        menutk = types.ModuleType("taskcoachlib.guitk.menutk")
        menutk.Menu = Menu
        pkg.guitk = guitk
        guitk.menutk = menutk
        self.modules = patch.dict(sys.modules, {
            "taskcoachlib": pkg, "taskcoachlib.guitk": guitk,
            "taskcoachlib.guitk.menutk": menutk,
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.menu = Menu(self.root, self.root)
        self.toolbar = Toolbar(self.root, self.root)

    def tearDown(self):
        for child in list(self.root.winfo_children()):
            child.destroy()

    def test_parent_validation(self):
        assert_valid_parent_window(self.root, Menu)
        top = tk.Toplevel(self.root)
        assert_valid_parent_window(top, Menu)
        for parent in (None, object(), self.toolbar, self.menu):
            with self.subTest(parent=type(parent).__name__), self.assertRaises(AssertionError):
                assert_valid_parent_window(parent, Menu)

    def test_tearoff(self):
        for value in (0, 1, False, True):
            self.assertEqual(Menu(self.root, self.root, value)._tearoff, int(value))
        for value in (2, -1, "0", None, 1.0):
            with self.assertRaises(ValueError):
                UICommandContainerMixin(self.root, value)

    def test_explicit_main_window(self):
        floating = tk.Toplevel(self.root)
        toolbar = Toolbar(floating, self.root)
        self.assertIs(toolbar.mainWindow(), self.root)
        self.assertIsNot(toolbar.mainWindow(), floating)
        with self.assertRaises(RuntimeError):
            UICommandContainerMixin.__new__(UICommandContainerMixin).mainWindow()

    def test_empty_batch_and_kwargs(self):
        self.menu.appendUICommands()
        self.menu.appendUICommands(parent_window=self.root)
        self.assertIsNone(self.menu.index(tk.END))
        with self.assertRaises(TypeError):
            self.menu.appendUICommands(unknown=True)
        with self.assertRaises(AssertionError):
            self.menu.appendUICommands(parent_window=tk.Toplevel(self.root))

    def test_command_is_not_executed_when_added(self):
        command = Command()
        self.menu.appendUICommands(command)
        self.toolbar.appendUICommands(command)
        self.assertEqual(command.calls, 0)
        self.menu.invoke(0)
        self.toolbar.winfo_children()[0].invoke()
        self.assertEqual(command.calls, 2)

    def test_menu_order_and_structural_objects(self):
        cmd = Command()
        self.menu.appendUICommands("Title", None, Separator(), DisabledLabel(), cmd)
        self.assertEqual([self.menu.type(i) for i in range(5)],
                         ["command", "separator", "separator", "command", "command"])
        self.assertEqual(self.menu.entrycget(0, "state"), tk.DISABLED)
        self.assertEqual(self.menu.entrycget(3, "state"), tk.DISABLED)
        self.assertEqual(self.menu.received, [cmd])

    def test_nested_submenus(self):
        self.menu.appendUICommands(("Outer", ("Inner", Command("deep"))), ("Empty",))
        outer = self.menu._submenus["Outer"]
        inner = outer._submenus["Inner"]
        self.assertIs(inner.mainWindow(), self.root)
        self.assertEqual(self.menu._accels, ["deep"])
        self.assertIsNone(self.menu._submenus["Empty"].index(tk.END))

    def test_existing_submenu_wrapper(self):
        child = Menu(self.menu, self.root)
        child.appendUICommands(Command())
        self.menu.appendUICommands(SubMenu("Ready", child))
        self.assertIs(self.menu._submenus["Ready"], child)
        self.assertEqual(self.menu.received, [])

    def test_toolbar_spacers_and_separator(self):
        cmd = Command()
        self.toolbar.appendUICommands(None, 1, Spacer(2), Separator(), cmd)
        self.assertEqual(self.toolbar.received, [1, 2, cmd])
        children = self.toolbar.winfo_children()
        self.assertEqual(len(children), 5)
        self.assertEqual(str(children[0].cget("orient")), "vertical")
        self.assertEqual(children[0].pack_info()["fill"], "y")
        self.assertTrue(children[1].pack_info()["expand"])

    def test_invalid_elements(self):
        for element in (True, 1, (), (None,), ("",), object(), [Command()]):
            with self.subTest(element=type(element).__name__), self.assertLogs(level="ERROR"), self.assertRaises((TypeError, ValueError)):
                self.menu.appendUICommands(element)
        for element in (False, 0, -1, "Title", ("Sub",), DisabledLabel()):
            with self.subTest(element=type(element).__name__), self.assertLogs(level="ERROR"), self.assertRaises((TypeError, ValueError)):
                self.toolbar.appendUICommands(element)

    def test_failed_command_propagates(self):
        with self.assertLogs(level="ERROR"), self.assertRaisesRegex(RuntimeError, "command failure"):
            self.menu.appendUICommands(Command(), FailingCommand(), Command())
        self.assertEqual(self.menu.index(tk.END), 0)

    def test_failed_submenu_is_destroyed(self):
        with self.assertLogs(level="ERROR"), self.assertRaisesRegex(RuntimeError, "command failure"):
            self.menu.appendUICommands(("Broken", ("Inner", Command()), FailingCommand()))
        self.assertEqual(self.menu.winfo_children(), [])
        self.assertEqual(self.menu._submenus, {})
        self.assertIsNone(self.menu.index(tk.END))

    def test_failed_attach_is_rolled_back(self):
        old = self.menu.appendSubMenuWithUICommands("Same", [Command("old")])
        self.menu.fail_attach = True
        with self.assertRaisesRegex(RuntimeError, "attach failure"):
            self.menu.appendSubMenuWithUICommands("Same", [Command("new")])
        self.assertEqual(self.menu.index(tk.END), 0)
        self.assertIs(self.menu._submenus["Same"], old)
        self.assertEqual(self.menu._accels, ["old"])
        self.assertEqual(self.menu.winfo_children(), [old])

    def test_abstract_append(self):
        with self.assertRaises(NotImplementedError):
            UICommandContainerMixin(self.root).appendUICommand(Command())


if __name__ == "__main__":
    unittest.main(verbosity=2)
