"""Contrôle du lanceur réel avec une boucle graphique de substitution."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "taskcoachlib/shutdown_linux.py"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux requis")
class AuditTests(unittest.TestCase):
    def launch(self, body, diagnostic=False):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base/"taskcoachlib").mkdir()
            (base/"taskcoachlib/__init__.py").touch()
            shutil.copy(MODULE, base/"taskcoachlib")
            source = (ROOT/"taskcoach.py").read_text(encoding="utf-8")
            source = source[:source.index("def start():")] + "def start():\n    " + body + "\n" + source[source.rindex('if __name__ == "__main__":'):]
            path = base/"taskcoach.py"
            path.write_text(source, encoding="utf-8")
            if diagnostic:
                (base/"tests").mkdir()
                path = base/"tests/check_shutdown_linux.py"
                shutil.copy(ROOT/"tests/check_shutdown_linux.py", path)
            env = dict(os.environ, TASKCOACH_LOG_DIR=d, TASKCOACH_CONSOLE="quiet",
                       TASKCOACH_LOG_LEVEL="INFO", TASKCOACH_DEBUG="", PYTHONPATH="")
            result = subprocess.run([sys.executable, str(path)], cwd=d, env=env,
                                    capture_output=True, timeout=12)
            log = next(base.glob("taskcoach_*.log")).read_text(encoding="utf-8")
            self.assertEqual(log.count("[AUDIT] Bilan avant atexit ="), 1, log)
            return result, log

    def test_normal(self):
        result, log = self.launch("pass")
        self.assertEqual(result.returncode, 0)
        self.assertIn("[AUDIT] Threads Python hors thread principal = 0", log)
        self.assertIn("aucune alerte ciblée", log)
        self.assertLess(log.index("Bilan avant atexit"), log.index("Fin de Task Coach"))
        self.assertNotIn(b"[AUDIT]", result.stdout)

    def test_open_document(self):
        result, log = self.launch('globals()["held"] = open("test.tsk", "w")')
        self.assertEqual(result.returncode, 0)
        self.assertIn("test.tsk", log)
        self.assertIn("Descripteurs ciblés encore ouverts = 1", log)
        self.assertIn("à examiner", log)
        self.assertNotIn("Second relevé", log)

    def test_diagnostic(self):
        result, log = self.launch('globals()["held"] = open("test.lock", "w")', True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Second relevé", log)

    def test_exception_preserved(self):
        result, log = self.launch('raise ValueError("incident simulé")')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incident simulé", log)
        self.assertNotIn("Fin de Task Coach", log)

    def test_missing_proc(self):
        finish = runpy.run_path(str(MODULE))["finish"]
        with patch.dict(finish.__globals__, {"report": lambda *args: None}):
            self.assertEqual(finish(None), 3)
            with patch.dict(finish.__globals__, {"PROC": Path("/proc/no-such-tc-dir")}):
                self.assertEqual(finish({}), 3)


if __name__ == "__main__":
    unittest.main()
