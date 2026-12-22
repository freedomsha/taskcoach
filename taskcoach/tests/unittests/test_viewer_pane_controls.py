import tkinter as tk
from tkinter import ttk
from unittest import TestCase
from unittest.mock import Mock

from taskcoachlib.guitk.viewer.basetk import Viewer


class Pane:
    caption = "Tasks"

    def __init__(self):
        self.floating = False

    def IsFloating(self):
        return self.floating

    def IsFloatable(self):
        return True

    def IsMovable(self):
        return True


class PaneControlTests(TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.root.withdraw()

        class ViewerFrame(tk.Frame):
            def _onViewerClick(self, event):
                pass

        self.viewer = ViewerFrame(self.root)
        self.viewer._sizer = ttk.Frame(self.viewer)
        self.viewer._sizer.grid(row=0, column=0, sticky="nsew")
        self.manager = Mock()
        self.manager.FloatPane.side_effect = lambda pane: setattr(
            pane, "floating", True
        )
        self.manager.DockPane.side_effect = lambda pane: setattr(
            pane, "floating", False
        )
        self.pane = Pane()
        self.on_close = Mock()
        Viewer.installPaneHandle(
            self.viewer,
            self.manager,
            self.pane,
            on_close=self.on_close,
        )

    def tearDown(self):
        self.root.destroy()

    def test_header_controls_minimize_float_and_close(self):
        self.viewer._pane_minimize_button.invoke()
        self.assertEqual("", self.viewer._sizer.winfo_manager())
        self.viewer._pane_minimize_button.invoke()
        self.assertEqual("grid", self.viewer._sizer.winfo_manager())

        self.viewer._pane_float_button.invoke()
        self.manager.FloatPane.assert_called_once_with(self.pane)
        self.assertEqual("Dock", self.viewer._pane_float_button.cget("text"))
        self.viewer._pane_float_button.invoke()
        self.manager.DockPane.assert_called_once_with(self.pane)
        self.assertEqual("Float", self.viewer._pane_float_button.cget("text"))

        self.viewer._pane_close_button.invoke()
        self.on_close.assert_called_once_with()


if __name__ == "__main__":
    import unittest

    unittest.main()
