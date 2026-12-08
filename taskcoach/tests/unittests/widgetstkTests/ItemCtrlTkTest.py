"""Tests du contrat Tkinter des colonnes et des menus de Task Coach."""
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock

from . import test_itemctrltk_wgui
from ... import tctktest
from taskcoachlib.widgetstk import itemctrltk


class CtrlWithHideableColumnsUnderTest(itemctrltk._CtrlWithHideableColumnsMixin, ttk.Treeview):
    """Contrôle minimal, sans surcharge des options natives."""
    def __init__(self, parent, columns):
        ttk.Treeview.__init__(self, parent, show='headings')
        itemctrltk._CtrlWithHideableColumnsMixin.__init__(self, parent, columns=columns)


class CtrlWithSortableColumnsUnderTest(itemctrltk._CtrlWithSortableColumnsMixin, ttk.Treeview):
    """Contrôle minimal pour le tri délégué au métier."""
    def __init__(self, parent, columns):
        ttk.Treeview.__init__(self, parent, show='headings')
        itemctrltk._CtrlWithSortableColumnsMixin.__init__(self, parent, columns=columns)


class CtrlWithColumnsUnderTest(itemctrltk.CtrlWithColumnsMixin, ttk.Treeview):
    """Contrôle combiné, sans tri local implicite."""
    def __init__(self, parent, **kwargs):
        ttk.Treeview.__init__(self, parent, show='headings')
        itemctrltk.CtrlWithColumnsMixin.__init__(self, parent, **kwargs)
        self._columns_initialized = True


class CtrlWithColumnsTestCase(tctktest.tkTestCase):
    """Prépare des colonnes et deux lignes pour chaque scénario.

    Contrôle de liste avec fonctionnalité de colonnes pour les tests (version Tk).
    """
    def setUp(self):
        super().setUp()
        self.sort_callback = Mock()
        # self.column1 = itemctrltk.Column("Column 1", "eventType1")  # Initialisation incorrecte
        # self.column2 = itemctrltk.Column("Column 2", "eventType2")  # Initialisation incorrecte
        self.column1 = itemctrltk.Column('first', 'Column 1', 'eventType1', sortCallback=self.sort_callback)
        self.column2 = itemctrltk.Column('second', 'Column 2', 'eventType2')
        self.control = self.createControl()
        self.control.insert('', 'end', iid='item_a', values=('b', 'z'))
        self.control.insert('', 'end', iid='item_b', values=('a', 'y'))

    def createControl(self):
        raise NotImplementedError

    def option_names(self, option):
        return tuple(map(str, self.control.tk.splitlist(self.control[option])))


class CtrlWithHideableColumnsTestsMixin:
    """Mixin fournissant des tests pour les contrôles avec des colonnes
    masquables (version Tk)."""

    def testColumnIsVisibleByDefault(self):
        self.assertIn('first', self.option_names('displaycolumns'))

    def testHideColumn(self):
        # Given: un contrôle avec une colonne visible.
        # When: on masque la colonne.
        # Ne pas confondre columns et displaycolumns
        # self.control.showColumn(self.column1.name(), show=False)
        self.control.showColumn(self.column1, False)
        # Then: la colonne ne doit plus être visible.
        # self.assertNotIn(self.column1.name(), self.control['columns'])
        self.assertNotIn('first', self.option_names('displaycolumns'))
        self.assertIn('first', self.option_names('columns'))
        self.assertEqual('b', self.control.set('item_a', 'first'))
        self.assertFalse(self.column1.is_shown())

    def testShowColumn(self):
        # Given: un contrôle avec une colonne masquée.
        # Ne pas confondre columns et displaycolumns
        # self.control.showColumn(self.column1.name(), show=False)
        self.control.showColumn('first', False)
        # When: on ré-affiche la colonne.
        # self.control.showColumn(self.column1.name(), show=True)
        self.control.showColumn('first', True)
        # Then: la colonne doit être à nouveau visible.
        # self.assertIn(self.column1.name(), self.control['columns'])
        self.assertEqual(('first', 'second'), self.option_names('displaycolumns'))
        self.assertTrue(self.column1.is_shown())


class CtrlWithSortableColumnsTestsMixin:
    """
    Mixin pour tester la fonctionnalité de tri des colonnes (version Tk).

    Contrôle avec colonnes triables pour les tests (version Tk).
    """
    def testDefaultSortColumn(self):
        # # Given: un contrôle avec des colonnes triables.
        # # When: on vérifie la colonne de tri par défaut.
        # # Then: il ne doit y avoir aucune colonne de tri.
        # self.assertCurrentSortColumn(None)
        self.assertIsNone(self.control.sort_column)

    def testSortByColumn(self):
        # Given: un contrôle avec des éléments non triés.
        # When: on trie par une colonne.
        # self.control.sort_by(self.column1.name())
        self.control.sort_by('first')
        # Then: la colonne de tri doit être mise à jour.
        # self.assertCurrentSortColumn(self.column1.name())
        self.sort_callback.assert_called_once()
        # # And: le tri ne doit pas être inversé.
        # self.assertFalse(self.control.sort_reverse)
        # # And: les éléments doivent être triés.
        # children = self.control.get_children('')
        # self.assertEqual(('item_b', 'item_a'), children)
        self.assertEqual(('item_a', 'item_b'), self.control.get_children(''))

    # def tstSortByColumnReverse(self):
    #     #Given: un contrôle trié par une colonne.
    #     slf.control.sort_by(self.column1.name())
    #     #When: on trie à nouveau par la même colonne.
    #     slf.control.sort_by(self.column1.name())
    #     #Then: le tri doit être inversé.
    #     slf.assertTrue(self.control.sort_reverse)
    #     #And: les éléments doivent être triés en ordre inverse.
    #     cildren = self.control.get_children('')
    #     self.assertEqual(('item_a', 'item_b'), children)

    def testSortIndicatorDoesNotSort(self):
        self.control.showSortColumn('first')
        self.control.showSortOrder(ascending=False)
        self.assertEqual('first', self.control.sort_column)
        self.assertTrue(self.control.sort_reverse)
        self.assertIn('↓', self.control.heading('first', 'text'))
        self.sort_callback.assert_not_called()
        self.assertEqual(('item_a', 'item_b'), self.control.get_children(''))

    def testNoImplicitLocalSort(self):
        self.control.sort_by('second')
        self.assertEqual(('item_a', 'item_b'), self.control.get_children(''))


class CtrlWithHideableColumnsTest(
    CtrlWithHideableColumnsTestsMixin, CtrlWithColumnsTestCase
):
    """
    Classe de test pour les contrôles avec des colonnes masquables (version Tk).
    """
    def createControl(self):
        return CtrlWithHideableColumnsUnderTest(self.root, [self.column1, self.column2])


class CtrlWithSortableColumnsTest(
    CtrlWithSortableColumnsTestsMixin, CtrlWithColumnsTestCase
):
    """
        Classe de test pour un contrôle avec des colonnes triables (version Tk).
        """
    def createControl(self):
        return CtrlWithSortableColumnsUnderTest(self.root, [self.column1, self.column2])


class CtrlWithColumnsTest(
    CtrlWithHideableColumnsTestsMixin,
    CtrlWithSortableColumnsTestsMixin,
    CtrlWithColumnsTestCase
):
    """Classe de test pour les contrôles avec colonnes (version Tk)."""
    def createControl(self):
        return CtrlWithColumnsUnderTest(self.root, columns=[self.column1, self.column2])


class TreeviewWithColumnPopupMenuTest(CtrlWithColumnsTestCase):
    def createControl(self):
        self.menu = tk.Menu(self.root, tearoff=False)
        return CtrlWithColumnsUnderTest(self.root, columns=[self.column1, self.column2], columnPopupMenu=self.menu)

    def testColumnHeaderPopupMenu(self):
        # Isoler la distribution du menu de la géométrie et du grab Tk.
        self.control.identify_region = Mock(return_value='heading')
        self.control.columnNameAt = Mock(return_value='first')
        self.control.show_popup_menu = Mock(return_value='break')
        event = SimpleNamespace(widget=self.control, x=10, y=10, x_root=10, y_root=10)
        self.assertEqual('break', self.control.onColumnPopupMenu(event))
        self.assertEqual('first', self.control.popupColumn())
        self.control.show_popup_menu.assert_called_once_with(event, self.menu)

    def testNoColumnMenuOnCell(self):
        self.control.identify_region = Mock(return_value='cell')
        self.control.show_popup_menu = Mock()
        self.control.onColumnPopupMenu(SimpleNamespace(x=10, y=30))
        self.control.show_popup_menu.assert_not_called()


class TaskTreeWithColumnPopupMenuTest(TreeviewWithColumnPopupMenuTest):
    def createControl(self):
        self.menu = tk.Menu(self.root, tearoff=False)
        # return itemctrltk.TaskTree(self.root, columns=[self.column1, self.column2], columnPopupMenu=self.menu, show='headings')
        return test_itemctrltk_wguitreectrltktreectrltktreectrltk.TaskTree(self.root, columns=[self.column1, self.column2], columnPopupMenu=self.menu, show='headings')

    def testExplicitLocalSort(self):
        self.control.sort_by('second')
        self.assertEqual(('item_b', 'item_a'), self.control.get_children(''))
        self.control.sort_by('second')
        self.assertEqual(('item_a', 'item_b'), self.control.get_children(''))
