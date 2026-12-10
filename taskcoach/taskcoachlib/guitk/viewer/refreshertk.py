# -*- coding: utf-8 -*-
"""Rafraîchissement périodique des visualiseurs Task Coach sous Tkinter."""
import tkinter as tk

from pubsub import pub
from taskcoachlib import patterns
from taskcoachlib.domain import date


class MinuteRefresher:
    """Planifie l'actualisation des attributs dépendant du temps chaque minute."""

    def __init__(self, viewer):
        """Mémorise le viewer, sans démarrer le planificateur."""
        self.__viewer = viewer
        self.__started = False

    def startClock(self):
        """Démarre une seule planification."""
        if not self.__started:
            date.Scheduler().schedule_interval(self.onEveryMinute, minutes=1)
            self.__started = True

    def stopClock(self):
        """Arrête la planification, même après plusieurs appels."""
        if self.__started:
            date.Scheduler().unschedule(self.onEveryMinute)
            self.__started = False

    def onEveryMinute(self):
        """Actualise le viewer vivant."""
        try:
            if self.__viewer.winfo_exists():
                self.__viewer.refresh()
            else:
                self.stopClock()
        except tk.TclError:
            self.stopClock()


class SecondRefresher(patterns.Observer):
    """Observe le suivi métier et actualise les lignes via Tk.after().

    Le deuxième argument accepte le topic historique de suivi OU une fonction
    de rafraîchissement, comme dans la première conversion Tkinter. Aucun
    thread ni identifiant wx n'est nécessaire.
    """

    def __init__(self, viewer, trackingChangedEventType=None, interval=1000, *, onRefresh=None):
        """Installe les abonnements et démarre si des éléments sont suivis."""
        super().__init__()
        if callable(trackingChangedEventType):
            if onRefresh is not None:
                raise TypeError("Deux callbacks onRefresh fournis")
            onRefresh, trackingChangedEventType = trackingChangedEventType, None
        if trackingChangedEventType is not None and not isinstance(trackingChangedEventType, str):
            raise TypeError("trackingChangedEventType doit être un topic PubSub")
        if interval <= 0:
            raise ValueError("interval doit être positif")
        self.__viewer = viewer
        self.__interval = interval
        self.__timerId = None
        self.__trackedItems = []
        self.__presentation = None
        self.__closed = False
        self.__onRefresh = onRefresh
        self.__trackingTopic = trackingChangedEventType
        self.__destroyBinding = None
        if self.__trackingTopic:
            pub.subscribe(self.onTrackingChanged, self.__trackingTopic)
        else:
            # Compatibilité avec l'API callback-only de la première conversion.
            pub.subscribe(self.onModified, "domain.event.item.modified")
            pub.subscribe(self.onDeleted, "domain.event.item.deleted")
            pub.subscribe(self.onAdded, "domain.event.item.added")
        self.__destroyBinding = viewer.bind("<Destroy>", self._onDestroy, add="+")
        self.updatePresentation()

    def _onDestroy(self, event):
        """Libère le minuteur à la destruction du viewer lui-même."""
        if event.widget is self.__viewer:
            self.removeInstance()

    def removeInstance(self):
        """Annule les callbacks et désabonne les observateurs une seule fois."""
        if self.__closed:
            return
        self.__closed = True
        self.stopClock()
        if self.__destroyBinding is not None:
            try:
                self.__viewer.unbind("<Destroy>", self.__destroyBinding)
            except tk.TclError:
                pass
            self.__destroyBinding = None
        super().removeInstance()
        self.__presentation = None
        self.__trackedItems = []
        self.__onRefresh = None

    def updatePresentation(self):
        """Reconnecte les observateurs quand le viewer change de présentation."""
        if self.__closed:
            return
        presentation = self.__viewer.presentation()
        if presentation is not self.__presentation:
            self.removeObserver(self.onItemAdded)
            self.removeObserver(self.onItemRemoved)
            self.__presentation = presentation
            for name, listener in (("addItemEventType", self.onItemAdded),
                                   ("removeItemEventType", self.onItemRemoved)):
                event_type = getattr(presentation, name, None)
                if callable(event_type):
                    self.registerObserver(listener, eventType=event_type(), eventSource=presentation)
        self.setTrackedItems(self.trackedItems(presentation))

    def onItemAdded(self, event):
        """Recalcule les lignes suivies après insertion."""
        self.updatePresentation()

    def onItemRemoved(self, event):
        """Recalcule les lignes suivies après suppression."""
        self.updatePresentation()

    def onTrackingChanged(self, newValue, sender):
        """Réagit aussi au démarrage d'un effort non encore suivi."""
        if self.__closed:
            return
        previous = self.currentlyTrackedItems()
        self.updatePresentation()
        if self.__onRefresh is not None:
            self.__onRefresh()
        else:
            # Les lignes précédemment suivies doivent afficher leur durée finale.
            items = previous + self.currentlyTrackedItems()
            if sender in self.__presentation:
                items.append(sender)
            self.refreshItems(items)

    def onModified(self, item, **kwargs):
        """Compatibilité : réévalue le suivi même pour un nouvel élément."""
        self.updatePresentation()

    def onDeleted(self, item):
        """Compatibilité avec les notifications génériques de suppression."""
        self.updatePresentation()

    def onAdded(self, item, parent):
        """Compatibilité avec les notifications génériques d'insertion."""
        self.updatePresentation()

    def setTrackedItems(self, items):
        """Remplace les lignes suivies sans imposer leur hachabilité."""
        self.__trackedItems = list({id(item): item for item in items}.values())
        self.startOrStopClock()

    def addTrackedItems(self, items):
        """Ajoute des lignes à actualiser."""
        self.setTrackedItems(self.__trackedItems + list(items))

    def removeTrackedItems(self, items):
        """Retire des lignes à actualiser."""
        ids = {id(item) for item in items}
        self.setTrackedItems(item for item in self.__trackedItems if id(item) not in ids)

    def startOrStopClock(self):
        """N'entretient le minuteur que si des lignes sont suivies."""
        if self.__trackedItems and not self.__closed:
            self.startClock()
        else:
            self.stopClock()

    def startClock(self):
        """Planifie au plus un callback Tkinter."""
        if self.__timerId is None and not self.__closed:
            try:
                self.__timerId = self.__viewer.after(self.__interval, self._onTimer)
            except tk.TclError:
                self.removeInstance()

    def stopClock(self):
        """Annule le callback en attente."""
        token, self.__timerId = self.__timerId, None
        if token is not None:
            try:
                self.__viewer.after_cancel(token)
            except tk.TclError:
                pass

    def _onTimer(self):
        """Actualise le suivi et réarme l'horloge seulement si nécessaire."""
        self.__timerId = None
        if self.__closed:
            return
        try:
            if not self.__viewer.winfo_exists():
                self.removeInstance()
                return
        except tk.TclError:
            self.removeInstance()
            return
        try:
            self.onEverySecond()
        finally:
            if not self.__closed:
                self.updatePresentation()

    def onEverySecond(self, event=None):
        """Actualise les lignes suivies, ou utilise le callback fourni."""
        if not self.__closed:
            if self.__onRefresh is not None:
                self.__onRefresh()
            else:
                self.refreshItems(self.__trackedItems)

    def refreshItems(self, items):
        """Actualise les objets encore visibles."""
        if not self.__closed and items:
            self.__viewer.refreshItems(*list({id(item): item for item in items}.values()))

    def isClockStarted(self):
        """Indique si un callback Tk est en attente."""
        return self.__timerId is not None

    def currentlyTrackedItems(self):
        """Retourne une copie des lignes suivies."""
        return list(self.__trackedItems)

    @staticmethod
    def trackedItems(items):
        """Sélectionne les objets qui exposent un suivi actif."""
        return [item for item in items if callable(getattr(item, "isBeingTracked", None))
                and item.isBeingTracked(recursive=True)]
