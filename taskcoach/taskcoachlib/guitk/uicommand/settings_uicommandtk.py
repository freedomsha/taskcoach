# -*- coding: utf-8 -*-

"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.

Commandes de configuration Tkinter (la configuration reste la référence).

Les variables Tk représentent l'état de l'interface, sans trace d'écriture.
UICommand prépare la variable avant doCommand et rafraîchit les représentations
après activation, à l'ouverture des menus et périodiquement pour les toolbars.
"""

import logging
import tkinter as tk
import weakref
import uuid

from taskcoachlib.guitk.uicommand import base_uicommandtk

log = logging.getLogger(__name__)


class SettingsCommand(base_uicommandtk.UICommand):
    """Base coopérative des commandes utilisant les paramètres de Task Coach.

    Une commande ouvrant un dialogue ou opérant sur un viewer peut ne pas
    désigner de préférence particulière. La validation est donc effectuée
    seulement lorsque les accesseurs de configuration sont utilisés.
    """

    def __init__(self, settings=None, setting=None, section="view", *args, **kwargs):
        self.settings = settings
        self.section = section
        self.setting = setting
        super().__init__(*args, **kwargs)

    def _setting_location(self):
        """Retourne les coordonnées d'une préférence ou signale une erreur."""
        if self.settings is None:
            raise ValueError(f"{type(self).__name__}: settings is required")
        if not isinstance(self.section, str) or not self.section:
            raise ValueError(f"{type(self).__name__}: section is required")
        if not isinstance(self.setting, str) or not self.setting:
            raise ValueError(f"{type(self).__name__}: setting is required")
        return self.section, self.setting


class BooleanSettingsCommand(SettingsCommand):
    """Base des commandes représentées par un état sélectionné ou non.

    Les sous-classes peuvent interroger un viewer plutôt qu'une préférence.
    La synchronisation est en lecture seule et s'exécute dans le thread Tk.
    """

    def __init__(self, value=None, *args, **kwargs):
        self.value = value
        self._variable = None
        super().__init__(*args, **kwargs)
        # Compatibilité avec les sous-classes qui accèdent à _variable avant
        # addToMenu/appendToToolBar. Ne jamais créer une racine Tk implicite.
        master = self.app if isinstance(self.app, tk.Misc) else tk._default_root
        if master is not None and self.kind == "checkbutton":
            self._ensure_variable(master)

    def isSettingChecked(self):
        """Retourne l'état métier sélectionné ; à spécialiser."""
        raise NotImplementedError

    def _ensure_variable(self, master):
        """Crée ou réutilise la variable puis lit l'état métier courant."""
        variable = super()._ensure_variable(master)
        self._sync_variable()
        return variable

    def _sync_variable(self):
        """Actualise l'indicateur sans modifier le modèle ni le fichier INI."""
        variable = self._variable
        if variable is None:
            return
        checked = bool(self.isSettingChecked())
        self._is_checked = checked
        if bool(variable.get()) != checked:
            variable.set(checked)

    def onUpdateUI(self, event=None):
        """Rafraîchit la sélection puis les états et libellés de UICommand."""
        self._sync_variable()
        return super().onUpdateUI(event)

    def addToMenu(self, menu, window, position=None):
        """Ajoute la représentation et retourne l'index réel de UICommand."""
        return super().addToMenu(menu, window, position)

    def onCommandActivate(self, event=None):
        """Prépare un raccourci direct à partir du modèle, pas d'un état périmé.

        Un clic natif a déjà modifié la variable : ne pas l'écraser avant
        doCommand. UICommand réalise la bascule pour les autres activations.
        """
        if not getattr(self, "_native_activation", False) and not self._activating:
            self._sync_variable()
        try:
            return super().onCommandActivate(event)
        finally:
            if not self._activating:
                try:
                    self._sync_variable()
                except Exception:
                    log.exception("Unable to refresh %s", type(self).__name__)

    def _on_variable_changed(self, *args):
        """Ancien point d'extension conservé, sans écriture ni trace installée."""


class UICheckCommand(BooleanSettingsCommand):
    """Commande associée à une préférence booléenne ou à un état de viewer."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("kind", "checkbutton")
        kwargs.setdefault("bitmap", self.getBitmap())
        super().__init__(*args, **kwargs)

    def isSettingChecked(self):
        """Lit la préférence booléenne, sans la modifier."""
        section, setting = self._setting_location()
        return self.settings.getboolean(section, setting)

    def _isMenuItemChecked(self, event=None):
        """Lit l'état demandé par Tk (ou le modèle si aucun widget n'existe)."""
        if self._variable is None:
            return bool(self.isSettingChecked())
        return bool(self._variable.get())

    def doCommand(self, event=None):
        """Enregistre l'état déjà préparé par Tk ou UICommand, une seule fois.

        Pour déclencher une bascule par programme, utiliser onCommandActivate.
        doCommand consomme l'état demandé et ne l'inverse jamais.
        """
        section, setting = self._setting_location()
        state = self._isMenuItemChecked(event)
        try:
            if state != self.isSettingChecked():
                return self.settings.setboolean(section, setting, state)
        finally:
            self._sync_variable()

    def getBitmap(self):
        """Aucune icône imposée : Tk dessine l'indicateur de sélection."""
        return ""


class UIRadioCommand(BooleanSettingsCommand):
    """Option exclusive, partageant sa StringVar avec les options du groupe.

    Pour une préférence ordinaire, le groupe est défini par settings, section
    et setting. Pour un état de viewer spécialisé, il est défini par le viewer
    et la classe de commande (ainsi que les coordonnées éventuelles).
    radio_group permet de désigner explicitement un autre groupe logique.
    """

    _radio_variables = weakref.WeakValueDictionary()

    def __init__(self, *args, radio_group=None, **kwargs):
        self._explicit_radio_group = radio_group
        kwargs.setdefault("kind", "radiobutton")
        kwargs.setdefault("bitmap", "")
        super().__init__(*args, **kwargs)
        if self.value is None:
            raise ValueError(f"{type(self).__name__}: radio value is required")

    def radioGroupKey(self):
        """Identifie un groupe logique ; surcharge possible pour les viewers."""
        viewer = getattr(self, "viewer", None)
        if self._explicit_radio_group is not None:
            return ("explicit", id(self.settings), id(viewer), self._explicit_radio_group)
        if viewer is not None:
            return ("viewer", id(viewer), type(self), self.section, self.setting)
        return ("setting", id(self.settings), self.section, self.setting)

    @staticmethod
    def _radio_token(value):
        """Convertit la valeur selon Tk (les booléens Tcl valent 0 ou 1)."""
        return str(int(value)) if isinstance(value, bool) else str(value)

    def _ensure_variable(self, master):
        """Partage une variable par groupe et interpréteur, jamais globalement."""
        if self.value is None:
            raise ValueError(f"{type(self).__name__}: radio value is required")
        key = (id(master.tk), self.radioGroupKey())
        if self._variable is not None and self._variable._tk is not master.tk:
            raise ValueError("Radio command variable belongs to another Tk interpreter")
        variable = self._radio_variables.get(key)
        if variable is None:
            variable = tk.StringVar(master=master)
            variable._taskcoach_unselected = f"__taskcoach_unselected_{uuid.uuid4().hex}"
            variable._taskcoach_commands = weakref.WeakValueDictionary()
            variable.set(variable._taskcoach_unselected)
            self._radio_variables[key] = variable
        self._variable = variable
        variable._taskcoach_commands[id(self)] = self
        self._sync_variable()
        return variable

    def _sync_variable(self):
        """Sélectionne cette option ou efface uniquement sa propre sélection."""
        variable = self._variable
        if variable is None:
            return
        checked = bool(self.isSettingChecked())
        self._is_checked = checked
        token = self._radio_token(self.value)
        current = variable.get()
        if checked and current != token:
            variable.set(token)
        elif not checked and current == token:
            # Un refus métier ou une erreur d’écriture doit restaurer le
            # choix précédent, si celui-ci appartient aux options connues.
            selected = variable._taskcoach_unselected
            for command in list(variable._taskcoach_commands.values()):
                if command is not self and command.isSettingChecked():
                    selected = command._radio_token(command.value)
                    break
            variable.set(selected)

    def isSettingChecked(self):
        """Compare la valeur stockée à la valeur Python de cette option."""
        section, setting = self._setting_location()
        return str(self.settings.get(section, setting)) == str(self.value)

    def _isMenuItemChecked(self, event=None):
        """Indique si cette option est actuellement sélectionnée dans Tk."""
        if self._variable is None:
            return bool(self.isSettingChecked())
        return self._variable.get() == self._radio_token(self.value)

    def doCommand(self, event=None):
        """Enregistre la valeur typée de l'option via l'API notifiant Task Coach."""
        section, setting = self._setting_location()
        try:
            if not self.isSettingChecked():
                return self.settings.setvalue(section, setting, self.value)
        finally:
            self._sync_variable()
