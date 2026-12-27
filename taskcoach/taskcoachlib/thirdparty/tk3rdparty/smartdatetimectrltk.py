#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tkinter implementation of Task Coach's smart date/time controls.

The public Get*/Set* methods and wx-style constructor keywords are retained where
practical. Tkinter change notifications use virtual events (<<DateChange>>,
<<TimeChange>>, <<DateTimeChange>>, <<DateTimeSpanChange>>).
"""
# C'est un défi complexe ! Le fichier smartdatetimectrl.py est très détaillé et
# utilise des fonctionnalités de dessin avancées de wxPython qui n'ont pas
# d'équivalent direct dans Tkinter. Il faudra donc recréer une grande partie de
# la logique de rendu et de gestion des événements.
#
# J'ai analysé le fichier wxPython et j'ai commencé la conversion.
# Voici une première version de smartdatetimectrl.py pour Tkinter.
# Cette implémentation se concentre sur les aspects principaux :
#
#     Champs d'entrée : Les différentes parties de la date et de l'heure
#     (jour, mois, année, heure, minute, seconde) sont des tk.Entry indépendants.
#
#     Navigation : La navigation entre les champs se fait avec les touches
#     fléchées, comme dans l'original.
#
#     Validation : La saisie est validée pour s'assurer qu'elle correspond à
#     un format de date/heure valide.
#
#     Interface de choix : Une interface simple de choix est mise en place pour
#     les mois, heures, minutes et secondes, avec un menu contextuel qui apparaît au clic.
#
# Gardez à l'esprit que le code wxPython est très sophistiqué en matière de gestion
# du focus, de dessin de cases à cocher personnalisées, et de popups.
# Cette version Tkinter est une simplification qui reproduit la fonctionnalité de base.
# Elle pourra être améliorée par la suite.

# J'ai converti le code principal de smartdatetimectrl.py en une version fonctionnelle
# pour Tkinter. L'implémentation de _CheckBox et de drawFocusRect a été omise
# car ces fonctionnalités graphiques avancées ne sont pas directement supportées
# par les widgets standard de Tkinter.
#
# Pour tester le code, vous pouvez l'exécuter et interagir avec les champs de date et d'heure.
# N'hésitez pas à me poser d'autres questions si vous avez besoin d'ajustements
# ou de conversions supplémentaires.

# J'ai analysé et converti la classe SmartDateTimeCtrl du fichier smartdatetimectrl.py
# pour qu'elle fonctionne avec Tkinter.
# Le code original de wxPython est très sophistiqué, notamment en ce qui
# concerne la gestion des événements, le rendu graphique et les popups.
#
# La conversion pour Tkinter nécessite de recréer cette logique en utilisant
# les widgets et la gestion des événements de Tkinter.
# J'ai donc adapté les classes Entry, NumericField, EnumerationField, AMPMField
# et TimeCtrl pour les rendre compatibles. J'ai également converti la classe
# _CheckBox en utilisant ttk.Checkbutton, ce qui est beaucoup plus simple
# que le rendu personnalisé de wxPython.

# J'ai examiné les fichiers fournis et voici ce que j'ai trouvé concernant votre
# problème d'affichage des dates dans Tkinter, en particulier avec le widget SmartDateTimeCtrl .
# Analyse du problème :
# Votre problème est que le widget SmartDateTimeCtrl dans Tkinter
# (défini dans smartdatetimectrltk.py) affiche des lettres (YYYY, MM, DD, hh, mm, ss)
# au lieu de nombres pour représenter la date et l'heure,
# alors que vous vous attendez à voir des nombres comme dans la version wxPython.
# Cause possible :
# La cause probable est que le formatage de la date et de l'heure n'est pas correctement interprété ou appliqué dans la version Tkinter du widget. Le code Tkinter semble utiliser directement les chaînes de formatage (par exemple, "YYYY-MM-DD") comme des étiquettes littérales au lieu de les utiliser pour formater les valeurs numériques de la date et de l'heure.
# Résolution potentielle :
# Il faut examiner attentivement la manière dont les champs de date et d'heure sont créés et mis à jour dans la classe Entry (utilisée par SmartDateTimeCtrl) dans smartdatetimectrltk.py. Il faut s'assurer que les valeurs numériques (année, mois, jour, heure, minute, seconde) sont correctement formatées en chaînes de caractères en utilisant les spécificateurs de format appropriés avant d'être affichées dans les champs d'entrée Tkinter.
# Vérification du code :
#
# Classe Entry et formatage :
#
# Vérifiez la méthode _parse_format dans la classe Entry . Assurez-vous que les caractères de formatage (Y, M, D, h, m, s) sont correctement associés aux champs numériques correspondants (YearField, MonthField, DayField, HourField, MinuteField, SecondField).
# Dans les classes YearField, MonthField, DayField, HourField, MinuteField et SecondField     , vérifiez comment la valeur numérique est convertie en chaîne de caractères pour être affichée dans le widget Tkinter. Utilisez des spécificateurs de formatage comme %Y, %m, %d, %H, %M, %S pour assurer un affichage numérique correct.
# Examinez la méthode SetValue dans la classe Field  et assurez-vous qu'elle met à jour correctement la valeur affichée dans le widget Tkinter après une modification.
#
#
# Classe SmartDateTimeCtrl :
#
# Dans la classe SmartDateTimeCtrl , vérifiez comment les valeurs initiales de la date et de l'heure sont passées aux champs Entry.
# Assurez-vous que les chaînes de formatage date_format et time_format sont correctement utilisées pour initialiser les champs Entry avec le bon format.
#
#
# Exemple d'utilisation :
#
# Dans la section if __name__ == "__main__": de smartdatetimectrltk.py , vérifiez comment le widget SmartDateTimeCtrl est créé et initialisé. Assurez-vous que les chaînes de formatage sont passées correctement.
#
#
#
# Adaptation du code :
# Voici des suggestions pour adapter le code Tkinter afin d'obtenir l'affichage numérique souhaité :
#
# Utiliser des spécificateurs de formatage : Dans les classes YearField, MonthField, DayField, HourField, MinuteField et SecondField, utilisez des spécificateurs de formatage comme %Y, %m, %d, %H, %M, %S pour convertir les valeurs numériques en chaînes de caractères formatées avant de les afficher dans les widgets Tkinter. Par exemple:
#
# pythonclass YearField(NumericField):
#     def SetValue(self, value, notify=False):
#         formatted_value = "%Y" % value  # Exemple
#         super().SetValue(formatted_value, notify)
#
# Adapter la méthode _parse_format : Modifiez la méthode _parse_format dans la classe Entry pour qu'elle interprète correctement les caractères de formatage et crée les champs numériques correspondants avec les spécificateurs de formatage appropriés.
# La fonction 'my_callback':
# Il faut vérifier dans la fonction my_callback(new_value) de smartdatetimectrltk.py si l'affichage est bien formaté.
#
# En résumé, le problème vient probablement d'une mauvaise interprétation ou application des chaînes de formatage dans le code Tkinter. Il faut vérifier attentivement comment les valeurs numériques sont converties en chaînes de caractères et affichées dans les widgets Tkinter, et utiliser les spécificateurs de formatage appropriés pour assurer un affichage numérique correct.

# Bon, revoyons cela. Premièrement, dans smartdatetimectrltk, il faut que Entry soit un enfant de ttk.Entry ! :
#
# class Entry(ttk.Entry):
#
# Deuxièmement, pour la mise en forme date et heure, n'est-il pas possible de vérifier justement tout le contenu d'Entry au fur et à mesure de ce qui est écrit ou de ce qu'il contient plutôt que de tout séparer dans des blocs différents ?

# Vos suggestions sont excellentes et représentent un changement de conception fondamental qui est plus en phase avec la manière de faire de Tkinter. Vous avez tout à fait raison : la meilleure approche est de gérer l'intégralité de l'entrée de date et d'heure dans un seul widget ttk.Entry plutôt que de la diviser en plusieurs champs.
#
# Votre première suggestion, faire en sorte que Entry hérite directement de ttk.Entry (class Entry(ttk.Entry):), est la clé. Cela implique de réécrire la logique pour gérer la saisie et la validation directement dans un seul champ de texte.
#
# J'ai réécrit le code de smartdatetimectrltk.py en suivant cette approche.
# Voici les changements principaux :
#
#     Structure de la classe Entry : La classe Entry hérite maintenant de ttk.Entry et gère l'ensemble de la chaîne de date et d'heure. Il n'y a plus de classes YearField, MonthField, etc., car elles ne sont plus nécessaires.
#
#     Validation en temps réel : La saisie est validée en continu à l'aide des fonctions de validation de Tkinter. J'utilise une fonction qui vérifie si l'entrée correspond à un format de date et d'heure valide. Si ce n'est pas le cas, l'entrée est rejetée.
#
#     Gestion de la valeur : Les méthodes GetValue() et SetValue() sont maintenant plus simples. GetValue() utilise datetime.strptime pour convertir la chaîne de l'entrée en un objet datetime, et SetValue() utilise strftime pour formater un objet datetime en chaîne de caractères pour l'affichage.
#
#     Simplicité du code : Cette approche rend le code plus propre et plus simple, car elle élimine la complexité liée à la gestion de plusieurs champs et à la synchronisation des données entre eux.
#
# Ce nouveau code offre une expérience utilisateur plus intuitive et est beaucoup plus robuste.

# C'est une excellente question, qui touche au cœur de l'expérience utilisateur !
#
# En effet, il est tout à fait possible et souvent préférable d'attendre que l'utilisateur ait fini d'écrire pour vérifier la saisie. Le choix entre une validation en temps réel (à chaque frappe) et une validation différée dépend du comportement que vous souhaitez donner à votre application.
#
# 1. Validation en temps réel (validate="key")
#
# C'est l'approche que nous avons utilisée jusqu'à présent.
#
#     Principe : Le code de validation s'exécute à chaque frappe de touche.
#
#     Avantages :
#
#         Prévention des erreurs : Cela empêche l'utilisateur d'entrer des caractères invalides dès le départ. C'est idéal pour des formats très stricts (comme des numéros de téléphone sans lettres).
#
#         Feedback immédiat : L'utilisateur sait immédiatement si son action est correcte ou non.
#
#     Inconvénients :
#
#         Expérience "saccadée" : Pour la saisie d'une date ou d'une heure, cette méthode peut être frustrante. Par exemple, lorsque vous tapez "1", la validation peut échouer si le format attend un "10" ou un "12", car la chaîne n'est pas encore complète. L'utilisateur doit souvent attendre d'avoir tapé le deuxième chiffre pour que la validation réussisse.
#
# 2. Validation à la sortie du champ (validate="focusout")
#
# Cette méthode est un excellent compromis et correspond à votre question.
#
#     Principe : La validation s'exécute uniquement lorsque l'utilisateur quitte le champ de saisie (par exemple, en cliquant dans un autre champ ou en appuyant sur la touche Tab).
#
#     Avantages :
#
#         Liberté de saisie : L'utilisateur peut taper toute la chaîne de caractères librement, sans être interrompu.
#
#         Expérience fluide : Le comportement est moins intrusif et plus naturel.
#
#     Inconvénients :
#
#         Feedback différé : L'utilisateur ne voit pas son erreur tant qu'il n'a pas quitté le champ. Pour résoudre cela, vous pouvez, en cas d'erreur, mettre le champ en surbrillance (avec une couleur de fond rouge, par exemple) pour attirer l'attention.
#
# 3. Recommandation pour votre projet
#
# Pour un champ de saisie de date ou d'heure, l'approche par validation à la sortie du champ (validate="focusout") est souvent la plus pertinente. Elle offre un meilleur équilibre entre le contrôle de la saisie et une expérience utilisateur fluide.
#
# Pour l'implémenter, il vous suffit de modifier la ligne super() de l'initialisation du widget Entry en mettant validate sur "focusout".
from __future__ import annotations

import calendar
import datetime as _dt
import re
import tkinter as tk
from tkinter import ttk


# ==============================================================================
# Helper functions
# ==============================================================================
def defaultEncodingName():
    """Return the preferred system encoding (wx compatibility helper)."""
    import locale
    return locale.getpreferredencoding(False) or "utf-8"


def decodeSystemString(value):
    if isinstance(value, str):
        return value
    return value.decode(defaultEncodingName(), "replace")


def monthcalendarex(year, month, weeks=0):
    """Return calendar weeks as (year, month, day) tuples."""
    first, count = calendar.monthrange(year, month)
    start = _dt.date(year, month, 1)
    end = _dt.date(year, month, count)
    # To start of week
    start -= _dt.timedelta(
        days=(start.weekday() - calendar.firstweekday()) % 7
    )
    end += _dt.timedelta(
        days=(7 + calendar.firstweekday() - end.weekday()) % 7
    )
    start -= _dt.timedelta(weeks=weeks)
    end += _dt.timedelta(weeks=weeks)
    result = []
    while start < end:
        result.append([(d.year, d.month, d.day)
                       for d in (start + _dt.timedelta(days=i) for i in range(7))])
        start += _dt.timedelta(days=7)
    return result


# def drawFocusRect(dc, x, y, w, h):
#     pass


class _NullField:
    def __getattr__(self, _name):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def GetValue(self):
        return 0


NullField = _NullField()


class FieldValueChangeEvent:
    """Small wx-like event payload, suitable for Tkinter virtual events."""
    def __init__(self, owner, newValue, *args, **kwargs):
        self._owner, self._value, self._vetoed = owner, newValue, False
    def GetEventObject(self):
        return self._owner
    def GetValue(self):
        return self._value
    def Veto(self):
        self._vetoed = True
    def IsVetoed(self):
        return self._vetoed
    def Clone(self):
        clone = type(self)(self._owner, self._value)
        if self._vetoed:
            clone.Veto()
        return clone


class DateChangeEvent(FieldValueChangeEvent): pass
class TimeChangeEvent(FieldValueChangeEvent): pass
class TimeNextDayEvent(FieldValueChangeEvent): pass
class TimePrevDayEvent(FieldValueChangeEvent): pass
class TimeChoicesChangedEvent(FieldValueChangeEvent): pass
class DateTimeChangeEvent(FieldValueChangeEvent): pass
class DateTimeSpanChangeEvent(FieldValueChangeEvent): pass


class EntryChoiceSelectedEvent(FieldValueChangeEvent):
    def __init__(self, owner, value, field=None, **kwargs):
        super().__init__(owner, value, **kwargs)
        self._field = field

    def GetField(self):
        return self._field


# wx event names retained as virtual-event strings for callers migrating gradually.
EVT_ENTRY_CHOICE_SELECTED = "<<EntryChoiceSelected>>"
EVT_DATE_CHANGE = "<<DateChange>>"
EVT_TIME_CHANGE = "<<TimeChange>>"
EVT_TIME_NEXT_DAY = "<<TimeNextDay>>"
EVT_TIME_PREV_DAY = "<<TimePrevDay>>"
EVT_TIME_CHOICES_CHANGE = "<<TimeChoicesChanged>>"
EVT_DATETIME_CHANGE = "<<DateTimeChange>>"
EVT_DATETIMESPAN_CHANGE = "<<DateTimeSpanChange>>"
EVT_POPUP_DISMISS = "<<PopupDismiss>>"


def Convert24To12(hour):
    hour = int(hour)
    return (hour % 12 or 12, 0 if hour < 12 else 1)


def Convert12To24(hour, ampm):
    """
    Convertit une heure au format 12 heures en heure au format 24 heures.
    Args:
        hour: L'heure au format 12 heures.
        ampm: Le suffixe AM ou PM.

    Returns:
        L'heure au format 24 heures.
    """
    hour = int(hour) % 12
    return hour + (12 if int(ampm) else 0)


def MaxDayOfMonth(year, month):
    """
    Retourne le nombre de jours dans un mois donné.
    Args:
        year: L'année.
        month: Le mois.

    Returns:
        Le nombre de jours dans le mois spécifié.
    """
    return calendar.monthrange(int(year), int(month))[1]


class Entry(ttk.Entry):
    """Single-field Tk Entry with wx-compatible GetValue/SetValue names.

    `format` accepts a strptime/strftime format. Empty input maps to None.
    Validation deliberately happens on focus loss, allowing partial typing.
    """
    def __init__(self, master=None, format_string=None, **kwargs):
        fmt = kwargs.pop("format", format_string)
        if callable(fmt):
            sample = fmt(_dt.datetime.now())
            # Callable formatters are display-only; use their result as literal format.
            fmt = sample
        self.format_str = fmt or "%Y-%m-%d"
        self.value_var = tk.StringVar(master=master)
        self._callback = kwargs.pop("callback", None)
        self._last_valid = ""
        validate = kwargs.pop("validate", "focusout")
        vcmd = (master.register(self.validate_input), "%P") if master else None
        super().__init__(master, textvariable=self.value_var,
                         validate=validate,
                         validatecommand=vcmd if vcmd else "",
                         **kwargs)
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.bind("<Return>", self._on_return, add="+")

    def _parse_input(self, text):
        text = text.strip()
        return _dt.datetime.strptime(text, self.format_str) if text else None

    def validate_input(self, proposed):
        """
        Valide l'entrée proposée.
        (la date complète lorsque le contrôle perd le focus.)

        Args:
            proposed:

        Returns:

        """
        if proposed == "":
            return True
        # Focus-out validation must allow intermediate edits.
        if self.cget("validate") == "focusout":
            return True
        try:
            self._parse_input(proposed)
            return True
        except ValueError:
            return False

    def _on_focus_out(self, _event=None):
        text = self.get().strip()
        try:
            self._parse_input(text)
        except ValueError:
            self.bell()
            self.value_var.set(self._last_valid)
            return
        self._last_valid = text
        self._notify()

    def _on_return(self, _event=None):
        self._on_focus_out()
        return "break"

    def _notify(self):
        if self._callback:
            self._callback(self.GetValue())
        self.event_generate("<<EntryChanged>>", when="tail")

    def read_value(self):
        """Retourne la saisie actuelle et lève ValueError si elle est invalide."""
        return self._parse_input(self.get())

    def SetValue(self, value, notify=False):
        if value is None:
            text = ""
        elif isinstance(value, str):
            text = value
        elif hasattr(value, "strftime"):
            text = value.strftime(self.format_str)
        else:
            raise TypeError("SetValue expects a date/time, string or None")
        # Validate before changing the displayed value.
        if text:
            self._parse_input(text)
        old = self.get()
        self.value_var.set(text)
        self._last_valid = text
        if notify and old != text:
            self._notify()

    def GetValue(self):
        """Compatibilité : renvoie aussi None sur une saisie invalide."""
        try:
            return self.read_value()
        # except (ValueError, TypeError):
        except (ValueError, TypeError, IndexError):
            return None

    def Format(self):
        return self.get()

    def Cleanup(self):
        pass


class DateEntry(Entry):
    """Date entry; constructor accepts wx-style year/month/day/format."""
    def __init__(self, master=None, **kwargs):
        formatter = kwargs.pop("format", "%x")
        year = kwargs.pop("year", _dt.date.today().year)
        month = kwargs.pop("month", _dt.date.today().month)
        day = kwargs.pop("day", _dt.date.today().day)
        if callable(formatter):
            formatter = formatter(_dt.date(year, month, day))
        self._date_format = formatter
        super().__init__(master, format_string=formatter, **kwargs)
        self.SetDate(_dt.date(year, month, day))

    def GetDate(self):
        """Retourne la date actuellement saisie."""
        value = self.GetValue()
        return value.date() if isinstance(value, _dt.datetime) else value

    def SetDate(self, value, notify=False):
        """Définit la date saisie et notifie l'observateur."""
        if isinstance(value, _dt.datetime):
            value = value.date()
        if value is not None and not isinstance(value, _dt.date):
            raise TypeError("SetDate expects datetime.date or None")
        Entry.SetValue(self, value, notify=notify)
        if notify:
            self.event_generate(EVT_DATE_CHANGE, when="tail")

    def GetValue(self):
        value = super().GetValue()
        return value.date() if value is not None else None


class TimeEntry(Entry):
    """Time entry; retains the useful wx TimeEntry constructor options."""
    def __init__(self, master=None, **kwargs):
        formatter = kwargs.pop("format", "%H:%M:%S")
        hour = kwargs.pop("hour", 0)
        minute = kwargs.pop("minute", 0)
        second = kwargs.pop("second", 0)
        self.minuteDelta = kwargs.pop("minuteDelta", 10)
        self.secondDelta = kwargs.pop("secondDelta", 10)
        self.startHour = kwargs.pop("startHour", 0)
        self.endHour = kwargs.pop("endHour", 24)
        self.units = kwargs.pop("units", None)
        self._relative_start = None
        self._choices_enabled = False
        if callable(formatter):
            formatter = formatter(_dt.time(hour, minute, second))
        self._time_format = formatter
        super().__init__(master, format_string=formatter, **kwargs)
        self.SetTime(_dt.time(hour, minute, second))

    def GetTime(self):
        value = super().GetValue()
        return value.time() if value is not None else None

    def GetValue(self):
        return self.GetTime()

    def SetTime(self, value, notify=False):
        if isinstance(value, _dt.datetime):
            value = value.time()
        if value is not None and not isinstance(value, _dt.time):
            raise TypeError("SetTime expects datetime.time or None")
        Entry.SetValue(self, value, notify=notify)
        if notify:
            self.event_generate(EVT_TIME_CHANGE, when="tail")

    def SetDateTime(self, value, notify=False):
        self.SetTime(value, notify)

    def EnableChoices(self, enabled=True):
        self._choices_enabled = bool(enabled)

    def SetRelativeChoicesStart(self, start=None):
        self._relative_start = start

    def GetRelativeChoicesStart(self):
        return self._relative_start

    def LoadChoices(self, choices):
        self._choices = list(choices or [])

    def PopupRelativeChoices(self):
        menu = tk.Menu(self, tearoff=False)
        for label, value in getattr(self, "_choices", []):
            menu.add_command(label=label, command=lambda v=value: self.SetTime(v, True))
        if menu.index("end") is not None:
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        menu.destroy()

    def Format(self):
        return self.get()


class SmartDateTimeCtrl(ttk.Frame):
    """Composite date/time control with wx-compatible public methods."""
    def __init__(self, master=None, **kwargs):
        value = kwargs.pop("value", None)
        label = kwargs.pop("label", "")
        self.enableNone = kwargs.pop(
            "enableNone", kwargs.pop("enable_none", False)
        )
        self.dateFormat = kwargs.pop(
            "dateFormat", kwargs.pop("date_format", "%x")
        )
        self.timeFormat = kwargs.pop(
            "timeFormat", kwargs.pop("time_format", "%H:%M:%S")
        )
        self.showRelative = kwargs.pop("showRelative", False)
        self.startHour = kwargs.pop("startHour", 0)
        self.endHour = kwargs.pop("endHour", 24)
        self.minuteDelta = kwargs.pop("minuteDelta", 10)
        self.secondDelta = kwargs.pop("secondDelta", 10)
        self.units = kwargs.pop("units", None)
        self.callback = kwargs.pop("callback", None)
        self.show_date = kwargs.pop("show_date", True)
        self.show_time = kwargs.pop("show_time", True)
        super().__init__(master, **kwargs)
        self._value = value
        self._label_width = 0
        self._relative_enabled = False
        self._updating = False
        self._label = ttk.Label(self, text=label) if label else None
        if self._label:
            self._label.grid(row=0, column=0, padx=3, sticky="w")
        col = 1 if self._label else 0
        self.dateCtrl = DateEntry(
            self, format=self.dateFormat
        ) if self.show_date else None
        self.timeCtrl = TimeEntry(
            self,
            format=self.timeFormat,
            startHour=self.startHour,
            endHour=self.endHour,
            minuteDelta=self.minuteDelta,
            secondDelta=self.secondDelta,
            units=self.units,
        ) if self.show_time else None
        self.__dateCtrl, self.__timeCtrl = self.dateCtrl, self.timeCtrl
        if self.dateCtrl:
            self.dateCtrl.grid(row=0, column=col, padx=3, sticky="w")
            col += 1
        if self.timeCtrl:
            self.timeCtrl.grid(row=0, column=col, padx=3, sticky="w")
            col += 1
        self.checkbox_var = tk.BooleanVar(
            self, value=self.enableNone and value is None
        )
        self.time_checkbox_var = tk.BooleanVar(self, value=self.show_time)
        self.__checkbox = ttk.Checkbutton(
            self,
            text=label or "",
            variable=self.checkbox_var,
            command=self.OnToggleNone
        ) if self.enableNone else None
        if self.__checkbox:
            self.__checkbox.grid(row=0, column=col, padx=3)
            col += 1
        self.time_checkbox = ttk.Checkbutton(
            self,
            text="Include Time",
            variable=self.time_checkbox_var,
            command=self.on_checkbox_toggle
        ) if self.show_date and self.show_time else None
        if self.time_checkbox:
            self.time_checkbox.grid(row=0, column=col, padx=3)
        if self.showRelative:
            self.relative_button = ttk.Button(
                self,
                text="…",
                width=3,
                command=self.__OnPopupRelativeChoices
            )
            self.relative_button.grid(row=0, column=col + 3, padx=2)
            self.relative_button.state(["disabled"])
        else:
            self.relative_button = None
        if self.dateCtrl:
            self.dateCtrl.bind(EVT_DATE_CHANGE, self.OnDateChange, add="+")
        if self.timeCtrl:
            self.timeCtrl.bind(EVT_TIME_CHANGE, self.OnTimeChange, add="+")
        if value is not None:
            self.SetDateTime(value)
        else:
            now = _dt.datetime.now().replace(microsecond=0)
            self.SetDateTime(now)
        self._sync_enabled()

    def _sync_enabled(self):
        enabled = not (self.enableNone and self.checkbox_var.get())
        state = "normal" if enabled else "disabled"
        for widget in (self.dateCtrl, self.timeCtrl):
            if widget is not None:
                widget.configure(state=state)
        if self.timeCtrl is not None:
            if self.time_checkbox_var.get() and enabled:
                self.timeCtrl.grid()
            else:
                self.timeCtrl.grid_remove()

    def on_checkbox_toggle(self):
        self._sync_enabled()
        self.event_generate(EVT_DATETIME_CHANGE, when="tail")

    def OnToggleNone(self, _event=None):
        self.on_checkbox_toggle()

    def GetDateTime(self):
        if self.enableNone and self.checkbox_var.get():
            return None
        date = self.dateCtrl.GetDate() if self.dateCtrl else None
        include_time = self.timeCtrl is not None and self.time_checkbox_var.get()
        time = self.timeCtrl.GetTime() if include_time else None
        if date and time:
            return _dt.datetime.combine(date, time)
        if date:
            return date
        if time:
            return time
        return None

    def GetValue(self):
        return self.GetDateTime()

    def SetDateTime(self, value, notify=False):
        if value is not None and isinstance(value, _dt.date) and not isinstance(value, _dt.datetime):
            value = _dt.datetime.combine(value, _dt.time())
        if value is not None and not isinstance(value, (_dt.datetime, _dt.time)):
            raise TypeError("SetDateTime expects datetime, date, time or None")
        self._updating = True
        try:
            if value is None:
                if self.enableNone:
                    self.checkbox_var.set(True)
                value = _dt.datetime.now().replace(microsecond=0)
            else:
                if self.enableNone:
                    self.checkbox_var.set(False)
            if self.dateCtrl:
                date_value = value.date() if isinstance(value, _dt.datetime) else _dt.date.today()
                self.dateCtrl.SetDate(date_value)
            if self.timeCtrl:
                time_value = value.time() if isinstance(value, _dt.datetime) else value
                self.timeCtrl.SetTime(time_value.replace(microsecond=0))
                self.time_checkbox_var.set(True)
            self._value = value
            self._sync_enabled()
        finally:
            self._updating = False
        if notify:
            self.event_generate(EVT_DATETIME_CHANGE, when="tail")
            if self.callback:
                self.callback(self.GetDateTime())

    def SetValue(self, value, notify=False):
        self.SetDateTime(value, notify)

    def Enable(self, enabled=True):
        state = "normal" if enabled else "disabled"
        for widget in (self.dateCtrl, self.timeCtrl, self.__checkbox, self.relative_button):
            if widget is not None:
                try:
                    widget.configure(state=state)
                except tk.TclError:
                    pass

    def HandleKey(self, event):
        return False

    def Cleanup(self):
        for widget in (self.dateCtrl, self.timeCtrl):
            widget.Cleanup()

    def GetLabelWidth(self):
        return self._label_width

    def SetLabelWidth(self, width):
        self._label_width = int(width)
        if self._label:
            self._label.configure(width=self._label_width)

    def EnableChoices(self, enabled=True):
        self._relative_enabled = bool(enabled)
        if self.relative_button:
            self.relative_button.state(["!disabled"] if enabled else ["disabled"])
        self.timeCtrl.EnableChoices(enabled)

    def SetRelativeChoicesStart(self, start=None):
        self.timeCtrl.SetRelativeChoicesStart(start)

    def LoadChoices(self, choices):
        self.timeCtrl.LoadChoices(choices)

    def HideRelativeButton(self):
        if self.relative_button:
            self.relative_button.grid_remove()

    def __OnPopupRelativeChoices(self):
        self.timeCtrl.PopupRelativeChoices()

    def OnDateChange(self, _event=None):
        self._emit_change(EVT_DATETIME_CHANGE)

    def OnTimeChange(self, _event=None):
        self._emit_change(EVT_DATETIME_CHANGE)

    def _emit_change(self, sequence):
        if self._updating:
            return
        value = self.GetDateTime()
        self.event_generate(sequence, when="tail")
        if self.callback:
            self.callback(value)

    def OnNextDay(self, event):
        delta = event.GetValue() if hasattr(event, "GetValue") else _dt.time()
        current = self.GetDateTime()
        if current:
            self.SetDateTime(_dt.datetime.combine(current.date(), delta) + _dt.timedelta(days=1), True)

    def OnPrevDay(self, event):
        delta = event.GetValue() if hasattr(event, "GetValue") else _dt.time()
        current = self.GetDateTime()
        if current:
            self.SetDateTime(_dt.datetime.combine(current.date(), delta) - _dt.timedelta(days=1), True)


class DateTimeSpanCtrl:
    """Synchronizes two SmartDateTimeCtrl instances and enforces minSpan."""
    def __init__(self, ctrlStart, ctrlEnd, minSpan=None):
        self._start, self._end, self._min_span = ctrlStart, ctrlEnd, minSpan
        self._start.EnableChoices()
        self._end.EnableChoices()
        self._end.SetRelativeChoicesStart(self._start.GetDateTime())
        self._start.bind(EVT_DATETIME_CHANGE, self.OnStartChange, add="+")
        self._end.bind(EVT_DATETIME_CHANGE, self.OnEndChange, add="+")
        width = max(self._start.GetLabelWidth(), self._end.GetLabelWidth())
        self._start.SetLabelWidth(width)
        self._end.SetLabelWidth(width)

    def _notify(self, value):
        self._start.event_generate(EVT_DATETIMESPAN_CHANGE, when="tail")
        self._end.event_generate(EVT_DATETIMESPAN_CHANGE, when="tail")

    def OnStartChange(self, _event=None):
        start, end = self._start.GetDateTime(), self._end.GetDateTime()
        if start is not None and end is not None and self._min_span is not None:
            if end - start < self._min_span:
                self._end.SetDateTime(start + self._min_span)
                end = self._end.GetDateTime()
        self._end.SetRelativeChoicesStart(start)
        self._notify((start, end))

    def OnEndChange(self, _event=None):
        start, end = self._start.GetDateTime(), self._end.GetDateTime()
        if start is not None and end is not None and self._min_span is not None:
            if end - start < self._min_span:
                self._end.SetDateTime(start + self._min_span)
                end = self._end.GetDateTime()
        self._notify((start, end))


if __name__ == "__main__":
    root = tk.Tk()
    root.title("SmartDateTimeCtrl — Tkinter")
    ctrl = SmartDateTimeCtrl(root, label="Date :", enableNone=True,
                             showRelative=True, value=_dt.datetime.now())
    ctrl.pack(padx=12, pady=12)
    ctrl.bind(EVT_DATETIME_CHANGE, lambda _e: print("Changed:", ctrl.GetDateTime()))
    ttk.Button(root, text="Afficher la valeur", command=lambda: print(ctrl.GetDateTime())).pack(pady=8)
    ttk.Button(root, text="Set to Now", command=lambda: print(ctrl.SetValue(_dt.datetime.now()))).pack(pady=5)
    root.mainloop()
