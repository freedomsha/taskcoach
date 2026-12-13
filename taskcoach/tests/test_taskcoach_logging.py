"""Contrôle du lanceur dans un processus isolé, sans bureau ni profil réel."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

LAUNCHER = Path(__file__).resolve().parents[1] / "taskcoach.py"
BOOT = """
import logging, runpy, sys, types
sys.modules["taskcoachlib"] = types.ModuleType("taskcoachlib")
api = runpy.run_path(sys.argv[1])
configure = api["configure_logging"]
configure()
log = logging.getLogger("taskcoachlib.application.tkapplication")
task = logging.getLogger("taskcoachlib.domain.task.task")
"""


class LoggingTests(unittest.TestCase):
    def launch(self, source, **options):
        with tempfile.TemporaryDirectory() as directory:
            env = {k:v for k,v in os.environ.items() if not k.startswith("TASKCOACH_")}
            env.update(options)
            result = subprocess.run(
                [sys.executable, "-I", "-c", BOOT + source, str(LAUNCHER)],
                cwd=directory, env=env, capture_output=True, timeout=15,
                encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 0, result.stderr)
            files = sorted(Path(directory).rglob("*.log*"))
            self.files = [p.name for p in files]
            self.content = "".join(p.read_text(encoding="utf-8") for p in files)
            self.console = result.stderr
            self.stdout = result.stdout

    def test_normal(self):
        self.launch('task.debug("secret"); log.info("été"); task.warning("alerte")')
        self.assertNotIn("secret", self.content)
        self.assertIn("été", self.content)
        self.assertNotIn("été", self.console)
        self.assertIn("alerte", self.console)
        self.assertIn("alerte", self.content)

    def test_targeted(self):
        self.launch('task.debug("cible"); log.debug("autre")',
                    TASKCOACH_DEBUG="taskcoachlib.domain.task.task")
        self.assertIn("cible", self.content)
        self.assertNotIn("autre", self.content)

    def test_debug(self):
        self.launch('log.debug("diagnostic"); task.debug("bruit")',
                    TASKCOACH_LOG_LEVEL="DEBUG")
        self.assertIn("diagnostic", self.content)
        self.assertNotIn("bruit", self.content)

    def test_invalid_level(self):
        self.launch('log.info("normal")', TASKCOACH_LOG_LEVEL="XYZ")
        self.assertIn("invalide", self.console)
        self.assertIn("normal", self.content)

    def test_console_fallback(self):
        self.launch('log.error("visible")', TASKCOACH_LOG_DIR=sys.executable)
        self.assertFalse(self.files)
        self.assertIn("visible", self.console)

    def test_rotation(self):
        self.launch("""
handler = next(h for h in logging.getLogger().handlers if hasattr(h, "maxBytes"))
handler.maxBytes = 180
for i in range(80):
    log.info("rotation-%d", i)
""", TASKCOACH_LOG_DIR="essai/logs")
        self.assertEqual(len(self.files), 6)
        self.assertTrue(any(f.endswith(".log.1") for f in self.files))
        self.assertNotIn(".log.1.log", "".join(self.files))
        self.assertIn("rotation-79", self.content)

    def test_reconfigure(self):
        self.launch('configure(); log.warning("unique")')
        self.assertEqual(self.content.count("unique"), 1)
        self.assertEqual(self.console.count("unique"), 1)

    def test_report_and_areas(self):
        self.launch('logging.getLogger("taskcoachlib.persistence.taskfile").info("ouvrir")')
        self.assertIn("=== Task Coach", self.stdout)
        self.assertIn("Python  :", self.content)
        self.assertRegex(self.stdout, r"\[\d{2}:\d{2}:\d{2}\.\d{3}\] \[FILE\] ouvrir")

    def test_quiet_keeps_file_and_errors(self):
        self.launch('log.info("trace"); log.error("incident")', TASKCOACH_CONSOLE="quiet")
        self.assertFalse(self.stdout)
        self.assertIn("trace", self.content)
        self.assertIn("incident", self.console)

    def test_step_api(self):
        self.launch("""
from pathlib import Path
step = runpy.run_path(str(Path(sys.argv[1]).parent / "taskcoachlib/meta/debug.py"))["log_step"]
step("test", 42, prefix="GEOMETRY")
try:
    raise ValueError("exemple")
except ValueError:
    step("incident", prefix="LOCK", exc=True)
""")
        self.assertIn("[GEOMETRY] test 42", self.stdout)
        self.assertIn("[LOCK] [ERROR]", self.content)
        self.assertIn("ValueError: exemple", self.content)

    def test_tk_callback(self):
        self.launch("""
import tkinter
root = tkinter.Tcl()
seen = []
root.report_callback_exception = lambda *args: seen.append(args)
api["install_tk_logging"](root)
def failing():
    raise ValueError("test-rappel")
root.after(0, failing)
root.eval("update")
assert len(seen) == 1 and seen[0][0] is ValueError
""")
        self.assertIn("Traceback", self.content)
        self.assertIn("ValueError: test-rappel", self.content)


if __name__ == "__main__":
    unittest.main()
