# -*- coding: utf-8 -*-

"""
Task Coach - Votre gestionnaire de tâches amical
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Carl Zmola <zmola@acm.org>

Task Coach est un logiciel libre: vous pouvez le redistribuer et/ou le modifier
selon les termes de la Licence Publique Générale GNU telle que publiée par
la Free Software Foundation, soit la version 3 de la Licence, ou
(à votre option) toute version ultérieure.

Task Coach est distribué dans l'espoir qu'il sera utile,
mais SANS AUCUNE GARANTIE; sans même la garantie implicite de
COMMERCIALISATION ou D'ADÉQUATION À UN USAGE PARTICULIER. Voir la
Licence Publique Générale GNU pour plus de détails.

Vous auriez dû recevoir une copie de la Licence Publique Générale GNU
avec ce programme. Si ce n'est pas le cas, consultez <http://www.gnu.org/licenses/>.
"""

# Contrôles de saisie métier Tkinter : aucune dépendance wxPython directe.
import calendar
import configparser
import datetime
import math
import re
import tkinter as tk
from tkinter import ttk, colorchooser, simpledialog, messagebox, font as tkfont

from taskcoachlib.domain import date
from taskcoachlib.i18n import _


class _EntryEvent:
    """Objet de compatibilité historique ; les bindings reçoivent un tk.Event."""
    def __init__(self, source=None):
        """Mémorise le contrôle source."""
        self.source = source

class DateTimeEntryEvent(_EntryEvent):
    """Nom historique de notification DateTime."""


class TimeDeltaEntryEvent(_EntryEvent):
    """Nom historique de notification TimeDelta."""


class AmountEntryEvent(_EntryEvent):
    """Nom historique de notification Amount."""


class PercentageEntryEvent(_EntryEvent):
    """Nom historique de notification Percentage."""


class FontEntryEvent(_EntryEvent):
    """Nom historique de notification Font."""


class ColorEntryEvent(_EntryEvent):
    """Nom historique de notification Color."""


class IconEntryEvent(_EntryEvent):
    """Nom historique de notification Icon."""


class ChoiceEntryEvent(_EntryEvent):
    """Nom historique de notification Choice."""


class TaskEntryEvent(_EntryEvent):
    """Nom historique de notification Task."""


class RecurrenceEntryEvent(_EntryEvent):
    """Nom historique de notification Recurrence."""


class _EntryFrame(ttk.Frame):
    """Contrat commun : écriture silencieuse, validation et notification unique."""

    def __init__(self, parent, *args, readonly=False, **kwargs):
        """Initialise l'état logique indépendamment de l'état des enfants."""
        super().__init__(parent, *args, **kwargs)
        self._readonly = readonly
        self._enabled = True
        self._callback = None
        self._controls = []
        self._last_key = None

    def _remember(self):
        """Enregistre la valeur affichée comme référence, sans événement."""
        self._last_key = self._key(self.GetValue())

    def _key(self, value):
        """Retourne une représentation comparable de la valeur."""
        return value

    def _commit(self, event=None):
        """Notifie une modification valide ; un retour de focus seul est neutre."""
        if not self._enabled or self._readonly:
            return
        try:
            key = self._key(self.GetValue())
        except (ValueError, tk.TclError, OverflowError):
            return
        if key != self._last_key:
            self._last_key = key
            if self._callback is not None:
                self._callback()
            if self.winfo_exists():
                self.event_generate(self.ValueChangedEventType)

    def setCallback(self, callback):
        """Enregistre un callback sans argument, en plus de l'événement virtuel."""
        self._callback = callback

    def Bind(self, sequence, handler, add='+'):
        """Alias historique de bind, avec ajout par défaut."""
        return self.bind(sequence, handler, add=add)

    def Enable(self, enable=True):
        """Active les enfants en préservant leur état lecture seule."""
        self._enabled = bool(enable)
        self._update_state()

    def Disable(self):
        """Désactive la modification utilisateur."""
        self.Enable(False)

    def _update_state(self):
        """Applique les états propres à chaque contrôle."""
        for control, normal in self._controls:
            control.configure(state=normal if self._enabled and not self._readonly else 'disabled')

    def focus_set(self):
        """Transfère le focus au premier contrôle de saisie."""
        if self._controls:
            self._controls[0][0].focus_set()
        else:
            super().focus_set()

    def NavigateBook(self, event):
        """Recherche un carnet parent capable de changer d'onglet."""
        parent = self.master
        while parent is not None:
            navigate = getattr(parent, 'NavigateBook', None)
            if callable(navigate):
                navigate(not bool(event.state & 1))
                return 'break'
            parent = getattr(parent, 'master', None)
        return None


class _TextEntry(_EntryFrame):
    """Champ textuel typé, validé lors de la lecture et de la confirmation."""

    def _init_text(self):
        """Crée le champ et ses bindings locaux."""
        self._variable = tk.StringVar(master=self)
        self._entry = ttk.Entry(self, textvariable=self._variable)
        self._entry.pack(side='left', fill='x', expand=True)
        self._controls.append((self._entry, 'normal'))
        for sequence in ('<Return>', '<FocusOut>'):
            self._entry.bind(sequence, self._commit, add='+')
        self._entry.bind('<Control-Tab>', self.NavigateBook, add='+')
        self._entry.bind('<Control-Shift-Tab>', self.NavigateBook, add='+')

    def _read(self, parser):
        """Marque une saisie invalide sans remplacer son contenu."""
        try:
            value = parser(self._variable.get())
        except (ValueError, OverflowError) as error:
            self._entry.state(['invalid'])
            raise ValueError(str(error)) from error
        self._entry.state(['!invalid'])
        return value

    def _write(self, text):
        """Écrit même dans un champ désactivé grâce à StringVar."""
        self._variable.set(text)
        self._entry.state(['!invalid'])


class DateTimeEntry(_TextEntry):
    """DateTime Task Coach, date vide, propositions et durées relatives."""
    defaultDateTime = date.DateTime()
    ValueChangedEventType = '<<DateTimeEntryChanged>>'

    def __init__(self, parent, settings=None, initialDateTime=None, readonly=False,
                 noneAllowed=True, showSeconds=False, suggestedDateTime=None,
                 showRelative=False, adjustEndOfDay=False, units=None, *args, **kwargs):
        """Configure le format, les horaires proposés et les contrôles de date."""
        super().__init__(parent, *args, readonly=readonly, **kwargs)
        self.settings = settings
        self.noneAllowed = noneAllowed
        self.showSeconds = showSeconds
        self.showRelative = showRelative
        self.adjustEndOfDay = adjustEndOfDay
        self.units = list(units or [(_('Minute(s)'), 60), (_('Hour(s)'), 3600),
                                    (_('Day(s)'), 86400), (_('Week(s)'), 604800)])
        self._suggested = suggestedDateTime
        self._relative_start = None
        self._relative_choices = []
        self._choices_enabled = True
        self._relative_hidden = False
        self.startHour = self._setting('efforthourstart', 8, 0, 23)
        self.endHour = self._setting('efforthourend', 18, 0, 23)
        self.interval = self._setting('effortminuteinterval', 15, 1, 60)
        self.format_string = '%d/%m/%Y %H:%M' + (':%S' if showSeconds else '')
        self._init_text()
        self.entry, self.entry_var = self._entry, self._variable
        self.button = ttk.Button(self, text='…', command=self.show_datetime_picker)
        self.button.pack(side='left')
        self._controls.append((self.button, 'normal'))
        self._relative_button = ttk.Button(self, text=_('Relative'), command=self._choose_relative)
        if showRelative:
            self._relative_button.pack(side='left')
        self._controls.append((self._relative_button, 'normal'))
        if noneAllowed:
            clear = ttk.Button(self, text='×', command=self._clear)
            clear.pack(side='left')
            self._controls.append((clear, 'normal'))
        self.SetValue(initialDateTime)
        self._update_state()

    def _setting(self, name, default, minimum, maximum):
        """Lit un réglage horaire, avec valeur de secours si absent."""
        if self.settings is None:
            return default
        try:
            value = self.settings.getint('view', name)
            return value if minimum <= value <= maximum else default
        except (AttributeError, ValueError, KeyError, configparser.Error):
            return default

    def _format(self, value):
        """Ne représente jamais la sentinelle par une date de l'an 9999."""
        return '' if value == self.defaultDateTime else value.strftime(self.format_string)

    def _parse(self, text):
        """Analyse une date absolue et applique la convention de fin de journée."""
        text = text.strip()
        if not text:
            if self.noneAllowed:
                return self.defaultDateTime
            raise ValueError(_('Date/time is required'))
        if text == self._format(self._datetime):
            value = self._datetime
        else:
            value = date.DateTime.fromDateTime(datetime.datetime.strptime(text, self.format_string))
        if value == self.defaultDateTime:
            if self.noneAllowed:
                return value
            raise ValueError(_('Date/time is required'))
        if self.adjustEndOfDay and value.time() == datetime.time(23, 59):
            return value.replace(second=59, microsecond=999999)
        return value

    def SetValue(self, newValue=None):
        """Affiche une date sans notification et préserve sa précision cachée."""
        self._datetime = self.defaultDateTime if newValue is None else date.DateTime.fromDateTime(newValue)
        self._write(self._format(self._datetime))
        # Un champ obligatoire vide peut être initialisé avant sa saisie.
        try:
            self._remember()
        except ValueError:
            self._last_key = None

    def GetValue(self):
        """Retourne exclusivement un DateTime du domaine."""
        return self._read(self._parse)

    def SetNone(self):
        """Efface silencieusement la date ; refus si obligatoire."""
        if not self.noneAllowed:
            raise ValueError(_('Date/time is required'))
        self.SetValue()

    def _clear(self):
        """Efface la date à la demande de l'utilisateur."""
        self._write('')
        self._commit()

    def _commit(self, event=None):
        """Conserve la date validée avant d'avertir les abonnés."""
        if self._enabled and not self._readonly:
            try:
                self._datetime = self.GetValue()
            except ValueError:
                return
        super()._commit(event)

    on_entry_changed = _commit
    onDateTimeCtrlEdited = _commit

    def setSuggested(self, suggestedDateTime):
        """Mémorise une proposition sans modifier la date métier."""
        self._suggested = suggestedDateTime

    def _suggestion(self):
        """Retourne la date saisie, proposée ou courante pour le sélecteur."""
        try:
            value = self.GetValue()
        except ValueError:
            value = self.defaultDateTime
        if value == self.defaultDateTime:
            value = self._suggested
        return date.Now() if value is None or value == self.defaultDateTime else value

    def show_datetime_picker(self):
        """Ouvre un sélecteur date/heure avec propositions horaires configurées."""
        if not self._enabled or self._readonly:
            return
        dialog = _DateDialog(self, self._suggestion())
        if dialog.result is not None:
            self._write(self._format(dialog.result))
            # Le sélecteur peut explicitement modifier la précision cachée.
            self._datetime = dialog.result
            self._commit()

    def EnableChoices(self, enabled=True):
        """Active ou désactive les propositions du sélecteur."""
        self._choices_enabled = bool(enabled)

    def SetRelativeChoicesStart(self, start=None):
        """Définit la date de départ des calculs relatifs."""
        self._relative_start = start
        self._update_state()

    def GetRelativeChoicesStart(self):
        """Retourne le point de départ relatif."""
        return self._relative_start

    def LoadChoices(self, choices):
        """Charge les durées prédéfinies exprimées en minutes (CSV ou iterable)."""
        self._relative_choices = [int(x) for x in (choices.split(',') if isinstance(choices, str) else choices) if str(x).strip()]

    def HideRelativeButton(self):
        """Masque le bouton relatif sans supprimer ses réglages."""
        self._relative_hidden = True
        self._relative_button.pack_forget()

    def _update_state(self):
        """Respecte l'absence de date de départ pour les durées relatives."""
        super()._update_state()
        if self._relative_start is None or self._relative_start == self.defaultDateTime:
            self._relative_button.configure(state='disabled')

    def _choose_relative(self):
        """Propose une durée depuis la date de départ, sans modifier si annulée."""
        if not self._enabled or self._readonly or self._relative_start in (None, self.defaultDateTime):
            return
        dialog = _RelativeDialog(self)
        if dialog.result is not None:
            self.applyRelative(*dialog.result)

    def applyRelative(self, amount, unitSeconds):
        """Applique une durée signée à la date de référence, puis notifie."""
        if not self._enabled or self._readonly:
            return
        if self._relative_start in (None, self.defaultDateTime):
            raise ValueError(_('Relative start date is required'))
        value = date.DateTime.fromDateTime(self._relative_start + datetime.timedelta(seconds=amount * unitSeconds))
        self._datetime = value
        self._write(self._format(value))
        self._commit()

    def Cleanup(self):
        """Libère le callback ; les bindings enfants sont détruits par Tk."""
        self._callback = None


class _DateDialog(simpledialog.Dialog):
    """Sélecteur modal natif avec champs date et heure indépendants."""

    def __init__(self, entry, value):
        """Retient les paramètres du contrôle appelant."""
        self.entry, self.value = entry, value
        super().__init__(entry, _('Date/time'))

    def body(self, master):
        """Construit les champs et les listes horaires."""
        self.variables = []
        specs = [(_('Date'), self.value.strftime('%d/%m/%Y'), ()),
                 (_('Hour(s)'), f'{self.value.hour:02}', tuple(f'{i:02}' for i in range(self.entry.startHour, self.entry.endHour + 1))),
                 (_('Minute(s)'), f'{self.value.minute:02}', tuple(f'{i:02}' for i in range(0, 60, self.entry.interval)))]
        if self.entry.showSeconds:
            specs.append((_('Second(s)'), f'{self.value.second:02}', tuple(f'{i:02}' for i in range(0,60,self.entry.interval))))
        first = None
        for row, (label, value, choices) in enumerate(specs):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky='w')
            var = tk.StringVar(master=master, value=value)
            control = ttk.Combobox(master, textvariable=var, values=choices) if choices and self.entry._choices_enabled else ttk.Entry(master, textvariable=var)
            control.grid(row=row, column=1, sticky='ew')
            self.variables.append(var)
            if first is None:
                first = control
        self._year, self._month = self.value.year, self.value.month
        self._calendar = ttk.Frame(master)
        self._calendar.grid(row=len(specs), column=0, columnspan=2, sticky='ew', pady=6)
        self._draw_calendar()
        return first

    def _draw_calendar(self):
        """Affiche le mois courant, en conservant la saisie manuelle possible."""
        for child in self._calendar.winfo_children():
            child.destroy()
        ttk.Button(self._calendar, text='‹', width=3, command=lambda: self._move_month(-1)).grid(row=0, column=0)
        ttk.Label(self._calendar, text=f'{self._month:02}/{self._year}', anchor='center').grid(row=0, column=1, columnspan=5, sticky='ew')
        ttk.Button(self._calendar, text='›', width=3, command=lambda: self._move_month(1)).grid(row=0, column=6)
        for col, label in enumerate((_('Mon'), _('Tue'), _('Wed'), _('Thu'), _('Fri'), _('Sat'), _('Sun'))):
            ttk.Label(self._calendar, text=label, anchor='center').grid(row=1, column=col, sticky='ew')
        for row, week in enumerate(calendar.Calendar(firstweekday=0).monthdayscalendar(self._year, self._month), 2):
            for col, day in enumerate(week):
                if day:
                    ttk.Button(self._calendar, text=str(day), width=3,
                               command=lambda d=day: self._select_day(d)).grid(row=row, column=col, sticky='ew')

    def _move_month(self, delta):
        """Change le mois visible, sans modifier la date sélectionnée."""
        year, month = divmod(self._year * 12 + self._month - 1 + delta, 12)
        if 1 <= year <= 9999:
            self._year, self._month = year, month + 1
            self._draw_calendar()

    def _select_day(self, day):
        """Inscrit la date du jour cliqué dans le champ du dialogue."""
        self.variables[0].set(f'{day:02}/{self._month:02}/{self._year:04}')

    def validate(self):
        """Refuse une date impossible avant de fermer la boîte."""
        values = [v.get() for v in self.variables]
        text = values[0] + ' ' + ':'.join(values[1:])
        try:
            parsed = date.DateTime.fromDateTime(datetime.datetime.strptime(text, self.entry.format_string))
            # Ne pas perdre les secondes ou fractions non affichées si l'utilisateur
            # valide le dialogue sans modifier la valeur visible.
            self.result = self.value if text == self.entry._format(self.value) else parsed
            return True
        except ValueError:
            messagebox.showerror(_('Error'), _('Invalid date/time'), parent=self)
            return False


class _RelativeDialog(simpledialog.Dialog):
    """Choix d'un nombre d'unités relatives ou d'une durée prédéfinie."""

    def __init__(self, entry):
        """Récupère les unités et propositions autorisées."""
        self.entry = entry
        super().__init__(entry, _('Relative'))

    def body(self, master):
        """Crée le nombre et l'unité avec propositions en minutes."""
        self.amount = ttk.Entry(master)
        self.amount.insert(0, '0')
        self.amount.pack(fill='x')
        self._units = list(self.entry.units)
        self.unit = ttk.Combobox(master, state='readonly', values=[label for label, _seconds in self._units])
        self.unit.current(0)
        self.unit.pack(fill='x')
        if self.entry._relative_choices:
            ttk.Label(master, text=_('Minute(s)')).pack(anchor='w')
            presets = ttk.Combobox(master, state='readonly', values=self.entry._relative_choices)
            presets.pack(fill='x')
            presets.bind('<<ComboboxSelected>>', lambda event: self._select_preset(presets.get()))
        return self.amount

    def _select_preset(self, minutes):
        """Les valeurs prédéfinies sont toujours des minutes, même si les unités diffèrent."""
        # Le choix prédéfini doit rester exact avec une liste d'unités personnalisée.
        for i, (_label, seconds) in enumerate(self._units):
            if seconds and int(minutes) * 60 % seconds == 0:
                self.unit.current(i)
                self.amount.delete(0, 'end')
                self.amount.insert(0, str(int(minutes) * 60 // seconds))
                return
        self.amount.delete(0, 'end')
        self.amount.insert(0, str(minutes))
        # Ajouter une unité minute locale si aucune unité ne représente ce choix.
        self._units.append((_('Minute(s)'), 60))
        self.unit.configure(values=[label for label, _ in self._units])
        self.unit.current(len(self._units) - 1)

    def validate(self):
        """Valide le calcul avant fermeture."""
        try:
            amount = int(self.amount.get())
            seconds = self._units[self.unit.current()][1]
            self.entry._relative_start + datetime.timedelta(seconds=amount * seconds)
            self.result = amount, seconds
            return True
        except (ValueError, OverflowError):
            messagebox.showerror(_('Error'), _('Invalid duration'), parent=self)
            return False


class TimeDeltaEntry(_TextEntry):
    """Durée signée, y compris au-delà de 24 heures."""
    defaultTimeDelta = date.TimeDelta()
    ValueChangedEventType = '<<TimeDeltaEntryChanged>>'

    def __init__(self, parent, timeDelta=None, readonly=False, *args, **kwargs):
        """Initialise le champ de durée."""
        super().__init__(parent, *args, readonly=readonly, **kwargs)
        self._init_text()
        self.SetValue(timeDelta)
        self._update_state()

    def _parse(self, text):
        """Analyse H:MM:SS ; conserve les fractions cachées si inchangées."""
        if text == self._formatted:
            return self._value
        match = re.fullmatch(r'([+-]?)([0-9]+):([0-5][0-9]):([0-5][0-9])', text.strip())
        if not match:
            raise ValueError('H:MM:SS')
        sign, h, m, s = match.groups()
        seconds = int(h) * 3600 + int(m) * 60 + int(s)
        return date.TimeDelta(seconds=-seconds if sign == '-' else seconds)

    def GetValue(self):
        """Retourne un TimeDelta métier."""
        return self._read(self._parse)

    def SetValue(self, newTimeDelta=None):
        """Actualise même un contrôle désactivé, sans perdre les microsecondes."""
        value = self.defaultTimeDelta if newTimeDelta is None else newTimeDelta
        self._value = date.TimeDelta(days=value.days, seconds=value.seconds, microseconds=value.microseconds)
        seconds = int(abs(self._value).total_seconds())
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        self._formatted = f'{"-" if self._value < self.defaultTimeDelta else ""}{h}:{m:02}:{s:02}'
        self._write(self._formatted)
        self._remember()

    def _commit(self, event=None):
        """Conserve la durée validée comme nouvelle référence textuelle."""
        if self._enabled and not self._readonly:
            try:
                self._value = self.GetValue()
                self._formatted = self._variable.get()
            except ValueError:
                return
        super()._commit(event)

    _changed = _commit


class AmountEntry(_TextEntry):
    """Montant flottant fini, avec séparateur décimal point ou virgule."""
    ValueChangedEventType = '<<AmountEntryChanged>>'

    def __init__(self, parent, amount=0.0, readonly=False, *args, **kwargs):
        """Construit le contrôle et ses limites éventuelles."""
        self._minimum = kwargs.pop('minValue', None)
        self._maximum = kwargs.pop('maxValue', None)
        super().__init__(parent, *args, readonly=readonly, **kwargs)
        self._variable = tk.StringVar(master=self)
        self._entry = self.createEntry(amount)
        self._entry.pack(fill='x', expand=True)
        self._controls.append((self._entry, 'normal'))
        for seq in ('<Return>', '<FocusOut>'):
            self._entry.bind(seq, self._commit, add='+')
        self._entry.bind('<Control-Tab>', self.NavigateBook, add='+')
        self._entry.bind('<Control-Shift-Tab>', self.NavigateBook, add='+')
        self.SetValue(amount)
        self._update_state()

    def createEntry(self, amount):
        """Fabrique le champ texte natif associé à la variable."""
        return ttk.Entry(self, textvariable=self._variable)

    def _parse(self, text):
        """Vérifie la finitude et les bornes du montant."""
        value = float(text.strip().replace(',', '.'))
        if not math.isfinite(value) or (self._minimum is not None and value < self._minimum) or (self._maximum is not None and value > self._maximum):
            raise ValueError(_('Invalid amount'))
        return value

    def GetValue(self):
        """Retourne un float, jamais une chaîne localisée."""
        return self._read(self._parse)

    def SetValue(self, value):
        """Valide avant toute modification silencieuse de l'affichage."""
        value = self._parse(str(value))
        self._write(str(value))
        self._remember()

    _changed = _EntryFrame._commit


class PercentageEntry(_EntryFrame):
    """Pourcentage entier et curseur synchronisés par une garde de valeur."""
    ValueChangedEventType = '<<PercentageEntryChanged>>'

    def __init__(self, parent, percentage=0, *args, **kwargs):
        """Crée un Spinbox et un Scale, sans événements à l'initialisation."""
        super().__init__(parent, *args, **kwargs)
        self._variable = tk.StringVar(master=self)
        self._slider_var = tk.IntVar(master=self)
        self._entry = self._createSpinCtrl(percentage)
        self._slider = self._createSlider(percentage)
        self._entry.pack(side='left')
        self._slider.pack(side='left', fill='x', expand=True)
        self._controls.extend([(self._entry, 'normal'), (self._slider, 'normal')])
        self.SetValue(percentage)
        self._update_state()

    def _createSpinCtrl(self, percentage):
        """Construit le champ numérique éditable."""
        control = ttk.Spinbox(self, from_=0, to=100, width=5, textvariable=self._variable, command=self.on_spin)
        for seq in ('<Return>', '<FocusOut>'):
            control.bind(seq, self.on_spin, add='+')
        return control

    def _createSlider(self, percentage):
        """Construit le curseur natif ; la variable permet l'écriture silencieuse."""
        return tk.Scale(self, from_=0, to=100, orient='horizontal', resolution=1, tickinterval=25, showvalue=False, variable=self._slider_var, command=self.on_slider_scroll)

    @staticmethod
    def _validate(value):
        """Accepte les nombres entiers compris entre 0 et 100."""
        n = float(value)
        if not math.isfinite(n) or not n.is_integer() or not 0 <= n <= 100:
            raise ValueError(_('Invalid percentage'))
        return int(n)

    def GetValue(self):
        """Lit le champ, même avant la perte de focus."""
        try:
            value = self._validate(self._variable.get())
        except ValueError:
            self._entry.state(['invalid'])
            raise
        self._entry.state(['!invalid'])
        return value

    def SetValue(self, value):
        """Synchronise les deux contrôles sans notification."""
        value = self._validate(value)
        self._variable.set(str(value))
        self._slider_var.set(value)
        self._entry.state(['!invalid'])
        self._remember()

    def on_slider_scroll(self, value):
        """Traite un déplacement réel du curseur."""
        if not self._enabled or self._readonly:
            return
        self._variable.set(str(self._validate(value)))
        self._commit()

    def on_spin(self, event=None):
        """Valide la saisie et aligne le curseur."""
        if not self._enabled or self._readonly:
            return
        try:
            self._slider_var.set(self.GetValue())
        except ValueError:
            return
        self._commit()

    onSliderScroll = on_slider_scroll
    onSpin = on_spin
    _create_spin_ctrl = _createSpinCtrl
    _create_slider = _createSlider

    def syncControl(self, controlToWrite, controlToRead):
        """Synchronise selon le contrôle d'origine, comme l'API historique."""
        if controlToRead is self._slider:
            self.on_slider_scroll(self._slider.get())
        else:
            self.on_spin()



def _color_hex(widget, value):
    """Convertit une couleur Tk ou RGB(A) en couleur d'affichage Tk."""
    if isinstance(value, (tuple, list)):
        if len(value) not in (3, 4) or any(not isinstance(c, int) or not 0 <= c <= 255 for c in value):
            raise ValueError(_('Invalid color'))
        value = '#%02x%02x%02x' % tuple(value[:3])
    if value is None:
        value = 'black'
    try:
        return '#%02x%02x%02x' % tuple(c // 257 for c in widget.winfo_rgb(value))
    except tk.TclError as error:
        raise ValueError(_('Invalid color')) from error


def _rgb(widget, value):
    """Retourne les trois composantes métier 8 bits."""
    hexvalue = _color_hex(widget, value)
    return tuple(int(hexvalue[i:i+2], 16) for i in (1, 3, 5))


class _FontDialog(simpledialog.Dialog):
    """Sélecteur de police autonome, sans dépendance tkfontchooser."""

    def __init__(self, parent, font):
        """Lit la description initiale sans modifier la police métier."""
        self.initial = tkfont.Font(root=parent, font=font).actual()
        super().__init__(parent, _('Choose font'))

    def body(self, master):
        """Présente les familles, tailles et styles Tk disponibles."""
        self.family = tk.StringVar(master=master, value=self.initial['family'])
        self.size = tk.StringVar(master=master, value=str(self.initial['size']))
        self.bold = tk.BooleanVar(master=master, value=self.initial['weight'] == 'bold')
        self.italic = tk.BooleanVar(master=master, value=self.initial['slant'] == 'italic')
        self.underline = tk.BooleanVar(master=master, value=self.initial['underline'])
        self.overstrike = tk.BooleanVar(master=master, value=self.initial['overstrike'])
        ttk.Label(master, text=_('Font')).grid(row=0, column=0, sticky='w')
        family = ttk.Combobox(master, textvariable=self.family, values=sorted(set(tkfont.families(master)), key=str.casefold))
        family.grid(row=0, column=1, sticky='ew')
        ttk.Label(master, text=_('Size')).grid(row=1, column=0, sticky='w')
        ttk.Spinbox(master, from_=1, to=200, textvariable=self.size).grid(row=1, column=1, sticky='ew')
        for row, (label, var) in enumerate([(_('Bold'), self.bold), (_('Italic'), self.italic), (_('Underline'), self.underline), (_('Strikethrough'), self.overstrike)], 2):
            ttk.Checkbutton(master, text=label, variable=var).grid(row=row, column=0, columnspan=2, sticky='w')
        return family

    def validate(self):
        """Crée une nouvelle police indépendante seulement après validation."""
        try:
            size = int(self.size.get())
            if not size or not self.family.get().strip():
                raise ValueError()
            self.result = tkfont.Font(root=self.parent, family=self.family.get(), size=size,
                                     weight='bold' if self.bold.get() else 'normal',
                                     slant='italic' if self.italic.get() else 'roman',
                                     underline=self.underline.get(), overstrike=self.overstrike.get())
            return True
        except (ValueError, tk.TclError):
            messagebox.showerror(_('Error'), _('Invalid font'), parent=self)
            return False


_UNSET = object()


class FontEntry(_EntryFrame):
    """Police personnalisée ou héritée, avec couleurs d'aperçu indépendantes."""
    ValueChangedEventType = '<<FontEntryChanged>>'

    def __init__(self, parent, currentFont=None, currentColor=_UNSET, currentBgColor=None, *args, **kwargs):
        """Rétablit la signature historique, sans dépendre de fontpickertk."""
        show_color = kwargs.pop('showColor', currentColor is not _UNSET)
        super().__init__(parent, *args, **kwargs)
        self._defaultFont = tkfont.nametofont('TkDefaultFont', root=self)
        self._effectiveFont = self._defaultFont
        self._selectedFont = currentFont
        self._color = 'black' if currentColor is _UNSET else currentColor
        self._bgColor = currentBgColor
        self._font_use_variable = tk.BooleanVar(master=self, value=currentFont is not None)
        self._fontCheckBox = ttk.Checkbutton(self, text=_('Use font:'), variable=self._font_use_variable, command=self.on_checked)
        self._fontCheckBox.pack(side='left')
        self._fontPicker = ttk.Button(self, command=self._choose_font)
        self._fontPicker.pack(side='left', fill='x', expand=True)
        self._colorButton = ttk.Button(self, text=_('Color'), command=self._choose_color)
        # L'éditeur d'apparence actuel synchronise les couleurs séparément.
        # Ne pas proposer une modification qui ne serait pas enregistrée.
        if show_color:
            self._colorButton.pack(side='left')
        self._preview = tk.Label(self, text='Aa')
        self._preview.pack(side='left', padx=4)
        self._preview_bg = self._preview.cget('background')
        self._controls.extend([(self._fontCheckBox, 'normal'), (self._fontPicker, 'normal'), (self._colorButton, 'normal')])
        self.SetValue(currentFont)
        self._update_state()

    def _display_font(self):
        """Retourne la police effectivement affichée."""
        return (self._selectedFont or self._effectiveFont) if self._font_use_variable.get() else self._effectiveFont

    def _refresh(self):
        """Affiche une police héritée sans l'enregistrer comme surcharge."""
        font = self._display_font()
        actual = tkfont.Font(root=self, font=font).actual()
        self._fontPicker.configure(text=f"{actual['family']} {actual['size']}")
        self._preview.configure(font=font, foreground=_color_hex(self, self._color),
                                background=self._preview_bg if self._bgColor is None else _color_hex(self, self._bgColor))

    def _key(self, value):
        """Compare les attributs de police et couleurs, pas l'identité Tcl."""
        return (None if value is None else tuple(sorted(tkfont.Font(root=self, font=value).actual().items())),
                self._color, self._bgColor)

    def setEffectiveFont(self, font):
        """Définit la police héritée sans modifier GetValue()."""
        self._effectiveFont = self._defaultFont if font is None else font
        self._refresh()

    def on_checked(self, event=None):
        """Active une surcharge explicite ou revient à l'héritage."""
        if self._font_use_variable.get():
            self._selectedFont = self._selectedFont or self._effectiveFont
        else:
            self._selectedFont = None
        self._refresh()
        self._commit()

    onChecked = on_checked

    def _choose_font(self):
        """Ouvre le sélecteur indépendant ; annuler ne change rien."""
        if not self._enabled or self._readonly:
            return
        dialog = _FontDialog(self, self._display_font())
        if dialog.result is not None:
            self._selectedFont = dialog.result
            self.on_font_picked()

    def on_font_picked(self, event=None):
        """Coche automatiquement la surcharge après un choix utilisateur."""
        self._font_use_variable.set(True)
        self._refresh()
        self._commit()

    onFontPicked = on_font_picked

    def _choose_color(self):
        """Choisit la couleur d'aperçu et avertit FontColorSync."""
        if not self._enabled or self._readonly:
            return
        rgb, color = colorchooser.askcolor(color=_color_hex(self, self._color), parent=self)
        if color:
            self._color = tuple(round(c) for c in rgb)
            self._refresh()
            self._commit()

    def GetValue(self):
        """Retourne une police Tk ou None pour l'héritage."""
        return self._selectedFont if self._font_use_variable.get() else None

    def SetValue(self, newFont):
        """Actualise la police sans envoyer d'événement."""
        if newFont is not None:
            tkfont.Font(root=self, font=newFont)
        self._selectedFont = newFont
        self._font_use_variable.set(newFont is not None)
        self._refresh()
        self._remember()

    def GetColor(self):
        """Retourne la couleur de premier plan métier."""
        return self._color

    def SetColor(self, newColor):
        """Actualise silencieusement la couleur de premier plan."""
        _color_hex(self, newColor)
        self._color = newColor
        self._refresh()
        self._remember()

    def GetBgColor(self):
        """Retourne la couleur de fond métier, éventuellement None."""
        return self._bgColor

    def SetBgColor(self, newColor):
        """Actualise silencieusement la couleur de fond."""
        _color_hex(self, newColor)
        self._bgColor = newColor
        self._refresh()
        self._remember()


class ColorEntry(_EntryFrame):
    """Surcharge de couleur facultative avec aperçu de la couleur héritée."""
    ValueChangedEventType = '<<ColorEntryChanged>>'

    def __init__(self, parent, currentColor=None, defaultColor='#FFFFFF', *args, **kwargs):
        """Crée la case de surcharge et le bouton de choix de couleur."""
        super().__init__(parent, *args, **kwargs)
        self._defaultColor = defaultColor
        self._effectiveColor = defaultColor
        self._domain_color = currentColor
        self._color_use_variable = tk.BooleanVar(master=self, value=currentColor is not None)
        self._colorCheckBox = ttk.Checkbutton(self, text=_('Use color:'), variable=self._color_use_variable, command=self.onChecked)
        self._colorCheckBox.pack(side='left')
        self._colorPicker = tk.Button(self, command=self.onColorPicked)
        self._colorPicker.pack(side='left', fill='x', expand=True)
        self._controls.extend([(self._colorCheckBox, 'normal'), (self._colorPicker, 'normal')])
        self.SetValue(currentColor)
        self._update_state()

    def _to_hex(self, color):
        """Traduit une couleur métier en chaîne Tk."""
        return _color_hex(self, color)

    def _refresh(self):
        """Affiche la couleur explicite ou héritée avec contraste lisible."""
        value = self.GetValue()
        hexcolor = self._to_hex(self._effectiveColor if value is None else value)
        r, g, b = _rgb(self, hexcolor)
        fg = 'black' if 299*r + 587*g + 114*b >= 128000 else 'white'
        self._colorPicker.currentColor = hexcolor
        self._colorPicker.configure(text=hexcolor, bg=hexcolor, fg=fg)

    def setEffectiveColor(self, color):
        """Actualise la couleur héritée, sans toucher à la surcharge."""
        effective = self._defaultColor if color is None else color
        self._to_hex(effective)
        self._effectiveColor = effective
        self._refresh()

    def onChecked(self, event=None):
        """Matérialise la couleur effective si l'utilisateur coche la case."""
        if self._color_use_variable.get():
            self._domain_color = _rgb(self, self._effectiveColor)
        else:
            self._domain_color = None
        self._refresh()
        self._commit()

    def onColorPicked(self, event=None):
        """Choisit une couleur ; l'annulation ne modifie aucun état."""
        if not self._enabled or self._readonly:
            return
        rgb, color = colorchooser.askcolor(color=self._colorPicker.currentColor, parent=self)
        if color:
            self._domain_color = tuple(round(c) for c in rgb)
            self._color_use_variable.set(True)
            self._refresh()
            self._commit()

    def GetValue(self):
        """Retourne la couleur originale ou None si héritée."""
        return self._domain_color if self._color_use_variable.get() else None

    def SetValue(self, newColor):
        """Met à jour la surcharge en conservant le type de la valeur reçue."""
        if newColor is not None:
            self._to_hex(newColor)
        self._domain_color = newColor
        self._color_use_variable.set(newColor is not None)
        self._refresh()
        self._remember()


def _unique_labels(labels):
    """Garantit l'identification des entrées malgré des libellés homonymes."""
    result = []
    occupied = set(str(label) for label in labels)
    for label in labels:
        label = str(label)
        candidate, n = label, 2
        while candidate in result:
            candidate = f'{label} [{n}]'
            n += 1
            while candidate in occupied:
                candidate = f'{label} [{n}]'
                n += 1
        result.append(candidate)
    return result


class _ChoiceFrame(_EntryFrame):
    """Sélection par index, valeurs métier conservées hors de Tcl."""

    def _init_choices(self, choices, handler):
        """Construit une liste à libellés distincts et état readonly."""
        self._choices = list(choices)
        self._labels = _unique_labels([label for _, label in self._choices])
        self._combo = ttk.Combobox(self, values=self._labels, state='readonly')
        self._combo.pack(side='left', fill='x', expand=True)
        self._combo.bind('<<ComboboxSelected>>', handler, add='+')
        self._controls.append((self._combo, 'readonly'))
        self._unknown = None

    def GetValue(self):
        """Retourne la valeur métier associée à la ligne courante."""
        index = self._combo.current()
        return self._choices[index][0] if index >= 0 else self._unknown

    def SetValue(self, newValue):
        """Sélectionne par valeur ; conserve une valeur inconnue sans ambiguïté."""
        self._unknown = newValue
        for index, (value, _label) in enumerate(self._choices):
            if value == newValue:
                self._combo.current(index)
                break
        else:
            # Une chaîne vide pourrait être un libellé valide. Retirer la sélection
            # en choisissant une indication qui ne coïncide avec aucune ligne.
            label = '' if newValue is None else str(newValue)
            while label in self._labels:
                label += ' '
            self._combo.set(label)
        self._remember()


class ChoiceEntry(_ChoiceFrame):
    """Choix typé, notamment None, False, True, entiers et chaînes."""
    ValueChangedEventType = '<<ChoiceEntryChanged>>'

    def __init__(self, parent, choices, currentChoiceValue=None, *args, **kwargs):
        """Préserve le choix métier ; choisit la première ligne si aucune ne correspond."""
        super().__init__(parent, *args, **kwargs)
        self._init_choices(choices, self.onChoice)
        if self._choices and not any(value == currentChoiceValue for value, _ in self._choices):
            currentChoiceValue = self._choices[0][0]
        self.SetValue(currentChoiceValue)
        self._update_state()

    def onChoice(self, event=None):
        """Notifie une sélection réelle."""
        self._commit()


class IconEntry(_ChoiceFrame):
    """Sélection d'une icône du catalogue avec aperçu et exclusions."""
    ValueChangedEventType = '<<IconEntryChanged>>'

    def __init__(self, parent, currentIcon=None, excluded_icons=None, *args, **kwargs):
        """Charge le catalogue Tk uniquement lorsque ce widget est créé."""
        super().__init__(parent, *args, **kwargs)
        from taskcoachlib.guitk import artprovidertk
        self._art = artprovidertk
        catalog = artprovidertk.chooseableItemImages
        excluded = {excluded_icons} if isinstance(excluded_icons, str) else set(excluded_icons or ())
        self._init_choices([('', catalog.get('', _('No icon')))] + [(name, catalog[name]) for name in sorted(catalog) if name and name not in excluded], self.onIconPicked)
        self._image = None
        self._preview = ttk.Label(self)
        self._preview.pack(side='left', padx=4)
        self.SetValue(currentIcon)
        self._update_state()

    def _refresh(self):
        """Conserve la référence Python de l'image tant qu'elle est affichée."""
        name = self.GetValue()
        self._image = None
        if name:
            # Le fournisseur peut ne pas connaître une icône issue d'un ancien fichier.
            try:
                self._image = self._art.getIcon(name, (16, 16))
            except (KeyError, ValueError, OSError, tk.TclError):
                pass
        self._preview.configure(image=self._image if self._image is not None else '')

    def SetValue(self, newValue):
        """Normalise None en absence d'icône ; préserve les anciens noms."""
        super().SetValue(newValue or '')
        self._refresh()

    def onIconPicked(self, event=None):
        """Met à jour l'aperçu avant notification."""
        self._refresh()
        self._commit()

    def onChecked(self, event=None):
        """Efface l'icône explicitement (compatibilité historique)."""
        if self._enabled and not self._readonly:
            self._combo.current(0)
            self.onIconPicked()


class TaskEntry(_ChoiceFrame):
    """Sélecteur de tâches hiérarchiques sans perte des identités métier."""
    ValueChangedEventType = '<<TaskEntryChanged>>'

    def __init__(self, parent, rootTasks, selectedTask=None, *args, **kwargs):
        """Construit les lignes indentées ; conserve l'absence de sélection."""
        super().__init__(parent, *args, **kwargs)
        self._taskItems = []
        self._taskChoices = []
        self._seen = set()
        self._addTasksRecursively(rootTasks)
        self._init_choices(self._taskChoices, self.onTaskSelected)
        self._comboTreeBox = self._combo
        self.SetValue(selectedTask)
        self._update_state()

    def _addTasksRecursively(self, tasks, parentPrefix=''):
        """Ajoute les tâches d'un niveau, dans l'ordre fourni par le domaine."""
        for task in tasks:
            self._addTaskRecursively(task, parentPrefix)

    def _addTaskRecursively(self, task, parentPrefix=''):
        """Ignore les tâches supprimées et protège contre les cycles."""
        if id(task) in self._seen or task.isDeleted():
            return
        self._seen.add(id(task))
        self._taskItems.append(task)
        self._taskChoices.append((task, parentPrefix + task.subject()))
        self._addTasksRecursively(task.children(), parentPrefix + '  • ')

    def SetValue(self, task):
        """Ne sélectionne pas une tâche absente ou supprimée."""
        super().SetValue(task if task in self._taskItems else None)

    def onTaskSelected(self, event=None):
        """Notifie la sélection d'une tâche."""
        self._commit()


class RecurrenceEntry(_EntryFrame):
    """Édite les règles de récurrence sans remettre le compteur à zéro."""
    ValueChangedEventType = '<<RecurrenceEntryChanged>>'
    _units = ('', 'daily', 'weekly', 'monthly', 'yearly')
    horizontalSpace = (3, -1)
    verticalSpace = (-1, 3)

    def __init__(self, parent, recurrence, settings=None, *args, **kwargs):
        """Construit les sous-panneaux dans l'ordre de navigation."""
        super().__init__(parent, *args, **kwargs)
        self.settings = self._settings = settings
        self._subPanels = []
        frequency = self._panel()
        self._period = ttk.Combobox(frequency, values=[_('None'), _('Daily'), _('Weekly'), _('Monthly'), _('Yearly')], state='readonly', width=12)
        self._period.pack(side='left')
        self._period.bind('<<ComboboxSelected>>', self.onRecurrencePeriodEdited, add='+')
        ttk.Label(frequency, text=_(', every')).pack(side='left')
        self._amount = tk.StringVar(master=self, value='1')
        self._frequency = ttk.Spinbox(frequency, from_=1, to=9999, textvariable=self._amount, width=6, command=self.onRecurrenceEdited)
        self._frequency.pack(side='left')
        self._recurrenceStaticText = ttk.Label(frequency)
        self._recurrenceStaticText.pack(side='left', padx=4)
        self._same = tk.BooleanVar(master=self)
        self._same_cb = ttk.Checkbutton(frequency, text=_('keeping dates on the same weekday'), variable=self._same, command=self.onRecurrenceEdited)
        self._same_cb.pack(side='left')
        self._weekdayPanel = self._panel()
        ttk.Label(self._weekdayPanel, text=_('On days:')).pack(side='left')
        self._days = [tk.BooleanVar(master=self) for _ in range(7)]
        self._day_controls = []
        for var, label in zip(self._days, (_('Mon'), _('Tue'), _('Wed'), _('Thu'), _('Fri'), _('Sat'), _('Sun'))):
            control = ttk.Checkbutton(self._weekdayPanel, text=label, variable=var, command=self.onRecurrenceEdited)
            control.pack(side='left')
            self._day_controls.append(control)
        schedule = self._panel()
        ttk.Label(schedule, text=_('Schedule each next recurrence based on')).pack(side='left')
        self._schedule = ttk.Combobox(schedule, values=[_('previous planned start and/or due date'), _('last completion date')], state='readonly', width=36)
        self._schedule.pack(side='left', fill='x', expand=True)
        self._schedule.bind('<<ComboboxSelected>>', self.onRecurrenceEdited, add='+')
        maximum = self._panel()
        self._limited = tk.BooleanVar(master=self)
        self._limit_cb = ttk.Checkbutton(maximum, text=_('Stop after'), variable=self._limited, command=self.onMaxRecurrenceChecked)
        self._limit_cb.pack(side='left')
        self._maximum = tk.StringVar(master=self, value='1')
        self._max_spin = ttk.Spinbox(maximum, from_=1, to=999999, textvariable=self._maximum, width=8, command=self.onRecurrenceEdited)
        self._max_spin.pack(side='left')
        ttk.Label(maximum, text=_('recurrences')).pack(side='left')
        stop = self._panel()
        self._has_stop = tk.BooleanVar(master=self)
        self._stop_cb = ttk.Checkbutton(stop, text=_('Stop after date'), variable=self._has_stop, command=self.onRecurrenceStopDateTimeChecked)
        self._stop_cb.pack(side='left')
        self._stop = DateTimeEntry(stop, settings, initialDateTime=self._default_stop(), noneAllowed=False, showSeconds=True)
        self._stop.pack(side='left', fill='x', expand=True)
        self._stop.bind(self._stop.ValueChangedEventType, self.onRecurrenceEdited, add='+')
        for control in (self._frequency, self._max_spin):
            for seq in ('<Return>', '<FocusOut>'):
                control.bind(seq, self.onRecurrenceEdited, add='+')
        # Alias des noms internes historiques pour les intégrations existantes.
        self._recurrencePeriodEntry = self._period
        self._recurrenceFrequencyEntry = self._frequency
        self._recurrenceSameWeekdayCheckBox = self._same_cb
        self._scheduleChoice = self._schedule
        self._maxRecurrenceCheckBox = self._limit_cb
        self._maxRecurrenceCountEntry = self._max_spin
        self._stopDateTimeCheckBox = self._stop_cb
        self._recurrenceStopDateTimeEntry = self._stop
        self._weekdayCheckBoxes = self._day_controls
        self._controls.append((self._period, 'readonly'))
        self.SetValue(recurrence)

    def _panel(self):
        """Crée un sous-panneau et l'enregistre pour le layout externe."""
        panel = ttk.Frame(self)
        panel.pack(fill='x', pady=2)
        self._subPanels.append(panel)
        return panel

    @staticmethod
    def _default_stop():
        """Propose le dernier jour du mois, comme l'éditeur historique."""
        return date.DateTime.fromDateTime(datetime.datetime.combine(date.LastDayOfCurrentMonth(), datetime.time()))

    def getSubPanels(self):
        """Retourne les cinq sous-panneaux réellement construits."""
        return list(self._subPanels)

    def SetValue(self, recurrence):
        """Recharge toutes les propriétés, y compris les jours et le compteur."""
        if recurrence is None:
            recurrence = date.Recurrence()
        index = self._units.index(recurrence.unit)
        self._recurrence = recurrence
        self._period.current(index)
        self._amount.set(str(recurrence.amount))
        self._same.set(recurrence.sameWeekday)
        self._schedule.current(int(bool(recurrence.recurBasedOnCompletion)))
        self._limited.set(recurrence.max > 0)
        self._maximum.set(str(recurrence.max or 1))
        self._has_stop.set(recurrence.stop_datetime != date.DateTime())
        self._stop.SetValue(recurrence.stop_datetime if self._has_stop.get() else self._default_stop())
        for i, var in enumerate(self._days):
            var.set(i in recurrence.weekdays)
        self.update_ui()
        self._remember()

    @staticmethod
    def _positive(control, variable):
        """Valide un entier strictement positif et signale l'erreur sur place."""
        try:
            value = int(variable.get())
            if value < 1:
                raise ValueError(_('Invalid recurrence'))
        except ValueError:
            control.state(['invalid'])
            raise
        control.state(['!invalid'])
        return value

    def GetValue(self):
        """Construit un objet Recurrence avec les options pertinentes."""
        index = self._period.current()
        if not 0 <= index < len(self._units):
            raise ValueError(_('Invalid recurrence'))
        unit = self._units[index]
        if not unit:
            # Ne pas perdre un compteur historique lors d'une simple lecture.
            return date.Recurrence(count=self._recurrence.count)
        amount = self._positive(self._frequency, self._amount)
        maximum = self._positive(self._max_spin, self._maximum) if self._limited.get() else 0
        return date.Recurrence(unit=unit, amount=amount,
                               sameWeekday=unit in ('monthly', 'yearly') and self._same.get(),
                               maximum=maximum, count=self._recurrence.count,
                               stop_datetime=self._stop.GetValue() if self._has_stop.get() else None,
                               recurBasedOnCompletion=self._schedule.current() == 1,
                               weekdays=[i for i, var in enumerate(self._days) if var.get()] if unit == 'weekly' else [])

    def _update_state(self):
        """Met à jour les dépendances entre les options de récurrence."""
        self.update_ui()

    def update_ui(self):
        """Applique les états des champs et le libellé de fréquence."""
        index = self._period.current()
        enabled = self._enabled and not self._readonly
        active = enabled and index > 0
        self._period.configure(state='readonly' if enabled else 'disabled')
        for control in (self._frequency, self._limit_cb, self._stop_cb):
            control.configure(state='normal' if active else 'disabled')
        self._schedule.configure(state='readonly' if active else 'disabled')
        self._same_cb.configure(state='normal' if active and index in (3, 4) else 'disabled')
        self._max_spin.configure(state='normal' if active and self._limited.get() else 'disabled')
        self._stop.Enable(active and self._has_stop.get())
        for control in self._day_controls:
            control.configure(state='normal' if active and index == 2 else 'disabled')
        labels = (_('period,'), _('day(s),'), _('week(s),'), _('month(s),'), _('year(s),'))
        self._recurrenceStaticText.configure(text=labels[index] if 0 <= index < len(labels) else '')

    def updateRecurrenceLabel(self):
        """Actualise le libellé et les options disponibles."""
        self.update_ui()

    def onRecurrencePeriodEdited(self, event=None):
        """Traite un changement de fréquence."""
        self.update_ui()
        self._commit()

    def onMaxRecurrenceChecked(self, event=None):
        """Active ou désactive le nombre maximum de récurrences."""
        self.update_ui()
        self._commit()

    def onRecurrenceStopDateTimeChecked(self, event=None):
        """Active ou désactive la date de fin de récurrence."""
        self.update_ui()
        self._commit()

    _updateMaxRecurrence = onMaxRecurrenceChecked
    _updateStopDateTime = onRecurrenceStopDateTimeChecked

    def onRecurrenceEdited(self, event=None):
        """Émet une notification seulement pour une règle valide et modifiée."""
        self._commit()


# Noms historiques : les widgets émettent ces événements virtuels Tkinter.
EVT_DATETIMEENTRY = DateTimeEntry.ValueChangedEventType
EVT_TIMEDELTAENTRY = TimeDeltaEntry.ValueChangedEventType
EVT_AMOUNTENTRY = AmountEntry.ValueChangedEventType
EVT_PERCENTAGEENTRY = PercentageEntry.ValueChangedEventType
EVT_FONTENTRY = FontEntry.ValueChangedEventType
EVT_COLORENTRY = ColorEntry.ValueChangedEventType
EVT_ICONENTRY = IconEntry.ValueChangedEventType
EVT_CHOICEENTRY = ChoiceEntry.ValueChangedEventType
EVT_TASKENTRY = TaskEntry.ValueChangedEventType
EVT_RECURRENCEENTRY = RecurrenceEntry.ValueChangedEventType
