"""Régressions settings_uicommandtk, avec de vrais widgets Tk.

À exécuter depuis le répertoire contenant taskcoachlib (avec DISPLAY ou Xvfb) :
    python -m unittest -v SettingsUICommandTkTest
Le module teste le véritable UICommand lorsqu'il est exécuté dans Task Coach.
"""

import tkinter as tk
import unittest
from unittest.mock import patch

from taskcoachlib.guitk.uicommand import base_uicommandtk
from taskcoachlib.guitk.uicommand.settings_uicommandtk import (
    SettingsCommand, UICheckCommand, UIRadioCommand,
)


class SettingsDouble:
    """API minimale de Settings, avec suivi des écritures et notifications."""

    def __init__(self):
        self.data = {("view", "flag"): "False", ("view", "mode"): "a",
                     ("view", "tree"): "True", ("view", "round"): "0"}
        self.writes = []
        self.fail = False

    def get(self, section, setting):
        return self.data[section, setting]

    def getboolean(self, section, setting):
        return self.get(section, setting).lower() == "true"

    def setvalue(self, section, setting, value):
        self.writes.append((section, setting, value))
        if self.fail:
            raise RuntimeError("write failed")
        self.data[section, setting] = str(value)

    setboolean = setvalue


class SettingsCommandTests(unittest.TestCase):
    def test_base_without_option(self):
        with patch.object(base_uicommandtk.UICommand, "mainWindow", return_value=None):
            c = SettingsCommand(settings=SettingsDouble())
        self.assertIsNone(c.setting)

    def test_construct_without_root(self):
        self.assertIsNone(tk._default_root)
        with patch.object(base_uicommandtk.UICommand, "mainWindow", return_value=None):
            c = UICheckCommand(settings=SettingsDouble(), setting="flag")
            r = UIRadioCommand(settings=SettingsDouble(), setting="mode", value="a")
        self.assertIsNone(c._variable)
        self.assertIsNone(r._variable)
        self.assertIsNone(tk._default_root)
        self.assertFalse(c.isSettingChecked())
        self.assertTrue(r.isSettingChecked())


class TkTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.settings = SettingsDouble()
        self.menu = tk.Menu(self.root, tearoff=False)
        self.toolbar = tk.Frame(self.root)
        self.main_patch = patch.object(base_uicommandtk.UICommand, "mainWindow", return_value=self.root)
        self.main_patch.start()
        self.addCleanup(self.main_patch.stop)
        self.addCleanup(self.root.destroy)

    def check(self, **kw):
        return UICheckCommand(settings=self.settings, setting="flag", **kw)

    def radio(self, value, setting="mode", **kw):
        return UIRadioCommand(settings=self.settings, setting=setting, value=value, **kw)

    def test_check_menu_activation_once(self):
        c = self.check()
        i = c.addToMenu(self.menu, self.root)
        self.assertEqual(i, 0)
        self.assertEqual(self.menu.type(i), "checkbutton")
        self.menu.invoke(i)
        self.assertTrue(c.isSettingChecked())
        self.assertEqual(self.settings.writes, [("view", "flag", True)])
        self.menu.invoke(i)
        self.assertFalse(c.isSettingChecked())
        self.assertEqual(len(self.settings.writes), 2)

    def test_check_toolbar_activation_once(self):
        c = self.check()
        b = c.appendToToolBar(self.toolbar)
        b.invoke()
        self.assertTrue(c.isSettingChecked())
        self.assertEqual(len(self.settings.writes), 1)

    def test_refresh_and_shortcut_after_external_change(self):
        c = self.check()
        c.addToMenu(self.menu, self.root)
        self.settings.data["view", "flag"] = "True"
        c.onUpdateUI()
        self.assertTrue(c._variable.get())
        self.assertEqual(self.settings.writes, [])
        self.settings.data["view", "flag"] = "False"
        c.onCommandActivate()
        self.assertTrue(c.isSettingChecked())
        self.assertEqual(len(self.settings.writes), 1)

    def test_variable_change_is_not_a_write(self):
        c = self.check()
        c._variable.set(True)
        self.assertEqual(self.settings.writes, [])
        c.doCommand()
        self.assertEqual(len(self.settings.writes), 1)
        c.doCommand()
        self.assertEqual(len(self.settings.writes), 1)

    def test_check_failure_restores_display(self):
        c = self.check()
        c._variable.set(True)
        self.settings.fail = True
        with self.assertRaises(RuntimeError):
            c.doCommand()
        self.assertFalse(c._variable.get())
        self.assertFalse(c.isSettingChecked())

    def test_real_menu_index(self):
        self.menu.add_command(label="other")
        a, b = self.check(), self.check()
        self.assertEqual(a.addToMenu(self.menu, self.root), 1)
        self.assertEqual(b.addToMenu(self.menu, self.root, 0), 0)

    def test_radio_group_and_no_duplicate_write(self):
        a, b = self.radio("a"), self.radio("b")
        a.addToMenu(self.menu, self.root)
        i = b.addToMenu(self.menu, self.root)
        self.assertIs(a._variable, b._variable)
        self.assertTrue(a._isMenuItemChecked())
        self.menu.invoke(i)
        self.assertFalse(a._isMenuItemChecked())
        self.assertTrue(b._isMenuItemChecked())
        self.assertEqual(self.settings.writes, [("view", "mode", "b")])
        self.menu.invoke(i)
        self.assertEqual(len(self.settings.writes), 1)
        self.settings.data["view", "mode"] = "a"
        a.onUpdateUI()
        b.onUpdateUI()
        self.assertTrue(a._isMenuItemChecked())
        self.assertEqual(len(self.settings.writes), 1)

    def test_radio_failure_restores_previous_choice(self):
        a, b = self.radio("a"), self.radio("b")
        a.addToMenu(self.menu, self.root)
        b.addToMenu(self.menu, self.root)
        b._variable.set("b")
        self.settings.fail = True
        with self.assertRaises(RuntimeError):
            b.doCommand()
        self.assertTrue(a._isMenuItemChecked())
        self.assertFalse(b._isMenuItemChecked())

    def test_radio_integer_and_boolean_tokens(self):
        a, b = self.radio(True, "tree"), self.radio(False, "tree")
        a.addToMenu(self.menu, self.root)
        i = b.addToMenu(self.menu, self.root)
        self.assertEqual(a._variable.get(), "1")
        self.menu.invoke(i)
        self.assertEqual(b._variable.get(), "0")
        self.assertIs(self.settings.writes[-1][-1], False)
        c, d = self.radio(0, "round"), self.radio(5, "round")
        c.addToMenu(self.menu, self.root)
        j = d.addToMenu(self.menu, self.root)
        self.assertIsNot(c._variable, a._variable)
        self.menu.invoke(j)
        self.assertEqual(self.settings.writes[-1], ("view", "round", 5))

    def test_radio_unselected_value(self):
        self.settings.data["view", "mode"] = "unknown"
        a, b = self.radio(""), self.radio("b")
        a.addToMenu(self.menu, self.root)
        b.addToMenu(self.menu, self.root)
        self.assertFalse(a._isMenuItemChecked())
        self.assertFalse(b._isMenuItemChecked())
        self.assertEqual(self.settings.writes, [])

    def test_viewer_only_radio_and_check(self):
        class Viewer:
            selected = "subject"
            visible = False

        class ViewerCheck(UICheckCommand):
            def __init__(self, viewer):
                self.viewer = viewer
                super().__init__()

            def isSettingChecked(self):
                return self.viewer.visible

            def doCommand(self, event=None):
                self.viewer.visible = self._isMenuItemChecked(event)

        class ViewerRadio(UIRadioCommand):
            def __init__(self, viewer, value):
                self.viewer = viewer
                super().__init__(value=value)

            def isSettingChecked(self):
                return self.viewer.selected == self.value

            def doCommand(self, event=None):
                self.viewer.selected = self.value

        v1, v2 = Viewer(), Viewer()
        a, b, c = ViewerRadio(v1, "subject"), ViewerRadio(v1, "date"), ViewerRadio(v2, "subject")
        for command in (a, b, c):
            command.addToMenu(self.menu, self.root)
        self.assertIs(a._variable, b._variable)
        self.assertIsNot(a._variable, c._variable)
        b.onCommandActivate()
        self.assertEqual(v1.selected, "date")
        self.assertTrue(c._isMenuItemChecked())
        check = ViewerCheck(v1)
        check.onCommandActivate()
        self.assertTrue(v1.visible)
        self.assertEqual(self.settings.writes, [])

    def test_kwargs_compatibility(self):
        self.assertEqual(self.check(kind="checkbutton", bitmap="custom").bitmap, "custom")
        self.assertEqual(self.radio("a", kind="radiobutton", bitmap="custom").bitmap, "custom")

    def test_disabled_command(self):
        class Disabled(UICheckCommand):
            def enabled(self, event=None):
                return False
        c = Disabled(settings=self.settings, setting="flag")
        i = c.addToMenu(self.menu, self.root)
        self.assertEqual(self.menu.entrycget(i, "state"), "disabled")
        self.menu.invoke(i)
        c.onCommandActivate()
        self.assertEqual(self.settings.writes, [])


if __name__ == "__main__":
    unittest.main()
