# -*- coding: utf-8 -*-
"""Contrôle de liste Task Coach basé sur ttk.Treeview.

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

Le viewer possède les données et leur ordre ; le widget possède uniquement
leur représentation et les associations iid/objet. Contrairement à wx.ListCtrl
LC_VIRTUAL, ttk.Treeview matérialise toutes les lignes. Les rafraîchissements
réutilisent les lignes existantes et les demandes différées sont regroupées.
Les indices de colonne historiques sont les indices visibles (base zéro).
Les méthodes Tk doivent être appelées depuis le thread graphique.
"""

import logging
import operator
import tkinter as tk
from tkinter import ttk
from collections import defaultdict, deque
from collections.abc import Mapping

from taskcoachlib.widgetstk import itemctrltk
from taskcoachlib.widgetstk.itemctrltk import Column  # API historique

log = logging.getLogger(__name__)
_UNSET = object()


def _command(callback, *args):
    """Exécute un UICommand Task Coach ou une fonction Python ordinaire."""
    if callback is not None:
        activate = getattr(callback, 'onCommandActivate', None)
        return (activate if callable(activate) else callback)(*args)
    return None


class VirtualListCtrl(itemctrltk.CtrlWithItemsMixin,
                      itemctrltk.CtrlWithColumnsMixin, ttk.Treeview):
    """Liste plate multicolonne, compatible avec les viewers Task Coach.

    Le parent Tk et la source métier peuvent être distincts. La source fournit
    getItemWithIndex(index) et, pour les refresh sans count, getItemCount()
    ou presentation(). Les Column fournissent le rendu et le tri métier.
    Les images sont visibles uniquement dans une colonne #0 explicite ; les
    cellules ordinaires de ttk.Treeview (Tk 8.6) ne supportent pas les images.
    """

    def __init__(self, parent, columns, selectCommand=None, editCommand=None,
                 itemPopupMenu=None, columnPopupMenu=None, resizeableColumn=0,
                 *args, **kwargs):
        """Crée le widget puis initialise une fois les mixins non coopératifs."""
        if args:
            raise TypeError('VirtualListCtrl : utiliser des options nommées')
        self.__parent = kwargs.pop('dataSource', parent)
        self._columns_initialized = False
        self._destroyed = self._refreshing = False
        self._refresh_after = self._selection_after = None
        self._refresh_count = None
        self._last_selection = ()
        self._item_to_object = {}
        self._identity_to_items = {}
        self._images = {}
        self._image_list = None
        self._image_provider = kwargs.pop('imageProvider', None)
        self._appearance_tags = {}
        self._event_bindings = {}
        self.resizeableColumn = resizeableColumn
        self.dragAndDropCommand = kwargs.pop('dragAndDropCommand', None)
        kwargs.pop('settingsSection', None)
        display = kwargs.pop('displaycolumns', None)
        mixin_options = {}
        for name in ('onDropURL', 'onDropFiles', 'onDropMail', 'tooltipProvider',
                     'tooltipImageProvider', 'tooltipsEnabled', 'tooltipDelay',
                     'delay', 'headingImageProvider', 'allowLocalSort',
                     'resizeableColumnMinWidth'):
            if name in kwargs:
                mixin_options[name] = kwargs.pop(name)
        kwargs.setdefault('show', 'headings')
        kwargs.setdefault('selectmode', 'extended')
        ttk.Treeview.__init__(self, parent, **kwargs)
        self.tree = self
        self.column('#0', width=0, minwidth=0, stretch=False)
        itemctrltk.CtrlWithItemsMixin.__init__(
            self, parent, itemPopupMenu=itemPopupMenu,
            selectCommand=selectCommand, editCommand=editCommand, **mixin_options)
        itemctrltk.CtrlWithColumnsMixin.__init__(
            self, parent, columns=columns, displaycolumns=display,
            columnPopupMenu=columnPopupMenu, resizeableColumn=resizeableColumn,
            **mixin_options)
        self._columns_initialized = True
        self.bindEventHandlers()

    def setDataSource(self, dataSource):
        """Change le viewer sans modifier le parent Tk ni rafraîchir implicitement."""
        if dataSource is self:
            raise ValueError('Le contrôle ne peut pas être sa propre source')
        self._cancel_after('_refresh_after')
        self._refresh_count = None
        self.__parent = dataSource
        self._on_tooltip_leave()

    def getAdapter(self):
        """Retourne la source métier, comme TreeListCtrl.getAdapter()."""
        return self.__parent

    def getItemCount(self):
        """Retourne le nombre de lignes actuellement matérialisées."""
        return len(self.get_children('')) if not self._destroyed else 0

    GetItemCount = getItemCount

    def _source_count(self):
        """Lit le nombre de lignes de la présentation, distinct du compte Tk."""
        callback = getattr(self.__parent, 'getItemCount', None)
        if callable(callback):
            return callback()
        callback = getattr(self.__parent, 'presentation', None)
        if callable(callback):
            return len(callback())
        return self.getItemCount()

    def getItemWithIndex(self, rowIndex):
        """Retourne l'objet à l'indice de la source (et non un iid Tcl)."""
        index = operator.index(rowIndex)
        if index < 0:
            raise IndexError(index)
        return self.__parent.getItemWithIndex(index)

    def getItemText(self, domain_object, column_name=0):
        """Rend une colonne logique par son nom, sa Column ou son indice visible."""
        value = self._getColumn(column_name).render(domain_object)
        return '' if value is None else str(value)

    def getItemTooltipData(self, domainObject):
        """Retourne les sections d'info-bulle fournies par le viewer."""
        callback = getattr(self.__parent, 'getItemTooltipData', None)
        return callback(domainObject) if callable(callback) else None

    def getItemImage(self, domain_object, column_name=None):
        """Obtient une image directe ou un indice historique de la source."""
        if column_name is None:
            column_name = 0
        if not self._all_columns or (isinstance(column_name, int) and not self._visibleColumns()):
            return None
        col = self._getColumn(column_name)
        callback = getattr(self.__parent, 'getItemImage', None)
        value = callback(domain_object, col.name()) if callable(callback) else None
        if value is None or value == -1:
            callback = getattr(self.__parent, 'getItemImages', None)
            index = self._getColumnIndex(col)
            value = (callback(domain_object, index) if callable(callback) and index >= 0
                     else col.imageIndices(domain_object))
        if isinstance(value, Mapping):
            return value.get('normal', value.get(0))
        if isinstance(value, (tuple, list)):
            return value[0] if value else None
        return value

    def OnGetItemText(self, rowIndex, columnIndex):
        """Callback historique de rendu d'une cellule."""
        return self.getItemText(self.getItemWithIndex(rowIndex), columnIndex)

    def OnGetItemTooltipData(self, rowIndex, columnIndex=0):
        """Callback historique des info-bulles (indépendantes de la colonne)."""
        return self.getItemTooltipData(self.getItemWithIndex(rowIndex))

    def OnGetItemImage(self, rowIndex):
        """Callback historique de l'image de la première colonne visible."""
        return self.OnGetItemColumnImage(rowIndex, 0)

    def OnGetItemColumnImage(self, rowIndex, columnIndex):
        """Callback historique de l'image d'une cellule."""
        return self.getItemImage(self.getItemWithIndex(rowIndex), columnIndex)

    def OnGetItemAttr(self, rowIndex):
        """Retourne un dictionnaire d'options Tk au lieu de wx.ItemAttr."""
        return self._appearance(self.getItemWithIndex(rowIndex))

    def _appearance(self, obj):
        """Convertit les couleurs et polices métier neutres en options Tk."""
        options = {}
        for name, option in (('foregroundColor', 'foreground'),
                             ('backgroundColor', 'background'), ('font', 'font')):
            callback = getattr(obj, name, None)
            if not callable(callback):
                continue
            value = callback(recursive=True)
            if value is None or value == '' or value in ('SYS_COLOUR_WINDOWTEXT',
                    'SYS_COLOUR_WINDOW', 'SYS_DEFAULT_GUI_FONT'):
                continue  # hériter du thème ttk
            try:
                if option == 'font':
                    if isinstance(value, (tuple, list)) and len(value) == 3:
                        value = (value[0], int(value[1]), value[2])
                    self.tk.call('font', 'actual', value)
                else:
                    if isinstance(value, (tuple, list)) and len(value) >= 3:
                        rgb = tuple(int(v) for v in value[:3])
                        if not all(0 <= v <= 255 for v in rgb):
                            raise ValueError(rgb)
                        value = '#%02x%02x%02x' % rgb
                    self.winfo_rgb(value)
            except (tk.TclError, TypeError, ValueError):
                log.debug('Attribut graphique incompatible : %s=%r', option, value)
                continue
            options[option] = value
        return options

    def AssignImageList(self, images, which=None):
        """Conserve une séquence ou un mapping d'images Tk, sans importer wx."""
        self._image_list = images

    def GetImageList(self, which=None):
        """Retourne la collection d'images configurée."""
        return self._image_list

    def _resolve_image(self, value):
        """Résout une PhotoImage ou un indice sans créer de dépendance wx."""
        if value is None or value == -1 or value == '':
            return None
        if isinstance(value, tk.Image):
            return value
        if isinstance(value, str) and value in self.tk.splitlist(self.tk.call('image', 'names')):
            return value
        if self._image_provider is not None:
            return self._image_provider(value)
        if self._image_list is not None:
            try:
                return self._image_list[value]
            except (IndexError, KeyError, TypeError):
                pass
        return None

    def _renderItemValues(self, item):
        """Rend les colonnes de données dans l'ordre maître, même masquées."""
        return [self.getItemText(item, col) for col in self._all_columns
                if col.name() != '#0']

    def _render_row(self, obj):
        """Prépare les options d'une ligne avant toute mutation du Treeview."""
        options = {'values': self._renderItemValues(obj)}
        image = None
        if '#0' in self.get_all_column_names():
            options['text'] = self.getItemText(obj, '#0')
            image = self._resolve_image(self.getItemImage(obj, '#0'))
        options['image'] = image or ''
        return options, self._appearance(obj), image

    def _apply_row(self, iid, obj, rendered):
        """Applique les options en conservant les tags externes et les images."""
        options, appearance, image = rendered
        tags = [t for t in self.item(iid, 'tags') if not t.startswith('_tc_list_appearance_')]
        if appearance:
            key = tuple((k, str(v)) for k, v in sorted(appearance.items()))
            tag = self._appearance_tags.get(key)
            if tag is None:
                tag = '_tc_list_appearance_%d' % len(self._appearance_tags)
                self.tag_configure(tag, **appearance)
                self._appearance_tags[key] = tag
            tags.append(tag)
        self.item(iid, tags=tags, **options)
        self._setObjectForItem(iid, obj)
        if image is None:
            self._images.pop(iid, None)
        else:
            self._images[iid] = image

    def _reindex(self):
        """Reconstruit l'index d'identité ; accepte les objets non hachables."""
        index = defaultdict(list)
        for iid, obj in self._item_to_object.items():
            index[id(obj)].append(iid)
        self._identity_to_items = dict(index)

    def delete(self, *items):
        """Supprime via le mixin et libère les références d'images et d'identité."""
        if not items:
            return
        super().delete(*items)
        for iid in items:
            self._images.pop(iid, None)
        self._reindex()

    def _findItemId(self, item):
        """Recherche par identité, puis égalité, sans supposer un objet hachable."""
        for iid in self._identity_to_items.get(id(item), ()):
            if self._item_to_object.get(iid) is item and self.exists(iid):
                return iid
        for iid, obj in self._item_to_object.items():
            if (obj is item or obj == item) and self.exists(iid):
                return iid
        return None

    def getTreeItem(self, item):
        """Retourne l'iid associé à un objet métier, ou None."""
        return self._findItemId(item)

    def getIndexOfItem(self, item):
        """Retourne la position graphique actuelle d'un objet, ou -1."""
        iid = self._findItemId(item)
        return self.index(iid) if iid else -1

    def RefreshAllItems(self, count=None):
        """Synchronise la liste avec le viewer, en réutilisant les iid existants.

        Prépare le rendu avant mutation ; conserve sélection, focus et position
        de défilement. Les objets identiques réutilisent leurs lignes même
        après un tri du viewer. Un count explicite de zéro vide la liste.
        """
        if self._destroyed:
            return
        if self._refreshing:
            self.scheduleRefresh(count)
            return
        self._cancel_after('_refresh_after')
        self._refresh_count = None
        count = operator.index(self._source_count() if count is None else count)
        if count < 0:
            raise ValueError('count doit être positif ou nul')
        self._refreshing = True
        try:
            plan = []
            for i in range(count):
                obj = self.getItemWithIndex(i)
                if obj is None:
                    raise ValueError(f'Objet None à la ligne {i}')
                plan.append((obj, self._render_row(obj)))
            selected = set(self.selection())
            focused = self.focus()
            x, y = self.xview()[0], self.yview()[0]
            old = self.get_children('')
            by_identity = defaultdict(deque)
            for iid in old:
                if iid in self._item_to_object:
                    by_identity[id(self._item_to_object[iid])].append(iid)
            used = set()
            order = []
            self.cancel_edit()
            self._on_tooltip_leave()
            for obj, rendered in plan:
                queue = by_identity[id(obj)]
                iid = queue.popleft() if queue else self.insert('', 'end')
                self._apply_row(iid, obj, rendered)
                used.add(iid)
                order.append(iid)
            removed = [iid for iid in old if iid not in used]
            if removed:
                self.delete(*removed)
            self.set_children('', *order)
            self._reindex()
            restored = [iid for iid in order if iid in selected]
            if tuple(restored) != self.selection():
                self.selection_set(*restored)
            self.focus(focused if focused in used else (restored[0] if restored else ''))
            self.xview_moveto(x)
            self.yview_moveto(y)
        finally:
            self._refreshing = False
            self.onSelect()

    def RefreshItems(self, *items):
        """Actualise uniquement les objets déjà présents ; jamais d'ajout implicite."""
        if self._destroyed:
            return
        if self._refreshing:
            self.scheduleRefresh()
            return
        for obj in items:
            matches = [iid for iid in self._identity_to_items.get(id(obj), ())
                       if self.exists(iid) and self._item_to_object.get(iid) is obj]
            if not matches:
                iid = self._findItemId(obj)
                matches = [iid] if iid else []
            for iid in matches:
                stored = self._item_to_object[iid]
                self._apply_row(iid, stored, self._render_row(stored))

    def updateItemValues(self, item):
        """Actualise une ligne Tk, notamment après une édition inline."""
        if self._itemIsOk(item):
            obj = self._objectBelongingTo(item)
            if obj is not None:
                self._apply_row(item, obj, self._render_row(obj))

    def RefreshItem(self, index):
        """Actualise une ligne par son indice graphique, sans changer l'ordre."""
        rows = self.get_children('')
        index = operator.index(index)
        if 0 <= index < len(rows):
            self.updateItemValues(rows[index])

    def SetItemCount(self, count):
        """Compatibilité wx : synchronise réellement les lignes Tk avec la source."""
        self.RefreshAllItems(count)

    def DeleteAllItems(self):
        """Vide la représentation sans modifier le modèle métier."""
        self.RefreshAllItems(0)

    def scheduleRefresh(self, count=None):
        """Regroupe les demandes idle ; le dernier count gagne, même zéro."""
        if self._destroyed:
            return
        if count is not None:
            count = operator.index(count)
            if count < 0:
                raise ValueError('count doit être positif ou nul')
        self._refresh_count = count
        if self._refresh_after is None:
            self._refresh_after = self.after_idle(self._run_refresh)

    def _run_refresh(self):
        """Consomme la demande avant exécution pour autoriser une nouvelle demande."""
        self._refresh_after = None
        count, self._refresh_count = self._refresh_count, None
        if not self._destroyed:
            self.RefreshAllItems(count)

    def forceRefresh(self):
        """Reprogramme un rafraîchissement depuis la présentation courante."""
        self._cancel_after('_refresh_after')
        self.scheduleRefresh()

    def _cancel_after(self, name):
        """Annule un callback idle mémorisé par le contrôle."""
        token = getattr(self, name, None)
        setattr(self, name, None)
        if token is not None:
            try:
                self.after_cancel(token)
            except tk.TclError:
                pass

    def HitTest(self, point, *args, **kwargs):
        """Retourne (indice de ligne, région Tk, indice visible de colonne).

        Hors cellule : (-1, région, -1). Les flags wx ne sont pas reproduits.
        """
        x, y = point
        region = self.identify_region(x, y)
        if region not in ('tree', 'cell'):
            return -1, region, -1
        iid = self.identify_row(y)
        return (self.index(iid), region, self.columnIndexAt(x)) if iid else (-1, region, -1)

    def curselection(self):
        """Retourne les objets sélectionnés dans l'ordre graphique."""
        if self._destroyed:
            return []
        selected = set(self.selection())
        return [self._item_to_object[iid] for iid in self.get_children('')
                if iid in selected and iid in self._item_to_object]

    def select(self, items):
        """Remplace toute la sélection par les objets demandés, sans doublons."""
        iids = []
        seen = set()
        for obj in items:
            iid = self._findItemId(obj)
            if iid and iid not in seen:
                iids.append(iid)
                seen.add(iid)
        if str(self.cget('selectmode')) == 'browse':
            iids = iids[:1]
        self.selection_set(*iids)
        if iids:
            self.focus(iids[0])
            self.see(iids[0])
        self.onSelect()

    def clear_selection(self):
        """Supprime toute la sélection sans retirer les lignes."""
        self.selection_remove(*self.selection())
        self.onSelect()

    def select_all(self):
        """Sélectionne toutes les lignes (une seule en mode browse)."""
        rows = self.get_children('')
        if str(self.cget('selectmode')) == 'browse':
            rows = rows[:1]
        self.selection_set(*rows)
        self.onSelect()

    def Select(self, index, select=True):
        """Compatibilité wx : sélectionne ou désélectionne un indice graphique."""
        rows = self.get_children('')
        if 0 <= index < len(rows):
            if select and str(self.cget('selectmode')) == 'browse':
                self.selection_set(rows[index])
            else:
                (self.selection_add if select else self.selection_remove)(rows[index])
            self.onSelect()

    def GetFirstSelected(self):
        """Retourne le premier indice sélectionné ou -1."""
        return self.GetNextSelected(-1)

    def GetNextSelected(self, index):
        """Retourne le prochain indice sélectionné ou -1."""
        selected = set(self.selection())
        return next((i for i, iid in enumerate(self.get_children(''))
                     if i > index and iid in selected), -1)

    def GetSelectedItemCount(self):
        """Retourne le nombre de lignes sélectionnées."""
        return len(self.selection())

    def EnsureVisible(self, index):
        """Fait défiler la liste pour rendre un indice graphique visible."""
        rows = self.get_children('')
        if 0 <= index < len(rows):
            self.see(rows[index])

    def Focus(self, index):
        """Place le focus interne sur une ligne, sans prendre le focus clavier."""
        rows = self.get_children('')
        if 0 <= index < len(rows):
            self.focus(rows[index])

    def bindEventHandlers(self, selectCommand=_UNSET, editCommand=_UNSET):
        """Installe une seule fois les événements spécifiques à la liste."""
        if selectCommand is not _UNSET:
            self.selectCommand = selectCommand
        if editCommand is not _UNSET:
            self.editCommand = editCommand
        for sequence, callback in (('<<TreeviewSelect>>', self.onSelect),
                                   ('<Double-Button-1>', self.onItemActivated),
                                   ('<Return>', self.onItemActivated),
                                   ('<KP_Enter>', self.onItemActivated),
                                   ('<F2>', self._on_f2),
                                   ('<FocusIn>', self.onSetFocus),
                                   ('<Destroy>', self._on_list_destroy)):
            if sequence not in self._event_bindings:
                self._event_bindings[sequence] = self.bind(sequence, callback, add='+')

    def onSelect(self, event=None):
        """Regroupe les événements clavier, souris et sélection programmatique."""
        if not self._destroyed and not self._refreshing and self._selection_after is None:
            self._selection_after = self.after_idle(self._notify_selection)

    on_select = onSelect

    def _notify_selection(self):
        """Notifie une fois seulement les changements effectifs de sélection."""
        self._selection_after = None
        if self._destroyed or self._refreshing:
            return
        current = tuple(id(obj) for obj in self.curselection())
        if current != self._last_selection:
            self._last_selection = current
            _command(self.selectCommand)

    def onItemActivated(self, event):
        """Active l'éditeur métier ; transmet le nom logique de colonne cliquée."""
        keyboard = getattr(event, 'keysym', '') in ('Return', 'KP_Enter')
        if not keyboard and self.identify_region(event.x, event.y) not in ('tree', 'cell'):
            return None
        iid = (self.focus() or next(iter(self.selection()), '')) if keyboard else self.identify_row(event.y)
        if not self._itemIsOk(iid) or self._objectBelongingTo(iid) is None:
            return None
        if iid not in self.selection():
            self.selection_set(iid)
        self.focus(iid)
        name = None if keyboard else self.columnNameAt(event.x)
        if name is not None:
            event.columnName = name
        if self.editCommand is not None:
            _command(self.editCommand, event)
            return 'break'
        if not keyboard and name is not None and self.begin_edit(event) is not None:
            return 'break'
        return None

    def _on_f2(self, event=None):
        """Édite la première colonne visible éditable de la ligne active."""
        iid = self.focus() or next(iter(self.selection()), '')
        if self._itemIsOk(iid):
            for col in self._visibleColumns():
                if col.isEditable():
                    self.edit_item(iid, col)
                    return 'break'
        return None

    def on_left_click(self, event):
        """Alias historique ; laisse Tk gérer les modificateurs et la sélection."""
        self.onSelect(event)

    def on_right_click(self, event):
        """Alias historique de la distribution des menus du mixin."""
        return self._dispatch_popup(event)

    def onSetFocus(self, event=None):
        """Laisse FocusIn se propager aux bindtags et au gestionnaire Tk."""
        return None

    def _on_list_destroy(self, event):
        """Annule les traitements différés et libère les références du widget."""
        if event.widget is not self:
            return
        self._destroyed = True
        self._cancel_after('_refresh_after')
        self._cancel_after('_selection_after')
        self._item_to_object.clear()
        self._identity_to_items.clear()
        self._images.clear()
        self._appearance_tags.clear()
