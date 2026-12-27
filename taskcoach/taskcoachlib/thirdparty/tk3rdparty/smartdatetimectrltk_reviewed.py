#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tkinter implementation of Task Coach's smart date/time controls.

The public Get*/Set* methods and wx-style constructor keywords are retained where
practical. Tkinter change notifications use virtual events (<<DateChange>>,
<<TimeChange>>, <<DateTimeChange>>, <<DateTimeSpanChange>>).
"""
from __future__ import annotations

import calendar
import datetime as _dt
import re
import tkinter as tk
from tkinter import ttk


def defaultEncodingName():
    """Return the preferred system encoding (wx compatibility helper)."""
    import locale
    return locale.getpreferredencoding(False) or "utf-8"


def decodeSystemString(value):
    if isinstance(value, str):
        return value
    return value.decode(defaultEncodingName(), "replace")


def monthcalendarex(year, month, weeks=0):
    """Return calendar weeks as (year, month, day) tuples."""
    first, count = calendar.monthrange(year, month)
    start = _dt.date(year, month, 1)
    end = _dt.date(year, month, count)
    start -= _dt.timedelta(days=(start.weekday() - calendar.firstweekday()) % 7)
    end += _dt.timedelta(days=(7 + calendar.firstweekday() - end.weekday()) % 7)
    start -= _dt.timedelta(weeks=weeks)
    end += _dt.timedelta(weeks=weeks)
    result = []
    while start < end:
        result.append([(d.year, d.month, d.day)
                       for d in (start + _dt.timedelta(days=i) for i in range(7))])
        start += _dt.timedelta(days=7)
    return result


class _NullField:
    def __getattr__(self, _name):
        return self
    def __call__(self, *args, **kwargs):
        return self
    def GetValue(self):
        return 0


NullField = _NullField()


class FieldValueChangeEvent:
    """Small wx-like event payload, suitable for Tkinter virtual events."""
    def __init__(self, owner, newValue, *args, **kwargs):
        self._owner, self._value, self._vetoed = owner, newValue, False
    def GetEventObject(self):
        return self._owner
    def GetValue(self):
        return self._value
    def Veto(self):
        self._vetoed = True
    def IsVetoed(self):
        return self._vetoed
    def Clone(self):
        clone = type(self)(self._owner, self._value)
        if self._vetoed:
            clone.Veto()
        return clone


class DateChangeEvent(FieldValueChangeEvent): pass
class TimeChangeEvent(FieldValueChangeEvent): pass
class TimeNextDayEvent(FieldValueChangeEvent): pass
class TimePrevDayEvent(FieldValueChangeEvent): pass
class TimeChoicesChangedEvent(FieldValueChangeEvent): pass
class DateTimeChangeEvent(FieldValueChangeEvent): pass
class DateTimeSpanChangeEvent(FieldValueChangeEvent): pass
class EntryChoiceSelectedEvent(FieldValueChangeEvent):
    def __init__(self, owner, value, field=None, **kwargs):
        super().__init__(owner, value, **kwargs)
        self._field = field
    def GetField(self):
        return self._field


# wx event names retained as virtual-event strings for callers migrating gradually.
EVT_ENTRY_CHOICE_SELECTED = "<<EntryChoiceSelected>>"
EVT_DATE_CHANGE = "<<DateChange>>"
EVT_TIME_CHANGE = "<<TimeChange>>"
EVT_TIME_NEXT_DAY = "<<TimeNextDay>>"
EVT_TIME_PREV_DAY = "<<TimePrevDay>>"
EVT_TIME_CHOICES_CHANGE = "<<TimeChoicesChanged>>"
EVT_DATETIME_CHANGE = "<<DateTimeChange>>"
EVT_DATETIMESPAN_CHANGE = "<<DateTimeSpanChange>>"
EVT_POPUP_DISMISS = "<<PopupDismiss>>"


def Convert24To12(hour):
    hour = int(hour)
    return (hour % 12 or 12, 0 if hour < 12 else 1)


def Convert12To24(hour, ampm):
    hour = int(hour) % 12
    return hour + (12 if int(ampm) else 0)


def MaxDayOfMonth(year, month):
    return calendar.monthrange(int(year), int(month))[1]


class Entry(ttk.Entry):
    """Single-field Tk Entry with wx-compatible GetValue/SetValue names.

    `format` accepts a strptime/strftime format. Empty input maps to None.
    Validation deliberately happens on focus loss, allowing partial typing.
    """
    def __init__(self, master=None, format_string=None, **kwargs):
        fmt = kwargs.pop("format", format_string)
        if callable(fmt):
            sample = fmt(_dt.datetime.now())
            # Callable formatters are display-only; use their result as literal format.
            fmt = sample
        self.format_str = fmt or "%Y-%m-%d"
        self.value_var = tk.StringVar(master=master)
        self._callback = kwargs.pop("callback", None)
        self._last_valid = ""
        validate = kwargs.pop("validate", "focusout")
        vcmd = (master.register(self.validate_input), "%P") if master else None
        super().__init__(master, textvariable=self.value_var,
                         validate=validate,
                         validatecommand=vcmd if vcmd else "",
                         **kwargs)
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.bind("<Return>", self._on_return, add="+")

    def _parse_input(self, text):
        text = text.strip()
        return _dt.datetime.strptime(text, self.format_str) if text else None

    def validate_input(self, proposed):
        if proposed == "":
            return True
        # Focus-out validation must allow intermediate edits.
        if self.cget("validate") == "focusout":
            return True
        try:
            self._parse_input(proposed)
            return True
        except ValueError:
            return False

    def _on_focus_out(self, _event=None):
        text = self.get().strip()
        try:
            self._parse_input(text)
        except ValueError:
            self.bell()
            self.value_var.set(self._last_valid)
            return
        self._last_valid = text
        self._notify()

    def _on_return(self, _event=None):
        self._on_focus_out()
        return "break"

    def _notify(self):
        if self._callback:
            self._callback(self.GetValue())
        self.event_generate("<<EntryChanged>>", when="tail")

    def read_value(self):
        return self._parse_input(self.get())

    def SetValue(self, value, notify=False):
        if value is None:
            text = ""
        elif isinstance(value, str):
            text = value
        elif hasattr(value, "strftime"):
            text = value.strftime(self.format_str)
        else:
            raise TypeError("SetValue expects a date/time, string or None")
        # Validate before changing the displayed value.
        if text:
            self._parse_input(text)
        old = self.get()
        self.value_var.set(text)
        self._last_valid = text
        if notify and old != text:
            self._notify()

    def GetValue(self):
        try:
            return self.read_value()
        except (ValueError, TypeError):
            return None

    def Format(self):
        return self.get()

    def Cleanup(self):
        pass


class DateEntry(Entry):
    """Date entry; constructor accepts wx-style year/month/day/format."""
    def __init__(self, master=None, **kwargs):
        formatter = kwargs.pop("format", "%x")
        year = kwargs.pop("year", _dt.date.today().year)
        month = kwargs.pop("month", _dt.date.today().month)
        day = kwargs.pop("day", _dt.date.today().day)
        if callable(formatter):
            formatter = formatter(_dt.date(year, month, day))
        self._date_format = formatter
        super().__init__(master, format_string=formatter, **kwargs)
        self.SetDate(_dt.date(year, month, day))

    def GetDate(self):
        value = self.GetValue()
        return value.date() if isinstance(value, _dt.datetime) else value

    def SetDate(self, value, notify=False):
        if isinstance(value, _dt.datetime):
            value = value.date()
        if value is not None and not isinstance(value, _dt.date):
            raise TypeError("SetDate expects datetime.date or None")
        Entry.SetValue(self, value, notify=notify)
        if notify:
            self.event_generate(EVT_DATE_CHANGE, when="tail")

    def GetValue(self):
        value = super().GetValue()
        return value.date() if value is not None else None


class TimeEntry(Entry):
    """Time entry; retains the useful wx TimeEntry constructor options."""
    def __init__(self, master=None, **kwargs):
        formatter = kwargs.pop("format", "%H:%M:%S")
        hour = kwargs.pop("hour", 0)
        minute = kwargs.pop("minute", 0)
        second = kwargs.pop("second", 0)
        self.minuteDelta = kwargs.pop("minuteDelta", 10)
        self.secondDelta = kwargs.pop("secondDelta", 10)
        self.startHour = kwargs.pop("startHour", 0)
        self.endHour = kwargs.pop("endHour", 24)
        self.units = kwargs.pop("units", None)
        self._relative_start = None
        self._choices_enabled = False
        if callable(formatter):
            formatter = formatter(_dt.time(hour, minute, second))
        self._time_format = formatter
        super().__init__(master, format_string=formatter, **kwargs)
        self.SetTime(_dt.time(hour, minute, second))

    def GetTime(self):
        value = super().GetValue()
        return value.time() if value is not None else None

    def GetValue(self):
        return self.GetTime()

    def SetTime(self, value, notify=False):
        if isinstance(value, _dt.datetime):
            value = value.time()
        if value is not None and not isinstance(value, _dt.time):
            raise TypeError("SetTime expects datetime.time or None")
        Entry.SetValue(self, value, notify=notify)
        if notify:
            self.event_generate(EVT_TIME_CHANGE, when="tail")

    def SetDateTime(self, value, notify=False):
        self.SetTime(value, notify)

    def EnableChoices(self, enabled=True):
        self._choices_enabled = bool(enabled)

    def SetRelativeChoicesStart(self, start=None):
        self._relative_start = start

    def GetRelativeChoicesStart(self):
        return self._relative_start

    def LoadChoices(self, choices):
        self._choices = list(choices or [])

    def PopupRelativeChoices(self):
        menu = tk.Menu(self, tearoff=False)
        for label, value in getattr(self, "_choices", []):
            menu.add_command(label=label, command=lambda v=value: self.SetTime(v, True))
        if menu.index("end") is not None:
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        menu.destroy()

    def Format(self):
        return self.get()


class SmartDateTimeCtrl(ttk.Frame):
    """Composite date/time control with wx-compatible public methods."""
    def __init__(self, master=None, **kwargs):
        value = kwargs.pop("value", None)
        label = kwargs.pop("label", "")
        self.enableNone = kwargs.pop("enableNone", kwargs.pop("enable_none", False))
        self.dateFormat = kwargs.pop("dateFormat", kwargs.pop("date_format", "%x"))
        self.timeFormat = kwargs.pop("timeFormat", kwargs.pop("time_format", "%H:%M:%S"))
        self.showRelative = kwargs.pop("showRelative", False)
        self.startHour = kwargs.pop("startHour", 0)
        self.endHour = kwargs.pop("endHour", 24)
        self.minuteDelta = kwargs.pop("minuteDelta", 10)
        self.secondDelta = kwargs.pop("secondDelta", 10)
        self.units = kwargs.pop("units", None)
        self.callback = kwargs.pop("callback", None)
        self.show_date = kwargs.pop("show_date", True)
        self.show_time = kwargs.pop("show_time", True)
        super().__init__(master, **kwargs)
        self._value = value
        self._label_width = 0
        self._relative_enabled = False
        self._updating = False
        self._label = ttk.Label(self, text=label) if label else None
        if self._label:
            self._label.grid(row=0, column=0, padx=3, sticky="w")
        col = 1 if self._label else 0
        self.dateCtrl = DateEntry(self, format=self.dateFormat) if self.show_date else None
        self.timeCtrl = TimeEntry(self, format=self.timeFormat, startHour=self.startHour,
                                  endHour=self.endHour, minuteDelta=self.minuteDelta,
                                  secondDelta=self.secondDelta, units=self.units) if self.show_time else None
        self.__dateCtrl, self.__timeCtrl = self.dateCtrl, self.timeCtrl
        if self.dateCtrl:
            self.dateCtrl.grid(row=0, column=col, padx=3, sticky="w")
            col += 1
        if self.timeCtrl:
            self.timeCtrl.grid(row=0, column=col, padx=3, sticky="w")
            col += 1
        self.checkbox_var = tk.BooleanVar(self, value=self.enableNone and value is None)
        self.time_checkbox_var = tk.BooleanVar(self, value=self.show_time)
        self.__checkbox = ttk.Checkbutton(self, text=label or "",
                    variable=self.checkbox_var, command=self.OnToggleNone) if self.enableNone else None
        if self.__checkbox:
            self.__checkbox.grid(row=0, column=col, padx=3)
            col += 1
        self.time_checkbox = ttk.Checkbutton(self, text="Include Time",
                    variable=self.time_checkbox_var, command=self.on_checkbox_toggle) if self.show_date and self.show_time else None
        if self.time_checkbox:
            self.time_checkbox.grid(row=0, column=col, padx=3)
        if self.showRelative:
            self.relative_button = ttk.Button(self, text="…", width=3,
                                              command=self.__OnPopupRelativeChoices)
            self.relative_button.grid(row=0, column=col + 3, padx=2)
            self.relative_button.state(["disabled"])
        else:
            self.relative_button = None
        if self.dateCtrl:
            self.dateCtrl.bind(EVT_DATE_CHANGE, self.OnDateChange, add="+")
        if self.timeCtrl:
            self.timeCtrl.bind(EVT_TIME_CHANGE, self.OnTimeChange, add="+")
        if value is not None:
            self.SetDateTime(value)
        else:
            now = _dt.datetime.now().replace(microsecond=0)
            self.SetDateTime(now)
        self._sync_enabled()

    def _sync_enabled(self):
        enabled = not (self.enableNone and self.checkbox_var.get())
        state = "normal" if enabled else "disabled"
        for widget in (self.dateCtrl, self.timeCtrl):
            if widget is not None:
                widget.configure(state=state)
        if self.timeCtrl is not None:
            if self.time_checkbox_var.get() and enabled:
                self.timeCtrl.grid()
            else:
                self.timeCtrl.grid_remove()

    def on_checkbox_toggle(self):
        self._sync_enabled()
        self.event_generate(EVT_DATETIME_CHANGE, when="tail")

    def OnToggleNone(self, _event=None):
        self.on_checkbox_toggle()

    def GetDateTime(self):
        if self.enableNone and self.checkbox_var.get():
            return None
        date = self.dateCtrl.GetDate() if self.dateCtrl else None
        include_time = self.timeCtrl is not None and self.time_checkbox_var.get()
        time = self.timeCtrl.GetTime() if include_time else None
        if date and time:
            return _dt.datetime.combine(date, time)
        if date:
            return date
        if time:
            return time
        return None

    def GetValue(self):
        return self.GetDateTime()

    def SetDateTime(self, value, notify=False):
        if value is not None and isinstance(value, _dt.date) and not isinstance(value, _dt.datetime):
            value = _dt.datetime.combine(value, _dt.time())
        if value is not None and not isinstance(value, (_dt.datetime, _dt.time)):
            raise TypeError("SetDateTime expects datetime, date, time or None")
        self._updating = True
        try:
            if value is None:
                if self.enableNone:
                    self.checkbox_var.set(True)
                value = _dt.datetime.now().replace(microsecond=0)
            else:
                if self.enableNone:
                    self.checkbox_var.set(False)
            if self.dateCtrl:
                date_value = value.date() if isinstance(value, _dt.datetime) else _dt.date.today()
                self.dateCtrl.SetDate(date_value)
            if self.timeCtrl:
                time_value = value.time() if isinstance(value, _dt.datetime) else value
                self.timeCtrl.SetTime(time_value.replace(microsecond=0))
                self.time_checkbox_var.set(True)
            self._value = value
            self._sync_enabled()
        finally:
            self._updating = False
        if notify:
            self.event_generate(EVT_DATETIME_CHANGE, when="tail")
            if self.callback:
                self.callback(self.GetDateTime())

    def SetValue(self, value, notify=False):
        self.SetDateTime(value, notify)

    def Enable(self, enabled=True):
        state = "normal" if enabled else "disabled"
        for widget in (self.dateCtrl, self.timeCtrl, self.__checkbox, self.relative_button):
            if widget is not None:
                try:
                    widget.configure(state=state)
                except tk.TclError:
                    pass

    def HandleKey(self, event):
        return False

    def Cleanup(self):
        for widget in (self.dateCtrl, self.timeCtrl):
            widget.Cleanup()

    def GetLabelWidth(self):
        return self._label_width

    def SetLabelWidth(self, width):
        self._label_width = int(width)
        if self._label:
            self._label.configure(width=self._label_width)

    def EnableChoices(self, enabled=True):
        self._relative_enabled = bool(enabled)
        if self.relative_button:
            self.relative_button.state(["!disabled"] if enabled else ["disabled"])
        self.timeCtrl.EnableChoices(enabled)

    def SetRelativeChoicesStart(self, start=None):
        self.timeCtrl.SetRelativeChoicesStart(start)

    def LoadChoices(self, choices):
        self.timeCtrl.LoadChoices(choices)

    def HideRelativeButton(self):
        if self.relative_button:
            self.relative_button.grid_remove()

    def __OnPopupRelativeChoices(self):
        self.timeCtrl.PopupRelativeChoices()

    def OnDateChange(self, _event=None):
        self._emit_change(EVT_DATETIME_CHANGE)

    def OnTimeChange(self, _event=None):
        self._emit_change(EVT_DATETIME_CHANGE)

    def _emit_change(self, sequence):
        if self._updating:
            return
        value = self.GetDateTime()
        self.event_generate(sequence, when="tail")
        if self.callback:
            self.callback(value)

    def OnNextDay(self, event):
        delta = event.GetValue() if hasattr(event, "GetValue") else _dt.time()
        current = self.GetDateTime()
        if current:
            self.SetDateTime(_dt.datetime.combine(current.date(), delta) + _dt.timedelta(days=1), True)

    def OnPrevDay(self, event):
        delta = event.GetValue() if hasattr(event, "GetValue") else _dt.time()
        current = self.GetDateTime()
        if current:
            self.SetDateTime(_dt.datetime.combine(current.date(), delta) - _dt.timedelta(days=1), True)


class DateTimeSpanCtrl:
    """Synchronizes two SmartDateTimeCtrl instances and enforces minSpan."""
    def __init__(self, ctrlStart, ctrlEnd, minSpan=None):
        self._start, self._end, self._min_span = ctrlStart, ctrlEnd, minSpan
        self._start.EnableChoices()
        self._end.EnableChoices()
        self._end.SetRelativeChoicesStart(self._start.GetDateTime())
        self._start.bind(EVT_DATETIME_CHANGE, self.OnStartChange, add="+")
        self._end.bind(EVT_DATETIME_CHANGE, self.OnEndChange, add="+")
        width = max(self._start.GetLabelWidth(), self._end.GetLabelWidth())
        self._start.SetLabelWidth(width)
        self._end.SetLabelWidth(width)

    def _notify(self, value):
        self._start.event_generate(EVT_DATETIMESPAN_CHANGE, when="tail")
        self._end.event_generate(EVT_DATETIMESPAN_CHANGE, when="tail")

    def OnStartChange(self, _event=None):
        start, end = self._start.GetDateTime(), self._end.GetDateTime()
        if start is not None and end is not None and self._min_span is not None:
            if end - start < self._min_span:
                self._end.SetDateTime(start + self._min_span)
                end = self._end.GetDateTime()
        self._end.SetRelativeChoicesStart(start)
        self._notify((start, end))

    def OnEndChange(self, _event=None):
        start, end = self._start.GetDateTime(), self._end.GetDateTime()
        if start is not None and end is not None and self._min_span is not None:
            if end - start < self._min_span:
                self._end.SetDateTime(start + self._min_span)
                end = self._end.GetDateTime()
        self._notify((start, end))


if __name__ == "__main__":
    root = tk.Tk()
    root.title("SmartDateTimeCtrl — Tkinter")
    ctrl = SmartDateTimeCtrl(root, label="Date :", enableNone=True,
                             showRelative=True, value=_dt.datetime.now())
    ctrl.pack(padx=12, pady=12)
    ctrl.bind(EVT_DATETIME_CHANGE, lambda _e: print("Changed:", ctrl.GetDateTime()))
    ttk.Button(root, text="Afficher la valeur", command=lambda: print(ctrl.GetDateTime())).pack(pady=8)
    root.mainloop()
