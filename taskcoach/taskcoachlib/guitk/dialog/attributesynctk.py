"""Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.

Synchronisation des attributs pour Tkinter.
Basé sur la classe AttributeSync originale de TaskCoach.
"""
import logging
import tkinter as tk
from tkinter import ttk
from pubsub import pub
from taskcoachlib import patterns

log = logging.getLogger(__name__)


class AttributeSync:
    """Synchronise une saisie typée et le domaine via une commande annulable."""

    def __init__(self, attributeGetterName, entry, currentValue, items,
                 commandClass, editedEventType=None, changedEventType=None,
                 callback=None, **kwargs):
        """Installe les abonnements sans remplacer les bindings déjà présents."""
        editedEventType = kwargs.pop('event_name', editedEventType)
        changedEventType = kwargs.pop('domain_event_type', changedEventType)
        if not editedEventType or not changedEventType:
            raise ValueError('Les deux types d’événements sont requis')
        self._getter, self._entry = attributeGetterName, entry
        self._currentValue, self._items = currentValue, list(items)
        self._commandClass, self._kwargs = commandClass, kwargs
        self._callback, self._topic = callback, changedEventType
        self._busy = self._closed = False
        self._subscribed = False
        self._bindings = []
        try:
            for sequence in ((editedEventType,) if isinstance(editedEventType, str) else editedEventType):
                self._bindings.append((sequence, entry.bind(sequence, self.onAttributeEdited, add='+')))
            self._bindings.append(('<Destroy>', entry.bind('<Destroy>', self._on_destroy, add='+')))
            if len(self._items) == 1:
                if self._topic.startswith('pubsub'):
                    pub.subscribe(self.onAttributeChanged, self._topic)
                else:
                    patterns.Publisher().registerObserver(self.onAttributeChanged_Deprecated,
                        eventType=self._topic, eventSource=self._items[0])
                self._subscribed = True
        except Exception:
            self.close()
            raise

    def setup_bindings(self):
        """Les bindings sont installés à la construction."""

    def _on_destroy(self, event):
        """Désabonne uniquement lors de la destruction du contrôle concerné."""
        if event.widget is self._entry:
            self.close(unbind=False)

    def onAttributeEdited(self, event=None):
        """Valide une modification locale, sans régénérer son événement."""
        if self._closed or self._busy or not self._items:
            return
        try:
            value = self.getValue()
        except (ValueError, tk.TclError):
            log.debug('Saisie non valide pour %s', self._getter)
            return
        if value == self._currentValue:
            return
        previous = self._currentValue
        self._busy = True
        try:
            self._commandClass(None, self._items, **self.commandKwArgs(value)).do()
            # Le domaine peut normaliser la valeur (ex. pourcentage ou dates).
            actual = getattr(self._items[0], self._getter)() if len(self._items) == 1 else value
            self._currentValue = actual
            if actual != value:
                self.setValue(actual)
        except Exception:
            self._currentValue = previous
            log.exception('Modification de %s impossible', self._getter)
            raise
        finally:
            self._busy = False
        self._notify(self._currentValue)

    def onAttributeChanged(self, newValue, sender):
        """Applique une notification PubSub du domaine sans créer de commande."""
        if self._closed or self._busy or sender not in self._items or newValue == self._currentValue:
            return
        self._busy = True
        try:
            self.setValue(newValue)
            self._currentValue = newValue
        finally:
            self._busy = False
        self._notify(newValue)

    def onAttributeChanged_Deprecated(self, event):
        """Traduit une notification historique patterns.Publisher."""
        if not self._closed and self._items:
            item = self._items[0]
            self.onAttributeChanged(getattr(item, self._getter)(), item)

    def commandKwArgs(self, new_value):
        """Construit les arguments de la commande sans muter les options initiales."""
        return dict(self._kwargs, newValue=new_value)

    def setValue(self, new_value):
        """Privilégie les protocoles typés des contrôles TaskCoach."""
        w = self._entry
        if callable(getattr(w, 'SetValue', None)):
            w.SetValue(new_value)
        elif isinstance(w, tk.Text):
            w.delete('1.0', 'end'); w.insert('1.0', new_value or '')
        elif isinstance(w, ttk.Combobox):
            w.set(new_value)
        else:
            w.delete(0, 'end'); w.insert(0, '' if new_value is None else str(new_value))

    def getValue(self):
        """Lit la valeur native (durée, date, objet, nombre ou texte)."""
        w = self._entry
        if callable(getattr(w, 'GetValue', None)):
            return w.GetValue()
        if isinstance(w, tk.Text):
            return w.get('1.0', 'end-1c')
        v = w.get()
        if isinstance(self._currentValue, bool):
            return w.tk.getboolean(v)
        if isinstance(self._currentValue, int):
            return int(v)
        if isinstance(self._currentValue, float):
            return float(v)
        return v

    def _notify(self, value):
        """Appelle le callback une fois par changement effectif."""
        if self._callback is not None:
            self._callback(value)

    def close(self, unbind=True):
        """Libère les abonnements et les bindings, de façon idempotente."""
        if self._closed:
            return
        self._closed = True
        if self._subscribed:
            if self._topic.startswith('pubsub'):
                pub.unsubscribe(self.onAttributeChanged, self._topic)
            else:
                patterns.Publisher().removeObserver(self.onAttributeChanged_Deprecated,
                    eventType=self._topic, eventSource=self._items[0])
            self._subscribed = False
        if unbind:
            for sequence, binding in self._bindings:
                if binding:
                    try:
                        self._entry.unbind(sequence, binding)
                    except tk.TclError:
                        pass
        self._bindings.clear()


class FontColorSync(AttributeSync):
    """Synchronise la couleur du sélecteur de police, et non son premier plan Tk."""
    def setValue(self, newValue):
        """Transmet une couleur au contrôle spécialisé."""
        self._entry.SetColor(newValue)

    def getValue(self):
        """Retourne la couleur métier du contrôle."""
        return self._entry.GetColor()
