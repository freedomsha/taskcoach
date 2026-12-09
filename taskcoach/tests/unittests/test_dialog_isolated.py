"""Tests Tk réels avec doubles de dépendances, dans un processus isolé.

Exécution : xvfb-run -a python tests/test_dialog_isolated.py
Ne pas importer dans la suite générale de TaskCoach : installe des modules factices.
"""
import datetime as dt
import importlib
import sys
import types
import unittest
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1] / 'guitk' / 'dialog'

def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m

class Bus:
    def __init__(self): self.listeners = {}
    def subscribe(self, callback, topic): self.listeners.setdefault(topic, []).append(callback)
    def unsubscribe(self, callback, topic): self.listeners[topic].remove(callback)
    def send(self, topic, **kwargs):
        for callback in list(self.listeners.get(topic, [])): callback(**kwargs)

class Publisher:
    def registerObserver(self, *args, **kwargs): pass
    def removeObserver(self, *args, **kwargs): pass

class Observer:
    def __init__(self, *args, **kwargs): super().__init__(*args, **kwargs)
    def registerObserver(self, *args, **kwargs): pass
    def removeInstance(self): pass

class DateTime(dt.datetime):
    def __new__(cls, *args, **kwargs):
        if not args and not kwargs: args = (9999,12,31,23,59,59,999999)
        return super().__new__(cls, *args, **kwargs)
    @classmethod
    def fromDateTime(cls, d): return cls(d.year,d.month,d.day,d.hour,d.minute,d.second,d.microsecond)

class Recurrence:
    def __init__(self, unit='', amount=1, sameWeekday=False, maximum=0, count=0, stop_datetime=None, recurBasedOnCompletion=False, weekdays=None):
        self.unit,self.amount,self.sameWeekday,self.max,self.count=unit,amount,sameWeekday,maximum,count
        self.stop_datetime=stop_datetime or DateTime(); self.recurBasedOnCompletion=recurBasedOnCompletion; self.weekdays=weekdays or []

class Panel(ttk.Frame):
    def __init__(self,parent,orientation=None,**kwargs): super().__init__(parent,**kwargs)
    def add(self,w,**kwargs): w.pack(side='left',**kwargs)
    def fit(self): pass

class Manifest:
    restored=[]
    def __init__(self, settings): pass
    def listFiles(self): return ['/tmp/example.tsk']
    def listBackups(self, filename): return [DateTime(2026,1,1)]
    def restoreFile(self,*args): self.restored.append(args)

bus=Bus()
module('pubsub',pub=bus)
module('taskcoachlib',__path__=[])
module('taskcoachlib.i18n',_=lambda s:s)
module('taskcoachlib.patterns',Observer=Observer,Publisher=Publisher)
module('taskcoachlib.domain',__path__=[])
module('taskcoachlib.domain.date',DateTime=DateTime,TimeDelta=dt.timedelta,Recurrence=Recurrence,Now=lambda:DateTime(2026,1,1))
for n in ('task','note','attachment'): module('taskcoachlib.domain.'+n)
for n in ('meta','command','operating_system'): module('taskcoachlib.'+n)
module('taskcoachlib.render',dateTime=lambda value,**kwargs:str(value))
module('taskcoachlib.widgetstk',__path__=[])
module('taskcoachlib.widgetstk.paneltk',FrameWithBoxSizer=Panel)
for n in ('maskedtk','spinctrltk','fontpickertk'): module('taskcoachlib.widgetstk.'+n)
module('taskcoachlib.guitk',__path__=[])
module('taskcoachlib.guitk.artprovidertk',chooseableItemImages={'test':'Test'})
module('taskcoachlib.guitk.dialog',__path__=[str(BASE)])
module('taskcoachlib.persistence',__path__=[])
module('taskcoachlib.persistence.autobackup',BackupManifest=Manifest)
entry=importlib.import_module('taskcoachlib.guitk.dialog.entrytk')
sync=importlib.import_module('taskcoachlib.guitk.dialog.attributesynctk')
backup=importlib.import_module('taskcoachlib.guitk.dialog.backupmanagertk')

class Item:
    def __init__(self): self.value='before'
    def subject(self): return self.value

class Edit:
    calls=[]
    def __init__(self, owner, items, newValue): self.items,self.value=items,newValue
    def do(self):
        self.calls.append(self.value)
        for item in self.items:
            item.value=self.value
            bus.send('pubsub.subject',newValue=self.value,sender=item)

class Tests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk(); self.root.geometry('600x300'); self.root.update(); bus.listeners.clear(); Edit.calls.clear(); Manifest.restored.clear()
    def tearDown(self): self.root.destroy()
    def test_one_command_and_cleanup(self):
        w=ttk.Entry(self.root); w.pack(); w.insert(0,'before'); self.root.update()
        item=Item(); other=[]
        w.bind('<<Edit>>',lambda e:other.append(True))
        s=sync.AttributeSync('subject',w,item.value,[item],Edit,'<<Edit>>','pubsub.subject')
        w.delete(0,'end'); w.insert(0,'after'); w.event_generate('<<Edit>>'); self.root.update()
        self.assertEqual(Edit.calls,['after']); self.assertEqual(other,[True]); self.assertEqual(item.value,'after')
        bus.send('pubsub.subject',newValue='external',sender=item)
        self.assertEqual(w.get(),'external'); self.assertEqual(Edit.calls,['after'])
        w.destroy(); self.assertEqual(bus.listeners['pubsub.subject'],[])
    def test_date_empty(self):
        w=entry.DateTimeEntry(self.root); self.assertEqual(w.GetValue(),DateTime()); self.assertEqual(w.entry_var.get(),'')
    def test_date_parse(self):
        w=entry.DateTimeEntry(self.root); w.entry_var.set('09/12/2026 14:15'); self.assertEqual(w.GetValue(),DateTime(2026,12,9,14,15))
        w.entry_var.set('31/02/2026 14:15'); self.assertRaises(ValueError,w.GetValue)
    def test_duration(self):
        w=entry.TimeDeltaEntry(self.root,dt.timedelta(hours=-27,minutes=-12)); self.assertEqual(w.GetValue(),dt.timedelta(hours=-27,minutes=-12))
        w.SetValue(dt.timedelta(hours=49)); self.assertEqual(w.GetValue(),dt.timedelta(hours=49))
    def test_amount(self):
        w=entry.AmountEntry(self.root,12.25); self.assertEqual(w.GetValue(),12.25); w.SetValue(float('nan')); self.assertRaises(ValueError,w.GetValue)
    def test_percentage(self):
        w=entry.PercentageEntry(self.root,34); self.assertEqual(w.GetValue(),34); w._variable.set('oops'); w.on_slider_scroll('50'); self.assertEqual(w.GetValue(),50)
    def test_choice(self):
        w=entry.ChoiceEntry(self.root,[(None,'Default'),(True,'Yes'),(False,'No')],False); self.assertIs(w.GetValue(),False); w.SetValue(None); self.assertIsNone(w.GetValue())
    def test_recurrence(self):
        w=entry.RecurrenceEntry(self.root,Recurrence('weekly',2,maximum=8,count=3,weekdays=[1,4]),None); r=w.GetValue(); self.assertEqual((r.unit,r.amount,r.max,r.count,r.weekdays),('weekly',2,8,3,[1,4]))
    def test_color_checkbox(self):
        w=entry.ColorEntry(self.root,None,'#123456'); w._color_use_variable.set(True); w.onChecked(); self.assertEqual(w.GetValue(),(18,52,86))
    def test_backup_cancel(self):
        d=backup.BackupManagerDialog(self.root,None,'/tmp/example.tsk'); self.root.update(); self.assertIsNone(d.restoredFilename()); d.on_close(); self.assertEqual(d.showModal(),'Cancel'); self.assertEqual(Manifest.restored,[])
    def test_backup_restore(self):
        d=backup.BackupManagerDialog(self.root,None,'/tmp/example.tsk'); self.root.update(); tree=d._BackupManagerDialog__backups; tree.selection_set(tree.get_children()[0]); d._OnSelectBackup()
        with patch.object(backup.filedialog,'asksaveasfilename',return_value='/tmp/restored.tsk'): d._OnRestore()
        self.assertEqual(d.restoredFilename(),'/tmp/restored.tsk'); self.assertEqual(d.showModal(),'OK'); self.assertEqual(len(Manifest.restored),1)
    def test_editor_import_without_viewers(self):
        e=importlib.import_module('taskcoachlib.guitk.dialog.editor'); self.assertTrue(hasattr(e,'AttachmentEditor')); self.assertNotIn('taskcoachlib.guitk.viewer.attachmenttk',sys.modules)

if __name__=='__main__': unittest.main(verbosity=2)
