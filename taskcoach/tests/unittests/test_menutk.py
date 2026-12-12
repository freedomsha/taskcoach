"""Tests Tk de la couche des menus. À exécuter dans le dépôt Task Coach.

Depuis le répertoire contenant taskcoachlib :
    xvfb-run -a python -m unittest -v test_menutk
"""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from taskcoachlib.guitk import menutk
from taskcoachlib.guitk.uicommand.base_uicommandtk import UICommand


class CounterCommand(UICommand):
    def __init__(self, label="&Test\tCtrl+K", active=True):
        self.active = active
        self.calls = 0
        super().__init__(menuText=label)

    def enabled(self, event=None):
        return self.active

    def doCommand(self, event=None):
        self.calls += 1


class TestMenu(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.menu = menutk.Menu(self.root, self.root)

    def tearDown(self):
        self.root.destroy()

    def test_identity_delete_and_mnemonics(self):
        first, second = CounterCommand("&Same"), CounterCommand("&Same")
        self.menu.appendUICommands(first, None, second)
        self.assertEqual(self.menu.entrycget(0, "label"), "Same")
        self.assertEqual(int(self.menu.entrycget(0, "underline")), 0)
        self.menu.DestroyItem(0)
        self.assertEqual(first.menuIndices(self.menu), [])
        self.assertEqual(second.menuIndices(self.menu), [1])
        second.updateMenuText("Renamed &item")
        self.menu.updateUICommandEntries()
        self.assertEqual(self.menu.entrycget(1, "label"), "Renamed item")
        self.menu.invokeMenuItem(1)
        self.assertEqual((first.calls, second.calls), (0, 1))

    def test_clear_preserves_other_menu(self):
        other = menutk.Menu(self.root, self.root)
        command = CounterCommand()
        self.menu.appendUICommand(command)
        other.appendUICommand(command)
        self.menu.clearMenu()
        self.assertEqual(command.menuIndices(self.menu), [])
        self.assertEqual(command.menuIndices(other), [0])
        other.invoke(0)
        self.assertEqual(command.calls, 1)

    def test_submenu_destruction_and_rebuild(self):
        for _ in range(5):
            child = menutk.Menu(self.menu, self.root)
            child.appendUICommand(CounterCommand())
            self.menu.appendMenu("&Sub && child", child)
            self.assertEqual(self.menu.entrycget(0, "label"), "Sub & child")
            self.menu.clearMenu()
            self.assertFalse(child.winfo_exists())
            self.assertEqual(self.menu.winfo_children(), [])
        self.assertEqual(self.menu.accelerators(), [])

    def test_post_hook_and_disabled_state(self):
        command = CounterCommand()
        self.menu.appendUICommand(command)
        self.menu.addPostCallback(lambda: setattr(command, "active", False))
        self.menu.post(20, 20)
        self.assertEqual(self.menu.entrycget(0, "state"), tk.DISABLED)
        self.menu.invoke(0)
        self.assertEqual(command.calls, 0)
        self.menu.unpost()

    def test_shortcut_is_unique_and_popup_is_local(self):
        self.menu._dispatcher = dispatcher = menutk._ShortcutDispatcher(self.root)
        child = menutk.Menu(self.menu, self.root)
        self.menu.appendMenu("Sub", child)
        first, second, popup_command = CounterCommand(active=False), CounterCommand(), CounterCommand()
        self.menu.appendUICommand(first)
        child.appendUICommand(second)
        popup = menutk.Menu(self.root, self.root)
        popup.appendUICommand(popup_command)
        sequence = "<Control-k>"
        self.assertEqual(len(dispatcher.bindings), 1)
        event = SimpleNamespace(widget=self.root)
        self.assertEqual(dispatcher.invoke(sequence, event), "break")
        self.assertEqual((first.calls, second.calls, popup_command.calls), (0, 1, 0))
        child.destroy()
        self.assertIsNone(dispatcher.invoke(sequence, event))
        self.menu.clearMenu()
        self.assertEqual(dispatcher.bindings, {})

    def test_dynamic_menu_rebuild(self):
        class Dynamic(menutk.DynamicMenu):
            count = 0

            def getUICommands(self):
                self.count += 1
                return [CounterCommand(f"&Version {self.count}"), None,
                        ("Sub", CounterCommand("&Nested"))]

        menu = Dynamic(self.root, self.root)
        for number in range(1, 6):
            menu.post(20, 20)
            self.assertEqual(menu.entrycget(0, "label"), f"Version {number}")
            self.assertEqual(len(menu.winfo_children()), 1)
            self.assertEqual(len(menu._menu_entries), 1)
            menu.unpost()
        self.assertEqual(menu.count, 5)

    def test_dynamic_viewer_switch(self):
        holder = SimpleNamespace(current=None)
        holder.activeViewer = lambda: holder.current
        self.menu._dispatcher = menutk._ShortcutDispatcher(self.root)
        dynamic = menutk.ModeMenu(holder, self.menu, self.root, "&Mode")
        self.menu.appendMenu("&Mode", dynamic)
        self.assertFalse(dynamic.enabled())
        self.menu.openMenu()
        self.assertEqual(self.menu.entrycget(0, "state"), tk.DISABLED)
        command = CounterCommand()
        holder.current = SimpleNamespace(hasModes=lambda: True, getModeUICommands=lambda: [command])
        self.menu.openMenu()
        self.assertEqual(self.menu.entrycget(0, "state"), tk.NORMAL)
        dynamic.openMenu()
        self.assertTrue(dynamic._shortcutIsCurrent(command))
        holder.current = None
        self.assertFalse(dynamic._shortcutIsCurrent(command))

    def test_toolbar_values_are_typed_and_exclusive(self):
        class Settings:
            value = (22, 22)

            def get(self, section, setting):
                return str(self.value)

            def setvalue(self, section, setting, value):
                self.value = value

        settings = Settings()
        menu = menutk.ToolBarMenu(self.root, self.root, settings)
        self.assertEqual(menu.getvar(menu.entrycget(2, "variable")), "(22, 22)")
        menu.invoke(0)
        self.assertIsNone(settings.value)
        self.assertEqual(menu.getvar(menu.entrycget(0, "variable")), "None")
        menu.invoke(3)
        self.assertEqual(settings.value, (32, 32))
        self.assertEqual(menu.getvar(menu.entrycget(3, "variable")), "(32, 32)")

    def test_controller_parent(self):
        controller = SimpleNamespace(root=self.root)
        menu = menutk.Menu(controller, self.root)
        self.assertIs(menu.master, self.root)
        self.assertIs(menu.mainWindow(), self.root)

    def test_native_text_shortcuts_not_replayed(self):
        self.menu._dispatcher = dispatcher = menutk._ShortcutDispatcher(self.root)
        command = CounterCommand("&Copy\tCtrl+C")
        self.menu.appendUICommand(command)
        widget = tk.Entry(self.root)
        self.assertIsNone(dispatcher.invoke("<Control-c>", SimpleNamespace(widget=widget)))
        self.assertEqual(command.calls, 0)


if __name__ == "__main__":
    unittest.main()
