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
along with this program.  If not, see <http://www.gnu.org/licenses/>.

Vous devez spécifier les classes de mixin avant les autres classes.
"""

# Analyse et Compléments potentiels :
#
#
# En-tête et Licence : L'en-tête du fichier est correct et inclut les informations de copyright et la licence GPL.
#
#
# Imports : Les imports de modules logging, tkinter et des modules de domaine (task, note, category, effort, attachment) sont corrects 2.
#
#
# Classes Mixin existantes :
#
# NeedsSelectionMixin 2 : Gère l'état activé/désactivé des commandes nécessitant une sélection.
# NeedsSelectedCategorizableMixin 2 : Pour les commandes nécessitant un élément catégorisé sélectionné (tâche ou note).
# NeedsOneSelectedItemMixin 3 : Pour les commandes nécessitant exactement un élément sélectionné.
# NeedsSelectedCompositeMixin 3 : Pour les commandes nécessitant un élément composite sélectionné (tâche, note ou catégorie).
# NeedsOneSelectedCompositeItemMixin 3 : Combinaison des mixins NeedsOneSelectedItemMixin et NeedsSelectedCompositeMixin.
# NeedsAttachmentViewerMixin 4 : Pour les commandes nécessitant une visionneuse de pièces jointes.
# NeedsSelectedTasksMixin 4 : Pour les commandes nécessitant une ou plusieurs tâches sélectionnées.
# NeedsSelectedNoteOwnersMixin 4 : Pour les commandes nécessitant un propriétaire de note sélectionné (tâche, catégorie ou pièce jointe).
# NeedsSelectedNoteOwnersMixinWithNotes 5 : Pour les commandes nécessitant un propriétaire de note sélectionné avec des notes.
# NeedsSelectedAttachmentOwnersMixin 5 : Pour les commandes nécessitant un propriétaire de pièce jointe sélectionné (tâche, catégorie ou note).
# NeedsOneSelectedTaskMixin 6 : Combinaison des mixins NeedsSelectedTasksMixin et NeedsOneSelectedItemMixin.
# NeedsSelectionWithAttachmentsMixin 6 : Pour les commandes nécessitant un élément sélectionné avec des pièces jointes.
# NeedsSelectedEffortMixin 7 : Pour les commandes nécessitant un effort sélectionné.
# NeedsSelectedAttachmentsMixin 7 : Pour les commandes nécessitant une pièce jointe sélectionnée.
# NeedsAtLeastOneTaskMixin 7 : Pour les commandes nécessitant au moins une tâche.
# NeedsAtLeastOneCategoryMixin 8 : Pour les commandes nécessitant au moins une catégorie.
# NeedsItemsMixin 8 : Pour les commandes nécessitant au moins un élément dans la visionneuse.
# NeedsTreeViewerMixin 8 : Pour les commandes nécessitant une visionneuse d'arborescence.
# NeedsDeletedItemsMixin 9 : Pour les commandes nécessitant des éléments supprimés.
# PopupButtonMixin 10 : Pour l'implémentation de menu contextuel.
#
#
#
# Remarques Importantes
#
# L'argument event est rendu optionnel pour la compatibilité Tkinter 2.
# La classe PopupButtonMixin a été adaptée pour Tkinter 11. L'implémentation utilise tk.Menu pour les menus contextuels et calcule la position du menu en fonction de la position du widget 11 10. La méthode createPopupMenu doit être implémentée par la classe qui utilise ce mixin 12.
#
#
#
# Vérification et Améliorations Potentielles :
#
# Gestion des erreurs : Dans PopupButtonMixin, la gestion des erreurs tk.TclError lors de l'affichage du menu est bien présente 13 14.
# Méthodes Abstraites : La méthode createPopupMenu est définie comme NotImplementedError, ce qui force les classes héritantes à l'implémenter 15 16. C'est une bonne pratique.
#
# Complétude :
# Le fichier semble couvrir un large éventail de cas d'utilisation pour les commandes d'interface utilisateur dans TaskCoach. Les mixins fournissent des fonctionnalités pour gérer la sélection, le type d'élément sélectionné, la présence de pièces jointes, etc.
# Avant de considérer ce fichier comme "définitif", je vous recommande de :
#
# Tester chaque mixin dans le contexte de votre application TaskCoach migrée vers Tkinter.
# Vérifier si d'autres mixins wxPython dans votre code source n'ont pas été transposés ici.
# Documenter chaque mixin avec des exemples d'utilisation pour faciliter la maintenance future.

# from builtins import object
import logging
from taskcoachlib.domain import task, note, category, effort, attachment
import tkinter as tk  # Remplacer 'wx' par 'tkinter'
from tkinter import ttk

log = logging.getLogger(__name__)


class ViewerRequiredMixin:
    """
    Mixin assurant que la visionneuse fournie est compatible.

    Vérifie que le viewer expose les méthodes requises.

    Ne lève jamais d'exception bloquante pour l'interface.
    """

    def _assert_viewer_api(self, *methods):
        """
        Vérifie que la visionneuse expose les méthodes attendues.

        Retourne True si le viewer fournit les méthodes demandées.

        Log un warning si ce n'est pas le cas.
        """
        viewer = getattr(self, "viewer", None)

        # Aucun viewer → on désactive la commande
        if viewer is None:
            log.debug(
                "ViewerRequiredMixin._assert_viewer_api : UICommand sans viewer : commande désactivée !"
            )
            return False

        for method in methods:
            # if not hasattr(viewer, method):
            if not callable(getattr(viewer, method, None)):
                # log.warning(
                #     "ViewerRequiredMixin._assert_viewer_api : UICommand '%s' : méthode manquante '%s' sur %s",
                #     self.__class__.__name__,
                #     method,
                #     type(viewer).__name__,
                # )
                log.debug(
                    "ViewerRequiredMixin._assert_viewer_api : UICommand %s : méthode %s absente de %s",
                    type(self).__name__,
                    method,
                    type(viewer).__name__,
                )
                return False

        return True


# Quels sont ces types de classes ? Mixin
# class NeedsSelectionMixin:
# class NeedsSelectionMixin(object):
class NeedsSelectionMixin(ViewerRequiredMixin):
    """Classe Mixin pour les commandes d'interface utilisateur
    qui nécessitent au moins un élément sélectionné.
    """

    def enabled(
        self, event=None
    ) -> bool:  # L'argument `event` est rendu optionnel pour la compatibilité Tkinter
        """
        Indique si la commande est activable.

        Vérifie la présence d'une sélection.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("curselection"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and self.viewer.curselection()
        return bool(
            self._assert_viewer_api("curselection")
            and super().enabled(event)
            and self.viewer.curselection()
        )


class NeedsSelectedCategorizableMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins un catégorisable sélectionné."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # return super().enabled(event) and (
        #     self.viewer.curselectionIsInstanceOf(task.Task)
        #     or self.viewer.curselectionIsInstanceOf(note.Note)
        # )
        return bool(super().enabled(event) and (
            self.viewer.curselectionIsInstanceOf(task.Task)
            or self.viewer.curselectionIsInstanceOf(note.Note)
        ))


class NeedsOneSelectedItemMixin(object):
    """Classe Mixin pour les commandes d’interface utilisateur
    qui nécessitent exactement un élément sélectionné."""

    def enabled(self, event=None) -> bool:
        """
        Indique si la commande est activable.

        Vérifie que la sélection contient un seul élément.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("curselection"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and len(self.viewer.curselection()) == 1
        return bool(
            self._assert_viewer_api("curselection")
            and super().enabled(event)
            and len(self.viewer.curselection() or ()) == 1
        )


class NeedsSelectedCompositeMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins un élément composite
    sélectionné."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # return super().enabled(event) and (
        #     self.viewer.curselectionIsInstanceOf(task.Task)
        #     or self.viewer.curselectionIsInstanceOf(note.Note)
        #     or self.viewer.curselectionIsInstanceOf(category.Category)
        # )
        return bool(super().enabled(event) and (
            self.viewer.curselectionIsInstanceOf(task.Task)
            or self.viewer.curselectionIsInstanceOf(note.Note)
            or self.viewer.curselectionIsInstanceOf(category.Category)
        ))


class NeedsOneSelectedCompositeItemMixin(
    NeedsOneSelectedItemMixin, NeedsSelectedCompositeMixin
):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent exactement un élément composite sélectionné."""

    pass


class NeedsAttachmentViewerMixin(object):
    """Classe Mixin pour les commandes d'interface utilisateur
    nécessitant une visionneuse affichant les pièces jointes."""

    def enabled(self, event=None) -> bool:
        """
        Indique si la commande est activable.

        Vérifie le type de viewer.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("isShowingAttachments"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and self.viewer.isShowingAttachments()
        return bool(
            self._assert_viewer_api("isShowingAttachments")
            and super().enabled(event)
            and self.viewer.isShowingAttachments()
        )


class NeedsSelectedTasksMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur nécessitant une ou plusieurs tâches sélectionnées."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # log.debug(
        #     f"NeedsSelectedTasksMixin.enabled : retourne {super()}.enabled() et {self.viewer}.curselectionIsInstanceOf() !"
        # )
        # return super().enabled(event) and self.viewer.curselectionIsInstanceOf(
        #     task.Task
        # )
        return bool(super().enabled(event) and self.viewer.curselectionIsInstanceOf(
            task.Task
        ))


class NeedsSelectedNoteOwnersMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins un propriétaire de note sélectionné."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # return super().enabled(event) and (
        #     self.viewer.curselectionIsInstanceOf(task.Task)
        #     or self.viewer.curselectionIsInstanceOf(category.Category)
        #     or self.viewer.curselectionIsInstanceOf(attachment.Attachment)
        # )
        return bool(super().enabled(event) and (
            self.viewer.curselectionIsInstanceOf(task.Task)
            or self.viewer.curselectionIsInstanceOf(category.Category)
            or self.viewer.curselectionIsInstanceOf(attachment.Attachment)
        ))


class NeedsSelectedNoteOwnersMixinWithNotes(NeedsSelectedNoteOwnersMixin):
    """Classe Mixin pour les commandes d'interface utilisateur
    nécessitant au moins un propriétaire de note sélectionné
    avec des notes.

    Nécessite un propriétaire de notes possédant des notes.
    """

    def enabled(self, event=None) -> bool:
        # pylint: disable=E1101
        """
        Indique si la commande est activable.

        Vérifie la présence de notes dans la sélection.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("curselection"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and any(
        #     [item.notes() for item in self.viewer.curselection()]
        # )
        if not super().enabled(event):
            return False

        for item in self.viewer.curselection():
            notes = getattr(item, "notes", None)

            if callable(notes) and notes():
                return True

        return False


class NeedsSelectedAttachmentOwnersMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins un propriétaire de pièce jointe sélectionné."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # return super().enabled(event) and (
        #     self.viewer.curselectionIsInstanceOf(task.Task)
        #     or self.viewer.curselectionIsInstanceOf(category.Category)
        #     or self.viewer.curselectionIsInstanceOf(note.Note)
        # )
        return bool(super().enabled(event) and (
            self.viewer.curselectionIsInstanceOf(task.Task)
            or self.viewer.curselectionIsInstanceOf(category.Category)
            or self.viewer.curselectionIsInstanceOf(note.Note)
        ))


class NeedsOneSelectedTaskMixin(
    NeedsSelectedTasksMixin, NeedsOneSelectedItemMixin
):
    """Classe Mixin pour les commandes d'interface utilisateur
    nécessitant au moins une tâche sélectionnée.

    A """

    pass


class NeedsSelectionWithAttachmentsMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui
    nécessitent au moins un élément sélectionné avec
    une ou plusieurs pièces jointes.

    Nécessite une sélection contenant des pièces jointes.
    """

    def enabled(self, event=None) -> bool:
        """
        Indique si la commande est activable.

        Vérifie la présence de pièces jointes.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("curselection"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and any(
        #     item.attachments()
        #     for item in self.viewer.curselection()
        #     if not isinstance(item, effort.Effort)
        # )
        if not super().enabled(event):
            return False

        for item in self.viewer.curselection():
            attachments = getattr(item, "attachments", None)

            if callable(attachments) and attachments():
                return True

        return False


class NeedsSelectedEffortMixin(NeedsSelectionMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins un effort sélectionné."""

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("curselectionIsInstanceOf"):
            return False

        # Comportement normal
        # return super().enabled(event) and self.viewer.curselectionIsInstanceOf(
        #     effort.Effort
        # )
        return bool(super().enabled(event) and self.viewer.curselectionIsInstanceOf(
            effort.Effort
        ))


class NeedsSelectedAttachmentsMixin(
    NeedsAttachmentViewerMixin, NeedsSelectionMixin
):
    """Classe Mixin pour les commandes d'interface utilisateur qui nécessitent au moins une pièce jointe sélectionnée
    ."""

    pass


class NeedsAtLeastOneTaskMixin(object):
    """Classe Mixin pour les commandes d’interface utilisateur
    nécessitant la création d’au moins une tâche.

    Nécessite au moins une tâche dans la liste des tâches."""

    def enabled(self, event=None) -> bool:  # pylint: disable=W0613
        """Vérifie que la liste des tâches n'est pas vide."""
        # return len(self.taskList) > 0
        return bool(
            super().enabled(event)
            and getattr(self, "taskList", None)
        )


class NeedsAtLeastOneCategoryMixin(object):
    """Classe Mixin pour les commandes d’interface utilisateur
    nécessitant la création d’au moins une catégorie.

    Nécessite au moins une catégorie."""

    def enabled(self, event=None) -> bool:  # pylint: disable=W0613
        """Vérifie que la liste des catégories n'est pas vide."""
        # return len(self.categories) > 0
        return bool(
            super().enabled(event)
            and getattr(self, "categories", None)
        )


# class NeedsItemsMixin(object):
class NeedsItemsMixin(ViewerRequiredMixin):
    """Classe Mixin pour les commandes d'interface utilisateur qui
    nécessitent au moins un élément dans leur visionneuse."""

    def enabled(self, event=None) -> bool:  # pylint: disable=W0613
        """
        Indique si la commande est activable.

        Vérifie que le viewer n'est pas vide.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("size"):
        #     return False
        #
        # # Comportement normal
        # return self.viewer.size()
        return bool(
            self._assert_viewer_api("size")
            and super().enabled(event)
            and self.viewer.size() > 0
        )


# class NeedsTreeViewerMixin(object):
class NeedsTreeViewerMixin(ViewerRequiredMixin):
    """Classe Mixin pour les commandes d'interface utilisateur
    nécessitant une visionneuse d'arborescence.
    """

    def enabled(self, event=None):
        """
        Indique si la commande est activable.
        """
        # Vérification douce de l'API attendue
        if not self._assert_viewer_api("isTreeViewer"):
            return False

        # Comportement normal
        # return super().enabled(event) and self.viewer.isTreeViewer()
        return bool(super().enabled(event) and self.viewer.isTreeViewer())


# class NeedsDeletedItemsMixin(object):
class NeedsDeletedItemsMixin(ViewerRequiredMixin):
    """Classe Mixin pour les commandes d’interface utilisateur qui
    nécessitent la présence d’éléments supprimés."""

    def enabled(self, event=None) -> bool:
        """
        Indique si la commande est activable.

        Vérifie la présence d'éléments supprimés.
        """
        # # Vérification douce de l'API attendue
        # if not self._assert_viewer_api("hasDeletedItems"):
        #     return False
        #
        # # Comportement normal
        # return super().enabled(event) and self.iocontroller.hasDeletedItems()
        controller = getattr(self, "iocontroller", None)
        has_deleted_items = getattr(
            controller, "hasDeletedItems", None
        )

        return bool(
            callable(has_deleted_items)
            and super().enabled(event)
            and has_deleted_items()
        )


# --- PopupButtonMixin a été omis car il utilise des fonctionnalités wxPython qui n'ont pas d'équivalent direct dans Tkinter ---
# Le code ci-dessous est commenté pour l'instant. L'implémentation d'un PopupButton nécessiterait une approche
# complètement différente dans Tkinter, en utilisant des menus de type 'Menu'.
# C'est le cas !
# TODO : remplacer les fonction wx par des version tk !
# Le mixin wxPython que vous montrez est conçu pour être ajouté à un objet (probablement un contrôleur d'événement)
# qui gère un bouton de barre d'outils.
# Il calcule ensuite où afficher un menu contextuel (juste en dessous de la barre d'outils) lorsque la commande est exécutée.
#
# En tkinter, l'approche est un peu différente et, à mon avis, plus directe.
# Nous allons créer un mixin qui sera mélangé directement avec le widget tkinter lui-même (comme un tk.Button ou tk.Menubutton).
# Résumé des changements :
#
#     Héritage direct : Le mixin est utilisé directement par la classe du bouton (MyToolbarButton(tk.Button, PopupButtonMixin)), ce qui rend le self beaucoup plus simple. self est le bouton lui-même.
#
#     Calcul de position : wxPython a ScreenToClient et GetScreenPosition. En tkinter, c'est plus simple :
#
#         self.winfo_rootx() / self.winfo_rooty() donnent les coordonnées X/Y du widget par rapport à l'écran.
#
#         self.winfo_height() donne la hauteur du widget.
#
#         La position y est donc simplement self.winfo_rooty() + self.winfo_height().
#
#     Affichage du menu : self.mainWindow().PopupMenu() devient self.__menu.post(x, y).
#
#     Liaison d'événement : J'ai lié l'action command du tk.Button (équivalent à un clic gauche) à la méthode self.show_popup_menu, ce qui correspond à l'intention de votre doCommand.


class PopupButtonMixin(object):
    """Mélange cela avec un UICommand pour un menu contextuel de barre d'outils.

    Mélangez (Mixin) cette classe avec un widget tkinter (ex: tk.Button)
    pour lui donner la capacité d'afficher un menu contextuel.

    Associe un menu contextuel à une commande d'interface.

    Le mixin est destiné aux UICommand et non aux widgets.
    Le menu est créé à la demande et affiché sous le bouton
    de la barre d'outils, ou à la position du pointeur.

    La classe qui hérite doit implémenter la méthode :
     - create_popup_menu(self)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise le mixin.
        S'assure que le menu n'est pas encore créé.

        Initialise le menu et poursuit la chaîne MRO.
        """
        log.debug(
            "PopupButtonMixin.__init__ : avec args=%s et kwargs=%s",
            args,
            kwargs,
        )
        # __menu est mis en cache pour ne pas le recréer à chaque fois
        self.__menu = None
        # Continuer la chaîne d'initialisation MRO.
        # Sans cet appel, TaskListCommand puis UICommand
        # ne reçoivent jamais les paramètres de la commande.
        super().__init__(*args, **kwargs)

    def _popup_anchor(self):
        """Retourne le bouton associé à la commande, si disponible."""
        button = getattr(self, "_kwargs", {}).get("button")

        if button is None:
            toolbar = getattr(self, "toolbar", None)
            getter = getattr(toolbar, "getToolWidget", None)

            if callable(getter):
                button = getter(self.id)

        if button is not None:
            try:
                if button.winfo_exists() and button.winfo_ismapped():
                    return button
            except tk.TclError:
                pass

        return None

    def _get_popup_menu(self):
        """Crée ou récupère le menu contextuel."""
        if self.__menu is not None:
            try:
                if self.__menu.winfo_exists():
                    return self.__menu
            except tk.TclError:
                pass

        self.__menu = self.createPopupMenu()
        return self.__menu

    # def show_popup_menu(self):
    def show_popup_menu(self, event=None):
        """
        Crée (si nécessaire) et affiche le menu contextuel de la commande
        juste en dessous du widget.
        """
        menu = self._get_popup_menu()

        if menu is None:
            return

        # if not self.__menu:
        #     # Le menu n'existe pas encore, on le crée en appelant
        #     # la méthode que la classe enfant DOIT implémenter.
        #     # self.__menu = self.create_popup_menu()
        #     self.__menu = self.createPopupMenu()
        #     if not self.__menu:
        #         # Si create_popup_menu ne retourne rien, on arrête.
        #         print("Erreur : create_popup_menu() n'a pas retourné de menu.")
        #         return

        # # --- Calcul de la position ---
        # # C'est l'équivalent de vos méthodes menuX, menuY et menuXY.
        #
        # # On s'assure que la géométrie du widget est à jour
        # self.update_idletasks()
        #
        # # Coordonnées X de l'écran pour le coin supérieur gauche du widget
        # x = self.winfo_rootx()
        #
        # # Coordonnées Y de l'écran, juste SOUS le widget
        # y = self.winfo_rooty() + self.winfo_height()
        try:
            if menu.index("end") is None:
                return

            x, y = self.menuXY()
            menu.tk_popup(x, y)

        except tk.TclError:
            log.exception(
                "Impossible d'afficher le menu de %s",
                type(self).__name__,
            )

        # # --- Affichage du menu ---
        # # C'est l'équivalent de self.mainWindow().PopupMenu(*args)
        # try:
        #     # .post() affiche le menu aux coordonnées X, Y de l'ÉCRAN
        #     self.__menu.post(x, y)
        # except tk.TclError as e:
        #     # Gère les erreurs (ex: si le menu est déjà affiché)
        #     print(f"Erreur Tcl lors de l'affichage du menu : {e}")
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def doCommand(self, event=None):  # pylint: disable=W0613
        """Exécute la commande en affichant son menu."""
        return self.show_popup_menu(event)
        # try:
        #     args = [self.__menu]
        # except AttributeError:
        #     self.__menu = self.createPopupMenu()  # pylint: disable=W0201
        #     args = [self.__menu]
        # # if self.toolbar:
        # if self.winfo_ismapped():
        #     args.append(self.menuXY())
        #
        # # if not self.__menu:
        # #     # Le menu n'existe pas encore, on le crée en appelant
        # #     # la méthode que la classe enfant DOIT implémenter.
        # #     self.__menu = self.create_popup_menu()
        # #     if not self.__menu:
        # #         # Si create_popup_menu ne retourne rien, on arrête.
        # #         print("Erreur : create_popup_menu() n'a pas retourné de menu.")
        # #         return
        # # --- Affichage du menu ---
        # # self.mainWindow().PopupMenu(*args)  # pylint: disable=W0142
        # # C'est l'équivalent de self.mainWindow().PopupMenu(*args)
        # try:
        #     # .post() affiche le menu aux coordonnées X, Y de l'ÉCRAN
        #     self.__menu.post(self.menuX(), self.menuY())
        # except tk.TclError as e:
        #     # Gère les erreurs (ex: si le menu est déjà affiché)
        #     print(f"Erreur Tcl lors de l'affichage du menu : {e}")

    def menuXY(self):
        """Emplacement pour afficher le menu.

        Retourne les coordonnées écran du menu.
        """
        log.warning(
            "PopupButtonMixin.menuXY : retourne une fonction anciennement wx.ScreenToClient() !"
        )
        # # return self.mainWindow().ScreenToClient((self.menuX(), self.menuY()))  # ScreenToClient est une méthode wx !
        # return self.menuX(), self.menuY()
        button = self._popup_anchor()

        if button is not None:
            return (
                button.winfo_rootx(),
                button.winfo_rooty() + button.winfo_height(),
            )

        window = self.mainWindow()

        if window is None:
            raise tk.TclError("Fenêtre principale indisponible")

        return window.winfo_pointerxy()

    def menuX(self):
        """Retourne la coordonnée horizontale du menu."""
        # # buttonWidth = self.toolbar.GetToolSize()[0]
        # buttonWidth = self.winfo_width()
        # # mouseX = wx.GetMousePosition()[0]
        # mouseX = self.winfo_rootx()
        # return mouseX - 0.5 * buttonWidth
        return self.menuXY()[0]

    def menuY(self):
        """Retourne la coordonnée verticale du menu."""
        # # toolbarY = self.toolbar.GetScreenPosition()[1]
        # toolbarY = self.winfo_rooty()
        # # toolbarHeight = self.toolbar.GetSize()[1]
        # toolbarHeight = self.winfo_height()
        # return toolbarY + toolbarHeight
        return self.menuXY()[1]

    def invalidatePopupMenu(self):
        """Détruit le menu en cache pour permettre sa reconstruction."""
        menu = self.__menu
        self.__menu = None

        if menu is not None:
            try:
                menu.destroy()
            except tk.TclError:
                pass

    def createPopupMenu(self):
        """Construit le menu contextuel propre à la commande."""
        raise NotImplementedError  # pragma: no cover

    # def create_popup_menu(self):
    #     """
    #     Méthode abstraite (non implémentée) à surcharger.
    #
    #     Cette méthode DOIT être implémentée par la classe qui utilise
    #     ce mixin. Elle doit construire et retourner un objet tk.Menu.
    #     """
    #     raise NotImplementedError(
    #         "La classe héritière doit implémenter create_popup_menu()"
    #     )


class TkUtilsMixin:
    """Fournit des méthodes utilitaires Tkinter pour les classes de commandes."""

    # Si toutes vos classes (comme ViewerCommand, IOCommand, etc.)
    # finissent par hériter d'une classe mère commune appelée UICommand (ou UICommandTk),
    # c'est là qu'il faut les placer.
    # En les déclarant en @staticmethod,
    # vous pouvez même les appeler sans instance si besoin via UICommand.windowIsTextCtrl(w).

    # def windowIsTextCtrl(self, window):
    @staticmethod
    def windowIsTextCtrl(window) -> bool:
        """Vérifie si le widget est un champ de saisie de texte.

        Indique si le widget est un contrôle de saisie.
        """
        # return isinstance(window, (tk.Text, tk.Entry, ttk.Entry, tk.Spinbox))
        return isinstance(
            window,
            (
                tk.Text,
                tk.Entry,
                tk.Spinbox,
                ttk.Entry,
                ttk.Spinbox,
                ttk.Combobox,
            ),
        )
        # Attention : windowIsTextCtrl() identifie le type de widget,
        # mais ne garantit pas que celui-ci soit modifiable.
        # Les commandes Couper et Coller devront également
        # vérifier son état readonly ou disabled.

    # def findEditCtrl(self, window_with_focus):
    @staticmethod
    def findEditCtrl(window_with_focus):
        """Remonte l'arbre des widgets pour trouver un éditeur actif.

        Recherche un éditeur actif parmi les widgets parents.
        """
        current = window_with_focus
        # while current:
        while current is not None:
            try:
                # Vérifie si c'est un widget d'édition (selon votre implémentation)
                is_editing = getattr(current, "is_editing", None)
                # if hasattr(current, "is_editing") and current.is_editing():
                if callable(is_editing) and is_editing():
                    return current

                # parent_name = current.winfo_parent()
                # if not parent_name:
                #     break
                # current = current.nametowidget(parent_name)
                # L'utilisation de master évite de rechercher inutilement
                # le nom Tcl du parent avec winfo_parent() puis nametowidget()
                current = getattr(current, "master", None)
            except tk.TclError:
                return None

        return None
