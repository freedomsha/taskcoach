# -*- coding: utf-8 -*-
"""Task Coach SyncML preferences (Tkinter).

Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Licensed under the GNU GPL version 3 or (at your option) any later version.
"""
from copy import deepcopy
import logging
import tkinter as tk
from tkinter import messagebox
from taskcoachlib.guitk.dialog.preferencestk import NotebookDialog, PreferencesPage
from taskcoachlib.i18n import _

log = logging.getLogger(__name__)


class SyncMLSettings:
    """Adapt the real SyncMLConfigNode tree to the PreferencesPage protocol."""

    def __init__(self, config):
        """Keep the working configuration; the controller owns the original."""
        self.config = config
        self.preset = '0'

    def _node(self, section, option):
        """Resolve access or source settings in the historical XML tree."""
        spds = self.config.children()[0]['spds']
        if section == 'access':
            if option == 'syncUrl':
                return spds['syncml']['Conn']
            if option == 'username':
                return spds['syncml']['Auth']
        if section in ('task', 'note'):
            suffix = '.Tasks' if section == 'task' else '.Notes'
            for child in spds['sources'].children():
                if child.name.endswith(suffix):
                    return child
        raise KeyError((section, option))

    def get(self, section, option, default=None):
        """Read a node property, or the transient server preset."""
        if (section, option) == ('access', 'preset'):
            return self.preset
        value = self._node(section, option).get(option)
        return default if value is None else value

    def getboolean(self, section, option):
        """Interpret SyncML's string booleans without bool('False')."""
        value = self.get(section, option)
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ('true', '1', 'yes', 'on'):
            return True
        if text in ('false', '0', 'no', 'off', ''):
            return False
        raise ValueError(f'Invalid boolean: {section}.{option}')

    def set(self, section, option, value):
        """Store strings, as required by SyncML and the XML writer."""
        if (section, option) == ('access', 'preset'):
            self.preset = str(value)
        else:
            self._node(section, option).set(option, str(value))

    settext = setboolean = set


class SyncMLBasePage(PreferencesPage):
    """Base page backed by a working copy of the SyncML configuration."""
    pageTitle = _('Untitled SyncML Page')

    def __init__(self, parent, settings=None, iocontroller=None, *args, **kwargs):
        """Wrap an actual configuration node, or use an existing adapter."""
        self.iocontroller = iocontroller
        if settings is None:
            settings = deepcopy(iocontroller.syncMLConfig())
        if not isinstance(settings, SyncMLSettings):
            settings = SyncMLSettings(settings)
        self.config = self.sync_config = settings.config
        super().__init__(parent, settings, *args, **kwargs)

    def set(self, section, name, value):
        """Write a property into the working copy only."""
        self.settings.set(section, name, value)

    def afterApply(self, pending):
        """Publish the validated working copy to the I/O controller."""
        if pending and self.iocontroller is not None:
            self.iocontroller.setSyncMLConfig(self.config)


class SyncMLAccessPage(SyncMLBasePage):
    """Server access settings and independent task/note synchronization."""
    pageTitle = _('SyncML Access')
    pageIcon = 'earth_blue_icon'

    def __init__(self, parent, iocontroller=None, settings=None, *args, **kwargs):
        """Create the controls, preset commands, and dependent field states."""
        super().__init__(parent, settings, iocontroller, *args, **kwargs)
        preset = self._addChoiceSetting('access', 'preset', _('SyncML server'), [
            ('0', _('Custom')), ('1', _('MemoToo (http://www.memotoo.com/)')),
            ('2', _('Horde-based'))])
        self.preset_var = self.controls[('access', 'preset')]
        preset.bind('<<ComboboxSelected>>', self.OnPresetChanged, add='+')
        self._addTextSetting('access', 'syncUrl', _('SyncML server URL'))
        self._addTextSetting('access', 'username', _('User name/ID'))
        modes = [('TWO_WAY', _('Two way')), ('SLOW', _('Slow')),
                 ('ONE_WAY_FROM_CLIENT', _('One way from client')),
                 ('REFRESH_FROM_CLIENT', _('Refresh from client')),
                 ('ONE_WAY_FROM_SERVER', _('One way from server')),
                 ('REFRESH_FROM_SERVER', _('Refresh from server'))]
        for section, enable, database in (
            ('task', _('Enable tasks synchronization'), _('Tasks database name')),
            ('note', _('Enable notes synchronization'), _('Notes database name')),
        ):
            checkbox = self._addBooleanSetting(section, 'dosync', enable)
            checkbox.configure(command=self.update_field_states)
            self._addTextSetting(section, 'uri', database)
            self._addChoiceSetting(section, 'preferredsyncmode', _('Preferred synchronization mode'), modes)
        self.update_field_states()

    def update_field_states(self):
        """Enable only the source fields whose synchronization is checked."""
        for section in ('task', 'note'):
            enabled = self.controls[(section, 'dosync')].get()
            self.enableTextSetting(section, 'uri', enabled)
            self.enableChoiceSetting(section, 'preferredsyncmode', enabled)

    def OnPresetChanged(self, event=None):
        """Fill the same server templates as the historical wx dialog."""
        values = {'1': ('http://sync.memotoo.com/syncml', 'task', 'note'),
                  '2': ('http://<hostname_and_path>/rpc.php', 'tasks', 'notes')}
        if self.preset_var.get() in values:
            url, task_uri, note_uri = values[self.preset_var.get()]
            self.setTextSetting('access', 'syncUrl', url)
            self.setTextSetting('task', 'uri', task_uri)
            self.setTextSetting('note', 'uri', note_uri)

    def OnSyncTaskChanged(self, event=None):
        """Refresh source fields after the task checkbox changes."""
        self.update_field_states()

    def OnSyncNoteChanged(self, event=None):
        """Refresh source fields after the note checkbox changes."""
        self.update_field_states()

    def loadSettings(self):
        """Reload values and dependent field states."""
        super().loadSettings()
        self.update_field_states()


class SyncMLPreferences(NotebookDialog):
    """Edit a deep copy; Cancel never changes the task file configuration."""

    def __init__(self, parent, iocontroller=None, *args, **kwargs):
        """Require the real I/O controller and initialize one access tab."""
        if iocontroller is None:
            raise TypeError('SyncMLPreferences requires iocontroller')
        self.iocontroller = iocontroller
        self.settings = SyncMLSettings(deepcopy(iocontroller.syncMLConfig()))
        kwargs.setdefault('title', _('SyncML Preferences'))
        super().__init__(parent, 'wrench_icon', *args, **kwargs)

    def addPages(self):
        """Create the single access page in a scrollable tab."""
        self._page = self._addPage(SyncMLAccessPage, self.settings)
        self.pageInstances.append(self._page)

    def onOk(self, event=None):
        """Validate, publish, and close only after the controller succeeds."""
        try:
            pending = self._page.collectSettings()
            self._page.commitSettings(pending)
            # Always publish the working copy on OK (also allows retry on failure).
            self.iocontroller.setSyncMLConfig(self.settings.config)
        except Exception:
            log.exception('Could not apply SyncML preferences')
            messagebox.showerror(_('Error'), _('Could not apply SyncML preferences.'), parent=self)
            return
        super().onOk(event)

    def ok(self, event=None):
        """Retain the previous Dialog.ok entry point."""
        self.onOk(event)

    def cancel(self, event=None):
        """Retain the previous Dialog.cancel entry point."""
        self.onCancel(event)
