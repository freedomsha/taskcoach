# -*- coding: utf-8 -*-
"""Tests d'intégration : python -m unittest -v test_listctrltk_wgui.

À lancer avec le paquet Task Coach importable et un écran X/Wayland, ou
xvfb-run -a python -m unittest -v test_listctrltk_wgui.
"""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from taskcoachlib.widgetstk.listctrltk import VirtualListCtrl, Column


class Source:
    def __init__(self):
        self.rows = [{'name': 'A', 'value': 1}, {'name': 'B', 'value': 2},
                     {'name': 'C', 'value': 3}]

    def getItemCount(self):
        return len(self.rows)

    def getItemWithIndex(self, index):
        return self.rows[index]

    def getItemTooltipData(self, obj):
        return obj['name']


class ListCtrlTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Écran Tk indisponible : {exc}')
        self.addCleanup(self.root.destroy)
        self.root.geometry('600x300')
        self.source = Source()
        self.selected = Mock()
        self.edited = Mock()
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.columns = [Column('name', 'Nom', renderCallback=lambda obj: obj['name']),
                        Column('value', 'Valeur', renderCallback=lambda obj: obj['value'])]
        self.ctrl = VirtualListCtrl(self.root, self.columns,
                                    selectCommand=lambda: self.selected(),
                                    editCommand=lambda event: self.edited(event))
        self.ctrl.setDataSource(self.source)
        self.ctrl.pack(fill='both', expand=True)
        self.ctrl.RefreshAllItems()
        self.root.update()

    def tearDown(self):
        if hasattr(self, 'errors'):
            self.assertEqual(self.errors, [])

    def test_population(self):
        self.assertEqual(self.ctrl.GetItemCount(), 3)
        self.assertEqual(self.ctrl.getItemCount(), 3)
        self.assertEqual(self.ctrl.OnGetItemText(0, 1), '1')
        self.assertEqual(self.ctrl.OnGetItemTooltipData(0, 0), 'A')
        self.assertEqual(self.ctrl.set(self.ctrl.getTreeItem(self.source.rows[0]), 'name'), 'A')

    def test_multiselection(self):
        a, b, c = self.source.rows
        self.ctrl.select([a, c])
        self.root.update()
        self.assertEqual(self.ctrl.curselection(), [a, c])
        self.selected.assert_called_once_with()
        self.ctrl.select([b])
        self.assertEqual(self.ctrl.curselection(), [b])
        self.ctrl.select_all()
        self.assertEqual(self.ctrl.curselection(), [a, b, c])
        self.ctrl.clear_selection()
        self.assertEqual(self.ctrl.curselection(), [])

    def test_native_selection_event(self):
        self.ctrl.selection_set(self.ctrl.get_children()[0])
        self.root.update()
        self.selected.assert_called_once_with()
        self.ctrl.bindEventHandlers()
        self.ctrl.selection_set(self.ctrl.get_children()[1])
        self.root.update()
        self.assertEqual(self.selected.call_count, 2)

    def test_reorder_preserves_iid_selection_focus(self):
        a, b, c = self.source.rows
        iid = self.ctrl.getTreeItem(b)
        self.ctrl.select([b])
        self.root.update()
        self.selected.reset_mock()
        self.source.rows[:] = [c, b, a]
        self.ctrl.RefreshAllItems()
        self.root.update()
        self.assertEqual(self.ctrl.getTreeItem(b), iid)
        self.assertEqual(self.ctrl.focus(), iid)
        self.assertEqual(self.ctrl.curselection(), [b])
        self.selected.assert_not_called()
        self.assertEqual(self.ctrl.get_children()[0], self.ctrl.getTreeItem(c))

    def test_partial_refresh_does_not_insert(self):
        a = self.source.rows[0]
        iid = self.ctrl.getTreeItem(a)
        self.ctrl.item(iid, tags=('external',))
        a['name'] = 'updated'
        self.ctrl.RefreshItems(a, {'name': 'not visible', 'value': 7})
        self.assertEqual(self.ctrl.set(iid, 'name'), 'updated')
        self.assertIn('external', self.ctrl.item(iid, 'tags'))
        self.assertEqual(self.ctrl.GetItemCount(), 3)

    def test_coalescing_zero(self):
        self.ctrl.scheduleRefresh(3)
        self.ctrl.scheduleRefresh(1)
        self.ctrl.scheduleRefresh(0)
        self.root.update()
        self.assertEqual(self.ctrl.GetItemCount(), 0)
        self.assertEqual(self.ctrl._item_to_object, {})
        self.ctrl.forceRefresh()
        self.root.update()
        self.assertEqual(self.ctrl.GetItemCount(), 3)

    def test_delete_selected(self):
        a = self.source.rows.pop(0)
        self.ctrl.select([a])
        self.root.update()
        self.selected.reset_mock()
        self.ctrl.RefreshAllItems()
        self.root.update()
        self.assertIsNone(self.ctrl.getTreeItem(a))
        self.assertEqual(self.ctrl.curselection(), [])
        self.selected.assert_called_once_with()

    def test_hittest_and_activation(self):
        iid = self.ctrl.get_children()[0]
        x, y, w, h = self.ctrl.bbox(iid, 'value')
        event = SimpleNamespace(x=x+w//2, y=y+h//2, keysym='')
        self.assertEqual(self.ctrl.HitTest((event.x, event.y)), (0, 'cell', 1))
        self.ctrl.onItemActivated(event)
        self.assertEqual(event.columnName, 'value')
        self.edited.assert_called_once_with(event)
        self.assertEqual(self.ctrl.HitTest((event.x, 2))[0], -1)

    def test_hidden_and_reordered_columns(self):
        self.ctrl.setColumns(self.columns, displaycolumns=['value'])
        self.ctrl.RefreshAllItems()
        iid = self.ctrl.get_children()[0]
        self.assertEqual(self.ctrl.set(iid, 'name'), 'A')
        x, y, w, h = self.ctrl.bbox(iid, 'value')
        self.assertEqual(self.ctrl.HitTest((x+w//2, y+h//2))[2], 0)
        self.assertEqual(self.ctrl.OnGetItemText(0, 0), '1')

    def test_failed_render_preserves_rows(self):
        self.source.rows.append({'name': 'invalid'})
        previous = self.ctrl.get_children()
        with self.assertRaises(KeyError):
            self.ctrl.RefreshAllItems()
        self.assertEqual(self.ctrl.get_children(), previous)
        self.assertFalse(self.ctrl._refreshing)

    def test_destroy_cancels_pending_callbacks(self):
        self.ctrl.scheduleRefresh()
        self.ctrl.onSelect()
        self.ctrl.destroy()
        self.root.update()
        self.assertIsNone(self.ctrl._refresh_after)
        self.assertIsNone(self.ctrl._selection_after)

    def test_appearance(self):
        obj = SimpleNamespace(foregroundColor=lambda recursive: (10, 20, 30),
                              backgroundColor=lambda recursive: 'SYS_COLOUR_WINDOW',
                              font=lambda recursive: ('TkDefaultFont', 10, 'bold'))
        self.source.rows[0] = obj
        attrs = self.ctrl.OnGetItemAttr(0)
        self.assertEqual(attrs['foreground'], '#0a141e')
        self.assertNotIn('background', attrs)


if __name__ == '__main__':
    unittest.main()
