"""Regression tests for the preferences dialogs; run from the Task Coach root.

    xvfb-run -a python -m unittest taskcoachlib.guitk.dialog.test_preferencestk -v

Uses real Tk widgets and the project defaults, but a strict in-memory Settings
stand-in so the tests cannot modify the user's INI file.
"""
import ast
import calendar
from copy import deepcopy
import tkinter as tk
from tkinter import font as tkfont
import unittest
from unittest.mock import patch

from taskcoachlib.config.defaults import defaults
from taskcoachlib.guitk.dialog import preferencestk as prefs
from taskcoachlib.guitk.dialog import syncpreferences as sync
from taskcoachlib.syncml.config import createDefaultSyncConfig


class SettingsDouble:
    """Strict storage double reproducing the project's typed Settings API."""
    def __init__(self):
        self.values = deepcopy(defaults)
        self.writes = []

    def get(self, section, option, *, raise_on_missing=False):
        return self.values[section][option]

    def getboolean(self, section, option):
        return self.get(section, option).lower() == 'true'

    def getint(self, section, option):
        return int(self.get(section, option))

    def getlist(self, section, option):
        return ast.literal_eval(self.get(section, option))

    def settext(self, section, option, value):
        assert isinstance(value, str)
        self.get(section, option)
        self.writes.append((section, option, value))
        self.values[section][option] = value

    def setvalue(self, section, option, value):
        self.settext(section, option, str(value))

    def setboolean(self, section, option, value):
        assert type(value) is bool
        self.setvalue(section, option, value)

    def setint(self, section, option, value):
        assert type(value) is int
        self.setvalue(section, option, value)

    def setlist(self, section, option, value):
        assert isinstance(value, list)
        self.setvalue(section, option, value)


class ControllerDouble:
    """Store the configuration only when setSyncMLConfig is called."""
    def __init__(self):
        self.config = createDefaultSyncConfig('test')
        self.calls = 0

    def syncMLConfig(self):
        return self.config

    def setSyncMLConfig(self, config):
        self.config = config
        self.calls += 1


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.settings = SettingsDouble()
        # Avoid creating platform-specific images; use the real catalog for IDs.
        image = patch.object(prefs.artprovider, 'getIcon', return_value=None)
        image.start()
        self.addCleanup(image.stop)

    def page(self, cls):
        return cls(self.root, self.settings)

    def test_dates_round_trip_and_change(self):
        page = self.page(prefs.TaskDatesPage)
        key = ('view', 'defaultduedatetime')
        self.assertEqual([v.get() for v in page.controls[key]], ['propose', 'tomorrow', 'endofworkingday'])
        self.assertEqual(page.collectSettings(), [])
        page.controls[key][1].set('today')
        page.applySettings()
        self.assertEqual(self.settings.get(*key), 'propose_today_endofworkingday')

    def test_repair_legacy_csv_dates(self):
        key = ('view', 'defaultduedatetime')
        self.settings.values['view'][key[1]] = 'propose,tomorrow,endofworkingday'
        self.page(prefs.TaskDatesPage).applySettings()
        self.assertEqual(self.settings.get(*key), 'propose_tomorrow_endofworkingday')

    def test_reminder_list_ints(self):
        page = self.page(prefs.TaskReminderPage)
        key = ('view', 'snoozetimes')
        self.assertTrue(page.controls[key][5].get())
        self.assertTrue(page.controls[key][1440].get())
        self.assertEqual(page.collectSettings(), [])
        page.controls[key][5].set(False)
        page.applySettings()
        values = self.settings.getlist(*key)
        self.assertNotIn(5, values)
        self.assertTrue(all(type(v) is int for v in values))

    def test_repair_reminder_string_ids(self):
        self.settings.values['view']['snoozetimes'] = "['5', '10']"
        self.page(prefs.TaskReminderPage).applySettings()
        self.assertEqual(self.settings.getlist('view', 'snoozetimes'), [5, 10])

    def test_autoimport_export(self):
        self.settings.values['file']['autoimport'] = "['Todo.txt']"
        page = self.page(prefs.SavePage)
        self.assertTrue(page.controls[('file', 'autoimport')]['Todo.txt'].get())
        page.controls[('file', 'autoexport')]['Todo.txt'].set(True)
        page.applySettings()
        self.assertEqual(self.settings.getlist('file', 'autoexport'), ['Todo.txt'])
        self.assertEqual(self.settings.getlist('file', 'autoimport'), ['Todo.txt'])

    def test_independent_appearance_settings(self):
        page = self.page(prefs.TaskAppearancePage)
        key = ('fgcolor', 'activetasks')
        self.assertEqual(page.controls[key].get(), '#000000')
        self.assertEqual(page.collectSettings(), [])
        page.controls[key].set('#123456')
        page.applySettings()
        self.assertEqual(self.settings.getlist(*key), (18, 52, 86, 255))
        self.assertEqual(self.settings.getlist('bgcolor', 'activetasks'), (255, 255, 255, 255))
        self.assertEqual(self.settings.get('font', 'activetasks'), '')

    def test_font_size_and_combined_style(self):
        font = tkfont.Font(root=self.root, family='TkDefaultFont', size=14, weight='bold', slant='italic')
        raw = prefs._font_description(font)
        decoded = prefs._parse_font(self.root, raw).actual()
        self.assertEqual(decoded['size'], 14)
        self.assertEqual(decoded['weight'], 'bold')
        self.assertEqual(decoded['slant'], 'italic')

    def test_description_font_applied(self):
        widget = tk.Text(self.root)
        self.settings.values['editor']['descriptionfont'] = 'TkDefaultFont,14,bold italic'
        prefs.applyDescriptionFont(widget, self.settings)
        font = tkfont.Font(root=self.root, font=widget.cget('font')).actual()
        self.assertEqual(font['size'], 14)
        self.assertEqual(font['weight'], 'bold')
        self.assertEqual(font['slant'], 'italic')

    def test_show_hide_releases_grab(self):
        self.root.deiconify()
        self.root.update()
        dialog = prefs.PreferencesDialog(self.root, self.settings)
        self.assertIsNone(dialog.grab_current())
        dialog.Show()
        self.root.update()
        self.assertIs(dialog.grab_current(), dialog)
        dialog.Show(False)
        self.assertIsNone(self.root.grab_current())
        dialog.onCancel()

    def test_midnight_and_end_of_day(self):
        self.settings.values['view']['efforthourstart'] = '0'
        page = self.page(prefs.FeaturesPage)
        self.assertEqual(page.controls[('view', 'efforthourstart')].get(), '0')
        key = ('view', 'efforthourend')
        page.controls[key].set('24')
        page.applySettings()
        self.assertEqual(self.settings.getint(*key), 24)

    def test_integer_validation_and_page_atomicity(self):
        page = self.page(prefs.TaskDatesPage)
        page.controls[('behavior', 'markparentcompletedwhenallchildrencompleted')].set(True)
        page.controls[('behavior', 'duesoonhours')].set('-1')
        with self.assertRaises(ValueError):
            page.applySettings()
        self.assertEqual(self.settings.writes, [])

    def test_load_discards_pending_values(self):
        page = self.page(prefs.SavePage)
        key = ('file', 'autosave')
        page.controls[key].set(False)
        page.loadSettings()
        self.assertTrue(page.controls[key].get())
        self.assertEqual(page.collectSettings(), [])

    def test_unknown_choice_round_trip(self):
        key = ('window', 'starticonized')
        self.settings.values[key[0]][key[1]] = 'FutureValue'
        page = self.page(prefs.WindowBehaviorPage)
        self.assertEqual(page.controls[key].get(), 'FutureValue')
        self.assertEqual(page._widgets[key].get(), 'FutureValue')
        self.assertEqual(page.collectSettings(), [])

    def test_weekstart(self):
        previous = calendar.firstweekday()
        self.addCleanup(calendar.setfirstweekday, previous)
        page = self.page(prefs.FeaturesPage)
        page.controls[('view', 'weekstart')].set('sunday')
        page.applySettings()
        self.assertEqual(calendar.firstweekday(), calendar.SUNDAY)

    def test_dialog_all_pages_validate_before_writes(self):
        with patch.object(prefs.operating_system, 'isMac', return_value=False), patch.object(prefs.operating_system, 'isGTK', return_value=True):
            dialog = prefs.PreferencesDialog(self.root, self.settings)
        pages = {p.pageName: p for p in dialog.pageInstances}
        self.assertIn('os_linux', pages)
        self.assertNotIn('iphone', pages)
        self.assertIsNone(dialog.grab_current())
        self.assertTrue(all(not p.collectSettings() for p in pages.values()))
        pages['save'].controls[('file', 'autosave')].set(False)
        pages['task'].controls[('behavior', 'duesoonhours')].set('invalid')
        with patch.object(prefs.messagebox, 'showerror') as error:
            dialog.onOk()
            error.assert_called_once()
        self.assertTrue(dialog.winfo_exists())
        self.assertEqual(self.settings.writes, [])
        dialog.onCancel()
        self.assertFalse(dialog.result)

    def test_syncml_cancel_then_apply(self):
        controller = ControllerDouble()
        adapter = sync.SyncMLSettings(controller.config)
        adapter.set('task', 'dosync', False)
        dialog = sync.SyncMLPreferences(self.root, controller)
        page = dialog._page
        self.assertEqual(str(page._widgets[('task', 'uri')].cget('state')), 'disabled')
        page._widgets[('task', 'dosync')].invoke()
        self.assertEqual(str(page._widgets[('task', 'preferredsyncmode')].cget('state')), 'readonly')
        page.preset_var.set('1')
        page.OnPresetChanged()
        self.assertEqual(page.controls[('task', 'uri')].get(), 'task')
        dialog.onCancel()
        self.assertEqual(controller.calls, 0)
        self.assertFalse(adapter.getboolean('task', 'dosync'))
        dialog = sync.SyncMLPreferences(self.root, controller)
        dialog._page.controls[('task', 'dosync')].set(True)
        dialog._page.setTextSetting('access', 'username', 'new user')
        dialog.onOk()
        self.assertEqual(controller.calls, 1)
        result = sync.SyncMLSettings(controller.config)
        self.assertEqual(result.get('task', 'dosync'), 'True')
        self.assertEqual(result.get('access', 'username'), 'new user')


if __name__ == '__main__':
    unittest.main()
