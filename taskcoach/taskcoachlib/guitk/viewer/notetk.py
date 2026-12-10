# -*- coding: utf-8 -*-
"""Visualiseurs de notes Tkinter de Task Coach (GPL-3.0-or-later).

Adaptation de gui/viewer/note.py, Copyright 2004-2016 Task Coach developers,
2008 Rob McMullen et 2008 Thomas Sonne Olesen.
La présentation et les associations objet/ligne appartiennent aux classes communes.
"""
from taskcoachlib import command, domain
from taskcoachlib.domain import note
from taskcoachlib.guitk import uicommand
from taskcoachlib.guitk.viewer import basetk, mixintk, inplace_editortk
from taskcoachlib.i18n import _
from taskcoachlib.widgetstk import itemctrltk, treectrltk


class BaseNoteViewer(
    mixintk.AttachmentDropTargetMixin,
    mixintk.SearchableViewerMixin,
    mixintk.SortableViewerForNotesMixin,
    mixintk.AttachmentColumnMixin,
    basetk.CategorizableViewerMixin,
    basetk.WithAttachmentsViewerMixin,
    basetk.SortableViewerWithColumns,
    basetk.TreeViewer,
):
    """Affiche une collection observable de notes et de sous-notes."""

    SorterClass = note.NoteSorter
    defaultTitle = _("Notes")
    defaultBitmap = "note_icon"
    coreObjectType = "notes"

    def __init__(self, *args, **kwargs):
        """Choisit la collection avant la construction coopérative du viewer."""
        kwargs.setdefault("settingsSection", "noteviewer")
        self.notesToShow = kwargs.pop("notesToShow", None)
        super().__init__(*args, **kwargs)
        for event_type in (note.Note.appearanceChangedEventType(),
                           note.Note.subjectChangedEventType()):
            self.registerObserver(self.onAttributeChanged_Deprecated, event_type)

    def domainObjectsToView(self):
        """Retourne les notes globales ou la collection locale fournie."""
        return self.taskFile.notes() if self.notesToShow is None else self.notesToShow

    def createFilter(self, notes):
        """Compose les filtres hérités et masque les notes supprimées."""
        return domain.base.DeletedFilter(super().createFilter(notes))

    def curselectionIsInstanceOf(self, class_):
        """Indique le type métier de ce viewer, même sans sélection."""
        return class_ == note.Note

    def getSupportedPasteTypes(self):
        """Limite le collage aux notes."""
        return (note.Note,)

    def _mainWindowForMenus(self):
        """Retrouve la fenêtre métier depuis un éventuel éditeur Toplevel."""
        window = self.winfo_toplevel()
        while not hasattr(window, "taskFile") and getattr(window, "master", None) is not None:
            parent = window.master.winfo_toplevel()
            if parent is window:
                break
            window = parent
        return window

    def createWidget(self, parent):
        """Construit le contrôle et ses menus, sans insertion ni layout local."""
        from taskcoachlib.guitk import menutk

        images = self.createImageList()
        self._columns = self.createColumns()
        main = self._mainWindowForMenus()
        item_menu = menutk.NotePopupMenu(
            self, main, self.settings, self.taskFile.categories(), self)
        column_menu = menutk.ColumnPopupMenu(self, main)
        self._popupMenus.extend((item_menu, column_menu))
        edit_command = uicommand.Edit(viewer=self)

        def edit_from_tree(event=None):
            """Synchronise la sélection avant de déclencher l'éditeur."""
            self.curselection(forceUpdate=True)
            if edit_command.enabled(event):
                return edit_command.doCommand(event)

        widget = treectrltk.TreeListCtrl(
            parent, adapter=self, columns=self._columns,
            selectCommand=self.onSelect, editCommand=edit_from_tree,
            dragAndDropCommand=uicommand.NoteDragAndDrop(
                viewer=self, notes=self.presentation()),
            itemPopupMenu=item_menu, columnPopupMenu=column_menu,
            resizeableColumn="subject", validateDrag=self.validateDrag,
            **self.widgetCreationKeywordArguments(),
        )
        widget.AssignImageList(images)
        self.tree = widget  # Alias historique, sans second contrôle.
        return widget

    def createColumns(self):
        """Déclare les huit colonnes et leurs callbacks métier.

        Les cellules ttk ordinaires ne peuvent pas afficher d'images : les
        indicateurs de pièces jointes et d'ordre ont aussi un rendu textuel.
        """
        cls = note.Note

        def make(name, header, *events, **kwargs):
            """Applique la largeur persistée et le callback commun."""
            return itemctrltk.Column(name, header, *events,
                                    width=self.getColumnWidth(name),
                                    resizeCallback=self.onResizeColumn, **kwargs)

        def sort_by(name):
            """Crée la commande de tri de la présentation."""
            return uicommand.ViewerSortByCommand(viewer=self, value=name)

        return [
            make("ordering", "", cls.orderingChangedEventType(),
                 renderCallback=lambda item: "↕", alignment="center",
                 imageIndicesCallback=self.orderingImageIndices,
                 sortCallback=sort_by("ordering")),
            make("subject", _("Subject"), cls.subjectChangedEventType(),
                 renderCallback=lambda item: item.subject(),
                 imageIndicesCallback=self.subjectImageIndices,
                 sortCallback=sort_by("subject"), editCallback=self.onEditSubject,
                 editControl=inplace_editortk.SubjectCtrl),
            make("description", _("Description"), cls.descriptionChangedEventType(),
                 renderCallback=lambda item: item.description(),
                 sortCallback=sort_by("description"),
                 editCallback=self.onEditDescription,
                 editControl=inplace_editortk.DescriptionCtrl),
            make("attachments", _("Attachments"), cls.attachmentsChangedEventType(),
                 renderCallback=lambda item: str(len(item.attachments())) if item.attachments() else "",
                 imageIndicesCallback=self.attachmentImageIndices,
                 alignment="center"),
            make("categories", _("Categories"), cls.categoryAddedEventType(),
                 cls.categoryRemovedEventType(), cls.categorySubjectChangedEventType(),
                 cls.expansionChangedEventType(), renderCallback=self.renderCategories,
                 sortCallback=sort_by("categories")),
            make("creationDateTime", _("Creation date"),
                 renderCallback=self.renderCreationDateTime,
                 sortCallback=sort_by("creationDateTime")),
            make("modificationDateTime", _("Modification date"),
                 *cls.modificationEventTypes(), renderCallback=self.renderModificationDateTime,
                 sortCallback=sort_by("modificationDateTime")),
            make("id", _("ID"), renderCallback=lambda item: item.id(),
                 sortCallback=sort_by("id")),
        ]

    def _createColumns(self):
        """Conserve le point d'entrée historique pour les appelants externes."""
        return self.createColumns()

    def createCreationToolBarUICommands(self):
        """Expose les commandes de création de notes et de sous-notes."""
        return (uicommand.NoteNew(notes=self.presentation(), settings=self.settings,
                                  viewer=self),
                uicommand.NewSubItem(viewer=self)) + super().createCreationToolBarUICommands()

    def createColumnUICommands(self):
        """Expose les commandes de visibilité des colonnes facultatives."""
        return [
            uicommand.ToggleAutoColumnResizing(viewer=self, settings=self.settings), None,
            *[uicommand.ViewColumn(menuText=label, helpText=help_text,
                                  setting=name, viewer=self)
              for name, label, help_text in (
                  ("ordering", _("&Manual ordering"), _("Show/hide the manual ordering column")),
                  ("description", _("&Description"), _("Show/hide description column")),
                  ("attachments", _("&Attachments"), _("Show/hide attachments column")),
                  ("categories", _("&Categories"), _("Show/hide categories column")),
                  ("creationDateTime", _("&Creation date"), _("Show/hide creation date column")),
                  ("modificationDateTime", _("&Modification date"), _("Show/hide last modification date column")),
                  ("id", _("&ID"), _("Show/hide ID column")),
              )],
        ]

    def isShowingNotes(self):
        """Identifie ce viewer auprès des commandes UI."""
        return True

    def statusMessages(self):
        """Retourne le nombre de notes sélectionnées et présentées."""
        return (_("Notes: %d selected, %d total") %
                (len(self.curselection()), len(self.presentation())), _("Status: n/a"))

    def newItemDialog(self, *args, **kwargs):
        """Préaffecte les catégories filtrées à la nouvelle note."""
        kwargs.setdefault("categories", self.taskFile.categories().filteredCategories())
        return super().newItemDialog(*args, **kwargs)

    def deleteItemCommand(self):
        """Construit la suppression annulable, avec le mode shadow SyncML."""
        return command.DeleteNoteCommand(self.presentation(), self.curselection(),
                                         shadow=self.settings.getboolean("feature", "syncml"))

    def itemEditorClass(self):
        """Importe l'éditeur à la demande pour éviter les cycles d'import."""
        from taskcoachlib.guitk.dialog.editor import NoteEditor
        return NoteEditor

    def newItemCommandClass(self):
        """Retourne la commande métier de création d'une note."""
        return command.NewNoteCommand

    def newSubItemCommandClass(self):
        """Retourne la commande métier de création d'une sous-note."""
        return command.NewSubNoteCommand


class Noteviewer(mixintk.FilterableViewerForCategorizablesMixin, BaseNoteViewer):
    """Viewer de notes avec filtrage par catégories, utilisé par la fabrique Tk."""


# Orthographe historique wxPython, sans créer une seconde classe.
NoteViewer = Noteviewer
