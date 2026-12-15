# -*- coding: utf-8 -*-

"""
Task Coach - Votre gestionnaire de tâches amical
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach est un logiciel libre : vous pouvez le redistribuer et/ou le modifier
selon les termes de la Licence Publique Générale GNU telle que publiée par
la Free Software Foundation, soit la version 3 de la Licence, ou
(à votre option) toute version ultérieure.

Task Coach est distribué dans l'espoir qu'il sera utile,
mais SANS AUCUNE GARANTIE ; sans même la garantie implicite de
COMMERCIALISATION ou D'ADÉQUATION À UN USAGE PARTICULIER. Voir la
Licence Publique Générale GNU pour plus de détails.

Vous auriez dû recevoir une copie de la Licence Publique Générale GNU
avec ce programme. Si ce n'est pas le cas, consultez <http://www.gnu.org/licenses/>.
"""
import ast
import calendar
import importlib
import logging
import tkinter as tk
from tkinter import ttk, colorchooser, filedialog, font as tkFont, messagebox
import webbrowser

from taskcoachlib import meta, notify, operating_system
from taskcoachlib.domain import date, task
from taskcoachlib.guitk import artprovidertk as artprovider
from taskcoachlib.i18n import _
from taskcoachlib.meta import data
from taskcoachlib.widgetstk.textctrltk import MultiLineTextCtrl

log = logging.getLogger(__name__)


def _list_value(raw):
    """Read a Settings list, accepting legacy comma-separated input."""
    if isinstance(raw, (tuple, list)):
        return list(raw)
    if not raw:
        return []
    try:
        value = ast.literal_eval(raw)
    except (SyntaxError, ValueError, TypeError):
        return [part.strip() for part in str(raw).split(',') if part.strip()]
    return list(value) if isinstance(value, (tuple, list)) else [value]


def _color_hex(widget, raw):
    """Return a Tk color while keeping RGBA serialization outside Tk."""
    if isinstance(raw, str):
        try:
            raw = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            pass
    if isinstance(raw, (tuple, list)):
        if len(raw) not in (3, 4) or any(type(c) is not int or not 0 <= c <= 255 for c in raw):
            raise ValueError(_('Invalid color'))
        raw = '#%02x%02x%02x' % tuple(raw[:3])
    return '#%02x%02x%02x' % tuple(c // 257 for c in widget.winfo_rgb(raw))


def _font_description(font):
    """Serialize the font as family,size,style, as read by Task.fontForStatus."""
    actual = font.actual()
    if ',' in actual['family']:
        raise ValueError(_('Font family cannot contain a comma'))
    styles = [actual['weight'], actual['slant']]
    if actual['underline']:
        styles.append('underline')
    if actual['overstrike']:
        styles.append('overstrike')
    return '{},{},{}'.format(actual['family'], actual['size'], ' '.join(styles))


def _parse_font(widget, raw):
    """Decode the Tk font format; an empty string means the default font."""
    if not raw:
        return tkFont.nametofont('TkDefaultFont', root=widget)
    family, *parts = raw.split(',')
    size = int(parts.pop(0)) if parts and parts[0].strip().lstrip('-').isdigit() else 10
    styles = ' '.join(parts).split()
    return tkFont.Font(root=widget, family=family, size=size,
                       weight='bold' if 'bold' in styles else 'normal',
                       slant='italic' if 'italic' in styles else 'roman',
                       underline='underline' in styles, overstrike='overstrike' in styles)


def applyDescriptionFont(widget, settings):
    """Apply the editor's saved font to a Text widget and retain its Tk handle.

    Call when an editor description field is created. Empty settings leave the
    widget's normal font unchanged. Invalid legacy descriptions are retained
    in Settings, but the widget continues with its default font.
    """
    if settings is None:
        return
    raw = settings.get('editor', 'descriptionfont')
    if raw:
        try:
            font = _parse_font(widget, raw)
            widget.configure(font=font)
            widget._description_font = font
        except (ValueError, tk.TclError):
            log.warning('Unsupported editor font description; using default')


class PreferencesPage(ttk.Frame):
    """A settings page with staged values, typed persistence and reusable controls.

    ``controls`` remains a public mapping of (section, option) to Tk variables,
    tuples of variables, or dictionaries of selection variables for SyncML.
    No preference is written until validation and explicit confirmation.
    """
    pageTitle = _('Untitled Page')
    pageIcon = None

    def __init__(self, parent, settings, columns=3, growableColumn=1, *args, **kwargs):
        """Initialize an empty page; subclasses register controls afterwards."""
        kwargs.setdefault('padding', 10)
        super().__init__(parent, *args, **kwargs)
        self.parent = parent
        self.settings = settings
        self.columns = columns
        self.current_row = 0
        self.controls = {}
        self._widgets = {}
        self._readers = {}
        self._initial = {}
        self._writers = {}
        self._loaders = {}
        if growableColumn >= 0:
            self.columnconfigure(growableColumn, weight=1)

    def get(self, section, option, default=None):
        """Read a setting without passing an incompatible positional fallback."""
        value = self.settings.get(section, option)
        return default if value is None else value

    def _register_setting(self, key, var, widget, reader, writer='settext', loader=None):
        """Register a control and its current semantic value for dirty tracking."""
        self.controls[key] = var
        self._widgets[key] = widget
        self._readers[key] = reader
        self._writers[key] = writer
        self._initial[key] = reader()
        if loader is not None:
            self._loaders[key] = loader
        return widget

    def collectSettings(self):
        """Validate all controls and return changed typed values without writing."""
        pending = []
        for key, reader in self._readers.items():
            try:
                value = reader()
            except (ValueError, TypeError, tk.TclError) as error:
                raise ValueError('%s.%s: %s' % (*key, error)) from error
            if value != self._initial[key]:
                pending.append((*key, self._writers[key], value))
        return pending

    def commitSettings(self, pending):
        """Write previously validated values using the real Settings API."""
        for section, option, writer, value in pending:
            setter = getattr(self.settings, writer, None)
            if setter is None:
                self.settings.set(section, option, str(value))
            else:
                setter(section, option, value)
            self._initial[(section, option)] = value

    def afterApply(self, pending):
        """Hook for page-specific side effects after successful writes."""

    def applySettings(self):
        """Validate and apply one page, including its post-commit hook."""
        pending = self.collectSettings()
        self.commitSettings(pending)
        self.afterApply(pending)

    def ok(self):
        """Compatibility with the original settings-page confirmation method."""
        self.applySettings()

    def loadSettings(self):
        """Reload registered controls from Settings, discarding pending changes."""
        for key, loader in self._loaders.items():
            loader()
            self._initial[key] = self._readers[key]()

    def _place_help_text(self, row, help_text):
        """Place optional explanatory text in the third column."""
        if help_text and self.columns > 2:
            ttk.Label(self, text=help_text, wraplength=250, justify='left').grid(
                row=row, column=2, sticky='nw', padx=8, pady=4)

    def _addEntry(self, text):
        """Add a full-width explanatory message."""
        label = ttk.Label(self, text=text, wraplength=650, justify='left')
        label.grid(row=self.current_row, column=0, columnspan=self.columns, sticky='ew', padx=5, pady=6)
        self.current_row += 1
        return label

    def _row(self, label, widget, help_text=None):
        """Lay out a labeled setting and advance the row counter."""
        ttk.Label(self, text=label, wraplength=300, justify='left').grid(row=self.current_row, column=0, sticky='w', padx=5, pady=4)
        widget.grid(row=self.current_row, column=1, sticky='ew', padx=5, pady=4)
        self._place_help_text(self.current_row, help_text)
        self.current_row += 1

    def _addBooleanSetting(self, section, option, label_text, help_text=None):
        """Register a boolean setting with a checkbutton."""
        key = section, option
        var = tk.BooleanVar(self, value=self.settings.getboolean(*key))
        widget = ttk.Checkbutton(self, text=label_text, variable=var)
        widget.grid(row=self.current_row, column=0, columnspan=2, sticky='w', padx=5, pady=4)
        self._place_help_text(self.current_row, help_text)
        self.current_row += 1
        return self._register_setting(key, var, widget, var.get, 'setboolean', lambda: var.set(self.settings.getboolean(*key)))

    def _addTextSetting(self, section, option, label_text, help_text=None, password_mode=False):
        """Register a text entry, optionally masking its display."""
        key = section, option
        var = tk.StringVar(self, value=self.get(*key, default=''))
        widget = ttk.Entry(self, textvariable=var, show='*' if password_mode else '')
        self._row(label_text, widget, help_text)
        return self._register_setting(key, var, widget, var.get, loader=lambda: var.set(self.get(*key, default='')))

    def _integer(self, key, label, help_text, minimum, maximum, disabledMessage=None, disabledValue=None):
        """Register a strictly validated integer or labeled time sentinel."""
        initial = self.settings.getint(*key)
        var = tk.StringVar(self, value=str(initial))
        def read():
            value = int(var.get())
            if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                raise ValueError(_('Value outside allowed range'))
            return value
        if disabledMessage is not None and disabledValue is not None:
            choices = [(str(i), str(i)) for i in range(minimum, maximum + 1) if i != disabledValue]
            choices.append((str(disabledValue), disabledMessage))
            widget, refresh = self._choice_widget(self, var, choices)
        else:
            widget = ttk.Spinbox(self, from_=minimum if minimum is not None else -9999,
                                 to=maximum if maximum is not None else 9999, textvariable=var, width=8)
            refresh = lambda: None
        self._row(label, widget, help_text)
        def load():
            var.set(str(self.settings.getint(*key)))
            refresh()
        return self._register_setting(key, var, widget, read, 'setint', load)

    def _addIntegerSetting(self, section, option, label_text, help_text=None, minimum=None, maximum=None):
        """Add a spinbox; typing is validated on confirmation, not only on arrows."""
        return self._integer((section, option), label_text, help_text, minimum, maximum)

    def _addTimeSetting(self, section, option, label_text, help_text=None, minimum=0, maximum=24,
                        disabledMessage=None, disabledValue=None, defaultValue=None):
        """Add an hour selector; zero is a valid hour, not a missing value."""
        return self._integer((section, option), label_text, help_text, minimum, maximum, disabledMessage, disabledValue)

    def _choice_widget(self, parent, var, choices):
        """Bind choice identifiers by index, preserving unknown stored values."""
        items = [(str(value), str(label)) for value, label in choices]
        counts = {label: sum(other == label for _, other in items) for _, label in items}
        items = [(value, f'{label} [{value}]' if counts[label] > 1 else label) for value, label in items]
        widget = ttk.Combobox(parent, state='readonly')
        def refresh(*_args):
            current = var.get()
            values = list(items)
            if current not in [value for value, _ in values]:
                values.append((current, current or _('Not set')))
            widget.configure(values=[label for _, label in values])
            widget.current(next(i for i, (value, _) in enumerate(values) if value == current))
            widget._preference_values = values
        def selected(event=None):
            index = widget.current()
            if index >= 0:
                var.set(widget._preference_values[index][0])
        widget.bind('<<ComboboxSelected>>', selected)
        # Do not trace variables: widget destruction must not leave callbacks behind.
        refresh()
        return widget, refresh

    def _addChoiceSetting(self, section, option, label_text, choices, help_text=None):
        """Add a read-only choice storing the identifier, not the translation."""
        key = section, option
        var = tk.StringVar(self, value=self.get(*key, default=''))
        widget, refresh = self._choice_widget(self, var, choices)
        self._row(label_text, widget, help_text)
        def load():
            var.set(self.get(*key, default=''))
            refresh()
        return self._register_setting(key, var, widget, var.get, loader=load)

    def _addMultiChoiceSetting(self, section, option, label_text, *choice_groups, help_text=None):
        """Add date components serialized with the historical underscore separator."""
        key = section, option
        self._addEntry(label_text)
        frame = ttk.Frame(self)
        frame.grid(row=self.current_row, column=0, columnspan=self.columns, sticky='ew', padx=5, pady=4)
        self.current_row += 1
        if help_text:
            self._addEntry(help_text)
        def parts():
            raw = self.get(*key, default='')
            return raw.replace(',', '_').split('_')
        initial = parts()
        variables, refreshers, widgets = [], [], []
        for i, choices in enumerate(choice_groups):
            choices = list(choices)
            var = tk.StringVar(self, value=initial[i] if i < len(initial) and initial[i] else choices[0][0])
            widget, refresh = self._choice_widget(frame, var, choices)
            widget.pack(side='left', fill='x', expand=True, padx=2)
            variables.append(var); refreshers.append(refresh); widgets.append(widget)
        def read():
            return '_'.join(v.get() for v in variables)
        def load():
            values = parts()
            for i, (var, refresh, choices) in enumerate(zip(variables, refreshers, choice_groups)):
                var.set(values[i] if i < len(values) and values[i] else choices[0][0])
                refresh()
        result = self._register_setting(key, tuple(variables), tuple(widgets), read, loader=load)
        raw = self.get(*key, default='')
        if ',' in raw and raw.replace(',', '_') == read():
            self._initial[key] = raw  # Repair the previous Tk port's CSV dates on OK.
        return result

    def _addMultipleChoiceSettings(self, section, option, label_text, choices, help_text=None):
        """Add a checklist retaining numeric IDs and unrepresented list members."""
        key = section, option
        self._addEntry(label_text)
        if help_text:
            self._addEntry(help_text)
        frame = ttk.Frame(self)
        frame.grid(row=self.current_row, column=0, columnspan=self.columns, sticky='ew', padx=15, pady=2)
        self.current_row += 1
        original = _list_value(self.get(*key))
        variables, widgets = {}, []
        for value, label in choices:
            var = tk.BooleanVar(self, value=any(str(v) == str(value) for v in original))
            variables[value] = var
            widget = ttk.Checkbutton(frame, text=label, variable=var)
            widget.pack(anchor='w'); widgets.append(widget)
        def read():
            known = {str(v): v for v in variables}
            # Keep order and unknown values; normalize known IDs to their schema type.
            result = [known.get(str(v), v) for v in original if str(v) not in known or variables[known[str(v)]].get()]
            result.extend(v for v, var in variables.items() if var.get() and v not in result)
            return result
        def load():
            original[:] = _list_value(self.get(*key))
            for v, var in variables.items():
                var.set(any(str(x) == str(v) for x in original))
        result = self._register_setting(key, variables, tuple(widgets), read, 'setlist', load)
        if original != read():
            self._initial[key] = list(original)  # Repair string IDs without dropping unknowns.
        return result

    def _addPathSetting(self, section, option, title, help_text=None):
        """Add an editable directory path and a native directory chooser."""
        key = section, option
        var = tk.StringVar(self, value=self.get(*key, default=''))
        frame = ttk.Frame(self)
        entry = ttk.Entry(frame, textvariable=var)
        entry.pack(side='left', fill='x', expand=True)
        def browse():
            path = filedialog.askdirectory(parent=self, title=title, initialdir=var.get() or None)
            if path:
                var.set(path)
        button = ttk.Button(frame, text=_('Browse...'), command=browse)
        button.pack(side='left', padx=4)
        self._row(title, frame, help_text)
        return self._register_setting(key, var, (entry, button), var.get, loader=lambda: var.set(self.get(*key, default='')))

    def _addHyperlinkText(self, label_text, url):
        """Add translation help with a keyboard-accessible browser link."""
        self._addEntry(label_text)
        self._addEntry(_('If your language is not available, or the translation needs improving, please consider helping. See:'))
        ttk.Button(self, text=url, command=lambda: webbrowser.open_new(url)).grid(row=self.current_row, column=0, columnspan=self.columns, sticky='w', padx=5)
        self.current_row += 1

    def _addColorSetting(self, section, option, column_index, row_index):
        """Edit RGB(A) settings using Tk hex only for display and retain alpha."""
        key = section, option
        raw = self.get(*key)
        var = tk.StringVar(self, value=_color_hex(self, raw))
        frame = ttk.Frame(self)
        frame.grid(row=row_index, column=column_index, sticky='w', padx=4)
        preview = tk.Label(frame, width=2, background=var.get(), relief='solid', borderwidth=1)
        preview.pack(side='left', padx=3)
        def alpha():
            try:
                value = ast.literal_eval(self.get(*key))
                return value[3] if len(value) == 4 else 255
            except (ValueError, SyntaxError, TypeError, IndexError):
                return 255
        def read():
            return (*tuple(c // 257 for c in self.winfo_rgb(var.get())), alpha())
        def choose():
            _, color = colorchooser.askcolor(color=var.get(), parent=self)
            if color:
                var.set(color)
                preview.configure(background=color)
        button = ttk.Button(frame, text=_('Choose...'), command=choose)
        button.pack(side='left')
        def load():
            var.set(_color_hex(self, self.get(*key)))
            preview.configure(background=var.get())
        return self._register_setting(key, var, button, read, 'setvalue', load)

    def _addFontSetting(self, section, option, label_text, column_index, row_index):
        """Use the shared Tk FontEntry and preserve the original font until edited."""
        from taskcoachlib.guitk.dialog.entrytk import FontEntry
        key = section, option
        raw = self.get(*key, default='')
        var = tk.StringVar(self, value=raw)
        def decode(value):
            if not value:
                return None
            try:
                return _parse_font(self, value)
            except (ValueError, tk.TclError):
                log.warning('Unsupported font description for %s.%s; retaining original', *key)
                return None
        widget = FontEntry(self, currentFont=decode(raw), showColor=False)
        widget.grid(row=row_index, column=column_index, sticky='ew', padx=4)
        def changed(event=None):
            font = widget.GetValue()
            var.set(_font_description(font) if font is not None else '')
        widget.setCallback(changed)
        def load():
            value = self.get(*key, default='')
            widget.SetValue(decode(value)); var.set(value)
        return self._register_setting(key, var, widget, var.get, loader=load)

    def _addIconSetting(self, section, option, column_index, row_index):
        """Use real icon identifiers from ArtProvider, with a live image preview."""
        key = section, option
        var = tk.StringVar(self, value=self.get(*key, default=''))
        frame = ttk.Frame(self)
        frame.grid(row=row_index, column=column_index, sticky='ew', padx=4)
        preview = ttk.Label(frame)
        preview.pack(side='left', padx=3)
        choices = sorted(artprovider.chooseableItemImages.items(), key=lambda pair: pair[1].casefold())
        widget, refresh = self._choice_widget(frame, var, choices)
        widget.pack(side='left', fill='x', expand=True)
        def update(event=None):
            try:
                preview.image = artprovider.getIcon(var.get(), desired_size=(16, 16)) if var.get() else None
                preview.configure(image=preview.image or '')
            except (ValueError, tk.TclError, KeyError):
                log.warning('Cannot preview icon %s', var.get(), exc_info=True)
        widget.bind('<<ComboboxSelected>>', update, add='+')
        update()
        def load():
            var.set(self.get(*key, default='')); refresh(); update()
        return self._register_setting(key, var, widget, var.get, loader=load)

    def _addAppearanceHeader(self):
        """Add the four appearance column headings."""
        for column, title in ((1, _('Text color')), (3, _('Background color')), (5, _('Font')), (7, _('Icon'))):
            ttk.Label(self, text=title).grid(row=self.current_row, column=column, sticky='w', padx=4)
        self.current_row += 1

    def _addAppearanceSetting(self, fgcolor_key, fgcolor_setting, bgcolor_key, bgcolor_setting,
                              font_key, font_setting, icon_key, icon_setting, label_text):
        """Register independent foreground, background, font and icon settings."""
        row = self.current_row
        ttk.Label(self, text=label_text).grid(row=row, column=0, sticky='w', padx=4)
        self._addColorSetting(fgcolor_key, fgcolor_setting, 1, row)
        self._addColorSetting(bgcolor_key, bgcolor_setting, 3, row)
        font = self._addFontSetting(font_key, font_setting, _('Font'), 5, row)
        self._addIconSetting(icon_key, icon_setting, 7, row)
        # Variables are owned by this page; callbacks only update the live preview.
        fg = self.controls[(fgcolor_key, fgcolor_setting)]
        bg = self.controls[(bgcolor_key, bgcolor_setting)]
        def sync(*args):
            font.SetColor(fg.get()); font.SetBgColor(bg.get())
        fg.trace_add('write', sync); bg.trace_add('write', sync); sync()
        self.current_row += 1

    def _enable_setting(self, section, option, enabled, normal_state='normal'):
        """Enable registered widgets without relying on Tcl-generated widget names."""
        widget = self._widgets.get((section, option))
        if widget is None:
            raise KeyError((section, option))
        for control in widget if isinstance(widget, tuple) else (widget,):
            control.configure(state=normal_state if enabled else 'disabled')

    def enableTextSetting(self, section, option, enabled):
        """Enable or disable a text field."""
        self._enable_setting(section, option, enabled)

    def enableChoiceSetting(self, section, option, enabled):
        """Enable a choice field in readonly mode or disable it."""
        self._enable_setting(section, option, enabled, 'readonly')

    def setTextSetting(self, section, option, value):
        """Change a staged text field, without persisting it."""
        self.controls[(section, option)].set(value)

    enable_text_setting = enableTextSetting
    enable_choice_setting = enableChoiceSetting
    set_text_setting = setTextSetting


# Historical class names: one implementation, not a second placeholder hierarchy.
SettingsPageBase = SettingsPage = PreferencesPage


class WindowBehaviorPage(PreferencesPage):
    """Preference controls for WindowBehavior."""
    pageIcon = 'windows'
    pageName = 'window'
    pageTitle = _('Window behavior')

    def __init__(self, parent, settings, *args, **kwargs):
        """
        Initialise la page "Window and Behavior".
        """
        super().__init__(parent, settings, *args, **kwargs)
        self.columnconfigure(1, weight=1)
        self._addBooleanSetting('window', 'splash', _('Show splash screen on startup'))
        self._addBooleanSetting('window', 'tips', _('Show tips window on startup'))
        self._addChoiceSetting('window', 'starticonized', _('Start with the main window iconized'), [('Never', _('Never')), ('Always', _('Always')), ('WhenClosedIconized', _('If it was iconized last session'))])
        self._addBooleanSetting('version', 'Notify', _('Check for new version of %(name)s on startup') % meta.data.metaDict)
        self._addBooleanSetting('view', 'developermessages', _('Check for messages from the %(name)s developers on startup') % meta.data.metaDict)
        self._addBooleanSetting('window', 'hidewheniconized', _('Hide main window when iconized'))
        self._addBooleanSetting('window', 'hidewhenclosed', _('Minimize main window when closed'))
        if not operating_system.isMac():
            self._addBooleanSetting('window', 'blinktaskbariconwhentrackingeffort', _('Make clock in the task bar tick when tracking effort'))


class TaskDatesPage(PreferencesPage):
    """Preference controls for TaskDates."""
    pageIcon = 'calendar_icon'
    pageName = 'task'
    pageTitle = _('Task dates')

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, **kwargs)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)
        self.columnconfigure(3, weight=1)
        self._addBooleanSetting('behavior', 'markparentcompletedwhenallchildrencompleted', _('Mark parent task completed when all children are completed'))
        self._addIntegerSetting('behavior', 'duesoonhours', _("Number of hours that tasks are considered to be 'due soon'"), minimum=0, maximum=9999)
        choices_dates_tied = [('', _('Nothing')), ('startdue', _('Changing the planned start date changes the due date')), ('duestart', _('Changing the due date changes the planned start date'))]
        self._addChoiceSetting('view', 'datestied', _('What to do with planned start and due date if the other one is changed'), choices_dates_tied)
        check_choices = [('preset', _('Preset')), ('propose', _('Propose'))]
        day_choices = [('today', _('Today')), ('tomorrow', _('Tomorrow')), ('dayaftertomorrow', _('Day after tomorrow')), ('nextfriday', _('Next Friday')), ('nextmonday', _('Next Monday'))]
        time_choices = [('startofday', _('Start of day')), ('startofworkingday', _('Start of working day')), ('currenttime', _('Current time')), ('endofworkingday', _('End of working day')), ('endofday', _('End of day'))]
        self._addMultiChoiceSetting('view', 'defaultplannedstartdatetime', _('Default planned start date and time'), check_choices, day_choices, time_choices)
        self._addMultiChoiceSetting('view', 'defaultduedatetime', _('Default due date and time'), check_choices, day_choices, time_choices)
        self._addMultiChoiceSetting('view', 'defaultactualstartdatetime', _('Default actual start date and time'), check_choices, day_choices, time_choices)
        self._addMultiChoiceSetting('view', 'defaultcompletiondatetime', _('Default completion date and time'), [check_choices[1]], day_choices, time_choices)
        self._addMultiChoiceSetting('view', 'defaultreminderdatetime', _('Default reminder date and time'), check_choices, day_choices, time_choices)
        self.__add_help_text()

    def __add_help_text(self):
        """ Ajoute le texte d'aide pour les paramètres de date et heure par défaut. """
        help_text = _('New tasks start with "Preset" dates and times filled in and checked. \n        "Proposed" dates and times are filled in, but not checked.\n\n        "Start of day" is midnight and "End of day" is just before midnight.\n         When using these, task viewers hide the time and show only the Date.\n\n        "Start of working day" and "End of working day" use the working day as set\n         in the Features tab of this preferences dialog.') % meta.data.metaDict
        help_frame = ttk.Frame(self)
        help_frame.grid(row=self.current_row, column=0, columnspan=4, sticky='ew', padx=5, pady=10)
        help_label = ttk.Label(help_frame, text=help_text, justify=tk.LEFT, wraplength=500)
        help_label.pack(fill='x', expand=True)
        self.current_row += 1


class TaskReminderPage(PreferencesPage):
    """Preference controls for TaskReminder."""
    pageIcon = 'clock_alarm_icon'
    pageName = 'reminder'
    pageTitle = _('Task reminders')

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, **kwargs)
        self.columnconfigure(2, weight=1)
        names = []
        notifier_names = notify.AbstractNotifier.names()
        for name in notifier_names:
            names.append((name, name))
        self._addChoiceSetting('feature', 'notifier', _('Notification system to use for reminders'), names)
        if operating_system.isMac() or operating_system.isGTK():
            help_text = _('(Needs espeak)') if operating_system.isGTK() else ''
            start_row = self.current_row
            self._addBooleanSetting('feature', 'sayreminder', _('Let the computer say the reminder'))
            if help_text:
                help_label = ttk.Label(self, text=help_text, foreground='gray', font=('TkDefaultFont', 9, 'italic'))
                help_label.grid(row=start_row, column=2, sticky='w', padx=5, pady=2)
        snoozeChoices = [(str(choice[0]), choice[1]) for choice in date.snoozeChoices]
        self._addChoiceSetting('view', 'defaultsnoozetime', _('Default snooze time to use after reminder'), snoozeChoices)
        snooze_options_for_list = [(choice[0], choice[1]) for choice in date.snoozeChoices[1:]]
        self._addMultipleChoiceSettings('view', 'snoozetimes', _('Snooze times to offer in task reminder dialog'), snooze_options_for_list)


class SavePage(PreferencesPage):
    """Preference controls for Save."""
    pageName = 'save'
    pageTitle = _('Files')
    pageIcon = 'save'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, *args, settings=settings, columns=3, **kwargs)
        self._addBooleanSetting('file', 'autosave', _('Auto save after every change'))
        self._addBooleanSetting('file', 'autoload', _('Auto load when the file changes on disk'))
        self._addBooleanSetting('file', 'nopoll', _('Smart filesystem monitoring'), _('Try to detect changes to the task file in real time.\nDo not check this if your task file is on a network share.\nYou must restart %s after changing this.') % meta.name)
        if not getattr(settings, "installed_tk", False):
            self._addBooleanSetting('file', 'saveinifileinprogramdir', _('Save settings (%s.ini) in the same\ndirectory as the program') % meta.filename, _('For running %s from a removable medium') % meta.name)
        self._addPathSetting('file', 'attachmentbase', _('Attachment base directory'), _('When adding an attachment, try to make\nits path relative to this one.'))
        self._addMultipleChoiceSettings('file', 'autoimport', _('Before saving, automatically import from'), [('Todo.txt', _('Todo.txt format'))], help_text=_('Before saving, %s automatically imports tasks\nfrom a Todo.txt file with the same name as the task file,\nbut with extension .txt') % meta.name)
        self._addMultipleChoiceSettings('file', 'autoexport', _('When saving, automatically export to'), [('Todo.txt', _('Todo.txt format'))], help_text=_('When saving, %s automatically exports tasks\nto a Todo.txt file with the same name as the task file,\nbut with extension .txt') % meta.name)


class LanguagePage(PreferencesPage):
    """Preference controls for Language."""
    pageIcon = 'person_talking_icon'
    pageName = 'language'
    pageTitle = _('Language')

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=3, **kwargs)
        available_languages = [('ar', 'الْعَرَبيّة (Arabic)'), ('eu_ES', 'Euskal Herria (Basque)'), ('be_BY', 'беларуская мова (Belarusian)'), ('bs_BA', 'босански (Bosnian)'), ('pt_BR', 'Português brasileiro (Brazilian Portuguese)'), ('br_FR', 'Brezhoneg (Breton)'), ('bg_BG', 'български (Bulgarian)'), ('ca_ES', 'Català (Catalan)'), ('zh_CN', '简体中文 (Simplified Chinese)'), ('zh_TW', '正體字 (Traditional Chinese)'), ('cs_CS', 'Čeština (Czech)'), ('da_DA', 'Dansk (Danish)'), ('nl_NL', 'Nederlands (Dutch)'), ('en_AU', 'English (Australia)'), ('en_CA', 'English (Canada)'), ('en_GB', 'English (UK)'), ('en_US', 'English (US)'), ('eo', 'Esperanto'), ('et_EE', 'Eesti keel (Estonian)'), ('fi_FI', 'Suomi (Finnish)'), ('fr_FR', 'Français (French)'), ('gl_ES', 'Galego (Galician)'), ('de_DE', 'Deutsch (German)'), ('nds_DE', 'Niederdeutsche Sprache (Low German)'), ('el_GR', 'ελληνικά (Greek)'), ('he_IL', 'עברית (Hebrew)'), ('hi_IN', 'हिन्दी, हिंदी (Hindi)'), ('hu_HU', 'Magyar (Hungarian)'), ('id_ID', 'Bahasa Indonesia (Indonesian)'), ('it_IT', 'Italiano (Italian)'), ('ja_JP', '日本語 (Japanese)'), ('ko_KO', '한국어/조선말 (Korean)'), ('lv_LV', 'Latviešu (Latvian)'), ('lt_LT', 'Lietuvių kalba (Lithuanian)'), ('mr_IN', 'मराठी Marāṭhī (Marathi)'), ('mn_CN', 'Монгол бичиг (Mongolian)'), ('nb_NO', 'Bokmål (Norwegian Bokmal)'), ('nn_NO', 'Nynorsk (Norwegian Nynorsk)'), ('oc_FR', "Lenga d'òc (Occitan)"), ('pap', 'Papiamentu (Papiamento)'), ('fa_IR', 'فارسی (Persian)'), ('pl_PL', 'Język polski (Polish)'), ('pt_PT', 'Português (Portuguese)'), ('ro_RO', 'Română (Romanian)'), ('ru_RU', 'Русский (Russian)'), ('sk_SK', 'Slovenčina (Slovak)'), ('sl_SI', 'Slovenski jezik (Slovene)'), ('es_ES', 'Español (Spanish)'), ('sv_SE', 'Svenska (Swedish)'), ('te_IN', 'తెలుగు (Telugu)'), ('th_TH', 'ภาษาไทย (Thai)'), ('tr_TR', 'Türkçe (Turkish)'), ('uk_UA', 'украї́нська мо́ва (Ukranian)'), ('vi_VI', 'tiếng Việt (Vietnamese)')]
        choices = [('', _('Let the system determine the language'))]
        allLanguages = dict(list(data.languages.values()))
        choices.extend((code, label) for code, label in available_languages
                       if code == 'en_US' or allLanguages.get(code, allLanguages.get(code.split('_')[0], False)))
        self._addChoiceSetting('view', 'language_set_by_user', _('Language'), choices)
        ttk.Label(self, text=_('Changing the language requires restarting the application.'), foreground='red').grid(row=self.current_row - 1, column=2, sticky='sw', padx=10)
        url = meta.i18n_url if hasattr(meta, 'i18n_url') else 'https://www.taskcoach.org/contribute.html#translations'
        self._addHyperlinkText(_('Language not found?'), url)

    def afterApply(self, pending):
        """Synchronize the effective locale only when the user changes it."""
        if any((section, option) == ('view', 'language_set_by_user') for section, option, _, _ in pending):
            self.settings.settext('view', 'language', self.get('view', 'language_set_by_user'))


class TaskAppearancePage(PreferencesPage):
    """Preference controls for TaskAppearance."""
    pageIcon = 'palette_icon'
    pageName = 'appearance'
    pageTitle = _('Task appearance')

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=9, growableColumn=-1, **kwargs)
        self._addAppearanceHeader()
        for status in task.Task.possibleStatuses():
            setting = '%stasks' % status
            self._addAppearanceSetting('fgcolor', setting, 'bgcolor', setting, 'font', setting, 'icon', setting, status.pluralLabel)
        help_text = _('These appearance settings can be overridden for individual tasks in the task edit dialog.')
        ttk.Label(self, text=help_text, wraplength=600, justify=tk.LEFT).grid(row=self.current_row, column=0, columnspan=9, sticky='w', padx=5, pady=10)
        self.current_row += 1


class FeaturesPage(PreferencesPage):
    """Preference controls for Features."""
    pageName = 'features'
    pageTitle = _('Features')
    pageIcon = 'cogwheel_icon'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=3, growableColumn=-1, **kwargs)
        self._addEntry(_('All settings on this tab require a restart of %s to take effect') % meta.name)
        syncml_available = False
        try:
            importlib.import_module("taskcoachlib.syncml.core")
            syncml_available = True
        except ImportError:
            pass
        if syncml_available:
            self._addBooleanSetting('feature', 'syncml', _('Enable SyncML'))
        self._addBooleanSetting('feature', 'iphone', _('Enable iPhone synchronization'))
        if operating_system.isGTK():
            self._addBooleanSetting('feature', 'usesm2', _('Use X11 session management'))
        self._addChoiceSetting('view', 'weekstart', _('Start of work week'), [('monday', _('Monday')), ('sunday', _('Sunday'))])
        self._addTimeSetting('view', 'efforthourstart', _('Hour of start of work day'), help_text=' ', minimum=0, maximum=23, defaultValue=9)
        self._addTimeSetting('view', 'efforthourend', _('Hour of end of work day'), help_text=' ', minimum=0, maximum=24, disabledMessage=_('End of day'), disabledValue=24, defaultValue=17)
        self._addBooleanSetting('calendarviewer', 'gradient', _('Use gradients in calendar views.\nThis may slow down Task Coach.'))
        choices = [(minutes, minutes) for minutes in ('5', '6', '10', '15', '20', '30')]
        self._addChoiceSetting('view', 'effortminuteinterval', _('Minutes between suggested times'), choices, help_text=_('In popup-menus for time selection (e.g. for setting the start \ntime of an effort) %(name)s will suggest times using this \nsetting. The smaller the number of minutes, the more times \nare suggested. Of course, you can also enter any time you \nwant beside the suggested times.') % {'name': meta.name})
        self._addIntegerSetting('feature', 'minidletime', _('Idle time notice'), minimum=0, help_text=_('If there is no user input for this amount of time\n(in minutes), %(name)s will ask what to do about current efforts.') % {'name': meta.name})
        self._addBooleanSetting('feature', 'decimaltime', _('Use decimal times for effort entries.'), _('Display one hour, fifteen minutes as 1.25 instead of 1:15\nThis is useful when creating invoices.'))
        self._addBooleanSetting('view', 'descriptionpopups', _('Show a popup with the description of an item\nwhen hovering over it'))

    def afterApply(self, pending):
        """Apply the first weekday to the Python calendar module."""
        if any((section, option) == ('view', 'weekstart') for section, option, _, _ in pending):
            calendar.setfirstweekday({'monday': calendar.MONDAY, 'sunday': calendar.SUNDAY}[self.get('view', 'weekstart')])


class IPhonePage(PreferencesPage):
    """Preference controls for IPhone."""
    pageName = 'iphone'
    pageTitle = _('iPhone')
    pageIcon = 'computer_handheld_icon'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=3, **kwargs)
        self._addTextSetting('iphone', 'password', _('Password for synchronization with iPhone'), password_mode=True, help_text=_('When synchronizing, enter this password on the iPhone to authorize it'))
        self._addTextSetting('iphone', 'service', _('Bonjour service name'), help_text=_('Requires restart'))
        self._addBooleanSetting('iphone', 'synccompleted', _('Upload completed tasks to device'))
        self._addBooleanSetting('iphone', 'showlog', _('Show the synchronization log'))


class EditorPage(PreferencesPage):
    """Preference controls for Editor."""
    pageName = 'editor'
    pageTitle = _('Editor')
    pageIcon = 'edit_icon'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=2, growableColumn=1, **kwargs)
        is_old_mac = operating_system.isMac() and (not operating_system.isMacOsXMountainLion_OrNewer())
        if is_old_mac:
            self._addBooleanSetting('editor', 'maccheckspelling', _('Check spelling in editors'))
        self._addEntry(_('Font to use in the description field of edit dialogs'))
        self._addFontSetting('editor', 'descriptionfont', _('Font'), 1, self.current_row)
        self.current_row += 1

    def afterApply(self, pending):
        """Update the editor spelling flag where the option is supported."""
        if ('editor', 'maccheckspelling') in self.controls:
            MultiLineTextCtrl.CheckSpelling = self.settings.getboolean('editor', 'maccheckspelling')


class OSXPage(PreferencesPage):
    """Preference controls for OSX."""
    pageName = 'os_darwin'
    pageTitle = _('macOS Specific')
    pageIcon = 'mac_icon'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=3, **kwargs)
        self._addBooleanSetting('os_darwin', 'getmailsubject', _('Get e-mail subject from Mail.app'), help_text=_('When dropping an e-mail from Mail.app, try to get its subject.\nThis takes up to 20 seconds.'))


class LinuxPage(PreferencesPage):
    """Preference controls for Linux."""
    pageName = 'os_linux'
    pageTitle = _('Linux Specific')
    pageIcon = 'linux_icon'

    def __init__(self, parent, settings, *args, **kwargs):
        """Create the controls for this page from the current settings."""
        super().__init__(parent, settings, *args, columns=3, **kwargs)
        self._addBooleanSetting('os_linux', 'focustextentry', _('Focus task subject in task editor'), help_text=_('When opening the task editor, select the task subject and focus it.\nThis overwrites the X selection.'))


class NotebookDialog(tk.Toplevel):
    """Reusable tabbed dialog with explicit modeless or modal presentation."""

    def __init__(self, parent, bitmap=None, *args, **kwargs):
        """Build the notebook and buttons; do not grab a withdrawn window."""
        title = kwargs.pop('title', _('Preferences'))
        super().__init__(parent, *args, **kwargs)
        self.withdraw()
        self.parent = parent
        self.result = None
        self._previous_grab = None
        self.transient(parent)
        self.bind('<Map>', self._on_map, add='+')
        self.bind('<Destroy>', self._on_destroy, add='+')
        self.title(title)
        if bitmap:
            try:
                self._icon = artprovider.getIcon(bitmap, desired_size=(16, 16))
                if self._icon:
                    self.iconphoto(False, self._icon)
            except (ValueError, tk.TclError, KeyError):
                log.warning('Cannot load dialog icon %s', bitmap, exc_info=True)
        main = ttk.Frame(self, padding=10)
        main.pack(fill='both', expand=True)
        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill='both', expand=True)
        self.pageInstances = []
        self._tabs = {}
        buttons = ttk.Frame(main)
        buttons.pack(fill='x', pady=(8, 0))
        ttk.Button(buttons, text=_('OK'), command=self.onOk).pack(side='right', padx=4)
        ttk.Button(buttons, text=_('Cancel'), command=self.onCancel).pack(side='right')
        self.protocol('WM_DELETE_WINDOW', self.onCancel)
        self.bind('<Escape>', lambda event: self.onCancel())
        try:
            self.addPages()
        except Exception:
            self.destroy()
            raise
        self.update_idletasks()
        # The content is scrollable, including on smaller laptop displays.
        width = min(max(self.winfo_reqwidth(), 760), int(self.winfo_screenwidth() * .90))
        height = min(max(self.winfo_reqheight(), 480), int(self.winfo_screenheight() * .85))
        self.geometry(f'{width}x{height}+{max(0, (self.winfo_screenwidth()-width)//2)}+{max(0, (self.winfo_screenheight()-height)//2)}')

    def addPages(self):
        """Populate the notebook in subclasses."""
        raise NotImplementedError

    def _addPage(self, page_class, settings):
        """Create a scrollable notebook tab and return the actual settings page."""
        tab = ttk.Frame(self.notebook)
        tab.rowconfigure(0, weight=1); tab.columnconfigure(0, weight=1)
        canvas = tk.Canvas(tab, highlightthickness=0, borderwidth=0, width=880, height=510)
        vertical = ttk.Scrollbar(tab, orient='vertical', command=canvas.yview)
        horizontal = ttk.Scrollbar(tab, orient='horizontal', command=canvas.xview)
        canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        canvas.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        page = page_class(canvas, settings=settings)
        item = canvas.create_window((0, 0), window=page, anchor='nw')
        def resize(event=None):
            canvas.itemconfigure(item, width=max(canvas.winfo_width(), page.winfo_reqwidth()))
            canvas.configure(scrollregion=canvas.bbox('all'))
        canvas.bind('<Configure>', resize)
        page.bind('<Configure>', resize)
        self.notebook.add(tab, text=page.pageTitle)
        self._tabs[page] = tab
        return page

    def _on_map(self, event):
        """Acquire the modal grab only once the top-level is visible."""
        if event.widget is self and self.grab_current() is not self:
            self._previous_grab = self.grab_current()
            self.grab_set()

    def _release_grab(self):
        """Restore a previously active dialog, if one still exists."""
        previous, self._previous_grab = self._previous_grab, None
        try:
            current = self.grab_current()
            if current is self:
                self.grab_release()
            if current in (self, None) and previous is not None and previous.winfo_exists():
                previous.grab_set()
        except tk.TclError:
            pass  # The root may be shutting down.

    def _on_destroy(self, event):
        """Clean up the modal state even when destroyed by the caller."""
        if event.widget is self:
            self._release_grab()

    def Show(self, show=True):
        """Show a modal window without blocking the caller, or withdraw it."""
        if show:
            self.deiconify()
            self.lift()
        else:
            self._release_grab()
            self.withdraw()
        return bool(show)

    def showModal(self):
        """Show, wait for the user, and return True for OK or False for Cancel."""
        self.Show()
        self.wait_window(self)
        return self.result

    ShowModal = showModal

    def onOk(self, event=None):
        """Close with a successful result."""
        self.result = True
        self._release_grab()
        self.destroy()

    def onCancel(self, event=None):
        """Close without applying staged settings."""
        self.result = False
        self._release_grab()
        self.destroy()


class PreferencesDialog(NotebookDialog):
    """Task Coach preferences, validated across all tabs before any write."""
    allPageNames = ['window', 'save', 'language', 'task', 'reminder', 'appearance',
                    'features', 'iphone', 'editor', 'os_darwin', 'os_linux']
    pages = dict(window=WindowBehaviorPage, save=SavePage, language=LanguagePage,
                 task=TaskDatesPage, reminder=TaskReminderPage, appearance=TaskAppearancePage,
                 features=FeaturesPage, iphone=IPhonePage, editor=EditorPage,
                 os_darwin=OSXPage, os_linux=LinuxPage)

    def __init__(self, parent, settings=None, *args, **kwargs):
        """Require the application's real settings object, never a demo replacement."""
        if settings is None:
            raise TypeError('PreferencesDialog requires settings')
        self.settings = settings
        super().__init__(parent, 'wrench_icon', *args, **kwargs)

    def __should_create_page(self, page_name):
        """Filter optional pages using the real feature flags and operating system."""
        if page_name == 'iphone':
            return self.settings.getboolean('feature', 'iphone')
        if page_name == 'os_darwin':
            return operating_system.isMac()
        if page_name == 'os_linux':
            return operating_system.isGTK()
        return True

    def addPages(self):
        """Create all applicable tabs in historical order."""
        for name in self.allPageNames:
            if self.__should_create_page(name):
                page = self.createPage(name)
                if page is not None:
                    self.pageInstances.append(page)

    def createPage(self, page_name):
        """Create a settings page by its stable public name."""
        page_class = self.pages.get(page_name)
        return self._addPage(page_class, self.settings) if page_class is not None else None

    def onOk(self, event=None):
        """Validate every page before committing; keep the dialog open on failure."""
        validated = []
        try:
            for page in self.pageInstances:
                validated.append((page, page.collectSettings()))
        except (ValueError, tk.TclError) as error:
            self.notebook.select(self._tabs[page])
            messagebox.showerror(_('Invalid preferences'), str(error), parent=self)
            return
        try:
            for page, pending in validated:
                page.commitSettings(pending)
            for page, pending in validated:
                page.afterApply(pending)
        except Exception:
            # Settings emits notifications on each write: a true rollback is not
            # provided by that API. Do not silently hide a partial commit.
            log.exception('Failed to apply preferences')
            messagebox.showerror(_('Error'), _('Could not apply all preferences. Some changes may already have been saved.'), parent=self)
            return
        super().onOk(event)


# Historical name, kept as an alias rather than a separate implementation.
Preferences = PreferencesDialog
