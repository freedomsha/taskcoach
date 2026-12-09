# -*- coding: utf-8 -*-
"""Tests isolés de basetk.py : vrais widgets Tk, doubles du modèle Task Coach.

Exécution dans le dossier contenant basetk.py :
    python -m unittest -v test_basetk_isole
Sans écran, sous Linux :
    xvfb-run -a python -m unittest -v test_basetk_isole
Ces tests ne remplacent pas les tests d'intégration de Task Coach.
"""
import importlib.util
import pathlib
import sys
import tkinter as tk
from tkinter import ttk
import types
import unittest
from unittest.mock import patch


class FakePub:
    def __init__(self):
        self.listeners = set()
        self.messages = []

    def subscribe(self, callback, topic):
        self.listeners.add((callback, topic))

    def unsubscribe(self, callback, topic):
        self.listeners.discard((callback, topic))

    def sendMessage(self, topic, **kwargs):
        self.messages.append((topic, kwargs))
        for callback, name in list(self.listeners):
            if name == topic:
                callback(**kwargs)


class FakePublisher:
    def __init__(self):
        self.listeners = []

    def registerObserver(self, callback, eventType, eventSource=None):
        key = (callback, eventType, eventSource)
        if not any(cb == callback and typ == eventType and src is eventSource
                   for cb, typ, src in self.listeners):
            self.listeners.append(key)

    def removeObserver(self, callback, eventType=None, eventSource=None):
        self.listeners[:] = [(cb, typ, src) for cb, typ, src in self.listeners
                             if not (cb == callback and (eventType is None or typ == eventType)
                                     and (eventSource is None or src is eventSource))]

    def notify(self, source, event):
        for callback, event_type, event_source in self.listeners[:]:
            if event_type == event.type() and (event_source is None or event_source is source):
                callback(event)


PUB = FakePub()
PUBLISHER = FakePublisher()


class Observer:
    def __init__(self):
        self._callbacks = set()

    def registerObserver(self, callback, *args, **kwargs):
        self._callbacks.add(callback)
        PUBLISHER.registerObserver(callback, *args, **kwargs)

    def removeObserver(self, callback, *args, **kwargs):
        self._callbacks.discard(callback)
        PUBLISHER.removeObserver(callback, *args, **kwargs)

    def removeInstance(self):
        for callback in self._callbacks.copy():
            self.removeObserver(callback)
        PUB.listeners = {(cb, topic) for cb, topic in PUB.listeners
                         if getattr(cb, '__self__', None) is not self}


class Event:
    def __init__(self, kind, values):
        self.kind, self._values = kind, values

    def type(self):
        return self.kind

    def values(self):
        return self._values

    def sources(self):
        return self._values


class Collection(list):
    def __init__(self, items=()):
        super().__init__(items)
        self.frozen = 0
        self.thaw_callback = None

    def addItemEventType(self):
        return 'collection.add'

    def removeItemEventType(self):
        return 'collection.remove'

    def freeze(self):
        self.frozen += 1

    def thaw(self):
        assert self.frozen > 0
        self.frozen -= 1
        if self.thaw_callback and not self.frozen:
            self.thaw_callback()

    def add(self, item):
        self.append(item)
        PUBLISHER.notify(self, Event(self.addItemEventType(), [item]))

    def delete(self, item):
        self.remove(item)
        PUBLISHER.notify(self, Event(self.removeItemEventType(), [item]))

    def rootItems(self):
        return [item for item in self if item.parent() is None]


class Decorator(Collection, Observer):
    def __init__(self, source):
        Collection.__init__(self, source)
        Observer.__init__(self)
        self.source = source
        self.released = False

    def observable(self):
        return self.source

    def removeInstance(self):
        self.released = True
        Observer.removeInstance(self)


class Column:
    def __init__(self, name, header, *events):
        self._name, self._header, self._events = name, header, events
        self._shown = True

    def name(self):
        return self._name

    def is_shown(self):
        return self._shown

    def set_shown(self, show):
        self._shown = show

    def eventTypes(self):
        return self._events

    def render(self, item):
        return item.subject()

    def imageIndices(self, item):
        return {}

    def hasImages(self):
        return False


class Settings:
    def __init__(self):
        self.values = {'columns': ['subject', 'ordering'],
                       'columnsalwaysvisible': ['subject'],
                       'title': '', 'toolbarperspective': ''}

    def get(self, section, key):
        return self.values.get(key, '')

    def getlist(self, section, key):
        value = self.values.get(key, [])
        if isinstance(value, str):
            import ast
            value = ast.literal_eval(value)
        return list(value)

    def set(self, section, key, value):
        self.values[key] = value

    def getboolean(self, section, key):
        return True


class Item:
    def __init__(self, name, parent=None):
        self.name = name
        self._parent = parent
        self._children = []
        self.open = False
        if parent is not None:
            parent._children.append(self)

    def parent(self):
        return self._parent

    def children(self):
        return self._children[:]

    def subject(self):
        return self.name

    def description(self):
        return 'description\nseconde ligne'

    def icon(self, recursive=True):
        return 'normal'

    def selectedIcon(self, recursive=True):
        return 'expanded'

    def expand(self, expanded, context=None, notify=False):
        self.open = expanded

    def isExpanded(self, context=None):
        return self.open


class ToolBar(ttk.Frame):
    def __init__(self, parent, viewer, settings, size):
        super().__init__(parent)
        self.detached = False
        # Vérifie que le contrôle est déjà disponible pour les commandes.
        assert viewer.getWidget() is not None

    def detach(self):
        self.detached = True


class Widget(ttk.Treeview):
    def __init__(self, parent, viewer):
        super().__init__(parent)
        self.viewer = viewer
        self.full = []
        self.partial = []
        self.rows = {}
        self.tooltip = None
        self.columns_shown = {}
        self.resize = None
        self.sort_column = None
        self.ascending = None

    def RefreshAllItems(self, count=0):
        self.full.append(count)
        previous = self.curselection()
        self.delete(*self.get_children())
        self.rows.clear()
        for obj in self.viewer.visibleItems():
            parent = self.rows.get(obj.parent(), '')
            self.rows[obj] = self.insert(parent, 'end', text=obj.subject(), open=obj.open)
        self.select(previous)

    def RefreshItems(self, *items):
        self.partial.append(items)

    def curselection(self):
        inverse = {iid: item for item, iid in self.rows.items()}
        return [inverse[iid] for iid in self.selection() if iid in inverse]

    def select(self, items):
        self.selection_set([self.rows[item] for item in items if item in self.rows])

    def select_all(self):
        self.select(list(self.rows))

    def clear_selection(self):
        self.selection_remove(*self.selection())

    def SetToolTipsEnabled(self, value):
        self.tooltip = value

    def showColumn(self, column, show=True):
        self.columns_shown[column.name()] = show

    def SetResizeColumn(self, name):
        self.resize = name

    def showSortColumn(self, column):
        self.sort_column = None if column is None else column.name()

    def showSortOrder(self, *, ascending):
        self.ascending = ascending

    def GetItemCount(self):
        return len(self.rows)

    def GetItemPyData(self, iid):
        return next((obj for obj, row in self.rows.items() if row == iid), None)


class SortableMixin:
    def isSortedBy(self, name):
        return name == 'subject'

    def isSortOrderAscending(self):
        return True


def load_module():
    """Charge uniquement le fichier révisé en isolant les imports Task Coach."""
    def mod(name, **attributes):
        result = types.ModuleType(name)
        result.__dict__.update(attributes)
        return result

    modules = {
        'pubsub': mod('pubsub', pub=PUB),
        'taskcoachlib.patterns': mod('patterns', Observer=Observer, Publisher=lambda: PUBLISHER),
        'taskcoachlib.command': mod('command', PasteCommand=lambda data: ('paste', data)),
        'taskcoachlib.render': mod('render'),
        'taskcoachlib.i18n': mod('i18n', _=lambda s: s),
        'taskcoachlib.guitk.uicommand.uicommandtk': mod('uicommandtk'),
        'taskcoachlib.guitk.toolbarttk': mod('toolbarttk', ToolBar=ToolBar),
        'taskcoachlib.guitk.artprovidertk': mod('artprovidertk', itemImages=['normal', 'missing', 'expanded'],
            getIcon=lambda name, size: None if name == 'missing' else tk.PhotoImage(width=1, height=1)),
        'taskcoachlib.guitk.viewer.mixintk': mod('mixintk', SortableViewerMixin=SortableMixin),
        'taskcoachlib.widgetstk.itemctrltk': mod('itemctrltk', Column=Column),
    }
    for name in list(modules):
        components = name.split('.')
        for i in range(1, len(components)):
            prefix = '.'.join(components[:i])
            if prefix not in modules:
                modules[prefix] = mod(prefix, __path__=[])
    for name, module in modules.items():
        if '.' in name:
            parent, child = name.rsplit('.', 1)
            if parent in modules:
                setattr(modules[parent], child, module)
    spec = importlib.util.spec_from_file_location('basetk_under_test', pathlib.Path(__file__).with_name('basetk.py'))
    result = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(result)
    return result


base = load_module()


class List(base.ListViewer):
    def domainObjectsToView(self):
        return self.taskFile

    def createWidget(self, parent):
        return Widget(parent, self)

    def createSorter(self, collection):
        self.sorter_calls = getattr(self, 'sorter_calls', 0) + 1
        return collection


class Tree(base.SortableViewerWithColumns, base.TreeViewer):
    def domainObjectsToView(self):
        return self.taskFile

    def createWidget(self, parent):
        self._columns = [Column('ordering', 'Ordering'), Column('subject', 'Subject', 'pubsub.shared', 'legacy.shared'),
                         Column('description', 'Description', 'pubsub.shared', 'legacy.extra')]
        return Widget(parent, self)


class BaseTests(unittest.TestCase):
    def setUp(self):
        PUB.listeners.clear()
        PUB.messages.clear()
        PUBLISHER.listeners.clear()
        self.root = tk.Tk()
        self.root.withdraw()
        self.settings = Settings()

    def tearDown(self):
        self.root.destroy()

    def viewer(self, cls=List, items=()):
        collection = Collection(items)
        return cls(self.root, collection, self.settings, settingsSection='test')

    def test_empty_collection_observed_and_refresh_identity(self):
        v = self.viewer()
        self.assertEqual(len(v.widget.full), 1)
        presentation = v.presentation()
        item = Item('first')
        presentation.add(item)
        self.assertIn(item, v.widget.rows)
        v.refresh()
        self.assertIs(v.presentation(), presentation)
        self.assertEqual(v.sorter_calls, 1)

    def test_nested_io_bulk_and_manual_freeze(self):
        item = Item('one')
        v = self.viewer(items=[item])
        count = len(v.widget.full)
        v.onEndIO(v.taskFile)  # unmatched end ignored
        v.onBeginIO(Collection())  # different file ignored
        self.assertFalse(v.isRefreshSuspended())
        v.onBeginIO(v.taskFile)
        v.onBeginBulkOperation()
        v.freeze()
        v.onAttributeChanged('x', item)
        v.refresh()
        v.taskFile.thaw_callback = lambda: v.onPresentationChanged(Event('collection.add', [item]))
        v.onEndIO(v.taskFile)
        v.onEndBulkOperation()
        self.assertEqual(len(v.widget.full), count)
        self.assertEqual(v.taskFile.frozen, 0)
        v.thaw()
        self.assertFalse(v.isRefreshSuspended())
        self.assertEqual(len(v.widget.full), count + 1)
        self.assertFalse(v.widget.partial)

    def test_bulk_partial_only_and_deduplication(self):
        item = Item('one')
        v = self.viewer(items=[item])
        v.onBeginBulkOperation()
        v.onAttributeChanged('a', item)
        v.refreshItems(item, item, Item('absent'))
        v.onEndBulkOperation()
        self.assertEqual(v.widget.partial, [(item,)])
        self.assertEqual(len(v.widget.full), 1)

    def test_selection_of_real_objects_and_reselection_on_removal(self):
        a, b, c = Item('a'), Item('b'), Item('c')
        v = self.viewer(items=[a,b,c])
        v.select([b])
        self.assertEqual(v.curselection(), [b])
        v.taskFile.delete(b)
        self.assertEqual(v.curselection(forceUpdate=True), [c])
        v.select_all()
        self.assertEqual(v.curselection(), [a,c])
        v.clear_selection()
        self.assertEqual(v.curselection(), [])

    def test_tooltip_contract_and_setting(self):
        item = Item('one')
        v = self.viewer(items=[item])
        self.assertEqual(v.getItemTooltipData(item), [(None,['description','seconde ligne'])])
        self.assertTrue(v.widget.tooltip)
        PUB.sendMessage('settings.view.descriptionpopups', value=False)
        self.assertFalse(v.widget.tooltip)

    def test_images_stay_indexed_and_referenced(self):
        v = self.viewer()
        images = v.createImageList()
        self.assertEqual(len(images), 3)
        self.assertEqual(v.imageIndex, {'normal': 0, 'missing': 1, 'expanded': 2})
        self.assertIs(v.createImageList(), images)

    def test_detach_idempotent_cancels_pending_callbacks(self):
        v = self.viewer()
        toolbar = v.toolbar
        v.onBeginIO(v.taskFile)
        v.onSelect()
        self.assertIsNotNone(v._selection_after)
        v.detach()
        v.detach()
        self.assertIsNone(v._selection_after)
        self.assertIsNone(v._balloon_after)
        self.assertTrue(toolbar.detached)
        self.assertFalse(PUB.listeners)
        self.assertFalse(PUBLISHER.listeners)
        self.assertEqual(v.taskFile.frozen, 0)
        v.destroy()

    def test_replace_presentation_keeps_shared_decorator(self):
        v = self.viewer()
        shared = Decorator(v.taskFile)
        old = Decorator(shared)
        v.setPresentation(old)
        new = Decorator(shared)
        v.setPresentation(new)
        self.assertTrue(old.released)
        self.assertFalse(shared.released)
        self.assertIs(v.presentation(), new)
        v.detach()
        self.assertTrue(new.released)
        self.assertTrue(shared.released)

    def test_paste_contract(self):
        v = self.viewer()
        name, destination = v.pasteItemCommand()
        self.assertEqual(name,'paste')
        self.assertIs(destination,v.presentation())
        self.assertIsNone(v.getSupportedPasteTypes())

    def test_title_does_not_rename_main_window(self):
        v = self.viewer()
        self.root.title('Task Coach')
        v.setTitle('My viewer')
        self.assertEqual(v.title(), 'My viewer')
        self.assertEqual(self.root.title(), 'Task Coach')

    def test_column_visibility_and_shared_events(self):
        v = self.viewer(Tree, [Item('one')])
        self.assertEqual([c.name() for c in v.visibleColumns()], ['ordering','subject'])
        self.assertEqual(v.widget.columns_shown, {'ordering':True,'subject':True,'description':False})
        self.assertEqual(v.widget.resize, 'subject')
        desc = v.columns()[2]
        v.showColumn(desc)
        v.showColumn(desc)
        self.assertEqual(len(v.visibleColumns()), 3)
        v.showColumn(desc, False)
        v.showColumn(desc, False)
        self.assertIn((v.onAttributeChanged, 'pubsub.shared'), PUB.listeners)
        self.assertFalse(any(typ=='legacy.extra' for cb,typ,src in PUBLISHER.listeners))
        v.showColumn(v.columns()[1], False)
        self.assertTrue(v.isVisibleColumnByName('subject'))
        v.detach()
        self.assertFalse(PUBLISHER.listeners)
        self.assertFalse(PUB.listeners)

    def test_tree_expansion_and_dnd_rules(self):
        root, other = Item('root'), Item('other')
        child = Item('child', root)
        sibling = Item('sibling', root)
        v = self.viewer(Tree, [root, child, sibling, other])
        self.assertIsInstance(v.children, dict)  # Tk's dictionary must remain intact.
        self.assertEqual(v.get_tree_children(root), [child,sibling])
        self.assertEqual(list(v.visibleItems()), [root,child,sibling,other])
        v.expandAll()
        self.assertTrue(root.open)
        v.collapseAll()
        self.assertFalse(root.open)
        v.setItemExpanded(root,True)
        self.assertEqual(v.widget.partial[-1], (root,))
        self.assertTrue(v.validateDrag(sibling,[child],0))
        self.assertFalse(v.validateDrag(other,[child],0))
        self.assertFalse(v.validateDrag(other,[child,root],0))
        self.assertIsNone(v.validateDrag(other,[child],-1))
        self.assertIsNone(v.validateDrag(other,[child],999))
        self.assertIsNone(v.validateDrag(other,[child],1))
        v.select([child])
        self.assertEqual(v.curselection(),[child])

    def test_sort_indicator_and_subject_image_metadata(self):
        item = Item('one')
        v = self.viewer(Tree,[item])
        self.assertEqual(v.widget.sort_column,'subject')
        self.assertTrue(v.widget.ascending)
        v.createImageList()
        self.assertEqual(v.subjectImageIndices(item), {0:0,2:2})


if __name__ == '__main__':
    unittest.main(verbosity=2)
