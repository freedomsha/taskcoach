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

Distribution des commandes UI vers les menus et barres d'outils Tkinter.

La fenêtre applicative est distincte du parent graphique du widget.
Les conteneurs concrets restent responsables des commandes exécutables,
de leurs raccourcis et de leur cycle de vie.
"""

import logging
import tkinter as tk
from tkinter import ttk

log = logging.getLogger(__name__)

# TkinterDnD.Tk est une sous-classe de tk.Tk : aucun import optionnel requis.
_TK_ROOT_TYPES = (tk.Tk, tk.Toplevel)


def assert_valid_parent_window(parent_window, owner):
    """Exige une vraie fenêtre Tk/Toplevel, et non son contrôleur.

    ``owner`` peut être une instance ou une classe. Cette vérification de type
    ne crée aucun widget et n'interroge pas l'interpréteur Tcl.

    Raises:
        AssertionError: si la fenêtre n'est pas du type attendu.
    """
    if not isinstance(parent_window, _TK_ROOT_TYPES):
        name = owner.__name__ if isinstance(owner, type) else type(owner).__name__
        raise AssertionError(
            f"{name} : parent_window invalide ({type(parent_window).__name__}). "
            "Une référence explicite vers tk.Tk ou tk.Toplevel est requise."
        )


class UICommandContainerMixin:
    """Distribue une séquence d'éléments UI à un conteneur concret.

    Syntaxe historique : None (séparateur), str (titre désactivé), int
    (espace extensible de toolbar), tuple (titre, *commandes), ou objet
    commande. Les objets structurels de uicommandtk sont également acceptés.
    Les conteneurs doivent implémenter appendUICommand ; les menus Task Coach
    doivent aussi implémenter appendMenu.
    """

    def __init__(self, parent_window, tearoff=0):
        """Enregistre la fenêtre applicative et la configuration tearoff.

        Le widget concret est initialisé séparément par sa propre classe.
        ``parent_window`` ne doit pas être un menu, un frame ou un viewer.
        """
        assert_valid_parent_window(parent_window, self)
        if not isinstance(tearoff, int) or tearoff not in (0, 1):
            raise ValueError("tearoff doit être 0, 1, False ou True.")
        self.__window = parent_window
        self._tearoff = int(tearoff)

    def mainWindow(self):
        """Retourne exactement la fenêtre fournie lors de l'initialisation.

        Ne remonte pas la hiérarchie graphique, notamment dans un panneau
        flottant. Une initialisation manquante constitue une erreur.
        """
        try:
            return self.__window
        except AttributeError as exc:
            raise RuntimeError(
                f"{type(self).__name__} : UICommandContainerMixin non initialisé."
            ) from exc

    def appendUICommands(self, *uiCommands, **kwargs):
        """Ajoute les éléments dans l'ordre, sans exécuter leurs actions.

        ``parent_window`` est accepté pour compatibilité, mais ne peut pas
        changer la fenêtre enregistrée. Un appel vide est normal. Une erreur
        est journalisée et propagée ; les éléments déjà ajoutés restent en
        place. Le conteneur concret gère leur destruction éventuelle.
        """
        if "parent_window" in kwargs:
            parent = kwargs.pop("parent_window")
            if parent is not None:
                assert_valid_parent_window(parent, self)
                if parent is not self.mainWindow():
                    raise AssertionError("La fenêtre principale ne peut pas être remplacée.")
        if kwargs:
            raise TypeError(f"Arguments inconnus : {', '.join(kwargs)}")
        for index, uiCommand in enumerate(uiCommands):
            try:
                self._appendUIElement(uiCommand)
            except Exception:
                log.exception(
                    "%s : échec de l'ajout UI à l'index %d (%s)",
                    type(self).__name__, index, type(uiCommand).__name__,
                )
                raise

    def _appendUIElement(self, uiCommand):
        """Distribue un élément sans importer les classes de uicommandtk."""
        is_menu = isinstance(self, tk.Menu)
        if uiCommand is None:
            self.add_separator()
        elif isinstance(uiCommand, bool):
            raise TypeError("Un booléen n'est pas un espace extensible.")
        elif isinstance(uiCommand, int):
            self.appendStretchSpacer(uiCommand)
        elif isinstance(uiCommand, str):
            self.appendDisabledLabel(uiCommand)
        elif isinstance(uiCommand, tuple):
            if not uiCommand:
                raise ValueError("Un sous-menu doit avoir un titre.")
            title, *commands = uiCommand
            self._validateMenuTitle(title)
            self.appendSubMenuWithUICommands(title, commands)
        elif (getattr(uiCommand, "is_separator", False) is True
              or getattr(uiCommand, "isSeparator", False) is True):
            self.add_separator()
        elif (getattr(uiCommand, "is_command", None) is False
              or getattr(uiCommand, "isCommand", None) is False):
            # DisabledLabel et SubMenu ne sont pas des UICommand exécutables.
            if not is_menu:
                raise TypeError("Cet élément structurel est réservé aux menus.")
            if hasattr(uiCommand, "menu"):
                self._validateMenuTitle(uiCommand.menuText)
                self.appendMenu(uiCommand.menuText, uiCommand.menu)
            elif callable(getattr(uiCommand, "addToMenu", None)):
                uiCommand.addToMenu(menu=self, window=self.mainWindow())
            else:
                raise TypeError("Élément structurel de menu non pris en charge.")
        else:
            method = "addToMenu" if is_menu else "appendToToolBar"
            if not callable(getattr(uiCommand, method, None)):
                raise TypeError(
                    f"{type(uiCommand).__name__} doit fournir {method}()."
                )
            self.appendUICommand(uiCommand)

    @staticmethod
    def _validateMenuTitle(title):
        """Valide le titre d'une cascade sans modifier ses mnémoniques."""
        if not isinstance(title, str):
            raise TypeError("Le titre d'un sous-menu doit être une chaîne.")
        if not title.strip():
            raise ValueError("Le titre d'un sous-menu ne peut pas être vide.")

    def appendDisabledLabel(self, label):
        """Ajoute un libellé informatif non exécutable à un menu."""
        if not isinstance(self, tk.Menu):
            raise TypeError("Les libellés de section sont réservés aux menus.")
        if not isinstance(label, str):
            raise TypeError("Le libellé doit être une chaîne.")
        self.add_command(label=label, state=tk.DISABLED)

    def appendStretchSpacer(self, proportion=1):
        """Délègue un espace extensible à la toolbar concrète.

        La toolbar Task Coach actuelle utilise pack(expand=True) et ne
        distingue pas les proportions. On conserve néanmoins la valeur
        historique pour la compatibilité des perspectives.
        """
        if isinstance(self, tk.Menu):
            raise TypeError("Les espaces extensibles sont réservés aux barres d'outils.")
        if isinstance(proportion, bool) or not isinstance(proportion, int):
            raise TypeError("La proportion doit être un entier.")
        if proportion < 1:
            raise ValueError("La proportion doit être strictement positive.")
        return self.appendUICommand(proportion)

    def appendSubMenuWithUICommands(self, menuTitle, uiCommands):
        """Construit puis attache un sous-menu Task Coach, et le retourne.

        L'import local évite une dépendance circulaire. En cas d'échec,
        les widgets du nouveau sous-menu sont détruits et leurs raccourcis
        sont retirés via clearMenu, lorsqu'il est disponible.
        """
        if not isinstance(self, tk.Menu):
            raise TypeError("Les sous-menus sont réservés aux menus Tkinter.")
        self._validateMenuTitle(menuTitle)
        if isinstance(uiCommands, (str, bytes)):
            raise TypeError("uiCommands doit être un iterable de commandes.")
        commands = tuple(uiCommands)
        from taskcoachlib.guitk import menutk

        # appendMenu peut lever après avoir ajouté la cascade. Retenir son
        # index initial et les registres du menu avant toute modification.
        previous_end = self.index(tk.END)
        registry = getattr(self, "_submenus", None)
        missing = object()
        previous_menu = registry.get(menuTitle, missing) if isinstance(registry, dict) else missing
        accels = getattr(self, "_accels", None)
        previous_accel_count = len(accels) if isinstance(accels, list) else None
        sub_menu = menutk.Menu(
            parent=self, parent_mainwindow=self.mainWindow(), tearoff=0
        )
        try:
            sub_menu.appendUICommands(*commands)
            self.appendMenu(menuTitle, sub_menu)
        except Exception:
            try:
                new_end = self.index(tk.END)
                first_new = 0 if previous_end is None else int(previous_end) + 1
                if new_end is not None:
                    for index in range(int(new_end), first_new - 1, -1):
                        if (self.type(index) == "cascade"
                                and self.entrycget(index, "menu") == str(sub_menu)):
                            self.delete(index)
                # Registre propre à menutk.Menu ; ne pas retirer un autre menu.
                if isinstance(registry, dict) and registry.get(menuTitle) is sub_menu:
                    if previous_menu is missing:
                        del registry[menuTitle]
                    else:
                        registry[menuTitle] = previous_menu
                if previous_accel_count is not None:
                    del accels[previous_accel_count:]
            except Exception:
                log.exception("Impossible de retirer la cascade incomplète.")
            self._discardSubMenu(sub_menu)
            raise
        return sub_menu

    @staticmethod
    def _discardSubMenu(menu):
        """Nettoie un sous-menu non utilisable, sans masquer l'erreur initiale."""
        try:
            children = list(menu.winfo_children())
        except tk.TclError:
            children = []
        for child in children:
            if isinstance(child, tk.Menu):
                UICommandContainerMixin._discardSubMenu(child)
        try:
            clear = getattr(menu, "clearMenu", None)
            if callable(clear):
                clear()
        except Exception:
            log.exception("Échec du nettoyage du sous-menu.")
        try:
            menu.destroy()
        except Exception:
            log.exception("Échec de la destruction du sous-menu.")

    def appendUICommand(self, uiCommand):
        """Ajoute une commande exécutable (implémentation du conteneur)."""
        raise NotImplementedError(
            f"{type(self).__name__}.appendUICommand() doit être implémentée."
        )

    def add_separator(self):
        """Ajoute un séparateur natif ou un séparateur de toolbar horizontale.

        Les barres d'outils disposées autrement doivent redéfinir cette
        méthode pour respecter leur gestionnaire de géométrie.
        """
        if isinstance(self, tk.Menu):
            return tk.Menu.add_separator(self)
        if not isinstance(self, tk.Misc):
            raise TypeError("Le conteneur doit être un widget Tkinter.")
        separator = ttk.Separator(self, orient=tk.VERTICAL)
        separator.pack(side=tk.LEFT, fill=tk.Y, padx=2)
        return separator
