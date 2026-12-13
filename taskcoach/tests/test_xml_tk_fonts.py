"""Depuis taskcoach/ lancer python -m unittest discover -s tests -p test_xml_tk_fonts.py -v.
Définir TC_REAL_TK=1 pour tester avec une fenêtre Tk réelle.
"""
import os
from pathlib import Path
import tempfile
import tkinter as tk
import tkinter.font as tkfont
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from taskcoachlib import config, persistence
from taskcoachlib.domain import task
from taskcoachlib.guitk.iocontrollertk import IOController
from taskcoachlib.guitk.viewer.containertk import ViewerContainer
from taskcoachlib.persistence.xml.fontcodec import encode_font


class TkXML(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        task.Task.settings = config.Settings(load=False)

    def setUp(self):
        if os.getenv("TC_REAL_TK") == "1":
            self.root = tk.Tk()
            self.root.withdraw()
            self.addCleanup(self.root.destroy)
        else:
            self.root = tk.Tcl()
            self.root.eval("""
                proc font {op name args} {
                    global fonts
                    switch $op {
                        create {
                            set fonts($name) [dict merge {-weight normal -slant roman -underline 0 -overstrike 0} $args]
                            return $name
                        }
                        config - configure {
                            if {[llength $args] == 1} {return [dict get $fonts($name) [lindex $args 0]]}
                            set fonts($name) [dict merge $fonts($name) $args]
                        }
                        delete {unset fonts($name)}
                        default {error $op}
                    }
                }
            """)
            self.enterContext(patch.object(tk, "_get_default_root", return_value=self.root))
        self.enterContext(patch.object(persistence.taskfile,"TaskCoachFilesystemPollerNotifier"))
        self.doc = persistence.LockedTaskFile(poll=True)
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Test été.tsk"

    def test_autosave(self):
        self.path.write_text('<?taskcoach tskversion="38"?><tasks><task subject="A" font="DejaVu Sans Bold 11"/></tasks>')
        self.doc.load(str(self.path))
        obj, = self.doc.tasks()
        self.assertEqual("DejaVu Sans", obj.font().cget("family"))
        self.assertEqual("bold", obj.font().cget("weight"))
        auto = persistence.AutoSaver(Mock(), self.root)
        obj.setSubject("Révisé")
        self.root.eval("update idletasks")
        self.assertFalse(self.doc.needSave())
        node = ET.parse(self.path).find("task")
        self.assertEqual("Révisé", node.get("subject"))
        self.assertEqual("DejaVu Sans Bold 11", node.get("font"))
        self.assertIsNotNone(auto)

    def test_styles(self):
        font = tkfont.Font(family="DejaVu Sans", size=13, weight="bold", slant="italic",
                           underline=1, overstrike=1)
        self.doc.tasks().append(task.Task(subject="B", font=font))
        self.doc.saveas(str(self.path))
        self.doc.load(str(self.path))
        obj, = self.doc.tasks()
        for key in ("size","weight","slant","family","underline","overstrike"):
            self.assertEqual(font.cget(key), obj.font().cget(key))
        obj.font().configure(size=17)
        self.doc.save()
        self.assertIn("17", ET.parse(self.path).find("task").get("font"))

    def test_wx(self):
        font = Mock()
        font.GetNativeFontInfoDesc.return_value = "native wx"
        self.assertEqual({"font":"native wx"},encode_font(font))

    def test_size(self):
        container = Mock()
        container.activeViewer.return_value = None
        self.assertEqual(ViewerContainer.size(container), 0)
        container.activeViewer.return_value = Mock()
        container.activeViewer.return_value.size.return_value = 5
        self.assertEqual(ViewerContainer.size(container), 5)

    def test_force(self):
        controller = IOController.__new__(IOController)
        self.doc.tasks().append(task.Task(subject="A"))
        self.doc.saveas(str(self.path))
        self.doc.tasks().rootItems()[0].setSubject("B")
        controller._IOController__taskFile = self.doc
        controller._IOController__closeUnconditionally = Mock()
        controller._saveSave = Mock(return_value=False)
        self.assertFalse(controller.close(force=True))
        controller._IOController__closeUnconditionally.assert_not_called()

    def test_command(self):
        from taskcoachlib.command.base import BaseCommand
        with self.assertNoLogs("taskcoachlib.command.base", level="ERROR"):
            BaseCommand().do_command()

    def test_icon(self):
        obj = task.Task(subject="Icône")
        with self.assertNoLogs("taskcoachlib.domain.task.task", level="ERROR"):
            self.assertEqual(obj.icon(recursive=True), obj.icon(recursive=True))
