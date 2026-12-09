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
    """Relie un contrôle à un attribut métier via une commande annulable.

    Comme dans wxPython, une sélection multiple est éditable, mais seuls les
    éditeurs d'un objet unique suivent les notifications externes. La valeur
    initiale peut représenter un résumé de plusieurs objets. Le contrôle doit
    être initialisé avant la construction de ce synchroniseur.

    Toutes les opérations, y compris les notifications du domaine, doivent
    être exécutées dans le thread propriétaire de Tk.
    """

    def __init__(self, attributeGetterName, entry, currentValue, items,
                 commandClass, editedEventType=None, changedEventType=None,
                 callback=None, **kwargs):
        """Installe les bindings et l'observation du domaine.

        Les alias event_name et domain_event_type sont acceptés pour les
        éditeurs Tkinter. Les autres kwargs sont transmis à la commande.
        editedEventType accepte une séquence Tk ou un iterable de séquences.
        callback reçoit la valeur métier après un changement effectif.
        """
        editedEventType = kwargs.pop('event_name', editedEventType)
        changedEventType = kwargs.pop('domain_event_type', changedEventType)
        if not editedEventType or not isinstance(changedEventType, str) or not changedEventType:
            raise ValueError('Les deux types d’événements sont requis')
        sequences = ((editedEventType,) if isinstance(editedEventType, str)
                     else tuple(editedEventType))
        if not sequences or any(not isinstance(s, str) or not s for s in sequences):
            raise ValueError('Séquences Tk invalides')
        if '<Destroy>' in sequences:
            raise ValueError('<Destroy> ne peut pas être un événement d’édition')
        self._sequences = tuple(dict.fromkeys(sequences))
        self._getter, self._entry = attributeGetterName, entry
        self._currentValue, self._items = currentValue, list(items)
        self._commandClass, self._kwargs = commandClass, kwargs
        self._callback, self._topic = callback, changedEventType
        self._busy = self._closed = self._subscribed = False
        self._needs_refresh = False
        self._bindings = []
        # La représentation du contrôle peut différer de la valeur métier :
        # par exemple None affiché comme une chaîne vide dans un champ texte.
        self._displayValue = self._read_display_value(currentValue)
        try:
            self.setup_bindings()
            self._subscribe()
        except Exception:
            self.close()
            raise

    def setup_bindings(self):
        """Installe une seule fois les bindings, sans écraser les autres."""
        if self._closed or self._bindings:
            return
        for sequence in self._sequences:
            self._bindings.append((sequence, self._entry.bind(
                sequence, self.onAttributeEdited, add='+')))
        self._bindings.append(('<Destroy>', self._entry.bind(
            '<Destroy>', self._on_destroy, add='+')))

    def _subscribe(self):
        """Observe uniquement un objet unique, selon le bus historique."""
        if self._closed or self._subscribed or len(self._items) != 1:
            return
        if self._topic.startswith('pubsub'):
            pub.subscribe(self.onAttributeChanged, self._topic)
        else:
            patterns.Publisher().registerObserver(
                self.onAttributeChanged_Deprecated, eventType=self._topic,
                eventSource=self._items[0])
        self._subscribed = True

    def _on_destroy(self, event):
        """Libère le synchroniseur lorsque son propre contrôle disparaît."""
        if event.widget is self._entry:
            self.close(unbind=False)

    def _read_domain_value(self):
        """Lit la valeur réelle de l'objet unique, après une commande."""
        return getattr(self._items[0], self._getter)()

    def _read_display_value(self, fallback):
        """Relit la représentation normalisée, même si le champ est invalide."""
        try:
            return self.getValue()
        except (ValueError, tk.TclError):
            return fallback

    def _accept_value(self, value, *, update_control):
        """Mémorise le domaine puis, si nécessaire, actualise le contrôle.

        La valeur métier est conservée même si l'écriture graphique échoue.
        La garde _busy appartient à l'appelant.
        """
        self._currentValue = value
        if self._closed:
            return
        self._needs_refresh = True
        if update_control:
            self.setValue(value)
        self._displayValue = self._read_display_value(value)
        self._needs_refresh = False

    def _recover_after_error(self):
        """Relit le domaine sans prétendre annuler une commande en échec."""
        if self._closed or len(self._items) != 1:
            return
        try:
            self._accept_value(self._read_domain_value(), update_control=True)
        except Exception:
            log.exception('Resynchronisation impossible pour %s', self._getter)

    def onAttributeEdited(self, event=None):
        """Traite une saisie locale ; ne crée pas de commande si inchangée.

        Une saisie invalide reste dans le champ pour être corrigée. Une
        notification synchrone produite par la commande ne crée pas de boucle.
        """
        if self._closed or self._busy or not self._items:
            return
        if self._needs_refresh:
            # Ne pas transformer un échec d’affichage en modification métier.
            self._busy = True
            try:
                self._accept_value(self._currentValue, update_control=True)
            finally:
                self._busy = False
            return
        try:
            value = self.getValue()
        except (ValueError, tk.TclError):
            log.debug('Saisie non valide pour %s', self._getter)
            return
        if value == self._displayValue:
            return
        previous = self._currentValue
        self._busy = True
        try:
            edit = self._commandClass(None, self._items, **self.commandKwArgs(value))
            # Le domaine peut refuser la commande sans lever d'exception.
            # canDo() est un prédicat ; do() le vérifie également dans Task Coach.
            can_do = getattr(edit, 'canDo', None)
            if callable(can_do) and not can_do():
                self._accept_value(previous, update_control=True)
                return
            edit.do()
            actual = self._read_domain_value() if len(self._items) == 1 else value
            self._accept_value(actual, update_control=actual != value)
        except Exception:
            log.exception('Modification de %s impossible', self._getter)
            self._recover_after_error()
            raise
        finally:
            self._busy = False
        if not self._closed and self._currentValue != previous:
            self._notify(self._currentValue)

    def onAttributeChanged(self, newValue, sender):
        """Applique une notification PubSub sans créer de nouvelle commande."""
        if (self._closed or self._busy or len(self._items) != 1
                or sender not in self._items
                or (newValue == self._currentValue and not self._needs_refresh)):
            return
        previous = self._currentValue
        self._busy = True
        try:
            self._accept_value(newValue, update_control=True)
        finally:
            self._busy = False
        if not self._closed and newValue != previous:
            self._notify(newValue)

    def onAttributeChanged_Deprecated(self, event):
        """Relit l'attribut lors d'un événement patterns.Publisher partagé."""
        if not self._closed and not self._busy and len(self._items) == 1:
            self.onAttributeChanged(self._read_domain_value(), self._items[0])

    def commandKwArgs(self, new_value):
        """Construit les arguments de commande sans modifier les options."""
        return dict(self._kwargs, newValue=new_value)

    def setValue(self, new_value):
        """Écrit uniquement le contrôle, sans valider la commande.

        Un appel explicite à onAttributeEdited() reste possible ensuite, comme
        dans le sélecteur de fichiers de AttachmentSubjectPage. Les widgets
        spécialisés conservent leurs types métier via SetValue().
        """
        w = self._entry
        if callable(getattr(w, 'SetValue', None)):
            w.SetValue(new_value)
            return
        value = '' if new_value is None else str(new_value)
        if isinstance(w, (ttk.Combobox, ttk.Spinbox)):
            w.set(value)
            return
        if isinstance(w, (tk.Text, tk.Entry, ttk.Entry, tk.Spinbox)):
            # Les mises à jour du modèle doivent aussi fonctionner en lecture seule.
            state = str(w.cget('state'))
            if state != 'normal':
                w.configure(state='normal')
            try:
                if isinstance(w, tk.Text):
                    w.delete('1.0', 'end')
                    w.insert('1.0', value)
                else:
                    w.delete(0, 'end')
                    w.insert(0, value)
            finally:
                if state != 'normal':
                    w.configure(state=state)
            return
        setter = getattr(w, 'set', None)
        if callable(setter):
            setter(new_value)
            return
        if callable(getattr(w, 'delete', None)) and callable(getattr(w, 'insert', None)):
            w.delete(0, 'end')
            w.insert(0, value)
            return
        raise TypeError(f'Contrôle incompatible avec AttributeSync : {type(w).__name__}')

    def getValue(self):
        """Lit une valeur typée ou convertit la saisie Tk native.

        Les objets métier (dates, récurrences, couleurs, tâches, etc.) doivent
        être exposés par GetValue() et non reconstruits depuis leur affichage.
        """
        w = self._entry
        if callable(getattr(w, 'GetValue', None)):
            return w.GetValue()
        if isinstance(w, tk.Text):
            return w.get('1.0', 'end-1c')
        value = w.get()
        if isinstance(self._currentValue, bool):
            return bool(w.tk.getboolean(value))
        if isinstance(self._currentValue, int):
            return int(value)
        if isinstance(self._currentValue, float):
            return float(value)
        return value

    def _notify(self, value):
        """Informe le callback sans interrompre les autres abonnés du domaine."""
        if self._callback is not None and not self._closed:
            try:
                self._callback(value)
            except Exception:
                log.exception('Callback de synchronisation en échec : %s', self._getter)

    def close(self, unbind=True):
        """Désabonne et retire uniquement nos bindings ; appel idempotent.

        unbind=False est réservé à la destruction du contrôle : Tk supprimera
        lui-même les commandes Tcl. Un échec de désabonnement ne doit pas
        empêcher le nettoyage des bindings restants.
        """
        if self._closed:
            return
        self._closed = True
        try:
            if self._subscribed:
                if self._topic.startswith('pubsub'):
                    pub.unsubscribe(self.onAttributeChanged, self._topic)
                else:
                    patterns.Publisher().removeObserver(
                        self.onAttributeChanged_Deprecated, eventType=self._topic,
                        eventSource=self._items[0])
        except Exception:
            log.exception('Désabonnement impossible pour %s', self._getter)
        finally:
            self._subscribed = False
            if unbind:
                for sequence, binding in self._bindings:
                    if binding:
                        try:
                            self._entry.unbind(sequence, binding)
                        except tk.TclError:
                            log.debug('Binding déjà détruit : %s', sequence)
                        except Exception:
                            log.exception('Suppression du binding impossible : %s', sequence)
            self._bindings.clear()


class FontColorSync(AttributeSync):
    """Synchronise la couleur métier d'un sélecteur de police."""

    def setValue(self, newValue):
        """Transmet une couleur au contrôle spécialisé."""
        self._entry.SetColor(newValue)

    def getValue(self):
        """Retourne la couleur métier, indépendamment de la police."""
        return self._entry.GetColor()
