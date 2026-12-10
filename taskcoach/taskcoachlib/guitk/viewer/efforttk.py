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

Visualiseurs Tkinter des efforts, détaillés ou agrégés.
"""
import logging

from pubsub import pub
from taskcoachlib import command, domain, render
from taskcoachlib.domain import date
from taskcoachlib.domain.base import filter
from taskcoachlib.domain.category.filter import CategoryFilter
from taskcoachlib.domain.effort import (
    BaseCompositeEffort, Effort, EffortAggregator, EffortList,
    EffortSorter,
)
from taskcoachlib.guitk import menutk
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk.viewer import basetk, mixintk, refreshertk
from taskcoachlib.i18n import _
from taskcoachlib.widgetstk import itemctrltk, listctrltk

log = logging.getLogger(__name__)

AGGREGATIONS = ("details", "day", "week", "month")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

class Effortviewer(
    mixintk.FilterableViewerForCategorizablesMixin,
    mixintk.SortableViewerForEffortMixin,
    mixintk.SearchableViewerMixin,
    basetk.SortableViewerWithColumns,
    basetk.ListViewer,
):
    """
    Vue des efforts pour Tkinter.
    """
    defaultTitle = _("Effort")
    defaultBitmap = "clock_icon"
    SorterClass = EffortSorter

    def __init__(self, parent, taskFile, settings, *args, **kwargs):
        """Prépare les états utilisés pendant la construction coopérative."""
        kwargs.setdefault("settingsSection", "effortviewer")
        self.__tasksToShowEffortFor = tuple(kwargs.pop("tasksToShowEffortFor", ()) or ())
        self.aggregation = "details"
        self.__domainObjectsToView = None
        self.__ownsDomainSource = False
        self.__pendingRebuild = False
        self.__pendingSourceChange = False
        self.__rebuilding = False
        self.secondRefresher = None
        super().__init__(parent, taskFile, settings, *args, **kwargs)
        self.secondRefresher = refreshertk.SecondRefresher(
            self, Effort.trackingChangedEventType(), onRefresh=self._refreshTrackedEffort
        )
        self.__initModeToolBarUICommands()
        self.registerObserver(self.onAttributeChanged_Deprecated,
                              eventType=Effort.appearanceChangedEventType())
        section = self.settingsSection()
        for key in ("round", "alwaysroundup", "consolidateeffortspertask"):
            self._subscribe(self.onRoundingChanged, f"settings.{section}.{key}")
        self._subscribe(self.on_aggregation_changed, f"settings.{section}.aggregation")
        self._subscribe(self.onHourDisplayChanged, "settings.feature.decimaltime")

    def selectableColumns(self):
        """Colonnes applicables au mode d'agrégation actuel."""
        return [column for column in self.columns() if self._columnAllowed(column.name())]

    def tasksToShowEffortFor(self):
        """Retourne les tâches explicitement associées au viewer."""
        return self.__tasksToShowEffortFor

    def onRoundingChanged(self, value):  # pylint: disable=W0613
        """Synchronise les commandes et actualise les valeurs affichées."""
        self.__initRoundingToolBarUICommands()
        self.refresh()

    def onHourDisplayChanged(self, value):
        """Actualise la représentation décimale ou horaire."""
        self.refresh()

    def __initModeToolBarUICommands(self):
        """Synchronise les contrôles de mode et d’arrondi."""
        if not hasattr(self, "aggregationUICommand"):
            return
        self.aggregationUICommand.setChoice(self.aggregation)
        self.__initRoundingToolBarUICommands()

    def __initRoundingToolBarUICommands(self):
        """Active les réglages uniquement pour les modes agrégés."""
        if not hasattr(self, "roundingUICommand"):
            return
        aggregated = self.isShowingAggregatedEffort()
        rounding = self.__round_precision() if aggregated else 0
        self.roundingUICommand.setChoice(rounding)
        self.roundingUICommand.enable(aggregated)
        self.alwaysRoundUpUICommand.setValue(self.__always_round_up())
        self.alwaysRoundUpUICommand.enable(aggregated and rounding != 0)
        self.consolidateEffortsPerTaskUICommand.setValue(
            self.__consolidate_efforts_per_task()
        )
        self.consolidateEffortsPerTaskUICommand.enable(aggregated and rounding != 0)

    def domainObjectsToView(self):
        """Retourne les tâches du fichier ou le périmètre local, observable."""
        if self.__domainObjectsToView is None:
            selected = list(self.tasksToShowEffortFor())
            if self.__displayingNewTasks(selected):
                # Une tâche en cours de création n'appartient pas encore au fichier.
                self.__domainObjectsToView = domain.task.TaskList(selected)
                self.__ownsDomainSource = True
            elif selected:
                self.__domainObjectsToView = domain.base.SelectedItemsFilter(
                    self.taskFile.tasks(), selectedItems=selected
                )
                self.__ownsDomainSource = True
            else:
                # Comportement historique : sans sélection, tous les efforts.
                self.__domainObjectsToView = self.taskFile.tasks()
                self.__ownsDomainSource = False
        return self.__domainObjectsToView

    def __displayingNewTasks(self, tasks=None):
        """Détecte les tâches locales qui ne sont pas encore enregistrées."""
        return any(task not in self.taskFile.tasks() for task in
                   (self.tasksToShowEffortFor() if tasks is None else tasks))

    def detach(self):
        """Arrête l'horloge avant de libérer la chaîne et sa source privée."""
        if getattr(self, "_detached", False):
            return
        if self.secondRefresher is not None:
            self.secondRefresher.removeInstance()
            self.secondRefresher = None
        source = self.__domainObjectsToView if self.__ownsDomainSource else None
        try:
            super().detach()
        finally:
            self._releaseOwnedSource(source)
            self.__domainObjectsToView = None
            self.__ownsDomainSource = False

    def isShowingEffort(self):
        """Identifie ce viewer auprès des commandes et du conteneur."""
        return True

    def curselectionIsInstanceOf(self, class_):
        """Conserve le type métier Effort, indépendant des lignes composites."""
        return class_ == Effort

    def on_aggregation_changed(self, value):
        """Réagit au changement du paramètre d’agrégation."""
        self.__show_effort_aggregation(value)

    def __show_effort_aggregation(self, aggregation):
        """Applique un mode valide ; reporte la reconstruction pendant un gel."""
        if aggregation not in AGGREGATIONS:
            log.warning("Agrégation d'effort inconnue : %r", aggregation)
            return
        if aggregation != self.aggregation:
            self._refresh()

    def _refresh(self, clear=False):
        """Reconstruit la présentation uniquement pour un changement structurel.

        Le rafraîchissement périodique doit appeler refresh(), pas cette méthode.
        """
        if self._detached:
            return
        if self.isRefreshSuspended() or self.__rebuilding:
            self.__pendingRebuild = True
            self.__pendingSourceChange |= clear
            return
        clear = clear or self.__pendingSourceChange
        self.__pendingRebuild = self.__pendingSourceChange = False
        self.__rebuilding = True
        old_source = self.__domainObjectsToView
        old_owned = self.__ownsDomainSource
        old_mode = self.aggregation
        try:
            if clear:
                self.__domainObjectsToView = None
                self.__ownsDomainSource = False
            presentation = self.createSorter(self.createFilter(self.domainObjectsToView()))
            self.setPresentation(presentation)
        except Exception:
            if self.__domainObjectsToView is not old_source and self.__ownsDomainSource:
                self._releaseOwnedSource(self.__domainObjectsToView)
            self.__domainObjectsToView = old_source
            self.__ownsDomainSource = old_owned
            self.aggregation = old_mode
            raise
        finally:
            self.__rebuilding = False
        if old_owned and old_source is not self.__domainObjectsToView:
            self._releaseOwnedSource(old_source)
        if self.secondRefresher is not None:
            self.secondRefresher.updatePresentation()
        self._applyModeColumns()
        self.clear_selection()
        self.refresh()
        self.showSortOrder()
        self.__initModeToolBarUICommands()
        self.sendViewerStatusEvent()
        pub.sendMessage("effortviewer.aggregation")

    def isShowingAggregatedEffort(self):
        """Indique si les lignes représentent des périodes agrégées."""
        return self.aggregation != "details"

    def createFilter(self, taskList):
        """Filtre les tâches, agrège les efforts, puis applique la recherche.

        Ne pas appeler super().createFilter ici : le mixin Searchable ajouterait
        une recherche sur les tâches, en plus de celle sur les efforts.
        """
        aggregation = self.settings.get(self.settingsSection(), "aggregation")
        self.aggregation = aggregation if aggregation in AGGREGATIONS else "details"
        tasks = CategoryFilter(
            filter.DeletedFilter(taskList), categories=self.taskFile.categories(),
            treeMode=False,
            filterOnlyWhenAllCategoriesMatch=self.settings.getboolean("view", "categoryfiltermatchall"),
        )
        return filter.SearchFilter(self.createAggregator(tasks, self.aggregation),
                                   **self.searchOptions())
    def createAggregator(self, taskList, aggregation):
        """Construit la liste détaillée ou le décorateur d'agrégation métier."""
        if aggregation == "details":
            return EffortList(taskList)
        if aggregation not in AGGREGATIONS:
            raise ValueError(f"Agrégation invalide : {aggregation!r}")
        return EffortAggregator(taskList, aggregation=aggregation)

    def createWidget(self, parent):
        """Crée le contrôle de liste et ses menus avec les contrats Tkinter."""
        self._columns = self._createColumns()
        itemPopupMenu = menutk.EffortPopupMenu(
            parent, self.taskFile.tasks(), self.taskFile.efforts(), self.settings, self
        )
        columnPopupMenu = menutk.EffortViewerColumnPopupMenu(
            self, parentMenu=parent, parent_mainwindow=parent.winfo_toplevel()
        )
        self._popupMenus.extend((itemPopupMenu, columnPopupMenu))
        return listctrltk.VirtualListCtrl(
            parent, self.columns(), self.onSelect, uicommand.Edit(viewer=self),
            itemPopupMenu, columnPopupMenu, resizeableColumn=1, dataSource=self,
            **self.widgetCreationKeywordArguments()
        )

    def _createColumns(self):
        """Crée les colonnes du Treeview en fonction des paramètres.

        Returns:
            (list) : Liste des colonnes créées
        """
        # pylint: disable=W0142
        kwargs = dict(resizeCallback=self.onResizeColumn)
        return (
                [
                    itemctrltk.Column(
                        name,
                        columnHeader,
                        eventType,
                        renderCallback=renderCallback,
                        sortCallback=sortCallback,
                        width=self.getColumnWidth(name),
                        **kwargs
                    )
                    for name, columnHeader, eventType, renderCallback, sortCallback in (
                        (
                            "period",
                            _("Period"),
                            Effort.durationChangedEventType(),
                            self.__renderPeriod,
                            uicommand.ViewerSortByCommand(viewer=self, value="period"),
                        ),
                        (
                            "task",
                            _("Task"),
                            Effort.taskChangedEventType(),
                            lambda effort: effort.task().subject(recursive=True),
                            None,
                        ),
                        (
                            "description",
                            _("Description"),
                            Effort.descriptionChangedEventType(),
                            lambda effort: effort.description(),
                            None,
                        ),
                    )
                ]
                + [
                    itemctrltk.Column(
                        "categories",
                        _("Categories"),
                        width=self.getColumnWidth("categories"),
                        renderCallback=self.renderCategories,
                        **kwargs
                    )
                ]
                + [
                    itemctrltk.Column(
                        name,
                        columnHeader,
                        eventType,
                        width=self.getColumnWidth(name),
                        renderCallback=renderCallback,
                        alignment="right",
                        **kwargs
                    )
                    for name, columnHeader, eventType, renderCallback in (
                        (
                            "timeSpent",
                            _("Time spent"),
                            Effort.durationChangedEventType(),
                            self.__renderTimeSpent,
                        ),
                        (
                            "totalTimeSpent",
                            _("Total time spent"),
                            Effort.durationChangedEventType(),
                            self.__renderTotalTimeSpent,
                        ),
                        (
                            "revenue",
                            _("Revenue"),
                            Effort.revenueChangedEventType(),
                            self.__renderRevenue,
                        ),
                        (
                            "totalRevenue",
                            _("Total revenue"),
                            Effort.revenueChangedEventType(),
                            self.__renderTotalRevenue,
                        ),
                    )
                ]
                + [
                    itemctrltk.Column(
                        name,
                        columnHeader,
                        eventType,
                        renderCallback=renderCallback,
                        alignment="right",
                        width=self.getColumnWidth(name),
                        **kwargs
                    )
                    for name, columnHeader, eventType, renderCallback in [
                        (
                            "monday",
                            _("Monday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 0),
                        ),
                        (
                            "tuesday",
                            _("Tuesday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 1),
                        ),
                        (
                            "wednesday",
                            _("Wednesday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 2),
                        ),
                        (
                            "thursday",
                            _("Thursday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 3),
                        ),
                        (
                            "friday",
                            _("Friday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 4),
                        ),
                        (
                            "saturday",
                            _("Saturday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 5),
                        ),
                        (
                            "sunday",
                            _("Sunday"),
                            Effort.durationChangedEventType(),
                            lambda effort: self.__renderTimeSpentOnDay(effort, 6),
                        ),
                    ]
                ]
        )

    def _showWeekdayColumns(self, show=True):
        """Applique la visibilité des jours sans écraser les préférences."""
        self._applyModeColumns()

    def _showTotalColumns(self, show=True):
        """Applique la visibilité des totaux sans écraser les préférences."""
        self._applyModeColumns()

    def getColumnUICommands(self):
        # Create new UI commands every time since the UI commands depend on the
        # aggregation mode
        """Construit les commandes de colonnes adaptées au mode."""
        columnUICommands = [
            uicommand.ToggleAutoColumnResizing(viewer=self, settings=self.settings),
            None,
            uicommand.ViewColumn(
                menuText=_("&Description"),
                helpText=_("Show/hide description column"),
                setting="description",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Categories"),
                helpText=_("Show/hide categories column"),
                setting="categories",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Time spent"),
                helpText=_("Show/hide time spent column"),
                setting="timeSpent",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menuText=_("&Revenue"),
                helpText=_("Show/hide revenue column"),
                setting="revenue",
                viewer=self,
            ),
        ]
        if self.aggregation != "details":
            columnUICommands.insert(
                5,
                uicommand.ViewColumn(
                    menuText=_("&Total time spent"),
                    helpText=_("Show/hide total time spent column"),
                    setting="totalTimeSpent",
                    viewer=self,
                ),
            )
            columnUICommands.insert(
                7,
                uicommand.ViewColumn(
                    menuText=_("&Total revenue"),
                    helpText=_("Show/hide total revenue column"),
                    setting="totalRevenue",
                    viewer=self,
                ),
            )
        if self.aggregation == "week":
            columnUICommands.append(
                uicommand.ViewColumns(
                    menuText=_("Effort per weekday"),
                    helpText=_("Show/hide time spent per weekday columns"),
                    setting=[
                        "monday",
                        "tuesday",
                        "wednesday",
                        "thursday",
                        "friday",
                        "saturday",
                        "sunday",
                    ],
                    viewer=self,
                )
            )
        return columnUICommands

    def createCreationToolBarUICommands(self):
        """Utilise la liste métier stable, pas un ancien trieur d'agrégation."""
        return (uicommand.EffortNew(viewer=self, effortList=self.taskFile.efforts(),
                                   taskList=self.taskFile.tasks(), settings=self.settings),)

    def createActionToolBarUICommands(self):
        """Construit les actions de démarrage et d’arrêt du suivi."""
        tasks = self.taskFile.tasks()
        return (
            uicommand.EffortStartForEffort(viewer=self, taskList=tasks),
            uicommand.EffortStop(
                viewer=self, effortList=self.taskFile.efforts(), taskList=tasks
            ),
        )

    def createModeToolBarUICommands(self):
        # These are instance variables so that the choice can be changed
        # programmatically
        # pylint: disable=W0201
        """Crée les quatre commandes de mode et d’arrondi."""
        log.debug("Effortviewer.createModeToolBarUICommands : création des commandes avec le viewer %s et les réglages %s", self, self.settings)
        self.aggregationUICommand = uicommand.EffortViewerAggregationChoice(
            viewer=self, settings=self.settings
        )
        self.roundingUICommand = uicommand.RoundingPrecision(
            viewer=self, settings=self.settings
        )
        self.alwaysRoundUpUICommand = uicommand.AlwaysRoundUp(
            viewer=self, settings=self.settings
        )
        self.consolidateEffortsPerTaskUICommand = uicommand.ConsolidateEffortsPerTask(
            viewer=self, settings=self.settings
        )
        log.debug(
            "Effortviewer.createModeToolBarUICommands : retourne (%s, %s, %s, %s)",
            self.aggregationUICommand,
            self.roundingUICommand,
            self.alwaysRoundUpUICommand,
            self.consolidateEffortsPerTaskUICommand,
        )
        return (
            self.aggregationUICommand,
            self.roundingUICommand,
            self.alwaysRoundUpUICommand,
            self.consolidateEffortsPerTaskUICommand,
        )

    def supportsRounding(self):
        """Indique que la vue propose des options d’arrondi."""
        return True

    def getRoundingUICommands(self):
        """Construit les commandes du menu d’arrondi."""
        return (
                [uicommand.AlwaysRoundUp(viewer=self, settings=self.settings), None]
                + [
                    uicommand.ConsolidateEffortsPerTask(
                        viewer=self, settings=self.settings
                    ),
                    None,
                ]
                + [
                    uicommand.RoundBy(
                        menuText=menuText, value=value, viewer=self, settings=self.settings
                    )
                    for (menuText, value) in zip(
                uicommand.RoundingPrecision.choiceLabels,
                uicommand.RoundingPrecision.choiceData,
            )
                ]
        )

    def hasModes(self):
        """Indique que plusieurs modes d’affichage existent."""
        return True

    def getModeUICommands(self):
        """Construit le menu de choix d’agrégation."""
        return [_("Effort aggregation"), None] + [
            uicommand.EffortViewerAggregationOption(
                menuText=menuText, value=value, viewer=self, settings=self.settings
            )
            for (menuText, value) in zip(
                uicommand.EffortViewerAggregationChoice.choiceLabels,
                uicommand.EffortViewerAggregationChoice.choiceData,
            )
        ]

    def getItemImages(self, item, column=0):
        """Aucune image de cellule pour cette liste de données."""
        return {0: -1}
    def getItemCount(self):
        """Retourne le nombre d'efforts actuellement affichés."""
        return len(self.presentation())

    def getItemWithIndex(self, index):
        """Retourne l'effort affiché à l'index demandé."""
        return self.presentation()[index]
    def getItemText(self, effort, column=None):
        """Rend un nom, un indice visible ou un objet Column via le contrat commun."""
        return super().getItemText(effort, column)

    def getItemTooltipData(self, item):
        """Ajoute le détail des enregistrements à l’infobulle d’un agrégat."""
        result = super().getItemTooltipData(item)
        if isinstance(item, BaseCompositeEffort) and len(item):
            details = [_("Details:")]
            for theEffort in item:
                details.append(
                    "%s (%s)"
                    % (
                        render.dateTimePeriod(
                            theEffort.getStart(),
                            theEffort.getStop(),
                            humanReadable=True,
                        ),
                        self.__renderTimeSpent(theEffort),
                    )
                )
            result.append((None, details))
        return result

    def curselection(self, forceUpdate=False):
        """Retourne les efforts réels, une seule fois, même en mode agrégé."""
        return self._detailEfforts(super().curselection(forceUpdate=forceUpdate))

    def isselected(self, item):
        """Teste les lignes sélectionnées, y compris les agrégats pour l'export."""
        return item in super().curselection()

    def __sumTimeSpent(self, efforts):
        """Additionne les durées réelles et formate la valeur."""
        td = date.TimeDelta()
        for effort in efforts:
            td = td + effort.duration()

        sumTimeSpent = render.timeSpent(
            td,
            showSeconds=self.__show_seconds(),
            decimal=self.settings.getboolean("feature", "decimaltime"),
        )

        if sumTimeSpent == "":
            if self.settings.getboolean("feature", "decimaltime"):
                sumTimeSpent = "0.0"
            elif self.__show_seconds():
                sumTimeSpent = "0:00:00"
            else:
                sumTimeSpent = "0:00"
        return sumTimeSpent

    def statusMessages(self):
        """Compte et additionne les efforts réels sans doubler les lignes Total."""
        selected = self.curselection()
        visible = self._detailEfforts(self.presentation())
        total = self._detailEfforts(self.taskFile.efforts())
        status1 = _("Effort: %d selected, %d visible, %d total. Time spent: %s selected, %s visible, %s total") % (
            len(selected), len(visible), len(total), self.__sumTimeSpent(selected),
            self.__sumTimeSpent(visible), self.__sumTimeSpent(total))
        status2 = _("Status: %d tracking") % sum(e.isBeingTracked() for e in visible)
        return status1, status2

    def newItemDialog(self, *args, **kwargs):
        """Crée un effort pour une tâche disponible, sans accès à une liste vide."""
        selectedTasks = kwargs.pop("selectedTasks", args[0] if args else ())
        bitmap = kwargs.pop("bitmap", "new")
        tasks = list(selectedTasks or self.defaultEffortTasks())
        if not tasks:
            return None
        return super().newItemDialog(tasks, bitmap=bitmap, **kwargs)

    def itemEditorClass(self):
        """Retourne l’éditeur Tkinter des efforts."""
        from taskcoachlib.guitk.dialog.editor import EffortEditor
        return EffortEditor

    def newItemCommandClass(self):
        """Retourne la commande métier de création."""
        return command.NewEffortCommand

    def newSubItemCommandClass(self):
        """Un effort n'a pas de sous-effort."""
        return None

    def deleteItemCommandClass(self):
        """Retourne la commande métier de suppression."""
        return command.DeleteEffortCommand

    # Rendering

    periodRenderers = dict(
        details=lambda anEffort, humanReadable=True: render.dateTimePeriod(
            anEffort.getStart(), anEffort.getStop(), humanReadable=humanReadable
        ),
        day=lambda anEffort, humanReadable=True: render.date(
            anEffort.getStart(), humanReadable=humanReadable
        ),
        week=lambda anEffort, humanReadable=True: render.weekNumber(
            anEffort.getStart()
        ),
        month=lambda anEffort, humanReadable=True: render.month(anEffort.getStart()),
    )

    def __renderPeriod(self, anEffort, humanReadable=True):
        """Return the period the effort belongs to. This depends on the
        current aggregation. If this period is the same as the previous
        period, an empty string is returned."""
        return (
            ""
            if self.__hasRepeatedPeriod(anEffort)
            else self.periodRenderers[self.aggregation](
                anEffort, humanReadable=humanReadable
            )
        )

    def __hasRepeatedPeriod(self, anEffort):
        """Vérifie si la période correspond à la ligne précédente."""
        try:
            index = self.presentation().index(anEffort)
        except ValueError:
            return False
        if index == 0:
            return False
        previousEffort = self.presentation()[index - 1]
        return (anEffort.getStart() == previousEffort.getStart() and
                (self.isShowingAggregatedEffort() or anEffort.getStop() == previousEffort.getStop()))

    def __renderTimeSpent(self, anEffort):
        """Rend la durée, sans arrondi en détail et sans arrondir deux fois."""
        if isinstance(anEffort, BaseCompositeEffort) and self.isShowingAggregatedEffort():
            duration = anEffort.duration(rounding=self.__round_precision(),
                roundUp=self.__always_round_up(), consolidate=self.__consolidate_efforts_per_task())
        else:
            duration = anEffort.duration()
        return render.timeSpent(duration,
            showSeconds=self.__show_seconds(), decimal=self.settings.getboolean("feature", "decimaltime"))

    def __renderTotalTimeSpent(self, anEffort):
        """Return a rendered version of the effort total duration (of
        composite efforts).

        Rend la durée totale d'un effort agrégé.
        """
        if isinstance(anEffort, BaseCompositeEffort):
            total_duration = anEffort.duration(
                recursive=True,
                rounding=self.__round_precision(),
                roundUp=self.__always_round_up(),
                consolidate=self.__consolidate_efforts_per_task(),
            )
        else:
            # Un effort détaillé n'est pas composite :
            # sa durée est déjà sa durée totale.
            # Cela évite de transmettre recursive=True à un effort détaillé
            # et conserve le calcul récursif pour un BaseCompositeEffort.
            total_duration = anEffort.duration()
        return render.timeSpent(
            total_duration,
            showSeconds=self.__show_seconds(),
            decimal=self.settings.getboolean("feature", "decimaltime"),
        )

    def __renderTimeSpentOnDay(self, anEffort, dayOffset):
        """Rend un jour de semaine ; les autres modes n'ont pas de durationDay."""
        if self.aggregation != "week" or not isinstance(anEffort, BaseCompositeEffort):
            return ""
        duration = anEffort.durationDay(dayOffset, rounding=self.__round_precision(),
            roundUp=self.__always_round_up(), consolidate=self.__consolidate_efforts_per_task())
        return render.timeSpent(duration, showSeconds=self.__show_seconds(),
                                decimal=self.settings.getboolean("feature", "decimaltime"))

    @staticmethod
    def __renderRevenue(anEffort):
        """Return the revenue of the effort as a monetary value."""
        return render.monetaryAmount(anEffort.revenue())

    @staticmethod
    def __renderTotalRevenue(anEffort):
        """Rend le revenu total sans supposer que la ligne est composite."""
        return render.monetaryAmount(anEffort.revenue(recursive=True) if
            isinstance(anEffort, BaseCompositeEffort) else anEffort.revenue())

    def __round_duration(self, duration):
        """Round a duration with the current precision and direction (i.e.
        always up or not)."""
        return duration.round(
            seconds=self.__round_precision(), alwaysUp=self.__always_round_up()
        )

    def __show_seconds(self):
        """Les détails restent précis à la seconde, même si un arrondi est mémorisé."""
        return not self.isShowingAggregatedEffort() or self.__round_precision() == 0

    def __round_precision(self):
        """Return with what precision the viewer is rounding durations."""
        return self.settings.getint(self.settingsSection(), "round")

    def __always_round_up(self):
        """Return whether durations are always rounded up or not."""
        return self.settings.getboolean(self.settingsSection(), "alwaysroundup")

    def __consolidate_efforts_per_task(self):
        """Return whether task efforts are consolidated before rounding."""
        return self.settings.getboolean(
            self.settingsSection(), "consolidateeffortspertask"
        )

    def _releaseOwnedSource(self, source):
        """Libère uniquement une source construite pour ce viewer."""
        remove = getattr(source, "removeInstance", None)
        if callable(remove):
            remove()

    def _flush_refresh(self):
        """Applique les changements structurels différés au dégel."""
        if not self._detached and not self.isRefreshSuspended() and self.__pendingRebuild:
            self._refresh(clear=self.__pendingSourceChange)
        super()._flush_refresh()

    def _refreshTrackedEffort(self):
        """Rafraîchit les durées, revenus et statut sans reconstruire le modèle."""
        self.refresh()
        if not self.isRefreshSuspended():
            self.sendViewerStatusEvent()

    def _columnAllowed(self, name):
        """Détermine si une colonne a un sens dans le mode courant."""
        return (not name.startswith("total") or self.isShowingAggregatedEffort()) and (
            name not in WEEKDAYS or self.aggregation == "week")

    def initColumns(self):
        """Applique les préférences initiales puis les restrictions du mode."""
        super().initColumns()
        self._applyModeColumns()

    def _applyModeColumns(self):
        """Sépare la visibilité temporaire des préférences enregistrées."""
        section = self.settingsSection()
        wanted = set(self.settings.getlist(section, "columns"))
        wanted.update(self.settings.getlist(section, "columnsalwaysvisible"))
        for column in self.columns():
            super().showColumn(column, column.name() in wanted and self._columnAllowed(column.name()),
                               refresh=False, persist=False)

    def showColumn(self, column, show=True, refresh=True, *, persist=True):
        """Persiste les choix utilisateur sans perdre les colonnes d'autres modes."""
        column = self._resolve_column(column, visible=False)
        if not self._columnAllowed(column.name()):
            return
        super().showColumn(column, show, refresh=False, persist=False)
        if persist:
            section = self.settingsSection()
            wanted = set(self.settings.getlist(section, "columns"))
            if self.isVisibleColumn(column):
                wanted.add(column.name())
            else:
                wanted.discard(column.name())
            self.settings.set(section, "columns", str([c.name() for c in self.columns() if c.name() in wanted]))
        if refresh:
            self.refresh()

    @staticmethod
    def _detailEfforts(items):
        """Déplie les agrégats, en conservant l'ordre et l'identité des efforts."""
        result = {}
        for item in items:
            for effort in (item if isinstance(item, BaseCompositeEffort) else (item,)):
                result.setdefault(id(effort), effort)
        return list(result.values())

    def select(self, items):
        """Accepte une sélection métier en mode détail ou agrégé."""
        items = list(items)
        if self.isShowingAggregatedEffort():
            identities = {id(item) for item in items}
            items = [row for row in self.presentation() if id(row) in identities or
                     (isinstance(row, BaseCompositeEffort) and any(id(e) in identities for e in row))]
        super().select(items)

    def getSupportedPasteTypes(self):
        """N'accepte que les efforts dans le presse-papiers."""
        return (Effort,)

    def pasteItemCommand(self):
        """Colle les copies sur la tâche locale ou délègue le collage global."""
        from taskcoachlib.command.clipboard import Clipboard
        tasks = list(self.tasksToShowEffortFor())
        items, _source = Clipboard().get()
        if not items or not all(isinstance(item, Effort) for item in items):
            return None
        if tasks:
            target = min(tasks, key=lambda task: task.subject(recursive=True))
            return command.AddEffortCommand(None, [target], efforts=[item.copy() for item in items])
        return super().pasteItemCommand()

    def defaultEffortTasks(self):
        """Choisit une tâche sélectionnée, locale, ou la première du périmètre."""
        selected = self.curselection()
        if selected:
            return [selected[0].task()]
        tasks = list(self.tasksToShowEffortFor()) or list(self.domainObjectsToView())
        return [min(tasks, key=lambda task: task.subject(recursive=True))] if tasks else []

    def editItemDialog(self, items, bitmap, columnName="", items_are_new=False):
        """Édite les efforts réels, pas les agrégats temporaires."""
        efforts = self._detailEfforts(items)
        if not efforts:
            return None
        container = self.taskFile.efforts()
        if any(effort.task() not in self.taskFile.tasks() for effort in efforts):
            container = self.presentation()
        return self.itemEditorClass()(self.winfo_toplevel(), efforts, self.settings,
                                      container, self.taskFile, bitmap=bitmap,
                                      columnName=columnName, items_are_new=items_are_new)

    def newItemCommand(self, *args, **kwargs):
        """La création agit sur les tâches via une collection métier stable."""
        return self.newItemCommandClass()(self.taskFile.efforts(), *args, **kwargs)


class EffortViewerForSelectedTasks(Effortviewer):
    """Vue des efforts liée à la sélection du dernier visualiseur de tâches."""

    defaultTitle = _("Effort for selected task(s)")

    def __init__(self, *args, **kwargs):
        """Observe le dernier viewer de tâches actif après construction réussie."""
        kwargs.setdefault("settingsSection", "effortviewerforselectedtasks")
        self.__viewerContainer = kwargs.pop("viewerContainer")
        active = self.__viewerContainer.activeViewer()
        self.__currentTaskViewer = active if active is not None and active.isShowingTasks() else None
        self.__taskSelection = self._readTaskSelection()
        super().__init__(*args, **kwargs)
        self._subscribe(self.onTaskSelectionChanged, "all.viewer.status")

    def tasksToShowEffortFor(self):
        """Retourne une copie du périmètre sélectionné, sans TaskList éphémère."""
        return list(self.__taskSelection)

    def onTaskSelectionChanged(self, viewer):
        """Ne reconstruit pas lors d'une simple notification de statut inchangé."""
        if self._detached or not viewer.isShowingTasks():
            return
        self.__currentTaskViewer = viewer
        selected = self._readTaskSelection()
        if {id(task) for task in selected} != {id(task) for task in self.__taskSelection}:
            self.__taskSelection = selected
            self._refresh(clear=True)

    def _readTaskSelection(self):
        """Lit la sélection du dernier viewer de tâches connu."""
        viewer = self.__currentTaskViewer
        return tuple(viewer.curselection()) if viewer is not None else ()


# Compatibilité avec les imports historiques wx et Tkinter.
EffortViewer = Effortviewer
