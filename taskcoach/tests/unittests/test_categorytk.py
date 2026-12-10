"""Tests sans écran ni installation de Task Coach (doubles métier explicites).

Ces tests exécutent les fonctions du fichier livré, pas une copie de leur code.
Ils ne remplacent pas les tests d'intégration Tkinter sur le dépôt complet.
"""
import ast
import functools
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class Event:
    def __init__(self):
        self.changed = []


events = []


def event_source(fn):
    @functools.wraps(fn)
    def wrapped(*args, **kwargs):
        event = kwargs.get('event')
        outer = event is None
        if outer:
            event = kwargs['event'] = Event()
        result = fn(*args, **kwargs)
        if outer and event.changed:
            events.append(event)
        return result
    return wrapped


class Category:
    def __init__(self, parent=None, exclusive=False, filtered=False):
        self._parent = parent
        self._children = []
        self.exclusive = exclusive
        self.filtered = filtered
        if parent is not None:
            parent._children.append(self)

    def parent(self):
        return self._parent

    def children(self, recursive=False):
        if not recursive:
            return list(self._children)
        return [c for child in self._children for c in [child, *child.children(True)]]

    def hasExclusiveSubcategories(self):
        return self.exclusive

    def isFiltered(self):
        return self.filtered

    def setFiltered(self, value, event=None):
        if self.filtered != value:
            self.filtered = value
            if event is not None:
                event.changed.append(self)

    @staticmethod
    def appearanceChangedEventType():
        return 'appearance'

    @staticmethod
    def exclusiveSubcategoriesChangedEventType():
        return 'exclusive'

    @staticmethod
    def filterChangedEventType():
        return 'filter'


path = Path(__file__).with_name('categorytk.py')
source = ast.parse(path.read_text(encoding='utf-8'))
base = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == 'BaseCategoryViewer')
functions = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == 'setCategoryFilter']
selected = {'getIsItemCheckable', 'getIsItemChecked', 'getItemParentHasExclusiveChildren',
            'onCheck', '_checkAllCategories', 'checkAllCategories', 'uncheckAllCategories',
            '_onCategoryStateChanged', 'statusMessages'}
methods = [n for n in base.body if isinstance(n, ast.FunctionDef) and n.name in selected]
fake_viewer = ast.ClassDef(name='Viewer', bases=[], keywords=[], body=methods, decorator_list=[])
ns = {'patterns': SimpleNamespace(eventSource=event_source), 'category': SimpleNamespace(Category=Category), '_': lambda x:x}
exec(compile(ast.fix_missing_locations(ast.Module(body=functions + [fake_viewer], type_ignores=[])), str(path), 'exec'), ns)
set_filter, Viewer = ns['setCategoryFilter'], ns['Viewer']


def viewer():
    obj = Viewer()
    obj._detached = False
    obj.refreshItems = Mock()
    obj.sendViewerStatusEvent = Mock()
    obj.freeze, obj.thaw, obj.refresh = Mock(), Mock(), Mock()
    return obj


class CategoryTests(unittest.TestCase):
    def setUp(self):
        events.clear()

    def test_normal_filter(self):
        c = Category()
        self.assertTrue(set_filter(c, True))
        self.assertTrue(c.filtered)
        self.assertFalse(set_filter(c, True))
        self.assertEqual(len(events), 1)

    def test_exclusive_hidden_sibling(self):
        p = Category(exclusive=True, filtered=True)
        a, b = Category(p), Category(p, filtered=True)
        hidden = Category(b, filtered=True)
        set_filter(a, True)
        self.assertEqual([p.filtered, a.filtered, b.filtered, hidden.filtered], [False, True, False, False])
        self.assertEqual(len(events), 1)
        self.assertEqual(set(events[0].changed), {p,a,b,hidden})

    def test_radio_deactivation_clears_descendants(self):
        p = Category(exclusive=True)
        a = Category(p, filtered=True)
        child = Category(a, filtered=True)
        set_filter(a, False)
        self.assertFalse(child.filtered)
        self.assertEqual(len(events), 1)

    def test_inactive_radio_prevents_child_activation(self):
        p = Category(exclusive=True)
        a = Category(p)
        child = Category(a)
        self.assertFalse(set_filter(child, True))
        self.assertFalse(child.filtered)
        self.assertFalse(events)

    def test_parent_checkbox_resets_radio(self):
        p = Category(exclusive=True)
        a = Category(p, filtered=True)
        set_filter(p, True)
        self.assertTrue(p.filtered)
        self.assertFalse(a.filtered)

    def test_check_intermediate_does_not_change_model(self):
        v = viewer()
        c = Category()
        evt = SimpleNamespace(domain_object=c, IsChecked=lambda:True)
        v.onCheck(evt, final=False)
        self.assertFalse(c.filtered)
        v.onCheck(evt, final=True)
        self.assertTrue(c.filtered)
        self.assertEqual(len(events), 1)

    def test_check_all_respects_exclusivity_and_sort(self):
        v = viewer()
        p = Category(exclusive=True)
        a, b = Category(p), Category(p)
        v.presentation = lambda:[b,p,a]
        v.checkAllCategories()
        self.assertTrue(b.filtered)
        self.assertFalse(a.filtered)
        self.assertFalse(p.filtered)
        v.freeze.assert_called_once()
        v.thaw.assert_called_once()
        self.assertEqual(len(events), 1)

    def test_exclusivity_change_refreshes_children(self):
        v = viewer()
        p = Category(exclusive=True)
        a, b = Category(p), Category(p)
        v.taskFile = SimpleNamespace(categories=lambda:[p,a,b])
        evt = SimpleNamespace(sources=lambda:[p], types=lambda:['exclusive'])
        v._onCategoryStateChanged(evt)
        self.assertEqual(set(v.refreshItems.call_args.args), {p,a,b})

    def test_external_filter_updates_status(self):
        v = viewer()
        c = Category(filtered=True)
        v.taskFile = SimpleNamespace(categories=lambda:[c])
        v._onCategoryStateChanged(SimpleNamespace(sources=lambda:[c],types=lambda:['filter']))
        v.refreshItems.assert_called_once_with(c)
        v.sendViewerStatusEvent.assert_called_once()

    def test_uncheck_all_uses_full_collection(self):
        v = viewer()
        collection = SimpleNamespace(resetAllFilteredCategories=Mock())
        v.taskFile = SimpleNamespace(categories=lambda:collection)
        v.uncheckAllCategories()
        collection.resetAllFilteredCategories.assert_called_once()
        v.thaw.assert_called_once()

    def test_all_historical_methods_present(self):
        original_names = {'createWidget', 'createColumns', 'createCategoryPopupMenu', 'onCheck',
                          'newItemCommandClass', 'newSubItemCommandClass', 'deleteItemCommandClass',
                          'statusMessages', 'checkAllCategories', 'uncheckAllCategories', 'getIsItemChecked',
                          'getIsItemCheckable', 'getItemParentHasExclusiveChildren', 'coreObjectType'}
        names = {n.name for n in base.body if isinstance(n, ast.FunctionDef)}
        names |= {t.id for n in base.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        self.assertFalse(original_names - names)
        self.assertFalse(any(isinstance(n, ast.Attribute) and n.attr == 'bind' for n in ast.walk(base)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
