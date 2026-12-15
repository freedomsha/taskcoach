"""Tests autonomes sans serveur X. Lancer python taskcoach/tests/test_tkapplication.py."""
import ast
import bz2
from datetime import datetime, timedelta
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

BASE = next(p for d in (Path.cwd(), *Path(__file__).resolve().parents)
            for p in (d/"taskcoach/taskcoachlib", d/"taskcoachlib")
            if (p/"application/tkapplication.py").is_file())


def module(path, **items):
    m = ModuleType(path)
    m.__dict__.update(items)
    sys.modules[path] = m
    if "." in path:
        parent, name = path.rsplit(".", 1)
        setattr(sys.modules[parent], name, m)
    return m


def load(path):
    name = "taskcoachlib." + path.replace("/", ".")
    spec = importlib.util.spec_from_file_location(name, BASE/(path+".py"))
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    parent, key = name.rsplit(".", 1)
    setattr(sys.modules[parent], key, result)
    spec.loader.exec_module(result)
    return result


class Lifecycle(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules)
        modules.start()
        self.addCleanup(modules.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.root = Mock()
        self.root.winfo_children.return_value = []
        self.root.after.side_effect = lambda n, f: id(f)
        self.settings = Mock()
        self.settings.getboolean.side_effect = lambda a,b: b in {"inifileloaded","autosave"}
        self.settings.get.return_value = ""
        self.settings.pathToTemplatesDir.return_value = self.temp.name
        self.settings.pathToBackupsDir.return_value = self.temp.name
        self.pub = Mock()
        module("pubsub",pub=self.pub)
        self.meta = NS(name="Task Coach",data=NS(version="2.0.0",url="https://github.com/taskcoach/taskcoach",
                      version_url="https://github.com/taskcoach/taskcoachversion.txt",
                      message_url="https://github.com/taskcoach/taskcoachmessages.txt"))
        module("taskcoachlib",patterns=NS(Singleton=type),meta=self.meta,operating_system=Mock(isGTK=lambda: False))
        module("taskcoachlib.i18n",_=lambda msg: msg,Translator=Mock())
        module("taskcoachlib.config")
        module("taskcoachlib.config.settings",Settings=Mock(return_value=self.settings))
        module("taskcoachlib.config.arguments",get_gui=lambda:"tk")
        module("taskcoachlib.application")
        module("taskcoachlib.application.interface",ApplicationInterface=object)
        module("taskcoachlib.domain",task=NS(Task=Mock()),attachment=NS(Attachment=Mock()))
        self.date = module("taskcoachlib.domain.date",dateandtime=NS(Now=datetime.now),
                           timedelta=NS(TimeDelta=timedelta), DateTime=datetime)
        self.scheduler = load("domain/date/scheduler").Scheduler()
        self.date.Scheduler = Mock(return_value=self.scheduler)
        self.task = Mock()
        self.task.lastFilename.return_value = "projet.tsk"
        self.io = Mock()
        self.io.close.return_value = True
        self.store = module("taskcoachlib.persistence", LockedTaskFile=Mock(return_value=self.task),
                            getDefaultTemplates=lambda:[("Maison",b"data"),("Bureau","été")],todotxt=Mock())
        self.store.AutoSaver = load("persistence/autosaver").AutoSaver
        self.store.AutoBackup = load("persistence/autobackup").AutoBackup
        self.store.AutoImporterExporter = load("persistence/autoimporterexporter").AutoImporterExporter
        self.window = Mock()
        # Exécute la méthode de fermeture du vrai contrôleur, sans construire de widgets.
        tree = ast.parse((BASE/"guitk/mainwindowtk.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="MainWindow")
        cls.bases = []
        cls.body = [n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="onClose"]
        env = dict(log=Mock())
        exec(compile(ast.Module([cls],type_ignores=[]),"mainwindowtk","exec"),env)
        def create(root, controller, task, settings, quit_application):
            w = self.window
            w.parent, w.settings, w._quit_application = root, settings, quit_application
            w._closing = w._MainWindow__shutdown = False
            w.closeEditors.return_value = True
            w.onClose = env["MainWindow"].onClose.__get__(w)
            return w
        self.gui = module("taskcoachlib.guitk",init=Mock(),SplashScreen=Mock(),
                          mainwindowtk=NS(MainWindow=Mock(side_effect=create)),
                          idlecontrollertk=NS(IdleController=Mock()),
                          iocontrollertk=NS(IOController=Mock(return_value=self.io)))
        self.code = load("application/tkapplication")
        self.code.RootWindow = Mock(return_value=self.root)
        self.notifications = load("application/tknotifications")

    def app(self, **kw):
        app = self.code.TkinterApplication(**kw)
        self.addCleanup(app._shutdown)
        return app

    def test_once(self):
        app = self.app()
        app.init()
        self.gui.init.assert_called_once()
        self.gui.idlecontrollertk.IdleController.assert_called_once()
        self.io.openAfterStart.assert_called_once_with(None)
        self.settings.acquire_ini_lock.assert_called_once()

    def test_without_files(self):
        self.app(loadSettings=False,loadTaskFile=False)
        self.settings.acquire_ini_lock.assert_not_called()
        self.io.openAfterStart.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_templates(self):
        self.app()
        self.assertEqual((self.folder/"Bureau.tsktmpl").read_text(encoding="utf8"),"été")
        self.assertEqual((self.folder/"Maison.tsktmpl").read_bytes(),b"data")

    def test_existing_template(self):
        (self.folder/"Maison.tsktmpl").write_bytes(b"custom")
        self.app()
        self.assertEqual((self.folder/"Maison.tsktmpl").read_bytes(),b"custom")
        self.assertFalse((self.folder/"Bureau.tsktmpl").exists())

    def test_failed_init(self):
        self.gui.mainwindowtk.MainWindow.side_effect = ValueError
        with self.assertRaises(ValueError):
            self.app()
        self.settings.release_ini_lock.assert_called_once()
        self.task.stop.assert_called_once()
        self.root.destroy.assert_called_once()

    def test_quit(self):
        app = self.app()
        self.assertTrue(app.quitApplication())
        self.assertTrue(app.quitApplication())
        self.root.destroy.assert_called_once()
        self.io.close.assert_called_once_with(force=False)
        self.settings.set.assert_called_with("file","lastfile","projet.tsk")
        self.window.saveSettings.assert_called_once()
        self.settings.save.assert_called_once()
        self.settings.release_ini_lock.assert_called_once()
        self.gui.idlecontrollertk.IdleController.return_value.stop.assert_called_once()
        self.task.stop.assert_called_once()
        self.assertEqual(self.pub.unsubscribe.call_count,5)

    def test_no_file_keeps_previous_path(self):
        app = self.app(loadTaskFile=False)
        self.task.lastFilename.return_value = ""
        self.assertTrue(app.quitApplication())
        self.assertNotIn(unittest.mock.call("file", "lastfile", ""), self.settings.set.call_args_list)

    def test_layout_failure_still_saves_preferences(self):
        app = self.app()
        self.window.saveSettings.side_effect = RuntimeError("layout")
        with patch.object(self.code.messagebox, "showerror") as warning, self.assertLogs(level="ERROR"):
            self.assertTrue(app.quitApplication())
        warning.assert_called_once()
        self.settings.save.assert_called_once()
        self.root.destroy.assert_called_once()

    def test_destroy_stops_once(self):
        app = self.app()
        app._destroyed(NS(widget=object()))
        self.assertTrue(app.initialized)
        app._destroyed(NS(widget=self.root))
        app._destroyed(NS(widget=self.root))
        self.assertFalse(app.initialized)
        self.task.stop.assert_called_once()
        self.settings.release_ini_lock.assert_called_once()

    def test_cancel(self):
        app = self.app()
        self.io.close.return_value = False
        self.assertFalse(app.on_end_session())
        self.settings.save.assert_not_called()
        self.root.destroy.assert_not_called()
        self.task.stop.assert_not_called()
        self.io.close.return_value = True
        self.assertTrue(app.quitApplication(force=True))
        self.io.close.assert_called_with(force=True)

    def test_invalid_editor(self):
        app = self.app()
        self.window.closeEditors.return_value = False
        self.assertFalse(app.quitApplication())
        self.io.close.assert_not_called()

    def test_reentrant_close(self):
        app = self.app()
        self.io.close.side_effect = lambda force: app.on_end_session()
        self.assertFalse(app.quitApplication())
        self.io.close.assert_called_once()

    def test_close_error(self):
        app = self.app()
        self.io.close.side_effect = OSError()
        self.assertFalse(app.quitApplication())
        self.assertFalse(app._closed)
        self.root.destroy.assert_not_called()

    def test_cleanup_error(self):
        app = self.app()
        self.task.stop.side_effect = RuntimeError()
        with self.assertLogs(self.code.log, level="ERROR"):
            self.assertTrue(app.quitApplication())
        self.settings.release_ini_lock.assert_called_once()

    def test_reopen(self):
        self.app().on_reopen_app()
        self.window.restore.assert_called_once()

    def test_splash(self):
        self.settings.getboolean.side_effect = lambda a,b: b in ("inifileloaded","splash")
        self.app().quitApplication()
        self.gui.SplashScreen.return_value.close_splash.assert_called_once()

    def test_language(self):
        choose = self.code.TkinterApplication.determine_language
        self.assertEqual(choose(NS(language="fr"),self.settings),"fr")
        self.assertEqual(choose(None,self.settings,NS(getlocale=lambda:("C",None))),"en_US")

    def test_signal(self):
        app = self.app()
        app._signal(15,None)
        self.io.close.assert_not_called()
        app._poll()
        self.io.close.assert_called_once()

    def test_start(self):
        app = self.app()
        self.root.mainloop.side_effect = app.quitApplication
        app.start()
        app.start()
        self.root.mainloop.assert_called_once()
        self.assertFalse(app._pending)

    def test_autosave_cancel(self):
        app = self.app()
        self.root.after_idle.return_value="a"
        app._autosaver.onTaskFileDirty(self.task)
        self.io.close.return_value=False
        app.quitApplication()
        self.root.after_cancel.assert_called_with("a")
        self.assertEqual(self.root.after_idle.call_count, 2)
        app._autosaver.on_idle()
        self.task.save.assert_called_once()

    def test_autosave_discard(self):
        app = self.app()
        app._autosaver.onTaskFileDirty(self.task)
        app.quitApplication()
        app._autosaver.on_idle()
        self.task.save.assert_not_called()

    def test_backup(self):
        app = self.app()
        path = self.folder/"work.tsk"
        path.write_bytes(b"before")
        self.task.filename.return_value = str(path)
        app._backup.onTaskFileAboutToSave(self.task)
        bak = next(self.folder.glob("*/*.bak"))
        self.assertEqual(bz2.decompress(bak.read_bytes()),b"before")

    def test_unrelated_backup(self):
        app = self.app()
        self.task.filename.return_value = str(self.folder/"work.tsk")
        other = self.folder/"home.20260101-120000.tsk.bak"
        other.write_bytes(b"other")
        app._backup.onTaskFileRead(self.task)
        self.assertTrue(other.exists())

    def test_scheduler_tcl(self):
        root = tk.Tcl()
        self.scheduler.use_tk(root)
        class Target:
            calls = 0
            def tick(self):
                self.calls += 1
                self_ref.scheduler.unschedule(self.tick)
        self_ref = self
        t = Target()
        self.scheduler.schedule_interval(t.tick, seconds=0.01)
        root.eval("after 90 {set done 1}; vwait done")
        self.assertEqual(t.calls,1)
        self.assertEqual(self.scheduler.get_jobs(),[])
        self.scheduler.shutdown()

    def test_scheduler_cancel(self):
        root = tk.Tcl()
        self.scheduler.use_tk(root)
        self.scheduler.schedule_interval(self.fail,seconds=10)
        self.scheduler.shutdown()
        self.assertFalse(root.tk.call("after","info"))

    def test_version(self):
        with patch.object(self.notifications,"urlopen",return_value=io.BytesIO(b'{"tag_name":"v3.2.1"}')):
            self.assertEqual(self.notifications.read("version"),"3.2.1")

    def test_messages(self):
        self.meta.data.message_url = "https://example.invalid/messages.txt"
        with patch.object(self.notifications,"urlopen",return_value=io.BytesIO(b"# ignored\nHello|https://example.org")):
            self.assertEqual(self.notifications.read("messages"),("Hello","https://example.org"))

    def test_stream(self):
        self.code.Settings.pathToDocumentsDir.return_value = self.temp.name
        stream = self.code.RedirectedOutput()
        stream.write("détail")
        stream.flush()
        self.assertIn("détail",(self.folder/"taskcoachlog.txt").read_text(encoding="utf8"))
        stream.close()


    def test_external_quit(self):
        app = self.app()
        self.io.close.side_effect = [False, True]
        self.root.mainloop.side_effect = [None, None]
        app.start()
        self.assertEqual(self.root.mainloop.call_count, 2)
        self.root.destroy.assert_called_once()

    def test_todo_filename(self):
        self.task.filename.return_value = "projet.txt"
        self.assertEqual(self.store.AutoImporterExporter.todoTxtFilename(self.task),"projet.txt.txt")
        self.task.filename.return_value = "projet.tsk"
        self.assertEqual(self.store.AutoImporterExporter.todoTxtFilename(self.task),"projet.txt")

    def test_close_cancels_pending_open(self):
        app = self.app()
        app.quitApplication()
        self.io.cancel_pending_open.assert_called_once()

    def test_queued_result(self):
        app = self.app()
        self.root.grab_current.return_value = None
        class Immediate:
            def __init__(self, target, **kw):
                self.start = target
        with patch.object(self.code.threading,"Thread",Immediate), patch.object(
                self.notifications,"read",return_value="3.1.0"), patch.object(self.notifications,"show") as show:
            app.check_version()
            app.check_version(True)
            show.assert_not_called()
            app._poll()
            show.assert_called_once_with(self.root,self.settings,"version","3.1.0",True)

    def test_no_message_source(self):
        with patch.object(self.notifications,"urlopen") as request:
            self.assertIsNone(self.notifications.read("messages"))
            request.assert_not_called()

    def test_reject_bad_version(self):
        with patch.object(self.notifications,"urlopen",return_value=io.BytesIO(b'{"tag_name":"nightly"}')):
            with self.assertRaises(ValueError):
                self.notifications.read("version")

    def test_splash_close_twice(self):
        tree = ast.parse((BASE/"guitk/splashtk.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="SplashScreen")
        env = {}
        exec(compile(ast.Module([cls],type_ignores=[]),"splashtk","exec"),env)
        splash = object.__new__(env["SplashScreen"])
        win = splash.splash = Mock()
        splash.root, splash._timer = self.root, "timer"
        self.root.state.return_value = "iconic"
        splash.close_splash()
        splash.close_splash()
        win.destroy.assert_called_once()
        self.root.deiconify.assert_not_called()

    def test_tcl_pending_open(self):
        tree = ast.parse((BASE/"guitk/iocontrollertk.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="IOController")
        cls.bases = []
        cls.body = [n for n in cls.body if isinstance(n,ast.FunctionDef)
                    and n.name in ("cancel_pending_open","_open_later")]
        env = {}
        exec(compile(ast.Module([cls],type_ignores=[]),"iocontrollertk","exec"),env)
        controller = env["IOController"]()
        controller._open_job = None
        root = controller._IOController__parent_window = tk.Tcl()
        controller.open = Mock()
        controller._open_later("a.tsk")
        controller._open_later("b.tsk")
        root.eval("after 50 {set done 1}; vwait done")
        controller.open.assert_called_once_with("b.tsk")
        controller._open_later("c.tsk")
        controller.cancel_pending_open()
        self.assertFalse(root.tk.call("after","info"))


if __name__ == "__main__":
    unittest.main()
