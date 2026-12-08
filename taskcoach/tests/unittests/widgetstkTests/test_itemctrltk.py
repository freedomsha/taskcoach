"""Tests de non-régression du module commun, avec un vrai ttk.Treeview.

Exécution dans le dépôt : python -m unittest test_itemctrltk
Hors dépôt : ITEMCTRL_STUB_DEPS=1 xvfb-run -a python test_itemctrltk.py
Les doubles ne simulent ni Tk ni le Treeview ; ils isolent les trois modules
voisins quand le checkout n'est pas disponible.
"""
import importlib
import importlib.util
import os
import pathlib
import sys
import tkinter as tk
from tkinter import ttk
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

if os.environ.get('ITEMCTRL_STUB_DEPS') == '1':
    pkg = types.ModuleType('taskcoachlib'); pkg.__path__ = []
    widgets = types.ModuleType('taskcoachlib.widgetstk'); widgets.__path__ = []
    sys.modules[pkg.__name__] = pkg
    sys.modules[widgets.__name__] = widgets
    pkg.widgetstk = widgets
    for name in ('autowidthtk', 'draganddroptk', 'tooltiptk'):
        mod = types.ModuleType(widgets.__name__ + '.' + name)
        setattr(widgets, name, mod)
        sys.modules[mod.__name__] = mod

    class AutoWidth:
        def __init__(self, *args, **kwargs):
            self._resize_column_id = kwargs.get('resizeableColumn')
            self.bind('<Configure>', lambda event: None, add='+')
        def SetResizeColumn(self, column):
            self._resize_column_id = column

    class SimpleTip(tk.Toplevel):
        def __init__(self, parent):
            super().__init__(parent)
            self.withdraw()
        def SetData(self, data):
            self.data = data
        def Show(self, x, y, width, height, show=True):
            self.deiconify()
        def Hide(self):
            self.withdraw()

    widgets.autowidthtk.AutoColumnWidthMixin = AutoWidth
    widgets.tooltiptk.SimpleToolTip = SimpleTip
    widgets.draganddroptk.DropTarget = type('DropTarget', (), {})
    spec = importlib.util.spec_from_file_location('itemctrltk', pathlib.Path(__file__).with_name('itemctrltk.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
else:
    module = importlib.import_module('taskcoachlib.widgetstk.itemctrltk')

if __package__:
    from .test_itemctrltk_wgui import TaskTree
else:
    from test_itemctrltk_wgui import TaskTree

Column = module.Column


class ColumnTests(unittest.TestCase):
    def test_render_kwargs_and_none(self):
        col = Column('subject', 'Sujet', renderCallback=lambda obj, humanReadable=False: (obj, humanReadable))
        self.assertEqual(col.render('a', humanReadable=True, unused=3), "('a', True)")
        self.assertEqual(Column('empty', '', renderCallback=lambda obj: None).render(None), '')

    def test_resize_alignment_value(self):
        changes = []
        col = Column('amount', 'Montant', 'event', alignment='right', resizeCallback=lambda c, w: changes.append((c.name(), w)))
        self.assertEqual(col.alignment(), 'e')
        self.assertEqual(col.eventTypes(), ('event',))
        self.assertEqual(col.value({'amount': 10}), 10)
        self.assertEqual(col.value(SimpleNamespace(amount=10)), 10)
        col.setWidth(123); col.setWidth(123)
        self.assertEqual(changes, [('amount', 123)])
        self.assertNotEqual(col, None)

    def test_edit_contract(self):
        edits = []
        def editor_factory(parent, value, settings=None):
            return parent, value, settings

        col = Column('priority', 'Priorité', editControl=editor_factory, editCallback=lambda o, v: edits.append((o, v)), parse=int, settings={})
        obj = {'priority': 4}
        self.assertEqual(col.editControl('parent', 'iid', 1, obj), ('parent', 4, {}))
        col.onEndEdit(obj, col.parse('8'))
        self.assertEqual(edits, [(obj, 8)])

    def test_render_error_not_swallowed(self):
        def render(obj):
            raise TypeError('inside callback')
        with self.assertRaisesRegex(TypeError, 'inside callback'):
            Column('x', 'X', renderCallback=render).render(1, extra=True)


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('640x320')
        self.calls = []
        self.cols = [Column('#0', 'Arbre', renderCallback=lambda obj: obj['label']), Column('amount', 'Montant', alignment='right', renderCallback=lambda obj: obj['amount'], resizeCallback=lambda c,w: self.calls.append((c.name(), w))), Column('note', 'Note', is_shown=False, renderCallback=lambda obj: obj['note'])]
        self.tree = TaskTree(self.root, columns=self.cols, tooltipDelay=1)
        self.tree.pack(fill='both', expand=True)
        self.a = self.tree.insert('', 'end', text='A', values=('10','a'), open=True)
        self.b = self.tree.insert('', 'end', text='B', values=('2','b'))
        self.child = self.tree.insert(self.a, 'end', text='C', values=('3','c'))
        for iid, label, amount, note in [(self.a,'A',10,'a'), (self.b,'B',2,'b'), (self.child,'C',3,'c')]:
            self.tree._setObjectForItem(iid, dict(label=label, amount=amount, note=note))
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_schema_visibility_and_render(self):
        tree = self.tree
        self.assertEqual(tree.cget('columns'), ('amount', 'note'))
        self.assertEqual(tree.get_visible_columns(), ['#0','amount'])
        tree.showColumn(self.cols[2]); self.assertTrue(tree.isColumnVisible(self.cols[2]))
        self.assertEqual(tree.cget('displaycolumns'), ('amount','note'))
        tree.showColumn('amount', False)
        self.assertEqual(tree.set(self.a, 'amount'), '10')
        self.assertEqual(tree._getColumn(1).name(), 'note')
        self.assertEqual(tree._getColumnIndex('amount'), -1)
        tree.showColumn('#0', False)
        self.assertNotIn('tree', tuple(map(str, tree.cget('show'))))
        tree.showColumn('#0', True)
        self.assertIn('tree', tuple(map(str, tree.cget('show'))))
        tree._item_to_object[self.a]['label'] = 'updated'
        tree.updateItemValues(self.a)
        self.assertEqual(tree.item(self.a,'text'), 'updated')
        self.assertEqual(tree.set(self.a, 'note'), 'a')

    def test_schema_reorder_keeps_values(self):
        self.tree.setColumns([self.cols[2], self.cols[0], self.cols[1]])
        self.assertEqual(self.tree.set(self.a,'amount'), '10')
        self.assertEqual(self.tree.set(self.a,'note'), 'a')

    def test_sort_local_and_indicator_only(self):
        t = self.tree
        t.showSortColumn('amount'); t.showSortOrder(ascending=False)
        self.assertEqual(t.get_children(''), (self.a,self.b))
        self.assertIn('↓', t.heading('amount')['text'])
        t.showSortColumn(None)
        t.sort_by('amount')
        self.assertEqual(t.get_children(''), (self.b,self.a))
        t.sort_by('amount')
        self.assertEqual(t.get_children(''), (self.a,self.b))
        self.assertEqual(t.parent(self.child), self.a)
        t.showColumn('amount', False)
        self.assertEqual(t.heading('amount')['text'], 'Montant')
        t.showColumn('amount', True)
        self.assertIn('↓', t.heading('amount')['text'])

    def test_business_callback_not_local(self):
        calls = []
        self.tree.setColumns([Column('amount','Amount',sortCallback=lambda event: calls.append(event))])
        self.tree.sort_by('amount')
        self.assertEqual(calls, [None]); self.assertEqual(self.tree.get_children(''), (self.a,self.b))

    def test_mapping_and_selection(self):
        t = self.tree
        t.SelectItem(self.a); t.SelectItem(self.b)
        self.assertEqual(set(t.selection()), {self.a,self.b})
        t.delete(self.a)
        self.assertFalse(t._itemIsOk(self.child))
        self.assertNotIn(self.child,t._item_to_object)
        self.assertIsNone(t._objectBelongingTo(self.a))
        self.assertEqual(t.GetItemPyData(self.b)['label'],'B')

    def test_tooltip_and_drop(self):
        t = self.tree
        t.set_tooltip_provider(lambda obj: [(None,[obj['label']]), ('icon',['detail'])])
        x,y,w,h = t.bbox(self.b,'amount'); x += w//2; y += h//2
        event = SimpleNamespace(x=x,y=y,x_root=x+t.winfo_rootx(),y_root=y+t.winfo_rooty())
        t.on_motion_update_tooltip(event)
        t._cancel_tooltip_timer(); t._on_tooltip_timer()
        self.assertIsNotNone(t._tooltip)
        t._on_tooltip_leave(); self.assertIsNone(t._tooltip_iid)
        t._external_drop_callbacks['onDropFiles'] = lambda obj, files: self.calls.append((obj['label'],files))
        t.focus(self.a); t.onDropFiles(x,y,['file'])
        self.assertEqual(self.calls,[('B',['file'])])

    def test_mailto_drop_registers_text_target(self):
        t = self.tree
        received = []

        def on_drop_mail(item, mail):
            received.append((item['label'], mail))
            return True

        t._external_drop_callbacks['onDropMail'] = on_drop_mail
        t.drop_target_register = lambda *types: None
        t.dnd_bind = lambda *args, **kwargs: None
        with patch.object(module.draganddroptk, 'TkDnDDropTarget') as target:
            t._setup_external_drop()

        on_text = target.call_args.kwargs['on_text']
        self.assertIsNotNone(on_text)
        x, y, width, height = t.bbox(self.b, 'amount')
        event = SimpleNamespace(
            x_root=x + width // 2 + t.winfo_rootx(),
            y_root=y + height // 2 + t.winfo_rooty(),
            x=x + width // 2,
            y=y + height // 2,
        )
        self.assertTrue(on_text('mailto:test@example.com', event))
        self.assertEqual(received, [('B', 'mailto:test@example.com')])

    def test_inline_edit_commit_cancel_and_validation_error(self):
        edited = []

        def editor_factory(parent, value):
            editor = tk.Entry(parent)
            editor.insert(0, str(value))
            return editor

        column = Column(
            'amount', 'Montant',
            valueCallback=lambda obj: obj['amount'],
            editControl=editor_factory,
            editCallback=lambda obj, value: edited.append((obj, value)),
            parse=int,
        )
        self.tree.setColumns([column])
        x, y, width, height = self.tree.bbox(self.a, 'amount')
        event = SimpleNamespace(
            x=x + width // 2, y=y + height // 2,
        )

        editor = self.tree.begin_edit(event)
        self.assertIsNotNone(editor)
        editor.delete(0, tk.END)
        editor.insert(0, 'not a number')
        with self.assertLogs(module.log, level='ERROR'):
            self.assertFalse(self.tree.commit_edit())
        self.assertIs(self.tree._entry, editor)
        self.assertTrue(editor.winfo_exists())
        self.assertEqual(edited, [])

        editor.delete(0, tk.END)
        editor.insert(0, '42')
        self.assertTrue(editor.bind('<Return>'))
        self.tree._commit_edit_event()
        self.assertEqual(edited, [(self.tree.GetItemPyData(self.a), 42)])
        self.assertIsNone(self.tree.item_being_edited())

        editor = self.tree.edit_item(self.a, column)
        self.assertIsNotNone(editor)
        self.assertTrue(editor.bind('<Escape>'))
        self.tree._cancel_edit_event()
        self.assertFalse(editor.winfo_exists())
        self.assertEqual(len(edited), 1)

        class MultilineEditor(tk.Text):
            multiline = True

            def __init__(self, parent, value):
                super().__init__(parent)
                self.insert('1.0', value)

        description_column = Column(
            'description', 'Description',
            valueCallback=lambda obj: obj['label'],
            editControl=MultilineEditor,
            editCallback=lambda obj, value: edited.append((obj, value)),
        )
        self.tree.setColumns([description_column])
        editor = self.tree.edit_item(self.a, description_column)
        self.assertTrue(editor.bind('<Control-Return>'))
        self.assertFalse(editor.bind('<Return>'))
        editor.insert('end', '\nnext line')
        self.assertTrue(self.tree.commit_edit())
        self.assertEqual(edited[-1], (
            self.tree.GetItemPyData(self.a), 'A\nnext line'))

    def test_popup_dispatch(self):
        t = self.tree
        item_menu = tk.Menu(t, tearoff=0); col_menu = tk.Menu(t, tearoff=0)
        t.itemPopupMenu = item_menu; t.columnPopupMenu = col_menu
        t.show_popup_menu = lambda e,m: self.calls.append(m) or 'break'
        x,y,w,h = t.bbox(self.b,'amount'); x += w//2
        t._dispatch_popup(SimpleNamespace(x=x,y=y+h//2))
        t._dispatch_popup(SimpleNamespace(x=x,y=5))
        self.assertEqual(self.calls, [item_menu,col_menu])
        self.assertEqual(t.popupColumn(),'amount')

    def test_column_resize_persists(self):
        t = self.tree
        old = t.column('amount')['width']
        t._resize_snapshot = {'amount':old}
        t.column('amount',width=old+17)
        t.onEndColumnResize()
        self.assertEqual(self.calls,[('amount',old+17)])


class MROTests(unittest.TestCase):
    def test_explicit_mixin_initialization(self):
        class TreeHelper:
            def delete(self,*items):
                return super().delete(*items)
        class TreeLike(module.CtrlWithItemsMixin,module.CtrlWithColumnsMixin,TreeHelper,ttk.Treeview):
            pass
        class ListLike(module.CtrlWithItemsMixin,module.CtrlWithColumnsMixin,module.CtrlWithToolTipMixin,ttk.Treeview):
            pass
        root = tk.Tk()
        try:
            for cls in (TreeLike,ListLike):
                tree = cls.__new__(cls)
                ttk.Treeview.__init__(tree,root)
                marker = lambda: None
                module.CtrlWithItemsMixin.__init__(tree,root,selectCommand=marker)
                module.CtrlWithColumnsMixin.__init__(tree,root,columns=[Column('x','X')])
                module.CtrlWithToolTipMixin.__init__(tree,root)
                self.assertIs(tree.selectCommand,marker)
                self.assertEqual(tree.get_all_column_names(),['x'])
                self.assertEqual(tree.column('x')['anchor'],'w')
                tree.destroy()
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main(verbosity=2)
