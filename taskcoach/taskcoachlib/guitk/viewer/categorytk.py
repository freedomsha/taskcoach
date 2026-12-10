# -*- coding: utf-8 -*-
"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>

Task Coach is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License
as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

Task Coach is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty
of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License for more details.

You should have received a copy of the GNU General Public License along with this program.  If not, see
<http://www.gnu.org/licenses/>.

Viewer arborescent des catégories pour Tkinter.

Le modèle reste la collection observable de Task Coach. Le contrôle gère
les gestes Tk, la vue traduit les notifications en opérations métier et
les mixins communs gèrent recherche, tri, colonnes et pièces jointes.
"""

from taskcoachlib import command, patterns
from taskcoachlib.domain import category
from taskcoachlib.i18n import _
from taskcoachlib.widgetstk import itemctrltk, treectrltk
from taskcoachlib.guitk import menutk
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk.viewer import basetk, mixintk, inplace_editortk


@patterns.eventSource
def setCategoryFilter(item, checked, *, force=False, event=None):
    """Applique un filtre, y compris aux branches exclues de la recherche.

    Reproduit les règles de CheckTreeCtrl sur le domaine complet : un radio
    exclut ses frères et leurs descendants ; une case parente réinitialise
    ses enfants radio. Ne modifie pas les associations tâche/catégorie.
    """
    checked = bool(checked)
    if item.isFiltered() == checked and not force:
        return False

    def clear_branch(root):
        """Retire le filtre sur une branche complète, visible ou non."""
        root.setFiltered(False, event=event)
        for child in root.children(recursive=True):
            child.setFiltered(False, event=event)

    parent = item.parent()
    radio = parent is not None and parent.hasExclusiveSubcategories()
    # Refuser une activation sous un ancêtre radio inactif, comme le widget.
    ancestor = parent
    while checked and ancestor is not None:
        grandparent = ancestor.parent()
        if (grandparent is not None and grandparent.hasExclusiveSubcategories()
                and not ancestor.isFiltered()):
            return False
        ancestor = grandparent
    if item.hasExclusiveSubcategories() or (radio and not checked):
        for child in item.children():
            clear_branch(child)
    if radio and checked:
        for sibling in parent.children():
            if sibling is not item:
                clear_branch(sibling)
        grandparent = parent.parent()
        if grandparent is None or not grandparent.hasExclusiveSubcategories():
            parent.setFiltered(False, event=event)
    item.setFiltered(checked, event=event)
    return True


class BaseCategoryViewer(
    mixintk.AttachmentDropTargetMixin,
    mixintk.FilterableViewerMixin,
    mixintk.SortableViewerForCategoriesMixin,
    mixintk.SearchableViewerMixin,
    basetk.WithAttachmentsViewerMixin,
    mixintk.NoteColumnMixin,
    mixintk.AttachmentColumnMixin,
    basetk.SortableViewerWithColumns,
    basetk.TreeViewer,
):
    """Affiche une hiérarchie de catégories avec colonnes et états cochables.

    Le viewer global pilote le filtre. Les viewers locaux de l'éditeur
    redéfinissent getIsItemChecked et onCheck pour gérer les associations.
    """

    SorterClass = category.CategorySorter
    defaultTitle = _("Categories")
    defaultBitmap = "folder_blue_arrow_icon"
    coreObjectType = "categories"

    def __init__(self, *args, **kwargs):
        """Construit la vue et observe les états indépendants des colonnes."""
        if "settingsSection" not in kwargs and "settingssection" not in kwargs:
            kwargs["settingsSection"] = "categoryviewer"
        super().__init__(*args, **kwargs)
        for event_type in (
            category.Category.appearanceChangedEventType(),
            category.Category.exclusiveSubcategoriesChangedEventType(),
            category.Category.filterChangedEventType(),
        ):
            # Callback distinct : masquer une colonne ne doit pas supprimer
            # les abonnements nécessaires aux cases et à l'apparence.
            self.registerObserver(self._onCategoryStateChanged, eventType=event_type)

    def detach(self):
        """Libère les observateurs propres au viewer avant le nettoyage commun."""
        if not self._detached:
            self.removeObserver(self._onCategoryStateChanged)
        super().detach()

    def domainObjectsToView(self):
        """Retourne la collection observable complète, sans copie ni filtre."""
        return self.taskFile.categories()

    def curselectionIsInstanceOf(self, class_):
        """Indique le type métier de cette vue, même sans sélection."""
        return class_ is category.Category

    def createWidget(self, parent):
        """Crée le contrôle avec son adaptateur, sans bindings ni géométrie doublés."""
        images = self.createImageList()
        self._columns = self.createColumns()
        item_menu = self.createCategoryPopupMenu()
        column_menu = menutk.ColumnPopupMenu(self, self._mainWindowForMenus())
        self._popupMenus.extend((item_menu, column_menu))
        edit_command = uicommand.Edit(viewer=self)

        def edit_from_tree(event=None):
            """Synchronise la sélection et conserve le nom de la colonne éditée."""
            self.curselection(forceUpdate=True)
            if edit_command.enabled(event):
                return edit_command.doCommand(event)

        widget = treectrltk.CheckTreeCtrl(
            parent, self, columns=self._columns,
            selectCommand=self.onSelect,
            checkCommand=self.onCheck,
            editCommand=edit_from_tree,
            dragAndDropCommand=uicommand.CategoryDragAndDrop(
                viewer=self, categories=self.presentation()),
            itemPopupMenu=item_menu,
            columnPopupMenu=column_menu,
            resizeableColumn="subject",
            validateDrag=self.validateDrag,
            **self.widgetCreationKeywordArguments(),
        )
        widget.AssignImageList(images)
        return widget

    def _mainWindowForMenus(self):
        """Retrouve la fenêtre métier, même dans un éditeur Toplevel local."""
        window = self.winfo_toplevel()
        # Un Toplevel d'éditeur n'est pas nécessairement la fenêtre principale.
        while not hasattr(window, "taskFile") and getattr(window, "master", None) is not None:
            parent = window.master.winfo_toplevel()
            if parent is window:
                break
            window = parent
        return window

    def createCategoryPopupMenu(self, localOnly=False):
        """Construit le menu global ou le menu restreint de l'éditeur."""
        return menutk.CategoryPopupMenu(
            self, self._mainWindowForMenus(), self.settings, self.taskFile,
            self, localOnly,
        )

    def createColumns(self):
        """Déclare les huit colonnes historiques, leur rendu et leurs callbacks.

        Tk ne dessine des images que dans #0 (réservé au cochage). Les
        colonnes d'indicateurs utilisent donc aussi un texte court.
        """
        cls = category.Category
        Column = itemctrltk.Column

        def make(name, header, *events, **kwargs):
            """Applique la largeur persistée et le callback de redimensionnement."""
            return Column(name, header, *events, width=self.getColumnWidth(name),
                          resizeCallback=self.onResizeColumn, **kwargs)

        def sort_by(name):
            """Construit la commande de tri du modèle pour cette colonne."""
            return uicommand.ViewerSortByCommand(viewer=self, value=name)

        return [
            make("ordering", "", cls.orderingChangedEventType(),
                 sortCallback=sort_by("ordering"),
                 imageIndicesCallback=self.orderingImageIndices,
                 renderCallback=lambda item: "↕", alignment="center"),
            make("subject", _("Subject"), cls.subjectChangedEventType(),
                 sortCallback=sort_by("subject"),
                 renderCallback=lambda item: item.subject(),
                 imageIndicesCallback=self.subjectImageIndices,
                 editCallback=self.onEditSubject, editControl=inplace_editortk.SubjectCtrl),
            make("description", _("Description"), cls.descriptionChangedEventType(),
                 sortCallback=sort_by("description"),
                 renderCallback=lambda item: item.description(),
                 editCallback=self.onEditDescription, editControl=inplace_editortk.DescriptionCtrl),
            make("attachments", _("Attachments"), cls.attachmentsChangedEventType(),
                 imageIndicesCallback=self.attachmentImageIndices,
                 renderCallback=lambda item: str(len(item.attachments())) if item.attachments() else "",
                 alignment="center"),
            make("notes", _("Notes"), cls.notesChangedEventType(),
                 imageIndicesCallback=self.noteImageIndices,
                 renderCallback=lambda item: str(len(item.notes())) if item.notes() else "",
                 alignment="center"),
            make("creationDateTime", _("Creation date"),
                 renderCallback=self.renderCreationDateTime,
                 sortCallback=sort_by("creationDateTime")),
            make("modificationDateTime", _("Modification date"), *cls.modificationEventTypes(),
                 renderCallback=self.renderModificationDateTime,
                 sortCallback=sort_by("modificationDateTime")),
            make("id", _("ID"), renderCallback=lambda item: item.id(),
                 sortCallback=sort_by("id")),
        ]

    def _createColumns(self):
        """Alias historique wx, utile aux consommateurs de l'ancienne API."""
        return self.createColumns()

    def createCreationToolBarUICommands(self):
        """Fournit les commandes de création d'une catégorie ou sous-catégorie."""
        return (
            uicommand.CategoryNew(categories=self.presentation(), settings=self.settings),
            uicommand.NewSubItem(viewer=self),
        )

    def createColumnUICommands(self):
        """Fournit les commandes de visibilité des colonnes facultatives."""
        return [
            uicommand.ToggleAutoColumnResizing(viewer=self, settings=self.settings), None,
            *[uicommand.ViewColumn(menuText=label, helpText=help_text, setting=name, viewer=self)
              for name, label, help_text in (
                  ("ordering", _("&Manual ordering"), _("Show/hide the manual ordering column")),
                  ("description", _("&Description"), _("Show/hide description column")),
                  ("attachments", _("&Attachments"), _("Show/hide attachments column")),
                  ("notes", _("&Notes"), _("Show/hide notes column")),
                  ("creationDateTime", _("&Creation date"), _("Show/hide creation date column")),
                  ("modificationDateTime", _("&Modification date"), _("Show/hide last modification date column")),
                  ("id", _("&ID"), _("Show/hide ID column")),
              )],
        ]

    def createSortByUICommands(self):
        """Ajoute le tri par identifiant aux critères communs des catégories."""
        return super().createSortByUICommands() + [uicommand.ViewerSortByCommand(
            viewer=self, value="id", menuText=_("&ID"), helpText=_("Sort categories by ID"))]

    def onAttributeChanged_Deprecated(self, event):
        """Conserve le mécanisme historique d'observation des colonnes."""
        super().onAttributeChanged_Deprecated(event)

    def _onCategoryStateChanged(self, event):
        """Actualise apparence, états radio et statut même sans colonne visible."""
        if self._detached:
            return
        # Les notifications d'apparence peuvent également contenir des tâches.
        current = self.taskFile.categories()
        items = {item for item in event.sources()
                 if isinstance(item, category.Category) and item in current}
        if not items:
            return
        types = event.types()
        if (category.Category.exclusiveSubcategoriesChangedEventType() in types
                or category.Category.appearanceChangedEventType() in types):
            for item in tuple(items):
                items.update(item.children(recursive=True))
        self.refreshItems(*items)
        if category.Category.filterChangedEventType() in types:
            self.sendViewerStatusEvent()

    def onCheck(self, event, final=True):
        """Applique une seule transaction métier, complète même hors recherche.

        Le contrôle signale les effets induits avant le geste final. Le modèle
        global recalcule ces effets sur la collection complète en un événement.
        """
        item = event.domain_object
        if not final or self._detached or not self.getIsItemCheckable(item):
            return
        if not setCategoryFilter(item, event.IsChecked()):
            # Un état refusé (ancêtre radio masqué) doit être remis à jour.
            self.refreshItems(item)

    def getIsItemCheckable(self, item):
        """Seuls les objets métier Category possèdent une case."""
        return isinstance(item, category.Category)

    def getIsItemChecked(self, item):
        """Lit le filtre du modèle ; les viewers locaux redéfinissent cette méthode."""
        return bool(self.getIsItemCheckable(item) and item.isFiltered())

    def getItemParentHasExclusiveChildren(self, item):
        """Indique si l'élément appartient à une fratrie exclusive."""
        if not self.getIsItemCheckable(item):
            return False
        parent = item.parent()
        return parent is not None and bool(parent.hasExclusiveSubcategories())

    def checkAllCategories(self):
        """Active les catégories présentées en respectant les fratries exclusives.

        Lorsque plusieurs radios sont proposés, le premier dans l'ordre de
        présentation est choisi. Les descendants d'un radio inactif sont ignorés.
        """
        self.freeze()
        try:
            self._checkAllCategories()
            self.refresh()
        finally:
            self.thaw()

    @patterns.eventSource
    def _checkAllCategories(self, event=None):
        """Agrège les modifications des filtres dans un seul événement domaine."""
        items = list(self.presentation())
        # Parcourir les parents avant les descendants, sans perdre l'ordre du tri.
        def depth(item):
            """Calcule la profondeur métier."""
            count, parent = 0, item.parent()
            while parent is not None:
                count += 1
                parent = parent.parent()
            return count

        chosen = set()
        exclusive_parents = {item.parent() for item in items
                             if self.getItemParentHasExclusiveChildren(item)}
        for item in sorted(items, key=depth):
            parent = item.parent()
            if parent in exclusive_parents:
                if parent in chosen:
                    continue
                chosen.add(parent)
            # Une case parente d'un groupe radio est remplacée par son radio.
            if item in exclusive_parents and not self.getItemParentHasExclusiveChildren(item):
                continue
            setCategoryFilter(item, True, force=True, event=event)

    def uncheckAllCategories(self):
        """Retire tous les filtres du fichier, même hors recherche courante."""
        self.freeze()
        try:
            self.taskFile.categories().resetAllFilteredCategories()
            self.refresh()
        finally:
            self.thaw()

    def isShowingCategories(self):
        """Identifie la vue pour les commandes et les menus de Task Coach."""
        return True

    def statusMessages(self):
        """Compte la sélection affichée et les filtres du fichier complet."""
        return (
            _("Categories: %d selected, %d total") % (len(self.curselection()), len(self.presentation())),
            _("Status: %d filtered") % len(self.taskFile.categories().filteredCategories()),
        )

    def itemEditorClass(self):
        """Charge tardivement l'éditeur afin d'éviter l'import circulaire."""
        from taskcoachlib.guitk.dialog.editor import CategoryEditor
        return CategoryEditor

    def newItemCommandClass(self):
        """Retourne la commande métier de création de catégorie."""
        return command.NewCategoryCommand

    def newSubItemCommandClass(self):
        """Retourne la commande métier de création de sous-catégorie."""
        return command.NewSubCategoryCommand

    def deleteItemCommandClass(self):
        """Retourne la commande métier de suppression annulable."""
        return command.DeleteCategoryCommand


class CategoryViewer(BaseCategoryViewer):
    """Viewer global, avec choix du mode de combinaison des filtres."""

    def __init__(self, *args, **kwargs):
        """Prépare la commande avant la construction coopérative de la toolbar."""
        self.filterUICommand = None
        super().__init__(*args, **kwargs)
        if self.filterUICommand is not None:
            self.filterUICommand.setChoice(self.settings.getboolean("view", "categoryfiltermatchall"))

    def createModeToolBarUICommands(self):
        """Ajoute un choix réutilisable aux commandes d'expansion et réduction."""
        if self.filterUICommand is None:
            self.filterUICommand = uicommand.CategoryViewerFilterChoice(settings=self.settings)
        return (*super().createModeToolBarUICommands(), self.filterUICommand)


# Compatibilité avec factorytk.py et les anciens imports. Les deux noms
# désignent exactement la même classe ; la section reste categoryviewer.
Categoryviewer = CategoryViewer
