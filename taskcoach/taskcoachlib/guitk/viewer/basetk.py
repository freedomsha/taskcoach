# -*- coding: utf-8 -*-
"""Classes fondamentales des visualiseurs Tkinter de Task Coach.

La chaîne de présentation métier reste indépendante des contrôles graphiques.
Les widgets itemctrltk, treectrltk, listctrltk et tooltiptk assurent le rendu,
les associations objet/iid, les colonnes et les événements de souris.
"""
# Task Coach - Your friendly task manager
# Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
# Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
# Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>
#
# Task Coach is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Task Coach is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
import logging
import tkinter as tk
from tkinter import ttk
from collections.abc import Mapping
from pubsub import pub
from taskcoachlib import patterns, command, render
from taskcoachlib.i18n import _
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk import toolbarttk, artprovidertk
from taskcoachlib.guitk.viewer import mixintk
from taskcoachlib.widgetstk import itemctrltk

log = logging.getLogger(__name__)


# class PreViewer(type(tk.Frame), patterns.NumberedInstances):
#     pass


class Viewer(tk.Frame, patterns.Observer):  # Il manque metaclass=PreViewer
    """Classe de base pour les visionneuses dans Task Coach (Tkinter).
    
    Une visionneuse affiche les objets du domaine
    (par exemple, les tâches ou les efforts)
    au moyen d'un widget comme un Listbox ou un Treeview.
    Cette classe gère la présentation
    et l'interaction avec ces objets.
    
    Attributs :
        defaultTitle (str) : Le titre par défaut de la visionneuse.
        defaultBitmap (str) : L'icône par défaut pour la visionneuse.
        viewerImages (list) : Les images utilisées pour afficher les objets de la visionneuse."""
    coreObjectType = None
    defaultTitle = 'Subclass responsibility'
    defaultBitmap = 'Subclass responsibility'
    viewerImages = artprovidertk.itemImages

    def __init__(self, parent, taskFile, settings, *args, **kwargs):
        """Construit une seule chaîne domaine → filtre → trieur, puis la vue.

        Le cadre Tk classique est indispensable au détachement via wm manage.
        Les sous-classes fournissent settingsSection, createWidget et les objets.
        """
        tk.Frame.__init__(self, parent)
        patterns.Observer.__init__(self)
        self.parent, self.taskFile, self.settings = parent, taskFile, settings
        self.__settingsSection = kwargs.pop('settingsSection', kwargs.pop('settingssection', None))
        if not self.__settingsSection:
            raise TypeError('Viewer : settingsSection doit être renseigné')
        self.__instanceNumber = kwargs.pop('instanceNumber', 0)
        self.__use_separate_settings_section = kwargs.pop('use_separate_settings_section', True)
        self.__freezeCount = 0
        self._model_freezes = {'io': 0, 'bulk': 0}
        self._manual_freezes = 0
        self._pending_full_refresh = False
        self._pending_status = False
        self._pending_refresh_items = {}
        self._detached = False
        self._subscriptions = []
        self._selection_after = None
        self._balloon_after = None
        self._activation_bindings = []
        self.__curselection = []
        self.__selectingAllItems = False
        self._popupMenus = []
        self._sizer = self.toolbar = self.widget = None
        self.imageIndex = {}
        self._viewer_images = []
        self._domain_collection = self.domainObjectsToView()
        self.__presentation = self.createSorter(self.createFilter(self._domain_collection))
        self.initLayout()
        self.registerPresentationObservers()
        self.refresh()
        for topic in ('taskfile.aboutToRead', 'taskfile.aboutToClear', 'taskfile.aboutToSave'):
            self._subscribe(self.onBeginIO, topic)
        for topic in ('taskfile.justRead', 'taskfile.justCleared', 'taskfile.justSaved', 'taskfile.ioFailed'):
            self._subscribe(self.onEndIO, topic)
        self._subscribe(self.onBeginBulkOperation, 'command.aboutToBulkModify')
        self._subscribe(self.onEndBulkOperation, 'command.justBulkModified')
        if callable(getattr(self.widget, 'SetToolTipsEnabled', None)):
            self._subscribe(self.onShowTooltipsChanged, 'settings.view.descriptionpopups')
            self.onShowTooltipsChanged(settings.getboolean('view', 'descriptionpopups'))
        self._balloon_after = self.after_idle(self.__DisplayBalloon)
        self.bind('<Destroy>', self._on_viewer_destroy, add='+')

    def __DisplayBalloon(self):
        """Affiche le conseil de personnalisation si le panneau existe encore."""
        self._balloon_after = None
        if not self._widget_is_available(self.toolbar):
            return
        if not self.toolbar.winfo_ismapped():
            return
        self._show_balloon('customizabletoolbars', self.toolbar,
                           _('Toolbars are customizable'),
                           _('Click on the gear icon on the right to add buttons and rearrange them.'))

    def onShowTooltipsChanged(self, value):
        """Applique le réglage de description à l'API du contrôle Tk."""
        if not self._detached and self._widget_is_available(self.widget):
            setter = getattr(self.widget, 'SetToolTipsEnabled', None)
            if callable(setter):
                setter(value if isinstance(value, bool) else self.tk.getboolean(value))

    def onBeginIO(self, taskFile):
        """Suspend les mises à jour uniquement pour le fichier de ce viewer."""
        if taskFile is self.taskFile:
            self._begin_model_operation('io')

    def onEndIO(self, taskFile):
        """Termine une opération d'E/S sans reconstruire la présentation."""
        if taskFile is self.taskFile:
            self._end_model_operation('io', full_refresh=True)


    def onBeginBulkOperation(self):
        """Suspend l'affichage pendant une modification groupée."""
        self._begin_model_operation('bulk')

    def onEndBulkOperation(self):
        """Applique les mises à jour différées après une modification groupée."""
        self._end_model_operation('bulk')

    def activate(self):
        """Active le contrôle sans déplacer ni recréer le panneau."""
        if not self._detached:
            self.focus_set()

    # def _bindActivationEvents(self, window):
    #     """Bind click events to activate this viewer's pane.
    #
    #     This ensures clicking anywhere on the viewer (toolbar, title bar area,
    #     empty space) will activate the pane. We skip text controls to avoid
    #     interfering with text input focus.
    #     """
    #     # Skip text input controls - they handle their own focus
    #     if isinstance(window, (wx.TextCtrl, wx.SearchCtrl, wx.ComboBox)):
    #         return
    #     window.Bind(wx.EVT_LEFT_DOWN, self._onViewerClick)
    #     # Recursively bind to children, but skip the main widget (tree/list)
    #     for child in window.GetChildren():
    #         if child != self.widget:
    #             self._bindActivationEvents(child)

    # def _onViewerClick(self, event):
    #     """Handle clicks on the viewer to activate its pane."""
    #     wx.PostEvent(self, wx.ChildFocusEvent(self))
    #     self.SetFocus()  # Clear focus from other controls (e.g., search box)
    #     event.Skip()

    def domainObjectsToView(self):
        """Retourne les objets du domaine que cette visionneuse doit afficher.

        Doit être implémentée dans les sous-classes.

        Renvoie les objets de domaine que cette visionneuse doit afficher.
        Pour les visualiseurs globaux, cela fera partie du fichier de tâches,
        par ex. self.taskFile.tasks(), pour les visualiseurs locaux, ce sera une liste
        d'objets transmis au constructeur du visualiseur.

        À implémenter."""
        raise NotImplementedError

    def registerPresentationObservers(self):
        """Observe même une collection vide ; accepte aussi une liste statique."""
        self.removeObserver(self.onPresentationChanged)
        self.removeObserver(self.onNewItem)
        presentation = self.presentation()
        for name in ('addItemEventType', 'removeItemEventType'):
            event_type = getattr(presentation, name, None)
            if callable(event_type):
                self.registerObserver(self.onPresentationChanged, eventType=event_type(), eventSource=presentation)
        self.registerObserver(self.onNewItem, eventType='newitem')

    def detach(self):
        """Libère abonnements, timers, menus et décorateurs une seule fois."""
        if self._detached:
            return
        self._detached = True
        for name in ('_selection_after', '_balloon_after'):
            token = getattr(self, name, None)
            if token is not None:
                try:
                    self.after_cancel(token)
                except tk.TclError:
                    pass
                setattr(self, name, None)
        for listener, topic in self._subscriptions[:]:
            self._unsubscribe(listener, topic)
        self.removeObserver(self.onAttributeChanged_Deprecated)
        self.removeInstance()
        # Équilibre les gels appartenant à cette vue avant de libérer la chaîne.
        thaw = getattr(self.presentation(), 'thaw', None)
        if callable(thaw):
            for _ in range(sum(self._model_freezes.values())):
                try:
                    thaw()
                except Exception:
                    log.exception('Échec du dégel pendant le détachement')
                    break
        self._model_freezes = {'io': 0, 'bulk': 0}
        self._manual_freezes = self.__freezeCount = 0
        self._pending_refresh_items.clear()
        self._pending_full_refresh = False
        self.__curselection = []
        self._release_presentation(self.presentation())
        for widget, sequence, token in self._activation_bindings:
            try:
                widget.unbind(sequence, token)
            except tk.TclError:
                pass
        self._activation_bindings.clear()
        for menu in self._popupMenus:
            if menu is not None:
                try:
                    clear = getattr(menu, 'clearMenu', None)
                    if callable(clear):
                        clear()
                    menu.destroy()
                except tk.TclError:
                    pass
        self._popupMenus.clear()
        if self.toolbar is not None:
            detach = getattr(self.toolbar, 'detach', None)
            if callable(detach):
                try:
                    detach()
                except tk.TclError:
                    log.debug('Barre d’outils déjà détruite', exc_info=True)
        tip_detach = getattr(self.widget, 'detach_tooltip', None)
        if callable(tip_detach):
            tip_detach()

        # TODO? : Il manque les pub.unsubscribe().

    def viewerStatusEventType(self):
        """Retourne le type d'événement à utiliser pour les mises à jour de statut."""
        return f'viewer{id(self)}.status'

    def sendViewerStatusEvent(self):
        """Notifie le conteneur des changements sans publier depuis une vue fermée."""
        if self._detached:
            return
        if self.isRefreshSuspended():
            self._pending_status = True
            return
        pub.sendMessage(self.viewerStatusEventType(), viewer=self)

    def statusMessages(self):
        """
        Retourne les messages de statut.

        Returns:
            tuple: Un tuple contenant les messages de statut.
        """
        return '', ''

    def title(self):
        """Retourne le titre actuel de la visionneuse."""
        return self.settings.get(self.settingsSection(), 'title') or self.defaultTitle

    def setTitle(self, the_title):
        """Modifie et enregistre le titre du panneau, sans renommer la fenêtre principale."""
        self.settings.set(self.settingsSection(), 'title', '' if the_title == self.defaultTitle else the_title)
        self.currentTitle = the_title
        pane = getattr(self, '_viewer_pane', None)
        manager = getattr(self, '_viewer_pane_manager', None)
        if pane is not None:
            pane.caption = the_title
        for label in (getattr(self, '_pane_handle', None), getattr(self, 'label_title', None)):
            if self._widget_is_available(label):
                label.configure(text=the_title)
        setter = getattr(self.parent, 'setPaneTitle', None)
        if callable(setter):
            setter(self, the_title)
        if manager is not None and callable(getattr(manager, 'Update', None)):
            manager.Update()

    def installPaneHandle(self, manager, pane, on_close=None):
        """Réserve le bandeau aux gestes AUI et laisse l'arbre gérer ses objets.

            Installe le bandeau de déplacement du visualiseur.

            Le bandeau gère les opérations d'ancrage et de
            détachement indépendamment des événements du Treeview.
            """
        self._viewer_pane_manager = manager
        self._viewer_pane = pane
        old_header = getattr(self, '_pane_header', None)
        if old_header is not None and old_header.winfo_exists():
            old_header.destroy()
        self._sizer.grid_configure(row=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        header = ttk.Frame(self, relief='raised')
        header.grid(row=0, column=0, sticky='ew')
        header.columnconfigure(0, weight=1)
        handle = ttk.Label(header, text=pane.caption, padding=(6, 3), cursor='fleur')
        handle.grid(row=0, column=0, sticky='ew')
        self._pane_header = header
        self._pane_handle = handle
        self._pane_minimized = False

        def toggle_minimize():
            """Réduit le panneau à son bandeau ou restaure son contenu."""
            self._pane_minimized = not self._pane_minimized
            if self._pane_minimized:
                self._sizer.grid_remove()
                minimize_button.configure(text='+')
            else:
                self._sizer.grid()
                minimize_button.configure(text='-')
            manager.Update()

        def update_float_button():
            float_button.configure(
                text=_('Dock') if pane.IsFloating() else _('Float')
            )

        def toggle_floating():
            """Détache le panneau dans une fenêtre ou le réintègre."""
            if pane.IsFloating():
                manager.DockPane(pane)
            elif pane.IsFloatable():
                manager.FloatPane(pane)
            update_float_button()

        # Je te conseille de le remplacer progressivement par un système
        # de boutons piloté par AuiPaneInfo, avec des icônes plutôt que du texte.
        close_button = ttk.Button(
            header, text='x', width=2,
            command=on_close or (lambda: manager.ClosePane(pane)),
        )
        minimize_button = ttk.Button(
            header, text='-', width=2, command=toggle_minimize,
        )
        float_button = ttk.Button(
            header,
            text=_('Dock') if pane.IsFloating() else _('Float'),
            command=toggle_floating,
        )
        float_button.grid(row=0, column=1, padx=(0, 2), pady=2)
        minimize_button.grid(row=0, column=2, padx=(0, 2), pady=2)
        close_button.grid(row=0, column=3, padx=(0, 2), pady=2)
        self._pane_close_button = close_button
        self._pane_minimize_button = minimize_button
        self._pane_float_button = float_button
        # L'objectif serait de retrouver le comportement de la version wxPython,
        # tout en conservant les améliorations propres à Tkinter :
        # - Fermer une vue sans effacer ses tâches ni ses données.
        # - Maximiser/restaurer un panneau, plutôt que simplement masquer son contenu.
        # - Réduire/restaurer un panneau comme fonctionnalité supplémentaire facultative.
        # - Détacher/réintégrer par bouton, double-clic ou glisser-déposer.
        # - Utiliser des icônes compactes et des infobulles traduites.
        # - Respecter les options de chaque AuiPaneInfo.
        # Point de vigilance : le gestionnaire AUI Tkinter possède déjà
        # ClosePane(), FloatPane() et DockPane(), mais je n'y ai pas trouvé
        # de méthodes publiques équivalentes pour maximiser et restaurer.
        # C'est la principale fonctionnalité manquante
        # pour retrouver le comportement historique.
        start = None
        dragging = False
        drag_threshold = 5

        def cancel():
            """Annule le déplacement en cours."""
            nonlocal start, dragging
            start = None
            dragging = False
            manager.hide_docking_guides()

        def press(event):
            """Gère et mémorise le début du glisser-déposer
            pour déplacer la visionneuse.
            """
            nonlocal start
            self._onViewerClick(event)
            cancel()
            if pane.IsMovable():
                start = (event.x_root, event.y_root)

        def motion(event):
            """Actualise les guides pendant le déplacement."""
            nonlocal dragging
            if start is None:
                return
            if not pane.IsMovable():
                cancel()
                return
            distance = max(abs(event.x_root - start[0]), abs(event.y_root - start[1]))
            if not dragging:
                if distance < drag_threshold:
                    return
                dragging = True
            manager.show_docking_guides(pane, event.x_root, event.y_root)

        def release(event):  # Méthode AUI ! TODO?
            """Gère la fin du glisser-déposer pour déplacer la visionneuse.

            Applique la destination d'ancrage sélectionnée.
            """
            nonlocal start, dragging
            was_dragging = dragging
            start = None
            dragging = False
            try:
                if was_dragging:
                    manager.drop_viewer(pane, event.x_root, event.y_root)
                    update_float_button()
            finally:
                manager.hide_docking_guides()

        def toggle(event):
            """Alterne entre panneau flottant et ancré.

            Gère le double-clic pour basculer entre l'état flottant
            et ancré de la visionneuse.
            """
            cancel()
            if pane.IsFloating():
                manager.DockPane(pane)
            elif pane.IsFloatable():
                manager.FloatPane(pane)
            update_float_button()
            return 'break'

        def destroy(event):
            """Nettoie les guides si le bandeau disparaît."""
            if event.widget is header:
                cancel()
        handle.bind('<ButtonPress-1>', press)
        handle.bind('<B1-Motion>', motion)
        handle.bind('<ButtonRelease-1>', release)
        handle.bind('<Double-Button-1>', toggle)
        handle.bind('<Destroy>', destroy)

    def initLayout(self):
        """Crée le cadre interne, le contrôle métier et sa barre d'outils.

        Le contrôle est construit avant la barre d'outils : les commandes
        peuvent consulter le viewer immédiatement pendant leur initialisation.
        """
        self._sizer = ttk.Frame(self)
        self._sizer.grid(row=0, column=0, sticky='nsew')
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self._sizer.rowconfigure(1, weight=1)
        self._sizer.columnconfigure(0, weight=1)
        self.widget = self.createWidget(parent=self._sizer)
        self.widget.grid(row=1, column=0, sticky='nsew')

        self.toolbar = toolbarttk.ToolBar(self._sizer, self, self.settings, (16, 16))
        self.toolbar.grid(row=0, column=0, columnspan=2, sticky='ew')
        self._subscribe(self.showToolBar, 'settings.view.viewertoolbars')
        self.showToolBar(self.settings.getboolean('view', 'viewertoolbars'))
        for axis, row, column, sticky in (('y', 1, 1, 'ns'), ('x', 2, 0, 'ew')):
            view = getattr(self.widget, axis + 'view', None)
            option = axis + 'scrollcommand'
            if callable(view) and option in self.widget.keys() and not self.widget.cget(option):
                bar = ttk.Scrollbar(self._sizer, orient='vertical' if axis == 'y' else 'horizontal', command=view)
                self.widget.configure(**{option: bar.set})
                bar.grid(row=row, column=column, sticky=sticky)
        self._bindActivationEvents(self)

    def showToolBar(self, value):
        """Affiche ou masque la barre sans la recréer ni changer sa perspective."""
        if self._detached or not self._widget_is_available(self.toolbar):
            return
        if value:
            self.toolbar.grid(row=0, column=0, columnspan=2, sticky='ew')
        else:
            self.toolbar.grid_remove()

    def _bindActivationEvents(self, window):
        """Active le panneau depuis ses descendants sans forcer le focus clavier."""
        token = window.bind('<Button-1>', self._onViewerClick, add='+')
        self._activation_bindings.append((window, '<Button-1>', token))
        for child in window.winfo_children():
            self._bindActivationEvents(child)

    def _onViewerClick(self, event=None):
        """Informe le gestionnaire AUI, sans interrompre le geste natif du widget."""
        if self._detached:
            return
        manager = getattr(self, '_viewer_pane_manager', None)
        pane = getattr(self, '_viewer_pane', None)
        activate = getattr(manager, 'ActivatePane', None)
        if pane is not None and callable(activate):
            is_active = getattr(pane, 'IsActive', None)
            if not callable(is_active) or not is_active():
                activate(pane)

    def createWidget(self, parent):
        """Crée le widget utilisé pour afficher les objets.
            (penser à gérer sa géométrie)
            À implémenter dans les sous-classes."""
        raise NotImplementedError

    def createImageList(self):
        """Conserve des images Tk et des indices stables même si une icône manque."""
        if self._viewer_images:
            return self._viewer_images
        size = (16, 16)
        for name in self.viewerImages:
            image = artprovidertk.getIcon(name, size)
            if image is None:
                log.warning('Icône introuvable : %s', name)
                image = tk.PhotoImage(master=self, width=size[0], height=size[1])
            self.imageIndex[name] = len(self._viewer_images)
            self._viewer_images.append(image)
        return self._viewer_images

    def getWidget(self):
        """Retourne le contrôle graphique principal."""
        return self.widget

    def focus_set(self, *args, **kwargs):
        """Donne le focus au contrôle métier, ou au cadre pendant sa création."""
        if self._widget_is_available(getattr(self, 'widget', None)):
            return self.widget.focus_set(*args, **kwargs)
        return tk.Frame.focus_set(self, *args, **kwargs)
    # SetFocus = focus_set

    def createSorter(self, collection):
        """Crée un trieur pour organiser la présentation.

        Cette méthode peut être remplacée pour décorer la présentation avec un trieur.
        """
        return collection

    def createFilter(self, collection):
        """Crée un filtre pour organiser la présentation.

        Cette méthode peut être remplacée pour décorer la présentation avec un trieur.
        """
        return collection

    def onAttributeChanged(self, newValue, sender):
        """Rafraîchit l'objet modifié, ou mémorise la demande pendant un gel."""
        if not self._detached:
            if self.isRefreshSuspended():
                self._pending_refresh_items[id(sender)] = sender
            else:
                self.refreshItems(sender)

    def onAttributeChanged_Deprecated(self, event):
        """Adapte les notifications historiques patterns.Event."""
        if not self._detached:
            if self.isRefreshSuspended():
                self._pending_refresh_items.update((id(obj), obj) for obj in event.sources())
            else:
                self.refreshItems(*event.sources())

    def onNewItem(self, event):
        """Sélectionne les nouveaux objets appartenant à cette présentation."""
        if self._detached:
            return
        if self.isRefreshSuspended():
            self._pending_full_refresh = True
            return
        items = [item for item in event.values() if item in self.presentation()]
        if items:
            self.select(items)

    def onPresentationChanged(self, event):
        """Actualise le contrôle et préserve une sélection pertinente après suppression."""
        if self._detached:
            return
        if self.isRefreshSuspended():
            self._pending_full_refresh = True
            return
        removed = event.type() == self.presentation().removeItemEventType()
        selected = list(self.__curselection)
        values = list(event.values())
        self.refresh()
        if removed and selected and all(item in values for item in selected):
            self.selectNextItemsAfterRemoval(values)
        self.updateSelection(sendViewerStatusEvent=False)
        self.sendViewerStatusEvent()

    def selectNextItemsAfterRemoval(self, removedItems):
        """Comportement générique : laisse le contrôle gérer la sélection."""
        self.updateSelection(sendViewerStatusEvent=False)

    def onSelect(self, event=None):
        """Regroupe les notifications de sélection dans un unique callback idle."""
        if not self._widget_is_available(self.widget) or self.__selectingAllItems:
            return
        if self._selection_after is None:
            self._selection_after = self.after_idle(self._update_selection_idle)

    def updateSelection(self, sendViewerStatusEvent=True):
        """Synchronise le cache avec des objets métier, jamais des iid Tcl."""
        if self._detached:
            return
        reader = getattr(self.widget, 'curselection', None)
        if self._widget_is_available(self.widget) and callable(reader):
            new_selection = list(reader())
        else:
            new_selection = []
        if new_selection != self.__curselection:
            self.__curselection = new_selection
            if sendViewerStatusEvent:
                self.sendViewerStatusEvent()

    def freeze(self):
        """Suspend les rafraîchissements graphiques, sans boucle update() imbriquée."""
        if not self._detached:
            self._manual_freezes += 1
            self.__freezeCount += 1

    def thaw(self):
        """Libère un gel graphique et exécute les rafraîchissements différés."""
        if self._manual_freezes:
            self._manual_freezes -= 1
            self.__freezeCount -= 1
            self._flush_refresh()

    def refresh(self, *args, **kwargs):
        """Rafraîchit le contrôle sans recréer ni remplacer le modèle décoré."""
        if self._detached:
            return
        if self.isRefreshSuspended():
            self._pending_full_refresh = True
            return
        if not self._widget_is_available(self.widget):
            return
        count = len(self.presentation())
        if self.isTreeViewer() and callable(getattr(self, 'getRootItems', None)):
            count = len(self.getRootItems())
        full = getattr(self.widget, 'RefreshAllItems', None)
        schedule = getattr(self.widget, 'scheduleRefresh', None)
        if callable(full):
            full(count)
        elif callable(schedule):
            schedule(count)
        elif callable(getattr(self, '_refresh_tasks', None)):
            self._refresh_tasks()
        elif callable(getattr(self, 'refresh_items', None)):
            self.refresh_items()

    def refreshItems(self, *items):
        """Met à jour les objets présents ; déduplique et diffère si nécessaire."""
        if self._detached:
            return
        items = tuple({id(item): item for item in items if item in self.presentation()}.values())
        if self.isRefreshSuspended():
            self._pending_refresh_items.update((id(item), item) for item in items)
            return
        if not items or not self._widget_is_available(self.widget):
            return
        partial = getattr(self.widget, 'RefreshItems', None)
        if callable(partial):
            partial(*items)
        elif callable(getattr(self, 'refresh_items', None)):
            self.refresh_items(*items)
        else:
            self.refresh()

    def select(self, items):
        """Sélectionne les objets disponibles et synchronise la sélection réelle.

        Args :
            items (list) : Liste des objets à sélectionner.
        """
        if not self._widget_is_available(self.widget):
            return
        selector = getattr(self.widget, 'select', None)
        if callable(selector):
            selector(list(items))
            self.updateSelection()

    def curselection(self, forceUpdate=False):
        """Retourne une copie du cache, actualisé sur demande."""
        if forceUpdate:
            self.updateSelection(sendViewerStatusEvent=False)
        return list(self.__curselection)

    def curselectionIsInstanceOf(self, class_):
        """Vérifie si la sélection courante est une instance de class_."""
        return all((isinstance(item, class_) for item in self.curselection()))

    def isselected(self, item):
        """Retourne True si l'élément donné est sélectionné."""
        return item in self.curselection()

    def select_all(self):
        """Sélectionne tous les objets autorisés par le contrôle."""
        if not self._widget_is_available(self.widget):
            return
        self.__selectingAllItems = True
        try:
            selector = getattr(self.widget, 'select_all', None)
            if callable(selector):
                selector()
        finally:
            self.endOfSelectAll()

    def endOfSelectAll(self):
        """Termine la sélection groupée et lit les objets réellement sélectionnés."""
        self.__selectingAllItems = False
        self.updateSelection()

    def clear_selection(self):
        """Désélectionne les objets via l'API métier du contrôle."""
        if not self._widget_is_available(self.widget):
            return
        clear = getattr(self.widget, 'clear_selection', None)
        if callable(clear):
            clear()
        elif callable(getattr(self.widget, 'select', None)):
            self.widget.select([])
        self.updateSelection()

    def size(self):
        """Compte les lignes réellement présentes lorsque le contrôle le permet."""
        counter = getattr(self.widget, 'GetItemCount', None)
        if self._widget_is_available(self.widget) and callable(counter):
            return counter()
        return len(self.presentation())

    def presentation(self):
        """Retourne les objets de domaine que cette visionneuse affiche actuellement."""
        try:
            return self.__presentation
        except AttributeError:
            return []

    def setPresentation(self, presentation):
        """Remplace explicitement la présentation, notamment pour l'agrégation.

        Les filtres et trieurs partagés avec la nouvelle chaîne sont conservés.
        Un remplacement pendant une opération gelée n'est pas autorisé, car le
        dégel devrait alors être appliqué à une autre collection.
        """
        old = self.presentation()
        if presentation is old:
            return
        if self._detached or self.isRefreshSuspended():
            raise RuntimeError('Impossible de remplacer la présentation fermée ou gelée')
        self.removeObserver(self.onPresentationChanged)
        self.removeObserver(self.onNewItem)
        sort_listener = getattr(self, 'onSortOrderChanged', None)
        sort_topic = getattr(old, 'sortEventType', None)
        if callable(sort_listener) and callable(sort_topic):
            pub.unsubscribe(sort_listener, sort_topic())
        current, keep = presentation, set()
        while current is not None and id(current) not in keep:
            keep.add(id(current))
            unwrap = getattr(current, 'observable', None)
            current = unwrap() if callable(unwrap) else None
        self._release_presentation(old, keep=keep)
        # domainObjectsToView() peut avoir changé lors du passage à une autre
        # agrégation ; il ne doit pas être libéré comme un décorateur du viewer.
        self._domain_collection = self.domainObjectsToView()
        self.__presentation = presentation
        self.registerPresentationObservers()

    def widgetCreationKeywordArguments(self):
        """Retourne les options supplémentaires de construction du contrôle."""
        return {}

    def isTreeViewer(self):
        """Indique si la vue est une vue arborescente."""
        raise NotImplementedError

    def isViewerContainer(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isShowingTasks(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isShowingEffort(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isShowingCategories(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isShowingNotes(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isShowingAttachments(self):
        """Indique une capacité spécialisée, absente par défaut."""
        return False

    def isRefreshSuspended(self) -> bool:
        """Indique si les rafraîchissements sont suspendus.

            Les opérations de lecture et d'écriture peuvent être
            imbriquées. Le compteur doit revenir à zéro avant
            d'autoriser un nouveau rafraîchissement.
            """
        return self.__freezeCount > 0

    def visibleColumns(self):
        """
        Retourne une liste des colonnes visibles du widget.

        La colonne Subject reste toujours visible.
        """
        # return [itemctrltk.Column('subject', _('Subject'))]
        return [self.widget.popupColumn()]

    def bitmap(self):
        """Retourne le bitmap qui représente cette visionneuse.

        Utilisé pour l'objet du menu contextuel 'Viewer->New viewer', par exemple.
        """
        return self.defaultBitmap

    def settingsSection(self):
        """Retourner la section Paramètres de cette visionneuse."""
        section = self.__settingsSection
        if self.__use_separate_settings_section and self.__instanceNumber > 0:
            section += str(self.__instanceNumber)
            if not self.settings.has_section(section):
                self.settings.add_section(
                    section, copyFromSection=self.previousSettingsSection()
                )
        return section

    def previousSettingsSection(self):
        """Retourne la section de paramètres de la visionneuse précédente
        de cette classe.
        """
        previousSectionNumber = self.__instanceNumber - 1
        while previousSectionNumber > 0:
            previousSection = self.__settingsSection + str(
                previousSectionNumber
            )
            if self.settings.has_section(previousSection):
                return previousSection
            previousSectionNumber -= 1
        return self.__settingsSection

    def hasModes(self):
        """Indique si le viewer propose plusieurs modes de présentation."""
        return False

    def getModeUICommands(self):
        """Retourne les commandes de changement de mode."""
        return []

    def isSortable(self):
        """Indique si le viewer permet un tri métier."""
        return False

    def getSortUICommands(self):
        """Retourne les commandes disponibles de tri."""
        return []

    def isSearchable(self):
        """Indique si une recherche est proposée."""
        return False

    def hasHideableColumns(self):
        """Indique si des colonnes peuvent être masquées."""
        return False

    def getColumnUICommands(self):
        """Retourne les commandes de visibilité des colonnes."""
        return []

    def isFilterable(self):
        """Indique si le viewer possède des filtres."""
        return False

    def getFilterUICommands(self):
        """Retourne les commandes de filtrage."""
        return []

    def supportsRounding(self):
        """Indique si le viewer propose un arrondi des durées."""
        return False

    def getRoundingUICommands(self):
        """Retourne les commandes d’arrondi."""
        return []

    def createToolBarUICommands(self):
        """Assemble les groupes de commandes non vides et leurs séparateurs."""
        # table = wx.AcceleratorTable(
        #     [
        #         (wx.ACCEL_CMD, ord("X"), wx.ID_CUT),
        #         (wx.ACCEL_CMD, ord("C"), wx.ID_COPY),
        #         (wx.ACCEL_CMD, ord("V"), wx.ID_PASTE),
        #         (wx.ACCEL_NORMAL, wx.WXK_RETURN, wx.ID_EDIT),
        #         (wx.ACCEL_CTRL, wx.WXK_DELETE, wx.ID_DELETE),
        #     ]
        # )
        # self.SetAcceleratorTable(table)
        commands = []
        for factory in (self.createClipboardToolBarUICommands,
                        self.createCreationToolBarUICommands,
                        self.createEditToolBarUICommands,
                        self.createActionToolBarUICommands,
                        self.createModeToolBarUICommands):
            group = tuple(factory())
            if group:
                if commands:
                    commands.append(None)
                commands.extend(group)
        return tuple(commands)

    # def separator(uiCommands, *otherUICommands):
    #     """Retourne un ensemble d'uiCommands."""
    #     return (None,) if (uiCommands and any(otherUICommands)) else ()
    #
    # clipboardSeparator = separator(
    #     clipboardToolBarUICommands,
    #     creationToolBarUICommands,
    #     editToolBarUICommands,
    #     actionToolBarUICommands,
    #     modeToolBarUICommands,
    # )
    # creationSeparator = separator(
    #     creationToolBarUICommands,
    #     editToolBarUICommands,
    #     actionToolBarUICommands,
    #     modeToolBarUICommands,
    # )
    # editSeparator = separator(
    #     editToolBarUICommands,
    #     actionToolBarUICommands,
    #     modeToolBarUICommands,
    # )
    # actionSeparator = separator(actionToolBarUICommands, modeToolBarUICommands)
    #
    # return (
    #     clipboardToolBarUICommands
    #     + clipboardSeparator
    #     + creationToolBarUICommands
    #     + creationSeparator
    #     + editToolBarUICommands
    #     + editSeparator
    #     + actionToolBarUICommands
    #     + actionSeparator
    #     + modeToolBarUICommands
    # )

    def getToolBarPerspective(self):
        """Lit la configuration persistante de la barre d’outils."""
        return self.settings.get(self.settingsSection(), 'toolbarperspective')

    def saveToolBarPerspective(self, perspective):
        """Enregistre la configuration de la barre d’outils."""
        self.settings.set(
            self.settingsSection(), 'toolbarperspective', perspective
        )

    def createClipboardToolBarUICommands(self):  # TODO? : Manque les bindings !
        """Construit les commandes de presse-papiers de la barre d'outils."""
        # cutCommand = uicommand.EditCut(viewer=self)
        # copyCommand = uicommand.EditCopy(viewer=self)
        # pasteCommand = uicommand.EditPaste(viewer=self)
        # cutCommand.bind(self, wx.ID_CUT)
        # copyCommand.bind(self, wx.ID_COPY)
        # pasteCommand.bind(self, wx.ID_PASTE)
        # return cutCommand, copyCommand, pasteCommand
        return (uicommand.EditCut(viewer=self), uicommand.EditCopy(viewer=self),
                uicommand.EditPaste())

    def createCreationToolBarUICommands(self):
        """UI commands for creating new items."""
        return ()

    def createEditToolBarUICommands(self):  # TODO? : Manque les bindings !
        """Construit les commandes d'édition et de suppression."""
        self.deleteUICommand = uicommand.Delete(viewer=self)
        return (uicommand.Edit(viewer=self), self.deleteUICommand)

    def createActionToolBarUICommands(self):
        """UI commands for actions."""
        return ()

    def createModeToolBarUICommands(self):
        """UI commands for mode switches (e.g. list versus tree mode)."""
        return ()

    def newItemDialog(self, *args, **kwargs):
        """Ouvre une fenêtre de dialogue pour créer un nouvel item."""
        bitmap = kwargs.pop('bitmap')
        newItemCommand = self.newItemCommand(*args, **kwargs)
        newItemCommand.do()
        return self.editItemDialog(
            newItemCommand.items, bitmap, items_are_new=True
        )

    def newSubItemDialog(self, bitmap):
        """Ouvre une fenêtre de dialogue pour créer un sous-item."""
        newSubItemCommand = self.newSubItemCommand()
        newSubItemCommand.do()
        return self.editItemDialog(newSubItemCommand.items, bitmap, items_are_new=True)

    def editItemDialog(self, items, bitmap, columnName='', items_are_new=False):
        """Ouvre la fenêtre d'édition pour un item."""
        Editor = self.itemEditorClass()
        return Editor(
            self.winfo_toplevel(),
            items,
            self.settings,
            self.presentation(),
            self.taskFile,
            bitmap=bitmap,
            columnName=columnName,
            items_are_new=items_are_new
        )

    def itemEditorClass(self):
        """Retourne la classe d’éditeur métier à définir dans la sous-classe."""
        raise NotImplementedError

    def newItemCommand(self, *args, **kwargs):
        """Construit la commande de création dans la présentation."""
        return self.newItemCommandClass()(self.presentation(), *args, **kwargs)

    def newItemCommandClass(self):
        """Retourne la classe de création métier à définir dans la sous-classe."""
        raise NotImplementedError

    def newSubItemCommand(self):
        """Construit une commande de création sous les objets sélectionnés."""
        return self.newSubItemCommandClass()(
            self.presentation(), self.curselection()
        )

    def newSubItemCommandClass(self):
        """Retourne la classe de création des sous-objets."""
        raise NotImplementedError

    def deleteItemCommand(self):
        """Construit la commande de suppression de la sélection."""
        return self.deleteItemCommandClass()(
            self.presentation(), self.curselection()
        )

    def deleteItemCommandClass(self):
        """Retourne la classe de suppression métier."""
        return command.DeleteCommand

    def cutItemCommand(self):
        """Construit la commande de coupe de la sélection."""
        return self.cutItemCommandClass()(
            self.presentation(), self.curselection()
        )

    def cutItemCommandClass(self):
        """Retourne la classe de coupe métier."""
        return command.CutCommand

    def pasteItemCommand(self):
        """Construit une commande de collage vers la présentation courante."""
        return self.pasteItemCommandClass()(self.presentation())

    def pasteItemCommandClass(self):
        """Retourne la classe de commande de collage par défaut."""
        return command.PasteCommand

    def getSupportedPasteTypes(self):
        """Retourne les types acceptés ; None conserve le contrat historique."""
        return None

    def onEditSubject(self, item, newValue):
        """Applique une modification de sujet avec une commande annulable."""
        command.EditSubjectCommand(items=[item], newValue=newValue).do()

    def onEditDescription(self, item, newValue):
        """Applique une modification de description avec une commande annulable."""
        command.EditDescriptionCommand(items=[item], newValue=newValue).do()

    def getItemTooltipData(self, item):
        """Retourne la description dans le format structuré des infobulles Tk."""
        description = getattr(item, 'description', None)
        if callable(description):
            description = description()
        if not description:
            return []
        return [(None, str(description).splitlines())]

    # Nouvelles méthodes
    def _widget_is_available(self, widget):
        """Teste l'existence Tcl sans supposer que le widget est encore vivant."""
        if getattr(self, '_detached', False) or widget is None:
            return False
        try:
            return bool(widget.winfo_exists())
        except tk.TclError:
            return False

    def _subscribe(self, listener, topic):
        """Enregistre une souscription PubSub appartenant à ce viewer."""
        pair = (listener, topic)
        if pair not in self._subscriptions:
            pub.subscribe(listener, topic)
            self._subscriptions.append(pair)

    def _unsubscribe(self, listener, topic):
        """Retire uniquement une souscription enregistrée par ce viewer."""
        pair = (listener, topic)
        if pair in self._subscriptions:
            pub.unsubscribe(listener, topic)
            self._subscriptions.remove(pair)

    def _show_balloon(self, name, target, title, message):
        """Utilise le contrat du gestionnaire Task Coach, sans gêner le travail."""
        if not self._widget_is_available(target):
            return
        manager = getattr(self.winfo_toplevel(), 'AddBalloonTip', None)
        if callable(manager):
            try:
                manager(self.settings, name, target, title=title, message=message)
            except Exception:
                log.exception('Impossible d’afficher le conseil %s', name)

    def _begin_model_operation(self, kind):
        """Associe chaque gel de collection à une opération identifiée."""
        if self._detached:
            return
        self.__freezeCount += 1
        self._model_freezes[kind] += 1
        try:
            freeze = getattr(self.presentation(), 'freeze', None)
            if callable(freeze):
                freeze()
        except Exception:
            self._model_freezes[kind] -= 1
            self.__freezeCount -= 1
            raise

    def _end_model_operation(self, kind, *, full_refresh=False):
        """Garde la vue gelée pendant thaw(), qui peut émettre des événements."""
        if self._detached or not self._model_freezes[kind]:
            return
        self._model_freezes[kind] -= 1
        self._pending_full_refresh |= full_refresh
        try:
            thaw = getattr(self.presentation(), 'thaw', None)
            if callable(thaw):
                thaw()
        finally:
            self.__freezeCount -= 1
        self._flush_refresh()

    def _flush_refresh(self):
        """Exécute le rafraîchissement différé et publie le statut une fois dégelé."""
        if self._detached or self.isRefreshSuspended():
            return
        full = self._pending_full_refresh
        items = tuple(self._pending_refresh_items.values())
        status = self._pending_status
        self._pending_full_refresh = self._pending_status = False
        self._pending_refresh_items.clear()
        if full:
            self.refresh()
        elif items:
            self.refreshItems(*items)
        if full or items or status:
            self.updateSelection(sendViewerStatusEvent=False)
            self.sendViewerStatusEvent()

    def destroy(self):
        """Détache le viewer avant la destruction Tk de ses enfants."""
        if not getattr(self, '_detached', False):
            try:
                self.detach()
            finally:
                tk.Frame.destroy(self)
        else:
            tk.Frame.destroy(self)

    def _on_viewer_destroy(self, event):
        """Nettoie aussi si Tk détruit directement le panneau ou son parent."""
        if event.widget is self and not self._detached:
            self.detach()

    def _release_presentation(self, presentation, *, keep=()):
        """Désabonne les décorateurs exclusifs sans toucher au domaine partagé.

        CollectionDecorator.detach() parcourt récursivement observable(). Lors
        d'un changement d'agrégation, ce parcours pourrait atteindre une chaîne
        encore utilisée. On libère donc les observateurs propres à chaque étage.
        DeletedFilter possède en outre un abonnement direct à Publisher.
        """
        current = presentation
        seen = set(keep)
        while current is not None and current is not self._domain_collection and id(current) not in seen:
            seen.add(id(current))
            unwrap = getattr(current, 'observable', None)
            next_collection = unwrap() if callable(unwrap) else None
            callback = getattr(current, 'onObjectMarkedDeletedOrNot', None)
            if getattr(callback, '__self__', None) is current:
                patterns.Publisher().removeObserver(callback)
            remove = getattr(current, 'removeInstance', None)
            if callable(remove):
                remove()
            current = next_collection

    def SetFocus(self, *args, **kwargs):
        """Alias historique redirigeant le focus vers le contrôle Tk."""
        self.focus_set(*args, **kwargs)

    def _update_selection_idle(self):
        """Consomme le callback en attente avant de notifier les observateurs."""
        self._selection_after = None
        if not self._detached:
            self.updateSelection()


class CategorizableViewerMixin(object):
    """Mixin class for categorizable viewers."""

    def getItemTooltipData(self, item):
        """Ajoute les catégories associées au contenu de l’info-bulle."""
        return [
            ('folder_blue_arrow_icon',
             [', '.join(sorted([cat.subject() for cat in item.categories()]))
              ] if item.categories() else []
             )
        ] + super().getItemTooltipData(item)


class WithAttachmentsViewerMixin(object):
    """Mixin class for viewers with attachments."""

    def getItemTooltipData(self, item):
        """Retourne les données de l'info-bulle pour un élément."""
        return [
            ('paperclip_icon',
             sorted([str(attachment) for attachment in item.attachments()]),
             )
        ] + super().getItemTooltipData(item)


class ListViewer(Viewer):
    """Classe de base pour les vues en liste.
    
    Interface logique attendue par VirtualListCtrl.
    Hérite de Viewer.

    Cette classe est utilisée pour afficher des objets dans une vue en liste,
    contrairement à une vue arborescente.
    Elle implémente des méthodes spécifiques pour gérer les objets sous forme de liste.

    Explication des méthodes :

    isTreeViewer : Retourne False car cette classe ne représente pas une vue arborescente, mais une vue en liste.
    visibleItems : Cette méthode génère tous les éléments visibles dans la présentation en les itérant.
    getItemWithIndex : Récupère un élément particulier dans la liste en fonction de son index.
    getIndexOfItem : Donne l'index d'un élément particulier dans la présentation.
    selectNextItemsAfterRemoval : Cette méthode est utilisée pour sélectionner les éléments après la suppression.
     Dans ce cas, elle ne fait rien, car les contrôles de liste gèrent cette sélection automatiquement.
    """

    def isTreeViewer(self):
        """
        Indique si la vue est une vue arborescente.

        Returns :
            (bool) : False, car cette vue est une vue en liste et non en arbre.
        """
        return False

    def visibleItems(self):
        """
        Itère sur les éléments visibles dans la présentation.

        Yields :
            Chaque objet visible dans la présentation.
        """
        for item in self.presentation():
            yield item

    def getItemCount(self):
        """
        Retourne le nombre total d’éléments à afficher.
        """
        return len(self.presentation())

    def getItemWithIndex(self, index):
        """
        Récupère un élément spécifique dans la présentation en fonction de son index.

        Args :
            index (int) : L'index de l'élément à récupérer.

        Returns :
            L'objet à l'index spécifié.
        """
        return self.presentation()[index]

    def getItemText(self, domain_object, column_name=None):
        """Rend un sujet métier ou une valeur d'un objet de type mapping."""
        if column_name in (None, 0):
            column_name = 'subject'
        if isinstance(domain_object, Mapping):
            return str(domain_object.get(column_name, ''))
        if isinstance(column_name, str):
            value = getattr(domain_object, column_name, None)
            if value is not None:
                return str(value() if callable(value) else value)
        return str(domain_object)

    def getItemImage(self, domain_object, column_name=None):
        """
            (Optionnel) retourne une image Tkinter (PhotoImage).
            """
        return None

    def getItemTooltipData(self, domain_object):
        """Conserve le format (icône, lignes) du gestionnaire d'info-bulles."""
        return super().getItemTooltipData(domain_object)

    def getIndexOfItem(self, item):
        """
            Récupère l'index d'un élément spécifique dans la présentation.

            Args :
                item (object) : L'objet dont on souhaite connaître l'index.

            Returns :
                (int) : L'index de l'objet dans la présentation.
            """
        return self.presentation().index(item)

    def selectNextItemsAfterRemoval(self, removedItems):
        """Sélectionne la ligne la plus proche encore présente."""
        items = list(self.presentation())
        index = min(getattr(self, '_last_list_index', 0), len(items) - 1)
        self.select([items[index]] if items else [])

    def updateSelection(self, *args, **kwargs):
        """Mémorise l'indice de la sélection pour une suppression ultérieure."""
        super().updateSelection(*args, **kwargs)
        selected = self.curselection()
        if selected and selected[0] in self.presentation():
            self._last_list_index = self.getIndexOfItem(selected[0])


class TreeViewer(Viewer):
    """Classe de base pour les visualiseurs en arborescence.
    
    Hérite de Viewer.

    **Explication des méthodes** :

    onItemExpanded et onItemCollapsed : Gèrent les événements d'expansion
     ou de réduction des nœuds d'un arbre.

    expandAll et collapseAll : Permettent d'expander ou de réduire tous
     les éléments de manière récursive.

    select et selectNextItemsAfterRemoval : Sélectionnent des éléments,
     en expandeant leurs parents si nécessaire,
     et sélectionnent des éléments après suppression.

    visibleItems : Itère sur les éléments visibles dans l'arbre,
     y compris leurs enfants.

    getRootItems, getItemParent, et children : Gèrent la relation parent-enfant
     dans l'arbre.
    """

    def __init__(self, *args, **kwargs):
        """Mémorise la position de sélection avant la construction du viewer."""
        log.debug('TreeViewer : Initialisation du visualiseur en arborescence.')
        self.__selectionIndex = 0
        super().__init__(*args, **kwargs)
        log.debug('TreeViewer : Initialisé !')

    def onItemExpanded(self, event=None):
        """Adapte un événement explicite d'ouverture au setter métier."""
        self.__handleExpandedOrCollapsedItem(event, True)

    def onItemCollapsed(self, event=None):
        """Adapte un événement explicite de fermeture au setter métier."""
        self.__handleExpandedOrCollapsedItem(event, False)

    # def __handleExpandedOrCollapsedItem(self, event, expanded):
    #     """
    #     Gère les changements d'état d'expansion ou de collapse d'un élément.
    #
    #     Args :
    #         event : (wx.Event) L'événement lié à l'expansion ou au collapse.
    #         expanded (bool) : Indique si l'élément doit être expansé ou réduit.
    #     """

    def setItemExpanded(self, item, expanded):
        """Persiste l'expansion sans reconstruire l'arbre pendant TreeviewOpen."""
        if item is None or self.getItemExpanded(item) == bool(expanded):
            return
        item.expand(bool(expanded), context=self.settingsSection(), notify=False)
        if self.isRefreshSuspended():
            self._pending_refresh_items[id(item)] = item
        else:
            partial = getattr(self.widget, 'RefreshItems', None)
            if callable(partial) and self._widget_is_available(self.widget):
                partial(item)

    def expandAll(self):
        """Modifie toutes les branches du modèle et rafraîchit une seule fois."""
        for item in self.visibleItems():
            item.expand(True, context=self.settingsSection(), notify=False)
        self.refresh()

    def collapseAll(self):
        """Modifie pour réduire toutes les branches du modèle
        et rafraîchit une seule fois.
        """
        for item in self.visibleItems():
            item.expand(False, context=self.settingsSection(), notify=False)
        self.refresh()

    def isAnyItemExpandable(self):
        """Indique si une branche peut changer son état d'expansion."""
        if not self.isTreeViewer() or not self._widget_is_available(self.widget):
            return False
        method = getattr(self.widget, 'isAnyItemExpandable', None)
        if callable(method):
            return bool(method())
        return any(self.get_tree_children(item) and self.getItemExpanded(item) == False for item in self.visibleItems())

    def isAnyItemCollapsable(self):
        """Indique si une branche peut changer son état d'expansion."""
        if not self.isTreeViewer() or not self._widget_is_available(self.widget):
            return False
        method = getattr(self.widget, 'isAnyItemCollapsable', None)
        if callable(method):
            return bool(method())
        return any(self.get_tree_children(item) and self.getItemExpanded(item) == True for item in self.visibleItems())

    def isTreeViewer(self):
        """Indique que cette vue est une vue arborescente."""
        return True

    def select(self, items):
        """Ouvre les ancêtres nécessaires, puis sélectionne les objets métier.

        Sélectionne les éléments spécifiés et expande leurs parents de manière récursive.

        Args :
            items (list) : La liste des éléments à sélectionner.
        """
        items = list(items)
        changed = False
        if self.isTreeViewer():
            for item in items:
                changed = self.__expandItemRecursively(item) or changed
        if changed:
            self.refresh()
        super().select(items)

    def __expandItemRecursively(self, item):
        """Ouvre les ancêtres sans récursion ni boucle sur un modèle cyclique."""
        changed, seen = False, set()
        parent = self.getItemParent(item)
        while parent is not None and id(parent) not in seen:
            seen.add(id(parent))
            if not self.getItemExpanded(parent):
                parent.expand(True, context=self.settingsSection(), notify=False)
                changed = True
            parent = self.getItemParent(parent)
        return changed

    def selectNextItemsAfterRemoval(self, removedItems):
        """Sélectionne un frère proche, le parent, ou une racine restante.

        Sélectionne les éléments suivants après la suppression de certains éléments.

        Args :
            removedItems : Liste des éléments supprimés.
        """
        parents = [self.getItemParent(item) for item in removedItems]
        parent = next(
            (p for p in parents if p is not None and p in self.presentation()),
            None
        )
        siblings = list(self.get_tree_children(parent))
        selected = siblings[
            min(len(siblings)-1, self.__selectionIndex)
        ] if siblings else parent
        self.select([selected] if selected is not None else [])

    def updateSelection(self, *args, **kwargs):
        """Met à jour la sélection courante et garde une trace de l'index sélectionné.
            """
        super().updateSelection(*args, **kwargs)
        curselection = self.curselection()
        if curselection and curselection[0] is not None:
            parent = self.getItemParent(curselection[0])
            siblings = self.get_tree_children(parent)
            self.__selectionIndex = siblings.index(curselection[0]) if curselection[0] in siblings else 0
        else:
            self.__selectionIndex = 0

    def visibleItems(self):
        """Parcourt les objets présentés dans l'ordre de l'arbre, même repliés."""
        if not self.isTreeViewer():
            yield from self.presentation()
            return
        stack = list(reversed(list(self.getRootItems())))
        seen = set()
        while stack:
            item = stack.pop()
            if item is None or id(item) in seen:
                continue
            seen.add(id(item))
            yield item
            stack.extend(reversed(list(self.get_tree_children(item))))

    def getRootItems(self):
        """Retourne les racines filtrées, dans l'ordre de la présentation."""
        presentation = self.presentation()
        root_items = getattr(presentation, 'rootItems', None)
        if callable(root_items):
            roots = {id(item) for item in root_items()}
            return [item for item in presentation if id(item) in roots]
        return [item for item in presentation if self.getItemParent(item) not in presentation]

    def getItemParent(self, item):
        """Retourne le parent métier, ou None pour une racine."""
        return item.parent() if item is not None else None

    def getItemExpanded(self, item):
        """Vérifie si un élément est expansé dans la vue actuelle."""
        return item.isExpanded(context=self.settingsSection())

    # Remplaçant de children() car tkinter a déjà ce nom de méthode.
    def get_tree_children(self, parent=None):
        """Retourne les descendants directs filtrés dans l'ordre métier."""
        if parent is None:
            return self.getRootItems()
        children = {id(child) for child in parent.children()}
        return [child for child in self.presentation() if id(child) in children]

    def getItemText(self, item):
        """Retourne le texte (sujet) associé à un élément."""
        return item.subject()

    # Nouvelle méthode pour tkinter
    def __handleExpandedOrCollapsedItem(self, event, expanded):
        """Résout le focus en objet métier ; TreeListCtrl appelle déjà le setter."""
        if not self._widget_is_available(self.widget):
            return
        lookup = getattr(self.widget, 'GetItemPyData', None)
        focus = getattr(self.widget, 'focus', None)
        if callable(lookup) and callable(focus):
            item = lookup(focus())
            if item is not None:
                self.setItemExpanded(item, expanded)

    def createModeToolBarUICommands(self):
        """Ajoute les commandes d'expansion et de réduction historiques."""
        return super().createModeToolBarUICommands() + (
            uicommand.ViewExpandAll(viewer=self), uicommand.ViewCollapseAll(viewer=self))


class ViewerWithColumns(Viewer):
    """Classe de Base pour des visualiseurs avec des colonnes."""

    def __init__(self, *args, **kwargs):
        """Prépare les colonnes avant la construction coopérative du viewer."""
        # Indique si l'initialisation est terminée.
        self.__initDone = False
        # Liste des colonnes disponibles.
        self._columns = []
        # Liste des colonnes actuellement visibles.
        self.__visibleColumns = []
        # Liste des commandes de l'interface utilisateur liées aux colonnes.
        self.__columnUICommands = []
        self._observed_column_events = set()
        super().__init__(*args, **kwargs)
        self.initColumns()
        self.__initDone = True
        # refresh permet d'afficher les listes des tâches et catégories dans les colonnes.
        self.refresh()

    def hasHideableColumns(self):
        """Indique si la visionneuse a des colonnes masquables."""
        return True

    def hasOrderingColumn(self):
        """Indique si la colonne d'ordre manuel a été appliquée au contrôle.

        Pendant createWidget(), le registre de visibilité n'est pas encore
        appliqué. initColumns() ajuste ensuite la largeur du sujet par nom.
        Cette distinction conserve le contrat d'initialisation des viewers.
        """
        return any(c.name() == 'ordering' for c in self.__visibleColumns)

    def getColumnUICommands(self):
        """Retourne les commandes de l'interface utilisateur pour gérer les colonnes."""
        if not self.__columnUICommands:
            self.__columnUICommands = self.createColumnUICommands()
        return self.__columnUICommands

    def createColumnUICommands(self):
        """Crée les commandes de l'interface utilisateur pour les colonnes."""
        raise NotImplementedError

    def refresh(self, *args, **kwargs):
        """Rafraîchit la vue si l'initialisation est terminée."""
        if self and self.__initDone:
            super().refresh(*args, **kwargs)

    def initColumns(self):
        """Applique les préférences et initialise les observateurs de colonnes."""
        for column in self.columns():
            self.initColumn(column)
        self._update_resize_column()

    def initColumn(self, column):
        """Applique une visibilité initiale et ses événements métier."""
        section = self.settingsSection()
        show = (column.name() in self.settings.getlist(section, 'columnsalwaysvisible')
                or column.name() in self.settings.getlist(section, 'columns'))
        if show and column not in self.__visibleColumns:
            self.__visibleColumns.append(column)
        elif not show and column in self.__visibleColumns:
            self.__visibleColumns.remove(column)
        self.widget.showColumn(column, show)
        column.set_shown(show)
        if show:
            self.__startObserving(column.eventTypes())
        else:
            self.__stopObserving(column.eventTypes())

    def showColumnByName(self, columnName, show=True):
        """Affiche ou masque une colonne par son nom."""
        for column in self.hideableColumns():
            if columnName == column.name():
                isVisibleColumn = self.isVisibleColumn(column)
                if show and (not isVisibleColumn) or (not show and isVisibleColumn):
                    self.showColumn(column, show)
                break

    def showColumn(self, column, show=True, refresh=True, *, persist=True):
        """Synchronise contrôle, registre, abonnements et paramètres persistants."""
        # TODO : conditionner l’écriture des préférences à if persist:
        column = self._resolve_column(column, visible=False)
        show = bool(show)
        if not show and column not in self.hideableColumns():
            return
        if show == (column in self.__visibleColumns):
            return
        self.widget.showColumn(column, show)
        column.set_shown(show)
        if show:
            self.__visibleColumns.append(column)
            self.__visibleColumns = [c for c in self.columns() if c in self.__visibleColumns]
            self.__startObserving(column.eventTypes())
        else:
            self.__visibleColumns.remove(column)
            self.__stopObserving(column.eventTypes())
        self._update_resize_column()
        self.settings.set(self.settingsSection(), 'columns', str([c.name() for c in self.__visibleColumns]))
        if refresh:
            if self.isRefreshSuspended():
                self._pending_full_refresh = True
            else:
                self.refresh()

    def hideColumn(self, visibleColumnIndex):
        """
        Masque une colonne visible par son index.

        Args:
            visibleColumnIndex (int): L'index de la colonne à masquer.
        """
        column = self.visibleColumns()[visibleColumnIndex]
        self.showColumn(column, show=False)

    def columns(self):
        """
        Retourne toutes les colonnes disponibles dans la visionneuse.

        Returns :
            (list) : Liste des colonnes.
        """
        return self._columns

    def selectableColumns(self):
        """
        Retourne les colonnes sélectionnables.

        Returns :
            (list) : Liste des colonnes sélectionnables.
        """
        return self._columns

    def isVisibleColumnByName(self, columnName):
        """Teste la visibilité logique d'un nom de colonne."""
        return any(c.name() == columnName for c in self.visibleColumns())

    def isVisibleColumn(self, column):
        """Teste la visibilité logique d'une description Column."""
        return column in self.visibleColumns()

    def visibleColumns(self):
        """Retourne les Column visibles, dans l'ordre logique du contrôle."""
        if not self.__initDone:
            if not hasattr(self, 'settings'):
                return [c for c in self._columns if c.is_shown()]
            section = self.settingsSection()
            names = set(self.settings.getlist(section, 'columns'))
            names.update(self.settings.getlist(section, 'columnsalwaysvisible'))
            return [c for c in self._columns if c.name() in names]
        return list(self.__visibleColumns)

    def hideableColumns(self):
        """
        Retourne les colonnes qui peuvent être masquées.

        Returns :
            Liste des colonnes masquables.
        """
        return [column for column in self._columns if column.name() not in self.settings.getlist(self.settingsSection(), 'columnsalwaysvisible')]

    def isHideableColumn(self, visibleColumnIndex):
        """Indique si la colonne visible désignée peut être masquée."""
        column = self.visibleColumns()[visibleColumnIndex]
        unhideableColumns = self.settings.getlist(self.settingsSection(), 'columnsalwaysvisible')
        return column.name() not in unhideableColumns

    def getColumnWidth(self, columnName):
        """
        Retourne la largeur d'une colonne recherchée par son nom.

        Args:
            columnName (str): Le nom de la colonne.

        Returns:
            (int): La largeur de la colonne.
        """
        columnWidths = self.settings.getdict(self.settingsSection(), 'columnwidths')
        defaultWidth = 28 if columnName == 'ordering' else 100
        return columnWidths.get(columnName, defaultWidth)

    def onResizeColumn(self, column, width):
        """
        Gère le redimensionnement d'une colonne et met à jour les paramètres.

        Args:
            column: La colonne redimensionnée.
            width (int): La nouvelle largeur de la colonne.
        """
        columnWidths = self.settings.getdict(
            self.settingsSection(), 'columnwidths'
        )
        columnWidths[column.name()] = width
        self.settings.setdict(
            self.settingsSection(), 'columnwidths', columnWidths
        )

    def validateDrag(self, dropItem, dragItems, columnIndex):
        """Valide le réordonnancement manuel, limité aux frères en mode arbre.

        None signifie que la colonne n'est pas celle de l'ordre manuel et
        laisse la validation des autres types de déplacement au contrôleur.

        Args :
            dropItem : L'élément où l'élément est déposé.
            dragItems : Les éléments en cours de déplacement.
            columnIndex (int) : L'index de la colonne affectée.

        Returns :
            (bool | None) : True si le déplacement est valide, sinon False.
        """
        columns = self.visibleColumns()
        if (
                not isinstance(columnIndex, int) or
                not 0 <= columnIndex < len(columns) or
                columns[columnIndex].name() != 'ordering'
        ):
            return None
        dragItems = list(dragItems)
        if not dragItems or dropItem in dragItems:
            return False
        if not self.isTreeViewer():
            return True
        parent = self.getItemParent(dragItems[0])
        if any(self.getItemParent(item) != parent for item in dragItems):
            self._show_balloon(
                'treemanualordering',
                self.widget,
                _('Reordering in tree mode'),
                _('When in tree mode, manual ordering is only possible when all selected items are siblings.')
            )
            return False
        if parent != self.getItemParent(dropItem):
            self._show_balloon(
                'treechildrenmanualordering',
                self.widget,
                _('Reordering in tree mode'),
                _('When in tree mode, you can only put objects at the same level (parent).')
            )
            return False
        return True

    def getItemText(self, item, column=None):
        """Rend la colonne logique par index, nom ou objet Column.

        Args :
            item : L'élément dont on veut obtenir le texte.
            column : La colonne à utiliser pour récupérer le texte.

        Returns :
            (str) : Le texte de l'élément pour la colonne spécifiée.
        """
        if column is None:
            column = next(
                (c for c in self.columns() if c.name() == 'subject'),
                None,
            )
            if column is None:
                column = 0
        return self._resolve_column(column).render(item)

    def getItemImages(self, item, column=0):
        """Retourne les métadonnées d'images de la colonne demandée."""
        return self._resolve_column(column).imageIndices(item)

    def hasColumnImages(self, column):
        """Indique si la colonne possède un callback d'images."""
        return self._resolve_column(column).hasImages()

    def subjectImageIndices(self, item):
        """Retourne les indices normal (0) et développé (2), sans constante wx."""
        normal = item.icon(recursive=True)
        expanded = item.selectedIcon(recursive=True) or normal
        return {0: self.imageIndex.get(normal, -1), 2: self.imageIndex.get(expanded, -1)}

    def __startObserving(self, eventTypes):
        """Abonne chaque événement une seule fois, même partagé par des colonnes."""
        for eventType in eventTypes:
            if eventType in self._observed_column_events:
                continue
            if eventType.startswith('pubsub'):
                self._subscribe(self.onAttributeChanged, eventType)
            else:
                self.registerObserver(self.onAttributeChanged_Deprecated, eventType=eventType)
            self._observed_column_events.add(eventType)

    def __stopObserving(self, eventTypes):
        """Retire les événements qui ne sont plus utiles à aucune colonne visible."""
        active = {event for c in self.__visibleColumns for event in c.eventTypes()}
        for eventType in (set(eventTypes) & self._observed_column_events) - active:
            if eventType.startswith('pubsub'):
                self._unsubscribe(self.onAttributeChanged, eventType)
            else:
                patterns.Publisher().removeObserver(
                    self.onAttributeChanged_Deprecated, eventType=eventType
                )
            self._observed_column_events.remove(eventType)

    def renderCategories(self, item):
        """
        Rendre les catégories associées à un élément donné.

        Args :
            item : L'élément dont on veut afficher les catégories.

        Returns :
            (str) : Une chaîne contenant les catégories de l'élément.
        """
        return self.renderSubjectsOfRelatedItems(item, item.categories)

    def renderSubjectsOfRelatedItems(self, item, getItems):
        """
        Rendre les sujets des éléments liés (catégories ou autres relations).

        Args :
            item : L'élément pour lequel on veut afficher les sujets liés.
            getItems : (callable) Fonction pour récupérer les éléments liés.

        Returns :
            (str) : Une chaîne des sujets des éléments liés.
        """
        subjects = []
        ownItems = getItems(recursive=False)
        if ownItems:
            subjects.append(self.renderSubjects(ownItems))
        isListViewer = not self.isTreeViewer()
        if isListViewer or self.isItemCollapsed(item):
            childItems = [
                theItem
                for theItem in getItems(recursive=True, upwards=isListViewer)
                if theItem not in ownItems
            ]
            if childItems:
                subjects.append(f'({self.renderSubjects(childItems)})')
        return ' '.join(subjects)

    @staticmethod
    def renderSubjects(items):
        """
        Rendre les sujets d'une liste d'éléments.

        Args :
            items : Liste des éléments dont on veut obtenir les sujets.

        Returns :
            (str) : Une chaîne contenant les sujets des éléments, triés par ordre alphabétique.
        """
        subjects = [item.subject(recursive=True) for item in items]
        return ', '.join(sorted(subjects))

    @staticmethod
    def renderCreationDateTime(item, humanReadable=True):
        """
            Rendre la date et l'heure de création d'un élément.

            Args:
                item: L'élément dont on veut afficher la date de création.
                humanReadable (bool): Indique si la date doit être formatée de manière lisible.

            Returns:
                (str): La date et l'heure de création de l'élément.
            """
        return render.dateTime(item.creationDateTime(), humanReadable=humanReadable)

    @staticmethod
    def renderModificationDateTime(item, humanReadable=True):
        """
            Rendre la date et l'heure de modification d'un élément.

            Args :
                item : L'élément dont on veut afficher la date de modification.
                humanReadable (bool) : Indique si la date doit être formatée de manière lisible.

            Returns :
                (str) : La date et l'heure de modification de l'élément.
            """
        return render.dateTime(
            item.modificationDateTime(), humanReadable=humanReadable
        )

    def isItemCollapsed(self, item):
        """
            Vérifie si un élément est réduit dans la vue actuelle (uniquement pertinent pour les vues arborescentes).

            Args:
                item: L'élément à vérifier.

            Returns:
                (bool): True si l'élément est réduit, False sinon.
            """
        return not self.getItemExpanded(item) if self.isTreeViewer() and item.children() else False

    def _resolve_column(self, column, *, visible=True):
        """Traduit un indice visible ou un nom en description Column."""
        if isinstance(column, int):
            columns = self.visibleColumns() if visible else self.columns()
            if not 0 <= column < len(columns):
                raise IndexError(column)
            return columns[column]
        name = column if isinstance(column, str) else column.name()
        for candidate in self.columns():
            if candidate.name() == name:
                return candidate
        raise KeyError(name)

    def _update_resize_column(self):
        """Utilise le nom stable du sujet en présence d'une colonne d'ordre."""
        setter = getattr(self.widget, 'SetResizeColumn', None)
        if (callable(setter) and any(c.name() == 'ordering' for c in self.columns())
                and any(c.name() == 'subject' for c in self.__visibleColumns)):
            setter('subject')


class SortableViewerWithColumns(mixintk.SortableViewerMixin, ViewerWithColumns):
    """Classe SortableViewerWithColumns, héritant de ViewerWithColumns
    et du mixin SortableViewerMixin.

    Hérite de :
        ViewerWithColumns : Gestion des colonnes dans la visionneuse.
        SortableViewerMixin : Ajoute la capacité de tri des éléments dans la visionneuse.

    Explication des méthodes :

    initColumn : Initialise une colonne et vérifie si cette colonne est celle utilisée
                 pour le tri. Si c'est le cas, elle affiche l'icône de tri dans la colonne
                 et montre l'ordre de tri (croissant ou décroissant).
    setSortOrderAscending : Définit l'ordre de tri en croissant et met à jour
                            l'affichage de l'icône de tri pour refléter cette direction.
    sortBy : Trie les éléments par une colonne donnée. Une fois le tri effectué,
             la colonne utilisée pour le tri et la direction du tri sont affichées dans la vue.
    showSortColumn : Affiche l'icône de tri dans la colonne actuellement utilisée pour le tri.
    showSortOrder : Affiche une icône indiquant la direction du tri (une flèche
                    vers le haut pour un tri ascendant, une flèche vers le bas pour un tri descendant).
    getSortOrderImage : Retourne le nom de l'icône correspondant à la direction
                        du tri (flèche vers le haut pour le tri ascendant et
                        flèche vers le bas pour le tri descendant).

    Cette classe utilise les fonctionnalités du mixin.SortableViewerMixin pour
    ajouter des capacités de tri à la visionneuse avec colonnes.

    Les méthodes gèrent aussi bien l'initialisation des colonnes que la gestion
    du tri avec des indicateurs visuels (icônes).
    """

    def initColumn(self, column):
        """Initialise la colonne ; le tri est appliqué après toutes les colonnes."""
        super().initColumn(column)

    def setSortOrderAscending(self, *args, **kwargs):
        """
            Définit l'ordre de tri en croissant et met à jour l'affichage de l'icône de tri.

            Args :
                *args: Arguments supplémentaires pour la méthode de tri.
                **kwargs: Arguments nommés supplémentaires pour la méthode de tri.
            """
        super().setSortOrderAscending(*args, **kwargs)
        self.showSortOrder()

    def sortBy(self, *args, **kwargs):
        """
            Trie les éléments de la visionneuse par une colonne spécifique et met à jour l'affichage de l'icône de tri.

            Args:
                *args: Arguments supplémentaires pour la méthode de tri.
                **kwargs: Arguments nommés supplémentaires pour la méthode de tri.
            """
        super().sortBy(*args, **kwargs)
        self.showSortOrder()

    def showSortColumn(self):
        """Désigne la colonne du tri métier, ou efface un marqueur obsolète."""
        if self._widget_is_available(self.widget):
            column = next((c for c in self.columns() if self.isSortedBy(c.name())), None)
            self.widget.showSortColumn(column)

    def showSortOrder(self):
        """Affiche le sens de tri grâce à l'API Tkinter des en-têtes."""
        if self._widget_is_available(self.widget):
            self.showSortColumn()
            self.widget.showSortOrder(ascending=self.isSortOrderAscending())

    def getSortOrderImage(self):
        """
            Retourne l'image associée à la direction du tri.

            Returns :
                (str) : Le nom de l'icône pour indiquer le tri ascendant ou descendant.
            """
        return 'arrow_up_icon' if self.isSortOrderAscending() else 'arrow_down_icon'

    def initColumns(self):
        """Initialise les colonnes, puis synchronise le marqueur de tri."""
        super().initColumns()
        self.showSortOrder()
