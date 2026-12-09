"""Tests unitaires isolés : python -m unittest -v test_mixintk.

Le module est importé avec des doubles des dépendances métier. Aucun fichier
Task Coach installé n'est modifié. Les tests Tk réels sont facultatifs
(DISPLAY ou xvfb-run). Ils n'exercent pas les vrais éditeurs Task Coach.
"""
import ast
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).with_name('mixintk.py')


class Settings:
    def __init__(self):
        self.data = {}
    def get(self, section, key):
        return self.data.get((section, key), '')
    def set(self, section, key, value):
        self.data[section, key] = value
    def getboolean(self, section, key):
        return self.get(section, key) in (True, 'True', 'true', '1')
    def setboolean(self, section, key, value):
        self.set(section, key, bool(value))


class Task:
    @staticmethod
    def possibleStatuses(): return ('active', 'completed')
    suggestedPlannedStartDateTime = staticmethod(lambda: 'planned')
    suggestedDueDateTime = staticmethod(lambda: 'due')
    suggestedActualStartDateTime = staticmethod(lambda: 'actual')
    suggestedCompletionDateTime = staticmethod(lambda: 'completed')
    suggestedReminderDateTime = staticmethod(lambda: 'reminder')


class NewTaskCommand: pass
class NewNoteCommand: pass
class Category: pass
class Note: pass


class Attachment:
    def __init__(self, path): self.path = path
    def subject(self): return 'attachment subject'
class FileAttachment(Attachment): pass
class URIAttachment(Attachment): pass
class MailAttachment(Attachment):
    def read(self): return ('mail subject', 'mail content')


class FakeSorter:
    def __init__(self, presentation=(), **kwargs):
        self.keys = list(kwargs.get('sortBy', ['subject']))
        self.options = kwargs
        self.topic = 'pubsub.Sorter.sorted'
        self.hideTaskStatus = Mock()
        self.hideCompositeTasks = Mock()
        self.hasFilter = Mock(return_value=False)
        self.setSearchFilter = Mock()
        self.sortByTaskStatusFirst = Mock()
        self.sortCaseSensitive = Mock()
    def sortKeys(self): return self.keys
    def sortEventType(self): return self.topic
    def sortBy(self, key):
        self.keys = ['-' + key if self.keys and self.keys[0] == key else key]
    def sortAscending(self, ascending):
        self.keys = [('' if ascending else '-') + self.keys[0].lstrip('-')]


class FakeEffortSorter(FakeSorter):
    def __init__(self, presentation, **kwargs):
        kwargs['sortBy'] = ['-period']  # reproduit le comportement réel
        super().__init__(presentation, **kwargs)


def load_isolated():
    def module(name, **attrs):
        obj = types.ModuleType(name)
        obj.__dict__.update(attrs)
        return obj
    make_filter = lambda name: lambda items, **kwargs: (name, items, kwargs)
    command = module('taskcoachlib.command', NewTaskCommand=NewTaskCommand,
                     AddAttachmentCommand=Mock())
    domain = module('taskcoachlib.domain',
        base=types.SimpleNamespace(SearchFilter=make_filter('search')),
        task=types.SimpleNamespace(Task=Task, sorter=types.SimpleNamespace(Sorter=FakeSorter),
                                  filter=types.SimpleNamespace(ViewFilter=make_filter('task'))),
        category=types.SimpleNamespace(Category=Category,
                                      filter=types.SimpleNamespace(CategoryFilter=make_filter('category'))),
        note=types.SimpleNamespace(Note=Note),
        attachment=types.SimpleNamespace(FileAttachment=FileAttachment, URIAttachment=URIAttachment,
                                        MailAttachment=MailAttachment, AttachmentList=list,
                                        getRelativePath=os.path.relpath))
    ui = module('taskcoachlib.guitk.uicommand.uicommandtk')
    names = ('Search ResetFilter CategoryViewerFilterChoice ResetCategoryFilter '
             'ToggleCategoryFilter ViewerHideTasks ViewerHideCompositeTasks ViewerSortOrderCommand '
             'ViewerSortCaseSensitive ViewerSortByCommand ViewerSortByTaskStatusFirst').split()
    for name in names:
        setattr(ui, name, lambda *args, _name=name, **kw: types.SimpleNamespace(name=_name, args=args, **kw))
    modules = {
        'taskcoachlib': module('taskcoachlib', command=command),
        'taskcoachlib.domain': domain,
        'taskcoachlib.guitk': module('taskcoachlib.guitk'),
        'taskcoachlib.guitk.uicommand': module('taskcoachlib.guitk.uicommand', uicommandtk=ui),
        ui.__name__: ui,
        'taskcoachlib.i18n': module('taskcoachlib.i18n', _=lambda s: s),
    }
    spec = importlib.util.spec_from_file_location('_mixintk_under_test', SOURCE)
    mix = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(mix)
    return mix, modules


mix, modules = load_isolated()


class Categories(list):
    def filteredCategories(self): return list(self)
    def rootItems(self): return list(self)
    def resetAllFilteredCategories(self): self.clear()


class Viewer:
    viewerImages = ['subject_icon']
    SorterClass = FakeSorter
    def __init__(self):
        self.settings = Settings()
        self._presentation = FakeSorter()
        self._detached = False
        self.suspended = False
        self.events = []
        self.subscriptions = []
        self.imageIndex = {name: index for index, name in enumerate(self.viewerImages)}
        self.categories = Categories()
        self.taskFile = types.SimpleNamespace(categories=lambda: self.categories)
    def settingsSection(self): return 'viewer'
    def presentation(self): return self._presentation
    def isTreeViewer(self): return False
    def isRefreshSuspended(self): return self.suspended
    def createFilter(self, items): return items
    def createToolBarUICommands(self): return ['base']
    def registerPresentationObservers(self): self.events.append('register')
    def _subscribe(self, listener, topic): self.subscriptions.append((listener, topic))
    def _unsubscribe(self, listener, topic): self.subscriptions.remove((listener, topic))
    def detach(self):
        self.events.append('detach')
        self._detached = True
        self._presentation = None
    def refresh(self): self.events.append('refresh')
    def updateSelection(self, sendViewerStatusEvent=True): self.events.append(('selection', sendViewerStatusEvent))
    def sendViewerStatusEvent(self): self.events.append('status')
    def widgetCreationKeywordArguments(self): return {'other': 42}


class Tasks(mix.AttachmentDropTargetMixin, mix.SortableViewerForTasksMixin,
            mix.NoteColumnMixin, mix.AttachmentColumnMixin,
            mix.FilterableViewerForTasksMixin, mix.SearchableViewerMixin, Viewer):
    def newItemCommandClass(self): return NewTaskCommand
    def newItemDialog(self, **kw): self.dialogKw = kw; return Mock()


class Notes(mix.AttachmentDropTargetMixin, mix.SortableViewerForNotesMixin, Viewer):
    def newItemCommandClass(self): return NewNoteCommand
    def newItemDialog(self, **kw): self.dialogKw = kw; return Mock()


class Efforts(mix.SortableViewerForEffortMixin, Viewer):
    SorterClass = FakeEffortSorter


class TestSearchAndFilters(unittest.TestCase):
    def test_search_persistence(self):
        v = Tasks(); v.setSearchFilter('abc', True, True, False, True)
        self.assertEqual(v.getSearchFilter(), ('abc', True, True, False, True))
        v.presentation().setSearchFilter.assert_called_once_with('abc', matchCase=True,
            includeSubItems=True, searchDescription=False, regularExpression=True)
    def test_cooperative_filter_chain(self):
        v = Tasks(); result = v.createFilter(['task'])
        self.assertEqual((result[0], result[1][0], result[1][1][0]), ('task','category','search'))
    def test_toolbar_composition(self):
        commands = Tasks().createToolBarUICommands()
        self.assertEqual(commands[:2], ('base', 1))
        self.assertEqual([x.name for x in commands[2:]], ['Search','ResetFilter'])
    def test_has_filter_from_both_sources(self):
        v = Tasks(); self.assertIs(v.hasFilter(), False)
        v.presentation().hasFilter.return_value = True
        self.assertIs(v.hasFilter(), True)
        v.presentation().hasFilter.return_value = False
        v.categories.append('category'); self.assertIs(v.hasFilter(), True)
    def test_reset_filters(self):
        v = Tasks(); v.categories.append('category'); v.resetFilter()
        self.assertFalse(v.categories)
        self.assertEqual(v.presentation().hideTaskStatus.call_count, 2)
        v.presentation().hideCompositeTasks.assert_called_once_with(False)
    def test_tree_preserves_composite_setting(self):
        v = Tasks(); v.isTreeViewer = lambda: True; v.resetFilter()
        v.presentation().hideCompositeTasks.assert_not_called()
    def test_show_only_status(self):
        v = Tasks(); v.showOnlyTaskStatus('active')
        self.assertEqual(v.hiddenTaskStatuses(), ['completed'])
    def test_dynamic_category_menu(self):
        v = Tasks(); first = v.getFilterUICommands()
        cat = types.SimpleNamespace(subject=lambda: 'new', children=lambda: [])
        v.categories.append(cat); second = v.getFilterUICommands()
        self.assertIs(first[0], second[0]); self.assertEqual(second[2][-1].category, cat)


class TestSorting(unittest.TestCase):
    def test_literal_sort_keys(self):
        v = Tasks(); v.settings.set('viewer','sortby',"['-description', 'subject']")
        self.assertEqual(v.sortKey(), ['-description','subject'])
    def test_unsafe_and_malformed_settings(self):
        v = Tasks()
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d)/'executed'
            for raw in ('[]', 'None', "[1]", "['--x']", f"__import__('pathlib').Path({str(marker)!r}).touch()"):
                v.settings.set('viewer','sortby',raw)
                with self.assertLogs(mix.log, 'WARNING'):
                    self.assertEqual(v.sortKey(), ['subject'])
            self.assertFalse(marker.exists())
    def test_persistence(self):
        v = Tasks(); v.sortBy('description'); v.setSortOrderAscending(False)
        self.assertEqual(v.settings.get('viewer','sortby'), "['-description']")
        self.assertIs(v.isSortedBy('description'), True)
        self.assertIs(v.isSortOrderAscending(), False)
    def test_empty_keys_return_boolean(self):
        v = Tasks(); v.presentation().keys = []
        self.assertIs(v.isSortedBy('subject'), False)
        self.assertIs(v.isSortOrderAscending(), False)
    def test_observer_lifecycle(self):
        v = Tasks(); v.registerPresentationObservers(); v.registerPresentationObservers()
        self.assertEqual(len(v.subscriptions), 1)
        old = v.presentation(); v.detach(); v.detach()
        self.assertEqual(v.subscriptions, [])
        v.onSortOrderChanged(old); self.assertNotIn('refresh', v.events)
    def test_observer_replacement(self):
        v = Tasks(); v.registerPresentationObservers(); v.presentation().topic = 'new.topic'
        v.registerPresentationObservers(); self.assertEqual(v.subscriptions[0][1], 'new.topic')
        self.assertEqual(len(v.subscriptions), 1)
    def test_only_own_sorter_notifies(self):
        v = Tasks(); v.onSortOrderChanged(FakeSorter()); self.assertEqual(v.events, [])
        v.onSortOrderChanged(v.presentation()); self.assertEqual(v.events, ['refresh',('selection',False),'status'])
    def test_frozen_view_does_not_read_selection(self):
        v = Tasks(); v.suspended = True; v.onSortOrderChanged(v.presentation())
        self.assertEqual(v.events, ['refresh','status'])
    def test_effort_direction_survives_sorter_default(self):
        v = Efforts(); v.settings.set('viewer','sortby',"['period']")
        self.assertEqual(v.createSorter([]).sortKeys(), ['period'])
        v.settings.set('viewer','sortby',"['subject']")
        self.assertEqual(v.createSorter([]).sortKeys(), ['-period'])
    def test_task_sort_criteria_and_toggle(self):
        v = Tasks(); keys = [c.value for c in v.createSortByUICommands()]
        self.assertIn('ordering', keys); self.assertIn('revenue', keys)
        self.assertEqual(len(keys), len(set(keys)))
        v.sortBy('subject'); v.sortBy('subject')
        v.presentation().sortByTaskStatusFirst.assert_called_once_with(True)


class TestImages(unittest.TestCase):
    def test_registration_does_not_mutate_class(self):
        v = Tasks(); self.assertEqual(Viewer.viewerImages, ['subject_icon'])
        self.assertEqual(set(v.viewerImages), {'subject_icon','sort','note_icon','paperclip_icon'})
    def test_indices(self):
        v = Tasks(); item = types.SimpleNamespace(notes=lambda: [1], attachments=lambda: [])
        self.assertEqual(v.orderingImageIndices(item), {0:v.imageIndex['sort'],2:v.imageIndex['sort']})
        self.assertEqual(v.noteImageIndices(item), {0:v.imageIndex['note_icon']})
        self.assertEqual(v.attachmentImageIndices(item), {0:-1})
        v.imageIndex.clear(); self.assertEqual(v.noteImageIndices(item), {0:-1})


class TestDrops(unittest.TestCase):
    def test_callback_contract(self):
        v = Tasks(); kw = v.widgetCreationKeywordArguments()
        self.assertEqual(kw['other'],42)
        for name in ('onDropURL','onDropFiles','onDropMail'):
            self.assertEqual(kw[name], getattr(v,name))
    def test_existing_item_command_once(self):
        v = Tasks(); item = Task(); v._openItemEditorOnAttachmentsTab = Mock()
        with patch.object(mix.command,'AddAttachmentCommand') as c:
            self.assertIs(v.onDropURL(item, 'https://example.org'), True)
            c.return_value.do.assert_called_once_with()
            self.assertEqual(c.call_args.args, (v.presentation(),[item]))
            v._openItemEditorOnAttachmentsTab.assert_called_once()
    def test_empty_drop(self):
        v = Tasks(); self.assertIs(v.onDropFiles(None, []),False)
        self.assertIs(v.onDropURL(None,''),False)
    def test_files_and_folders(self):
        v = Tasks(); v._addAttachments = Mock(return_value=True)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)/'répertoire espace'; folder.mkdir()
            f = Path(d)/'a.txt'; f.touch(); v.settings.set('file','attachmentbase',d)
            v.onDropFiles(None, [folder,f]); attachments = v._addAttachments.call_args.args[0]
            self.assertEqual(attachments[0].path, folder.as_uri())
            self.assertIsInstance(attachments[0], URIAttachment)
            self.assertEqual(attachments[1].path, 'a.txt')
            self.assertIsInstance(attachments[1], FileAttachment)
    def test_mail_subject_and_defaults(self):
        v = Tasks(); v.settings.set('view','defaultduedatetime','preset')
        with patch.object(mix,'_showEditor',return_value=True):
            self.assertIs(v.onDropMail(None,'message.eml'), True)
            self.assertEqual(v.dialogKw['subject'],'mail subject')
            self.assertEqual(v.dialogKw['description'],'mail content')
            self.assertEqual(v.dialogKw['dueDateTime'],'due')
            v.onDropMail(None,'message.eml',subject='custom',dueDateTime='custom date')
            self.assertEqual(v.dialogKw['subject'],'custom')
            self.assertEqual(v.dialogKw['dueDateTime'],'custom date')
    def test_note_has_no_task_dates(self):
        v = Notes(); v.settings.set('view','defaultduedatetime','preset')
        with patch.object(mix,'_showEditor',return_value=True):
            v.onDropURL(None,'https://example.org')
        self.assertNotIn('dueDateTime',v.dialogKw)
    def test_mailto_is_uri(self):
        v = Tasks(); v._addAttachments = Mock(return_value=True)
        v.onDropMail(None,'mailto:test@example.org')
        self.assertIsInstance(v._addAttachments.call_args.args[0][0], URIAttachment)
    def test_existing_command_not_retried_on_editor_error(self):
        v = Tasks(); v._openItemEditorOnAttachmentsTab = Mock(side_effect=RuntimeError('test'))
        with patch.object(mix.command,'AddAttachmentCommand') as c, self.assertLogs(mix.log,'ERROR'):
            self.assertTrue(v.onDropURL(Task(),'https://example.org'))
            c.return_value.do.assert_called_once_with()


class TestStructure(unittest.TestCase):
    def test_documented_no_wx_no_eval(self):
        tree = ast.parse(SOURCE.read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef,ast.FunctionDef)):
                self.assertTrue(ast.get_docstring(node),node.name)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id,'eval')
            if isinstance(node, (ast.Import,ast.ImportFrom)):
                self.assertNotIn('wx',ast.unparse(node))


class TestTkHelpers(unittest.TestCase):
    def setUp(self):
        try: self.root = tk.Tk()
        except tk.TclError as e: self.skipTest(str(e))
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
    def test_windows_and_show(self):
        outer = tk.Toplevel(self.root); inner = tk.Toplevel(outer)
        outer.withdraw(); inner.withdraw()
        self.assertEqual(set(mix._topLevelWindows(self.root)),{outer,inner})
        self.assertTrue(mix._showEditor(outer)); self.root.update_idletasks()
        self.assertNotEqual(outer.state(),'withdrawn')
        outer.destroy(); self.assertFalse(mix._showEditor(outer))


if __name__ == '__main__':
    unittest.main(verbosity=2)
