"""Targeted regression checks without importing Task Coach or starting its application.

Usage: xvfb-run -a python test_uicommandtk_audit.py [path/to/uicommandtk.py]
Real Tk widgets are used; application services and inheritance are mocked.
This does not replace the project integration tests.
"""
import ast
import pathlib
import sys
import tkinter as tk
from tkinter import ttk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import logging

SOURCE = pathlib.Path(sys.argv.pop(1)) if len(sys.argv)>1 else pathlib.Path(__file__).with_name('uicommandtk_audite.py')
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NAMESPACE = {'tk': tk, 'ttk': ttk, '_': lambda x:x, 'log':logging.getLogger(__name__)}
for node in TREE.body:
    if isinstance(node, ast.FunctionDef) and node.name in {'_tk_parent','_text_has_selection','_text_writable','_text_can_history','_text_can_delete','_show_dialog','_present_dialog'}:
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(SOURCE),'exec'),NAMESPACE)

class Base:
    def enabled(self,event=None): return True
    def _safe_focus_get(self,main): return self.focus
    def mainWindow(self): return self.main
    def _exists(self,widget): return widget is not None and bool(widget.winfo_exists())

def command_class(name,methods):
    node=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name==name)
    extracted=ast.ClassDef(name=name,bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name in methods],decorator_list=[])
    NAMESPACE['Base']=Base
    exec(compile(ast.fix_missing_locations(ast.Module(body=[extracted],type_ignores=[])),str(SOURCE),'exec'),NAMESPACE)
    return NAMESPACE[name]

class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=tk.Tk();cls.root.withdraw()
        NAMESPACE['mixin_uicommandtk']=SimpleNamespace(TkUtilsMixin=SimpleNamespace(windowIsTextCtrl=lambda w:isinstance(w,(tk.Text,tk.Entry,ttk.Entry,tk.Spinbox,ttk.Spinbox,ttk.Combobox))))
    @classmethod
    def tearDownClass(cls): cls.root.destroy()
    def setUp(self):
        self.history=Mock(); self.history.hasHistory.return_value=True;self.history.hasFuture.return_value=True
        NAMESPACE['patterns']=SimpleNamespace(CommandHistory=lambda:self.history)
    def tearDown(self):
        for w in self.root.winfo_children():w.destroy()
    def instance(self,name,methods,focus=None):
        obj=command_class(name,methods)();obj.focus=focus;obj.main=SimpleNamespace(root=self.root);return obj
    def test_text_undo_redo_isolated_from_domain(self):
        text=tk.Text(self.root,undo=True);text.insert('1.0','abc')
        undo=self.instance('EditUndo',{'enabled','doCommand','windowIsTextCtrl'},text)
        redo=self.instance('EditRedo',{'enabled','doCommand','windowIsTextCtrl'},text)
        self.assertTrue(undo.enabled());undo.doCommand();self.assertEqual(text.get('1.0','end-1c'),'')
        self.assertTrue(redo.enabled());redo.doCommand();self.assertEqual(text.get('1.0','end-1c'),'abc')
        self.history.undo.assert_not_called();self.history.redo.assert_not_called()
    def test_entry_has_no_native_undo(self):
        entry=ttk.Entry(self.root);obj=self.instance('EditUndo',{'enabled','doCommand','windowIsTextCtrl'},entry)
        self.assertFalse(obj.enabled());obj.doCommand();self.history.undo.assert_not_called()
    def test_history_without_focus(self):
        obj=self.instance('EditUndo',{'enabled','doCommand','windowIsTextCtrl'})
        self.assertTrue(obj.enabled());obj.doCommand();self.history.undo.assert_called_once()
    def test_entry_delete_selection_and_cursor(self):
        entry=ttk.Entry(self.root);entry.insert(0,'abcdef');entry.selection_range(1,3)
        obj=self.instance('Delete',{'enabled','doCommand','windowIsTextCtrl'},entry)
        self.assertTrue(obj.enabled());obj.doCommand();self.assertEqual(entry.get(),'adef')
        entry.icursor(1);obj.doCommand();self.assertEqual(entry.get(),'aef')
    def test_readonly_entry_cannot_delete_or_cut(self):
        entry=ttk.Entry(self.root);entry.insert(0,'abc');entry.selection_range(0,2);entry.state(['readonly'])
        for name in ['Delete','EditCut']:
            obj=self.instance(name,{'enabled','doCommand','windowIsTextCtrl'},entry)
            self.assertFalse(obj.enabled());obj.doCommand();self.assertEqual(entry.get(),'abc')
    def test_bool_choice_not_an_index(self):
        obj=self.instance('ToolbarChoiceCommandMixin',{'setChoice','getChoiceData'});obj._choices=['Tree','List'];obj.choiceData=[True,False];obj._widget=ttk.Combobox(self.root,values=obj._choices)
        obj.setChoice(True);self.assertEqual(obj._widget.current(),0);obj.setChoice(False);self.assertEqual(obj._widget.current(),1)
    def test_integer_rounding_not_an_index(self):
        obj=self.instance('ToolbarChoiceCommandMixin',{'setChoice','getChoiceData'});obj._choices=['No rounding','1 min','5 min'];obj.choiceData=[0,60,300];obj._widget=ttk.Combobox(self.root,values=obj._choices)
        obj.setChoice(300);self.assertEqual(obj._widget.current(),2)
    def test_first_task_same_subject_and_empty(self):
        obj=self.instance('EffortNew',{'firstTask'});one=SimpleNamespace(subject=lambda **kw:'a');two=SimpleNamespace(subject=lambda **kw:'a')
        self.assertIs(obj.firstTask([one,two]),one);self.assertIsNone(obj.firstTask([]))
    def test_category_assignment_descendant(self):
        obj=self.instance('Delete',{'_getAssignedObjectsForCategories'})
        class Category:
            def __init__(self,children=(),assigned=()):self._children=children;self._assigned=assigned
            def children(self,recursive=True):return self._children
            def categorizables(self):return self._assigned
        child=Category(assigned=['task']);parent=Category(children=[child]);self.assertEqual(obj._getAssignedObjectsForCategories([parent]),{child:['task']})
    def test_saveas_dispatch(self):
        obj=self.instance('FileSaveAs',{'doCommand'});obj.iocontroller=Mock();obj.doCommand();obj.iocontroller.saveas.assert_called_once_with()
    def test_export_uses_result_and_real_root(self):
        obj=self.instance('FileExportCommand',{'doCommand'});obj.settings=object();viewer=object();export=Mock();dialog=Mock(return_value=SimpleNamespace(result=(viewer,{'selectionOnly':True})));obj.getExportDialogClass=lambda:dialog;obj.exportFunction=lambda:export
        obj.doCommand();dialog.assert_called_once_with(self.root,obj.settings,obj.main);export.assert_called_once_with(viewer,selectionOnly=True)
    def test_export_cancel(self):
        obj=self.instance('FileExportCommand',{'doCommand'});obj.settings=object();obj.getExportDialogClass=lambda:Mock(return_value=SimpleNamespace(result=None));obj.exportFunction=Mock();obj.doCommand();obj.exportFunction.assert_not_called()
    def test_invalid_drag_column(self):
        obj=self.instance('DragAndDropCommand',{'onCommandActivate'});obj.viewer=SimpleNamespace(visibleColumns=lambda:['subject']);obj.doCommand=Mock()
        self.assertIsNone(obj.onCommandActivate(None,[object()],None,8));obj.doCommand.assert_not_called()
    def test_hidden_dialog(self):
        w=tk.Toplevel(self.root);self.assertIs(NAMESPACE['_present_dialog'](w,False),w);self.assertEqual(w.state(),'withdrawn')

if __name__=='__main__':unittest.main(verbosity=2)
