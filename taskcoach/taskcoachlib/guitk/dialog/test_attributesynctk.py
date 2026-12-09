"""Tests autonomes du synchroniseur avec de vrais widgets Tk et deux bus simulés.

Exécution : python -m unittest -v test_attributesynctk
Sous Linux sans écran : xvfb-run -a python -m unittest -v test_attributesynctk
Le module attributesynctk.py doit être dans le même dossier que ce test.
"""
import importlib.util
import sys
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class Bus:
    """Bus synchrone minimal imitant les deux interfaces du projet."""
    def __init__(self):
        self.listeners = []

    def subscribe(self, callback, topic):
        self.listeners.append((callback, topic, None))

    def unsubscribe(self, callback, topic):
        self.listeners.remove((callback, topic, None))

    def registerObserver(self, callback, eventType, eventSource=None):
        self.listeners.append((callback, eventType, eventSource))

    def removeObserver(self, callback, eventType, eventSource=None):
        self.listeners.remove((callback, eventType, eventSource))

    def send(self, topic, sender, value):
        for callback, name, source in list(self.listeners):
            if name == topic:
                if source is None:
                    callback(newValue=value, sender=sender)
                elif source is sender:
                    callback(object())


pub, legacy = Bus(), Bus()
spec = importlib.util.spec_from_file_location('attributesynctk_under_test',
                                              Path(__file__).with_name('attributesynctk.py'))
module = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'pubsub': SimpleNamespace(pub=pub),
                            'taskcoachlib': SimpleNamespace(patterns=SimpleNamespace(Publisher=lambda: legacy))}):
    spec.loader.exec_module(module)


class Item:
    def __init__(self, value):
        self.value = value

    def subject(self):
        return self.value


class TypedEntry(ttk.Frame):
    """Contrôle typé qui génère aussi un événement lors d'une écriture."""
    def __init__(self, parent, value):
        super().__init__(parent)
        self.value = value
        self.color = None

    def GetValue(self):
        return self.value

    def SetValue(self, value):
        self.value = value
        self.event_generate('<<Edited>>', when='tail')

    def GetColor(self):
        return self.color

    def SetColor(self, value):
        self.color = value
        self.event_generate('<<Edited>>', when='tail')


class AttributeSyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f'Affichage Tk indisponible : {exc}')
        cls.root.geometry('300x200')
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        pub.listeners.clear()
        legacy.listeners.clear()
        self.commands = []
        self.callbacks = []
        self.syncs = []
        self.item = Item('old')
        self.topic = 'pubsub.subject'
        self.normalize = lambda v: v
        self.allowed = True
        self.fail = False
        self.command_options = []
        case = self

        class Command:
            def __init__(self, owner, items, newValue, **kwargs):
                self.items, self.value = items, newValue
                case.command_options.append(kwargs)

            def canDo(self):
                return case.allowed

            def do(self):
                case.commands.append(self.value)
                for item in self.items:
                    item.value = case.normalize(self.value)
                    bus = pub if case.topic.startswith('pubsub') else legacy
                    bus.send(case.topic, item, item.value)
                if case.fail:
                    raise RuntimeError('commande en échec après mutation')

        self.command = Command

    def tearDown(self):
        for sync in self.syncs:
            sync.close()
        for child in self.root.winfo_children():
            child.destroy()
        self.root.update()

    def make(self, widget=None, value='old', items=None, cls=module.AttributeSync, **kwargs):
        if widget is None:
            widget = ttk.Entry(self.root)
            widget.insert(0, '' if value is None else str(value))
        widget.pack()
        self.root.update()
        sync = cls('subject', widget, value, [self.item] if items is None else items,
                   self.command, event_name=('<<Edited>>', '<FocusOut>'),
                   domain_event_type=self.topic, callback=self.callbacks.append, **kwargs)
        self.syncs.append(sync)
        return sync, widget

    def test_edit_once_and_options(self):
        sync, widget = self.make(keep_delta=True)
        sync.setValue('new')
        sync.onAttributeEdited()
        sync.onAttributeEdited()
        self.assertEqual(self.commands, ['new'])
        self.assertEqual(self.callbacks, ['new'])
        self.assertEqual(self.command_options, [{'keep_delta': True}])

    def test_external_change_and_undo(self):
        sync, widget = self.make()
        for value in ('new', 'old', 'new'):
            self.item.value = value
            pub.send(self.topic, self.item, value)
            self.assertEqual(widget.get(), value)
        pub.send(self.topic, Item('other'), 'foreign')
        self.assertEqual(widget.get(), 'new')
        self.assertEqual(self.commands, [])
        self.assertEqual(self.callbacks, ['new', 'old', 'new'])

    def test_legacy_shared_event(self):
        self.topic = 'appearance'
        sync, widget = self.make()
        self.item.value = 'changed'
        legacy.send(self.topic, self.item, None)
        self.assertEqual(widget.get(), 'changed')
        sync.close()
        self.assertEqual(legacy.listeners, [])

    def test_normalization_and_queued_event(self):
        self.normalize = str.strip
        sync, widget = self.make(TypedEntry(self.root, 'old'))
        widget.SetValue(' new ')
        self.root.update()
        self.assertEqual(self.commands, [' new '])
        self.assertEqual(widget.GetValue(), 'new')
        self.assertEqual(self.callbacks, ['new'])

    def test_normalization_no_effect(self):
        self.normalize = str.strip
        sync, widget = self.make()
        sync.setValue(' old ')
        sync.onAttributeEdited()
        self.assertEqual(widget.get(), 'old')
        self.assertEqual(self.callbacks, [])

    def test_none_display_does_not_create_command(self):
        self.item.value = None
        sync, widget = self.make(value=None)
        sync.onAttributeEdited()
        self.assertEqual(self.commands, [])
        sync.setValue('new')
        sync.onAttributeEdited()
        self.assertEqual(self.commands, ['new'])

    def test_multiple_selection(self):
        other = Item('second')
        sync, widget = self.make(value='summary', items=[self.item, other])
        sync.onAttributeEdited()
        self.assertEqual(pub.listeners, [])
        sync.setValue('both')
        sync.onAttributeEdited()
        self.assertEqual([self.item.value, other.value], ['both', 'both'])
        self.assertEqual(self.commands, ['both'])

    def test_empty_selection(self):
        sync, widget = self.make(items=[])
        sync.setValue('new')
        sync.onAttributeEdited()
        self.assertEqual(self.commands, [])
        self.assertEqual(pub.listeners, [])

    def test_invalid_integer_then_valid(self):
        self.item.value = 3
        sync, widget = self.make(value=3)
        sync.setValue('invalid')
        sync.onAttributeEdited()
        self.assertEqual(self.commands, [])
        sync.setValue('4')
        sync.onAttributeEdited()
        self.assertEqual(self.commands, [4])

    def test_refused_command(self):
        self.allowed = False
        sync, widget = self.make()
        sync.setValue('new')
        sync.onAttributeEdited()
        self.assertEqual(widget.get(), 'old')
        self.assertEqual(self.commands, [])
        self.assertEqual(self.callbacks, [])

    def test_failed_command_reloads_actual_domain(self):
        self.fail = True
        sync, widget = self.make()
        sync.setValue('new')
        with self.assertLogs(module.log, level='ERROR'):
            with self.assertRaises(RuntimeError):
                sync.onAttributeEdited()
        self.assertEqual(sync._currentValue, self.item.value)
        self.assertEqual(widget.get(), 'new')
        self.assertFalse(sync._busy)

    def test_readonly_entry(self):
        sync, widget = self.make()
        widget.configure(state='readonly')
        pub.send(self.topic, self.item, 'changed')
        self.assertEqual(widget.get(), 'changed')
        self.assertEqual(str(widget.cget('state')), 'readonly')

    def test_text_zero_not_lost(self):
        widget = tk.Text(self.root)
        sync, widget = self.make(widget, value='')
        sync.setValue(0)
        self.assertEqual(sync.getValue(), '0')

    def test_font_color_not_font(self):
        widget = TypedEntry(self.root, 'font')
        sync, widget = self.make(widget, value=None, cls=module.FontColorSync)
        sync.setValue((1, 2, 3))
        self.root.update()
        self.assertEqual(self.commands, [(1, 2, 3)])
        self.assertEqual(widget.GetValue(), 'font')

    def test_close_preserves_other_binding(self):
        sync, widget = self.make()
        other = []
        widget.bind('<<Edited>>', lambda event: other.append(True), add='+')
        sync.setup_bindings()
        sync.close()
        sync.close()
        widget.event_generate('<<Edited>>')
        self.root.update()
        self.assertEqual(other, [True])
        self.assertEqual(pub.listeners, [])

    def test_destroy_unsubscribes(self):
        sync, widget = self.make()
        widget.destroy()
        self.assertTrue(sync._closed)
        self.assertEqual(pub.listeners, [])

    def test_cleanup_if_subscription_fails(self):
        widget = ttk.Entry(self.root)
        widget.pack()
        with patch.object(pub, 'subscribe', side_effect=RuntimeError('topic error')):
            with self.assertRaises(RuntimeError):
                self.make(widget)
        self.assertEqual(widget.bind('<<Edited>>'), '')
        self.assertEqual(widget.bind('<Destroy>'), '')


if __name__ == '__main__':
    unittest.main()
