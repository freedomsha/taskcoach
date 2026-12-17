# -*- coding: utf-8 -*-
"""
Vue des tâches pour Tkinter.
Basé sur le fichier task.py original de Task Coach.
"""

# Le fichier task.py est l'un des composants les plus importants de l'application, car il gère l'affichage principal des tâches. La conversion de wxPython vers Tkinter nécessite de remplacer plusieurs widgets clés et de recréer la logique de l'interface utilisateur.
#
# J'ai réécrit ce fichier pour qu'il utilise le widget ttk.Treeview de Tkinter, qui est une alternative moderne et performante au wx.ListCtrl et au wx.TreeCtrl. J'ai également inclus des classes de simulation pour les autres modules de l'application (domain, uicommand, refresher, etc.) afin que le code converti soit fonctionnel et exécutable en tant que démonstration.
#
# Le code ci-dessous est bien commenté pour que vous puissiez comprendre comment chaque partie de la logique originale a été adaptée.

# Le code que vous avez fourni pour la classe Taskviewer utilise déjà ttk.Treeview pour créer une vue en arborescence, ce qui est l'équivalent moderne de wx.TreeCtrl en Tkinter. Les deux méthodes wxpython que vous souhaitez intégrer à la classe sont déjà gérées, pour la plupart, par votre code Tkinter existant.
#
# Voici comment adapter ces méthodes et où les intégrer dans votre classe Taskviewer existante :
#
#     createWidget : La méthode createWidget de wxpython est obsolète. Sa fonctionnalité principale a été intégrée directement dans le constructeur __init__ de votre classe Taskviewer en utilisant ttk.Treeview. Les éléments tels que la création du widget TreeListCtrl, l'assignation des colonnes, et la liaison des événements (comme le tri par colonne) sont déjà présents dans votre code. Les menus contextuels, la gestion du glisser-déposer, et l'édition de libellés sont des fonctionnalités qui doivent être ajoutées séparément en utilisant les événements et méthodes de ttk.Treeview.
#
#     isTreeViewer : La méthode isTreeViewer de wxpython est utilisée pour déterminer le mode d'affichage, soit arborescence, soit liste. Votre code Tkinter gère déjà ce comportement en utilisant l'attribut self.__viewMode dans le constructeur et en définissant les colonnes par défaut. Vous pouvez créer une nouvelle méthode appelée isTreeMode pour encapsuler cette logique.

# L'erreur que vous rencontrez, TypeError: Can't instantiate abstract class Taskviewer without an implementation for abstract methods..., indique que la classe Taskviewer est une classe abstraite qui ne peut pas être instanciée directement car elle hérite de méthodes abstraites de sa classe parente, Viewer, sans les implémenter.
#
# Explication de l'erreur
#
# Une classe abstraite est une classe qui est censée servir de modèle pour d'autres classes. Elle contient des méthodes abstraites, qui sont des méthodes déclarées mais non implémentées. Les classes enfants qui héritent d'une classe abstraite doivent obligatoirement fournir une implémentation concrète pour ces méthodes.
#
# Votre trace d'erreur montre que les méthodes suivantes sont manquantes dans votre classe Taskviewer :
#
#     bitmap
#
#     isShowingAttachments
#
#     isShowingCategories
#
#     isShowingEffort
#
#     isShowingNotes
#
#     isShowingTasks
#
#     isTreeViewer
#
#     isViewerContainer
#
# Ces méthodes sont définies comme abstraites dans la classe Viewer ou dans une de ses classes parentes, et votre implémentation de Taskviewer doit les définir.
#
# Correction
#
# Pour corriger cette erreur, vous devez ajouter les méthodes manquantes à la classe Taskviewer dans le fichier task.py. Étant donné que ces méthodes sont probablement des indicateurs de l'état du visualiseur, elles peuvent être implémentées de manière simple, en retournant une valeur booléenne (True ou False) par défaut ou une valeur None.
#
# Voici les modifications à apporter au fichier task.py en s'appuyant sur les méthodes manquantes de base.py (votre classe Viewer et ViewerContainer).
#
#     Ouvrez le fichier task.py.
#
#     Modifiez la classe Taskviewer pour inclure les méthodes manquantes.
# En ajoutant ces méthodes, vous fournissez les implémentations que la classe abstraite attend, ce qui résoudra l'erreur TypeError. Vous remarquerez que certaines méthodes comme isTreeViewer et isTreeMode sont très similaires ; vous pouvez les faire pointer vers la même logique pour éviter la redondance. La plupart des autres méthodes peuvent simplement retourner True ou False selon leur comportement par défaut dans votre application.
# Explication de l'Erreur
#
# L'erreur TypeError: ViewerContainer.__init__() missing 2 required positional arguments se produit car Taskviewer, en héritant de ViewerContainer, tente d'appeler son constructeur (__init__) sans lui fournir les arguments parent_widget et settings. Le super().__init__ dans Taskviewer essaye d'initialiser ViewerContainer comme une classe de base, ce qui est une erreur de conception.
#
# La structure correcte doit être la suivante :
#
#     MainWindow contient une instance de ViewerContainer.
#
#     ViewerContainer contient des instances de différents visualiseurs, comme Taskviewer.
#
#     Taskviewer doit hériter d'une classe de base de visualiseur (probablement Viewer ou ViewerWithColumns), mais pas de ViewerContainer.
#
# Correction des Fichiers
#
# Pour corriger ce problème, vous devez annuler la modification que j'ai suggérée précédemment et revenir à la bonne hiérarchie.
#
#     Dans task.py : Assurez-vous que la classe Taskviewer n'hérite pas de ViewerContainer. Elle doit hériter de sa classe de base correcte, qui semble être Viewer (ou potentiellement Viewer et d'autres mixins, comme dans le code original).
#
#     Dans factory.py : La logique dans factory.py est correcte. C'est elle qui est responsable de créer une instance de ViewerContainer et d'y ajouter une instance de Taskviewer. C'est le rôle du factory de s'occuper de cette composition.

# Voici le fichier tasktk.py complet et converti pour Tkinter ! J'ai effectué les principales modifications suivantes :
# Principales conversions :
#
# Imports mis à jour : Tous les imports utilisent maintenant les modules Tkinter convertis (basetk, inplace_editortk, mixintk, refreshertk)
# Gestion des erreurs robuste : Ajout de try/except pour gérer les modules non encore convertis
# Événements Tkinter : Remplacement des événements wx par leurs équivalents Tkinter (<<TreeBeginEdit>>, <<TreeEndEdit>>, etc.)
# Widget principal : Utilisation de itemctrltk.TreeListCtrl avec fallback sur ttk.Treeview
# Méthodes de rendu : Toutes les méthodes de rendu des colonnes sont implémentées
# Callbacks d'édition : Toutes les méthodes de callback pour l'édition des colonnes
# Support complet des colonnes :
#
# Colonnes de dates (plannedStartDateTime, dueDateTime, etc.)
# Colonnes de budget (budget, timeSpent, budgetLeft)
# Colonnes financières (hourlyFee, fixedFee, revenue)
# Colonnes diverses (priority, percentageComplete, etc.)
#
#
# Gestion des modes : Support du mode arbre/liste avec isTreeViewer()
# Menus contextuels : Création des menus pour les tâches et les colonnes
# Code de démonstration : Exemple fonctionnel à la fin du fichier
#
# Le fichier est maintenant prêt à être intégré dans votre application Tkinter. Notez que certains modules comme dialog.editor.TaskEditor devront être adaptés séparément.

# J'ai mis à jour tasktk.py avec:
#
import ast
import logging
import math
import tkinter as tk
# import tkinterdnd2
# from tkinterdnd2 import *
# from tkinterdnd2 import *
from tkinter import ttk, messagebox
from typing import Any, Callable, Dict, List, Optional, Set, Type

from pubsub import pub

# Imports TaskCoach
from taskcoachlib import operating_system
from taskcoachlib import command, domain, render
from taskcoachlib.domain import task  # as task_module
from taskcoachlib.domain import date

# from taskcoachlib.guitk.mainwindowtk import MainWindow
from taskcoachlib.guitk import artprovidertk
from taskcoachlib.i18n import _

# Imports Tkinter convertis
from taskcoachlib.guitk import dialog

# from taskcoachlib.guitk.dialog import editor
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand

# import taskcoachlib.guitk.menutk
from taskcoachlib.guitk import menutk
from taskcoachlib.guitk.viewer import basetk
from taskcoachlib.guitk.viewer import inplace_editortk
from taskcoachlib.guitk.viewer import mixintk
from taskcoachlib.guitk.viewer import refreshertk
from taskcoachlib import widgetstk
from taskcoachlib.widgetstk import itemctrltk, treectrltk, calendarwidgettk
from taskcoachlib.widgetstk.treectrltk import TreeListCtrl, CheckTreeCtrl

# from taskcoachlib.gui.viewer import TaskViewer, ViewerContainer
from taskcoachlib.guitk.viewer.basetk import Viewer, SortableViewerWithColumns
from taskcoachlib.guitk.viewer.mixintk import (
    SortableViewerForTasksMixin,
    AttachmentDropTargetMixin,
    NoteColumnMixin,
    AttachmentColumnMixin,
)

# try:
from taskcoachlib.config import settings

# Imports pour les widgets non encore convertis (à adapter progressivement)
from taskcoachlib.thirdparty.tkScheduler.tkSchedulerConstants import (
    SCHEDULER_TODAY,
)
from taskcoachlib.thirdparty.tkScheduler.tkDrawer import tkBaseDrawer
from taskcoachlib.thirdparty import tkdatetimectrl as sdtc
from taskcoachlib.widgetstk.calendarconfigtk import CalendarConfigDialog
from taskcoachlib.widgetstk.hcalendarconfigtk import (
    HierarchicalCalendarConfigDialog,
)
from taskcoachlib.widgetstk.squaremaptk import SquareMap  # TODO à convertir
from taskcoachlib.widgetstk.timelinetk import TimelineTk

# except ImportError:
#     # Fallback si les modules ne sont pas disponibles
#     wxSCHEDULER_TODAY = None
#     wxFancyDrawer = None
#     sdtc = None
#     CalendarConfigDialog = None
#     HierarchicalCalendarConfigDialog = None


log = logging.getLogger(__name__)
# log.warning(TaskViewer.__mro__)
# taskcoachlib.guitk.viewer.task:
# (<class 'taskcoachlib.gui.viewer.task.TaskViewer'>,
# <class 'taskcoachlib.gui.viewer.mixin.AttachmentDropTargetMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.SortableViewerForTasksMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.ManualOrderingMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.SortableViewerForCategorizablesMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.NoteColumnMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.AttachmentColumnMixin'>,
# <class 'taskcoachlib.gui.viewer.base.SortableViewerWithColumns'>,
# <class 'taskcoachlib.gui.viewer.mixin.SortableViewerMixin'>,
# <class 'taskcoachlib.gui.viewer.base.ViewerWithColumns'>,
# <class 'taskcoachlib.gui.viewer.task.BaseTaskTreeViewer'>,
# <class 'taskcoachlib.gui.viewer.task.BaseTaskViewer'>,
# <class 'taskcoachlib.gui.viewer.mixin.SearchableViewerMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.FilterableViewerForTasksMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.FilterableViewerForCategorizablesMixin'>,
# <class 'taskcoachlib.gui.viewer.mixin.FilterableViewerMixin'>,
# <class 'taskcoachlib.gui.viewer.base.CategorizableViewerMixin'>,
# <class 'taskcoachlib.gui.viewer.base.WithAttachmentsViewerMixin'>,
# <class 'taskcoachlib.gui.viewer.base.TreeViewer'>,
# <class 'taskcoachlib.gui.viewer.base.Viewer'>,
# <class 'wx._core.Panel'>,
# <class 'wx._core.Window'>,
# <class 'wx._core.WindowBase'>,
# <class 'wx._core.EvtHandler'>,
# <class 'wx._core.Object'>,
# <class 'wx._core.Trackable'>,
# <class 'sip.wrapper'>,
# <class 'sip.simplewrapper'>,
# <class 'taskcoachlib.patterns.observer.Observer'>,
# <class 'object'>)


# --- SIMULATIONS DE MODULES POUR LA DÉMONSTRATION ---
# # Dans votre code, vous importeriez les modules réels.
# def _(text: str) -> str:
#     return text


# class settings:
#     def __init__(self):
#         self._data: Dict[str, Any] = {
#             "taskviewer": {
#                 "columns": "subject,duedate,priority",
#                 "viewmode": "tree"
#             }
#         }
#
#     def get(self, section: str, option: str) -> str:
#         return self._data.get(section, {}).get(option, "")
#
#     def getboolean(self, section: str, option: str) -> bool:
#         return self.get(section, option).lower() in ('true', '1', 't', 'y', 'yes')


# class domain:
#     class date:
#         def __init__(self, value: Any):
#             self.value = value
#         def __str__(self) -> str:
#             return str(self.value)
#
#     class task:
#         def __init__(self, subject: str, duedate: Any, priority: int, get_domain_children: Optional[List['domain.task']] = None):
#             self.subject = subject
#             self.duedate = duedate
#             self.priority = priority
#             self._children = get_domain_children if get_domain_children else []
#             self.is_completed = False
#
#         def get_domain_children(self) -> List['domain.task']:
#             return self._children
#
#         def isCompleted(self) -> bool:
#             return self.is_completed
#
#         def get_parent(self) -> Optional['domain.task']:
#             return None # Simplification pour la démo


# class uicommand:
#     class UICommand:
#         def __init__(self, value: str, menuText: str, helpText: str):
#             self.value = value
#             self.menuText = menuText
#             self.helpText = helpText
#
#     class UICommandContainer:
#         def __init__(self):
#             self.commands = {}
#
#         def add(self, command: 'uicommand.UICommand'):
#             self.commands[command.value] = command


# class refresher:
#     class MinuteRefresher:
#         def __init__(self, viewer: Any, **kwargs: Any):
#             pass

#         def setTrackedItems(self, items: List[Any]):
#             pass


# class pubsub:
#     def __init__(self):
#         pass
#
#     def subscribe(self, listener: Callable, topic: str):
#         pass
#
#     def unsubscribe(self, listener: Callable, topic: str):
#         pass
#
#
# pub = pubsub()


# --- CLASSE CONVERTIE ---
# ============================================================================
# Classes de support
# ============================================================================


class DueDateTimeCtrl(inplace_editortk.DateTimeCtrl):
    """
    Contrôle de sélection de date et heure pour les dates d'échéance.

    Ce contrôle est utilisé pour définir ou modifier la date d'échéance d'une tâche
    en utilisant une sélection relative (par exemple, en fonction d'une autre date).
    """

    def __init__(self, parent, value, *, item=None, settings=None, **kwargs):
        kwargs["relative"] = True
        try:
            kwargs["startDateTime"] = item.plannedStartDateTime() if item is not None else date.DateTime()
        except AttributeError:
            kwargs["startDateTime"] = date.DateTime()
        super().__init__(parent, value, item=item, settings=settings, **kwargs)
        # sdtc.EVT_TIME_CHOICES_CHANGE(self._date_time_ctrl, self.OnChoicesChange) # À adapter car sdtc n'a pas été converti
        # self._dateTimeCtrl.LoadChoices(item.GetData().settings.get("feature", "sdtcspans")) # À adapter
        # # Gestion des événements de changement de choix (si sdtc est disponible)
        # if sdtc is not None and hasattr(self, '_date_time_ctrl'):
        #     try:
        #         self._date_time_ctrl.bind("<<ChoicesChange>>", self.OnChoicesChange)
        #         if hasattr(item, 'settings'):
        #             self._date_time_ctrl.LoadChoices(
        #                 item.settings.get("feature", "sdtcspans")
        #             )
        #     except Exception as e:
        #         log.warning(f"Impossible de lier les événements de choix: {e}")

    # def OnChoicesChange(self, event): # À adapter
    #     self.item.settings.settext("feature", "sdtcspans", event.GetValue()) # .GetData() supprimé car non trouvé
    def OnChoicesChange(self, event):
        """Gère les événements de changement de sélection dans le contrôle de choix."""
        try:
            if hasattr(self.item, "settings"):
                self.item.settings.settext(
                    "feature", "sdtcspans", event.widget.get()
                )
        except Exception as e:
            log.warning(f"Erreur lors du changement de choix: {e}")


class TaskViewerStatusMessages(object):
    """
    Génère les messages de statut affichés dans le visualiseur de tâches.

    Ces messages incluent le nombre de tâches sélectionnées, visibles, totales
    ainsi que le nombre de tâches en retard, inactives, ou terminées.
    """

    template1 = _("Tasks: %d selected, %d visible, %d total")
    template2 = _("Status: %d overdue, %d late, %d inactive, %d completed")

    def __init__(self, viewer):
        super().__init__()
        self.__viewer = viewer
        self.__presentation = viewer.presentation()

    def __call__(self):
        """Retourne les messages de statut formatés."""
        try:
            count = self.__presentation.observable(
                recursive=True
            ).nrOfTasksPerStatus()
            return (
                self.template1
                % (
                    len(self.__viewer.curselection()),
                    self.__viewer.nrOfVisibleTasks(),
                    self.__presentation.originalLength(),
                ),
                self.template2
                % (
                    count[task.status.overdue],
                    count[task.status.late],
                    count[task.status.inactive],
                    count[task.status.completed],
                ),
            )
        except Exception as e:
            log.error(
                f"TaskViewerStatusMessages.__call__ : Erreur lors de la génération des messages de statut: {e}"
            )
            return "", ""


# ============================================================================
# Visualiseurs de base
# ============================================================================


class BaseTaskViewer(
    mixintk.SearchableViewerMixin,
    mixintk.FilterableViewerForTasksMixin,
    basetk.CategorizableViewerMixin,
    basetk.WithAttachmentsViewerMixin,
    basetk.TreeViewer,
):
    """
    Visualiseur de base pour les visualiseurs de tâches.

    Cette classe gère la visualisation des tâches sous forme d'arborescence,
    et permet d'ajouter des filtres, des pièces jointes, et de rechercher
    des tâches spécifiques.
    """

    def __init__(self, *args, **kwargs):
        """Construit la présentation, puis inscrit les observateurs d'apparence."""
        self._task_balloon_after = None
        super().__init__(*args, **kwargs)
        self.__registerForAppearanceChanges()
        self._task_balloon_after = self.after_idle(self.__DisplayBalloon)

    def __DisplayBalloon(self):
        """Affiche l'aide sur les filtres tant que le viewer est vivant."""
        self._task_balloon_after = None
        if not self._detached:
            self._show_balloon('filtershiftclick', self.toolbar, _('Filters'),
                _('Shift-click on a filter tool to see only tasks belonging to the corresponding status'))
        # pass

    @staticmethod
    def to_tk_color(rgb):
        """Convertit un triplet ou quadruplet RGB(A) en couleur Tcl."""
        if rgb is None or isinstance(rgb, str):
            return rgb
        r, g, b = rgb[:3]
        return '#%02x%02x%02x' % (r, g, b)

    def __registerForAppearanceChanges(self):
        """
        Abonne le spectateur aux modifications de la police, de la couleur de premier plan,
        de la couleur d’arrière-plan et des paramètres d’icône pour divers états de tâche.
        """
        for appearance in ("font", "fgcolor", "bgcolor", "icon"):
            appearanceSettings = [
                f"settings.{appearance}.{setting}"
                for setting in (
                    "activetasks",
                    "inactivetasks",
                    "completedtasks",
                    "duesoontasks",
                    "overduetasks",
                    "latetasks",
                )
            ]
            for appearanceSetting in appearanceSettings:
                self._subscribe(
                    self.onAppearanceSettingChange, appearanceSetting
                )
        # Enregistrement des observateurs pour les changements d'attributs
        self.registerObserver(
            self.onAttributeChanged_Deprecated,
            eventType=task.Task.appearanceChangedEventType(),
        )
        self._subscribe(
            self.onAttributeChanged, task.Task.prerequisitesChangedEventType()
        )
        self._subscribe(self.refresh, "powermgt.on")

    def detach(self):
        """Annule l'aide différée, puis libère les abonnements de la base."""
        token = getattr(self, '_task_balloon_after', None)
        if token is not None:
            try:
                self.after_cancel(token)
            except tk.TclError:
                pass
            self._task_balloon_after = None
        super().detach()

    def _renderTimeSpent(self, *args, **kwargs):
        """
        Rend le temps passé sous forme décimale ou standard.
        """
        if self.settings.getboolean("feature", "decimaltime"):
            return render.timeSpentDecimal(*args, **kwargs)
        return render.timeSpent(*args, **kwargs)

    def onAppearanceSettingChange(self, value):
        """Actualise l'apparence sans recharger inutilement la barre d'outils."""
        if not self._detached:
            self.refresh()

    def domainObjectsToView(self):
        """
        Retourne les objets de domaine (tâches) à visualiser.
        """
        return self.taskFile.tasks()

    def isShowingTasks(self):
        """Indique que ce visualiseur affiche des tâches."""
        return True

    def createFilter(self, taskList):  # taskList ou presentation ?
        """
        Crée un filtre pour les tâches à visualiser.
        """
        tasks = domain.base.DeletedFilter(taskList)
        return super().createFilter(tasks)

    def nrOfVisibleTasks(self):
        """
        Retourne le nombre de tâches visibles.
        """
        return len(self.presentation())

    def statusMessages(self):
        """Calcule le statut à partir de la présentation courante."""
        return TaskViewerStatusMessages(self)()


class BaseTaskTreeViewer(BaseTaskViewer):
    """
    Visualiseur de tâches sous forme d'arborescence avec rafraîchissement automatique.

    Ce visualiseur est conçu pour afficher les tâches sous forme d'arbre
    avec des rafraîchissements en temps réel toutes les secondes ou minutes.
    """

    defaultTitle = _("Tasks")
    defaultBitmap = "led_blue_icon"

    def __init__(self, *args, **kwargs):
        """Construit les rafraîchisseurs après l'initialisation du contrôle."""
        do_refresh = kwargs.pop('doRefresh', True)
        self.secondRefresher = self.minuteRefresher = None
        super().__init__(*args, **kwargs)
        if do_refresh:
            self.secondRefresher = refreshertk.SecondRefresher(
                self, task.Task.trackingChangedEventType())
            self.minuteRefresher = refreshertk.MinuteRefresher(self)

    def detach(self):
        """Arrête les horloges avant la libération de la présentation."""
        try:
            second = getattr(self, 'secondRefresher', None)
            minute = getattr(self, 'minuteRefresher', None)
            self.secondRefresher = self.minuteRefresher = None
            try:
                if second is not None:
                    second.removeInstance()
            finally:
                if minute is not None:
                    minute.stopClock()
        finally:
            super().detach()

    def newItemDialog(self, *args, **kwargs):
        """
        Ouvre une boîte de dialogue pour créer un nouvel élément (tâche ou sous-tâche).
        """
        kwargs["categories"] = self.taskFile.categories().filteredCategories()
        return super().newItemDialog(*args, **kwargs)

    def editItemDialog(self, items, bitmap, columnName='', items_are_new=False):
        """Route les tâches et les efforts vers leurs éditeurs respectifs."""
        items = list(items)
        if not items:
            return None
        if all(isinstance(item, task.Task) for item in items):
            return super().editItemDialog(items, bitmap, columnName=columnName,
                                          items_are_new=items_are_new)
        from taskcoachlib.guitk.dialog.editor import EffortEditor
        if all(isinstance(item, domain.effort.Effort) for item in items):
            return EffortEditor(self.winfo_toplevel(), items, self.settings,
                self.taskFile.efforts(), self.taskFile, bitmap=bitmap,
                items_are_new=items_are_new)
        raise TypeError('Sélection hétérogène de tâches et efforts')
            # pass

    def itemEditorClass(self):
        """Retourne la classe d'éditeur pour les tâches."""
        from taskcoachlib.guitk.dialog.editor import TaskEditor

        try:
            # return dialog.editor.TaskEditor
            return TaskEditor
        except AttributeError:
            log.warning(
                "BaseTaskTreeViewer.itemEditorClass : TaskEditor non disponible"
            )
            return None

    def newItemCommandClass(self):
        """Retourne la classe de commande pour créer une nouvelle tâche."""
        return command.NewTaskCommand

    def newSubItemCommandClass(self):
        """Retourne la classe de commande pour créer une sous-tâche."""
        return command.NewSubTaskCommand

    def newSubItemCommand(self):
        """Crée une commande pour créer une sous-tâche avec les paramètres appropriés."""
        kwargs = dict()
        if self.__shouldPresetPlannedStartDateTime():
            kwargs["plannedStartDateTime"] = (
                task.Task.suggestedPlannedStartDateTime()
            )
        if self.__shouldPresetDueDateTime():
            kwargs["dueDateTime"] = task.Task.suggestedDueDateTime()
        if self.__shouldPresetActualStartDateTime():
            kwargs["actualStartDateTime"] = (
                task.Task.suggestedActualStartDateTime()
            )
        if self.__shouldPresetCompletionDateTime():
            kwargs["completionDateTime"] = (
                task.Task.suggestedCompletionDateTime()
            )
        if self.__shouldPresetReminderDateTime():
            kwargs["reminder"] = task.Task.suggestedReminderDateTime()

        return self.newSubItemCommandClass()(
            self.presentation(), self.curselection(), **kwargs
        )

    def __shouldPresetPlannedStartDateTime(self):
        """Vérifie si la date de début planifiée doit être pré-remplie."""
        return self.settings.get(
            "view", "defaultplannedstartdatetime"
        ).startswith("preset")

    def __shouldPresetDueDateTime(self):
        """Vérifie si la date d'échéance doit être pré-remplie."""
        return self.settings.get("view", "defaultduedatetime").startswith(
            "preset"
        )

    def __shouldPresetActualStartDateTime(self):
        """Vérifie si la date de début réelle doit être pré-remplie."""
        return self.settings.get(
            "view", "defaultactualstartdatetime"
        ).startswith("preset")

    def __shouldPresetCompletionDateTime(self):
        """Vérifie si la date d'achèvement doit être pré-remplie."""
        return self.settings.get(
            "view", "defaultcompletiondatetime"
        ).startswith("preset")

    def __shouldPresetReminderDateTime(self):
        """Vérifie si la date de rappel doit être pré-remplie."""
        return self.settings.get("view", "defaultreminderdatetime").startswith(
            "preset"
        )

    def deleteItemCommand(self):
        """Crée une commande pour supprimer les éléments sélectionnés."""
        return command.DeleteTaskCommand(
            self.presentation(),
            self.curselection(),
            shadow=self.settings.getboolean("feature", "syncml"),
        )

    def createTaskPopupMenu(self):
        """Construit le menu métier, sans supposer la présence de TkinterDnD."""
        return menutk.TaskPopupMenu(
            parent=self,
            settings=self.settings,
            tasks=self.presentation(),
            efforts=self.taskFile.efforts(),
            categories=self.taskFile.categories(),
            taskViewer=self,
            parent_window=self.winfo_toplevel()
        )

    def createCreationToolBarUICommands(self):
        """
        Crée des commandes UI pour la barre d'outil.
        """
        return (
            uicommand.TaskNew(
                taskList=self.presentation(), settings=self.settings
            ),
            uicommand.NewSubItem(viewer=self),
            uicommand.TaskNewFromTemplateButton(
                taskList=self.presentation(),
                settings=self.settings,
                bitmap="newtmpl",
            ),
        ) + super().createCreationToolBarUICommands()

    def createActionToolBarUICommands(self):
        """
        Crée des commandes UI pour la barre d'outil.
        """
        uiCommands = (
            uicommand.AddNote(settings=self.settings, viewer=self),
            uicommand.TaskMarkInactive(settings=self.settings, viewer=self),
            uicommand.TaskMarkActive(settings=self.settings, viewer=self),
            uicommand.TaskMarkCompleted(settings=self.settings, viewer=self),
        )
        uiCommands += (
            None,
            uicommand.EffortStart(viewer=self, taskList=self.taskFile.tasks()),
            uicommand.EffortStop(
                viewer=self,
                effortList=self.taskFile.efforts(),
                taskList=self.taskFile.tasks(),
            ),
        )
        return uiCommands + super().createActionToolBarUICommands()

    def createModeToolBarUICommands(self):
        """Crée des commandes UI pour la barre d'outils (modes)."""
        hideUICommands = tuple(
            [
                uicommand.ViewerHideTasks(
                    taskStatus=status, settings=self.settings, viewer=self
                )
                for status in task.Task.possibleStatuses()
            ]
        )
        otherModeUICommands = super().createModeToolBarUICommands()
        separator = (None,) if otherModeUICommands else ()
        return hideUICommands + separator + otherModeUICommands

    def icon(self, item, isSelected=False):
        bitmap = self.iconName(item, isSelected)
        return artprovidertk.ArtProviderTk().GetIcon(bitmap, "ART_MENU", (16, 16))
        # return None

    def iconName(self, item, isSelected):
        """Retourne le nom de l'icône pour un élément."""
        return (
            item.selectedIcon(recursive=True)
            if isSelected
            else item.icon(recursive=True)
        )

    def getItemTooltipData(self, task_item):
        """Récupère les données pour l'info-bulle d'un élément."""
        log.debug(
            f"BaseTaskTreeViewer.getItemTooltipData : task={self.getItemText(task_item)}"
        )
        result = [
            (
                self.iconName(task_item, task_item in self.curselection()),
                [self.getItemText(task_item)],
            )
        ]
        if task_item.notes():
            result.append(
                (
                    "note_icon",
                    sorted([note.subject() for note in task_item.notes()]),
                )
            )
        if task_item.attachments():
            result.append(
                (
                    "paperclip_icon",
                    sorted(
                        [
                            str(attachment)
                            for attachment in task_item.attachments()
                        ]
                    ),
                )
            )
        return result + super().getItemTooltipData(task_item)

    def label(self, task_item):
        """Retourne le libellé d'un élément."""
        return self.getItemText(task_item)

    def getSupportedPasteTypes(self):
        """Une vue de tâches accepte uniquement des tâches au collage."""
        return (task.Task,)

    def onEdit(self, item):
        """Édite l'objet métier activé, même si la sélection est différée."""
        if item is not None:
            editor = self.editItemDialog([item], bitmap='edit')
            if editor is not None:
                editor.show()
            return editor


class RootNode(object):
    """
    Classe de base pour représenter la racine d'une arborescence de tâches.
    """

    def __init__(self, tasks):
        log.debug(f"RootNode : Initialise la racine avec les tâches {tasks}.")
        self.tasks = tasks

    def subject(self):
        """
        Retourne une chaîne vide (aucun sujet pour la racine).
        """
        return ""

    # def children(self, recursive=False) -> list:
    def get_tree_children(self, recursive=False):
        """Retourne une liste indépendante de la présentation et de ses racines."""
        return list(self.tasks) if recursive else list(self.tasks.rootItems())

    def foregroundColor(self, *args, **kwargs):
        """
        Retourne la couleur de premier plan.
        """
        return None

    def backgroundColor(self, *args, **kwargs):
        """
        Retourne la couleur d'arrière-plan.
        """
        return None

    def font(self, *args, **kwargs):
        """
        Retourne la police à utiliser pour afficher la tâche.
        """
        return None

    def completed(self, *args, **kwargs):
        """
        Indique si une tâche est terminée.
        """
        return False

    late = dueSoon = inactive = overdue = isBeingTracked = completed


class SquareMapRootNode(RootNode):
    """
    Classe représentant la racine d'une carte carrée des tâches.
    """

    def __getattr__(self, attr):
        """Agrège une grandeur connue, avec un zéro local correctement typé."""
        if attr not in ('budget', 'budgetLeft', 'timeSpent', 'fixedFee', 'revenue', 'priority'):
            raise AttributeError(attr)
        zero = date.TimeDelta() if attr in ('budget', 'budgetLeft', 'timeSpent') else 0
        def getTaskAttribute(recursive=True):
            if not recursive:
                return zero
            return max(sum((getattr(item, attr)(recursive=True)
                            for item in self.get_tree_children()), zero), zero)
        return getTaskAttribute


class TimelineRootNode(RootNode):
    """
    Classe représentant la racine de l'arborescence dans une vue chronologique des tâches.
    """

    # def children(self, recursive=False):
    def get_tree_children(self, recursive=False):
        # children = super().children(recursive)
        the_children = super().get_tree_children(recursive)
        # children.sort(key=lambda task_: task_.plannedStartDateTime())
        the_children.sort(key=lambda task_: task_.plannedStartDateTime())
        # return children
        return the_children

    def parallel_children(self, recursive=False):
        # return self.children(recursive)
        return self.get_tree_children(recursive)

    def sequential_children(self):
        return []

    def plannedStartDateTime(self, recursive=False):
        plannedStartDateTimes = [
            item.plannedStartDateTime(recursive=True)
            for item in self.parallel_children()
        ]
        plannedStartDateTimes = [
            dt for dt in plannedStartDateTimes if dt != date.DateTime()
        ]
        if not plannedStartDateTimes:
            plannedStartDateTimes.append(date.Now())
        return min(plannedStartDateTimes)

    def dueDateTime(self, recursive=False):
        dueDateTimes = [
            item.dueDateTime(recursive=True)
            for item in self.parallel_children()
        ]
        dueDateTimes = [dt for dt in dueDateTimes if dt != date.DateTime()]
        if not dueDateTimes:
            dueDateTimes.append(date.Tomorrow())
        return max(dueDateTimes)


class TimelineViewer(BaseTaskTreeViewer):
    # class TimelineViewer(basetk.ViewerWithColumns):
    """
    Visualiseur de la chronologie des tâches.
    """
    defaultTitle = _("Timeline")
    defaultBitmap = "timelineviewer"

    # def __init__(self, *args, **kwargs):
    def __init__(self, parent, task_file, settings, **kwargs):
        log.debug("TimelineViewer.__init__ : Initialisation.")
        self.__task_file = task_file
        self.__settings = settings
        kwargs.setdefault("settingsSection", "timelineviewer")
        # super().__init__(*args, **kwargs)
        super().__init__(parent, task_file, settings, **kwargs)
        self._widget_parent = parent
        for eventType in (
            task.Task.subjectChangedEventType(),
            task.Task.plannedStartDateTimeChangedEventType(),
            task.Task.dueDateTimeChangedEventType(),
            task.Task.completionDateTimeChangedEventType(),
        ):
            if eventType.startswith("pubsub"):
                self._subscribe(self.onAttributeChanged, eventType)
            else:
                self.registerObserver(
                    self.onAttributeChanged_Deprecated, eventType
                )
        log.debug("TimelineViewer.__init__ : Initialisé.")

    # def createWidget(self):
    def createWidget(self, parent):
        """Construit directement le Canvas, dans le parent fourni par basetk."""
        self.rootNode = TimelineRootNode(self.presentation())
        popup = self.createTaskPopupMenu()
        self._popupMenus.append(popup)
        return TimelineTk(parent, self.rootNode, self.onSelect,
                          self.onEdit, popup, adapter=self)

    def onEdit(self, item):
        """Édite directement la tâche ou l'effort activé."""
        return super().onEdit(item)

        # return self.timeline_widget.curselection()
        # TODO : Pourquoi self.widget est NoneType  ?
        # return None

    def bounds(self, item):
        """Calcule l'intervalle de l'objet et de ses descendants datés."""
        times = [self._raw_start(item), self._raw_stop(item)]
        if isinstance(item, RootNode):
            children = item.get_tree_children()
        elif isinstance(item, task.Task):
            children = [child for child in item.children() if child in self.presentation()]
            children += list(item.efforts())
        else:
            children = []
        for child in children:
            times.extend(self.bounds(child))
        times = [value for value in times if value is not None]
        return (min(times), max(times)) if times else ()

    def start(self, item, recursive=False):
        """Retourne le début disponible, ou celui des descendants."""
        bounds = self.bounds(item)
        return bounds[0] if bounds else None

    def stop(self, item, recursive=False):
        """Retourne la fin disponible, au minimum après le début."""
        bounds = self.bounds(item)
        return max(bounds[1], bounds[0] + 1/1440) if bounds else None

    def sequential_children(self, item):
        """Retourne les efforts dont l'intervalle peut être représenté."""
        return [effort for effort in item.efforts() if self.bounds(effort)] if isinstance(item, task.Task) else []

    def parallel_children(self, item, recursive=False):
        """Retourne les tâches datées et filtrées dans l'ordre chronologique."""
        if isinstance(item, RootNode):
            children = item.get_tree_children(recursive)
        elif isinstance(item, task.Task):
            children = item.children(recursive=recursive)
        else:
            return []
        return sorted((child for child in children if child in self.presentation()
                       and self.bounds(child)), key=lambda child: child.plannedStartDateTime())

    def foreground_color(self, item, depth=0):
        return item.foregroundColor(recursive=True)

    def background_color(self, item, depth=0):
        return item.backgroundColor(recursive=True)

    def font(self, item, depth=0):
        return item.font(recursive=True)

    def icon(self, item, isSelected=False):
        bitmap = self.iconName(item, isSelected)
        # return wx.ArtProvider.GetIcon(bitmap, wx.ART_MENU, (16, 16)) # À adapter
        return None

    def now(self):
        """Position du moment présent dans la même unité que les tâches."""
        return self._ordinal(date.Now())

    def nowlabel(self):
        return _("Now")

    def getItemTooltipData(self, item):
        if isinstance(item, task.Task):
            result = super().getItemTooltipData(item)
        else:
            result = [
                (
                    None,
                    [
                        render.dateTimePeriod(
                            item.getStart(), item.getStop(), humanReadable=True
                        )
                    ],
                )
            ]
            if item.description():
                result.append(
                    (
                        None,
                        [
                            line.rstrip("\n")
                            for line in item.description().split("\n")
                        ],
                    )
                )
        return result


    def isShowingAttachments(self) -> bool:
        return False

    def isShowingCategories(self) -> bool:
        return False

    def isShowingEffort(self) -> bool:
        return False

    def isShowingNotes(self) -> bool:
        return False

    def isShowingTasks(self) -> bool:
        return True

    def isTreeViewer(self):
        """Conserve les ancêtres et le filtrage hiérarchique des tâches."""
        return True

    def isViewerContainer(self) -> bool:
        return False

    @staticmethod
    def _ordinal(value):
        """Conserve l'heure dans la coordonnée temporelle exprimée en jours."""
        if value is None or value == date.DateTime():
            return None
        return value.toordinal() + (value.hour*3600 + value.minute*60 + value.second)/86400

    def _raw_start(self, item):
        getter = getattr(item, 'plannedStartDateTime', None)
        return self._ordinal(getter() if callable(getter) else item.getStart())

    def _raw_stop(self, item):
        getter = getattr(item, 'dueDateTime', None)
        if callable(getter):
            value = item.completionDateTime() if item.completed() else getter()
        else:
            value = item.getStop() or date.Now()
        return self._ordinal(value)

    def label(self, item):
        """Libellé compatible avec les tâches et les efforts de la chronologie."""
        if isinstance(item, task.Task):
            return item.subject()
        if isinstance(item, RootNode):
            return item.subject()
        return render.dateTimePeriod(item.getStart(), item.getStop(), humanReadable=True)

    def updateSelection(self, sendViewerStatusEvent=True):
        """Utilise le cache général plutôt que l'index de fratrie d'un Treeview."""
        basetk.Viewer.updateSelection(self, sendViewerStatusEvent=sendViewerStatusEvent)

    def select(self, items):
        """Sélectionne les tâches ou efforts directement dans le Canvas."""
        basetk.Viewer.select(self, items)

    def curselection(self, forceUpdate=False):
        """Retourne les objets réels du Canvas, y compris les efforts."""
        if not self._widget_is_available(self.widget):
            return []
        if forceUpdate:
            self.updateSelection(sendViewerStatusEvent=False)
        return list(self.widget.curselection())

    minimum_span = 1/24  # une heure en coordonnées exprimées en jours


class SquareTaskViewer(BaseTaskTreeViewer):
    """
    Visualiseur des tâches sous forme de carte carrée.
    """

    defaultTitle = _("Task square map")
    defaultBitmap = "squaremapviewer"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settingsSection", "squaretaskviewer")
        self.__orderBy = "revenue"
        self.__transformTaskAttribute = lambda x: x
        self.__zero = 0
        self.renderer = dict(
            budget=render.budget,
            timeSpent=self._renderTimeSpent,
            fixedFee=render.monetaryAmount,
            revenue=render.monetaryAmount,
            priority=render.priority,
        )
        super().__init__(*args, **kwargs)
        # sortKeys = ast.literal_eval(self.settings.get(self.settingsSection(), "sortby"))
        raw_sortby = self.settings.get(  # Récupère le paramètre d'affichage enregistré.
            self.settingsSection(), "sortby"  # Indique la section et le nom du paramètre.
        )
        # orderBy = sortKeys[0] if sortKeys else "budget"
        choice = self._normalize_order_by(raw_sortby)  # Vérifie et normalise le critère.
        # self.orderBy(sortKeys[0] if sortKeys else "budget")
        self.orderBy(choice)  # Applique le critère valide.
        self._subscribe(
            self.on_order_by_changed,
            "settings.%s.sortby" % self.settingsSection(),
        )
        self.orderUICommand.setChoice(self.__orderBy)

        for eventType in (
            task.Task.subjectChangedEventType(),
            task.Task.dueDateTimeChangedEventType(),
            task.Task.plannedStartDateTimeChangedEventType(),
            task.Task.completionDateTimeChangedEventType(),
        ):
            if eventType.startswith("pubsub"):
                self._subscribe(self.onAttributeChanged, eventType)
            else:
                self.registerObserver(
                    self.onAttributeChanged_Deprecated, eventType
                )

    def curselectionIsInstanceOf(self, class_):
        """Teste les objets réellement sélectionnés."""
        return super().curselectionIsInstanceOf(class_)

    # def createWidget(self):
    def createWidget(self, parent):
        """Crée le SquareMap avec le viewer comme adaptateur métier."""
        popup = self.createTaskPopupMenu()
        self._popupMenus.append(popup)
        return SquareMap(parent, SquareMapRootNode(self.presentation()),
                         self.onSelect, self._editSquareSelection, popup, adapter=self)

    def createModeToolBarUICommands(self):
        self.orderUICommand = uicommand.SquareTaskViewerOrderChoice(
            viewer=self, settings=self.settings
        )
        return super().createModeToolBarUICommands() + (self.orderUICommand,)

    def hasModes(self):
        return True

    def getModeUICommands(self):
        return [_("Lay out tasks by"), None] + [
            uicommand.SquareTaskViewerOrderByOption(
                menuText=menuText,
                value=value,
                viewer=self,
                settings=self.settings,
            )
            for (menuText, value) in zip(
                uicommand.SquareTaskViewerOrderChoice.choiceLabels,
                uicommand.SquareTaskViewerOrderChoice.choiceData,
            )
        ]

    def on_order_by_changed(self, value):
        """Normalise le choix émis par les réglages (liste sérialisée ou nom).

        Met à jour le critère d'affichage après une modification des paramètres.

        Args:
            value (str | list | tuple) : Nouveau critère sélectionné.
        """
        # if isinstance(value, str) and value.startswith(('[', '(')):
        #     value = ast.literal_eval(value)
        # if isinstance(value, (tuple, list)):
        #     value = value[0] if value else 'budget'
        choice = self._normalize_order_by(value)  # Normalise le nouveau critère.
        # if value in self.renderer:
        #     self.orderBy(value)
        self.orderBy(choice)

    def orderBy(self, choice):
        if choice == self.__orderBy:
            return
        oldChoice = self.__orderBy
        self.__orderBy = choice
        try:
            oldEventType = getattr(
                task.Task, "%sChangedEventType" % oldChoice
            )()
        except AttributeError:
            oldEventType = "task.%s" % oldChoice
        if oldEventType.startswith("pubsub"):
            try:
                self._unsubscribe(self.onAttributeChanged, oldEventType)
            except pub.TopicNameError:
                pass  # Can happen on first call to orderBy
        else:
            self.removeObserver(
                self.onAttributeChanged_Deprecated, oldEventType
            )
        try:
            newEventType = getattr(task.Task, "%sChangedEventType" % choice)()
        except AttributeError:
            newEventType = "task.%s" % choice
        if newEventType.startswith("pubsub"):
            self._subscribe(self.onAttributeChanged, newEventType)
        else:
            self.registerObserver(
                self.onAttributeChanged_Deprecated, newEventType
            )
        if choice in ("budget", "timeSpent"):
            self.__transformTaskAttribute = (
                lambda timeSpent: timeSpent.milliseconds() // 1000
            )
            self.__zero = date.TimeDelta()
        else:
            self.__transformTaskAttribute = lambda x: x
            self.__zero = 0
        self.refresh()

    def _normalize_order_by(self, value):
        """
        Normalise le critère d'affichage enregistré dans les paramètres.

        Accepte une chaîne simple ou une liste/tuple sérialisée.
        Supprime le préfixe '-' éventuellement conservé dans un ancien réglage.
        Vérifie que le critère correspond à un attribut pris en charge.

        Args:
            value (str | list | tuple): Critère récupéré depuis les paramètres.

        Returns:
            str: Critère d'affichage valide.
        """
        if isinstance(value, str):  # Vérifie si le paramètre est une chaîne.
            try:  # Tente de décoder une éventuelle liste sérialisée.
                value = ast.literal_eval(value)  # Convertit la représentation Python.
            except (ValueError, SyntaxError):  # Le contenu n'est pas une expression Python valide.
                pass  # Conserve la chaîne telle quelle.

        if isinstance(value, (tuple, list)):  # Vérifie si le résultat est une collection.
            value = value[0] if value else "budget"  # Récupère le premier choix disponible.

        if isinstance(value, str):  # Vérifie que le critère est une chaîne.
            value = value.strip()  # Supprime les espaces inutiles.
            if value.startswith("-"):  # Détecte un ancien préfixe de tri décroissant.
                value = value[1:]  # Conserve le nom de l'attribut sans le préfixe.

        if value not in self.renderer:  # Vérifie que le critère existe dans les rendus.
            value = "budget"  # Utilise un critère valide par défaut.

        return value  # Retourne le critère normalisé.

    def curselection(self, forceUpdate=False):
        """Conserve le contrat de sélection de la base."""
        if not self._widget_is_available(self.widget):
            return []
        if forceUpdate:
            self.updateSelection(sendViewerStatusEvent=False)
        return list(self.widget.curselection())
        # return None

    def nrOfVisibleTasks(self):
        return len(
            [
                eachTask
                for eachTask in self.presentation()
                if getattr(eachTask, self.__orderBy)(recursive=True)
                > self.__zero
            ]
        )

    def overall(self, task_):
        return self.__transformTaskAttribute(
            max(getattr(task_, self.__orderBy)(recursive=True), self.__zero)
        )

    # def children_sum(self, children, parent):
    def children_sum(self, the_children, parent):
        children_sum = sum(
            (
                max(
                    getattr(child, self.__orderBy)(recursive=True), self.__zero
                )
                # for child in children
                for child in the_children
                if child in self.presentation()
            ),
            self.__zero,
        )
        return self.__transformTaskAttribute(max(children_sum, self.__zero))

    def empty(self, task_):
        overall = self.overall(task_)
        if overall:
            # children_sum = self.children_sum(self.children(task_), task_)
            children_sum = self.children_sum(
                self.get_tree_children(task_), task_
            )
            return max(
                self.__transformTaskAttribute(self.__zero),
                (overall - children_sum),
            ) / float(overall)
        return 0

    def getItemText(self, task_):
        """Affiche le sujet et la grandeur choisie."""
        text = super().getItemText(task_)
        value = self.render(getattr(task_, self.__orderBy)(recursive=False))
        # Le problème est que self.__orderBy contient -timeSpent sauf que
        # timeSpent n'est pas une méthode de la classe Task !
        return f'{text} ({value})' if value else text

    def value(self, task_, parent=None):
        return self.overall(task_)

    def foreground_color(self, task_, depth):
        return task_.foregroundColor(recursive=True)

    def background_color(self, task_, depth):
        """Convertit une couleur métier en chaîne utilisable par Canvas."""
        fallback = (255-(depth*3)%100, 255-(depth*2)%100, 255-(depth*3)%100)
        return self.to_tk_color(task_.backgroundColor(recursive=True) or fallback)

    def font(self, task_, depth):
        return task_.font(recursive=True)

    def icon(self, task_, isSelected):
        bitmap = self.iconName(task_, isSelected) or "led_blue_icon"
        # return wx.ArtProvider.GetIcon(bitmap, wx.ART_MENU, (16, 16)) # TODO : À adapter
        return None

    def render(self, value):
        return self.renderer[self.__orderBy](value)

    def _editSquareSelection(self, event=None):
        """Édite le nœud sélectionné plutôt que l'événement Tcl."""
        items = self.curselection(forceUpdate=True)
        if items:
            return self.onEdit(items[0])

    def get_tree_children(self, parent=None):
        """Résout la racine synthétique avant de déléguer au vrai modèle."""
        if isinstance(parent, RootNode):
            return parent.get_tree_children()
        return super().get_tree_children(parent)


# Parfait ! J'ai converti la classe HierarchicalCalendarViewer pour Tkinter avec les améliorations suivantes :
# Principales conversions effectuées :
#
# Imports mis à jour : Utilisation de mixintk au lieu de mixin
# Gestion des erreurs robuste : Try/except partout pour gérer les widgets non encore convertis
# Méthode reconfig() :
#
# Vérification de l'existence du widget avant configuration
# Gestion des erreurs pour chaque paramètre
#
#
# Méthode configure() :
#
# Remplacement de CentreOnParent() par transient()
# Remplacement de ShowModal() par wait_window()
# Fallback avec messagebox si le dialogue n'est pas disponible
#
#
# Méthode createWidget() :
#
# Tentative d'import du widget hcalendartk.HierarchicalCalendar
# Fallback intelligent avec 3 niveaux :
#
# Essai avec le widget personnalisé
# Essai avec tkcalendar.Calendar (module externe)
# Affichage d'un message si rien n'est disponible
#
#
#
#
# Méthode _on_date_selected() : Nouvelle méthode pour gérer la sélection de date dans le calendrier de substitution
# Méthodes onEdit() et onCreate() : Ajout de gestion d'erreurs avec messagebox
# Méthode GetPrintout() : Gestion gracieuse si l'impression n'est pas disponible
# Logging : Ajout de messages de log pour le débogage
class HierarchicalCalendarViewer(
    mixintk.AttachmentDropTargetMixin,
    mixintk.SortableViewerForTasksMixin,
    BaseTaskTreeViewer,
):
    """
    Visualiseur de calendrier hiérarchique.

    Affiche les tâches dans un calendrier hiérarchisé en fonction de leurs dates de début
    et d'échéance.

    Méthodes :
        createWidget (self) :
            Crée le widget du calendrier hiérarchique.
        onEdit (self, item) :
            Permet l'édition des tâches directement depuis la vue du calendrier.
        onCreate (self, dateTime, show=True) :
            Crée une nouvelle tâche à une date spécifique.
        atMidnight (self) :
            Rafraîchit le calendrier à minuit pour mettre à jour les dates.
    """

    defaultTitle = _("Hierarchical calendar")
    defaultBitmap = "calendar_icon"

    def __init__(self, *args, **kwargs):
        """Initialise le visualiseur de calendrier hiérarchique."""
        kwargs.setdefault("settingsSection", "hierarchicalcalendarviewer")
        super().__init__(*args, **kwargs)

        log.debug("HierarchicalCalendarViewer : Initialisation")

        # Enregistrement des observateurs pour les changements d'attributs
        for eventType in (
            task.Task.subjectChangedEventType(),
            task.Task.attachmentsChangedEventType(),
            task.Task.notesChangedEventType(),
            task.Task.trackingChangedEventType(),
            task.Task.percentageCompleteChangedEventType(),
        ):
            if eventType is not None and eventType.startswith("pubsub"):
                self._subscribe(self.onAttributeChanged, eventType)
            else:
                self.registerObserver(
                    self.onAttributeChanged_Deprecated, eventType
                )

        # Les dates sont traitées séparément car la mise en page peut changer
        for eventType in (
            task.Task.plannedStartDateTimeChangedEventType(),
            task.Task.dueDateTimeChangedEventType(),
            task.Task.completionDateTimeChangedEventType(),
        ):
            if eventType.startswith("pubsub"):
                self._subscribe(self.onLayoutAttributeChanged, eventType)
            else:
                self.registerObserver(
                    self.onLayoutAttributeChanged_Deprecated, eventType
                )

        # Configuration initiale
        self.reconfig()

        # Planification du rafraîchissement à minuit
        try:
            date.Scheduler().schedule_interval(self.atMidnight, days=1)
        except Exception as e:
            log.warning(
                f"Impossible de planifier le rafraîchissement à minuit: {e}"
            )

        log.debug("HierarchicalCalendarViewer : Initialisé")

    def reconfig(self):
        """Reconfigure le calendrier avec les paramètres actuels."""
        try:
            if hasattr(self, "widget") and self.widget:
                # Configuration du format du calendrier
                calendar_format = self.settings.getint(
                    self.settingsSection(), "calendarformat"
                )
                if hasattr(self.widget, "SetCalendarFormat"):
                    self.widget.SetCalendarFormat(calendar_format)

                # Configuration du format de l'en-tête
                header_format = self.settings.getint(
                    self.settingsSection(), "headerformat"
                )
                if hasattr(self.widget, "SetHeaderFormat"):
                    self.widget.SetHeaderFormat(header_format)

                # Configuration de l'affichage de "maintenant"
                draw_now = self.settings.getboolean(
                    self.settingsSection(), "drawnow"
                )
                if hasattr(self.widget, "SetDrawNow"):
                    self.widget.SetDrawNow(draw_now)

                # Configuration de la couleur du jour actuel
                today_color_str = self.settings.get(
                    self.settingsSection(), "todaycolor"
                )
                if today_color_str and hasattr(self.widget, "SetTodayColor"):
                    try:
                        today_color = list(
                            map(int, today_color_str.split(","))
                        )
                        self.widget.SetTodayColor(today_color)
                    except (ValueError, AttributeError) as e:
                        log.warning(f"Couleur du jour invalide: {e}")
        except Exception as e:
            log.error(f"Erreur lors de la reconfiguration du calendrier: {e}")

    def configure(self, *args, **kwargs):
        """Respecte l'ordre des arguments du dialogue Tk."""
        if args or kwargs:
            return super().configure(*args, **kwargs)
        window = HierarchicalCalendarConfigDialog(self, self.settings, self.settingsSection())
        window.wait_window()
        if getattr(window, 'result', False):
            self.reconfig()

    def createModeToolBarUICommands(self):
        """Crée les commandes UI pour la barre d'outils (modes calendrier)."""
        return super().createModeToolBarUICommands() + (
            None,
            uicommand.HierarchicalCalendarViewerConfigure(viewer=self),
            uicommand.HierarchicalCalendarViewerPreviousPeriod(viewer=self),
            uicommand.HierarchicalCalendarViewerToday(viewer=self),
            uicommand.HierarchicalCalendarViewerNextPeriod(viewer=self),
        )

    def detach(self):
        """Détache le visualiseur et annule les rafraîchissements planifiés."""
        super().detach()
        try:
            date.Scheduler().unschedule(self.atMidnight)
        except Exception as e:
            log.warning(
                f"Erreur lors de l'annulation du rafraîchissement: {e}"
            )

    def atMidnight(self):
        """Rafraîchit le calendrier à minuit pour mettre à jour les dates."""
        try:
            if hasattr(self, "widget") and self.widget:
                if hasattr(self.widget, "CalendarFormat"):
                    current_format = self.widget.CalendarFormat()
                    if hasattr(self.widget, "SetCalendarFormat"):
                        self.widget.SetCalendarFormat(current_format)
        except Exception as e:
            log.warning(f"Erreur lors du rafraîchissement à minuit: {e}")

    def onLayoutAttributeChanged(self, newValue, sender):
        """Gère les changements d'attributs de mise en page (pubsub)."""
        self.refresh()

    def onLayoutAttributeChanged_Deprecated(self, event):
        """Gère les changements d'attributs de mise en page (obsolète)."""
        self.refresh()

    def isTreeViewer(self):
        """Indique que ce visualiseur est en mode arborescence."""
        return True

    def onEverySecond(self, event):
        """Désactivé pour ce visualiseur (trop coûteux en performance)."""
        pass

    # def createWidget(self):
    def createWidget(self, parent):
        """Construit le vrai calendrier hiérarchique, sans widget de substitution."""
        from taskcoachlib.widgetstk import hcalendartk
        popup = self.createTaskPopupMenu()
        self._popupMenus.append(popup)
        return hcalendartk.HierarchicalCalendar(parent, self.presentation(),
            self.onSelect, self.onEdit, self.onCreate, popup,
            adapter=self, **self.widgetCreationKeywordArguments())

    def _on_date_selected(self, event):
        """Gère la sélection d'une date dans le calendrier de substitution."""
        try:
            if hasattr(self.widget, "_calendar"):
                selected_date = self.widget._calendar.get_date()
                log.debug(f"Date sélectionnée: {selected_date}")
                # Ici, on pourrait afficher les tâches pour cette date
        except Exception as e:
            log.warning(f"Erreur lors de la sélection de date: {e}")

    def onEdit(self, item):
        """Édite la tâche réellement activée dans le calendrier."""
        return super().onEdit(item)

    def onCreate(self, dateTime, show=True):
        """
        Crée une nouvelle tâche à une date spécifique.

        Args:
            dateTime: Date/heure de la tâche
            show: Afficher le dialogue d'édition

        Returns:
            La commande de création exécutée
        """
        try:
            # Déterminer les dates de début et de fin
            plannedStartDateTime = dateTime

            # Si la date est au début du jour, définir l'échéance à la fin du jour
            if dateTime == dateTime.startOfDay():
                dueDateTime = dateTime.endOfDay()
            else:
                dueDateTime = dateTime

            # Créer la commande de création de tâche
            create = uicommand.TaskNew(
                taskList=self.presentation(),
                settings=self.settings,
                taskKeywords=dict(
                    plannedStartDateTime=plannedStartDateTime,
                    dueDateTime=dueDateTime,
                ),
            )

            # Exécuter la commande
            return create(event=None, show=show)

        except Exception as e:
            log.error(f"Erreur lors de la création de la tâche: {e}")
            messagebox.showerror(
                _("Erreur"), f"Impossible de créer la tâche:\n{e}"
            )
            return None

    def isAnyItemExpandable(self):
        """Aucun élément n'est extensible dans la vue calendrier."""
        return False

    def isAnyItemCollapsable(self):
        """Aucun élément n'est repliable dans la vue calendrier."""
        return False

    def GetPrintout(self, settings):
        """
        Retourne un objet imprimable basé sur le contenu affiché du calendrier.

        Args:
            settings: Paramètres d'impression

        Returns:
            Objet imprimable ou None si non disponible
        """
        try:
            if hasattr(self.widget, "GetPrintout"):
                return self.widget.GetPrintout(settings)
            else:
                log.warning(
                    "La fonction d'impression n'est pas disponible pour ce widget"
                )
                return None
        except Exception as e:
            log.error(f"Erreur lors de la génération de l'impression: {e}")
            return None


# Points importants à adapter/implémenter :
#
# Remplacer widgets.Calendar :  C'est le point central. Il faut trouver ou créer un widget calendrier Tkinter qui offre des fonctionnalités similaires (affichage par jour/semaine/mois, gestion des événements, etc.).  Le module tkcalendar est une option, mais il faudra peut-être l'adapter pour correspondre aux besoins spécifiques de TaskCoach.  Sinon, il faudra construire un calendrier "from scratch" avec les widgets Tkinter de base.
# Gestion des dates : wx.DateTime est spécifique à wxPython. Il faut utiliser les objets datetime de Python, et les adapter pour qu'ils fonctionnent avec le widget calendrier Tkinter choisi.
# date.Scheduler :  Il faut trouver un moyen de planifier l'appel de self.atMidnight avec Tkinter. On peut utiliser self.after() pour exécuter une fonction après un certain délai.  Il faudra calculer le délai jusqu'à minuit.
# CalendarConfigDialog : Cette classe n'a pas été convertie, il faut donc l'adapter en Tkinter.
# Méthodes SetViewType, SetPeriodCount, SetStyle, SetShowNoStartDate, etc. :  Ces méthodes agissent sur le widget calendrier. Il faut trouver les équivalents dans Tkinter, ou les implémenter si on crée un calendrier personnalisé.
# Freeze et Thaw : Ces méthodes sont utilisées pour optimiser les mises à jour de l'interface. Avec Tkinter, on peut utiliser widget.update_idletasks() pour forcer la mise à jour de l'écran.


class CalendarViewer(
    mixintk.AttachmentDropTargetMixin,
    mixintk.SortableViewerForTasksMixin,
    BaseTaskTreeViewer,
):
    """
    Classe d'affichage des tâches sous forme de calendrier.

    Hérite de :
    - AttachmentDropTargetMixin : permet le glisser-déposer de pièces jointes,
    - SortableViewerForTasksMixin : tri des tâches par colonnes,
    - BaseTaskTreeViewer : base des vues arborescentes de tâches (même si ici ce n'est pas un arbre).

    Cette vue permet de visualiser les tâches sur une période, avec personnalisation
    du nombre de périodes, du style, de l'orientation, etc. L'utilisateur peut aussi
    configurer les couleurs, l'affichage du "maintenant", et d'autres filtres.
    """

    defaultTitle = _("Calendar")
    defaultBitmap = "calendar_icon"

    def __init__(self, *args, **kwargs):
        """
        Initialise la vue calendrier avec les paramètres et préférences utilisateurs :
        - Restaure la date de vue si enregistrée,
        - Applique le jour de début de semaine,
        - Configure les heures de travail et les préférences d'affichage,
        - S'abonne aux modifications des tâches et des paramètres.
        """
        kwargs.setdefault("settingsSection", "calendarviewer")
        kwargs["doRefresh"] = False
        super().__init__(*args, **kwargs)

        start = self.settings.get(self.settingsSection(), "viewdate")
        # if start: # start n'est pas au format tk
        #     dt = wx.DateTime.Now()
        #     dt.ParseDateTime(start)
        #     self.widget.SetDate(dt)

        self.onWeekStartChanged(self.settings.gettext("view", "weekstart"))
        self.onWorkingHourChanged()

        self.reconfig()
        # self.widget.SetPeriodWidth( # Pas de widget avant createWidget
        #     self.settings.getint(self.settingsSection(), "periodwidth")
        # )

        for eventType in ("start", "end"):
            self._subscribe(
                self.onWorkingHourChanged,
                "settings.view.efforthour%s" % eventType,
            )
        self._subscribe(self.onWeekStartChanged, "settings.view.weekstartmonday")

        # pylint: disable=E1101
        for eventType in (
            task.Task.subjectChangedEventType(),
            task.Task.plannedStartDateTimeChangedEventType(),
            task.Task.dueDateTimeChangedEventType(),
            task.Task.completionDateTimeChangedEventType(),
            task.Task.attachmentsChangedEventType(),
            task.Task.notesChangedEventType(),
            task.Task.trackingChangedEventType(),
            task.Task.percentageCompleteChangedEventType(),
        ):
            # Si tu veux savoir D’OÙ vient ce eventType None pour corriger à la source,
            # donne le code où eventType est défini ou passé à ce constructeur,
            # il est possible de sécuriser toute la chaîne.
            if isinstance(eventType, str) and eventType.startswith("pubsub"):
                self._subscribe(self.onAttributeChanged, eventType)
            else:
                self.registerObserver(
                    self.onAttributeChanged_Deprecated, eventType
                )
                # date.Scheduler().schedule_interval(self.atMidnight, days=1) #  A adapter avec tkinter et non date

    def detach(self):
        """
        Méthode appelée lors du détachement de la vue.
        Annule la tâche planifiée qui met à jour la vue à minuit.
        """
        super().detach()
        # date.Scheduler().unschedule(self.atMidnight) # A adapter

    def isTreeViewer(self):
        """
        Indique que cette vue n'est pas une arborescence (contrairement aux autres vues héritées).
        :return: False
        """
        return False

    def onEverySecond(self, event):  # pylint: disable=W0221,W0613
        """
        Surcharge inactive : inutile ici car coûteuse en performances.
        """
        pass  # Too expensive

    def atMidnight(self):
        """
        Appelée automatiquement chaque jour à minuit.
        Met à jour la vue si elle est configurée pour afficher la date actuelle.
        """
        if not self.settings.get(self.settingsSection(), "viewdate"):
            # User has selected the "current" Date/time; it may have
            # changed Now
            self.SetViewType(SCHEDULER_TODAY)

    def onWorkingHourChanged(self, value=None):
        """Synchronise les heures ouvrées avec le scheduler Tk."""
        if self._widget_is_available(self.widget):
            self.widget.SetWorkHours(self.settings.getint('view', 'efforthourstart'),
                                     self.settings.getint('view', 'efforthourend'))

    def onWeekStartChanged(self, value):
        """Applique le jour de début, en acceptant le réglage historique booléen."""
        if not self._widget_is_available(self.widget):
            return
        monday = value if isinstance(value, bool) else str(value).lower() in ('monday', 'true', '1')
        if monday:
            self.widget.SetWeekStartMonday()
        else:
            self.widget.SetWeekStartSunday()

    # def createWidget(self):
    def createWidget(self, parent):
        """Construit le calendrier dans le cadre prévu par la classe de base."""
        log.info(
            "CalendarViewer.createWidget : début, parent=%s manager=%r",
            parent,
            parent.winfo_manager(),
        )
        popup = self.createTaskPopupMenu()
        self._popupMenus.append(popup)
        # return calendarwidgettk.Calendar(parent, self.presentation(), self.iconName,
        #     self.onSelect, self.onEdit, self.onCreate, self.onChangeConfig,
        #     popup, adapter=self, **self.widgetCreationKeywordArguments())
        widget = calendarwidgettk.Calendar(
            parent,
            self.presentation(),
            self.iconName,
            self.onSelect,
            self.onEdit,
            self.onCreate,
            self.onChangeConfig,
            popup,
            adapter=self,
            **self.widgetCreationKeywordArguments()
        )

        log.info(
            "CalendarViewer.createWidget : Calendar construit, widget=%s manager=%r",
            widget,
            widget.winfo_manager(),
        )
        return widget

    def onChangeConfig(self):
        """
        Enregistre la largeur de période actuelle dans les paramètres après modification de la configuration.
        """
        # self.settings.set( # A adapter si on conserve une notion de taille de période
        #     self.settingsSection(), "periodwidth", str(self.widget.GetPeriodWidth())
        # )
        pass

    def onEdit(self, item):
        """Édite la tâche réellement activée dans le calendrier."""
        return super().onEdit(item)

    def onCreate(self, dateTime, show=True):
        """
        Crée une nouvelle tâche à une date donnée.

        :param dateTime: Date/heure de début planifiée.
        :param show: Affiche la tâche après création si True.
        :return: objet uicommand.TaskNew exécuté.
        """
        plannedStartDateTime = dateTime
        # dueDateTime = ( # A revoir
        #     dateTime.endOfDay() if dateTime == dateTime.startOfDay() else dateTime
        # )
        create = uicommand.TaskNew(
            taskList=self.presentation(),
            settings=self.settings,
            taskKeywords=dict(
                plannedStartDateTime=plannedStartDateTime  # , dueDateTime=dueDateTime # A revoir
            ),
        )
        return create(event=None, show=show)

    def createModeToolBarUICommands(self):
        """
        Ajoute les commandes spécifiques à la vue calendrier dans la barre d’outils :
        configuration, période précédente, aujourd’hui, période suivante.
        :return: tuple de commandes UI.
        """
        return super().createModeToolBarUICommands() + (
            None,
            uicommand.CalendarViewerConfigure(viewer=self),
            uicommand.CalendarViewerPreviousPeriod(viewer=self),
            uicommand.CalendarViewerToday(viewer=self),
            uicommand.CalendarViewerNextPeriod(viewer=self),
        )

    def SetViewType(self, type_):
        """Navigue dans le calendrier et persiste la date de la vue."""
        self.widget.SetViewType(type_)
        current = self.widget.GetDate()
        today = date.Now()
        self.settings.set(self.settingsSection(), 'viewdate',
                          '' if current.date() == today.date() else current.isoformat())

        # We need to override these because BaseTaskTreeViewer is a tree viewer, but

    # CalendarViewer is not. There is probably a better solution...

    def isAnyItemExpandable(self):
        """
        Aucun élément n'est extensible dans une vue calendrier.
        """
        return False

    def isAnyItemCollapsable(self):
        """
        Aucun élément n'est repliable dans une vue calendrier.
        """
        return False

    def reconfig(self):
        """Applique les options prises en charge par le scheduler Tk."""
        if not self._widget_is_available(self.widget):
            return
        section = self.settingsSection()
        widget = self.widget
        widget.SetPeriodCount(self.settings.getint(section, 'periodcount'))
        widget.SetViewType(self.settings.getint(section, 'viewtype'))
        widget.SetShowNoStartDate(self.settings.getboolean(section, 'shownostart'))
        widget.SetShowNoDueDate(self.settings.getboolean(section, 'shownodue'))
        widget.SetShowUnplanned(self.settings.getboolean(section, 'showunplanned'))
        widget.SetShowNow(self.settings.getboolean(section, 'shownow'))
        self.refresh()

    def configure(self, *args, **kwargs):
        """Ouvre le dialogue métier, sans casser la configuration native de Tk."""
        if args or kwargs:
            return super().configure(*args, **kwargs)
        window = CalendarConfigDialog(self.settings, self.settingsSection(), parent=self)
        window.wait_window()
        if window.result:
            self.reconfig()

    def GetPrintout(self, settings):
        """
        Retourne le générateur de rapport du calendrier.

        :param settings: paramètres d'impression
        :return: générateur PostScript ou None si le widget ne le supporte pas
        """
        if not self._widget_is_available(self.widget):
            return None
        get_printout = getattr(self.widget, "GetPrintout", None)
        if not callable(get_printout):
            return None
        return get_printout(settings)


# ============================================================================
# Visualiseur principal des tâches
# ============================================================================


# class Taskviewer(ttk.Frame):
# class Taskviewer(Viewer):  # Inherit from Viewer
# class Taskviewer(AttachmentDropTargetMixin, SortableViewerForTasksMixin, NoteColumnMixin, AttachmentColumnMixin, SortableViewerWithColumns, Viewer):  # Inherit from Viewer
# class Taskviewer(Viewer, ViewerContainer):  # Inherit from Viewer
# class Taskviewer(Viewer, SortableViewerWithColumns, AttachmentColumnMixin, NoteColumnMixin, SortableViewerForTasksMixin, AttachmentDropTargetMixin):  # Inherit from Viewer
class Taskviewer(
    # Viewer,
    mixintk.AttachmentDropTargetMixin,
    mixintk.SortableViewerForTasksMixin,
    mixintk.NoteColumnMixin,
    mixintk.AttachmentColumnMixin,
    basetk.SortableViewerWithColumns,
    BaseTaskTreeViewer,
):
    """
    Vue principale des tâches pour Tkinter.

    Visualiseur de tâches standard dans Task Coach.
    Visualiseur de tâches pour Tkinter utilisant ttk.Treeview.
    Affiche les tâches dans une structure hiérarchique.

    Ce visualiseur affiche les tâches sous forme d'arborescence avec des colonnes
    personnalisables, triables et filtrables. Il permet également de gérer des
    pièces jointes, des notes, et d'effectuer du glisser-déposer pour réorganiser
    les tâches.
    """

    defaultTitle = _("Tasks")
    defaultBitmap = "led_blue_icon"

    # def __init__(self, parent: tk.Tk, settings_obj: settings, task_file: Any, **kwargs: Any):
    # def __init__(self, parent, settings, task_file, **kwargs):
    # def __init__(self, *args, **kwargs):
    def __init__(self, parent, task_file, settings, *args, **kwargs):
        """Initialise le viewer coopératif et raccorde ses menus après ses colonnes."""
        kwargs.setdefault('settingsSection', 'taskviewer')
        super().__init__(parent, task_file, settings, *args, **kwargs)
        self._subscribe(self.onTreeListModeChanged,
                        f'settings.{self.settingsSection()}.treemode')
        self._createPopupMenus()
        if self.minuteRefresher is not None:
            self._updateMinuteRefresher()

    # Méthodes à ajouter pour corriger l'erreur de classe abstraite
    # Sauf que bitmap() est dans basetk.Viewer !






    # def isTreeViewer(self) -> bool:
    #     """
    #     Détermine si le visualiseur est en mode arborescence.
    #     (Votre méthode `isTreeMode` est déjà l'équivalent, renommons-la
    #     pour correspondre à la méthode abstraite).
    #     """
    #     # return self.isTreeMode()
    #     return True


    # # Ancienne méthode renommée pour éviter la confusion
    # def isTreeMode(self):
    #     """Détermine si le visualiseur est en mode arborescence en lisant les paramètres."""
    #     return self.settings.getboolean(self.settingsSection(), "treemode")

    def activate(self):
        """Active le viewer et conserve l'aide sur le tri manuel."""
        super().activate()
        self._show_balloon('manualordering', self.widget, _('Manual ordering'),
            _('Show the manual ordering column and drag items from that column to reorder them.'))

    # Le problème exact :
    #     Viewer.__init__ (dans basetk.py) essaie de créer la présentation (self.__presentation = ...).
    #     Pour créer cette présentation, il appelle self.createFilter.
    #     createFilter (dans mixintk.py) a besoin de savoir si on est en mode arbre, donc il appelle self.isTreeViewer().
    #     isTreeViewer (dans tasktk.py) contient une ligne de log : log.debug(f"... {self.presentation().treeMode()}.").
    #     Ce log essaie d'exécuter self.presentation().
    #     self.presentation() (dans basetk.py) essaie de retourner self.__presentation.
    #     CRASH : self.__presentation n'existe pas encore, car nous sommes précisément à l'étape 1 (sa création).
    #
    # La solution : Il faut modifier le fichier tasktk.py
    # pour supprimer l'appel prématuré à presentation() dans le log,
    # et gérer le fait que la présentation n'est pas encore disponible
    # lors de l'initialisation.
    def isTreeViewer(self):
        """Lit la configuration avant la construction, puis le mode du trieur."""
        mode = getattr(self.presentation(), 'isTreeMode', None)
        if callable(mode):
            return bool(mode())
        return self.settings.getboolean(self.settingsSection(), 'treemode')

    def showColumn(self, column, show=True, *args, **kwargs):
        """Délègue la visibilité et synchronise l'horloge après la modification."""
        result = super().showColumn(column, show, *args, **kwargs)
        self._updateMinuteRefresher()
        return result

    def curselectionIsInstanceOf(self, class_):
        """Teste effectivement les objets sélectionnés."""
        return super().curselectionIsInstanceOf(class_)

    # def createWidget(self):
    def createWidget(self, parent):
        """Construit le contrôle métier unique ; la base gère son placement."""
        return self._createTaskControl(parent, treectrltk.TreeListCtrl)
        # return frame

    def _widget_is_alive(self):
        """Indique si le widget Tk associé existe encore."""
        widget = getattr(self, "widget", None)

        if widget is None:
            return False

        try:
            return bool(widget.winfo_exists())
        except tk.TclError:
            return False

    def _createPopupMenus(self):
        """Raccorde les deux menus au dispatch unique de TreeListCtrl."""
        self.item_popup_menu = self.createTaskPopupMenu()
        self.column_popup_menu = self.createColumnPopupMenu()
        self._popupMenus.extend([self.item_popup_menu, self.column_popup_menu])
        self.widget.itemPopupMenu = self.item_popup_menu
        self.widget.columnPopupMenu = self.column_popup_menu
        self.widget._bind_popup_dispatch()

    def _get_task_columns(self) -> List[str]:
        """Retourne la liste des colonnes à afficher pour les tâches.

        Returns :
            list of column names as strings.
        """
        # return ["status", "priority", "due_date", "effort"]  # Exemple de colonnes
        # Toutes les colonnes disponibles sont dans self.columns().
        # Les noms des colonnes peuvent être obtenus via col.name().
        # return [col.name() for col in self.columns()]
        # list_of_columns = [col.name() for col in self.columns() if self.visibleColumns()]
        list_of_columns = [
            col.name() for col in self.columns() if self.isVisibleColumn(col)
        ]
        log.debug(
            f"Taskviewer._get_task_columns : Colonnes à afficher : {list_of_columns}."
        )
        return list_of_columns

    def _refresh_tasks(self):
        """Alias historique ; le rafraîchissement est géré par la base."""
        return self.refresh()


    def update_task_view(self, task):
        """Actualise une ligne métier, sans reconstruire l'arbre."""
        self.refreshItems(task)

    # def _add_task_to_tree(self, task, parent=""):

    # def _add_task_to_tree(self, task, parent="", visited=None):
    #     """
    #     Ajoute une tâche et ses sous-tâches au Treeview.
    #     """
    #
    #     if visited is None:
    #         visited = set()
    #
    #     task_key = task.id() if hasattr(task, "id") else id(task)
    #
    #     if task_key in visited:
    #         log.error(
    #             "Taskviewer._add_task_to_tree : cycle détecté pour la tâche %r",
    #             task_key,
    #         )
    #         return
    #
    #     visited.add(task_key)
    #
    #     try:
    #         task_text = (
    #             task.subject() if hasattr(task, "subject") else str(task)
    #         )
    #
    #         values = [
    #             self._get_task_status(task),
    #             self._get_task_priority(task),
    #             self._get_task_due_date(task),
    #             self._get_task_effort(task),
    #         ]
    #
    #         item_id = self.widget.insert(
    #             parent,
    #             "end",
    #             text=task_text,
    #             values=values,
    #         )
    #
    #         if hasattr(task, "id"):
    #             self.__tree_items[task.id()] = item_id
    #
    #         if hasattr(task, "children"):
    #             for subtask in task.children():
    #                 log.debug(
    #                     "Taskviewer._add_task_to_tree : "
    #                     "Ajout de la sous-tâche '%s' à la tâche '%s'.",
    #                     subtask.subject(),
    #                     task_text,
    #                 )
    #                 self._add_task_to_tree(
    #                     subtask,
    #                     parent=item_id,
    #                     visited=visited,
    #                 )
    #
    #         log.debug(
    #             "Taskviewer._add_task_to_tree : Tâche '%s' ajoutée.",
    #             task_text,
    #         )
    #
    #     except Exception:
    #         log.exception(
    #             "Taskviewer._add_task_to_tree : "
    #             "Erreur lors de l'ajout de la tâche '%s'",
    #             task_text if "task_text" in locals() else task,
    #         )
    #     finally:
    #         visited.remove(task_key)





        # Le clic atteint bien Taskviewer.on_tree_click
        # — le débogueur l’a arrêté dans cette méthode,
        # appelée depuis la boucle Tkinter —
        # mais ce callback ne fait qu’identifier la ligne et écrire un log.
        # Il ne sélectionne ni n’ouvre la tâche.
        # En plus, dans tasktk.py, createWidget() lie <Button-1> à ce callback
        # après la création du TreeListCtrl.
        # Ce widget avait déjà lié le même événement à son gestionnaire de
        # sélection dans treectrltk.py.
        # Comme bind() remplace le binding précédent par défaut,
        # le clic contourne la logique de sélection du contrôle.
        # Les lectures de variables du débogueur ayant expiré,
        # je ne peux pas confirmer davantage l’état runtime du frame.

    def onBeginEdit(self, event):
        """Le contrôle de colonne utilise déjà la valeur brute de l'objet."""
        return None

    def onEndEdit(self, event):
        """Rafraîchit l'objet édité, sans lire les cellules comme des tâches."""
        iid = self.widget.focus()
        item = self.widget.GetItemPyData(iid) if iid else None
        if item is not None:
            self.refreshItems(item)

    def show_context_menu(self, event):
        """Délègue au dispatcher du contrôle, y compris les en-têtes."""
        return self.widget.show_context_menu(event)




        # self.drag_item = None

    def isTreeMode(self) -> bool:
        """
        Détermine si le visualiseur est en mode arborescence en lisant les paramètres.
        Remplace la méthode wxpython `isTreeViewer`.

        Alias de compatibilité pour le mode arborescent.
        """
        # # # return self.settings.getboolean(self.settingsSection(), "treemode")
        # # try:
        # #     return self.presentation().treeMode()
        # #     # return self.__viewMode == "tree"
        # # except AttributeError:
        # #     return self.settings.getboolean(self.settingsSection(), "treemode")
        # return self.__viewMode == "tree"
        return self.isTreeViewer()

    def _on_column_click(self, column_name):
        """Trie la présentation selon le nom logique de la colonne."""
        self.sortBy(column_name)


    def _createColumns(self):
        """
        Crée les colonnes du visualiseur.
        (createWidget de TaskViewer et CheckableTaskViewer).
        """
        kwargs = dict(resizeCallback=self.onResizeColumn)
        columns = []

        columns.append(
            itemctrltk.Column(
                # "#1",  # Identifiant Tkinter
                # "#0",  # Problème de conception !
                "ordering", "",
                task.Task.orderingChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="ordering",
                ),
                renderCallback=lambda task_: "≡",
                imageIndicesCallback=self.orderingImageIndices,
                width=self.getColumnWidth("ordering"),
                is_shown=False,
                **kwargs,
            )
        )
        # #0 est une colonne structurelle de Tkinter,
        # tandis que ordering est une fonctionnalité métier de Task Coach.
        #
        # D'ailleurs, basetk.py recherche explicitement
        # une colonne appelée "ordering".
        # Conserver #0 indépendamment pour les indicateurs d'arborescence,
        # les icônes de lignes et les éventuelles cases à cocher simulées.
        #
        # Attention : les images dans la colonne ordering,
        # désormais ordinaire, nécessiteront une solution graphique supplémentaire.
        # Le Treeview natif ne les prend pas en charge.
        # Colonne sujet
        columns.append(
            itemctrltk.Column(
                # "#2",  # Identifiant Tkinter
                "subject",
                _("Subject"),
                task.Task.subjectChangedEventType(),
                task.Task.completionDateTimeChangedEventType(),
                task.Task.actualStartDateTimeChangedEventType(),
                task.Task.dueDateTimeChangedEventType(),
                task.Task.plannedStartDateTimeChangedEventType(),
                task.Task.trackingChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="subject"
                ),
                width=self.getColumnWidth("subject"),
                imageIndicesCallback=self.subjectImageIndices,
                renderCallback=self.renderSubject,
                editCallback=self.onEditSubject,
                editControl=inplace_editortk.SubjectCtrl,
                is_shown=True,
                **kwargs,
            )
        )

        # Colonne description
        columns.append(
            itemctrltk.Column(
                # "#3",  # Identifiant Tkinter
                "description",
                _("Description"),
                task.Task.descriptionChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="description"
                ),
                renderCallback=lambda task_: task_.description(),
                width=self.getColumnWidth("description"),
                editCallback=self.onEditDescription,
                editControl=inplace_editortk.DescriptionCtrl,
                is_shown=False,
                **kwargs,
            )
        )

        # Colonnes supplémentaires (attachments, notes, etc.)
        columns.extend(self._createAdditionalColumns(kwargs))

        log.debug(
            f"TaskViewer._createColumns : {len(columns)} colonnes créées : {columns}."
        )
        return columns

    # def createColumns(self) -> List[uicommand.UICommand]:
    def createColumns(self):
        """Retourne les véritables Column du viewer et non des UICommand fictives."""
        return list(self.columns()) if self._columns else self._createColumns()

    def _createAdditionalColumns(self, kwargs):
        """Crée les colonnes supplémentaires (méthode auxiliaire)."""
        additional_columns = []

        # Colonne pièces jointes
        additional_columns.append(
            itemctrltk.Column(
                # "#4",  # Identifiant Tkinter
                "attachments",
                _("Attachments"),
                task.Task.attachmentsChangedEventType(),
                width=self.getColumnWidth("attachments"),
                alignment=tk.LEFT,
                imageIndicesCallback=self.attachmentImageIndices,
                headerImageIndex=self.imageIndex.get("paperclip_icon", -1),
                renderCallback=lambda task_: str(len(task_.attachments())) if task_.attachments() else "",
                **kwargs,
            )
        )

        # Colonne notes
        additional_columns.append(
            itemctrltk.Column(
                # "#5",  # Identifiant Tkinter
                "notes",
                _("Notes"),
                task.Task.notesChangedEventType(),
                width=self.getColumnWidth("notes"),
                alignment=tk.LEFT,
                imageIndicesCallback=self.noteImageIndices,
                headerImageIndex=self.imageIndex.get("note_icon", -1),
                renderCallback=lambda task_: str(len(task_.notes())) if task_.notes() else "",
                **kwargs,
            )
        )

        # Colonne catégories
        additional_columns.append(
            itemctrltk.Column(
                # "#6",  # Identifiant Tkinter
                "categories",
                _("Categories"),
                task.Task.categoryAddedEventType(),
                task.Task.categoryRemovedEventType(),
                task.Task.categorySubjectChangedEventType(),
                task.Task.expansionChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="categories"
                ),
                width=self.getColumnWidth("categories"),
                renderCallback=self.renderCategories,
                **kwargs,
            )
        )

        # Colonne prérequis
        additional_columns.append(
            itemctrltk.Column(
                # "#7",  # Identifiant Tkinter
                "prerequisites",
                _("Prerequisites"),
                task.Task.prerequisitesChangedEventType(),
                task.Task.expansionChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="prerequisites"
                ),
                renderCallback=self.renderPrerequisites,
                width=self.getColumnWidth("prerequisites"),
                **kwargs,
            )
        )

        # Colonne dépendances
        additional_columns.append(
            itemctrltk.Column(
                # "#8",  # Identifiant Tkinter
                "dependencies",
                _("Dependents"),
                task.Task.dependenciesChangedEventType(),
                task.Task.expansionChangedEventType(),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="dependencies"
                ),
                renderCallback=self.renderDependencies,
                width=self.getColumnWidth("dependencies"),
                **kwargs,
            )
        )

        # Colonnes de dates
        for name, columnHeader, editCtrl, editCallback, eventTypes in [
            (
                # "#9",  # Identifiant Tkinter
                "plannedStartDateTime",
                _("Planned start date"),
                inplace_editortk.DateTimeCtrl,
                self.onEditPlannedStartDateTime,
                [],
            ),
            (
                # "#10",  # Identifiant Tkinter
                "dueDateTime",
                _("Due date"),
                DueDateTimeCtrl,
                self.onEditDueDateTime,
                [task.Task.expansionChangedEventType()],
            ),
            (
                # "#11",  # Identifiant Tkinter
                "actualStartDateTime",
                _("Actual start date"),
                inplace_editortk.DateTimeCtrl,
                self.onEditActualStartDateTime,
                [task.Task.expansionChangedEventType()],
            ),
            (
                # "#12",  # Identifiant Tkinter
                "completionDateTime",
                _("Completion date"),
                inplace_editortk.DateTimeCtrl,
                self.onEditCompletionDateTime,
                [task.Task.expansionChangedEventType()],
            ),
        ]:
            renderCallback = getattr(
                self, f"render{name[0].capitalize()}{name[1:]}"
            )
            additional_columns.append(
                itemctrltk.Column(
                    # id,  # Identifiant Tkinter
                    name,
                    columnHeader,
                    sortCallback=uicommand.ViewerSortByCommand(
                        viewer=self, value=name
                    ),
                    renderCallback=renderCallback,
                    width=self.getColumnWidth(name),
                    alignment=tk.RIGHT,
                    editControl=editCtrl,
                    editCallback=editCallback,
                    settings=self.settings,
                    *[getattr(task.Task, name + "ChangedEventType")(), *eventTypes],
                    **kwargs,
                )
            )

        # Colonnes diverses (budget, temps, etc.)
        for name, columnHeader, editCtrl, editCallback, eventTypes in [
            (
                # "#13",  # Identifiant Tkinter
                "percentageComplete",
                _("% complete"),
                inplace_editortk.PercentageCtrl,
                self.onEditPercentageComplete,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.percentageCompleteChangedEventType(),
                ],
            ),
            (
                # "#14",  # Identifiant Tkinter
                "timeLeft",
                _("Time left"),
                None,
                None,
                [task.Task.expansionChangedEventType(), "task.timeLeft"],
            ),
            (
                # "#15",  # Identifiant Tkinter
                "recurrence",
                _("Recurrence"),
                None,
                None,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.recurrenceChangedEventType(),
                ],
            ),
            (
                # "#16",  # Identifiant Tkinter
                "budget",
                _("Budget"),
                inplace_editortk.BudgetCtrl,
                self.onEditBudget,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.budgetChangedEventType(),
                ],
            ),
            (
                # "#17",  # Identifiant Tkinter
                "timeSpent",
                _("Time spent"),
                None,
                None,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.timeSpentChangedEventType(),
                ],
            ),
            (
                # "#18",  # Identifiant Tkinter
                "budgetLeft",
                _("Budget left"),
                None,
                None,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.budgetLeftChangedEventType(),
                ],
            ),
            (
                # "#19",  # Identifiant Tkinter
                "priority",
                _("Priority"),
                inplace_editortk.PriorityCtrl,
                self.onEditPriority,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.priorityChangedEventType(),
                ],
            ),
            (
                # "#20",  # Identifiant Tkinter
                "hourlyFee",
                _("Hourly fee"),
                inplace_editortk.AmountCtrl,
                self.onEditHourlyFee,
                [task.Task.hourlyFeeChangedEventType()],
            ),
            (
                # "#21",  # Identifiant Tkinter
                "fixedFee",
                _("Fixed fee"),
                inplace_editortk.AmountCtrl,
                self.onEditFixedFee,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.fixedFeeChangedEventType(),
                ],
            ),
            (
                # "#22",  # Identifiant Tkinter
                "revenue",
                _("Revenue"),
                None,
                None,
                [
                    task.Task.expansionChangedEventType(),
                    task.Task.revenueChangedEventType(),
                ],
            ),
        ]:
            renderCallback = getattr(
                self, f"render{name[0].capitalize()}{name[1:]}"
            )
            additional_columns.append(
                itemctrltk.Column(
                    # id,  # Identifiant Tkinter
                    name,
                    columnHeader,
                    sortCallback=uicommand.ViewerSortByCommand(
                        viewer=self, value=name
                    ),
                    renderCallback=renderCallback,
                    width=self.getColumnWidth(name),
                    alignment=tk.RIGHT,
                    editControl=editCtrl,
                    editCallback=editCallback,
                    *eventTypes,
                    **kwargs,
                )
            )

        # Colonne rappel
        additional_columns.append(
            itemctrltk.Column(
                # "#23",  # Identifiant Tkinter
                "reminder",
                _("Reminder"),
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="reminder"
                ),
                renderCallback=self.renderReminder,
                width=self.getColumnWidth("reminder"),
                alignment=tk.RIGHT,
                editControl=inplace_editortk.DateTimeCtrl,
                editCallback=self.onEditReminderDateTime,
                settings=self.settings,
                *[
                    task.Task.expansionChangedEventType(),
                    task.Task.reminderChangedEventType(),
                ],
                **kwargs,
            )
        )

        # Colonnes de dates système
        additional_columns.append(
            itemctrltk.Column(
                # "#24",  # Identifiant Tkinter
                "creationDateTime",
                _("Creation date"),
                width=self.getColumnWidth("creationDateTime"),
                renderCallback=self.renderCreationDateTime,
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="creationDateTime"
                ),
                **kwargs,
            )
        )

        additional_columns.append(
            itemctrltk.Column(
                # "#25",  # Identifiant Tkinter
                "modificationDateTime",
                _("Modification date"),
                width=self.getColumnWidth("modificationDateTime"),
                renderCallback=self.renderModificationDateTime,
                sortCallback=uicommand.ViewerSortByCommand(
                    viewer=self, value="modificationDateTime"
                ),
                *task.Task.modificationEventTypes(),
                **kwargs,
            )
        )


        # ttk.Treeview ne sait pas dessiner d'icône dans une cellule ordinaire.
        # Texte de statut lisible en remplacement, et métadonnées pour l'export.
        for name, header in [('status', _('Status')), ('statusIcon', _('Status icon')),
                             ('statusIconText', _('Status combo'))]:
            additional_columns.append(itemctrltk.Column(name, header,
                task.Task.statusChangedEventType(), width=self.getColumnWidth(name),
                renderCallback=lambda item: item.statusText(),
                imageIndicesCallback=self.statusImageIndices if name != 'status' else None,
                sortCallback=uicommand.ViewerSortByCommand(viewer=self, value='status'), **kwargs))
        additional_columns.append(itemctrltk.Column('id', _('ID'),
            width=self.getColumnWidth('id'), renderCallback=lambda item: item.id(),
            sortCallback=uicommand.ViewerSortByCommand(viewer=self, value='id'), **kwargs))
        return additional_columns

    def createColumnUICommands(self):
        """Crée les commandes UI pour gérer les colonnes."""
        commands = [
            uicommand.ToggleAutoColumnResizing(
                viewer=self, settings=self.settings
            ),
            None,
            (
                _("&Dates"),
                uicommand.ViewColumns(
                    menuText=_("&All date columns"),
                    helpText=_("Show/hide all date-related columns"),
                    setting=[
                        "plannedStartDateTime",
                        "dueDateTime",
                        "timeLeft",
                        "actualStartDateTime",
                        "completionDateTime",
                        "recurrence",
                    ],
                    viewer=self,
                ),
                None,
                uicommand.ViewColumn(
                    menuText=_("&Planned start date"),
                    helpText=_("Show/hide planned start date column"),
                    setting="plannedStartDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Due date"),
                    helpText=_("Show/hide due date column"),
                    setting="dueDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Actual start date"),
                    helpText=_("Show/hide actual start date column"),
                    setting="actualStartDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Completion date"),
                    helpText=_("Show/hide completion date column"),
                    setting="completionDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Time left"),
                    helpText=_("Show/hide time left column"),
                    setting="timeLeft",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Recurrence"),
                    helpText=_("Show/hide recurrence column"),
                    setting="recurrence",
                    viewer=self,
                ),
            ),
            (
                _("&Budget"),
                uicommand.ViewColumns(
                    menuText=_("&All budget columns"),
                    helpText=_("Show/hide all budget-related columns"),
                    setting=["budget", "timeSpent", "budgetLeft"],
                    viewer=self,
                ),
                None,
                uicommand.ViewColumn(
                    menuText=_("&Budget"),
                    helpText=_("Show/hide budget column"),
                    setting="budget",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Time spent"),
                    helpText=_("Show/hide time spent column"),
                    setting="timeSpent",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Budget left"),
                    helpText=_("Show/hide budget left column"),
                    setting="budgetLeft",
                    viewer=self,
                ),
            ),
            (
                _("&Financial"),
                uicommand.ViewColumns(
                    menuText=_("&All financial columns"),
                    helpText=_("Show/hide all finance-related columns"),
                    setting=["hourlyFee", "fixedFee", "revenue"],
                    viewer=self,
                ),
                None,
                uicommand.ViewColumn(
                    menuText=_("&Hourly fee"),
                    helpText=_("Show/hide hourly fee column"),
                    setting="hourlyFee",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Fixed fee"),
                    helpText=_("Show/hide fixed fee column"),
                    setting="fixedFee",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menuText=_("&Revenue"),
                    helpText=_("Show/hide revenue column"),
                    setting="revenue",
                    viewer=self,
                ),
            ),
            uicommand.ViewColumn(
                menuText=_("&Manual ordering"),
                helpText=_("Show/hide the manual ordering column"),
                setting="ordering",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Description"),
                helpText=_("Show/hide description column"),
                setting="description",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Prerequisites"),
                helpText=_("Show/hide prerequisites column"),
                setting="prerequisites",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Dependents"),
                helpText=_("Show/hide dependents column"),
                setting="dependencies",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Percentage complete"),
                helpText=_("Show/hide percentage complete column"),
                setting="percentageComplete",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Attachments"),
                helpText=_("Show/hide attachment column"),
                setting="attachments",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Notes"),
                helpText=_("Show/hide notes column"),
                setting="notes",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Categories"),
                helpText=_("Show/hide categories column"),
                setting="categories",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Priority"),
                helpText=_("Show/hide priority column"),
                setting="priority",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Reminder"),
                helpText=_("Show/hide reminder column"),
                setting="reminder",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Creation date"),
                helpText=_("Show/hide creation date column"),
                setting="creationDateTime",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Modification date"),
                helpText=_("Show/hide last modification date column"),
                setting="modificationDateTime",
                viewer=self,
            ),
        ]
        commands.extend(uicommand.ViewColumn(menuText=label,
            helpText=label, setting=name, viewer=self)
            for name, label in [('status', _('Status')), ('statusIcon', _('Status icon')),
                                ('statusIconText', _('Status combo')), ('id', _('ID'))])
        return commands

    # L'erreur AttributeError: 'NoneType' object has no attribute 'lower' se produit dans configparser.py lorsqu'il essaie de lire une option de configuration.
    #
    # Voici la chaîne de causalité :
    #
    #     uicommand.TaskViewerTreeOrListChoice est instancié.
    #
    #     Il hérite (via uicommandtk) de SettingsUICommand (dans settings_uicommandtk.py).
    #
    #     Le constructeur __init__ de SettingsUICommand tente de créer une tk.BooleanVar en lisant la valeur actuelle du paramètre : self.settings.getboolean(self.section, self.setting).
    #
    #     self.setting est None parce qu'il n'a pas été passé lors de l'instanciation.
    #
    #     configparser reçoit None comme nom d'option et plante en essayant de faire .lower() dessus.
    def createModeToolBarUICommands(self):
        """Crée des commandes UI pour la barre d'outils (modes)."""
        # Il faut explicitement indiquer quel paramètre (setting)
        # cette commande doit contrôler. Dans le cas du choix "Arbre ou Liste",
        # le paramètre est "treemode".
        treeOrListUICommand = uicommand.TaskViewerTreeOrListChoice(
            viewer=self,
            settings=self.settings,
            setting="treemode",  # AJOUT IMPORTANT : Cela permettra à SettingsUICommand de savoir qu'il doit lire la valeur treemode dans le fichier de configuration, évitant ainsi le NoneType.
        )
        return super().createModeToolBarUICommands() + (treeOrListUICommand,)

    def hasModes(self):
        """Indique que ce visualiseur a des modes (arbre/liste)."""
        return True

    def getModeUICommands(self):
        """Retourne les commandes UI pour les modes."""
        return [_("Show tasks as"), None] + [
            uicommand.TaskViewerTreeOrListOption(
                menuText=menuText,
                value=value,
                viewer=self,
                settings=self.settings,
            )
            for (menuText, value) in zip(
                uicommand.TaskViewerTreeOrListChoice.choiceLabels,
                uicommand.TaskViewerTreeOrListChoice.choiceData,
            )
        ]

    def createColumnPopupMenu(self):
        """Le parent Tk est le contrôle, le propriétaire métier est le viewer."""
        return menutk.ColumnPopupMenu(parent=self.widget,
            parent_mainwindow=self.winfo_toplevel(), viewer=self)

        # # Retourne le menu créé avec succès
        # return menu
        # return self.__columnPopupMenu

        # except Exception as e:
        #     # Journalisation en cas d'échec sans bloquer l'application
        #     log.exception(
        #         "Taskviewer.createColumnPopupMenu : "
        #         f"Erreur lors de la création du menu contextuel des colonnes : {e}"
        #     )
        #     return None

    def setSortByTaskStatusFirst(self, *args, **kwargs):
        """Définit le tri par statut de tâche en premier."""
        super().setSortByTaskStatusFirst(*args, **kwargs)
        self.showSortOrder()

    def getSortOrderImage(self):
        """Retourne le nom d'image du tri avec ou sans priorité du statut."""
        image = super().getSortOrderImage()
        return image.removesuffix('_icon') + '_with_status_icon' if self.isSortByTaskStatusFirst() else image

    def setSearchFilter(self, searchString, *args, **kwargs):
        """Définit le filtre de recherche."""
        super().setSearchFilter(searchString, *args, **kwargs)
        if searchString:
            self.expandAll()

    def onTreeListModeChanged(self, value):
        """Synchronise filtre/trieur et affichage, y compris si aucun tri ne change."""
        if self._detached:
            return
        if isinstance(value, str):
            value = value.strip().lower() in ('true', '1', 'yes', 'on')
        self.presentation().setTreeMode(bool(value))
        self.refresh()

    # Méthodes de rendu pour les colonnes
    def renderSubject(self, task_item):
        """Rend le sujet d'une tâche."""
        subject = task_item.subject(recursive=not self.isTreeViewer())
        log.debug(
            f"TaskViewer.renderSubject : {subject} pour task={task_item}"
        )
        return subject

    def renderPlannedStartDateTime(self, task_item, humanReadable=True):
        """Rend la date de début planifiée."""
        return self.renderedValue(
            task_item,
            task_item.plannedStartDateTime,
            lambda x: render.dateTime(x, humanReadable=humanReadable),
        )

    def renderDueDateTime(self, task_item, humanReadable=True):
        """Rend la date d'échéance."""
        return self.renderedValue(
            task_item,
            task_item.dueDateTime,
            lambda x: render.dateTime(x, humanReadable=humanReadable),
        )

    def renderActualStartDateTime(self, task_item, humanReadable=True):
        """Rend la date de début réelle."""
        return self.renderedValue(
            task_item,
            task_item.actualStartDateTime,
            lambda x: render.dateTime(x, humanReadable=humanReadable),
        )

    def renderCompletionDateTime(self, task_item, humanReadable=True):
        """Rend la date d'achèvement."""
        return self.renderedValue(
            task_item,
            task_item.completionDateTime,
            lambda x: render.dateTime(x, humanReadable=humanReadable),
        )

    def renderRecurrence(self, task_item):
        """Rend la récurrence."""
        return self.renderedValue(
            task_item, task_item.recurrence, render.recurrence
        )

    def renderPrerequisites(self, task_item):
        """Rend les prérequis."""
        return self.renderSubjectsOfRelatedItems(
            task_item, task_item.prerequisites
        )

    def renderDependencies(self, task_item):
        """Rend les dépendances."""
        return self.renderSubjectsOfRelatedItems(
            task_item, task_item.dependencies
        )

    def renderTimeLeft(self, task_item):
        """Rend le temps restant."""
        return self.renderedValue(
            task_item,
            task_item.timeLeft,
            render.timeLeft,
            task_item.completed(),
        )

    def renderTimeSpent(self, task_item):
        """Rend le temps passé."""
        return self.renderedValue(
            task_item, task_item.timeSpent, self._renderTimeSpent
        )

    def renderBudget(self, task_item):
        """Rend le budget."""
        return self.renderedValue(task_item, task_item.budget, render.budget)

    def renderBudgetLeft(self, task_item):
        """Rend le budget restant."""
        return self.renderedValue(
            task_item, task_item.budgetLeft, render.budget
        )

    def renderRevenue(self, task_item):
        """Rend le revenu."""
        return self.renderedValue(
            task_item, task_item.revenue, render.monetaryAmount
        )

    def renderHourlyFee(self, task_item):
        """Rend le tarif horaire."""
        return render.monetaryAmount(task_item.hourlyFee())

    def renderFixedFee(self, task_item):
        """Rend les frais fixes."""
        return self.renderedValue(
            task_item, task_item.fixedFee, render.monetaryAmount
        )

    def renderPercentageComplete(self, task_item):
        """Rend le pourcentage d'achèvement."""
        return self.renderedValue(
            task_item, task_item.percentageComplete, render.percentage
        )

    def renderPriority(self, task_item):
        """Rend la priorité."""
        return (
            self.renderedValue(task_item, task_item.priority, render.priority)
            + " "
        )

    def renderReminder(self, task_item, humanReadable=True):
        """Rend le rappel."""
        return self.renderedValue(
            task_item,
            task_item.reminder,
            lambda x: render.dateTime(x, humanReadable=humanReadable),
        )

    def renderedValue(self, item, getValue, renderValue, *extraRenderArgs):
        """Rend une valeur en tenant compte du mode récursif."""
        value = getValue(recursive=False)
        template = "%s"
        if self.isItemCollapsed(item):
            recursiveValue = getValue(recursive=True)
            if value != recursiveValue:
                value = recursiveValue
                template = "(%s)"
        return template % renderValue(value, *extraRenderArgs)

    # Méthodes de callback pour l'édition

    def onEditPlannedStartDateTime(self, item, newValue):
        """Gère l'édition de la date de début planifiée."""
        keep_delta = self.settings.get("view", "datestied") == "startdue"
        command.EditPlannedStartDateTimeCommand(
            items=[item], newValue=newValue, keep_delta=keep_delta
        ).do()

    def onEditDueDateTime(self, item, newValue):
        """Gère l'édition de la date d'échéance."""
        keep_delta = self.settings.get("view", "datestied") == "duestart"
        command.EditDueDateTimeCommand(
            items=[item], newValue=newValue, keep_delta=keep_delta
        ).do()

    def onEditActualStartDateTime(self, item, newValue):
        """Gère l'édition de la date de début réelle."""
        command.EditActualStartDateTimeCommand(
            items=[item], newValue=newValue
        ).do()

    def onEditCompletionDateTime(self, item, newValue):
        """Gère l'édition de la date d'achèvement."""
        command.EditCompletionDateTimeCommand(
            items=[item], newValue=newValue
        ).do()

    def onEditPercentageComplete(self, item, newValue):
        """Gère l'édition du pourcentage d'achèvement."""
        command.EditPercentageCompleteCommand(
            items=[item], newValue=newValue
        ).do()

    def onEditBudget(self, item, newValue):
        """Gère l'édition du budget."""
        command.EditBudgetCommand(items=[item], newValue=newValue).do()

    def onEditPriority(self, item, newValue):
        """Gère l'édition de la priorité."""
        command.EditPriorityCommand(items=[item], newValue=newValue).do()

    def onEditReminderDateTime(self, item, newValue):
        """Gère l'édition du rappel."""
        command.EditReminderDateTimeCommand(
            items=[item], newValue=newValue
        ).do()

    def onEditHourlyFee(self, item, newValue):
        """Gère l'édition du tarif horaire."""
        command.EditHourlyFeeCommand(items=[item], newValue=newValue).do()

    def onEditFixedFee(self, item, newValue):
        """Gère l'édition des frais fixes."""
        command.EditFixedFeeCommand(items=[item], newValue=newValue).do()


    def getRootItems(self):
        """Retourne les éléments racine selon le mode arbre/liste."""
        return (
            super().getRootItems()
            if self.isTreeViewer()
            else self.presentation()
        )

    def getItemParent(self, item):
        """Retourne le parent d'un élément selon le mode arbre/liste."""
        return super().getItemParent(item) if self.isTreeViewer() else None

    # def children(self, item=None):
    def get_tree_children(
        self, item=None
    ):  # Méthode existante dans basetk.Viewer
        """Retourne les enfants d'un élément selon le mode arbre/liste."""
        # return super().children(item) if (self.isTreeViewer() or item is None) else []
        return (
            super().get_tree_children(item)
            if (self.isTreeViewer() or item is None)
            else []
        )

    # Anciennes méthodes pour tkinter

    # l'erreur AttributeError: 'Taskviewer' object has no attribute 'tree'
    #
    # Cette erreur se produit après la première, dans tasktk.py,
    # car le widget créé (treectrltk.TreeListCtrl) est stocké
    # dans self.widget par la classe de base Viewer (dans basetk.py),
    # mais le code spécifique à la vue des tâches (_populate_tree dans tasktk.py)
    # s'attend à ce qu'il soit également accessible via self.tree.
    def _populate_tree(self):
        """Alias historique ; le rafraîchissement est géré par la base."""
        return self.refresh()


    # # def settingsSection(self):
    # @classmethod
    # def settingsSection(cls) -> str:
    #     """
    #     Retourne la section de paramétrage de la vue.
    #     Cette méthode de classe est utilisée par la fabrique de visionneuses.
    #     """
    #     # Do some custom logic here, if needed
    #     # ...
    #     return super().settingsSection()  # Call the superclass implementation
    #     # return "taskviewer"  # Non, utiliser la version de basetk.py reste la meilleure solution.

    # def refresh(self):

        # Cette méthode est notamment susceptible d'être appelée
        # par Viewer.onAttributeChanged() lorsqu'une tâche change d'attribut.
        #
        # Cela signifie que modifier la priorité, la date d'échéance
        # ou le sujet d'une seule tâche peut entraîner la destruction
        # et la reconstruction de toutes les lignes du Treeview.
        #
        # Il faudra, à terme, distinguer deux opérations :
        # Méthode	            Responsabilité
        # refresh()	            Reconstruction de la structure complète
        # refreshItems(*items)	Mise à jour des lignes concernées
        # _add_task_to_tree()	Insertion d'une tâche
        # _refresh_tasks()	    Construction de la hiérarchie
        #
        # Pour le moment, je conserverais refreshItems() tel quel
        # après avoir corrigé le mécanisme de suspension.
        # Le rafraîchissement partiel mérite un traitement séparé,
        # car certaines modifications peuvent également affecter le tri,
        # les filtres et les valeurs cumulées des parents.

    def is_visible(self):
        """Indique si le viewer Tk est actuellement affiché."""
        return bool(self.winfo_exists() and self.winfo_ismapped())

    def is_deletable(self) -> bool:
        """Détermine si le visualiseur peut être supprimé."""
        return True  # À adapter si votre application gère la suppression des onglets

    def onAdd(self, event=None):
        """Crée une tâche au moyen de la commande et de l'éditeur existants."""
        return uicommand.TaskNew(taskList=self.presentation(),
            settings=self.settings).doCommand(event)

    def onDelete(self, event=None):
        """Supprime les objets métier via la commande annulable."""
        if self.curselection(forceUpdate=True):
            self.deleteItemCommand().do()

    # curselection est sensé être dans Viewer !
    # def curselection(self) -> List[Any]:
    #     """Retourne la liste des tâches sélectionnées (simulation)."""
    #     # Ceci est une simulation, dans un vrai projet,
    #     # il faudrait lier les items aux objets de domaine
    #     # return [domain.task(self.tree.item(item, "text"), None, 0) for item in self.tree.selection()]
    #     return [domain.task.Task(self.tree.item(item, "text"), None, 0) for item in self.tree.selection()]

    # def presentation(self) -> List[Any]:
    #     """Retourne la liste complète des tâches (simulation)."""
    #     # Ceci est une simulation, dans un vrai projet, il faudrait retourner la liste des objets de domaine
    #     return self.taskFile.tasks()
    #     # Presentation doit être dans basetk.Viewer !


    # Méthodes abstraites héritées de ViewerContainer








    # Méthode dans basetk.ViewerWithColumns
    # # def visibleColumns(self):
    # def visibleColumns(self) -> List[str]:
    #     """
    #     Retourne la liste des colonnes visibles.
    #
    #     Returns :
    #         Liste des colonnes actuellement visibles.
    #     """
    #     return self.__visible_columns
    #     # return self.__get_task_columns()


    def curselection(self, forceUpdate=False):
        """Lit des objets métier, jamais les valeurs textuelles des colonnes."""
        if not self._widget_is_available(self.widget):
            return []
        if forceUpdate:
            self.updateSelection(sendViewerStatusEvent=False)
        return list(self.widget.curselection())

    def _createTaskControl(self, parent, control_class, **extra):
        """Construit le contrôle standard ou à cases avec le même contrat."""
        images = self.createImageList()
        self._columns = self._createColumns()
        options = self.widgetCreationKeywordArguments()
        options.update(extra)
        widget = control_class(
            parent,
            adapter=self,
            columns=self._columns,
            selectCommand=self.onSelect,
            editCommand=uicommand.Edit(viewer=self),
            dragAndDropCommand=uicommand.TaskDragAndDrop(
                taskList=self.presentation(), viewer=self),
            validateDrag=self.validateDrag,
            show_children=self.isTreeViewer,
            resizeableColumn=0,
            **options
        )
        widget.AssignImageList(images)
        return widget

    def _updateMinuteRefresher(self):
        """Active l'horloge seulement si une colonne dépend du temps courant."""
        refresher = getattr(self, 'minuteRefresher', None)
        if refresher is not None:
            if self.isVisibleColumnByName('timeLeft'):
                refresher.startClock()
            else:
                refresher.stopClock()

    def statusImageIndices(self, item):
        """Conserve les métadonnées historiques de l'icône de statut."""
        return {0: self.imageIndex.get(item.statusIconName(), -1)}


    # # Overide de Viewer.updateSelection pour Tkinter
    # def updateSelection(self, sendViewerStatusEvent=True):
    #     """Override pour utiliser le Treeview interne."""
    #     log.debug("Taskviewer.updateSelection :  Mise à jour de la sélection.")
    #
    #     try:
    #         if self.__tree is not None:
    #             newSelection = list(self.__tree.selection())
    #         else:
    #             newSelection = []
    #     except Exception as e:
    #         log.error(f"Taskviewer.updateSelection :  Erreur:  {e}")
    #         newSelection = []
    #
    #     if newSelection != self._Viewer__curselection:
    #         self._Viewer__curselection = newSelection
    #         if sendViewerStatusEvent:
    #             self.sendViewerStatusEvent()


# Points importants à noter et à adapter:
#
# CheckableTaskViewer :
# Il faut remplacer widgets.CheckTreeCtrl par une implémentation Tkinter.
# Une option serait d'utiliser un ttk.Treeview et d'ajouter des Checkbutton pour chaque élément.
# Il faudra gérer l'état des cases à cocher et les événements associés.
# imageList : La gestion des images est différente en Tkinter.
# Il faudra utiliser PhotoImage et les associer aux éléments de l'arbre.
#
#
# TaskStatsViewer :
# wx.lib.agw.piectrl.PieCtrl doit être remplacé par une solution Tkinter.
# On peut utiliser le Canvas pour dessiner le diagramme circulaire,
# ou utiliser une librairie externe comme matplotlib.
# Les méthodes SetShowEdges, SetHeight, GetLegend, SetTransparent, SetBackColour,
# SetLabelFont, Show, SetAngle, Refresh doivent être adaptées ou réimplémentées avec Tkinter.
#
#
# TaskInterdepsViewer :
# ScrolledPanel doit être remplacé par un équivalent Tkinter.
# Un Frame avec des barres de défilement peut faire l'affaire,
# mais il faudra gérer la logique de défilement.
# wx.BoxSizer est remplacé par des Frame et le gestionnaire de géométrie pack
# wx.Image et wx.Bitmap sont remplacés par PIL (Pillow) pour charger l'image
# et ImageTk.PhotoImage pour l'afficher dans un Label.
# wx.StaticBitmap est remplacé par un tk.Label qui affiche l'image.
# wx.CallAfter est remplacé par self.after pour exécuter du code après la mise à jour de l'interface.
# Il faut installer la librairie Pillow (pip install Pillow) pour que la gestion des images fonctionne.
#
#
# igraph :
# Il faut s'assurer que la librairie igraph est bien installée (pip install python-igraph).
#
#
# Gestion des couleurs :
# wx.Colour doit être remplacé par des chaînes de caractères représentant des couleurs en hexadécimal (ex: "#RRGGBB").
#
#
# Général:
# Tous les appels à des méthodes spécifiques à wxPython (ex: widget.Set..., widget.Get...) doivent être remplacés par leur équivalent Tkinter.
# Il faut gérer correctement les layouts avec pack, grid ou place.
#
#
# Twisted: Il faut bien comprendre le fonctionnement de Twisted pour l'intégration dans Tkinter,
# en particulier l'utilisation de deferToThread et inlineCallbacks.
#
# Ce code fournit une base de conversion, mais l'implémentation complète nécessitera
# un travail conséquent, en particulier pour les widgets complexes comme
# l'arbre avec cases à cocher et le diagramme circulaire.
# N'hésite pas à poser d'autres questions au fur et à mesure de ton avancement.
class CheckableTaskViewer(Taskviewer):
    """
    Visualiseur de tâches avec cases à cocher.

    Ce visualiseur permet de cocher ou décocher des tâches dans une arborescence.
    Il étend le `TaskViewer` en ajoutant des fonctionnalités liées à la gestion
    des cases à cocher pour chaque tâche.

    Méthodes :
        createWidget (self) : Crée le widget d'affichage avec des cases à cocher pour les tâches.
        onCheck (self, event, final) : Gère les événements liés au changement d'état des cases à cocher.
        getIsItemChecked (self, task) : Vérifie si une tâche est cochée.
        getItemParentHasExclusiveChildren (self, task) : Vérifie si une tâche parent a des enfants exclusifs.
    """

    # def createWidget(self):  # utilise encore l'ancienne signature du constructeur wxPython.
    def createWidget(self, parent):
        """Utilise le même contrôle métier avec le callback de cochage spécialisé."""
        return self._createTaskControl(
            parent,
            treectrltk.CheckTreeCtrl,
            checkCommand=self.onCheck
        )

    def onCheck(self, event, final=True):
        """Point d'extension métier, implémenté par le viewer des prérequis."""
        return None

    def getIsItemChecked(self, task):  # pylint: disable=W0613,W0621
        return False

        # @staticmethod

    def getItemParentHasExclusiveChildren(
        self, task
    ):  # pylint: disable=W0613,W0621
        return False


TaskViewer = Taskviewer  # API historique wx, même classe et mêmes réglages


class TaskStatsViewer(BaseTaskViewer):
    """Statistiques de la présentation filtrée, affichées sur un Canvas Tk."""

    defaultTitle = _('Task statistics')
    defaultBitmap = 'charts_icon'

    def __init__(self, parent, task_file, settings, **kwargs):
        kwargs.setdefault('settingsSection', 'taskstatsviewer')
        super().__init__(parent, task_file, settings, **kwargs)
        self._subscribe(self.onPieChartAngleChanged,
                        f'settings.{self.settingsSection()}.piechartangle')
        self._subscribe(self.onAttributeChanged, task.Task.statusChangedEventType())

    def createWidget(self, parent):
        """Retourne un contrôle qui satisfait le contrat RefreshAllItems/RefreshItems."""
        viewer = self
        class Chart(tk.Canvas):
            def RefreshAllItems(self, count=0):
                viewer.refreshParts()
            def RefreshItems(self, *items):
                viewer.refreshParts()
            def curselection(self):
                return []
        widget = Chart(parent, highlightthickness=0, width=360, height=300)
        widget.bind('<Configure>', lambda event: self.refresh(), add='+')
        return widget

    def createClipboardToolBarUICommands(self):
        return ()

    def createEditToolBarUICommands(self):
        return ()

    def createCreationToolBarUICommands(self):
        return (uicommand.TaskNew(taskList=self.presentation(), settings=self.settings),
                uicommand.TaskNewFromTemplateButton(taskList=self.presentation(),
                    settings=self.settings, bitmap='newtmpl'))

    def createActionToolBarUICommands(self):
        return tuple(uicommand.ViewerHideTasks(taskStatus=status,
            settings=self.settings, viewer=self) for status in task.Task.possibleStatuses()) + (
            uicommand.ViewerPieChartAngle(viewer=self, settings=self.settings),)

    def createModeToolBarUICommands(self):
        """Aucune commande d'expansion pour le graphique."""
        return ()

    def initLegend(self, widget):
        """La légende est dessinée avec les secteurs du graphique."""
        self.refreshParts()

    def refreshParts(self):
        """Redessine le diagramme et sa légende depuis le modèle courant."""
        if self._detached or not self._widget_is_available(self.widget):
            return
        canvas = self.widget
        canvas.delete('all')
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        statuses = list(task.Task.possibleStatuses())
        counts = self.presentation().nrOfTasksPerStatus()
        values = [counts.get(status, 0) for status in statuses]
        total = sum(values)
        legend_height = 22 * len(statuses)
        diameter = max(20, min(width - 24, height - legend_height - 24))
        x = (width - diameter) / 2
        y = 8
        angle = self.settings.getint(self.settingsSection(), 'piechartangle')
        if total:
            for status, value in zip(statuses, values):
                if not value:
                    continue
                sweep = 360 * value / total
                color = self.getFgColor(status)
                if value == total:
                    canvas.create_oval(x, y, x+diameter, y+diameter, fill=color, outline='')
                else:
                    canvas.create_arc(x, y, x+diameter, y+diameter,
                                      start=angle, extent=sweep, fill=color, outline='')
                angle += sweep
        else:
            canvas.create_oval(x, y, x+diameter, y+diameter, outline='#808080')
            canvas.create_text(width/2, y+diameter/2, text=_('No tasks'))
        for index, (status, value) in enumerate(zip(statuses, values)):
            top = y+diameter+8+22*index
            canvas.create_rectangle(10, top+3, 24, top+17,
                                    fill=self.getFgColor(status), outline='')
            percentage = int(100 * value / total) if total else 0
            canvas.create_text(31, top+10, anchor='w',
                               text=status.countLabel % (value, percentage))

    def getFgColor(self, status):
        """Lit la couleur configurée et conserve une couleur de secours valide."""
        section = 'fgcolor_dark' if self.settings.get('window', 'theme') == 'dark' else 'fgcolor'
        try:
            rgb = ast.literal_eval(self.settings.get(section, f'{status}tasks'))
            color = self.to_tk_color(rgb)
            if status == task.status.active and color == '#000000':
                return '#3366cc'
            self.winfo_rgb(color)
            return color
        except (ValueError, SyntaxError, TypeError, tk.TclError):
            return '#808080'

    def select(self, items):
        """Un diagramme agrégé ne sélectionne aucun objet individuel."""
        return None

    def isTreeViewer(self):
        return False

    def onPieChartAngleChanged(self, value):
        self.refresh()


try:
    import igraph
except ImportError:
    pass
else:

    class TaskInterdepsViewer(BaseTaskViewer):
        """Graphe des prérequis, calculé par igraph et dessiné par Tkinter."""
        defaultTitle = _('Tasks Interdependencies')
        defaultBitmap = 'graph_icon'

        def __init__(self, *args, **kwargs):
            kwargs.setdefault('settingsSection', 'taskinterdepsviewer')
            super().__init__(*args, **kwargs)
            for topic in (task.Task.dependenciesChangedEventType(),
                          task.Task.prerequisitesChangedEventType(),
                          task.Task.subjectChangedEventType(),
                          task.Task.budgetChangedEventType(),
                          task.Task.priorityChangedEventType()):
                if topic.startswith('pubsub'):
                    self._subscribe(self.onAttributeChanged, topic)
                else:
                    self.registerObserver(self.onAttributeChanged_Deprecated, eventType=topic)

        def createWidget(self, parent):
            """Construit un Canvas unique, sans image temporaire partagée."""
            viewer = self
            class GraphCanvas(tk.Canvas):
                def RefreshAllItems(self, count=0):
                    viewer._refresh()
                def RefreshItems(self, *items):
                    viewer._refresh()
                def curselection(self):
                    return []
            widget = GraphCanvas(parent, highlightthickness=0, width=500, height=350)
            widget.bind('<Configure>', lambda event: self.refresh(), add='+')
            return widget

        def createClipboardToolBarUICommands(self):
            return ()
        def createEditToolBarUICommands(self):
            return ()
        def createCreationToolBarUICommands(self):
            return ()
        def createModeToolBarUICommands(self):
            return ()
        def createActionToolBarUICommands(self):
            return tuple(uicommand.ViewerHideTasks(taskStatus=status,
                settings=self.settings, viewer=self) for status in task.Task.possibleStatuses())

        def isTreeViewer(self):
            return False

        def select(self, items):
            """La vue du graphe est informative et ne modifie pas les dépendances."""
            return None

        @staticmethod
        def determine_vertex_weight(budget, priority):
            """Borne la taille des sommets, même pour une priorité négative."""
            return max(8, min(30, 10 + math.sqrt(max(0, budget.total_seconds()/3600)) + priority))

        @staticmethod
        def convert_rgba_to_rgb(rgba):
            """Convertit les couleurs sans l'ancien bytes.decode('hex') de Python 2."""
            return BaseTaskViewer.to_tk_color(rgba) or '#64748b'

        def form_depend_graph(self):
            """Construit les arêtes orientées prérequis -> tâche, sans dupliquer les sommets."""
            vertices, edges = [], set()
            index = {}
            def add(item):
                key = item.id()
                if key not in index:
                    index[key] = len(vertices)
                    vertices.append(item)
                return index[key]
            for item in self.presentation():
                for prerequisite in item.prerequisites():
                    edges.add((add(prerequisite), add(item)))
            graph = igraph.Graph(n=len(vertices), edges=sorted(edges), directed=True)
            graph.vs['label'] = [item.subject() for item in vertices]
            visual_style = dict(vertex_color=[self.convert_rgba_to_rgb(item.foregroundColor(recursive=True))
                                              for item in vertices],
                                vertex_size=[self.determine_vertex_weight(item.budget(), item.priority())
                                             for item in vertices])
            return graph, visual_style

        def _refresh(self):
            """Dessine les relations dans le thread Tk, sans Cairo/Pillow ni fichier temporaire."""
            if self._detached or not self._widget_is_available(self.widget):
                return
            canvas = self.widget
            canvas.delete('all')
            width, height = canvas.winfo_width(), canvas.winfo_height()
            if width <= 1 or height <= 1:
                return
            graph, style = self.form_depend_graph()
            if not graph.vcount():
                canvas.create_text(width/2, height/2, text=_('No task dependencies'))
                return
            # Layout déterministe, y compris si un ancien fichier contient un cycle.
            layout = graph.layout_circle()
            points = list(layout)
            xs, ys = zip(*points)
            x_span, y_span = max(xs)-min(xs), max(ys)-min(ys)
            pad = min(60, width/4, height/4)
            points = [(pad+(x-min(xs))/x_span*(width-2*pad) if x_span else width/2,
                       pad+(y-min(ys))/y_span*(height-2*pad) if y_span else height/2)
                      for x, y in points]
            for a, b in graph.get_edgelist():
                x1, y1 = points[a]
                x2, y2 = points[b]
                length = math.hypot(x2-x1, y2-y1)
                if length:
                    ra, rb = style['vertex_size'][a], style['vertex_size'][b]
                    ux, uy = (x2-x1)/length, (y2-y1)/length
                    canvas.create_line(x1+ux*ra, y1+uy*ra, x2-ux*rb, y2-uy*rb,
                                       arrow='last', fill='#64748b', width=2)
            for i, (x, y) in enumerate(points):
                radius = style['vertex_size'][i]
                canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                                   fill=style['vertex_color'][i], outline='')
                canvas.create_text(x, y+radius+2, anchor='n', width=120,
                                   text=graph.vs[i]['label'])


# ============================================================================
# Code de démonstration
# ============================================================================
