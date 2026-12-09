# -*- coding: utf-8 -*-
"""Tests ciblés du viewer, sans ouverture d'une fenêtre principale Task Coach.

À exécuter depuis la racine Python du projet (celle contenant taskcoachlib),
avec : python -m unittest discover -s /chemin/vers/ce/fichier -p test_attachmenttk.py -v
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from taskcoachlib.domain import attachment
from taskcoachlib.guitk.viewer import attachmenttk


class AttachmentViewerTest(unittest.TestCase):
    """Teste les contrats propres à Attachmentviewer, indépendants de Tk."""

    def setUp(self):
        """Construit un viewer non initialisé graphiquement, avec des réglages ciblés."""
        self.viewer = object.__new__(attachmenttk.Attachmentviewer)
        self.viewer.settings = Mock()
        self.viewer.settings.get.return_value = ''
        self.viewer.imageIndex = {
            name: i for i, name in enumerate(self.viewer.viewerImages)
        }
        self.viewer._detached = False
        self.viewer.select = Mock()
        self.viewer.newItemCommand = Mock()
        self.viewer.newItemCommand.return_value.items = []
        self.addCleanup(attachmenttk.command.Clipboard().clear)
        attachmenttk.command.Clipboard().clear()

    @staticmethod
    def item(kind, location='', **kwargs):
        """Crée un objet minimal pour tester le rendu, sans dépendre de l'E/S."""
        return SimpleNamespace(type_=kind, location=lambda: location,
                               normalizedLocation=lambda base: location, **kwargs)

    def test_alias_and_metadata(self):
        self.assertIs(attachmenttk.AttachmentViewer, attachmenttk.Attachmentviewer)
        self.assertEqual('attachments', self.viewer.coreObjectType)
        self.assertTrue(self.viewer.isShowingAttachments())
        self.assertEqual((attachment.Attachment,), self.viewer.getSupportedPasteTypes())

    def test_type_file_exists(self):
        item = self.item('file', 'test.txt')
        self.assertEqual({0: self.viewer.imageIndex['fileopen']},
                         self.viewer.typeImageIndices(item, exists=lambda path: True))
        self.assertEqual({0: self.viewer.imageIndex['fileopen_red']},
                         self.viewer.typeImageIndices(item, exists=lambda path: False))

    def test_empty_file_not_current_directory(self):
        item = self.item('file')
        self.assertEqual({0: self.viewer.imageIndex['fileopen_red']},
                         self.viewer.typeImageIndices(item, exists=lambda path: True))

    def test_folder_uri_and_remote_host(self):
        with tempfile.TemporaryDirectory(prefix='Task Coach ') as directory:
            item = self.item('uri', Path(directory).as_uri())
            self.assertTrue(self.viewer._isFolderUri(item))
            self.assertEqual({0: self.viewer.imageIndex['folder_blue_icon']},
                             self.viewer.typeImageIndices(item))
            self.assertEqual(self.viewer.TYPE_NAMES['folder'], self.viewer.getTypeName(item))
        self.assertFalse(self.viewer._isFolderUri(self.item('uri', 'file://remote.invalid/tmp')))
        self.assertFalse(self.viewer._isFolderUri(self.item('uri', 'file://[')))

    def test_link_mail_unknown(self):
        for kind, location, expected in (
            ('uri', 'https://example.org', 'earth_blue_icon'),
            ('mail', 'mail.eml', 'envelope_icon'),
            ('unknown', '', None),
        ):
            self.assertEqual({0: self.viewer.imageIndex.get(expected, -1)},
                             self.viewer.typeImageIndices(self.item(kind, location)))

    def test_columns_and_notes(self):
        self.viewer.getColumnWidth = Mock(return_value=100)
        self.viewer.onResizeColumn = Mock()
        self.viewer._sortCommand = Mock(return_value=Mock())
        columns = self.viewer._createColumns()
        self.assertEqual(['type', 'subject', 'description', 'notes', 'creationDateTime',
                          'modificationDateTime', 'id'], [col.name() for col in columns])
        self.assertTrue(columns[1].eventTypes())
        self.assertTrue(columns[3].eventTypes())
        self.assertNotIn('', columns[0].eventTypes())
        self.assertEqual('✓', columns[3].render(SimpleNamespace(notes=lambda: [1])))
        self.assertEqual('', columns[3].render(SimpleNamespace(notes=lambda: [])))
        self.assertEqual('abc', columns[-1].render(SimpleNamespace(id=lambda: 'abc')))
        self.assertTrue(columns[-1].hasSortCallback())

    def test_sort_dates_and_id_raw(self):
        sorter = attachmenttk._AttachmentSorter.__new__(attachmenttk._AttachmentSorter)
        rows = [SimpleNamespace(creationDateTime=lambda: 3, modificationDateTime=lambda: 1, id=lambda: 'b'),
                SimpleNamespace(creationDateTime=lambda: 1, modificationDateTime=lambda: 3, id=lambda: 'a')]
        self.assertEqual(rows[::-1], sorted(rows, key=sorter.createSortKeyFunction('creationDateTime')))
        self.assertEqual(rows, sorted(rows, key=sorter.createSortKeyFunction('modificationDateTime')))
        self.assertEqual(rows[::-1], sorted(rows, key=sorter.createSortKeyFunction('id')))

    def test_drop_does_not_nest_attachments(self):
        items = [object(), object()]
        self.assertTrue(self.viewer._addAttachments(items, object()))
        self.viewer.newItemCommand.assert_called_once_with(attachments=items)
        self.viewer.newItemCommand.return_value.do.assert_called_once_with()
        self.viewer.select.assert_called_once_with(items)

    def test_empty_drop_and_detached(self):
        self.assertFalse(self.viewer._addAttachments([], None))
        self.viewer._detached = True
        self.assertFalse(self.viewer._addAttachments([object()], None))
        self.viewer.newItemCommand.assert_not_called()

    def test_paste_rejects_mixed_types(self):
        attachmenttk.command.Clipboard().put([object()], object())
        self.assertFalse(self.viewer.canPasteAttachments())
        self.assertIsNone(self.viewer.pasteItemCommand())
        self.viewer.newItemCommand.assert_not_called()

    def test_paste_targets_viewer_not_source(self):
        # Mock(spec=...) respecte isinstance sans construire un FileAttachment réel.
        original = Mock(spec=attachment.Attachment)
        clone = Mock(spec=attachment.Attachment)
        original.copy = Mock(return_value=clone)
        source = Mock()
        attachmenttk.command.Clipboard().put([original], source)
        self.viewer.newItemCommand.return_value.items = [clone]
        self.assertTrue(self.viewer.pasteAttachments())
        self.viewer.newItemCommand.assert_called_once_with(attachments=[clone])
        self.viewer.newItemCommand.return_value.do.assert_called_once_with()
        self.viewer.select.assert_called_once_with([clone])
        source.extend.assert_not_called()
        source.removeItems.assert_not_called()

    def test_paste_command_keeps_toolbar_name(self):
        # Aucun UICommand concret n'a besoin d'être initialisé pour ce contrat.
        cmd = object.__new__(attachmenttk._AttachmentPaste)
        self.assertEqual('EditPaste', cmd.uniqueName())

    def test_no_subitems(self):
        self.assertIsNone(self.viewer.newSubItemCommandClass())


if __name__ == '__main__':
    unittest.main()
