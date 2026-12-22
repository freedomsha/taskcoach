import tkinter as tk
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from taskcoachlib.guitk.viewer.basetk import Viewer
from taskcoachlib.guitk.viewer.containertk import ViewerContainer
from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import (
    AUI_BUTTON_CLOSE,
    AUI_BUTTON_MAXIMIZE_RESTORE,
    AUI_BUTTON_MINIMIZE,
    AUI_BUTTON_PIN,
)
from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.tkframemanager_elements import (
    AuiPaneInfo,
)
from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.ttkframemanager_auimanager import (
    AuiManager,
)


class PaneControlTests(TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.root.withdraw()
        self.manager = AuiManager(self.root)
        self.viewer = self._add_viewer("tasks", "Tasks")
        self.other_viewer = self._add_viewer("notes", "Notes")
        self.pane = self.manager.GetPane(self.viewer)
        self.on_close = Mock()
        Viewer.installPaneHandle(
            self.viewer,
            self.manager,
            self.pane,
            on_close=self.on_close,
        )
        self.other_pane = self.manager.GetPane(self.other_viewer)
        Viewer.installPaneHandle(
            self.other_viewer,
            self.manager,
            self.other_pane,
        )
        self.root.update_idletasks()

    def tearDown(self):
        self.manager.UnInit()
        self.root.destroy()

    def _add_viewer(self, name, title):
        class ViewerFrame(tk.Frame):
            def _onViewerClick(self, _event):
                pass

        viewer = ViewerFrame(self.manager.pane_parent)
        viewer._sizer = tk.Frame(viewer)
        viewer._sizer.grid(row=0, column=0, sticky="nsew")
        pane_info = (
            AuiPaneInfo()
            .Name(name)
            .Caption(title)
            .CloseButton()
            .MaximizeButton()
            .MinimizeButton()
            .PinButton()
            .Floatable()
        )
        self.manager.AddPane(viewer, pane_info)
        return viewer

    def test_art_provider_draws_and_dispatches_header_buttons(self):
        canvas = self.viewer._pane_button_canvas
        parts = self.manager._pane_button_parts[self.pane]
        self.assertTrue(self.other_viewer._pane_button_canvas.winfo_manager())
        self.assertTrue(self.manager._pane_button_parts[self.other_pane])
        self.assertEqual(
            [part.button.button_id for part in parts],
            [
                AUI_BUTTON_MINIMIZE,
                AUI_BUTTON_MAXIMIZE_RESTORE,
                AUI_BUTTON_PIN,
                AUI_BUTTON_CLOSE,
            ],
        )
        self.assertTrue(canvas.find_all())

        close_part = parts[-1]
        x, y, width, height = close_part.rect
        canvas.event_generate(
            "<Motion>", x=x + width // 2, y=y + height // 2
        )
        self.root.update()
        self.assertIs(self.manager._hovered_button, close_part)
        canvas.event_generate(
            "<ButtonPress-1>", x=x + width // 2, y=y + height // 2
        )
        canvas.event_generate(
            "<ButtonRelease-1>", x=x + width // 2, y=y + height // 2
        )
        self.root.update()
        self.on_close.assert_called_once_with()

    def test_buttons_hide_when_only_one_viewer_is_visible(self):
        self.manager.ShowPane(self.other_viewer, False)
        self.assertEqual(self.manager._pane_button_parts[self.pane], [])
        self.assertEqual(
            self.viewer._pane_button_canvas.winfo_manager(), ""
        )

        self.manager.ShowPane(self.other_viewer, True)
        self.assertTrue(self.manager._pane_button_parts[self.pane])
        self.assertTrue(self.viewer._pane_button_canvas.winfo_manager())

    def test_perspective_restores_hidden_viewers(self):
        self.manager.ShowPane(self.other_viewer, False)
        perspective = self.manager.SavePerspective()
        self.manager.ShowPane(self.other_viewer, True)

        self.assertTrue(self.manager.LoadPerspective(perspective))
        self.assertFalse(self.other_pane.IsShown())

    def test_viewer_buttons_survive_a_legacy_perspective(self):
        self.pane.CloseButton(False).MaximizeButton(False)
        self.pane.MinimizeButton(False).PinButton(False)
        self.manager.Update()
        perspective = self.manager.SavePerspective()

        self.pane.CloseButton().MaximizeButton().MinimizeButton().PinButton()
        self.assertTrue(self.manager.LoadPerspective(perspective))
        self.assertFalse(self.pane.CountButtons())

        container = SimpleNamespace(
            manager=self.manager,
            viewers=[self.viewer, self.other_viewer],
        )
        ViewerContainer.ensurePaneButtons(container)
        self.manager.Update()

        self.assertEqual(self.pane.CountButtons(), 4)
        self.assertTrue(self.manager._pane_button_parts[self.pane])

    def test_minimize_maximize_and_float_actions(self):
        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MINIMIZE)
        self.assertTrue(self.pane.IsMinimized())
        self.assertEqual("", self.viewer._sizer.winfo_manager())
        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MINIMIZE)
        self.assertFalse(self.pane.IsMinimized())
        self.assertEqual("grid", self.viewer._sizer.winfo_manager())

        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MAXIMIZE_RESTORE)
        self.assertTrue(self.pane.IsMaximized())
        self.assertFalse(self.manager.GetPane(self.other_viewer).IsShown())
        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MAXIMIZE_RESTORE)
        self.assertFalse(self.pane.IsMaximized())
        self.assertTrue(self.manager.GetPane(self.other_viewer).IsShown())

        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MAXIMIZE_RESTORE)
        self.manager.ShowPane(self.other_viewer, False)
        self.manager.OnPaneButton(self.pane, AUI_BUTTON_MAXIMIZE_RESTORE)
        self.assertFalse(self.manager.GetPane(self.other_viewer).IsShown())

        self.manager.ShowPane(self.other_viewer, True)
        self.manager.OnPaneButton(self.pane, AUI_BUTTON_PIN)
        self.assertTrue(self.pane.IsFloating())
        self.assertEqual(
            [part.button.button_id for part in self.manager._pane_button_parts[self.pane]],
            [AUI_BUTTON_CLOSE],
        )
        self.manager.DockPane(self.pane)
        self.assertFalse(self.pane.IsFloating())
        self.assertEqual(
            [
                part.button.button_id
                for part in self.manager._pane_button_parts[self.pane]
            ],
            [
                AUI_BUTTON_MINIMIZE,
                AUI_BUTTON_MAXIMIZE_RESTORE,
                AUI_BUTTON_PIN,
                AUI_BUTTON_CLOSE,
            ],
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
