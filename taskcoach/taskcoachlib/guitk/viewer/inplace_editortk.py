# guitk/viewer/inplace_editor.py

# Ce fichier définit les éditeurs "en place" utilisés dans les viewers.
# La conversion impliquera de remplacer les classes de base
# (hypertreelist.EditTextCtrl, widgets.SpinCtrl, etc.)
# par leurs équivalents Tkinter et d'adapter la gestion des événements.

# Explications des changements :
#
# Importations : Remplacement des importations wx par tkinter et tkinter.ttk.
# KillFocusAcceptsEditsMixin :
#
# TODO : a implémenter dans taskcoach !
# GetChildren remplacé par winfo_children.
# wx.Window.FindFocus() remplacé par self.focus_get().
# Ajout de méthodes abstraites cancel_changes, accept_changes et finish pour forcer les sous-classes à implémenter ces comportements.
#
#
# SubjectCtrl et DescriptionCtrl :
#
# Remplacement de hypertreelist.EditTextCtrl par ttk.Entry (pour SubjectCtrl) et tk.Text (pour DescriptionCtrl).
# Gestion de l'événement wx.EVT_KILL_FOCUS remplacé par <FocusOut>.
# Implémentation des méthodes abstraites cancel_changes, accept_changes et finish.
#
#
# EscapeKeyMixin :
#
# wx.WXK_ESCAPE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER remplacés par leurs équivalents Tkinter ("Escape", "Return", "Enter").
# event.ShiftDown() remplacé par (event.state & 0x0004).
# event.Skip() est commenté.  Dans Tkinter, event.Skip() n'a pas d'équivalent direct. Si tu as besoin d'empêcher le traitement par d'autres gestionnaires, tu peux retourner "break" depuis ton gestionnaire d'événement.
#
#
# _SpinCtrl :
#
# Remplacement de hypertreelist.EditCtrl et widgets.SpinCtrl par ttk.Spinbox.
# Ajout d'une validation pour s'assurer que la valeur entrée est un nombre.
# Initialisation de la valeur avec self.set(str(value)).
# Implémentation des méthodes abstraites cancel_changes, accept_changes et finish.
#
#
# Panel :
#
# Remplacement de wx.Panel par ttk.Frame.
# Remplacement de wx.BoxSizer par pack.
#
#
# BudgetCtrl, AmountCtrl et DateTimeCtrl :
#
# Remplacement de hypertreelist.EditCtrl et Panel par ttk.Frame.
# Il faudra adapter les classes widgets.masked.TimeDeltaCtrl, widgets.masked.AmountCtrl et widgets.DateTimeCtrl pour Tkinter.
#
#
#
# Points Importants :
#
# Adaptation de widgets.masked : Les classes widgets.masked.TimeDeltaCtrl et widgets.masked.AmountCtrl utilisent probablement des fonctionnalités spécifiques à wxPython. Il faudra les adapter pour Tkinter, ou les remplacer par des solutions alternatives.
# Gestion des Événements : La gestion des événements a été adaptée pour Tkinter, mais il faudra vérifier que tout fonctionne correctement.
# Implémentation des Méthodes cancel_changes, accept_changes et finish : Ces méthodes sont vides pour l'instant. Il faudra les implémenter dans chaque sous-classe pour effectuer les actions appropriées (ex: sauvegarder la valeur, annuler l'édition).
#
# Prochaines Étapes :
#
# Adapte les classes widgets.masked : Adapte les classes widgets.masked.TimeDeltaCtrl et widgets.masked.AmountCtrl pour Tkinter.
# Implémente les Méthodes cancel_changes, accept_changes et finish : Implémente ces méthodes dans chaque sous-classe.
# Teste le Code : Adapte les exemples d'utilisation pour tester le code.
# Continue la Conversion : Adapte les autres fichiers en suivant les mêmes principes.
import logging
import re
import tkinter as tk
import tkinter.ttk as ttk
# from taskcoachlib.thirdparty.agw import hypertreelist # pas besoin car non utilisé directement
# from wx.lib.agw import hypertreelist # pas besoin car non utilisé directement
# from taskcoachlib import widgetstk as widgets  # il faudra adapter widgets.SpinCtrl et widgets.masked
from taskcoachlib.widgetstk import datectrltk, maskedtk
from taskcoachlib.domain import date
# from taskcoachlib.i18n import _ # Pas utilisé directement, peut être utile dans les classes adaptées

log = logging.getLogger(__name__)


class KillFocusAcceptsEditsMixin:
    """
    Mixin class to let in place editors accept changes whenever the user clicks
    outside the edit control instead of cancelling the changes.
    """
    def stop_editing(self):
        try:
            if self.__has_focus():
                # User hit Escape
                self.cancel_changes() # Equivalent de StopEditing
            else:
                # User clicked outside edit window
                self.accept_changes() # Equivalent de AcceptChanges
            self.finish() # Equivalent de Finish
        except RuntimeError:
            pass


class SubjectCtrl(ttk.Entry):
    """Single line inline control for editing item subjects."""
    def __init__(self, parent, value="", **kwargs):
        kwargs.pop("item", None)
        kwargs.pop("settings", None)
        super().__init__(parent, **kwargs)
        self.insert(0, "" if value is None else str(value))

    def get_value(self):
        return self.get()


class DescriptionCtrl(tk.Text):
    """Multiline inline text control for editing item descriptions."""
    multiline = True

    def __init__(self, parent, value="", **kwargs):
        kwargs.pop("item", None)
        kwargs.pop("settings", None)
        super().__init__(parent, **kwargs)
        if value is not None:
            self.insert("1.0", str(value))

    def get_value(self):
        return self.get("1.0", "end-1c")


class _SpinCtrl(ttk.Spinbox):
    """Base spin control class."""
    def __init__(self, parent, value, *args, **kwargs):
        kwargs.pop("settings", None)
        kwargs.pop("item", None)
        super().__init__(parent, *args, **kwargs)
        self.value = value
        self.set(str(value))  # Initialise la valeur
        self['validate'] = 'key'
        self['validatecommand'] = (self.register(self.validate_spinbox), '%P')

    def validate_spinbox(self, new_value):
        if new_value in ("", "-", ".", "-."):
            return True
        try:
            float(new_value)  # Vérifie si la nouvelle valeur est un nombre
            return True
        except ValueError:
            return False

    def get_value(self):
        try:
            return float(self.get())
        except ValueError as exc:
            raise ValueError(f"Valeur numérique invalide : {self.get()!r}") from exc


class PriorityCtrl(_SpinCtrl):
    """
    Spin control for priority. Since priorities can be any negative or
    positive integer we don't need to set an allowed range.
    """
    def get_value(self):
        value = self.get()
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(f"Priorité invalide : {value!r}") from exc


class PercentageCtrl(_SpinCtrl):
    """Spin control for percentages."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, from_=0, to=100, **kwargs) # min=0, max=100 -> from_=0, to=100


class Panel(ttk.Frame): # Remplacement de wx.Panel par ttk.Frame
    """Panel class for inline controls that need to be put into a panel."""
    def __init__(self, parent, value, *args, **kwargs):
        # pylint: disable=W0613
        # Don't pass the value argument to the wx.Panel since it doesn't take
        # a value argument
        super().__init__(parent, *args, **kwargs)

    def make_sizer(self, control):
        control.pack(expand=True, fill="both") # Remplacement de BoxSizer par pack


class BudgetCtrl(ttk.Frame):
    """Masked inline text control for editing budgets: <hours>:<minutes>:<seconds>."""
    def __init__(self, parent, value, **kwargs):
        kwargs.pop("settings", None)
        kwargs.pop("item", None)
        super().__init__(parent, **kwargs)
        hours, minutes, seconds = value.hoursMinutesSeconds()
        # # Can't inherit from TimeDeltaCtrl because we need to override GetValue,
        # # so we use composition instead
        # self.__time_delta_ctrl = widgets.masked.TimeDeltaCtrl(self, hours, minutes, seconds) #Adapter widgets.masked.TimeDeltaCtrl
        self.__time_delta_ctrl = maskedtk.TimeDeltaCtrl(
            self, hours, minutes, seconds, negative_value=value < date.TimeDelta(),
            sanitize_input=False,
        )
        self.__time_delta_ctrl.pack(expand=True, fill="both")
        self.__original = value
        self.__initial_text = self.__time_delta_ctrl.get()

    def get_value(self):
        # return date.parseTimeDelta(self.__time_delta_ctrl.get())
        # On suppose que la valeur est toujours positive pour le budget
        text = self.__time_delta_ctrl.get().strip()
        if text == self.__initial_text:
            return self.__original
        match = re.fullmatch(r"(-?)([0-9]+):([0-5]?[0-9]):([0-5]?[0-9])", text)
        if match is None:
            raise ValueError(f"Durée invalide : {text!r} (HH:MM:SS attendu)")
        sign, hours, minutes, seconds = match.groups()
        factor = -1 if sign else 1
        total = int(hours) * 3600 + int(minutes) * 60 + int(seconds)
        return date.TimeDelta(seconds=factor * total)


class AmountCtrl(ttk.Frame):
    """Masked inline text control for editing amounts (floats >= 0)."""
    def __init__(self, parent, value, **kwargs):
        kwargs.pop("settings", None)
        kwargs.pop("item", None)
        super().__init__(parent, **kwargs)
        # self.__float_ctrl = widgets.masked.AmountCtrl(self, value) #Adapter widgets.masked.AmountCtrl
        self.__float_ctrl = maskedtk.AmountCtrl(self, value, strict=True)
        self.__float_ctrl.pack(expand=True, fill="both")
        self.__original = value
        self.__initial_text = self.__float_ctrl.get()

    def get_value(self):
        if self.__float_ctrl.get() == self.__initial_text:
            return self.__original
        return self.__float_ctrl.GetValue()


class DateTimeCtrl(ttk.Frame):
    """Inline Date and time picker control."""
    def __init__(self, parent, value, *, settings=None, item=None,
                 relative=False, startDateTime=None, **kwargs):
        start = startDateTime if startDateTime is not None else date.Now()
        super().__init__(parent)
        self.item = item
        starthour = settings.getint("view", "efforthourstart") if settings else 8
        endhour = settings.getint("view", "efforthourend") if settings else 18
        interval = settings.getint("view", "effortminuteinterval") if settings else 15
        # self._date_time_ctrl = widgets.DateTimeCtrl(  # Adapter widgets.DateTimeCtrl
        self._date_time_ctrl = datectrltk.DateTimeCtrl(
            self,
            starthour=starthour,
            endhour=endhour,
            interval=interval,
            showRelative=relative,
        )
        # if value is not None:
        #     self._date_time_ctrl.SetValue(value)
        self._original_value = value if value is not None else date.DateTime()
        if self._original_value != date.DateTime():
            self._date_time_ctrl.SetValue(self._original_value)
        self._initial_display_value = self._date_time_ctrl.read_input()
        if relative:
            set_relative_start = getattr(
                self._date_time_ctrl, "set_relative_choices_start", None)
            if callable(set_relative_start):
                set_relative_start(start=None if start == date.DateTime() else start)
            else:
                log.warning("Le sélecteur Tk ne prend pas en charge les choix de date relatifs")
        self._date_time_ctrl.pack(expand=True, fill="both")

    def get_value(self):
        # return self._date_time_ctrl.GetValue()
        current = self._date_time_ctrl.read_input()
        if current == self._initial_display_value:
            return self._original_value  # Conserver les secondes non affichées.
        if current is None:
            return date.DateTime()  # Date explicitement effacée.
        return date.DateTime.fromDateTime(current)
    