"""Tests de non-régression du TreeListCtrl (nécessite Tk et un affichage).

Depuis le dossier contenant taskcoachlib :
    python -m unittest discover -s /chemin/vers/ce/fichier -p TreeCtrlTkTest.py -v
Sous Linux sans écran : préfixer avec xvfb-run -a.
Les véritables mixins du projet sont importés ; aucun mock de Tk.
"""
import tkinter as tk
import unittest
from dataclasses import dataclass, field
from types import SimpleNamespace

from taskcoachlib.widgetstk.itemctrltk import Column
from taskcoachlib.widgetstk.treectrltk import TreeCtrl, TreeListCtrl, CheckTreeCtrl


@dataclass(eq=False)
class Node:
    title: str
    children: list = field(default_factory=list)
    expanded: bool = False
    state: object = False
    radio: bool = False
    color: object = None

    def foregroundColor(self, recursive=True):
        return self.color


class Adapter:
    def __init__(self):
        self.a = Node('a', [Node('a1'), Node('a2')])
        self.b = Node('b')
        self.roots = [self.a, self.b]
        self.flat = False

    def getRootItems(self):
        return self.roots if not self.flat else [self.a, *self.a.children, self.b]

    def get_tree_children(self, obj):
        return obj.children

    def isTreeViewer(self):
        return not self.flat

    def getItemExpanded(self, obj):
        return obj.expanded

    def setItemExpanded(self, obj, expanded):
        obj.expanded = expanded

    def getIsItemChecked(self, obj):
        return obj.state

    def getItemParentHasExclusiveChildren(self, obj):
        return obj.radio


class TreeCtrlTkTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Affichage Tk indisponible : {exc}')
        self.root.geometry('600x300')
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.adapter = Adapter()
        self.selected = []
        self.drops = []
        self.checked = []
        self.sort_calls = []
        self.columns = [Column('subject', 'Sujet', renderCallback=lambda obj: obj.title,
                               sortCallback=lambda *args: self.sort_calls.append(args)),
                        Column('detail', 'Détail', renderCallback=lambda obj: obj.title.upper(), is_shown=False)]

    def tearDown(self):
        if hasattr(self, 'root'):
            self.root.destroy()
            self.assertEqual(self.errors, [])

    def make_tree(self, cls=TreeListCtrl, **kwargs):
        kwargs.setdefault('selectCommand', lambda: self.selected.append(self.tree.curselection()))
        kwargs.setdefault('dragAndDropCommand', lambda *args: self.drops.append(args))
        self.tree = cls(self.root, self.adapter, self.columns, **kwargs)
        self.tree.pack(fill='both', expand=True)
        self.tree.RefreshAllItems()
        self.root.update()
        return self.tree

    def test_root_and_descendants(self):
        tree = self.make_tree()
        a = tree.itemForObject(self.adapter.a)
        self.assertEqual(tree.GetRootItem(), '')
        self.assertEqual(tree.GetItemCount(), 4)
        self.assertEqual(tree.GetChildrenCount(a), 2)
        self.assertFalse(tree.IsExpanded(a))
        self.assertTrue(tree.isAnyItemExpandable())
        tree.Expand(a)
        self.assertTrue(tree.isAnyItemCollapsable())
        self.assertTrue(self.adapter.a.expanded)
        tree.RefreshAllItems()
        a = tree.itemForObject(self.adapter.a)
        self.assertTrue(tree.IsExpanded(a))
        tree.Collapse(a)
        self.assertFalse(self.adapter.a.expanded)
        self.assertEqual(tree.GetChildrenCount(a), 2)

    def test_selection_model_and_refresh(self):
        tree = self.make_tree()
        a, b = self.adapter.a, self.adapter.b
        tree.select([a, b])
        self.root.update()
        self.assertCountEqual(tree.curselection(), [a, b])
        self.assertEqual(len(self.selected), 1)
        tree.RefreshAllItems()
        self.root.update()
        self.assertCountEqual(tree.curselection(), [a, b])
        self.assertEqual(len(self.selected), 1)
        tree.select([b])
        self.root.update()
        self.assertEqual(tree.curselection(), [b])
        tree.clear_selection()
        self.root.update()
        self.assertEqual(tree.curselection(), [])

    def test_delete_subtree_cleans_mappings(self):
        tree = self.make_tree()
        a = self.adapter.a
        tree.delete(tree.itemForObject(a), tree.itemForObject(a.children[0]))
        self.assertIsNone(tree.itemForObject(a))
        for child in a.children:
            self.assertIsNone(tree.itemForObject(child))
        self.assertEqual(tree.GetItemCount(), 1)

    def test_unhashable_object(self):
        @dataclass
        class Unhashable:
            title: str
            children: list = field(default_factory=list)
            expanded: bool = False
        obj = Unhashable('dict-like')
        self.adapter.roots = [obj]
        tree = self.make_tree()
        tree.select([obj])
        self.assertEqual(tree.curselection(), [obj])
        tree.RefreshAllItems()
        self.assertEqual(tree.curselection(), [obj])

    def test_flat_mode(self):
        tree = self.make_tree()
        self.adapter.flat = True
        tree.RefreshAllItems()
        self.assertEqual(len(tree.get_children('')), 4)
        self.assertFalse(tree.isAnyItemExpandable())

    def test_hidden_columns_and_sort(self):
        tree = self.make_tree()
        a = tree.itemForObject(self.adapter.a)
        self.assertEqual(tree.set(a, 'detail'), 'A')
        self.assertFalse(tree.isColumnVisible('detail'))
        tree.showColumn(self.columns[1], True)
        self.assertTrue(tree.isColumnVisible('detail'))
        tree.sort_by('subject')
        self.assertEqual(len(self.sort_calls), 1)
        self.assertEqual(tree.get_children('')[0], a)

    def test_targeted_refresh(self):
        tree = self.make_tree()
        a = tree.itemForObject(self.adapter.a)
        self.adapter.a.title = 'nouveau'
        self.adapter.a.color = '#cc0000'
        tree.RefreshItems(self.adapter.a)
        self.assertEqual(tree.itemForObject(self.adapter.a), a)
        self.assertEqual(tree.set(a, 'subject'), 'nouveau')
        self.assertEqual(tree.set(a, 'detail'), 'NOUVEAU')
        self.assertTrue(any(t.startswith('_tc_appearance_') for t in tree.item(a, 'tags')))
        self.adapter.a.color = None
        tree.RefreshItems(self.adapter.a)
        self.assertFalse(any(t.startswith('_tc_appearance_') for t in tree.item(a, 'tags')))

    def test_schedule_coalescing(self):
        tree = self.make_tree()
        calls = []
        original = tree.RefreshAllItems
        def refresh(count=0):
            calls.append(count)
            original(count)
        tree.RefreshAllItems = refresh
        for i in range(10):
            tree.scheduleRefresh(i)
        self.root.update()
        self.assertEqual(len(calls), 1)
        tree.scheduleRefresh()
        tree.forceRefresh()
        self.root.update()
        self.assertEqual(len(calls), 2)

    def test_destroy_cancels_pending_refresh(self):
        tree = self.make_tree()
        tree.scheduleRefresh()
        tree.destroy()
        self.root.update()
        self.assertTrue(tree._destroyed)

    def test_cycle_does_not_erase_old_tree(self):
        tree = self.make_tree()
        self.adapter.a.children.append(self.adapter.a)
        with self.assertRaises(ValueError):
            tree.RefreshAllItems()
        self.assertEqual(tree.GetItemCount(), 4)

    def test_drop_callback_and_cycle(self):
        tree = self.make_tree()
        a = tree.itemForObject(self.adapter.a)
        b = tree.itemForObject(self.adapter.b)
        child = tree.itemForObject(self.adapter.a.children[0])
        tree.OnDrop(child, [a], 0, 0)
        tree.OnDrop(b, [a, child], 0, 0)
        self.root.update()
        self.assertEqual(self.drops, [(self.adapter.b, [self.adapter.a], 0, 0)])
        self.assertEqual(tree.parent(a), '')  # seul le modèle peut déplacer a

    def test_radio_mixed_and_callbacks(self):
        a, b = self.adapter.a.children
        a.radio = b.radio = True
        a.state = True
        a.children = [Node('descendant', state=True)]
        self.adapter.b.state = None
        def checked(event, final):
            event.domain_object.state = event.IsChecked()
            self.checked.append((event.domain_object, event.IsChecked(), final))
        tree = self.make_tree(CheckTreeCtrl, checkCommand=checked)
        ai, bi = tree.itemForObject(a), tree.itemForObject(b)
        mixed = tree.itemForObject(self.adapter.b)
        self.assertIsNone(tree.GetItemCheckState(mixed))
        self.assertEqual(self.checked, [])
        self.assertTrue(tree.item(mixed, 'image'))
        tree.CheckItem(bi, True)
        self.assertFalse(tree.IsItemChecked(ai))
        self.assertTrue(tree.IsItemChecked(bi))
        self.assertFalse(tree.IsItemChecked(tree.itemForObject(a.children[0])))
        self.assertEqual(self.checked[-1], (b, True, True))
        self.assertEqual(sum(final for _, _, final in self.checked), 1)
        tree.CheckItem(bi, False)
        self.assertFalse(tree.IsItemChecked(bi))
        before = len(self.checked)
        tree.refreshAllCheckStates()
        self.assertEqual(len(self.checked), before)

    def test_explicit_tree_column(self):
        self.columns = [Column('#0', 'Sujet', renderCallback=lambda obj: obj.title),
                        Column('detail', 'Détail', renderCallback=lambda obj: obj.title.upper())]
        tree = self.make_tree()
        iid = tree.itemForObject(self.adapter.a)
        self.assertEqual(tree.item(iid, 'text'), 'a')
        self.assertEqual(tree.set(iid, 'detail'), 'A')
        self.assertNotIn('#0', tree.tk.splitlist(tree.cget('columns')))

    def test_drop_visible_column_translation(self):
        received = []
        command = SimpleNamespace(viewer=SimpleNamespace(visibleColumns=lambda: [self.columns[1], self.columns[0]]),
                                  onCommandActivate=lambda *args: received.append(args))
        tree = self.make_tree(dragAndDropCommand=command)
        tree.showColumn('detail', True)
        a, b = tree.itemForObject(self.adapter.a), tree.itemForObject(self.adapter.b)
        tree.OnDrop(b, [a], 0, 0)  # subject is logical 0, viewer index 1
        self.root.update()
        self.assertEqual(received, [(self.adapter.b, [self.adapter.a], 0, 1)])

    def test_check_icon_and_indicator_are_distinct(self):
        tree = self.make_tree(CheckTreeCtrl)
        iid = tree.itemForObject(self.adapter.a)
        x, y, width, height = tree.bbox(iid, '#0')
        events = [SimpleNamespace(x=px, y=y + height // 2) for px in range(x, x + width)]
        icons = [e for e in events if tree._is_check_icon(e, iid)]
        indicators = [e for e in events if tree._is_indicator(e)]
        if not icons or not indicators:
            self.skipTest('Ce thème Tk ne nomme pas les éléments image/indicator')
        self.assertTrue(all(not tree._is_indicator(e) for e in icons))
        self.assertIsNone(tree._on_left_click(indicators[0]))
        self.assertEqual(tree._on_left_click(icons[0]), 'break')
        self.assertTrue(tree.IsItemChecked(iid))

    def test_autonomous_tree_no_cycle(self):
        tree = TreeCtrl(self.root)
        a = tree.insert('', 'end', text='a')
        b = tree.insert('', 'end', text='b')
        c = tree.insert(a, 'end', text='c')
        tree.OnDrop(c, [a], 0, -1)
        self.assertEqual(tree.parent(a), '')
        tree.OnDrop(b, [a], 0, -1)
        self.assertEqual(tree.parent(a), b)


if __name__ == '__main__':
    unittest.main()
