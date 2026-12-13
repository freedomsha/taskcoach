"""Regression tests for the native main toolbar grip (requires Tk display).

Run alongside test_toolbarttk.py; standalone mode uses its same stubs:
TOOLBAR_FILE=/path/to/toolbarttk_position.py xvfb-run -a python test_toolbar_position.py
"""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_toolbarttk import module, Owner, Settings, Gear


class PositionOwner(Owner):
    def __init__(self):
        super().__init__()
        self.side = 'top'
        self.moves = []
        self.toolbar = None

    def setToolbarPosition(self, side):
        self.moves.append(side)
        self.side = side
        self.toolbar.grid(row=0 if side == 'top' else 2, column=0, sticky='ew')


class GripTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('640x420+10+10')
        self.host = tk.Frame(self.root)
        self.host.pack(fill='both', expand=True)
        self.host.rowconfigure(1, weight=1)
        self.host.columnconfigure(0, weight=1)
        tk.Frame(self.host).grid(row=1, column=0, sticky='nsew')
        self.owner = PositionOwner()
        from taskcoachlib.guitk.uicommand import uicommandtk
        stub = patch.object(uicommandtk, 'EditToolBarPerspective', Gear)
        stub.start()
        self.addCleanup(stub.stop)
        self.bar = module.MainToolBar(self.host, self.owner, Settings())
        self.owner.toolbar = self.bar
        self.bar.grid(row=0, column=0, sticky='ew')
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def drag(self, target_y, target_x=40):
        grip = self.bar._grip
        x = grip.winfo_rootx()+5
        y = grip.winfo_rooty()+10
        grip.event_generate('<ButtonPress-1>', x=5, y=10, rootx=x, rooty=y)
        grip.event_generate('<ButtonRelease-1>', rootx=self.host.winfo_rootx()+target_x,
                            rooty=self.host.winfo_rooty()+target_y)
        self.root.update()

    def test_move_both_directions_preserves_widget(self):
        button = self.bar.getToolWidget('A')
        self.drag(self.host.winfo_height()-12)
        self.assertEqual(self.owner.side, 'bottom')
        self.assertEqual(self.bar.grid_info()['row'], 2)
        self.drag(12)
        self.assertEqual(self.owner.side, 'top')
        self.assertEqual(self.bar.grid_info()['row'], 0)
        self.assertIs(self.bar.getToolWidget('A'), button)
        self.assertEqual(self.owner.moves, ['bottom','top'])

    def test_click_and_outside_drop_do_not_move(self):
        grip = self.bar._grip
        event = SimpleNamespace(x_root=grip.winfo_rootx()+5, y_root=grip.winfo_rooty()+10)
        self.bar._begin_toolbar_drag(event)
        self.bar._end_toolbar_drag(event)
        self.drag(self.host.winfo_height()+50)
        self.drag(self.host.winfo_height()-10, target_x=-20)
        self.assertEqual(self.owner.moves, [])

    def test_rebuild_keeps_grip_outside_perspective(self):
        grip = self.bar._grip
        self.assertNotIn(grip, self.bar.tools)
        self.bar.loadPerspective('B,A')
        self.root.update()
        self.assertFalse(grip.winfo_exists())
        self.assertTrue(self.bar._grip.winfo_exists())
        self.assertIs(self.bar.pack_slaves()[0], self.bar._grip)
        self.assertEqual(self.bar.perspective(), 'B,A')
        self.assertNotIn(self.bar._grip, self.bar.tools)
        self.drag(self.host.winfo_height()-10)
        self.assertEqual(self.owner.side, 'bottom')

    def test_hide_and_restore_grip(self):
        self.bar.SetGripperVisible(False)
        self.assertFalse(self.bar.GetGripperVisible())
        self.bar.loadPerspective('A')
        self.assertIsNone(self.bar._grip)
        self.bar.SetGripperVisible(True)
        self.root.update()
        self.assertTrue(self.bar.GetGripperVisible())
        self.assertIs(self.bar.pack_slaves()[0], self.bar._grip)
        self.assertEqual(len(self.bar._grip.find_withtag('dots')), 6)


if __name__ == '__main__':
    unittest.main(verbosity=2)
