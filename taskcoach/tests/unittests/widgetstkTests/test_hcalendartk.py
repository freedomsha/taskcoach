import datetime
import tkinter as tk
import unittest

from taskcoachlib.widgetstk.hcalendartk import HierarchicalCalendar


class Task:
    def __init__(self, start, end, children=(), progress=0):
        self.start = start
        self.end = end
        self._children = list(children)
        self.progress = progress

    def plannedStartDateTime(self):
        return self.start

    def dueDateTime(self):
        return self.end

    def children(self, recursive=False):
        if not recursive:
            return self._children
        return self._children + [
            descendant
            for child in self._children
            for descendant in child.children(recursive=True)
        ]

    def backgroundColor(self, recursive=False):
        return 210, 230, 245

    def foregroundColor(self, recursive=False):
        return 20, 30, 40

    def percentageComplete(self, recursive=False):
        return self.progress

    def icon(self, recursive=False):
        return None

    def attachments(self):
        return []

    def notes(self):
        return []

    def font(self, recursive=False):
        return None


class CalendarAdapter:
    def __init__(self, tasks):
        self.tasks = tasks

    def getRootItems(self):
        return self.tasks

    def get_tree_children(self, task):
        return task.children()

    def getItemText(self, task):
        return "Calendar task"

    def getItemTooltipData(self, task):
        return []

    def to_tk_color(self, color):
        return "#%02x%02x%02x" % color if color else None


class PopupMenu:
    def __init__(self):
        self.posted_at = None

    def post(self, x, y):
        self.posted_at = x, y


class HierarchicalCalendarTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("600x240")
        today = datetime.datetime.now().date()
        monday = today - datetime.timedelta(days=today.weekday())
        self.start = datetime.datetime.combine(
            monday + datetime.timedelta(days=1), datetime.time(9)
        )
        child = Task(
            self.start,
            self.start + datetime.timedelta(hours=2),
            progress=0,
        )
        parent = Task(
            self.start - datetime.timedelta(hours=1),
            self.start + datetime.timedelta(hours=3),
            [child],
            progress=25,
        )
        self.child = child
        self.adapter = CalendarAdapter([parent])
        self.popup = PopupMenu()
        self.calendar = HierarchicalCalendar(
            self.root,
            [parent],
            lambda: None,
            lambda task: None,
            lambda date_time: None,
            self.popup,
            adapter=self.adapter,
        )
        self.calendar.pack(fill=tk.BOTH, expand=True)
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_hierarchical_render_and_scrolled_hit_test(self):
        self.assertEqual(set(self.calendar._coords), set(self.adapter.tasks + [self.child]))
        self.assertTrue(self.calendar.header_canvas.find_withtag("calendar_header"))
        self.assertTrue(self.calendar.main_canvas.find_withtag("day_background"))
        self.assertTrue(self.calendar.main_canvas.find_withtag("event"))
        self.assertEqual(self.calendar.GetProgress(self.child), 0)

        child_coords = self.calendar._coords[self.child]
        x = (child_coords[0] + child_coords[1]) * self.calendar._eventWidth / 2
        y = (child_coords[4] + 0.5) * (
            self.calendar._eventHeight + self.calendar._margin
        )
        self.calendar.main_canvas.event_generate(
            "<Button-3>", x=int(x), y=int(y)
        )
        self.root.update()
        self.assertIn(self.child, self.calendar.Selection())
        self.calendar.main_canvas.event_generate(
            "<ButtonRelease-3>", x=int(x), y=int(y)
        )
        self.root.update()
        self.assertIsNotNone(self.popup.posted_at)

        self.calendar.main_canvas.xview_moveto(0.15)
        self.root.update()
        self.assertAlmostEqual(
            self.calendar.main_canvas.xview()[0],
            self.calendar.header_canvas.xview()[0],
        )
        hit = self.calendar.HitTest(
            x - self.calendar.main_canvas.canvasx(0), y
        )
        self.assertIsNotNone(hit)
        self.assertIs(hit.event, self.child)

    def test_header_configuration_and_period_navigation(self):
        self.calendar.SetHeaderFormat(
            self.calendar.HDR_WEEKNUMBER | self.calendar.HDR_DATE
        )
        self.assertTrue(self.calendar.FormatDateTime(self.start))
        self.calendar.SetCalendarFormat(self.calendar.CAL_MONTHLY)
        self.calendar.SetViewSpan(
            datetime.datetime(2026, 12, 1),
            datetime.datetime(2026, 12, 31, 23, 59, 59),
        )
        self.calendar.Next()
        self.assertEqual(self.calendar.ViewSpan()[0], datetime.datetime(2027, 1, 1))
        self.calendar.Prev()
        self.assertEqual(self.calendar.ViewSpan()[0], datetime.datetime(2026, 12, 1))
