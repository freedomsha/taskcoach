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

class CalendarNativeDropTests(unittest.TestCase):
    def setUp(self):
        try:
            from tkinterdnd2 import TkinterDnD
            self.root = TkinterDnD.Tk()
        except (ImportError, tk.TclError, RuntimeError) as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.cancel_pending_callbacks)
        if self.root.tk.call("tk", "windowingsystem") != "x11":
            self.skipTest("Exerce la négociation des formats X11.")
        self.root.geometry("680x280+132+104")
        self.received = []
        self.root.tk.eval("""
            rename ::tkdnd::generic::GetDroppedData ::tkdnd::generic::originalGetDroppedData
            proc ::tkdnd::generic::GetDroppedData {time} {return $::testDropData}
        """)

    def cancel_pending_callbacks(self):
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", timer)

    def receiver(self, item, data, **kw):
        self.received.append((item, data, kw))

    def drop(self, canvas, x, y, source_type, target_type, data):
        tcl = canvas.tk
        values = {
            "_drop_target": str(canvas), "_drag_source": ".",
            "_types": target_type, "_typelist": source_type,
            "_common_drag_source_types": source_type,
            "_common_drop_target_types": target_type,
            "_action": "copy", "_actionlist": "copy",
            "_codelist": "",
        }
        for key, value in values.items():
            tcl.call("set", "::tkdnd::generic::" + key, value)
        tcl.call("set", "::testDropData", data)
        return tcl.call("::tkdnd::generic::HandleDrop", str(canvas), ".", "",
                        canvas.winfo_rootx() + int(x), canvas.winfo_rooty() + int(y), 0)

    def check_drops(self, canvas, x, y, task):
        self.assertEqual(self.drop(canvas, x, y, "text/uri-list", "DND_Files",
                                   "{/tmp/Compte rendu.txt}"), "copy")
        self.assertEqual(self.drop(canvas, x, y, "UTF8_STRING", "DND_Text",
                                   "https://example.test/fiche"), "copy")
        self.assertEqual(self.received, [
            (task, ["/tmp/Compte rendu.txt"], {}),
            (task, "https://example.test/fiche", {}),
        ])
        self.assertEqual(self.drop(canvas, -800, -400, "UTF8_STRING", "DND_Text",
                                   "https://example.test/hors-zone"), "refuse_drop")
        self.assertEqual(len(self.received), 2)

    def test_position_and_generic_fallback_use_widget_coordinates(self):
        from taskcoachlib.widgetstk.draganddroptk import FileUrlDropTarget
        canvas = tk.Canvas(self.root)
        canvas.pack(fill="both", expand=True)
        self.root.update()
        target = FileUrlDropTarget(
            canvas,
            on_drop_url_callback=lambda *args: self.received.append(args),
            on_drop_file_callback=lambda *args: self.received.append(args),
            on_drag_over_callback=lambda *args: self.received.append(args),
        )
        self.assertIsNotNone(target._receiver)
        canvas.tk.call("bind", str(canvas), "<<Drop:DND_Text>>", "")
        self.assertEqual(self.drop(canvas, 43, 61, "UTF8_STRING", "DND_Text",
                                   "https://example.test/fiche"), "copy")
        self.assertEqual(canvas.tk.call(
            "::tkdnd::generic::HandlePosition", str(canvas), ".", "",
            canvas.winfo_rootx() + 43, canvas.winfo_rooty() + 61, "copy", 0
        ), "copy")
        self.assertEqual(self.received, [(43, 61, "https://example.test/fiche"),
                                         (43, 61, "copy")])

    def test_scrolled_hierarchical_calendar(self):
        today = datetime.datetime.now().date()
        start = datetime.datetime.combine(today - datetime.timedelta(days=today.weekday())
                                          + datetime.timedelta(days=2), datetime.time(9))
        first = Task(start, start + datetime.timedelta(hours=3))
        second = Task(start, start + datetime.timedelta(hours=3))
        calendar = HierarchicalCalendar(
            self.root, [first, second], lambda: None, lambda _: None,
            lambda _: None, PopupMenu(), adapter=CalendarAdapter([first, second]),
            onDropURL=self.receiver, onDropFiles=self.receiver,
        )
        calendar.pack(fill="both", expand=True)
        self.root.update()
        canvas = calendar.main_canvas
        canvas.xview_moveto(.15)
        self.root.update()
        self.assertGreater(canvas.canvasx(0), 0)
        x1, x2, _, _, row, _ = calendar._coords[second]
        x = int((x1 + x2) * calendar._eventWidth / 2 - canvas.canvasx(0))
        y = int((row + .5) * (calendar._eventHeight + calendar._margin))
        self.assertIs(calendar.HitTest(x, y).event, second)
        self.check_drops(canvas, x, y, second)

        # The same day beneath both rows is a valid date, not a missing hit.
        hit = calendar.HitTest(x, y + 100)
        self.assertIsNone(hit.event)
        self.assertEqual(self.drop(canvas, x, y + 100, "UTF8_STRING", "DND_Text",
                                   "https://example.test/jour"), "copy")
        item, _, dates = self.received[-1]
        self.assertIsNone(item)
        self.assertEqual(dates["plannedStartDateTime"].date(), hit.dateTime.date())
        self.assertEqual(dates["dueDateTime"].date(), hit.dateTime.date())

    def test_ordinary_calendar(self):
        from taskcoachlib.domain import date, task
        from taskcoachlib.config.settings import Settings
        from unittest.mock import patch
        settings = Settings(load=False, gui_used="tk")
        self.enterContext(patch.object(task.Task, "settings", settings, create=True))
        from taskcoachlib.widgetstk.calendarwidgettk import Calendar
        start = date.Now().startOfDay() + datetime.timedelta(hours=10)
        first = task.Task(subject="Première tâche", plannedStartDateTime=start,
                          dueDateTime=start + datetime.timedelta(hours=1))
        second = task.Task(subject="Deuxième tâche",
                           plannedStartDateTime=start + datetime.timedelta(hours=2),
                           dueDateTime=start + datetime.timedelta(hours=3))
        from taskcoachlib.guitk.viewer.mixintk import AttachmentDropTargetMixin

        class DropHandler(AttachmentDropTargetMixin):
            def presentation(self):
                return tasks

            def _openItemEditorOnAttachmentsTab(self, *args):
                pass  # The receiving command mutates only the temporary task model.

        tasks = task.TaskList()
        tasks.extend([first, second])
        handler = DropHandler()
        handler.settings = settings

        def record(callback):
            def receive(item, data, **kw):
                self.receiver(item, data, **kw)
                return callback(item, data, **kw)
            return receive

        calendar = Calendar(
            self.root, [first, second], lambda *args: None,
            lambda: None, lambda _: None, lambda _: None,
            adapter=CalendarAdapter([first, second]),
            onDropURL=record(handler.onDropURL), onDropFiles=record(handler.onDropFiles),
        )
        calendar.pack(fill="both", expand=True)
        self.root.update()
        content = calendar._content
        canvas = content.canvas
        target = next((pmin, pmax) for schedule, pmin, pmax in content._schedulesCoords
                      if getattr(schedule.clientdata, "task", schedule.clientdata) is second
                      or getattr(schedule, "task", None) is second)
        (left, top), (right, bottom) = target
        x = int((left + right) / 2 - canvas.canvasx(0))
        y = int((top + bottom) / 2 - canvas.canvasy(0))
        self.check_drops(canvas, x, y, second)
        self.assertEqual(first.attachments(), [])
        self.assertEqual([attachment.location() for attachment in second.attachments()],
                         ["/tmp/Compte rendu.txt", "https://example.test/fiche"])
