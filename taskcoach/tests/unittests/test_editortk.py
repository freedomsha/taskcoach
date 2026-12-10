# -*- coding: utf-8 -*-
"""Tests de régression de guitk/dialog/editor.py (Tkinter réel).

Depuis le répertoire taskcoach contenant taskcoachlib :
    PYTHONPATH=. xvfb-run -a python -m unittest discover -s /chemin/tests -p test_editortk.py -v
Ou depuis une session graphique, sans xvfb-run.
Les doubles métier permettent d'isoler le contrat de l'éditeur ; les modules
Tkinter, editor.py et attributesynctk.py du projet restent réels.
"""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from taskcoachlib.guitk.dialog import editor


class Item:
    def __init__(self, value='a', children=None):
        self.value = value
        self.deleted = False
        self.links = []
        self._categories = []
        self._children = children or []

    def subject(self):
        return self.value

    def subjectChangedEventType(self):
        return 'editortk.test.subject'

    def ancestors(self):
        return []

    def children(self):
        return self._children

    def prerequisites(self):
        return self.links

    def categories(self):
        return self._categories

    def isDeleted(self):
        return self.deleted


class Change:
    calls = []

    def __init__(self, container, items, newValue):
        self.items, self.value = list(items), newValue

    def canDo(self):
        return True

    def do(self):
        self.calls.append(self.value)
        for item in self.items:
            item.value = self.value


class Settings:
    """Double en mémoire du contrat de persistance utilisé par EditBook."""
    def __init__(self):
        self.sections = {}

    def has_section(self, section):
        return section in self.sections

    def add_section(self, section):
        self.sections[section] = {}

    def init(self, section, option, value):
        import ast
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            pass
        self.sections[section][option] = value

    def getlist(self, section, option):
        return self.sections[section][option]

    gettuple = gettext = getlist

    def settext(self, section, option, value):
        self.sections[section][option] = value

    setlist = settuple = settext


class ScalarPage(editor.Page):
    pageName, pageTitle = 'subject', 'Subject'

    def __init__(self, items, parent, settings):
        super().__init__(items, parent, settings)
        current = self._value('subject', '')
        self.control = ttk.Entry(self)
        self.control.insert(0, current)
        self.addEntry('Subject', self.control)
        self.sync = self._sync('subject', self.control, current, Change, '<FocusOut>')
        self._add_mixed_apply('subject', self.sync, 'Subject')


class LazyPage(editor.PageWithViewer):
    pageName, pageTitle = 'lazy', 'Lazy'

    def __init__(self, *args, **kwargs):
        self.created = 0
        self.detached = 0
        super().__init__(*args, **kwargs)

    def addEntries(self):
        pass

    def selected(self):
        editor.PageWithViewer.addEntries(self)

    def createViewer(self, taskFile, settings, settingsSection):
        self.created += 1
        viewer = ttk.Frame(self)
        def detach():
            self.detached += 1
        viewer.detach = detach
        return viewer


class Book(editor.EditBook):
    allPageNames = ['subject', 'lazy']
    domainObject = 'test'

    def create_subject_page(self):
        return ScalarPage(self.items, self._page_parent, self.settings)

    def createPage(self, name):
        if name == 'lazy':
            return LazyPage(self.items, self, self.taskFile, self.settings, 'testviewer')
        return super().createPage(name)


class Window(editor.Editor):
    EditBookClass = Book


class EditorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest('Affichage Tk indisponible : ' + str(exc))
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.settings = Settings()
        Change.calls.clear()

    def tearDown(self):
        for child in list(self.root.winfo_children()):
            child.destroy()
        self.root.update_idletasks()

    def test_settings_kept_and_focus_alias(self):
        p = ScalarPage([Item()], self.root, self.settings)
        self.assertIs(p.settings, self.settings)
        self.assertIs(p.entries()['firstEntry'], p.control)
        self.assertIs(p.entries()['subject'], p.control)

    def test_close_commits_last_field_once(self):
        item = Item()
        win = Window(self.root, [item], self.settings, None, [])
        p = win.create_interior().getPage('subject')
        p.control.delete(0, 'end')
        p.control.insert(0, 'edited')
        win.on_close_editor()
        self.assertEqual(item.value, 'edited')
        self.assertEqual(Change.calls, ['edited'])
        self.assertFalse(win.winfo_exists())

    def test_unmodified_multiple_selection_is_neutral(self):
        a, b = Item('a'), Item('b')
        p = ScalarPage([a, b], self.root, self.settings)
        self.assertTrue(p.commit())
        self.assertEqual([a.value, b.value], ['a', 'b'])
        self.assertEqual(Change.calls, [])

    def test_explicit_mixed_apply_empty_is_one_command(self):
        a, b = Item('a'), Item('b')
        p = ScalarPage([a, b], self.root, self.settings)
        p.sync.apply_to_all()
        p.sync.apply_to_all()
        self.assertEqual([a.value, b.value], ['', ''])
        self.assertEqual(Change.calls, [''])

    def test_explicit_mixed_apply_changed_value_is_one_command(self):
        a, b = Item('a'), Item('b')
        p = ScalarPage([a, b], self.root, self.settings)
        p.control.insert(0, 'same')
        p.sync.apply_to_all()
        self.assertEqual([a.value, b.value], ['same', 'same'])
        self.assertEqual(Change.calls, ['same'])

    def test_priority_validation(self):
        widget = editor._PriorityEntry(self.root, from_=-999, to=999)
        widget.set(-3)
        self.assertEqual(widget.GetValue(), -3)
        widget.set(1000)
        with self.assertRaises(ValueError):
            widget.GetValue()
        widget.set('abc')
        with self.assertRaises(ValueError):
            widget.GetValue()

    def test_lazy_viewer_created_and_detached_once(self):
        p = LazyPage([Item()], self.root, [], self.settings, 'testviewer')
        self.assertIsNone(p.viewer)
        p.selected()
        p.selected()
        self.assertEqual(p.created, 1)
        p.close()
        p.close()
        self.assertEqual(p.detached, 1)
        self.assertIsNone(p.viewer)

    def test_lazy_viewer_can_retry_after_failure(self):
        p = LazyPage([Item()], self.root, [], self.settings, 'testviewer')
        original = p.createViewer
        with patch.object(p, 'createViewer', side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):
                p.selected()
        self.assertIsNone(p.viewer)
        p.selected()
        self.assertEqual(p.created, 1)

    def test_notebook_focus_and_perspective(self):
        book = Book(self.root, [Item()], [], self.settings, False)
        book.pack(fill='both', expand=True)
        self.root.update_idletasks()
        p = book.getPage('subject')
        self.assertEqual(book.getPageIndex('subject'), book.index(p))
        book.select(book.getPage('lazy'))
        book.on_page_changed()
        self.assertEqual(book.getPage('lazy').created, 1)
        book.close_edit_book()
        self.assertEqual(self.settings.gettext(book.settings_section(), 'perspective'), 'active_page=lazy')
        book.destroy()
        new = Book(self.root, [Item()], [], self.settings, False)
        self.assertIs(new._selected_page(), new.getPage('lazy'))

    def test_first_entry_keeps_restored_tab(self):
        book = Book(self.root, [Item()], [], self.settings, False)
        book.select(book.getPage('lazy'))
        book.setFocus('firstEntry')
        self.assertIs(book._selected_page(), book.getPage('lazy'))

    def test_dependency_cycle_rejected(self):
        class Base:
            def __init__(self, *args, **kwargs):
                pass
        class Viewer(editor._LocalPrerequisiteViewerMixin, Base):
            pass
        a, b, c = Item('a'), Item('b'), Item('c')
        b.links = [c]
        c.links = [a]
        viewer = Viewer([a])
        self.assertFalse(viewer.getIsItemCheckable(a))
        self.assertFalse(viewer.getIsItemCheckable(b))
        self.assertTrue(viewer.getIsItemCheckable(Item('ok')))

    def test_path_tab_lists_relations(self):
        a, b = Item('a'), Item('b')
        a.links = [b]
        file = SimpleNamespace(tasks=lambda: [a, b], categories=lambda: [], notes=lambda: [])
        page = editor.PathPage([a], self.root, file, self.settings)
        page.selected()
        tree = page.entries()['path']
        labels = [tree.item(i, 'text') for i in tree.get_children()]
        self.assertEqual(len(labels), 3)  # Path, Categories, Prerequisites

    def test_categories_supported_for_multiple_items(self):
        self.assertTrue(editor.EditBook.page_supports_mass_editing('categories'))
        self.assertFalse(editor.EditBook.page_supports_mass_editing('notes'))

    def test_pending_delete_does_not_commit(self):
        item = Item()
        win = Window(self.root, [item], self.settings, None, [item])
        win.create_interior().getPage('subject').control.insert(0, 'pending')
        item.deleted = True
        win.on_item_removed(SimpleNamespace(values=lambda: [item]))
        win.on_close_editor()
        self.assertFalse(win.winfo_exists())
        self.assertEqual(Change.calls, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
