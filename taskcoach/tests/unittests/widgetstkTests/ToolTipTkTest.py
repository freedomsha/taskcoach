"""Tests d'intégration Tkinter pour tooltiptk.py (un affichage X est requis).

Exécution autonome : python -m unittest -v ToolTipTkTest
Dans Task Coach : placer ce test dans le répertoire de tests et utiliser
l'import taskcoachlib.widgetstk.tooltiptk.
"""
import sys
import time
import types
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

try:
    from taskcoachlib.widgetstk import tooltiptk as mod
except ModuleNotFoundError as exc:
    if exc.name != 'taskcoachlib':
        raise
    import tooltiptk as mod


class Hover(mod.ToolTipMixin, ttk.Frame):
    """Widget coopératif qui réutilise un popup, comme SquareMap."""
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.calls = []
        self.tip = mod.SimpleToolTip(self, [(None, ['Survol'])])

    def OnBeforeShowToolTip(self, x, y):
        self.calls.append((x, y))
        return self.tip


class Explicit(ttk.Frame, mod.ToolTipMixin):
    """Widget initialisé explicitement, dans l'ordre MRO inverse."""
    def __init__(self, parent):
        ttk.Frame.__init__(self, parent)
        mod.ToolTipMixin.__init__(self, parent, tooltipDelay=5)

    def OnBeforeShowToolTip(self, x, y):
        return mod.SimpleToolTip(self, 'Nouveau popup')


class ToolTipTkTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Affichage Tk indisponible : {exc}')
        self.root.geometry('480x320+70+60')
        self.errors = []
        self.root.report_callback_exception = lambda *err: self.errors.append(err)
        self.root.update()

    def tearDown(self):
        self.root.destroy()
        self.assertFalse(self.errors, self.errors)

    def pump(self, ms=50):
        deadline = time.monotonic() + ms / 1000
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(.002)
        self.root.update()

    def hover(self, widget, x=20, y=30):
        widget.event_generate('<Motion>', x=x, y=y, warp=True)
        self.pump()

    def place(self, widget):
        widget.place(x=45, y=35, width=220, height=150)
        self.root.update()
        return widget

    def test_base_show_hide_and_screen_clamp(self):
        tip = mod.SimpleToolTip(self.root, 'Texte')
        tip.Show(100000, 100000, 100000, 100000)
        self.root.update()
        self.assertTrue(tip.winfo_ismapped())
        self.assertLessEqual(tip.winfo_width(), tip.winfo_screenwidth())
        self.assertLessEqual(tip.winfo_height(), tip.winfo_screenheight())
        tip.Show(0, 0, show=False)
        self.root.update()
        self.assertFalse(tip.winfo_ismapped())
        tip.Show(-500, -500)
        self.root.update()
        self.assertGreaterEqual(tip.winfo_rootx(), 0)
        self.assertGreaterEqual(tip.winfo_rooty(), 0)
        tip.Hide()
        self.assertTrue(tip.winfo_exists())

    def test_sections_and_real_icon_sizes(self):
        icon = tk.PhotoImage(master=self.root, width=40, height=50)
        tip = mod.SimpleToolTip(self.root, [(icon, ['Ligne']), (None, ['Autre'])])
        self.assertEqual(tip._calculateSectionSize(0)[1], 50)
        self.assertGreaterEqual(tip._calculateSize()[1], 50 + 3 + tip._font.metrics('linespace') + 1 + 8)
        self.assertEqual(len(tip._images), 1)
        self.assertEqual(len(tip._canvas.find_withtag('all')), 6)
        tip.SetData([(None, []), (None, [''])])
        self.assertEqual(tip.data, [])

    def test_string_and_multiline_wrapping(self):
        tip = mod.SimpleToolTip(self.root, [(None, 'un\n\ndeux')], max_width=160)
        self.assertEqual(tip.data[0][1], ['un', '', 'deux'])
        tip.SetData([(None, ['W' * 100])])
        self.assertGreater(len(tip.data[0][1]), 1)
        self.assertEqual(''.join(tip.data[0][1]), 'W' * 100)
        self.assertLessEqual(tip._calculateSize()[0], 160)
        tip.SetData('texte simple')
        self.assertEqual(tip.data, [(None, ['texte simple'])])

    def test_icon_name_provider_and_fallback(self):
        image = tk.PhotoImage(master=self.root, width=16, height=16)
        calls = []
        def provider(name):
            calls.append(name)
            if name == 'note_icon':
                return image
            raise KeyError(name)
        tip = mod.SimpleToolTip(self.root, [('note_icon', ['ok']), ('unknown', ['lisible'])], icon_provider=provider)
        self.assertEqual(calls, ['note_icon', 'unknown'])
        self.assertIs(tip.data[0][0], image)
        self.assertIsNone(tip.data[1][0])
        self.assertEqual(tip.data[1][1], ['lisible'])
        tip.SetData([(str(image), ['nom Tcl'])])
        self.assertEqual(tip.data[0][0], str(image))

    def test_default_icon_provider_is_lazy(self):
        image = tk.PhotoImage(master=self.root, width=16, height=16)
        provider_module = types.ModuleType('taskcoachlib.guitk.artprovidertk')
        provider_module.getIcon = lambda name: image if name == 'note_icon' else None
        with patch.dict(sys.modules, {'taskcoachlib.guitk.artprovidertk': provider_module}):
            tip = mod.SimpleToolTip(self.root, [('note_icon', ['Note'])])
            self.assertIs(tip.data[0][0], image)

    def test_oversized_icon_does_not_hide_text(self):
        icon = tk.PhotoImage(master=self.root, width=300, height=20)
        tip = mod.SimpleToolTip(self.root, [(icon, ['Texte'])], max_width=100)
        self.assertEqual(tip.data, [(None, ['Texte'])])
        self.assertLessEqual(tip._calculateSize()[0], 100)

    def test_leave_click_and_empty_hit(self):
        class Empty(Hover):
            def OnBeforeShowToolTip(self, x, y):
                self.calls.append((x, y))
                return None
        w = self.place(Empty(self.root, tooltipDelay=40))
        w.event_generate('<Motion>', x=20, y=30, warp=True)
        self.root.update()
        w.event_generate('<ButtonPress-1>', x=20, y=30)
        self.pump(80)
        self.assertFalse(w.calls)
        w.event_generate('<Motion>', x=25, y=30, warp=True)
        self.root.update()
        w.event_generate('<Leave>')
        self.pump(80)
        self.assertFalse(w.calls)
        self.hover(w, 30, 30)
        self.assertEqual(w.calls[-1], (30, 30))
        self.assertIsNone(w._tooltip)

    def test_vertical_overflow(self):
        tip = mod.SimpleToolTip(self.root, [(None, ['ligne'] * 300)])
        self.assertLess(tip._calculateSize()[1], tip.winfo_screenheight())
        self.assertIn('…', [tip._canvas.itemcget(i, 'text') for i in tip._canvas.find_all() if tip._canvas.type(i) == 'text'])

    def test_cooperative_local_coords_reuse_and_idempotence(self):
        w = self.place(Hover(self.root, tooltipDelay=5))
        tags = w.bindtags()
        mod.ToolTipMixin.__init__(w)
        self.assertEqual(w.bindtags(), tags)
        self.hover(w)
        self.assertEqual(w.calls[-1], (20, 30))
        self.assertTrue(w.tip.winfo_ismapped())
        w.HideTip()
        self.assertFalse(w.tip.winfo_ismapped())
        self.hover(w, 22, 32)
        self.assertEqual(w.calls[-1], (22, 32))
        self.assertIs(w._tooltip, w.tip)
        w.destroy()
        self.assertFalse(w.winfo_exists())

    def test_screen_coordinate_option(self):
        w = self.place(Hover(self.root, tooltipDelay=5, tooltipCoordinates='screen'))
        self.hover(w)
        self.assertEqual(w.calls[-1], (w.winfo_rootx() + 20, w.winfo_rooty() + 30))

    def test_explicit_mro_and_replace(self):
        w = self.place(Explicit(self.root))
        self.assertIs(w._tooltip_widget, w)
        self.hover(w)
        first = w._tooltip
        self.assertTrue(first.winfo_exists())
        self.hover(w, 40, 35)
        self.assertFalse(first.winfo_exists())
        self.assertTrue(w._tooltip.winfo_exists())
        w.destroy()
        self.assertFalse(w.winfo_exists())
        self.assertFalse(w._tooltip_initialized)

    def test_disable_and_destroy_cancel_pending(self):
        w = self.place(Hover(self.root, tooltipDelay=100))
        w.event_generate('<Motion>', x=20, y=30, warp=True)
        self.root.update()
        self.assertIsNotNone(w._tooltip_after_id)
        w.SetToolTipsEnabled(False)
        self.pump(150)
        self.assertFalse(w.calls)
        w.SetToolTipsEnabled(True)
        w.event_generate('<Motion>', x=25, y=30, warp=True)
        self.root.update()
        w.destroy()
        self.pump(150)
        self.assertFalse(w.calls)

    def test_hide_cancels_pending_and_preserves_bindings(self):
        w = self.place(Hover(self.root, tooltipDelay=100))
        calls = []
        w.bind('<Motion>', lambda event: calls.append(event.x), add='+')
        w.event_generate('<Motion>', x=20, y=30, warp=True)
        self.root.update()
        w.HideTip()
        self.pump(150)
        self.assertFalse(w.calls)
        w.detach_tooltip()
        self.assertTrue(w.winfo_exists())
        self.assertNotIn(w._tooltip_tag, w.bindtags())
        w.event_generate('<Motion>', x=40, y=30, warp=True)
        self.root.update()
        self.assertIn(40, calls)

    def test_composition_and_popup(self):
        class Manager(mod.ToolTipMixin):
            def OnBeforeShowToolTip(self, x, y):
                return mod.SimpleToolTip(self._tooltip_widget, 'Composition')
        w = self.place(ttk.Frame(self.root))
        m = Manager(w, tooltipDelay=5)
        self.hover(w)
        self.assertTrue(m._tooltip.winfo_ismapped())
        menu = tk.Menu(w, tearoff=False)
        menu.add_command(label='Action')
        m.PopupMenu(menu, 150, 150)
        self.root.update()
        self.assertFalse(m._tooltip.winfo_ismapped())
        self.assertTrue(menu.winfo_ismapped())
        menu.unpost()
        m.destroy()
        self.assertTrue(w.winfo_exists())

    def test_child_canvas_target(self):
        w = self.place(ttk.Frame(self.root))
        c = tk.Canvas(w)
        c.pack(fill='both', expand=True)
        self.root.update()
        class Manager(mod.ToolTipMixin):
            def OnBeforeShowToolTip(self, x, y):
                self.xy = (x, y)
                return mod.SimpleToolTip(c, 'Canvas')
        m = Manager(w, tooltipWidget=c, tooltipDelay=5)
        self.hover(c)
        self.assertEqual(m.xy, (20, 30))
        c.destroy()
        self.assertFalse(m._tooltip_initialized)


if __name__ == '__main__':
    unittest.main()
