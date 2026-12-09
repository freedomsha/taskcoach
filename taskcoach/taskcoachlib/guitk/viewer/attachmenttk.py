# -*- coding: utf-8 -*-
"""Task Coach - visualiseur Tkinter des pièces jointes.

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

Le viewer délègue le rendu, la sélection, les événements et les colonnes
à VirtualListCtrl. La collection source reste distincte de sa présentation.
"""

import logging
import os
from urllib.parse import urlsplit
from urllib.request import url2pathname

from taskcoachlib import command
from taskcoachlib.command import base as commandbase
from taskcoachlib.domain import attachment
from taskcoachlib.i18n import _
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk.viewer import basetk, mixintk
from taskcoachlib.widgetstk import itemctrltk, listctrltk

log = logging.getLogger(__name__)


class _AttachmentSorter(attachment.AttachmentSorter):
    """Adapte les clés de tri absentes ou incompatibles du domaine actuel."""

    def createSortKeyFunction(self, sortKey):
        """Trie les dates brutes et les ID, sans passer de kwargs aux dates."""
        if sortKey in ('creationDateTime', 'modificationDateTime', 'id'):
            return lambda item: getattr(item, sortKey)()
        return super().createSortKeyFunction(sortKey)

    def _getSortEventTypes(self, attribute):
        """Observe les modifications métier susceptibles de changer la date."""
        if attribute == 'modificationDateTime':
            return tuple(dict.fromkeys(attachment.Attachment.modificationEventTypes()))
        if attribute in ('creationDateTime', 'id'):
            return ()  # Ces valeurs ne sont pas modifiées par l'éditeur.
        return super()._getSortEventTypes(attribute)


class _NewAttachmentsCommand(commandbase.NewItemCommand):
    """Crée des pièces jointes dans une collection indépendante de tout owner."""

    singular_name = _("New attachment")
    plural_name = _("New attachments")

    def __init__(self, collection, attachments=None, **kwargs):
        """Utilise les objets déposés, ou crée un fichier à renseigner."""
        if attachments is None:
            attachments = [attachment.FileAttachment('', subject=_("New attachment"))]
        super().__init__(collection, list(attachments), **kwargs)


class _DeleteAttachmentsCommand(command.DeleteCommand):
    """Supprime dans une collection indépendante, sans hypothèse de parent()."""

    def modified_items(self):
        """Une pièce jointe autonome n'a pas de parent composite à modifier."""
        return []


class _CutAttachmentsCommand(command.CutCommand):
    """Coupe des pièces jointes autonomes avec le presse-papiers métier."""

    def modified_items(self):
        """Aucun parent composite ne doit être modifié."""
        return []


class _AttachmentPaste(uicommand.EditPaste):
    """Colle dans le viewer destinataire, et non dans la collection d'origine."""

    def __init__(self, viewer):
        """Conserve le destinataire explicite de la commande de collage."""
        self._attachment_viewer = viewer
        super().__init__()

    def uniqueName(self):
        """Conserve le nom utilisé par les perspectives de barre d'outils."""
        return 'EditPaste'

    def enabled(self, event=None):
        """N'autorise que les pièces jointes, jamais les tâches ou les notes."""
        return self._attachment_viewer.canPasteAttachments()

    def doCommand(self, event=None):
        """Exécute le collage annulable sur la collection ou son propriétaire."""
        return self._attachment_viewer.pasteAttachments()


class Attachmentviewer(
    mixintk.AttachmentDropTargetMixin,
    basetk.SortableViewerWithColumns,
    mixintk.SortableViewerForAttachmentsMixin,
    mixintk.SearchableViewerMixin,
    mixintk.NoteColumnMixin,
    basetk.ListViewer,
):
    """Affiche une collection observable de fichiers, liens, dossiers et mails.

    LocalAttachmentViewer (dialog/editor.py) spécialise les commandes métier
    pour agir sur le propriétaire. Le nom historique Attachmentviewer est
    conservé, ainsi que l'alias AttachmentViewer.
    """

    SorterClass = _AttachmentSorter
    defaultTitle = _("Attachments")
    defaultBitmap = 'paperclip_icon'
    coreObjectType = 'attachments'
    viewerImages = list(dict.fromkeys(list(basetk.ListViewer.viewerImages) + [
        'fileopen', 'fileopen_red', 'folder_blue_icon', 'earth_blue_icon',
        'envelope_icon', 'note_icon',
    ]))
    TYPE_NAMES = {
        'file': _("File"), 'folder': _("Folder"), 'uri': _("Link"),
        'mail': _("Email"), 'unknown': _("Unknown"),
    }
    # Tk 8.6 n'affiche pas d'image dans une cellule ordinaire. Les codes
    # courts tiennent dans les 28 px historiques de la colonne type.
    TYPE_MARKERS = {
        'fileopen': 'F', 'fileopen_red': '!', 'folder_blue_icon': 'D',
        'earth_blue_icon': '↗', 'envelope_icon': '@', None: '?',
    }
    SORT_KEYS = ('subject', 'description', 'creationDateTime', 'modificationDateTime', 'id')

    def __init__(self, parent, attachmentsToShow, taskFile, settings, **kwargs):
        """Prépare la collection avant que le constructeur commun crée la vue.

        La collection observable n'est pas copiée : les autres viewers et
        l'éditeur doivent voir les mêmes mutations. Une liste ordinaire est
        convertie en AttachmentList, dont le viewer devient le détenteur.
        """
        if attachmentsToShow is None:
            raise TypeError('attachmentsToShow doit être une collection de pièces jointes')
        if not callable(getattr(attachmentsToShow, 'addItemEventType', None)):
            attachmentsToShow = attachment.AttachmentList(attachmentsToShow)
        self.attachments = attachmentsToShow
        self._attachmentCommandCollection = (
            attachmentsToShow if hasattr(attachmentsToShow, 'newItemMenuText')
            and hasattr(attachmentsToShow, 'openItemMenuText')
            else attachment.AttachmentList()
        )
        if 'settingsSection' not in kwargs and 'settingssection' not in kwargs:
            kwargs['settingsSection'] = 'attachmentviewer'
        super().__init__(parent, taskFile, settings, **kwargs)

    @property
    def tree(self):
        """Alias historique du contrôle métier, sans deuxième état à maintenir."""
        return self.widget

    def domainObjectsToView(self):
        """Retourne la collection observable non filtrée et non triée."""
        return self.attachments

    def isShowingAttachments(self):
        """Identifie la famille métier même si la liste est vide."""
        return True

    def curselectionIsInstanceOf(self, class_):
        """Conserve la réponse historique pour Attachment, y compris à vide."""
        if class_ is attachment.Attachment:
            return True
        selection = self.curselection(forceUpdate=True)
        return bool(selection) and all(isinstance(item, class_) for item in selection)

    def getSupportedPasteTypes(self):
        """Indique aux commandes génériques les seuls objets acceptés."""
        return (attachment.Attachment,)

    def createWidget(self, parent):
        """Construit un VirtualListCtrl avec le viewer comme source métier."""
        # Import tardif : les menus et éditeurs importent eux-mêmes des viewers.
        from taskcoachlib.guitk import menutk

        images = self.createImageList()
        self._columns = self._createColumns()
        item_menu, column_menu = self._createPopupMenus(menutk)
        self._popupMenus.extend((item_menu, column_menu))
        options = self.widgetCreationKeywordArguments()
        widget = listctrltk.VirtualListCtrl(
            parent, self.columns(),
            selectCommand=self.onSelect,
            editCommand=self._editFromWidget,
            itemPopupMenu=item_menu,
            columnPopupMenu=column_menu,
            resizeableColumn='subject',
            dataSource=self,
            displaycolumns=[col.name() for col in self.visibleColumns()],
            headingImageProvider=lambda index: images[index] if 0 <= index < len(images) else None,
            **options,
        )
        widget.AssignImageList(images)
        # Les menus locaux ne doivent pas installer de bind_all, qui ferait
        # agir le dernier viewer ouvert sur une autre sélection.
        widget.bind('<Control-v>', self._pasteFromWidget, add='+')
        widget.bind('<Control-c>', self._copyFromWidget, add='+')
        widget.bind('<Control-x>', self._cutFromWidget, add='+')
        widget.bind('<Control-Delete>', self._deleteFromWidget, add='+')
        return widget

    def _createPopupMenus(self, menutk):
        """Construit les deux menus avec leurs signatures Tk et leur contexte."""
        viewer = self

        class ItemMenu(menutk.AttachmentPopupMenu):
            """Menu de ligne dont les raccourcis restent propres au contrôle."""

            def bindAccelerator(self, uiCommand):
                """Laisse le Treeview gérer ses propres raccourcis."""
                return None

            def appendUICommands(self, *commands, **kwargs):
                """Remplace le collage historique par le collage destinataire."""
                commands = tuple(_AttachmentPaste(viewer) if type(cmd) is uicommand.EditPaste
                                 else cmd for cmd in commands)
                return super().appendUICommands(*commands, **kwargs)

        class ColumnMenu(menutk.ColumnPopupMenu):
            """Menu de colonnes sans raccourcis globaux."""

            def bindAccelerator(self, uiCommand):
                """Ne crée aucun binding global depuis ce menu contextuel."""
                return None

        window = self.winfo_toplevel()
        item_menu = ItemMenu(self, window, self.settings, self._attachmentCommandCollection, self)
        column_menu = ColumnMenu(self, window)
        column_menu.columnIndex = -1
        column_menu.appendUICommands(*column_menu.getUICommands())
        item_menu.configure(postcommand=lambda: self._prepareItemMenu(item_menu))
        column_menu.configure(postcommand=lambda: self._prepareColumnMenu(column_menu))
        return item_menu, column_menu

    def _prepareItemMenu(self, menu):
        """Actualise la sélection avant que les commandes lisent leur état."""
        self.updateSelection()
        menu.updateUICommandEntries()

    def _prepareColumnMenu(self, menu):
        """Convertit le nom mémorisé par le contrôle en indice visible."""
        name = self.widget.popupColumn()
        names = [col.name() for col in self.visibleColumns()]
        menu.columnIndex = names.index(name) if name in names else -1
        menu.updateUICommandEntries()

    def _editFromWidget(self, event=None):
        """Ouvre l'éditeur avec une sélection synchronisée après activation."""
        self.updateSelection()
        selection = self.curselection()
        if selection:
            dialog = self.editItemDialog(selection, 'edit', getattr(event, 'columnName', '') or '')
            if dialog is not None:
                dialog.deiconify()
                dialog.lift()
        return 'break'

    def _sortCommand(self, key, label, helpText):
        """Construit le callback de tri métier d'un en-tête."""
        return uicommand.ViewerSortByCommand(viewer=self, value=key,
                                             menuText=label, helpText=helpText)

    @staticmethod
    def _attachmentEvents(method):
        """Déduplique les événements hérités par les trois classes concrètes."""
        classes = (attachment.FileAttachment, attachment.URIAttachment, attachment.MailAttachment)
        return tuple(dict.fromkeys(getattr(cls, method)() for cls in classes))

    def _createColumns(self):
        """Définit les sept colonnes historiques, leur rendu et leurs événements."""
        Column = itemctrltk.Column

        def data(name, title, renderer, events=(), **kwargs):
            """Applique les réglages et le callback de largeur communs."""
            return Column(name, title, *events, width=self.getColumnWidth(name),
                          renderCallback=renderer, resizeCallback=self.onResizeColumn, **kwargs)

        return [
            data('type', _("Type"), self.renderType,
                 self._attachmentEvents('locationChangedEventType'), alignment='center',
                 imageIndicesCallback=self.typeImageIndices),
            data('subject', _("Subject"), lambda item: item.subject(),
                 self._attachmentEvents('subjectChangedEventType'),
                 sortCallback=self._sortCommand('subject', _("Sub&ject"), _("Sort by subject"))),
            data('description', _("Description"), lambda item: item.description(),
                 self._attachmentEvents('descriptionChangedEventType'),
                 sortCallback=self._sortCommand('description', _("&Description"), _("Sort by description"))),
            data('notes', _("Notes"), lambda item: '✓' if item.notes() else '',
                 self._attachmentEvents('notesChangedEventType'), alignment='center',
                 imageIndicesCallback=self.noteImageIndices,
                 headerImageIndex=self.imageIndex.get('note_icon', -1)),
            data('creationDateTime', _("Creation date"), self.renderCreationDateTime,
                 sortCallback=self._sortCommand('creationDateTime', _("&Creation date"), _("Sort by creation date"))),
            data('modificationDateTime', _("Modification date"), self.renderModificationDateTime,
                 tuple(dict.fromkeys(attachment.Attachment.modificationEventTypes())),
                 sortCallback=self._sortCommand('modificationDateTime', _("&Modification date"), _("Sort by last modification date"))),
            data('id', _("ID"), lambda item: item.id(),
                 sortCallback=self._sortCommand('id', _("&ID"), _("Sort by ID"))),
        ]

    def sortKey(self):
        """Ignore les anciens critères non pris en charge par Attachment."""
        keys = [key for key in super().sortKey() if key.lstrip('-') in self.SORT_KEYS]
        return keys or ['subject']

    def createSortByUICommands(self):
        """Exclut le tri par catégorie, absent du domaine des pièces jointes."""
        commands = mixintk.SortableViewerMixin.createSortByUICommands(self)
        commands.append(self._sortCommand('id', _("&ID"), _("Sort by ID")))
        return commands

    def createColumnUICommands(self):
        """Expose toutes les colonnes facultatives dans les menus de visibilité."""
        commands = [uicommand.ToggleAutoColumnResizing(viewer=self, settings=self.settings), None]
        for name, label, helpText in (
            ('description', _("&Description"), _("Show/hide description column")),
            ('notes', _("&Notes"), _("Show/hide notes column")),
            ('creationDateTime', _("&Creation date"), _("Show/hide creation date column")),
            ('modificationDateTime', _("&Modification date"), _("Show/hide last modification date column")),
            ('id', _("&ID"), _("Show/hide ID column")),
        ):
            commands.append(uicommand.ViewColumn(viewer=self, setting=name,
                                                 menuText=label, helpText=helpText))
        return commands

    def createClipboardToolBarUICommands(self):
        """Utilise le collage spécifique pour les éventuelles barres personnalisées."""
        return (uicommand.EditCut(viewer=self), uicommand.EditCopy(viewer=self), _AttachmentPaste(self))

    def createCreationToolBarUICommands(self):
        """Crée la commande New en utilisant les métadonnées d'AttachmentList."""
        return (uicommand.AttachmentNew(attachments=self._attachmentCommandCollection, settings=self.settings, viewer=self),
                ) + super().createCreationToolBarUICommands()

    def createActionToolBarUICommands(self):
        """Ouvre les pièces jointes de la sélection courante."""
        return (uicommand.AttachmentOpen(attachments=self._attachmentCommandCollection, settings=self.settings, viewer=self),
                ) + super().createActionToolBarUICommands()

    @staticmethod
    def _isFolderUri(anAttachment):
        """Reconnaît les URI de répertoires locaux, sans accéder à un hôte distant."""
        if anAttachment.type_ != 'uri':
            return False
        try:
            uri = urlsplit(anAttachment.location())
            if uri.scheme.lower() != 'file' or uri.netloc.lower() not in ('', 'localhost'):
                return False
            return os.path.isdir(url2pathname(uri.path))
        except (OSError, ValueError, TypeError):
            return False

    def _typeIconName(self, anAttachment, exists=os.path.exists):
        """Résout le nom d'icône du type, en distinguant les fichiers absents."""
        kind = anAttachment.type_
        if kind == 'file':
            base = self.settings.get('file', 'attachmentbase')
            try:
                found = bool(anAttachment.location()) and exists(anAttachment.normalizedLocation(base))
            except (OSError, ValueError, TypeError):
                found = False
            return 'fileopen' if found else 'fileopen_red'
        if kind == 'folder' or self._isFolderUri(anAttachment):
            return 'folder_blue_icon'
        return {'uri': 'earth_blue_icon', 'mail': 'envelope_icon'}.get(kind)

    def getTypeName(self, anAttachment):
        """Retourne le nom traduit du type métier (dossier URI compris)."""
        kind = 'folder' if self._isFolderUri(anAttachment) else anAttachment.type_
        return self.TYPE_NAMES.get(kind, self.TYPE_NAMES['unknown'])

    def renderType(self, anAttachment):
        """Affiche un indicateur compact lisible dans une colonne ordinaire."""
        return self.TYPE_MARKERS.get(self._typeIconName(anAttachment), '?')

    def typeImageIndices(self, anAttachment, exists=os.path.exists):
        """Retourne l'indice normal (0) selon le contrat des contrôles Tk."""
        return {0: self.imageIndex.get(self._typeIconName(anAttachment, exists), -1)}

    def getItemTooltipData(self, item):
        """Complète la description par le type, l'état et l'emplacement."""
        kind = self.getTypeName(item)
        if self._typeIconName(item) == 'fileopen_red':
            kind += ' — ' + _("File not found")
        location = item.location() or ''
        return [(None, [kind] + ([str(location)] if location else []))] + super().getItemTooltipData(item)

    def itemEditorClass(self):
        """Résout l'éditeur tardivement pour éviter l'import circulaire."""
        from taskcoachlib.guitk.dialog.editor import AttachmentEditor
        return AttachmentEditor

    def newItemCommandClass(self):
        """Retourne la création autonome; LocalAttachmentViewer la spécialise."""
        return _NewAttachmentsCommand

    def newItemCommand(self, *args, **kwargs):
        """Construit la commande sur la source, pas sur un décorateur filtré."""
        return self.newItemCommandClass()(self.attachments, *args, **kwargs)

    def newSubItemCommandClass(self):
        """Les pièces jointes ne peuvent pas contenir d'autres pièces jointes."""
        return None

    def deleteItemCommandClass(self):
        """Retourne la suppression autonome compatible avec AttachmentList."""
        return _DeleteAttachmentsCommand

    def deleteItemCommand(self):
        """Supprime les objets sélectionnés de la collection autonome."""
        return self.deleteItemCommandClass()(self.attachments, self.curselection(forceUpdate=True))

    def cutItemCommandClass(self):
        """Retourne la commande de coupe autonome, annulable."""
        return _CutAttachmentsCommand

    def cutItemCommand(self):
        """Coupe la sélection depuis la collection autonome."""
        return self.cutItemCommandClass()(self.attachments, self.curselection(forceUpdate=True))

    def _addAttachments(self, attachments, item, **itemDialogKwargs):
        """Dépose dans la collection/owner, jamais sur une pièce jointe existante.

        Les objets sont déjà construits par le mixin. L'import n'ouvre pas
        automatiquement un éditeur : l'utilisateur peut les éditer ensuite.
        Cela évite de répéter un ajout si un éditeur échoue après la commande.
        """
        items = list(attachments)
        if self._detached or not items:
            return False
        self.newItemCommand(attachments=items).do()
        self.select(items)
        return True

    def canPasteAttachments(self):
        """Valide le contenu entier du presse-papiers métier."""
        items = command.Clipboard().peek()
        return not self._detached and bool(items) and all(isinstance(item, attachment.Attachment) for item in items)

    def pasteItemCommand(self):
        """Crée des copies dans le destinataire sans modifier la source."""
        if not self.canPasteAttachments():
            return None
        return self.newItemCommand(attachments=[item.copy() for item in command.Clipboard().peek()])

    def pasteAttachments(self):
        """Exécute le collage annulable, si le contenu est compatible."""
        cmd = self.pasteItemCommand()
        if cmd is None:
            return False
        cmd.do()
        self.select(cmd.items)
        return True

    def _pasteFromWidget(self, event=None):
        """Intercepte Ctrl+V uniquement quand le contrôle a le focus."""
        self.pasteAttachments()
        return 'break'

    def _copyFromWidget(self, event=None):
        """Copie les objets métier sélectionnés, et non leurs iid Tcl."""
        selection = self.curselection(forceUpdate=True)
        if selection:
            command.CopyCommand(self.attachments, selection).do()
        return 'break'

    def _cutFromWidget(self, event=None):
        """Coupe via la commande spécialisée du viewer local ou autonome."""
        if self.curselection(forceUpdate=True):
            self.cutItemCommand().do()
        return 'break'

    def _deleteFromWidget(self, event=None):
        """Supprime via la commande métier du viewer actif."""
        if self.curselection(forceUpdate=True):
            self.deleteItemCommand().do()
        return 'break'


# Compatibilité avec les imports historiques et les noms de classes wx.
AttachmentViewer = Attachmentviewer
