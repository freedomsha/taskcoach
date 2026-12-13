"""Rafales Configure avec minuteries Tcl réelles et fenêtre simulée."""
from pathlib import Path
import runpy
import sys
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1]/"taskcoachlib/guitk/windowdimensionstrackertk.py"
with patch.dict(sys.modules, taskcoachlib=SimpleNamespace(operating_system=Mock())):
    Tracker = runpy.run_path(str(SOURCE))["WindowDimensionsTracker"]


class Dimensions(unittest.TestCase):
    def setUp(self):
        self.tcl = tk.Tcl()
        w = self.w = Mock()
        w.after, w.after_cancel = self.tcl.after, self.tcl.after_cancel
        w.tk = self.tcl.tk
        w.attributes.return_value = "0"
        w.state.return_value = "normal"
        w.winfo_width.return_value, w.winfo_height.return_value = 800, 600
        w.winfo_rootx.return_value, w.winfo_rooty.return_value = 10, 20
        self.values = dict(size=(800, 600), position=(10, 20), maximized=False)
        self.settings = Mock()
        self.settings.get.return_value = "Never"
        self.settings.getvalue.side_effect = lambda section, key: self.values[key]
        self.settings.setvalue.side_effect = lambda section, key, v: self.values.update({key:v})
        self.tracker = Tracker(w, self.settings)
        self.event = SimpleNamespace(widget=w)
        self.addCleanup(self.tracker._destroy, self.event)

    def move(self, x):
        self.w.winfo_rootx.return_value = x
        self.tracker.on_change_dimensions(self.event)

    def test_burst(self):
        for x in range(106):
            self.move(x)
        self.assertEqual(len(self.tcl.tk.call("after", "info")), 1)
        self.tcl.eval("after 240 {set done 1}; vwait done")
        self.assertEqual(self.values["position"], (105, 20))
        self.assertEqual(self.settings.setvalue.call_count, 5)
        self.assertFalse(self.tcl.tk.call("after", "info"))

    def test_flush_at_close(self):
        self.move(22)
        self.w.winfo_width.return_value = 901
        self.move(32)
        self.tracker.save_position()
        self.assertEqual(self.values["size"], (901, 600))
        self.assertEqual(self.values["position"], (32, 20))
        self.assertFalse(self.tcl.tk.call("after", "info"))

    def test_maximize(self):
        self.move(20)
        self.move(42)
        self.w.attributes.return_value = "1"
        self.move(0)
        self.tracker.save_position()
        self.assertEqual(self.values["position"], (42, 20))
        self.assertTrue(self.values["maximized"])

    def test_iconify(self):
        self.move(18)
        self.move(55)
        self.w.state.return_value = "iconic"
        self.tracker.on_iconify(self.event)
        self.assertTrue(self.values["iconized"])
        self.assertEqual(self.values["position"], (55, 20))
        self.assertFalse(self.tcl.tk.call("after", "info"))

    def test_ignore(self):
        self.tracker.on_change_dimensions(SimpleNamespace(widget=Mock()))
        self.w.state.return_value = "withdrawn"
        self.move(39)
        self.w.state.return_value = "normal"
        self.w.winfo_width.return_value = 1
        self.move(52)
        self.settings.setvalue.assert_not_called()

    def test_return_to_start(self):
        self.move(10)
        self.move(15)
        self.move(10)
        self.tracker.save_position()
        self.assertEqual(self.settings.setvalue.call_count, 4)
        self.assertFalse(self.tcl.tk.call("after", "info"))

    def test_destroy(self):
        self.move(10)
        self.move(15)
        self.tracker._destroy(SimpleNamespace(widget=Mock()))
        self.assertTrue(self.tcl.tk.call("after", "info"))
        self.tracker._destroy(self.event)
        self.move(22)
        self.assertFalse(self.tcl.tk.call("after", "info"))
        self.assertEqual(self.values["position"], (10, 20))


if __name__ == "__main__":
    unittest.main()
