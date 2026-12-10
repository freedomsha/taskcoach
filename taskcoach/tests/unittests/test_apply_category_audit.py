"""Vérifie les transformations de code sur des fixtures minimales, sans Tk."""
import ast
import unittest
from apply_category_audit import fix_uicommand, fix_object, fix_filter, fix_editor, fix_factory


class PatchTests(unittest.TestCase):
    def assert_transform(self, fn, source):
        modified = fn(source)
        compile(modified, '<fixture>', 'exec')
        self.assertNotEqual(source, modified)
        self.assertEqual(modified, fn(modified))
        return modified

    def test_ui_commands(self):
        code = '''class ToolbarChoiceCommandMixin:
    def setChoice(self, choice):
        if isinstance(choice, int):
            return choice
class ToggleCategoryFilter:
    pass
class CategoryViewerFilterChoice:
    pass
class ViewColumn:
    def isSettingChecked(self):
        return True
class ToggleAutoColumnResizing:
    def isSettingChecked(self):
        return True
class CategoryNew:
    def doCommand(self):
        editor(bitmap=self.bitmap,)
'''
        changed = self.assert_transform(fix_uicommand, code)
        self.assertIn('not isinstance(choice, bool)', changed)
        self.assertIn('items_are_new=True', changed)
        self.assertIn('setCategoryFilter(self.category', changed)

    def test_object_sort_keys(self):
        code = '''class Object:
    def id(self):
        return 2
    @staticmethod
    def creationDateTimeSortFunction():
        return lambda item: item.created
    @staticmethod
    def modificationDateTimeSortFunction():
        return lambda item: item.modified
'''
        changed = self.assert_transform(fix_object, code)
        ns = {}
        exec(changed, ns)
        obj = ns['Object']()
        self.assertEqual(obj.idSortFunction(treeMode=True)(obj), 2)
        self.assertTrue(callable(obj.creationDateTimeSortFunction(sortCaseSensitive=False, treeMode=True)))
        self.assertTrue(callable(obj.modificationDateTimeSortFunction(treeMode=True)))

    def test_filter_detach(self):
        self.assert_transform(fix_filter, 'class CategoryFilter:\n    def detach(self):\n        super().detach()\n        self.removeObserver(self.onCategoryChanged)\n')

    def test_editor_show(self):
        self.assert_transform(fix_editor, 'class Editor:\n    def destroy(self):\n        pass\n')

    def test_factory_alias(self):
        self.assert_transform(fix_factory, 'viewers = (categorytk.Categoryviewer,)\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
