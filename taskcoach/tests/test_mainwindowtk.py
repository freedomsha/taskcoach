"""Tests isolés des contrôleurs Tk. Exécuter depuis le dépôt ou taskcoach/."""
import ast
import logging
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import Mock, call, patch
import tkinter as tk
from tkinter import ttk, messagebox

ROOT = next(p for d in (Path.cwd(), *Path(__file__).resolve().parents)
            for p in (d/"taskcoach/taskcoachlib/guitk", d/"taskcoachlib/guitk", d)
            if (p/"mainwindowtk.py").exists() and (p/"windowdimensionstrackertk.py").exists())


def load(filename, **deps):
    """Charge les classes complètes avec les dépendances graphiques simulées."""
    path = ROOT / filename
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    deps.update(tk=tk, ttk=ttk, messagebox=messagebox, log=logging.getLogger(filename))
    exec(compile(tree, str(path), "exec"), deps)
    return NS(**deps)


class Frame:
    def __init__(self, master, **options):
        self.root = master
        self.manager = Mock()
        self.manager.SavePerspective.return_value = "layout2|name=taskviewer|"
        self._toolbar_side = "top"
        self.toolbar = None
        self._main_layout = Mock()


class Editor:
    def __init__(self, valid):
        self.valid = valid
        self.alive = True
        self.lift = Mock()

    def winfo_children(self):
        return []

    def winfo_exists(self):
        return self.alive

    def on_close_editor(self):
        self.alive = not self.valid


class WindowTests(TestCase):
    def setUp(self):
        tracker = load("windowdimensionstrackertk.py")
        self.mod = load("mainwindowtk.py", Settings=object, Editor=Editor, pub=Mock(),
                        framettk=NS(AuiManagedFrameWithDynamicCenterPane=Frame),
                        meta=NS(name="Task Coach", version="1"), toolbarttk=Mock(),
                        factorytk=Mock(), windowdimensionstrackertk=tracker,
                        artprovidertk=Mock(), _=lambda s: s)
        r = self.root = Mock()
        r.winfo_children.return_value = []
        r.state.return_value = "normal"
        r.tk.getboolean.return_value = False
        r.winfo_width.return_value = 800
        r.winfo_height.return_value = 600
        st = self.settings = Mock()
        st.get.side_effect = lambda section, key: dict(toolbarposition="top", perspective="layout2|name=a|", starticonized="Never")[key]
        st.getvalue.side_effect = lambda section, key: dict(position=(10,20), size=(800,600), maximized=False, toolbar=None)[key]
        st.getboolean.return_value = False
        task = self.task = Mock()
        task.filename.return_value = "a.tsk"
        task.isDirty.return_value = True
        self.quit = Mock(return_value=True)
        def components(win):
            win.status_bar = Mock()
            win.viewer_container = []
        with patch.object(self.mod.MainWindow, "_create_window_components", components):
            self.w = self.mod.MainWindow(r, Mock(), task, st, quit_application=self.quit)
        self.manager = self.w.manager

    def test_title(self):
        self.root.title.assert_called_with("Task Coach - a.tsk *")
        self.w._MainWindow__onDirtyChanged(Mock())
        self.root.title.assert_called_once()
        self.task.isDirty.return_value = False
        self.w._MainWindow__onDirtyChanged(self.task)
        self.root.title.assert_called_with("Task Coach - a.tsk")

    def test_single_restore(self):
        self.manager.LoadPerspective.assert_called_once_with("layout2|name=a|", update=False, restorecaption=True)
        self.manager.Update.assert_called_once()

    def test_restore_failure(self):
        self.manager.LoadPerspective.side_effect = [ValueError(), True]
        with self.assertLogs("mainwindowtk.py"):
            self.w._MainWindow__restore_perspective()
        self.manager.LoadPerspective.assert_called_with("layout2|name=taskviewer|", restorecaption=True)

    def test_reset(self):
        self.manager.LoadPerspective.return_value = True
        self.assertTrue(self.w.resetWindowLayout())
        self.settings.set.assert_called_with("view", "perspective", "layout2|name=taskviewer|")

    def test_empty_layout(self):
        self.manager.SavePerspective.return_value = "layout2|"
        with self.assertLogs("mainwindowtk.py"):
            self.w._MainWindow__save_perspective()
        self.settings.set.assert_not_called()

    def test_counts(self):
        class TaskViewer: pass
        class NoteViewer: pass
        self.mod.factorytk.supportedViewerClasses.return_value = TaskViewer, NoteViewer
        self.w.viewer_container = [TaskViewer(), TaskViewer()]
        self.w._MainWindow__save_viewer_counts()
        self.assertEqual(self.settings.set.call_args_list, [call("view","taskviewercount","2"),call("view","noteviewercount","0")])
        self.assertEqual(self.w.viewerCount(), 2)

    def test_bindings(self):
        for event in ("<Configure>", "<Unmap>"):
            calls = [c for c in self.root.bind.call_args_list if c.args[0] == event]
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(c.kwargs["add"] == "+" for c in calls))

    def test_dimensions(self):
        tracker = self.w._MainWindow__dimensions_tracker
        tracker.on_change_dimensions(NS(widget=Mock()))
        self.settings.setvalue.assert_not_called()
        tracker.on_change_dimensions(NS(widget=self.root))
        self.settings.setvalue.assert_any_call("window","size",(800,600))

    def test_maximized(self):
        self.root.tk.getboolean.return_value = True
        self.w._MainWindow__dimensions_tracker.on_change_dimensions(NS(widget=self.root))
        self.assertNotIn(call("window","size",(800,600)),self.settings.setvalue.call_args_list)

    def test_hide_and_quit(self):
        self.settings.getboolean.return_value = True
        self.assertFalse(self.w.onClose())
        self.root.iconify.assert_called_once()
        self.quit.assert_not_called()
        self.assertTrue(self.w.onClose(explicit_quit=True))
        self.quit.assert_called_once_with(force=False)
        self.root.destroy.assert_called_once()

    def test_cancel(self):
        self.quit.return_value = False
        self.assertFalse(self.w.onClose())
        self.root.destroy.assert_not_called()
        self.assertFalse(self.w._closing)

    def test_nested_editor(self):
        child = Mock()
        self.root.winfo_children.return_value = [child]
        editor = Editor(False)
        child.winfo_children.return_value = [editor]
        self.assertFalse(self.w.onClose())
        self.quit.assert_not_called()
        editor.valid = True
        self.assertTrue(self.w.onClose())
        self.assertFalse(editor.alive)

    def test_reentry(self):
        self.quit.side_effect = lambda force: self.w.onClose()
        self.assertFalse(self.w.onClose())
        self.quit.assert_called_once()

    def test_unsubscribe(self):
        self.w._on_destroy(NS(widget=Mock()))
        self.mod.pub.unsubscribe.assert_not_called()
        self.w._on_destroy(NS(widget=self.root))
        self.assertEqual(self.mod.pub.unsubscribe.call_count, 6)

    def test_toolbar(self):
        self.w.showToolBar(22)
        bar = self.w.toolbar
        self.assertEqual(bar.grid.call_args.kwargs["row"],0)
        self.w.setToolbarPosition("bottom")
        self.assertEqual(bar.grid.call_args.kwargs["row"],2)
        self.w.showToolBar(None)
        bar.destroy.assert_called_once()

    def test_restore_linux(self):
        self.settings.getboolean.return_value = True
        self.root.state.side_effect = tk.TclError()
        self.w.restore()
        self.root.attributes.assert_called_with("-zoomed",True)

    def test_sync(self):
        self.task.guid.return_value = "abc"
        self.assertEqual(self.w.getIPhoneSyncType("abc"),0)
        gauge = {}
        self.mod.IPhoneSyncFrame.SetProgress(NS(gauge=gauge), 1, 0)
        self.assertEqual(gauge["value"],0)

    def test_file_close_veto(self):
        tree = ast.parse((ROOT/"uicommand/uicommandtk.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="FileClose")
        fn = next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="doCommand")
        scope = {}
        exec(compile(ast.Module([fn],type_ignores=[]),"FileClose","exec"),scope)
        command = NS(mainWindow=lambda: self.w, iocontroller=Mock())
        self.root.winfo_children.return_value = [Editor(False)]
        self.assertFalse(scope["doCommand"](command))
        command.iocontroller.close.assert_not_called()

    def test_quit_command(self):
        import inspect
        tree = ast.parse((ROOT/"uicommand/uicommandtk.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_close_application")
        scope = dict(inspect=inspect)
        exec(compile(ast.Module([fn],type_ignores=[]),"FileQuit","exec"),scope)
        self.settings.getboolean.return_value = True
        self.assertTrue(scope["_close_application"](self.w))
        self.root.iconify.assert_not_called()
        self.quit.assert_called_once_with(force=False)

    def test_hide_does_not_stop_controllers(self):
        self.settings.getboolean.return_value = True
        self.w._idleController = Mock()
        self.w.reminderController = Mock()

        self.assertFalse(self.w.onClose())

        self.w._idleController.stop.assert_not_called()
        self.w.reminderController.shutdown.assert_not_called()
        self.root.iconify.assert_called_once()

    def test_direct_close_cleans_resources(self):
        self.w._quit_application = None
        self.w.iocontroller.close.return_value = True
        self.w._idleController = Mock()
        self.w.reminderController = Mock()
        self.w.manager.UnInit = Mock()

        self.assertTrue(self.w.onClose(explicit_quit=True))

        self.w._idleController.stop.assert_called_once()
        self.w.reminderController.shutdown.assert_called_once()
        self.w.manager.UnInit.assert_called_once()
        self.root.destroy.assert_called_once()

    def test_cleanup_is_idempotent(self):
        self.w._idleController = Mock()
        self.w.reminderController = Mock()
        self.w.manager.UnInit = Mock()

        self.w._cleanup_window_resources()
        self.w._cleanup_window_resources()

        self.w._idleController.stop.assert_called_once()
        self.w.reminderController.shutdown.assert_called_once()
        self.w.manager.UnInit.assert_called_once()

    def test_iconify_only_hides_real_iconification(self):
        self.settings.getboolean.return_value = True
        self.root.state.return_value = "normal"

        self.w.onIconify()

        self.root.withdraw.assert_not_called()

    def test_hide_when_iconified(self):
        self.settings.getboolean.return_value = True
        self.root.state.return_value = "iconic"

        self.w.onIconify()

        self.root.withdraw.assert_called_once()
        self.assertTrue(self.w._is_hidden_when_iconified)


if __name__ == "__main__":
    main()
