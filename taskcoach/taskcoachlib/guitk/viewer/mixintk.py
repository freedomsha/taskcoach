# -*- coding: utf-8 -*-

"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>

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

Extensions coopératives des viewers Tkinter de Task Coach.

Les mixins précèdent les classes de base dans la MRO. Le modèle décoré
(filtres puis trieur) reste la source de vérité ; les widgets ne trient pas
les données métier. Les callbacks d'images utilisent le registre imageIndex
et les états 0 (normal) et 2 (développé), sans dépendance à wxPython.
Les dépôts sont décodés et résolus en objets métier par les contrôles.
"""

import ast
import logging
import os
from configparser import Error as ConfigError
from pathlib import Path
import tkinter as tk

from taskcoachlib import command
from taskcoachlib.domain import base, task, category, attachment
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.i18n import _

log = logging.getLogger(__name__)

_IMAGE_NORMAL = 0
_IMAGE_EXPANDED = 2


def _registerViewerImage(viewer, name):
    """Ajoute un nom d'image avant l'initialisation, sans muter la classe."""
    images = list(viewer.viewerImages)
    if name not in images:
        viewer.viewerImages = images + [name]


def _readSortKeys(settings, section, default):
    """Lit une liste de clés sans exécuter de code issu des réglages."""
    try:
        raw = settings.get(section, "sortby")
        keys = ast.literal_eval(raw) if isinstance(raw, str) else raw
        if not isinstance(keys, (list, tuple)) or not keys or not all(
            isinstance(key, str) and key and key != "-" and key.lstrip("-").isidentifier()
            and not key.startswith("--") for key in keys
        ):
            raise ValueError("Invalid sort keys")
        return list(keys)
    except (ValueError, SyntaxError, TypeError, KeyError, ConfigError):
        log.warning("Clés de tri invalides dans %s ; utilisation de %s", section, default)
        return list(default)


def _showEditor(dialog):
    """Affiche un Toplevel sans démarrer de boucle Tk imbriquée."""
    if dialog is None:
        return False
    try:
        if not dialog.winfo_exists():
            return False
        dialog.deiconify()
        dialog.lift()
        dialog.focus_set()
    except tk.TclError:
        return False
    return True


def _topLevelWindows(parent):
    """Parcourt les Toplevel, y compris ceux dont le parent est un éditeur."""
    pending = [parent]
    while pending:
        widget = pending.pop()
        try:
            if isinstance(widget, tk.Toplevel):
                yield widget
            pending.extend(widget.winfo_children())
        except tk.TclError:
            continue


class SearchableViewerMixin(object):
    """Ajoute la recherche au modèle décoré et à la barre d’outils."""

    def isSearchable(self):
        """Indique que le viewer prend en charge la recherche."""
        return True

    def createFilter(self, presentation):
        """Ajoute le filtre de recherche à la chaîne coopérative."""
        return base.SearchFilter(super().createFilter(presentation), **self.searchOptions())

    def searchOptions(self):
        """Construit les options du filtre, y compris le mode arborescent."""
        (
            searchString,
            matchCase,
            includeSubItems,
            searchDescription,
            regularExpression,
        ) = self.getSearchFilter()
        return dict(
            searchString=searchString,
            matchCase=matchCase,
            includeSubItems=includeSubItems,
            searchDescription=searchDescription,
            regularExpression=regularExpression,
            treeMode=self.isTreeViewer(),
        )

    def setSearchFilter(
        self,
        searchString,
        matchCase=False,
        includeSubItems=False,
        searchDescription=False,
        regularExpression=False,
    ):
        """Persiste les options et actualise le filtre de recherche du modèle."""
        section = self.settingsSection()
        self.settings.set(section, "searchfilterstring", searchString)
        self.settings.set(section, "searchfiltermatchcase", str(matchCase))
        self.settings.set(
            section, "searchfilterincludesubitems", str(includeSubItems)
        )
        self.settings.set(section, "searchdescription", str(searchDescription))
        self.settings.set(section, "regularexpression", str(regularExpression))
        self.presentation().setSearchFilter(
            searchString,
            matchCase=matchCase,
            includeSubItems=includeSubItems,
            searchDescription=searchDescription,
            regularExpression=regularExpression,
        )

    def getSearchFilter(self):
        """Lit les cinq réglages de recherche dans leur ordre historique."""
        section = self.settingsSection()
        searchString = self.settings.get(section, "searchfilterstring")
        matchCase = self.settings.getboolean(section, "searchfiltermatchcase")
        includeSubItems = self.settings.getboolean(
            section, "searchfilterincludesubitems"
        )
        searchDescription = self.settings.getboolean(
            section, "searchdescription"
        )
        regularExpression = self.settings.getboolean(
            section, "regularexpression"
        )
        return (
            searchString,
            matchCase,
            includeSubItems,
            searchDescription,
            regularExpression,
        )

    def createToolBarUICommands(self):
        """Ajoute le champ de recherche après les commandes héritées."""
        searchUICommand = uicommand.Search(viewer=self, settings=self.settings)
        return tuple(super().createToolBarUICommands()) + (1, searchUICommand)


class FilterableViewerMixin(object):
    """Expose les commandes de filtre de catégories et de réinitialisation."""

    def __init__(self, *args, **kwargs):
        """Initialise l’état du mixin avant de poursuivre la MRO."""
        log.debug(
            "FilterableViewerMixin.__init__ : initialisation d'une visionneuse filtrable."
        )
        self.__filterUICommands = None
        super().__init__(*args, **kwargs)
        log.debug("FilterableViewerMixin initialisé !")

    def isFilterable(self):
        """Indique que le viewer prend en charge les filtres."""
        return True

    def getFilterUICommands(self):
        """Réutilise les commandes fixes et reconstruit le menu des catégories."""
        if self.__filterUICommands is None:
            self.__filterUICommands = list(self.createFilterUICommands())
        return (self.__filterUICommands[:2] + self.createCategoryFilterCommands()
                + self.__filterUICommands[2:])

    def createFilterUICommands(self):
        """Construit les commandes fixes du menu de filtrage."""
        return [
            uicommand.ResetFilter(viewer=self),
            uicommand.CategoryViewerFilterChoice(settings=self.settings),
            None,
        ]

    def createToolBarUICommands(self):
        """Compose les commandes de barre d’outils sans remplacer celles de la MRO."""
        clearUICommand = uicommand.ResetFilter(viewer=self)
        return tuple(super().createToolBarUICommands()) + (clearUICommand,)

    def resetFilter(self):
        """Réinitialise les filtres applicables à ce viewer."""
        self.taskFile.categories().resetAllFilteredCategories()

    def hasFilter(self):
        """Indique si au moins une catégorie filtrante est active."""
        return bool(self.taskFile.categories().filteredCategories())

    def createCategoryFilterCommands(self):
        """Construit le sous-menu des catégories actuellement disponibles."""
        categories = self.taskFile.categories()
        commands = [
            _("&Categories"),
            uicommand.ResetCategoryFilter(categories=categories),
        ]
        if categories:
            commands.append(None)
            commands.extend(
                self.createToggleCategoryFilterCommands(categories.rootItems())
            )
        return [tuple(commands)]

    def createToggleCategoryFilterCommands(self, categories):
        """Trie les catégories par sujet et construit leurs sous-menus récursivement."""
        categories = list(categories)
        categories.sort(key=lambda category: category.subject())
        commands = [
            uicommand.ToggleCategoryFilter(category=eachCategory)
            for eachCategory in categories
        ]
        categoriesWithChildren = [
            eachCategory
            for eachCategory in categories
            if eachCategory.children()
        ]
        if categoriesWithChildren:
            commands.append(None)
            for eachCategory in categoriesWithChildren:
                subCommands = [
                    _("%s (subcategories)") % eachCategory.subject()
                ]
                subCommands.extend(
                    self.createToggleCategoryFilterCommands(
                        eachCategory.children()
                    )
                )
                commands.append(tuple(subCommands))
        return commands


class FilterableViewerForCategorizablesMixin(FilterableViewerMixin):
    """Filtre les objets catégorisables selon les catégories actives."""

    def createFilter(self, items):
        """Décore la présentation par le filtre global de catégories."""
        return category.filter.CategoryFilter(
            super().createFilter(items), categories=self.taskFile.categories(),
            treeMode=self.isTreeViewer(),
            filterOnlyWhenAllCategoriesMatch=self.settings.getboolean("view", "categoryfiltermatchall"),
        )


class FilterableViewerForTasksMixin(FilterableViewerForCategorizablesMixin):
    """Combine le filtre de catégories, les statuts et les tâches composites."""

    def createFilter(self, items):
        """Ajoute le filtre de statuts et de tâches composites."""
        return task.filter.ViewFilter(super().createFilter(items),
                                     treeMode=self.isTreeViewer(), **self.viewFilterOptions())

    def viewFilterOptions(self):
        """Retourne les options de visibilité des tâches."""
        return dict(
            hideCompositeTasks=self.isHidingCompositeTasks(),
            statusesToHide=self.hiddenTaskStatuses(),
        )

    def hideTaskStatus(self, status, hide=True):
        """Persiste et applique la visibilité du statut indiqué."""
        self.__setBooleanSetting(f"hide{status}tasks", hide)
        self.presentation().hideTaskStatus(status, hide)

    def showOnlyTaskStatus(self, status):
        """Masque tous les statuts sauf celui indiqué."""
        for taskStatus in task.Task.possibleStatuses():
            self.hideTaskStatus(taskStatus, hide=status != taskStatus)

    def isHidingTaskStatus(self, status):
        """Lit le réglage de masquage du statut indiqué."""
        return self.__getBooleanSetting(f"hide{status}tasks")

    def hiddenTaskStatuses(self):
        """Retourne les statuts actuellement masqués."""
        return [
            status
            for status in task.Task.possibleStatuses()
            if self.isHidingTaskStatus(status)
        ]

    def hideCompositeTasks(self, hide=True):
        """Persiste et applique le masquage des tâches composites."""
        self.__setBooleanSetting("hidecompositetasks", hide)
        self.presentation().hideCompositeTasks(hide)

    def isHidingCompositeTasks(self):
        """Lit le réglage de masquage des tâches composites."""
        return self.__getBooleanSetting("hidecompositetasks")

    def resetFilter(self):
        """Réinitialise les catégories, statuts et composites en mode liste."""
        super().resetFilter()
        for status in task.Task.possibleStatuses():
            self.hideTaskStatus(status, False)
        if not self.isTreeViewer():
            # Only reset this filter when in list mode, since it only applies
            # to list mode
            self.hideCompositeTasks(False)

    def hasFilter(self):
        """Indique si un filtre de catégories ou de tâches est actif."""
        return bool(super().hasFilter() or self.presentation().hasFilter())

    def createFilterUICommands(self):
        """Construit les commandes fixes du menu de filtrage."""
        return (
            super().createFilterUICommands()
            + [
                uicommand.ViewerHideTasks(
                    taskStatus, viewer=self, settings=self.settings
                )
                for taskStatus in task.Task.possibleStatuses()
            ]
            + [uicommand.ViewerHideCompositeTasks(viewer=self)]
        )

    def __getBooleanSetting(self, setting):
        """Lit un réglage booléen dans la section du viewer."""
        return self.settings.getboolean(self.settingsSection(), setting)

    def __setBooleanSetting(self, setting, booleanValue):
        """Écrit un réglage booléen dans la section du viewer."""
        self.settings.setboolean(self.settingsSection(), setting, booleanValue)


class SortableViewerMixin(object):
    """Gère le trieur métier, ses paramètres et ses notifications."""

    def __init__(self, *args, **kwargs):
        """Prépare le cache et le sujet PubSub avant la construction du viewer."""
        self._sortUICommands = []
        self._sortEventTopic = None
        super().__init__(*args, **kwargs)

    def isSortable(self):
        """Indique que le viewer dispose d’un trieur métier."""
        return True

    def registerPresentationObservers(self):
        """Enregistre le tri via le registre PubSub de basetk.Viewer."""
        if self._detached:
            return
        super().registerPresentationObservers()
        topic = self.presentation().sortEventType()
        if self._sortEventTopic != topic:
            if self._sortEventTopic is not None:
                self._unsubscribe(self.onSortOrderChanged, self._sortEventTopic)
            self._subscribe(self.onSortOrderChanged, topic)
            self._sortEventTopic = topic

    def detach(self):
        """Désabonne le tri avant la libération de la présentation par Viewer."""
        if self._sortEventTopic is not None:
            self._unsubscribe(self.onSortOrderChanged, self._sortEventTopic)
            self._sortEventTopic = None
        # Les refreshers appartiennent aux viewers qui les ont créés.
        super().detach()

    def onSortOrderChanged(self, sender):
        """Rafraîchit uniquement le viewer propriétaire de ce trieur."""
        if self._detached or sender is not self.presentation():
            return
        self.refresh()
        if not self.isRefreshSuspended():
            self.updateSelection(sendViewerStatusEvent=False)
        self.sendViewerStatusEvent()

    def createSorter(self, presentation):
        """Construit le trieur du viewer autour de la présentation filtrée."""
        return self.SorterClass(presentation, **self.sorterOptions())

    def sorterOptions(self):
        """Retourne les paramètres de tri transmis au modèle."""
        return dict(
            sortBy=self.sortKey(), sortCaseSensitive=self.isSortCaseSensitive()
        )

    def sortBy(self, sortKey):
        """Modifie le critère de tri et persiste les clés résultantes."""
        self.presentation().sortBy(sortKey)
        self.settings.set(
            self.settingsSection(),
            "sortby",
            str(self.presentation().sortKeys()),
        )

    def isSortedBy(self, sortKey):
        """Teste la clé principale, indépendamment du sens du tri."""
        sortKeys = getattr(self.presentation(), "sortKeys", None)
        keys = sortKeys() if callable(sortKeys) else ()
        return bool(keys and keys[0] in (sortKey, "-" + sortKey))

    def sortKey(self):
        """Retourne les clés persistées, sans eval(), ou le tri par sujet."""
        return _readSortKeys(self.settings, self.settingsSection(), ["subject"])

    def isSortOrderAscending(self):
        """Retourne un booléen ; False si aucune clé principale n'existe."""
        sortKeys = getattr(self.presentation(), "sortKeys", None)
        keys = sortKeys() if callable(sortKeys) else ()
        return bool(keys and not keys[0].startswith("-"))

    def setSortOrderAscending(self, ascending=True):
        """Applique le sens de tri puis mémorise les clés résultantes."""
        self.presentation().sortAscending(ascending)
        self.settings.set(
            self.settingsSection(),
            "sortby",
            str(self.presentation().sortKeys()),
        )

    def isSortCaseSensitive(self):
        """Lit le réglage de sensibilité à la casse."""
        return self.settings.getboolean(
            self.settingsSection(), "sortcasesensitive"
        )

    def setSortCaseSensitive(self, sortCaseSensitive=True):
        """Applique et persiste la sensibilité à la casse."""
        self.settings.set(
            self.settingsSection(), "sortcasesensitive", str(sortCaseSensitive)
        )
        self.presentation().sortCaseSensitive(sortCaseSensitive)

    def getSortUICommands(self):
        """Retourne les commandes de tri, construites à la première demande."""
        if not self._sortUICommands:
            self.createSortUICommands()
        return self._sortUICommands

    def createSortUICommands(self):
        """(Re)Create the UICommands for sorting. These UICommands are put
        in the View->Sort menu and are used when the user clicks a column
        header."""
        self._sortUICommands = self.createSortOrderUICommands()
        sortByCommands = self.createSortByUICommands()
        if sortByCommands:
            self._sortUICommands.append(None)  # Separator
            self._sortUICommands.extend(sortByCommands)

    def createSortOrderUICommands(self):
        """Create the UICommands for changing sort order, like ascending/
        descending, and match case."""
        return [
            uicommand.ViewerSortOrderCommand(viewer=self),
            uicommand.ViewerSortCaseSensitive(viewer=self),
        ]

    def createSortByUICommands(self):
        """Create the UICommands for changing what the items are sorted by,
        i.e. the columns."""
        return [
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="subject",
                menuText=_("Sub&ject"),
                helpText=self.sortBySubjectHelpText,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="description",
                menuText=_("&Description"),
                helpText=self.sortByDescriptionHelpText,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="creationDateTime",
                menuText=_("&Creation date"),
                helpText=self.sortByCreationDateTimeHelpText,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="modificationDateTime",
                menuText=_("&Modification date"),
                helpText=self.sortByModificationDateTimeHelpText,
            ),
        ]


class SortableViewerForEffortMixin(SortableViewerMixin):
    """Limite le tri des efforts à leur période, dans les deux sens."""

    def createSortOrderUICommands(self):
        """Create the UICommands for changing sort order. The only
        option for efforts is ascending/descending at the moment."""
        return [uicommand.ViewerSortOrderCommand(viewer=self)]

    def createSortByUICommands(self):
        """Create the UICommands for changing what the items are sorted by,
        i.e. the columns. Currently, effort is always sorted by period."""
        return []

    def sortKey(self):
        """Les efforts restent triés par période, avec le sens mémorisé."""
        keys = _readSortKeys(self.settings, self.settingsSection(), ["-period"])
        return [keys[0]] if keys[0] in ("period", "-period") else ["-period"]

    def createSorter(self, presentation):
        """Rétablit le sens car EffortSorter impose initialement -period."""
        sorter = super().createSorter(presentation)
        sorter.sortAscending(self.sortKey()[0] == "period")
        return sorter


class ManualOrderingMixin(object):
    """Ajoute le critère de tri manuel et ses métadonnées graphiques."""

    def __init__(self, *args, **kwargs):
        """Enregistre l'icône d'ordre manuel avant la création du registre."""
        _registerViewerImage(self, "sort")
        super().__init__(*args, **kwargs)

    def createSortByUICommands(self):
        """Compose les critères de tri disponibles pour ce type de viewer."""
        return [
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="ordering",
                menuText=_("&Manual ordering"),
                helpText=self.sortByOrderingHelpText,
            )
        ] + super().createSortByUICommands()

    def orderingImageIndices(self, item):
        """Retourne l'indice de l'icône de réordonnancement pour les deux états."""
        index = self.imageIndex.get("sort", -1)
        return {_IMAGE_NORMAL: index, _IMAGE_EXPANDED: index}


class SortableViewerForCategoriesMixin(
    ManualOrderingMixin, SortableViewerMixin
):
    """Spécialise les commandes de tri pour les catégories."""

    sortBySubjectHelpText = _("Sort categories by subject")
    sortByDescriptionHelpText = _("Sort categories by description")
    sortByCreationDateTimeHelpText = _("Sort categories by creation date")
    sortByModificationDateTimeHelpText = _(
        "Sort categories by last modification date"
    )
    sortByOrderingHelpText = _("Sort categories manually")


class SortableViewerForCategorizablesMixin(SortableViewerMixin):
    """Ajoute le tri par catégorie aux critères communs."""

    def createSortByUICommands(self):
        """Compose les critères de tri disponibles pour ce type de viewer."""
        commands = super().createSortByUICommands()
        commands.append(
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="categories",
                menuText=_("&Category"),
                helpText=self.sortByCategoryHelpText,
            )
        )
        return commands


class SortableViewerForAttachmentsMixin(SortableViewerForCategorizablesMixin):
    """Spécialise les commandes de tri pour les pièces jointes."""

    sortBySubjectHelpText = _("Sort attachments by subject")
    sortByDescriptionHelpText = _("Sort attachments by description")
    sortByCategoryHelpText = _("Sort attachments by category")
    sortByCreationDateTimeHelpText = _("Sort attachments by creation date")
    sortByModificationDateTimeHelpText = _(
        "Sort attachments by last modification date"
    )


class SortableViewerForNotesMixin(
    ManualOrderingMixin, SortableViewerForCategorizablesMixin
):
    """Spécialise le tri des notes et leur ordre manuel."""

    sortBySubjectHelpText = _("Sort notes by subject")
    sortByDescriptionHelpText = _("Sort notes by description")
    sortByCategoryHelpText = _("Sort notes by category")
    sortByCreationDateTimeHelpText = _("Sort notes by creation date")
    sortByModificationDateTimeHelpText = _(
        "Sort notes by last modification date"
    )
    sortByOrderingHelpText = _("Sort notes manually")


class SortableViewerForTasksMixin(
    ManualOrderingMixin, SortableViewerForCategorizablesMixin
):
    """Ajoute les critères de tri des tâches et la priorité de statut."""

    SorterClass = task.sorter.Sorter
    sortBySubjectHelpText = _("Sort tasks by subject")
    sortByDescriptionHelpText = _("Sort tasks by description")
    sortByCategoryHelpText = _("Sort tasks by category")
    sortByCreationDateTimeHelpText = _("Sort tasks by creation date")
    sortByModificationDateTimeHelpText = _(
        "Sort tasks by last modification date"
    )
    sortByOrderingHelpText = _("Sort tasks manually")

    def __init__(self, *args, **kwargs):
        """Initialise l’état du mixin avant de poursuivre la MRO."""
        self.__sortKeyUnchangedCount = 0
        super().__init__(*args, **kwargs)

    def sortBy(self, sortKey):
        # If the user clicks the same column for the third time, toggle
        # the SortyByTaskStatusFirst setting:
        """Inverse la priorité du statut tous les deux clics répétés sur le même critère."""
        if self.isSortedBy(sortKey):
            self.__sortKeyUnchangedCount += 1
        else:
            self.__sortKeyUnchangedCount = 0
        if self.__sortKeyUnchangedCount > 1:
            self.setSortByTaskStatusFirst(not self.isSortByTaskStatusFirst())
            self.__sortKeyUnchangedCount = 0
        super().sortBy(sortKey)

    def isSortByTaskStatusFirst(self):
        """Lit le réglage de priorité du statut des tâches."""
        return self.settings.getboolean(
            self.settingsSection(), "sortbystatusfirst"
        )

    def setSortByTaskStatusFirst(self, sortByTaskStatusFirst):
        """Applique et persiste le tri prioritaire par statut."""
        self.settings.set(
            self.settingsSection(),
            "sortbystatusfirst",
            str(sortByTaskStatusFirst),
        )
        self.presentation().sortByTaskStatusFirst(sortByTaskStatusFirst)

    def sorterOptions(self):
        """Retourne les paramètres de tri transmis au modèle."""
        options = super().sorterOptions()
        options.update(
            treeMode=self.isTreeViewer(),
            sortByTaskStatusFirst=self.isSortByTaskStatusFirst(),
        )
        return options

    def createSortOrderUICommands(self):
        """Construit les commandes de sens et options de tri."""
        commands = super().createSortOrderUICommands()
        commands.append(uicommand.ViewerSortByTaskStatusFirst(viewer=self))
        return commands

    def createSortByUICommands(self):
        """Compose les critères de tri disponibles pour ce type de viewer."""
        commands = super().createSortByUICommands()
        for menuText, helpText, value in [
            (
                _("&Planned start date"),
                _("Sort tasks by planned start date"),
                "plannedStartDateTime",
            ),
            (_("&Due date"), _("Sort tasks by due date"), "dueDateTime"),
            (
                _("&Completion date"),
                _("Sort tasks by completion date"),
                "completionDateTime",
            ),
            (
                _("&Prerequisites"),
                _("Sort tasks by prerequisite tasks"),
                "prerequisites",
            ),
            (
                _("&Dependents"),
                _("Sort tasks by dependent tasks"),
                "dependencies",
            ),
            (_("&Time left"), _("Sort tasks by time left"), "timeLeft"),
            (
                _("&Percentage complete"),
                _("Sort tasks by percentage complete"),
                "percentageComplete",
            ),
            (_("&Recurrence"), _("Sort tasks by recurrence"), "recurrence"),
            (_("&Budget"), _("Sort tasks by budget"), "budget"),
            (_("&Time spent"), _("Sort tasks by time spent"), "timeSpent"),
            (_("Budget &left"), _("Sort tasks by budget left"), "budgetLeft"),
            (_("&Priority"), _("Sort tasks by priority"), "priority"),
            (_("&Hourly fee"), _("Sort tasks by hourly fee"), "hourlyFee"),
            (_("&Fixed fee"), _("Sort tasks by fixed fee"), "fixedFee"),
            (_("&Revenue"), _("Sort tasks by revenue"), "revenue"),
            (
                _("&Reminder"),
                _("Sort tasks by reminder date and time"),
                "reminder",
            ),
        ]:
            commands.append(uicommand.ViewerSortByCommand(
                viewer=self, value=value, menuText=menuText, helpText=helpText,
            ))
        return commands


class AttachmentDropTargetMixin(object):
    """Connecte les dépôts externes aux commandes métier et aux éditeurs Tk."""

    def widgetCreationKeywordArguments(self):
        """Transmet les callbacks métier aux contrôles list/tree compatibles."""
        kwargs = super().widgetCreationKeywordArguments()
        kwargs.update(onDropURL=self.onDropURL, onDropFiles=self.onDropFiles,
                      onDropMail=self.onDropMail)
        return kwargs

    def _addAttachments(self, attachments, item, **itemDialogKwargs):
        """Ajoute les pièces jointes via une commande annulable, ou crée un item."""
        attachments = list(attachments)
        if not attachments:
            return False
        if getattr(self, "_detached", False):
            return False
        log.debug("Dépôt de %d pièce(s) jointe(s) sur %s", len(attachments), type(item).__name__)
        if item is None:
            if "subject" not in itemDialogKwargs:
                itemDialogKwargs["subject"] = attachments[0].subject()
            # Les valeurs de dates Task ne doivent pas polluer les notes/catégories.
            if issubclass(self.newItemCommandClass(), command.NewTaskCommand):
                self._setDefaultTaskDates(itemDialogKwargs)
            dialog = self.newItemDialog(bitmap="new", attachments=attachments, **itemDialogKwargs)
            return _showEditor(dialog)
        command.AddAttachmentCommand(self.presentation(), [item], attachments=attachments).do()
        # La commande est déjà exécutée : un défaut d'éditeur ne doit pas faire
        # croire au backend DnD que le dépôt a échoué et provoquer un doublon.
        try:
            self._openItemEditorOnAttachmentsTab(item, attachments)
        except Exception:
            log.exception("Pièces jointes ajoutées, mais ouverture de l'éditeur impossible")
        return True

    def _openItemEditorOnAttachmentsTab(self, item, newAttachments=None):
        """Réutilise l'éditeur du propriétaire et ouvre celui des nouveaux fichiers.

        Import local : editor importe lui-même des viewers. Les fenêtres sont
        parcourues depuis la racine Tk, et non uniquement depuis ce panneau.
        """
        from taskcoachlib.guitk.dialog import editor
        from taskcoachlib.domain import note

        if isinstance(item, task.Task):
            editorClass, container = editor.TaskEditor, self.taskFile.tasks()
        elif isinstance(item, category.Category):
            editorClass, container = editor.CategoryEditor, self.taskFile.categories()
        elif isinstance(item, note.Note):
            editorClass, container = editor.NoteEditor, self.taskFile.notes()
        else:
            return None

        root = self.winfo_toplevel()
        while root.master is not None:
            root = root.master.winfo_toplevel()
        itemEditor = next((window for window in _topLevelWindows(root)
                           if isinstance(window, editorClass)
                           and any(obj is item for obj in getattr(window, "_items", ()))), None)
        if itemEditor is None:
            itemEditor = editorClass(self.winfo_toplevel(), [item], self.settings,
                                     container, self.taskFile, bitmap="edit", columnName="attachments")
        if not _showEditor(itemEditor):
            return None
        # L'éditeur programme déjà son focus initial via after(0). Attendre
        # after_idle évite de voir cette sélection écraser celle du dépôt.
        attachments = list(newAttachments or ())

        def finishOpeningEditors():
            """Sélectionne la page, puis ouvre si nécessaire l'éditeur enfant."""
            try:
                if not itemEditor.winfo_exists():
                    return
                interior = getattr(itemEditor, "_interior", None)
                if interior is not None:
                    for page in interior.winfo_children():
                        if getattr(page, "pageName", None) == "attachments":
                            interior.select(page)
                            break
                    else:
                        interior.setFocus("attachments")
                if attachments:
                    child = editor.AttachmentEditor(
                        itemEditor, attachments, self.settings,
                        attachment.AttachmentList(item.attachments()), self.taskFile,
                        bitmap="edit", columnName="subject",
                    )
                    _showEditor(child)
            except Exception:
                log.exception("Impossible de terminer l'ouverture des éditeurs après le dépôt")

        itemEditor.after_idle(finishOpeningEditors)
        return itemEditor

    def onDropURL(self, item, url, **kwargs):
        """Traite une URL déjà décodée par le widget."""
        if not url:
            return False
        return self._addAttachments([attachment.URIAttachment(url)], item, **kwargs)

    def onDropFiles(self, item, filenames, **kwargs):
        """Convertit fichiers et répertoires en pièces jointes appropriées."""
        if isinstance(filenames, (str, os.PathLike)):
            filenames = [filenames]
        attachmentBase = self.settings.get("file", "attachmentbase")
        attachments = []
        for filename in filenames:
            if not filename:
                continue
            filename = os.fspath(filename)
            if os.path.isdir(filename):
                attachments.append(attachment.URIAttachment(Path(filename).absolute().as_uri()))
            else:
                if attachmentBase:
                    filename = attachment.getRelativePath(filename, attachmentBase)
                attachments.append(attachment.FileAttachment(filename))
        return self._addAttachments(attachments, item, **kwargs)

    def onDropMail(self, item, mail, **kwargs):
        """Ajoute un message fourni par le backend de messagerie.

        Un mailto: seul est une URI, pas le contenu d'un message lisible.
        """
        if not mail:
            return False
        if isinstance(mail, str) and mail.lower().startswith("mailto:"):
            return self.onDropURL(item, mail, **kwargs)
        att = attachment.MailAttachment(mail)
        if item is None:
            subject, content = att.read()
            kwargs.setdefault("subject", subject)
            kwargs.setdefault("description", content)
        return self._addAttachments([att], item, **kwargs)

    def _setDefaultTaskDates(self, kwargs):
        """Applique seulement les dates de tâche préréglées et non explicites."""
        defaults = (
            ("defaultplannedstartdatetime", "plannedStartDateTime", task.Task.suggestedPlannedStartDateTime),
            ("defaultduedatetime", "dueDateTime", task.Task.suggestedDueDateTime),
            ("defaultactualstartdatetime", "actualStartDateTime", task.Task.suggestedActualStartDateTime),
            ("defaultcompletiondatetime", "completionDateTime", task.Task.suggestedCompletionDateTime),
            ("defaultreminderdatetime", "reminder", task.Task.suggestedReminderDateTime),
        )
        for setting, key, suggested in defaults:
            if key not in kwargs and self.settings.get("view", setting).startswith("preset"):
                kwargs[key] = suggested()


class NoteColumnMixin(object):
    """Fournit les métadonnées de la colonne des notes."""

    def noteImageIndices(self, item):
        """Retourne l'indice normal, ou -1 lorsque l'icône ne s'applique pas."""
        return {_IMAGE_NORMAL: self.imageIndex.get("note_icon", -1) if item.notes() else -1}

    def __init__(self, *args, **kwargs):
        """Enregistre l'icône avant la construction du contrôle."""
        _registerViewerImage(self, "note_icon")
        super().__init__(*args, **kwargs)


class AttachmentColumnMixin(object):
    """Fournit les métadonnées de la colonne des pièces jointes."""

    def attachmentImageIndices(self, item):
        """Retourne l'indice normal, ou -1 lorsque l'icône ne s'applique pas."""
        return {_IMAGE_NORMAL: self.imageIndex.get("paperclip_icon", -1) if item.attachments() else -1}

    def __init__(self, *args, **kwargs):
        """Enregistre l'icône avant la construction du contrôle."""
        _registerViewerImage(self, "paperclip_icon")
        super().__init__(*args, **kwargs)
