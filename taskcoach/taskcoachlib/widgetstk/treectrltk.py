# -*- coding: utf-8 -*-
"""
Task Coach - Your friendly task manager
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

Contrôle arborescent Tkinter de Task Coach.

Les colonnes, l'édition inline, les menus et les info-bulles appartiennent
à itemctrltk ; le geste DnD appartient à draganddroptk. Ce module associe
les lignes à la présentation métier. La racine implicite de Tk est ''.
Les descendants sont construits même sous les branches fermées.
Toutes les opérations Tk doivent être exécutées dans le thread graphique.
"""

import logging
import tkinter as tk
from tkinter import ttk
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from taskcoachlib.widgetstk.draganddroptk import TreeCtrlDragAndDropMixin
from taskcoachlib.widgetstk.itemctrltk import (
    Column, CtrlWithItemsMixin, CtrlWithColumnsMixin,
)

log = logging.getLogger(__name__)


def _command(callback, *args, **kwargs):
    """Exécute un UICommand Task Coach ou une fonction Python ordinaire."""
    if callback is None:
        return None
    activate = getattr(callback, 'onCommandActivate', None)
    return (activate if callable(activate) else callback)(*args, **kwargs)


def _walk(tree, parent=''):
    """Parcourt les descendants en préordre, sans récursion Python."""
    stack = list(reversed(tree.get_children(parent)))
    while stack:
        iid = stack.pop()
        yield iid
        stack.extend(reversed(tree.get_children(iid)))


class SimpleTreeItem:
    """Petit objet de démonstration ; jamais utilisé comme modèle Task Coach."""

    def __init__(self, name: str, parent: Any = None):
        """Initialise le nom, le parent et la liste des enfants."""
        self.name = name
        self.parent = parent
        # self.children: List["SimpleTreeItem"] = []
        self.children = []

    # def __repr__(self) -> str:
    def __repr__(self):
        """Retourne une représentation lisible."""
        return f'SimpleTreeItem(name={self.name!r})'


class TreeCtrl(TreeCtrlDragAndDropMixin, ttk.Treeview):
    """Treeview autonome : déplacement graphique si aucune commande métier.

    Pour une présentation Task Coach, utiliser TreeListCtrl. Les anciens
    handlers de démonstration délèguent au mixin, sans mouvement anticipé.
    """

    # def __init__(self, parent: tk.Widget, **kwargs):
    def __init__(self, parent, **kwargs):
        """Installe le widget et le support DnD une seule fois."""
        self.dragAndDropCommand = kwargs.get('dragAndDropCommand')
        super().__init__(parent, **kwargs)

    def setup_drag_and_drop(self):
        """API historique : les bindings sont déjà installés au constructeur."""
        return None

    def on_press(self, event):
        """Délègue la pression au moteur DnD."""
        return self._on_press(event)

    def on_drag(self, event):
        """Délègue le mouvement au moteur DnD."""
        return self._on_motion(event)

    def on_release(self, event):
        """Délègue le relâchement au moteur DnD."""
        return self._on_release(event)

    def OnDrop(self, drop_item, dragged_items, part, column):
        """Déplace des lignes autonomes, ou délègue à une commande explicite."""
        if part not in (-1, 0, 1) or (drop_item and not self.exists(drop_item)):
            return
        if not drop_item and not self.allow_root_drop:
            return
        items = list(dict.fromkeys(i for i in dragged_items if i and self.exists(i)))
        if not items:
            return
        # Éliminer les descendants d'une sélection contenant déjà leur parent.
        def ancestors(iid):
            while iid:
                iid = self.parent(iid)
                if iid:
                    yield iid
        selected = set(items)
        items = [i for i in items if not selected.intersection(ancestors(i))]
        if drop_item in selected or selected.intersection(ancestors(drop_item)):
            return
        if self.dragAndDropCommand is not None:
            return _command(self.dragAndDropCommand, drop_item, items, part, column)
        parent = self.parent(drop_item) if drop_item and part else drop_item or ''
        siblings = [i for i in self.get_children(parent) if i not in items]
        index = siblings.index(drop_item) + (part == 1) if drop_item and part else len(siblings)
        self.detach(*items)
        for offset, iid in enumerate(items):
            self.move(iid, parent, index + offset)
        if drop_item and part == 0:
            self.item(drop_item, open=True)

    def rebuild_data_model(self):
        """Retourne un instantané graphique ; ne modifie aucun objet métier."""
        return [(iid, self.parent(iid)) for iid in _walk(self)]


class TreeListCtrl(CtrlWithItemsMixin, CtrlWithColumnsMixin,
                   TreeCtrlDragAndDropMixin, ttk.Treeview):
    """Arbre multicolonne connecté à un adaptateur distinct du parent Tk.

    Contrat : getRootItems() (ou children(None)) fournit les racines ;
    get_tree_children(obj) ou children(obj) fournit les enfants ordonnés.
    Les Column portent les renderers. getItemExpanded(obj) et
    setItemExpanded(obj, expanded) permettent de persister l'expansion.
    selectCommand() reçoit une notification de sélection ; editCommand(event)
    ouvre l'éditeur métier ; dragAndDropCommand(cible, objets, part, colonne)
    modifie le modèle. UICommand.onCommandActivate est également accepté.
    """

    ct_type = 0

    def __init__(self, parent: tk.Widget, adapter: Any, columns: List[Column],
                 selectCommand: Callable = None, editCommand: Callable = None,
                 dragAndDropCommand: Callable = None, itemPopupMenu=None,
                 columnPopupMenu=None, *args,
                 show_children: Optional[Callable[[], bool]] = None, **kwargs):
        """Crée le widget une fois puis initialise les mixins non coopératifs."""
        if args:
            raise TypeError('TreeListCtrl : utiliser des options nommées')
        self.__adapter = adapter
        self.__show_children = show_children
        self._columns_initialized = False
        self._item_to_object = {}
        self._object_to_item = {}
        self._identity_to_item = {}
        self._refreshing = False
        self._refresh_after = None
        self._selection_after = None
        self._drop_after = set()
        self._destroyed = False
        self._last_selection = ()
        self._images = {}
        self._image_list = None
        self._appearance_tags = {}
        self._appearance_options = {}
        self._last_open = {}
        self.dragAndDropCommand = dragAndDropCommand
        self.resizeableColumn = kwargs.pop('resizeableColumn', None)
        self.validateDragCallback = kwargs.pop('validateDrag', None)
        kwargs.pop('settingsSection', None)  # configuration du viewer, pas de Tcl
        allow_root = kwargs.pop('allow_root_drop', True)
        hover_delay = kwargs.pop('hover_expand_delay', None)
        self._image_provider = kwargs.pop('imageProvider', None)
        display = kwargs.pop('displaycolumns', None)
        mixin_options = {}
        for name in ('onDropURL', 'onDropFiles', 'onDropMail', 'tooltipProvider',
                     'tooltipImageProvider', 'tooltipsEnabled', 'tooltipDelay', 'delay',
                     'headingImageProvider', 'allowLocalSort', 'resizeableColumnMinWidth'):
            if name in kwargs:
                mixin_options[name] = kwargs.pop(name)
        kwargs.setdefault('show', 'tree headings')
        kwargs.setdefault('selectmode', 'extended')
        # --- 2. INITIALISATION DU WIDGET PARENT (CRITIQUE) ---
        # C'est ici que 'self' devient un widget Tkinter valide avec un '_w'
        ttk.Treeview.__init__(self, parent, **kwargs)
        # --- 3. ALIAS DE COMPATIBILITÉ ---
        self.tree = self
        # Définition de la 1ère colonne
        # self.column("#0", width=24, minwidth=24, stretch=False)
        self.column('#0', width=40 if self.ct_type else 24, minwidth=24, stretch=False)
        # --- 5. INITIALISATION DES MIXINS ---
        CtrlWithItemsMixin.__init__(self, parent, itemPopupMenu=itemPopupMenu,
                                   selectCommand=selectCommand, editCommand=editCommand,
                                   **mixin_options)
        CtrlWithColumnsMixin.__init__(self, parent, columns=columns,
                                     displaycolumns=display, columnPopupMenu=columnPopupMenu,
                                     resizeableColumn=self.resizeableColumn, **mixin_options)
        self._bind_events()
        # TreeCtrlDragAndDropMixin.__init__(
        #     self, parent, dragAndDropCommand=dragAndDropCommand
        # )
        # Le widget ttk.Treeview existe déjà : ne PAS appeler le __init__ du
        # mixin, car sa chaîne super() réinitialiserait le widget Tk !
        # Remplacer par :
        self.initialize_drag_support(validateDrag=self._validate_domain_drop if self.validateDragCallback else None,
                                     dragAndDropCommand=dragAndDropCommand,
                                     allow_root_drop=allow_root, hover_expand_delay=hover_delay)
        self._columns_initialized = True

    # --- Adaptateur / associations ------------------------------------------------
    def getAdapter(self):
        """Retourne le viewer, et non son conteneur Tkinter."""
        return self.__adapter

    def _hierarchical(self):
        """Indique si les descendants doivent être représentés."""
        if self.__show_children is not None:
            return bool(self.__show_children())
        callback = getattr(self.__adapter, 'isTreeViewer', None)
        return bool(callback()) if callable(callback) else True

    def _getChildrenOf(self, domain_object=None, *, hierarchical=None):
        """Respecte l'ordre/filtrage du viewer ; ne confond pas children de Tk avec une méthode."""
        adapter = self.__adapter
        if hierarchical is None:
            hierarchical = self._hierarchical()
        if domain_object is None:
            for name in ('getRootItems', 'rootItems'):
                callback = getattr(adapter, name, None)
                if callable(callback):
                    return list(callback())
            for name in ('get_domain_children', 'get_tree_children', 'children'):
                callback = getattr(adapter, name, None)
                if callable(callback):
                    return list(callback(None))
            presentation = getattr(adapter, 'presentation', None)
            if callable(presentation):
                values = presentation()
                root = getattr(values, 'rootItems', None)
                return list(root() if callable(root) and hierarchical else values)
            raise TypeError('Adaptateur sans fournisseur de racines')
        if not hierarchical:
            return []
        callback = getattr(adapter, 'get_domain_children', None)
        if callable(callback):
            return list(callback(domain_object))
        children = getattr(domain_object, 'children', None)
        presentation = getattr(adapter, 'presentation', None)
        # Le viewer actuel get_tree_children appelle parent.get_tree_children(),
        # absent de plusieurs objets métier. Préserver le chemin de production
        # historique (children + presentation) lorsque ces deux API existent.
        if children is not None and callable(presentation):
            values = list(children() if callable(children) else children)
            return [obj for obj in presentation() if obj in values]
        for name in ('get_tree_children', 'children'):
            callback = getattr(adapter, name, None)
            if callable(callback):
                return list(callback(domain_object))
        return list(children() if callable(children) else children or ())

    def _setObjectForItem(self, item, obj):
        """Synchronise les deux index, y compris les objets non hachables."""
        old = self._item_to_object.get(item)
        super()._setObjectForItem(item, obj)
        if old is not None and old is not obj:
            if self._identity_to_item.get(id(old)) == item:
                self._identity_to_item.pop(id(old), None)
            try:
                if self._object_to_item.get(old) == item:
                    self._object_to_item.pop(old, None)
            except TypeError:
                pass
        if obj is not None:
            self._identity_to_item[id(obj)] = item
            try:
                self._object_to_item[obj] = item
            except TypeError:
                pass

    def itemForObject(self, obj):
        """Retourne un iid existant ou None ; accepte un objet non hachable."""
        iid = self._identity_to_item.get(id(obj))
        if iid is None:
            try:
                iid = self._object_to_item.get(obj)
            except TypeError:
                pass
        # Les anciens viewers peuvent encore remplir directement le mapping.
        if iid and self.exists(iid):
            current = self._item_to_object.get(iid)
            if current is obj or (current is not None and current == obj):
                return iid
        for candidate, value in self._item_to_object.items():
            if value is obj and self.exists(candidate):
                return candidate
        return None

    def delete(self, *items):
        """Nettoie aussi les index d'identité et les références d'images."""
        valid = list(dict.fromkeys(i for i in items if i and self.exists(i)))
        selected = set(valid)
        roots = []
        for iid in valid:
            parent = self.parent(iid)
            while parent and parent not in selected:
                parent = self.parent(parent)
            if not parent:
                roots.append(iid)
        if not roots:
            return None
        removed = set()
        for iid in roots:
            removed.add(iid)
            removed.update(_walk(self, iid))
        objects = {iid: self._item_to_object.get(iid) for iid in removed}
        result = super().delete(*roots)
        for iid, obj in objects.items():
            if self._identity_to_item.get(id(obj)) == iid:
                self._identity_to_item.pop(id(obj), None)
            self._images.pop(iid, None)
            # itemctrltk/TreeHelperMixin traitent l'index inverse hachable.
            try:
                if self._object_to_item.get(obj) == iid:
                    self._object_to_item.pop(obj, None)
            except TypeError:
                pass
        return result

    def getItemWithIndex(self, rowIndex):
        """Retourne l'objet à l'index de présentation ou d'arbre."""
        callback = getattr(self.__adapter, 'getItemWithIndex', None)
        if callable(callback):
            return callback(rowIndex)
        return self.GetItemPyData(list(self._iter_domain_items())[rowIndex])

    def getItemText(self, domainObject, columnIndex=0):
        """Rend la colonne logique, indépendamment de son numéro physique Tcl."""
        return self._getColumn(columnIndex).render(domainObject)

    def getItemTooltipData(self, domainObject):
        """Retourne les sections d'info-bulle fournies par le viewer."""
        callback = getattr(self.__adapter, 'getItemTooltipData', None)
        return callback(domainObject) if callable(callback) else []

    def getItemImage(self, domainObject, columnIndex=0):
        """Délègue à l'adaptateur lorsqu'il fournit une image directe."""
        callback = getattr(self.__adapter, 'getItemImage', None)
        return callback(domainObject, columnIndex) if callable(callback) else None

    def GetItemData(self, item):
        """Alias historique de GetItemPyData."""
        return self.GetItemPyData(item)

    def SetItemData(self, item, data):
        """Alias historique de SetItemPyData."""
        self.SetItemPyData(item, data)

    def getItemWithId(self, item):
        """Retourne l'objet métier associé à un identifiant graphique."""
        return self.GetItemPyData(item)

    # --- Sélection / parcours ----------------------------------------------------
    def _iter_domain_items(self):
        """Parcourt les seules lignes métier dans l'ordre de l'arbre."""
        return (iid for iid in _walk(self) if self._item_to_object.get(iid) is not None)

    def GetRootItem(self):
        """Retourne la racine virtuelle Tk, jamais la première tâche."""
        return ''

    def GetItemChildren(self, item=None, recursively=False):
        """Retourne les iid enfants directs ou tous les descendants."""
        parent = '' if item is None else item
        if parent and not self.exists(parent):
            return []
        return list(_walk(self, parent) if recursively else self.get_children(parent))

    def GetChildren(self, item=None, recursively=False):
        """Alias du parcours historique."""
        return self.GetItemChildren(item, recursively)

    def GetItemCount(self):
        """Compte les lignes métier (racine exclue)."""
        return sum(1 for _ in self._iter_domain_items())

    def GetChildrenCount(self, item=None, recursively=False):
        """Compte les enfants directs ou récursifs."""
        return len(self.GetItemChildren(item, recursively))

    def ItemHasChildren(self, item):
        """Teste si une ligne existante possède des descendants directs."""
        return bool(self.GetItemChildren(item))

    # def curselection(self) -> List[Any]:
    def curselection(self):
        """Retourne les objets métier sélectionnés, jamais les iid Tcl."""
        if self._destroyed:
            return []
        return [self._item_to_object[i] for i in self.selection()
                if self._item_to_object.get(i) is not None]

    def GetSelections(self):
        """Retourne les identifiants Tcl sélectionnés."""
        return self.selection() if not self._destroyed else ()

    def _resolve_item(self, value):
        """Résout d'abord un objet métier puis, à défaut, un iid explicite."""
        iid = self.itemForObject(value)
        if iid is None and isinstance(value, str) and value and self.exists(value):
            iid = value
        return iid

    def select(self, items):
        """Remplace la sélection par des objets métier ou iid ; retourne le premier iid."""
        iids = list(dict.fromkeys(i for obj in items if (i := self._resolve_item(obj)) is not None))
        if self.cget('selectmode') == 'browse':
            iids = iids[:1]
        if self.cget('selectmode') == 'none':
            iids = []
        self.selection_set(iids)
        if iids:
            self.focus(iids[0])
        self._queue_selection()
        return iids[0] if iids else None

    def clear_selection(self):
        """Désélectionne toutes les lignes."""
        self.selection_remove(*self.selection())
        self._queue_selection()

    def select_all(self):
        """Sélectionne les objets chargés, y compris les branches repliées."""
        self.select(list(self._iter_domain_items()))

    def _queue_selection(self, event=None):
        """Regroupe les événements de sélection ; compare les objets et non les iid."""
        if not self._destroyed and not self._refreshing and self._selection_after is None:
            self._selection_after = self.after_idle(self._notify_selection)

    def _notify_selection(self):
        """Notifie une seule fois les changements réels de sélection."""
        self._selection_after = None
        if self._destroyed or self._refreshing:
            return
        current = tuple(id(obj) for obj in self.curselection())
        if current != self._last_selection:
            self._last_selection = current
            _command(self.selectCommand)

    def on_select(self, event=None):
        """Handler public de la sélection Tkinter."""
        self._queue_selection(event)

    onSelect = on_select

    # --- Construction / rafraîchissement ----------------------------------------
    def _get_item_expanded(self, obj):
        """Lit l'état métier, ou l'état local si aucun fournisseur n'existe."""
        callback = getattr(self.__adapter, 'getItemExpanded', None)
        if callable(callback):
            return bool(callback(obj))
        if id(obj) in self._last_open:
            return self._last_open[id(obj)]
        callback = getattr(obj, 'isExpanded', None)
        return bool(callback()) if callable(callback) else False

    def _renderColumnValues(self, domain_object):
        """Rend toutes les colonnes de données, y compris celles masquées."""
        return [col.render(domain_object) for col in self._all_columns if col.name() != '#0']

    def _plan_tree(self, parent_object=None):
        """Prépare un ordre parent/enfant et détecte cycles/doublons avant effacement."""
        plan = []
        seen = set()
        hierarchical = self._hierarchical()
        stack = [(None, obj) for obj in reversed(self._getChildrenOf(parent_object, hierarchical=hierarchical))]
        while stack:
            parent_index, obj = stack.pop()
            if obj is None:
                log.warning('Objet None ignoré dans la présentation')
                continue
            if id(obj) in seen:
                raise ValueError(f'Objet répété ou cycle dans la présentation : {obj!r}')
            seen.add(id(obj))
            index = len(plan)
            plan.append((parent_index, obj, self._get_item_expanded(obj)))
            stack.extend((index, child) for child in reversed(self._getChildrenOf(obj, hierarchical=hierarchical)))
        return plan

    def _insert_plan(self, plan, parent=''):
        """Insère les lignes préparées et actualise tous leurs aspects."""
        iids = []
        for parent_index, obj, expanded in plan:
            iid = self.insert(parent if parent_index is None else iids[parent_index],
                              'end', open=expanded)
            iids.append(iid)
            self._setObjectForItem(iid, obj)
            self._refreshObjectMinimally(iid, obj)
        return iids

    def _addObjectRecursively(self, parent_item, parent_object=None):
        """Ajoute tous les descendants, sans placeholder ni chargement paresseux."""
        return self._insert_plan(self._plan_tree(parent_object), parent_item or '')

    def RefreshAllItems(self, count=0):
        """Reconstruit la présentation, conserve sélection, focus et défilement."""
        if self._destroyed or self._refreshing:
            return
        self._cancel_after('_refresh_after')
        self._refreshing = True
        try:
            # Si l'adaptateur échoue en produisant la hiérarchie, ne rien effacer.
            self._last_open = {id(obj): self.tk.getboolean(self.item(iid, 'open'))
                               for iid, obj in self._item_to_object.items() if self.exists(iid)}
            plan = self._plan_tree()
            selected = self.curselection()
            focused = self.GetItemPyData(self.focus())
            x, y = self.xview()[0], self.yview()[0]
            self.StopEditing()
            self.HideTip()
            if getattr(self, '_dragActive', False) or getattr(self, '_dragStartPos', None):
                self.cancel_drag()
            roots = self.get_children('')
            if roots:
                self.delete(*roots)
            self._item_to_object.clear()
            self._object_to_item.clear()
            self._identity_to_item.clear()
            self._images.clear()
            self._insert_plan(plan)
            self._fit_hierarchy_column(plan)
            first = self.select(selected)
            focus = self.itemForObject(focused) if focused is not None else None
            self.focus(focus or first or '')
            self.xview_moveto(x)
            self.yview_moveto(y)
        finally:
            self._refreshing = False
            self._queue_selection()

    def _fit_hierarchy_column(self, plan):
        """Réserve la place des indentations et icônes de la colonne structurelle #0."""
        if '#0' in self.get_all_column_names():
            return
        depths = []
        for parent_index, _, _ in plan:
            depths.append(0 if parent_index is None else depths[parent_index] + 1)
        depth = max(depths, default=0)
        # Tk's default indent is about 20 pixels; scale with the display.
        scale = max(1.0, float(self.tk.call('tk', 'scaling')) / (4 / 3))
        width = round((24 + (20 if self.ct_type or self._images else 0) + 20 * depth) * scale)
        self.column('#0', width=max(24, width))

    def _refreshObjectMinimally(self, item, domain_object):
        """Actualise type, textes, image et apparence de la ligne."""
        self._refreshItemType(item, domain_object)
        self._refreshColumns(item, domain_object)
        self._refreshImage(item, domain_object)
        self._refreshAppearance(item, domain_object)

    def _refreshObjectCompletely(self, item, domain_object=None, *args):
        """Actualise une ligne existante sans reconstruire ses descendants."""
        obj = self.GetItemPyData(item) if domain_object is None else domain_object
        if obj is not None:
            self._refreshObjectMinimally(item, obj)

    def _refreshColumns(self, item, domain_object, check=False):
        """Délègue le rendu au gestionnaire maître de colonnes."""
        self.updateItemValues(item)

    def _refreshItemType(self, item, domain_object, check=False):
        """Synchronise le type 0 (normal), 1 (case) ou 2 (radio)."""
        self.SetItemType(item, self.getItemCTType(domain_object))

    def RefreshItems(self, *items):
        """Rafraîchit les objets concernés sans modifier la hiérarchie."""
        if self._destroyed or self._refreshing:
            return
        for obj in items:
            iid = self._resolve_item(obj)
            if iid and self.GetItemPyData(iid) is not None:
                if self.item_being_edited() == iid:
                    self.StopEditing()
                self._refreshObjectCompletely(iid)

    def scheduleRefresh(self, count=0):
        """Planifie au plus une reconstruction à la prochaine période idle."""
        if self._destroyed or self._refresh_after is not None:
            return
        self._refresh_after = self.after_idle(self._run_refresh, count)

    def _run_refresh(self, count):
        """Libère le jeton avant d'exécuter la reconstruction."""
        self._refresh_after = None
        if not self._destroyed:
            self.RefreshAllItems(count)

    def forceRefresh(self):
        """Annule un rafraîchissement en attente et en demande un nouveau."""
        self._cancel_after('_refresh_after')
        self.scheduleRefresh()

    def _cancel_after(self, name):
        """Annule un callback Tk mémorisé par ce module."""
        token = getattr(self, name, None)
        if token is not None:
            self.after_cancel(token)
            setattr(self, name, None)

    def _on_tree_destroy(self, event):
        """Annule les callbacks et libère les références propres à l'arbre."""
        if event.widget is not self:
            return
        self._destroyed = True
        self._cancel_after('_refresh_after')
        self._cancel_after('_selection_after')
        for token in self._drop_after:
            self.after_cancel(token)
        self._drop_after.clear()
        self._images.clear()
        self._appearance_tags.clear()
        self._appearance_options.clear()
        self._item_to_object.clear()
        self._object_to_item.clear()
        self._identity_to_item.clear()
        self._last_open.clear()

    # --- Apparence ---------------------------------------------------------------
    def AssignImageList(self, images, which=None):
        """Accepte une séquence ou un mapping d'images Tk indexées."""
        self._image_list = images

    def _resolve_image(self, value):
        """Traduit une image Tk ou un index via le fournisseur configuré."""
        if value is None or value == -1 or value == '':
            return None
        if isinstance(value, (tuple, list)):
            return self._resolve_image(value[0]) if value else None
        if isinstance(value, tk.Image):
            return value
        if self._image_provider is not None:
            return self._image_provider(value)
        if self._image_list is not None:
            try:
                return self._image_list[value]
            except (KeyError, IndexError, TypeError):
                return None
        if isinstance(value, str) and value in self.tk.splitlist(self.tk.call('image', 'names')):
            return value
        return None

    def _refreshImage(self, item, domain_object, column_index=0, check=False):
        """Affiche une seule image dans #0, limitation native du Treeview."""
        if self.GetItemType(item):
            return  # CheckTreeCtrl gère l'image de cochage.
        image = None
        # Le sujet reste une colonne de données ; son image occupe #0.
        candidates = sorted(self._all_columns, key=lambda col: col.name() not in ('#0', 'subject'))
        # Les callbacks d'indices du viewer supposent une imageList initialisée.
        # Ne pas les invoquer sur les viewers qui n'ont pas encore ce registre.
        if self._image_provider is not None or self._image_list is not None:
            for col in candidates:
                if col.hasImages():
                    indices = col.imageIndices(domain_object) or {}
                    value = indices.get(0, indices.get('normal')) if isinstance(indices, dict) else indices
                    image = self._resolve_image(value)
                    if image is not None:
                        break
        if image is None:
            icon = getattr(domain_object, 'icon', None)
            if callable(icon):
                name = icon(recursive=True)
                if name:
                    # Import tardif : éviter une dépendance circulaire avec guitk.
                    from taskcoachlib.guitk import artprovidertk
                    image = artprovidertk.getIcon(name)
        self._set_row_image(item, image)

    def _set_row_image(self, item, image):
        """Conserve une référence Python tant que l'image est affichée."""
        self.item(item, image=image if image is not None else '')
        if image is None:
            self._images.pop(item, None)
        else:
            self._images[item] = image

    def _refreshAppearance(self, item, obj):
        """Applique les couleurs et polices Tk via des tags réutilisables."""
        options = {}
        for name, option in (('foregroundColor', 'foreground'), ('backgroundColor', 'background'), ('font', 'font')):
            callback = getattr(obj, name, None)
            if not callable(callback):
                continue
            value = callback(recursive=True)
            if not value:
                continue
            if option != 'font' and isinstance(value, (tuple, list)) and len(value) >= 3:
                value = '#%02x%02x%02x' % tuple(int(v) for v in value[:3])
            try:
                if option == 'font':
                    self.tk.call('font', 'actual', value)
                else:
                    self.winfo_rgb(value)
            except (tk.TclError, TypeError, ValueError):
                log.debug('Apparence non compatible Tk : %s=%r', option, value)
                continue
            options[option] = value
        tags = [tag for tag in self.item(item, 'tags') if not tag.startswith('_tc_appearance_')]
        if options:
            key = tuple((name, str(value)) for name, value in sorted(options.items()))
            tag = self._appearance_tags.get(key)
            if tag is None:
                tag = f'_tc_appearance_{len(self._appearance_tags)}'
                self.tag_configure(tag, **options)
                self._appearance_tags[key] = tag
                self._appearance_options[tag] = options  # conserve les objets Font
            tags.append(tag)
        self.item(item, tags=tags)

    # --- Expansion / édition / événements ---------------------------------------
    def _bind_events(self):
        """Installe uniquement les handlers non couverts par itemctrltk et DnD."""
        self.bind('<Button-1>', self._on_left_click, add='+')
        self.bind('<Double-1>', self._on_double_click, add='+')
        self.bind('<<TreeviewSelect>>', self.on_select, add='+')
        self.bind('<<TreeviewOpen>>', self._on_tree_open, add='+')
        self.bind('<<TreeviewClose>>', self._on_tree_close, add='+')
        self.bind('<F2>', self._on_f2, add='+')
        self.bind('<Return>', self.onItemActivated, add='+')
        self.bind('<space>', self._on_space, add='+')
        self.bind('<Destroy>', self._on_tree_destroy, add='+')

    def bindEventHandlers(self, selectCommand, editCommand, dragAndDropCommand):
        """Remplace les callbacks historiques sans réinstaller les bindings."""
        self.selectCommand, self.editCommand = selectCommand, editCommand
        self.dragAndDropCommand = dragAndDropCommand

    def _is_indicator(self, event):
        """Reconnaît l'indicateur natif d'expansion du thème Tk."""
        return 'indicator' in self.identify_element(event.x, event.y).lower()

    def _is_check_icon(self, event, item):
        """Teste la véritable image de #0, pas une bande fixe de 16 pixels."""
        return (self.GetItemType(item) > 0 and self.identify_column(event.x) == '#0'
                and 'image' in self.identify_element(event.x, event.y).lower())

    def _on_left_click(self, event):
        """Ne détourne que les clics sur une case ; Tk gère Ctrl/Maj/indicateur."""
        iid = self.identify_row(event.y)
        if iid and self._is_check_icon(event, iid):
            if self.IsItemEnabled(iid):
                self.CheckItem(iid, not self.IsItemChecked(iid))
            return 'break'
        return None

    def on_left_click(self, event):
        """Alias historique du handler de clic."""
        return self._on_left_click(event)

    def show_context_menu(self, event):
        """Délègue la répartition des menus au mixin, sans liaison supplémentaire."""
        return self._dispatch_popup(event)

    def _on_right_click(self, event):
        """Alias historique du menu contextuel."""
        return self.show_context_menu(event)

    def _on_double_click(self, event):
        """Un double-clic sur l'indicateur ou une case n'ouvre pas l'éditeur."""
        iid = self.identify_row(event.y)
        if not iid or self.identify_region(event.x, event.y) not in ('tree', 'cell'):
            return None
        if self._is_indicator(event) or self._is_check_icon(event, iid):
            return 'break'
        return self.onItemActivated(event)

    def onItemActivated(self, event):
        """Transmet le nom logique de colonne à la commande d'édition."""
        keyboard = getattr(event, 'keysym', '') in ('Return', 'KP_Enter')
        iid = self.focus() if keyboard else self.identify_row(event.y)
        if not iid or self.GetItemPyData(iid) is None:
            return None
        name = None if keyboard else self.columnNameAt(event.x)
        if name is not None:
            event.columnName = name
        # Comme le wx original : double-clic/Entrée ouvre l'éditeur métier ; F2 inline.
        if self.editCommand is not None:
            _command(self.editCommand, event)
            return 'break'
        if not keyboard and name is not None and self.begin_edit(event) is not None:
            return 'break'
        return None

    def _on_f2(self, event=None):
        """Ouvre l'éditeur inline de la première colonne éditable visible."""
        iid = self.focus() or next(iter(self.selection()), '')
        if iid:
            for col in self._visibleColumns():
                if col.isEditable():
                    self.edit_item(iid, col)
                    return 'break'
        return None

    def _on_space(self, event=None):
        """Espace bascule la case de la ligne focalisée si elle est cochable."""
        iid = self.focus()
        if iid and self.GetItemType(iid):
            if self.IsItemEnabled(iid):
                self.CheckItem(iid, not self.IsItemChecked(iid))
            return 'break'
        return None

    def IsLabelBeingEdited(self):
        """Lit l'état réel du mixin d'édition inline."""
        return self.item_being_edited() is not None

    def GetLabelTextCtrl(self):
        """Retourne le véritable éditeur inline ou None."""
        return self._entry

    def StopEditing(self):
        """Annule l'édition inline via son gestionnaire propriétaire."""
        self.cancel_edit()

    def EditLabel(self, item, column=0):
        """Démarre une édition inline pour une ligne et colonne logique."""
        return self.edit_item(item, column)

    def showColumn(self, column, show=True):
        """Arrête l'édition avant de déléguer visibilité et redimensionnement."""
        self.StopEditing()
        return super().showColumn(column, show)

    def IsExpanded(self, item):
        """Retourne l'état ouvert d'un iid (racine implicitement ouverte)."""
        return True if item == '' else bool(item and self.exists(item) and self.tk.getboolean(self.item(item, 'open')))

    def _notify_expansion(self, item, expanded):
        """Transmet un changement d'expansion au setter facultatif du viewer."""
        if self._destroyed or self._refreshing:
            return
        obj = self.GetItemPyData(item)
        setter = getattr(self.__adapter, 'setItemExpanded', None)
        if obj is not None and callable(setter):
            setter(obj, expanded)

    def _on_tree_open(self, event=None):
        """Tk émet TreeviewOpen avant de définir open=True."""
        self._notify_expansion(self.focus(), True)

    def _on_tree_close(self, event=None):
        """Tk émet TreeviewClose après avoir fermé la branche."""
        self._notify_expansion(self.focus(), False)

    def _set_expanded(self, item, expanded):
        """Change l'état graphique et informe le setter facultatif du viewer."""
        if item and self.exists(item) and self.IsExpanded(item) != bool(expanded):
            self.item(item, open=expanded)
            self._notify_expansion(item, bool(expanded))

    def _expand_hover(self, item):
        """Conserve l'expansion automatique DnD dans l'état métier."""
        before = self.IsExpanded(item)
        super()._expand_hover(item)
        if not before and self.IsExpanded(item):
            self._notify_expansion(item, True)

    def Expand(self, item):
        """Ouvre graphiquement une branche déjà chargée."""
        self._set_expanded(item, True)

    def Collapse(self, item):
        """Ferme graphiquement une branche sans supprimer ses enfants."""
        self._set_expanded(item, False)

    def isAnyItemExpandable(self):
        """Indique s'il existe une branche fermée ayant des enfants."""
        return any(self.get_children(i) and not self.IsExpanded(i) for i in self._iter_domain_items())

    def isAnyItemCollapsable(self):
        """Indique s'il existe une branche ouverte ayant des enfants."""
        return any(self.get_children(i) and self.IsExpanded(i) for i in self._iter_domain_items())

    def ScrollTo(self, item):
        """Affiche une ligne en utilisant see()."""
        if item and self.exists(item):
            self.see(item)

    def debug_columns(self):
        """Journalise le registre maître et le schéma effectivement affiché."""
        log.debug('Colonnes=%r ; visibles=%r', self.get_all_column_names(), self.cget('displaycolumns'))

    # --- Glisser-déposer ---------------------------------------------------------
    def _column_at(self, x):
        """Convertit la colonne physique en indice logique visible pour DnD."""
        return self.columnIndexAt(x)

    def _get_column_index(self, x):
        """Même conversion pour les autres chemins du mixin DnD."""
        return self._column_at(x)

    def _viewer_column_index(self, column, owner=None):
        """Traduit un indice logique vers visibleColumns() du destinataire métier."""
        if not isinstance(column, int) or not 0 <= column < len(self._visibleColumns()):
            return -1
        name = self._visibleColumns()[column].name()
        visible = getattr(owner, 'visibleColumns', None)
        if not callable(visible):
            return column
        for index, col in enumerate(visible()):
            col_name = col.name() if callable(getattr(col, 'name', None)) else col
            if col_name == name:
                return index
        return -1

    def _validate_domain_drop(self, drop, dragged, column):
        """Adapte l'indice de validation au contrat du viewer actuel."""
        return self.validateDragCallback(drop, dragged, self._viewer_column_index(column, self.__adapter))

    def OnDrop(self, drop_item, dragged_items, part, column=-1):
        """Transmet les objets métier au UICommand, jamais un déplacement visuel."""
        command = self.dragAndDropCommand
        if self._destroyed or command is None or part not in (-1, 0, 1):
            return
        if drop_item and self.GetItemPyData(drop_item) is None:
            return
        if not drop_item and not self.allow_root_drop:
            return
        dragged_items = list(dict.fromkeys(dragged_items))
        if not dragged_items or any(self.GetItemPyData(i) is None for i in dragged_items):
            return
        # Évite un cycle même lorsqu'OnDrop est appelé directement.
        selected = set(dragged_items)
        ancestor = drop_item
        while ancestor:
            if ancestor in selected:
                return
            ancestor = self.parent(ancestor)
        def has_selected_parent(iid):
            while iid:
                iid = self.parent(iid)
                if iid in selected:
                    return True
            return False
        dragged = [self.GetItemPyData(i) for i in dragged_items if not has_selected_parent(i)]
        drop = self.GetItemPyData(drop_item) if drop_item else None
        # Un callable générique reçoit l'indice logique du widget ; un UICommand
        # utilise le registre visible de son viewer (encore en conversion).
        owner = getattr(command, 'viewer', None)
        index = self._viewer_column_index(column, owner)
        token = None
        def perform():
            """Exécute une fois la commande et laisse le modèle notifier le viewer."""
            self._drop_after.discard(token)
            if not self._destroyed:
                _command(command, drop, dragged, part, index)
        token = self.after_idle(perform)
        self._drop_after.add(token)

    def move_items(self, dragged_objects, drop_object, part):
        """Déplacement demandé par objets, via le même chemin que le DnD."""
        target = self.itemForObject(drop_object) if drop_object is not None else ''
        items = [self.itemForObject(obj) for obj in dragged_objects]
        if target is not None and all(items):
            return self.OnDrop(target, items, part, -1)

    def rebuild_data_model(self):
        """Retourne un instantané des relations graphiques, sans modifier le modèle."""
        return [(self.GetItemPyData(i), self.GetItemPyData(self.parent(i))) for i in self._iter_domain_items()]

    # --- API des cases ; état silencieux et état métier distincts -----------------
    def getItemCTType(self, item):
        """Type par défaut d'une ligne de cet arbre."""
        return self.ct_type

    def SetItemType(self, item, item_type):
        """Modifie les tags de type en supprimant l'ancien type."""
        if item_type not in (0, 1, 2):
            raise ValueError(f'Type de case invalide : {item_type}')
        tags = [tag for tag in self.item(item, 'tags') if tag not in ('type_checkbox', 'type_exclusive_checkbox', '0', '1', '2')]
        if item_type:
            tags.append('type_checkbox' if item_type == 1 else 'type_exclusive_checkbox')
        else:
            tags = [tag for tag in tags if tag not in ('checked', 'mixed', '_tc_disabled')]
        self.item(item, tags=tags)

    def GetItemType(self, item):
        """Retourne 0 pour normal, 1 pour checkbox, 2 pour radio."""
        if not item or not self.exists(item):
            return 0
        tags = self.item(item, 'tags')
        return 2 if 'type_exclusive_checkbox' in tags else 1 if 'type_checkbox' in tags else 0

    def GetItemCheckState(self, item):
        """Retourne True, False ou None (indéterminé)."""
        tags = self.item(item, 'tags') if item and self.exists(item) else ()
        return None if 'mixed' in tags else 'checked' in tags

    def IsItemChecked(self, item):
        """Teste uniquement l'état entièrement coché."""
        return self.GetItemCheckState(item) is True

    def IsItemEnabled(self, item):
        """Indique si la case peut recevoir un geste utilisateur."""
        return bool(item and self.exists(item) and '_tc_disabled' not in self.item(item, 'tags'))

    def EnableItem(self, item, enable=True, **kwargs):
        """Active/désactive le cochage ; ne désactive pas la ligne Tk entière."""
        tags = [tag for tag in self.item(item, 'tags') if tag != '_tc_disabled']
        if not enable:
            tags.append('_tc_disabled')
        self.item(item, tags=tags)

    def CheckItem2(self, item, checked=True, **kwargs):
        """Change silencieusement l'état graphique ; ne notifie pas le modèle."""
        if not self.GetItemType(item):
            return
        tags = [tag for tag in self.item(item, 'tags') if tag not in ('checked', 'mixed')]
        if checked is None:
            tags.append('mixed')
        elif checked:
            tags.append('checked')
        self.item(item, tags=tags)

    def CheckItem(self, item, check=True):
        """Modifie l'état d'une case ; CheckTreeCtrl ajoute la logique métier."""
        self.CheckItem2(item, check)


@dataclass(frozen=True)
class TreeCheckEvent:
    """Événement Python de cochage : iid, objet et état au moment du changement."""
    widget: Any
    item: str
    domain_object: Any
    checked: bool

    def GetItem(self):
        """Retourne l'iid Tkinter (pas un objet wx.TreeItemId)."""
        return self.item

    def IsChecked(self):
        """Retourne l'état capturé ; utilisable après un changement ultérieur."""
        return self.checked


class CheckTreeCtrl(TreeListCtrl):
    """Arbre à cases binaires/mixtes et groupes radio pouvant être décochés.

    checkCommand(event, final=...) reçoit les changements induits avec final=False,
    puis le changement déclencheur avec final=True. Le refresh ne notifie jamais.
    """

    ct_type = 1

    def __init__(self, parent, adapter, columns, selectCommand=None,
                 checkCommand=None, editCommand=None, dragAndDropCommand=None,
                 itemPopupMenu=None, columnPopupMenu=None, *args, **kwargs):
        """Initialise les états cochables et la commande avant le widget."""
        self.checkCommand = checkCommand
        self._checking = False
        self._check_images = {}
        self.getIsItemCheckable = getattr(adapter, 'getIsItemCheckable', lambda obj: True)
        self.getIsItemChecked = getattr(adapter, 'getIsItemChecked', lambda obj: False)
        self.getItemParentHasExclusiveChildren = getattr(adapter, 'getItemParentHasExclusiveChildren', lambda obj: False)
        super().__init__(parent, adapter, columns, selectCommand, editCommand,
                         dragAndDropCommand, itemPopupMenu, columnPopupMenu, *args, **kwargs)
        self.checked_image = self._checkbox_image(1, True, True)
        self.unchecked_image = self._checkbox_image(1, False, True)

    def getItemCTType(self, domain_object):
        """Détermine si l'objet est normal, checkbox ou radio exclusif."""
        if domain_object is None or not self.getIsItemCheckable(domain_object):
            return 0
        return 2 if self.getItemParentHasExclusiveChildren(domain_object) else 1

    def _checkbox_image(self, kind, state, enabled):
        """Crée une image Tk locale sans fichier d'icône ni dépendance wx."""
        key = kind, state, enabled
        if key in self._check_images:
            return self._check_images[key]
        photo = tk.PhotoImage(master=self, width=16, height=16)
        edge, mark = ('#606060', '#1866ac') if enabled else ('#a0a0a0', '#999999')
        for y in range(2, 14):
            for x in range(2, 14):
                if kind == 2:
                    d = (x - 7.5)**2 + (y - 7.5)**2
                    if d > 36:
                        continue
                    color = edge if d >= 24 else '#ffffff'
                    if state is True and d <= 10:
                        color = mark
                else:
                    color = edge if x in (2, 13) or y in (2, 13) else '#ffffff'
                    if state is True and ((4 <= x <= 7 and abs(y - (x + 3)) <= 1) or (7 <= x <= 11 and abs(y - (17 - x)) <= 1)):
                        color = mark
                if state is None and 5 <= x <= 10 and 7 <= y <= 8:
                    color = mark
                photo.put(color, (x, y))
        self._check_images[key] = photo
        return photo

    def _paint_check(self, item):
        """Actualise l'image de case/radio en fonction des tags."""
        kind = self.GetItemType(item)
        if kind:
            self._set_row_image(item, self._checkbox_image(kind, self.GetItemCheckState(item), self.IsItemEnabled(item)))

    def CheckItem2(self, item, checked=True, **kwargs):
        """Met à jour état et image, sans notification ni propagation."""
        super().CheckItem2(item, checked, **kwargs)
        self._paint_check(item)

    def EnableItem(self, item, enable=True, **kwargs):
        """Met à jour l'état interactif et l'aspect de la case."""
        super().EnableItem(item, enable, **kwargs)
        self._paint_check(item)

    def _refreshObjectMinimally(self, item, domain_object):
        """Actualise la ligne puis lit l'état de cochage depuis l'adaptateur."""
        super()._refreshObjectMinimally(item, domain_object)
        self._refreshCheckState(item, domain_object)

    def _refreshCheckState(self, item, domain_object):
        """Synchronise le cochage et l'activation suivant les ancêtres radio."""
        if not self.GetItemType(item):
            return
        self.CheckItem2(item, self.getIsItemChecked(domain_object))
        self.EnableItem(item, self._radio_ancestors_checked(item))

    def _radio_ancestors_checked(self, item):
        """Un descendant est inactif si un ancêtre radio n'est pas coché."""
        parent = self.parent(item)
        while parent:
            if self.GetItemType(parent) == 2 and not self.IsItemChecked(parent):
                return False
            parent = self.parent(parent)
        return True

    def refreshAllCheckStates(self):
        """Rafraîchit types et états, en préordre, sans envoyer de commandes."""
        for item in self._iter_domain_items():
            obj = self.GetItemPyData(item)
            self._refreshItemType(item, obj)
            if self.GetItemType(item):
                self._refreshCheckState(item, obj)
            else:
                self._refreshImage(item, obj)

    def RefreshItems(self, *items):
        """Après mise à jour ciblée, resynchronise aussi les états dépendants."""
        super().RefreshItems(*items)
        if not self._destroyed and not self._refreshing:
            self.refreshAllCheckStates()

    def CheckItem(self, item, checked=True):
        """Applique la règle d'exclusivité historique puis notifie le modèle.

        Les radios d'une même fratrie sont exclusifs ; décocher un radio
        décoche ses descendants. Changer une case parente réinitialise les
        branches radio directes. Un parent checkbox d'un radio est décoché,
        comme dans CheckTreeCtrl wx (et non coché automatiquement).
        """
        if self._checking or not self.GetItemType(item) or not self.IsItemEnabled(item):
            return
        if self.GetItemCheckState(item) is bool(checked):
            return
        checked = bool(checked)
        self._checking = True
        try:
            changed = {}
            def set_state(iid, state):
                """Enregistre uniquement les vrais changements d'une ligne cochable."""
                if self.GetItemType(iid) and self.GetItemCheckState(iid) is not state:
                    self.CheckItem2(iid, state)
                    changed[iid] = TreeCheckEvent(self, iid, self.GetItemPyData(iid), state)
            def clear_branch(iid):
                """Décoche toute une branche, sans réentrer dans CheckItem."""
                for node in (iid, *self.GetItemChildren(iid, recursively=True)):
                    set_state(node, False)
            set_state(item, checked)
            kind = self.GetItemType(item)
            for child in self.get_children(item):
                if self.GetItemType(child) == 2 or (kind == 2 and not checked):
                    clear_branch(child)
            if kind == 2 and checked:
                parent = self.parent(item)
                for sibling in self.get_children(parent):
                    if sibling != item:
                        clear_branch(sibling)
                if parent and self.GetItemType(parent) == 1:
                    set_state(parent, False)
            for iid in self._iter_domain_items():
                if self.GetItemType(iid):
                    self.EnableItem(iid, self._radio_ancestors_checked(iid))
            if self.checkCommand is not None:
                for iid, event in changed.items():
                    if iid != item:
                        self.checkCommand(event, final=False)
                self.checkCommand(changed[item], final=True)
        finally:
            self._checking = False

    def onMouseLeftDown(self, event):
        """Alias historique : pas de deuxième binding de la souris."""
        return self._on_left_click(event)

    def onItemChecked(self, event):
        """Applique un événement de cochage explicite au contrôle."""
        return self.CheckItem(event.GetItem(), event.IsChecked())
