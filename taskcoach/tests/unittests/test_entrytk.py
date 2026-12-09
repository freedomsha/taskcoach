"""Tests de non-régression de taskcoachlib.guitk.dialog.entrytk.

Dans le dépôt : python -m unittest discover -s CHEMIN_DES_TESTS -p test_entrytk.py
Mode autonome : python test_entrytk.py --isolated (domaine et catalogue simulés,
mais widgets Tk réels). Sous Linux sans écran, préfixer par xvfb-run -a.
"""
import datetime
import importlib.util
import pathlib
import sys
import tkinter as tk
from tkinter import font as tkfont
import types
import unittest
from unittest.mock import patch

ISOLATED = '--isolated' in sys.argv
if ISOLATED:
    sys.argv.remove('--isolated')
    # Doubles explicites : ne remplacent jamais le domaine en mode projet.
    class DateTime(datetime.datetime):
        def __new__(cls, *args, **kwargs):
            if not args and not kwargs:
                args = (9999, 12, 31, 23, 59, 59, 999999)
            return super().__new__(cls, *args, **kwargs)

        @staticmethod
        def fromDateTime(value):
            return DateTime(value.year, value.month, value.day, value.hour,
                            value.minute, value.second, value.microsecond)

    class TimeDelta(datetime.timedelta):
        pass

    class Recurrence:
        def __init__(self, unit='', amount=1, sameWeekday=False, maximum=0,
                     count=0, stop_datetime=None, recurBasedOnCompletion=False, weekdays=None):
            self.unit, self.amount, self.sameWeekday = unit, amount, sameWeekday
            self.max, self.count = maximum, count
            self.stop_datetime = stop_datetime or DateTime()
            self.recurBasedOnCompletion = recurBasedOnCompletion
            self.weekdays = list(weekdays or ())

        def __eq__(self, other):
            if not isinstance(other, Recurrence):
                return False
            return {k:v for k,v in vars(self).items() if k != 'count'} == {k:v for k,v in vars(other).items() if k != 'count'}

    date = types.SimpleNamespace(DateTime=DateTime, TimeDelta=TimeDelta, Recurrence=Recurrence,
                                 Now=lambda: DateTime.fromDateTime(datetime.datetime.now()),
                                 LastDayOfCurrentMonth=lambda: datetime.date(2026, 12, 31))
    for name in ('taskcoachlib', 'taskcoachlib.domain', 'taskcoachlib.guitk', 'taskcoachlib.i18n'):
        sys.modules[name] = types.ModuleType(name)
    sys.modules['taskcoachlib.domain'].date = date
    sys.modules['taskcoachlib.i18n']._ = lambda s:s
    sys.modules['taskcoachlib.guitk'].artprovidertk = types.SimpleNamespace(
        chooseableItemImages={'':'No icon','a':'Alpha','b':'Beta'}, getIcon=lambda *a: None)
    spec = importlib.util.spec_from_file_location('entrytk', pathlib.Path(__file__).with_name('entrytk.py'))
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
else:
    from taskcoachlib.domain import date
    from taskcoachlib.guitk.dialog import entrytk as entry


class Task:
    """Double de tâche minimal pour tester la sélection, non la persistance."""
    def __init__(self, label, children=(), deleted=False):
        self.label, self._children, self.deleted = label, children, deleted

    def subject(self):
        return self.label

    def children(self):
        return self._children

    def isDeleted(self):
        return self.deleted


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('1000x400')

    def tearDown(self):
        self.root.destroy()

    def widget(self, cls, *args, **kwargs):
        widget = cls(self.root, *args, **kwargs)
        widget.pack(fill='x')
        self.root.update()
        events = []
        widget.bind(widget.ValueChangedEventType, lambda e:events.append(e.widget), add='+')
        return widget, events

    def test_datetime_sentinel_and_precision(self):
        w, events = self.widget(entry.DateTimeEntry)
        self.assertEqual(date.DateTime(), w.GetValue())
        initial = date.DateTime(2026, 1, 2, 10, 30, 45, 123)
        w.SetValue(initial)
        self.assertIsInstance(w.GetValue(), date.DateTime)
        self.assertEqual(initial, w.GetValue())
        w.on_entry_changed()
        self.assertEqual([], events)
        w.entry_var.set('03/01/2026 10:30')
        w.on_entry_changed(); w.on_entry_changed()
        self.assertEqual(date.DateTime(2026,1,3,10,30), w.GetValue())
        self.assertEqual([w], events)

    def test_datetime_required_invalid(self):
        w, events = self.widget(entry.DateTimeEntry, noneAllowed=False)
        with self.assertRaises(ValueError):
            w.GetValue()
        w.entry_var.set('31/02/2026 10:00')
        w.on_entry_changed()
        self.assertTrue(w.entry.instate(['invalid']))
        self.assertEqual([], events)

    def test_end_of_day(self):
        w, events = self.widget(entry.DateTimeEntry, adjustEndOfDay=True)
        w.entry_var.set('01/01/2026 23:59')
        w.on_entry_changed()
        self.assertEqual(date.DateTime(2026,1,1,23,59,59,999999), w.GetValue())
        self.assertEqual([w], events)

    def test_relative_date(self):
        w, events = self.widget(entry.DateTimeEntry, showRelative=True)
        self.assertEqual('disabled', str(w._relative_button.cget('state')))
        w.SetRelativeChoicesStart(date.DateTime(2026,1,1,23,30))
        w.LoadChoices('15,30,60')
        w.applyRelative(2, 3600)
        self.assertEqual(date.DateTime(2026,1,2,1,30), w.GetValue())
        self.assertEqual([w], events)
        w.HideRelativeButton()
        self.assertFalse(w._relative_button.winfo_ismapped())

    def test_suggested_date(self):
        w, events = self.widget(entry.DateTimeEntry, suggestedDateTime=date.DateTime(2026,1,2))
        self.assertEqual(date.DateTime(), w.GetValue())
        self.assertEqual(date.DateTime(2026,1,2), w._suggestion())
        self.assertEqual([], events)

    def test_date_dialog_calendar_and_cancel(self):
        w, events = self.widget(entry.DateTimeEntry, initialDateTime=date.DateTime(2026,1,2,10,30))
        def pick():
            dialog = next(c for c in w.winfo_children() if isinstance(c, entry._DateDialog))
            dialog._move_month(1)
            dialog._select_day(10)
            dialog.ok()
        self.root.after(30, pick)
        w.show_datetime_picker()
        self.assertEqual(date.DateTime(2026,2,10,10,30), w.GetValue())
        self.assertEqual([w], events)
        def cancel():
            dialog = next(c for c in w.winfo_children() if isinstance(c, entry._DateDialog))
            dialog.cancel()
        self.root.after(30, cancel)
        w.show_datetime_picker()
        self.assertEqual([w], events)

    def test_font_dialog_cancel_and_validation(self):
        w, events = self.widget(entry.FontEntry)
        def choose():
            dialog = next(c for c in w.winfo_children() if isinstance(c, entry._FontDialog))
            dialog.size.set('17')
            dialog.bold.set(True)
            dialog.ok()
        self.root.after(30, choose)
        w._fontPicker.invoke()
        self.assertIsInstance(w.GetValue(), tkfont.Font)
        self.assertEqual(17, w.GetValue().cget('size'))
        self.assertEqual('bold', w.GetValue().cget('weight'))
        self.assertEqual([w], events)
        def cancel():
            dialog = next(c for c in w.winfo_children() if isinstance(c, entry._FontDialog))
            dialog.cancel()
        self.root.after(30, cancel)
        w._fontPicker.invoke()
        self.assertEqual([w], events)

    def test_duration_negative_and_readonly(self):
        value = date.TimeDelta(hours=-49, seconds=-2, microseconds=-123)
        w, events = self.widget(entry.TimeDeltaEntry, value, readonly=True)
        self.assertEqual(value, w.GetValue())
        self.assertTrue(w._entry.instate(['disabled']))
        w.SetValue(date.TimeDelta(hours=55))
        self.assertEqual('55:00:00', w._variable.get())
        w.Enable()
        self.assertTrue(w._entry.instate(['disabled']))
        self.assertEqual([], events)

    def test_duration_edit(self):
        w, events = self.widget(entry.TimeDeltaEntry)
        w._variable.set('-30:12:07')
        w._changed(); w._changed()
        self.assertEqual(date.TimeDelta(hours=-30, minutes=-12, seconds=-7), w.GetValue())
        w._variable.set('1:90:00')
        w._changed()
        self.assertEqual([w], events)
        self.assertTrue(w._entry.instate(['invalid']))

    def test_amount_validation(self):
        w, events = self.widget(entry.AmountEntry, minValue=0)
        for value in ('nan', 'inf', '-1', ''):
            w._variable.set(value)
            w._changed()
            with self.assertRaises(ValueError):
                w.GetValue()
        w._variable.set('1,25'); w._changed(); w._changed()
        self.assertEqual(1.25, w.GetValue())
        self.assertEqual([w], events)
        w.Disable(); w.SetValue(5.5)
        self.assertEqual(5.5, w.GetValue())
        self.assertEqual([w], events)

    def test_percentage_no_duplicate_or_delayed_event(self):
        w, events = self.widget(entry.PercentageEntry, 30)
        w.SetValue(55); self.root.update()
        self.assertEqual([], events)
        self.assertEqual(55, w._slider.get())
        w._variable.set('60'); w.on_spin(); w.on_spin(); self.root.update()
        self.assertEqual([w], events)
        self.assertEqual(60, w._slider.get())
        w._slider.set(80); self.root.update()
        self.assertEqual(80, w.GetValue())
        self.assertEqual([w,w], events)
        with self.assertRaises(ValueError):
            w.SetValue(101)

    def test_font_inheritance_and_colors(self):
        w, events = self.widget(entry.FontEntry)
        font = tkfont.Font(root=self.root, family='Helvetica', size=14)
        w.setEffectiveFont(font)
        self.assertIsNone(w.GetValue())
        w.SetColor((1,2,3)); w.SetBgColor((4,5,6)); self.root.update()
        self.assertEqual((1,2,3), w.GetColor())
        self.assertEqual((4,5,6), w.GetBgColor())
        self.assertEqual([], events)
        w._fontCheckBox.invoke(); self.assertIsNotNone(w.GetValue())
        w._fontCheckBox.invoke(); self.assertIsNone(w.GetValue())
        self.assertEqual([w,w], events)

    def test_color_inheritance_and_cancel(self):
        w, events = self.widget(entry.ColorEntry, None, (255,255,255))
        w.setEffectiveColor((20,30,40))
        self.assertIsNone(w.GetValue())
        self.assertEqual('#141e28', w._colorPicker.currentColor)
        w._colorCheckBox.invoke(); self.assertEqual((20,30,40), w.GetValue())
        w._colorCheckBox.invoke(); self.assertIsNone(w.GetValue())
        with patch.object(entry.colorchooser,'askcolor',return_value=(None,None)):
            w.onColorPicked()
        self.assertEqual([w,w], events)
        w.SetValue((1,2,3,255)); self.assertEqual((1,2,3,255),w.GetValue())

    def test_icon_exclusion_and_unknown(self):
        from taskcoachlib.guitk import artprovidertk
        with patch.object(artprovidertk, 'chooseableItemImages', {'':'No icon','a':'Same','b':'Same','c':'Other'}), patch.object(artprovidertk, 'getIcon', return_value=None):
            w, events = self.widget(entry.IconEntry,'c',excluded_icons=['c'])
            self.assertEqual('c',w.GetValue())
            self.assertNotIn('c',[v for v,_ in w._choices])
            w._combo.current(2); w.onIconPicked()
            self.assertEqual('b',w.GetValue())
            w.SetValue(None); self.assertEqual('',w.GetValue())
            self.assertEqual([w],events)

    def test_choice_duplicate_labels(self):
        w, events = self.widget(entry.ChoiceEntry, [(False,'Same'),(True,'Same'),(None,'Default')],None)
        self.assertIsNone(w.GetValue())
        w._combo.current(1); w.onChoice(); w.onChoice()
        self.assertIs(w.GetValue(),True)
        self.assertEqual([w],events)
        w.SetValue(False); self.assertIs(w.GetValue(),False)
        w.Disable(); w.SetValue(None); self.assertIsNone(w.GetValue())
        self.assertEqual([w],events)

    def test_task_homonyms_deleted_and_none(self):
        a,b,c = Task('Same'),Task('Same'),Task('Deleted',deleted=True)
        w, events = self.widget(entry.TaskEntry,[a,b,c])
        self.assertIsNone(w.GetValue())
        w._combo.current(1); w.onTaskSelected()
        self.assertIs(w.GetValue(),b)
        w.SetValue(c); self.assertIsNone(w.GetValue())
        self.assertEqual([w],events)

    def test_recurrence_roundtrip(self):
        rule = date.Recurrence(unit='weekly',amount=2,maximum=12,count=5,weekdays=[0,3],
                               stop_datetime=date.DateTime(2027,1,2,3,4,5),recurBasedOnCompletion=True)
        w, events = self.widget(entry.RecurrenceEntry,rule,None)
        self.assertEqual(rule,w.GetValue()); self.assertEqual(5,w.GetValue().count)
        self.assertEqual(5,len(w.getSubPanels()))
        w._amount.set('3'); w.onRecurrenceEdited(); w.onRecurrenceEdited()
        self.assertEqual(3,w.GetValue().amount); self.assertEqual(5,w.GetValue().count)
        self.assertEqual([w],events)
        w.SetValue(rule); self.assertEqual([w],events)
        w.Disable(); self.assertEqual('disabled',str(w._period.cget('state')))
        w.Enable(); self.assertEqual('readonly',str(w._period.cget('state')))

    def test_recurrence_invalid_and_inactive(self):
        w, events = self.widget(entry.RecurrenceEntry,date.Recurrence(unit='daily'))
        w._amount.set('0'); w.onRecurrenceEdited()
        with self.assertRaises(ValueError): w.GetValue()
        self.assertEqual([],events)
        w._period.current(0); w.onRecurrencePeriodEdited()
        self.assertEqual('',w.GetValue().unit)
        self.assertEqual([w],events)
        self.assertTrue(w._frequency.instate(['disabled']))


if __name__ == '__main__':
    unittest.main()
