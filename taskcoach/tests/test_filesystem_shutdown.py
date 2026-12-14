"""Tests autonomes du cycle de vie, avec threads et fichiers réels."""
import ast
from contextlib import ExitStack
import gc
import importlib
import logging
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import Mock, patch
import weakref

BASE = Path(__file__).resolve().parents[1] / "taskcoachlib"
FS = BASE / "filesystem"
BOOT = """
import sys, types
sys.modules["taskcoachlib"] = types.ModuleType("taskcoachlib")
fs = sys.modules['taskcoachlib.filesystem'] = types.ModuleType('taskcoachlib.filesystem')
fs.__path__ = [sys.argv[1]]
from taskcoachlib.filesystem.fs_poller import FilesystemPollerNotifier
class Probe(FilesystemPollerNotifier):
    def stop(self):
        print('STOP', flush=True)
        super().stop()
p = Probe()
"""


def methods(path, name, names, **env):
    tree = ast.parse((BASE/path).read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)
    cls.bases, cls.keywords, cls.decorator_list = [], [], []
    cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    for f in cls.body:
        f.args.defaults = [ast.copy_location(ast.Constant(None), a) for a in f.args.defaults]
    exec(compile(ast.Module([cls], type_ignores=[]), path, "exec"), env)
    return env[name]


class Shutdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fs = types.ModuleType("taskcoachlib.filesystem")
        fs.__path__ = [str(FS)]
        with patch.dict(sys.modules, {"taskcoachlib": types.ModuleType("taskcoachlib"), "taskcoachlib.filesystem": fs}):
            for key in ("taskcoachlib.filesystem.base", "taskcoachlib.filesystem.fs_poller"):
                sys.modules.pop(key, None)
            cls.Poller = importlib.import_module("taskcoachlib.filesystem.fs_poller").FilesystemPollerNotifier
        cls.pub = Mock()
        cls.File = methods("persistence/taskfile.py", "TaskFile",
            {"stop", "setNotificationQueue", "onFileChanged", "_publish_disk_change", "merge"},
            ExitStack=ExitStack, pub=cls.pub, GUI_NAME="tk", log=logging.getLogger(__name__))
        cls.IO = methods("guitk/iocontrollertk.py", "IOController",
                         {"saveselection", "_createSelectionFile"})

    def test_thread_name_survives_close(self):
        p = self.Poller()
        self.addCleanup(p.stop)
        initial = p.name
        self.assertTrue(initial.startswith("TaskCoach-poller-"))
        p.setFilename("TODO.tsk")
        self.assertEqual(p.name, initial)
        p.setFilename("")
        self.assertEqual(p.name, initial)

    def test_report_in_log(self):
        import runpy
        from contextlib import redirect_stdout
        from io import StringIO
        report = runpy.run_path(str(BASE / "shutdown_linux.py"))["report"]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"audit.log"
            handler = logging.FileHandler(path, encoding="utf-8")
            handler._taskcoach_owned = True
            handler.setFormatter(logging.Formatter("[%(area)s] %(message)s"))
            root = logging.getLogger()
            root.addHandler(handler)
            try:
                with patch.dict(os.environ, {"TASKCOACH_CONSOLE": "normal"}), redirect_stdout(StringIO()) as console:
                    report("surveillance", 0)
            finally:
                root.removeHandler(handler)
                handler.close()
            self.assertEqual(console.getvalue(), "[AUDIT] surveillance 0\n")
            self.assertEqual(path.read_text(encoding="utf-8"), console.getvalue())

    def test_exit(self):
        for command, expected in [("p.stop()", "STOP\nEND"), ("", "END\nSTOP")]:
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, "-I", "-c",
                    BOOT + command + "\nprint('END')", str(FS)],
                    capture_output=True, text=True, timeout=6, check=True)
                self.assertEqual(result.stdout.strip(), expected)
                self.assertNotIn("Traceback", result.stderr)

    def test_collect(self):
        p = self.Poller()
        ref = weakref.ref(p)
        p.stop()
        p.stop()
        self.assertFalse(p.is_alive())
        del p
        gc.collect()
        self.assertIsNone(ref())

    def test_concurrent_stop(self):
        p = self.Poller()
        with patch.object(p, "join", wraps=p.join) as join:
            calls = [threading.Thread(target=p.stop) for _ in range(8)]
            for t in calls:
                t.start()
            for t in calls:
                t.join(3)
                self.assertFalse(t.is_alive())
            join.assert_called_once()
        self.assertFalse(p.is_alive())

    def test_worker_stop(self):
        done = threading.Event()
        class Worker(self.Poller):
            def _check_once(self):
                self.stop()
                done.set()
        p = Worker()
        self.addCleanup(p.stop)
        self.assertTrue(done.wait(2))
        p.stop()
        self.assertFalse(p.is_alive())

    def test_stat_exception_unlocks(self):
        p = self.Poller()
        self.addCleanup(p.stop)
        with patch.object(os.path, "exists", return_value=True), patch.object(os, "stat", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                p.setFilename("x")
        acquired = threading.Event()
        def access():
            with p.lock:
                acquired.set()
        t = threading.Thread(target=access, daemon=True)
        t.start()
        self.assertTrue(acquired.wait(1))
        t.join()

    def test_missing_and_saved(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"essai.tsk"
            p = self.Poller()
            self.addCleanup(p.stop)
            p.onFileChanged = Mock()
            p.setFilename(f)
            p._check_once()
            f.write_bytes(b"test")
            p._check_once()
            p.saved()
            p._check_once()
            p.onFileChanged.assert_called_once()

    def test_timeout_retry(self):
        gate, entered = threading.Event(), threading.Event()
        class Slow(self.Poller):
            stop_timeout = 0.02
            def _check_once(self):
                entered.set()
                gate.wait(2)
        p = Slow()
        self.assertTrue(entered.wait(1))
        try:
            with self.assertRaises(TimeoutError):
                p.stop()
        finally:
            gate.set()
            p.stop_timeout = 2
            p.stop()
        self.assertFalse(p.is_alive())

    def document(self):
        f = self.File()
        f._TaskFile__stopped = f._TaskFile__saving = f._TaskFile__loading = False
        f._TaskFile__file_epoch = 0
        f._TaskFile__monitor, f._TaskFile__efforts = Mock(), Mock()
        f.removeInstance = Mock()
        f._TaskFile__notifier = self.Poller()
        self.addCleanup(f.stop)
        f.setNotificationQueue(queue.SimpleQueue())
        self.pub.reset_mock()
        return f

    def test_taskfile_release(self):
        f = self.document()
        f.stop()
        f.stop()
        self.assertFalse(f._TaskFile__notifier.is_alive())
        for obj in (f, f._TaskFile__monitor, f._TaskFile__efforts):
            obj.removeInstance.assert_called_once()

    def test_disk_delivery(self):
        f = self.document()
        t = threading.Thread(target=f.onFileChanged)
        t.start()
        t.join(1)
        self.pub.sendMessage.assert_not_called()
        callback, args = f._TaskFile__notification_queue.get_nowait()
        callback(*args)
        self.pub.sendMessage.assert_called_once_with("taskfile.changed", taskFile=f)

    def test_discard_old_events(self):
        f = self.document()
        for change in (lambda: setattr(f, "_TaskFile__file_epoch", 1), f.stop):
            f.onFileChanged()
            callback, args = f._TaskFile__notification_queue.get_nowait()
            change()
            callback(*args)
        self.pub.sendMessage.assert_not_called()

    def test_merge_failure(self):
        class Temporary(self.File):
            stop = Mock()
            def load(self, path):
                raise OSError()
        with self.assertRaises(OSError):
            Temporary().merge("bad")
        Temporary.stop.assert_called_once()

    def test_selection(self):
        for error in (False, True):
            io = self.IO()
            selection = Mock()
            io._saveSave = Mock(return_value=True)
            if error:
                io._saveSave.side_effect = OSError()
            try:
                io.saveselection([], "sample", TaskFileClass=lambda: selection)
            except OSError:
                self.assertTrue(error)
            selection.stop.assert_called_once()

    def test_selection_creation_error(self):
        selection = Mock()
        selection.tasks.return_value.extend.side_effect = ValueError()
        with self.assertRaises(ValueError):
            self.IO()._createSelectionFile([], lambda: selection)
        selection.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
