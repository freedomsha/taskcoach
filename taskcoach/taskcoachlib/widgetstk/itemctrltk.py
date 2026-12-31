# -*- coding: utf-8 -*-
"""Contrôles des éléments et colonnes pour ttk.Treeview (Task Coach).

Les mixins sont initialisés explicitement, après ttk.Treeview.__init__.
Ils ne reconstruisent jamais le widget et ne transmettent pas les options
métier à Tcl. Le viewer reste propriétaire des objets, du tri métier et des
commandes d'édition. Les indices historiques de colonnes sont des indices
visibles, à partir de zéro ; #0 est la colonne physique d'arborescence.
"""
# La version Tkinter a déjà une couverture importante :
#  colonnes, tri, masquage, édition inline, menus contextuels, info-bulles,
#  association ligne/objet et glisser-déposer.
#  La version Tkinter ne dépend pas directement de wxPython.

import inspect
import logging
import tkinter as tk
from tkinter import ttk
from collections.abc import Mapping

from taskcoachlib.widgetstk import autowidthtk, draganddroptk, tooltiptk

log = logging.getLogger(__name__)
_UNSET = object()


def _filtered_kwargs(callback, kwargs):
    """Conserve les paramètres acceptés, sans masquer les erreurs du callback."""
    try:
        params = inspect.signature(callback).parameters
    except (TypeError, ValueError):
        return kwargs
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return kwargs
    return {k: v for k, v in kwargs.items() if k in params and
            params[k].kind in (params[k].POSITIONAL_OR_KEYWORD,
                               params[k].KEYWORD_ONLY)}


def _name(column):
    """Normalise un objet Column ou un nom logique."""
    return column.name() if isinstance(column, Column) else column


def _anchor(value):
    """Traduit les alignements historiques et Tk en ancres ttk."""
    aliases = {'left': 'w', 'right': 'e', 'centre': 'center',
               0: 'w', 1: 'e', 2: 'center', None: 'w', '': 'w'}
    value = aliases.get(value, value)
    if value not in ('n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw', 'center'):
        raise ValueError(f'Alignement de colonne invalide : {value!r}')
    return value


class Column:
    """Description logique d'une colonne, indépendante de l'instance Tk.

    Les callbacks ont les signatures historiques de Task Coach : rendu(obj,
    **options), tri(event), largeur(column, width), édition(obj, valeur).
    valueCallback peut fournir une valeur brute distincte du texte affiché.
    Les images restent des métadonnées ; ttk ne dessine pas d'image dans une
    cellule de données ordinaire.
    """

    def __init__(self, name, header=None, *eventTypes, width=100,
                 renderCallback=None, alignment='w', is_shown=True, **kwargs):
        """Enregistre les propriétés, événements et callbacks de la colonne."""
        if header is None:
            header = kwargs.pop('columnHeader', '')
        if not isinstance(name, str) or not name or (name.startswith('#') and name != '#0'):
            raise ValueError(f'Nom de colonne invalide : {name!r}')
        self._name = name
        self._header = header
        self.width = max(0, int(width))
        self.minwidth = max(0, int(kwargs.pop('minwidth', min(20, self.width))))
        self.stretch = bool(kwargs.pop('stretch', False))
        self.__eventTypes = tuple(eventTypes)
        self.__sortCallback = kwargs.pop('sortCallback', None)
        self.__resizeCallback = kwargs.pop('resizeCallback', None)
        self.__renderCallback = renderCallback or self.defaultRenderer
        self.__alignment = _anchor(alignment)
        self._is_shown = bool(is_shown)
        self.__imageIndicesCallback = kwargs.pop('imageIndicesCallback', None)
        self.__headerImageIndex = kwargs.pop('headerImageIndex', -1)
        self.__editCallback = kwargs.pop('editCallback', None)
        self.__editControlClass = kwargs.pop('editControl', None)
        self.__parse = kwargs.pop('parse', None) or (lambda value: value)
        self.__settings = kwargs.pop('settings', None)
        self.__valueCallback = kwargs.pop('valueCallback', None)
        self.__sortKey = kwargs.pop('sortKey', None)
        if kwargs:
            log.debug('Options Column non utilisées (%s) : %s', name, sorted(kwargs))

    def name(self):
        """Retourne l'identifiant stable de la colonne."""
        return self._name

    def identifier(self):
        """Alias explicite de name()."""
        return self.name()

    def header(self):
        """Retourne le libellé de l'en-tête."""
        return self._header

    def headerImageIndex(self):
        """Retourne l'indice historique de l'image d'en-tête, ou -1."""
        return self.__headerImageIndex

    def eventTypes(self):
        """Retourne les événements métier observés par le viewer."""
        return self.__eventTypes

    def setWidth(self, width):
        """Mémorise une largeur modifiée et la notifie au viewer."""
        width = max(self.minwidth, int(width))
        if width != self.width:
            self.width = width
            if self.__resizeCallback is not None:
                self.__resizeCallback(self, width)
        return self.width

    def hasSortCallback(self):
        """Indique si le tri est confié à une commande métier."""
        return self.__sortCallback is not None

    def sort(self, *args, **kwargs):
        """Exécute le callback historique de tri, s'il existe."""
        callback = self.__sortCallback
        if callback is not None:
            if not callable(callback):
                callback = callback.doCommand
            if args == (None,) and not kwargs:
                try:
                    signature = inspect.signature(callback)
                except (TypeError, ValueError):
                    pass
                else:
                    try:
                        signature.bind(*args)
                    except TypeError:
                        signature.bind()
                        return callback()
            return callback(*args, **kwargs)
        return None

    def render(self, *args, **kwargs):
        """Produit le texte affichable, y compris pour les exports avec options."""
        result = self.__renderCallback(*args, **_filtered_kwargs(self.__renderCallback, kwargs))
        return '' if result is None else str(result)

    def defaultRenderer(self, obj, **kwargs):
        """Rend la représentation textuelle de l'objet par défaut."""
        return '' if obj is None else str(obj)

    def alignment(self):
        """Retourne une ancre ttk valide."""
        return self.__alignment

    def defaultImageIndices(self, *args, **kwargs):
        """Retourne l'absence d'images, sans dépendance wx."""
        return {}

    def imageIndices(self, *args, **kwargs):
        """Retourne les métadonnées d'images fournies par le viewer."""
        callback = self.__imageIndicesCallback or self.defaultImageIndices
        return callback(*args, **kwargs)

    def hasImages(self):
        """Indique si un callback d'images a été fourni."""
        return self.__imageIndicesCallback is not None

    def is_shown(self):
        """Retourne la visibilité logique initiale ou mise à jour."""
        return self._is_shown

    def set_shown(self, shown):
        """Mémorise la visibilité logique."""
        self._is_shown = bool(shown)

    def add_is_shown_to_column(self):
        """Ancien helper : la méthode is_shown existe désormais nativement."""
        return self.is_shown()

    def isEditable(self):
        """Indique si la colonne dispose d'un éditeur et d'une commande."""
        return self.__editControlClass is not None and self.__editCallback is not None

    def onEndEdit(self, item, newValue):
        """Transmet une valeur déjà convertie à la commande métier."""
        if not self.isEditable():
            raise ValueError(f'Colonne non éditable : {self.name()}')
        return self.__editCallback(item, newValue)

    def editControl(self, parent, item, columnIndex, domainObject):
        """Construit un éditeur Tk avec le contrat (parent, value, **options)."""
        if not self.isEditable():
            raise ValueError(f'Colonne non éditable : {self.name()}')
        options = {'item': domainObject}
        if self.__settings is not None:
            options['settings'] = self.__settings
        factory = self.__editControlClass
        try:
            parameters = inspect.signature(factory).parameters
        except (TypeError, ValueError):
            parameters = {}
        options = {
            key: value for key, value in options.items()
            if key in parameters and parameters[key].kind in (
                parameters[key].POSITIONAL_OR_KEYWORD,
                parameters[key].KEYWORD_ONLY,
            )
        }
        return factory(parent, self.value(domainObject),
                       **options)

    def parse(self, value):
        """Convertit la saisie en valeur métier, sans modifier l'objet."""
        return self.__parse(value)

    def value(self, domainObject):
        """Lit une valeur brute via callback, mapping, attribut ou méthode."""
        if self.__valueCallback is not None:
            return self.__valueCallback(domainObject)
        if isinstance(domainObject, Mapping):
            return domainObject[self.name()]
        value = getattr(domainObject, self.name())
        return value() if callable(value) else value

    def sortKey(self, obj):
        """Retourne la clé du tri local facultatif, par défaut la valeur brute."""
        if self.__sortKey is not None:
            return self.__sortKey(obj)
        try:
            return self.value(obj)
        except (AttributeError, KeyError):
            return self.render(obj)

    def __eq__(self, other):
        """Compare deux descriptions de colonnes par nom."""
        if not isinstance(other, Column):
            return NotImplemented
        return self.name() == other.name()

    def __repr__(self):
        """Représentation concise utile dans les journaux."""
        return f'Column({self.name()!r}, {self.header()!r})'


class _CtrlWithItemsMixin:
    """Association stable entre identifiants Tcl et objets métier."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise les structures sans écraser celles d'un autre mixin."""
        if not hasattr(self, '_item_to_object'):
            self._item_to_object = {}
        for name in ('selectCommand', 'editCommand'):
            if name in kwargs or not hasattr(self, name):
                setattr(self, name, kwargs.get(name))
        if not hasattr(self, '_editing_item'):
            self._entry = self._editing_item = self._editing_column = None
        if not getattr(self, '_item_edit_destroy_bound', False):
            self.bind('<Destroy>', self._on_item_edit_destroy, add='+')
            self._item_edit_destroy_bound = True

    def _itemIsOk(self, item):
        """Vérifie l'existence réelle d'un identifiant non racine."""
        return bool(item) and bool(self.exists(item))

    def _objectBelongingTo(self, item):
        """Retourne l'objet métier associé, jamais les tags graphiques."""
        return self._item_to_object.get(item) if self._itemIsOk(item) else None

    def _setObjectForItem(self, item, obj):
        """Associe un objet à une ligne existante."""
        if not self._itemIsOk(item):
            raise ValueError(f'Item inexistant : {item!r}')
        self._item_to_object[item] = obj

    def GetItemPyData(self, item):
        """Alias historique pour l'objet métier."""
        return self._objectBelongingTo(item)

    def SetItemPyData(self, item, data):
        """Alias historique pour associer un objet métier."""
        self._setObjectForItem(item, data)

    def delete(self, *items):
        """Supprime les lignes et leurs associations, descendants compris."""
        pending = list(items)
        removed = set()
        while pending:
            iid = pending.pop()
            if iid not in removed and self._itemIsOk(iid):
                removed.add(iid)
                pending.extend(self.get_children(iid))
        if self._editing_item in removed:
            self.cancel_edit()
        objects = {iid: self._item_to_object.get(iid, _UNSET) for iid in removed}
        result = super().delete(*items)
        reverse = getattr(self, '_object_to_item', None)
        for iid in removed:
            self._item_to_object.pop(iid, None)
            obj = objects[iid]
            if reverse is not None and obj is not _UNSET:
                try:
                    if reverse.get(obj) == iid:
                        reverse.pop(obj, None)
                except TypeError:
                    pass  # un objet non hachable n'est pas indexé en sens inverse
        return result

    def begin_edit(self, event):
        """Ouvre l'éditeur de la cellule cliquée si sa colonne est éditable."""
        if self.identify_region(event.x, event.y) not in ('tree', 'cell'):
            return None
        item = self.identify_row(event.y)
        name = self.columnNameAt(event.x)
        if not item or name is None:
            return None
        column = self._getColumn(name)
        if not column.isEditable():
            return None
        return self.edit_item(item, column)

    def edit_item(self, item, column):
        """Place l'éditeur d'une cellule et prépare son cycle de validation."""
        if not self._itemIsOk(item):
            return None
        column = self._getColumn(column)
        if not column.isEditable():
            return None
        obj = self._objectBelongingTo(item)
        if obj is None:
            return None
        bounds = self.bbox(item, column.name())
        if not bounds:
            return None
        self.cancel_edit()
        x, y, width, height = bounds
        editor = column.editControl(
            self, item, self._getColumnIndex(column.name()), obj)
        self._entry = editor
        self._editing_item = item
        self._editing_column = column.name()
        editor.place(x=x, y=y, width=width, height=height)
        editor.bind('<Escape>', self._cancel_edit_event, add='+')
        if getattr(editor, 'multiline', False):
            editor.bind('<Control-Return>', self._commit_edit_event, add='+')
        else:
            editor.bind('<Return>', self._commit_edit_event, add='+')
        editor.bind('<FocusOut>', self._schedule_focusout_commit, add='+')
        for child in self._edit_descendants(editor):
            child.bind('<Escape>', self._cancel_edit_event, add='+')
            child.bind('<FocusOut>', self._schedule_focusout_commit, add='+')
            if getattr(editor, 'multiline', False):
                child.bind('<Control-Return>', self._commit_edit_event, add='+')
            else:
                child.bind('<Return>', self._commit_edit_event, add='+')
        focus_target = editor
        # while not focus_target.winfo_viewable() and focus_target.winfo_children():
        while isinstance(focus_target, (tk.Frame, ttk.Frame)) and focus_target.winfo_children():
            focus_target = focus_target.winfo_children()[0]
        try:
            focus_target.focus_set()
        except tk.TclError:
            pass
        return editor

    @staticmethod
    def _edit_descendants(widget):
        """Retourne les enfants Tk d'un éditeur composite."""
        descendants = []
        for child in widget.winfo_children():
            descendants.append(child)
            descendants.extend(_CtrlWithItemsMixin._edit_descendants(child))
        return descendants

    def _cancel_edit_event(self, event=None):
        self.cancel_edit()
        return 'break'

    def _commit_edit_event(self, event=None):
        self.commit_edit()
        return 'break'

    def _schedule_focusout_commit(self, event=None):
        editor = self._entry
        if editor is not None and event is not None and (
                event.widget is editor or event.widget in self._edit_descendants(editor)):
            self.after_idle(self._commit_edit_if_focus_left)

    def _commit_edit_if_focus_left(self):
        editor = self._entry
        if editor is None:
            return
        focus = self.focus_get()
        if focus is not editor and focus not in self._edit_descendants(editor):
            self.commit_edit()

    def commit_edit(self):
        """Valide la saisie ; en cas d'erreur, conserve l'éditeur ouvert."""
        editor = self._entry
        item = self._editing_item
        name = self._editing_column
        if editor is None or not self._itemIsOk(item):
            self.cancel_edit()
            return False
        try:
            column = self._getColumn(name)
            getter = getattr(editor, 'get_value', None)
            if callable(getter):
                value = getter()
            elif isinstance(editor, tk.Text):
                value = editor.get('1.0', 'end-1c')
            else:
                value = editor.get()
            value = column.parse(value)
            column.onEndEdit(self._objectBelongingTo(item), value)
        except Exception:
            log.exception("Échec de validation de l'édition de la colonne %s", name)
            return False
        self.cancel_edit()
        return True

    def cancel_edit(self):
        """Annule l'édition sans appeler la commande métier."""
        editor, self._entry = self._entry, None
        self._editing_item = self._editing_column = None
        if editor is not None:
            try:
                editor.destroy()
            except tk.TclError:
                pass

    def _on_item_edit_destroy(self, event):
        if event.widget is self:
            self.cancel_edit()

    def SelectItem(self, item, select=True):
        """Ajoute ou retire une sélection sans perdre les autres en mode étendu."""
        if self._itemIsOk(item):
            if not select:
                self.selection_remove(item)
            elif self.cget('selectmode') == 'browse':
                self.selection_set(item)
            else:
                self.selection_add(item)

    def GetSelections(self):
        """Retourne les identifiants sélectionnés, dans l'ordre natif Tk."""
        return tuple(self.selection())

    def UnselectAll(self):
        """Retire l'ensemble de la sélection."""
        selected = self.selection()
        if selected:
            self.selection_remove(*selected)

    def item_being_edited(self):
        """Retourne l'identifiant de la ligne éditée, ou None."""
        return self._editing_item

    def onItemActivated(self, event):
        """Lance l'édition inline si la cellule le permet, sinon délègue."""
        if self.begin_edit(event) is not None:
            return 'break'
        if self.editCommand is not None:
            return self.editCommand(event)
        return None


class _CtrlWithPopupMenuMixin(_CtrlWithItemsMixin):
    """Utilitaires communs aux menus contextuels des lignes et en-têtes."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise les structures et conserve les bindings existants."""
        _CtrlWithItemsMixin.__init__(self, parent, *args, **kwargs)

    @staticmethod
    def _attachPopupMenu(eventSource, eventTypes, eventHandler):
        """Ajoute des liaisons, sans écraser celles du widget."""
        if isinstance(eventTypes, str):
            eventTypes = (eventTypes,)
        return [eventSource.bind(eventType, eventHandler, add='+') for eventType in eventTypes]

    def _bind_popup_dispatch(self):
        """Installe les menus contextuels souris et clavier.

        Installe une seule distribution par région du Treeview.
        """
        if getattr(self, "_popup_dispatch_bound", False):
            return
        if not getattr(self, '_popup_dispatch_bound', False):
            # self._attachPopupMenu(self, '<Button-3>', self._dispatch_popup)
            for event_type in (
                "<Button-3>",
                "<Shift-F10>",
                "<Menu>",
            ):
                self._attachPopupMenu(
                    self,
                    event_type,
                    self._dispatch_popup,
                )
            self._popup_dispatch_bound = True

    def _dispatch_popup(self, event):
        """Oriente le menu contextuel selon la région ciblée.

        Oriente le clic droit vers le menu approprié.
        """
        if hasattr(event, "x") and hasattr(event, "y"):
            x = event.x
            y = event.y
        else:
            item = self.focus()
            if item and self._itemIsOk(item):
                self.selection_set(item)
                self.see(item)

            menu = getattr(self, "itemPopupMenu", None)
            if menu is not None:
                x = self.winfo_pointerx() - self.winfo_rootx()
                y = self.winfo_pointery() - self.winfo_rooty()
                return self.show_popup_menu(
                    type(
                        "PopupEvent",
                        (),
                        {
                            "x_root": self.winfo_pointerx(),
                            "y_root": self.winfo_pointery(),
                        },
                    )(),
                    menu,
                )

            return None

        # region = self.identify_region(event.x, event.y)
        region = self.identify_region(x, y)
        if region in ('heading', 'separator'):
            callback = getattr(self, 'onColumnPopupMenu', None)
        elif region in ('tree', 'cell', 'nothing'):
            callback = getattr(self, 'onItemPopupMenu', None)
        else:
            callback = None
        return callback(event) if callback else None

    def show_popup_menu(self, event, menu):
        """Affiche un menu existant et libère son grab."""
        if menu is None:
            return None
        if hasattr(self, 'HideTip'):
            self.HideTip()
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return 'break'


class _CtrlWithItemPopupMenuMixin(_CtrlWithPopupMenuMixin):
    """Menu contextuel pour les lignes, avec conservation de la multisélection."""

    def __init__(self, parent=None, *args, **kwargs):
        """Enregistre le menu et son unique liaison de distribution."""
        _CtrlWithPopupMenuMixin.__init__(self, parent, *args, **kwargs)
        if 'itemPopupMenu' in kwargs or not hasattr(self, 'itemPopupMenu'):
            self.itemPopupMenu = kwargs.get('itemPopupMenu')
        if self.itemPopupMenu is not None:
            self._bind_popup_dispatch()

    def onItemPopupMenu(self, event):
        """Sélectionne la cible uniquement si elle n'est pas déjà sélectionnée.

        Affiche le menu contextuel d'un élément ou d'une zone vide.

        Le comportement est aligné sur la version wxPython :
        une zone vide efface la sélection mais ouvre tout de même le menu.
        """
        if self.identify_region(event.x, event.y) not in (
                'tree', 'cell', 'nothing',
        ):
            return None
        item = self.identify_row(event.y)
        # if self._itemIsOk(item) and self.itemPopupMenu is not None:
        if item and self._itemIsOk(item):
            # Ne pas détruire une multisélection existante si la ligne cliquée
            # en fait déjà partie.
            if item not in self.selection():
                self.selection_set(item)
            self.focus(item)
            # return self.show_popup_menu(event, self.itemPopupMenu)
        else:
            # Même comportement que wxPython dans une zone vide.
            self.UnselectAll()
        menu = self.itemPopupMenu
        if menu is None:
            return None

        return self.show_popup_menu(event, menu)

    def onListItemRightClick(self, event):
        """Alias historique du menu d'élément."""
        return self.onItemPopupMenu(event)

    def onListContextMenu(self, event):
        """Alias historique du menu d'élément."""
        return self.onItemPopupMenu(event)


class _CtrlWithColumnPopupMenuMixin(_CtrlWithPopupMenuMixin):
    """Menu contextuel des en-têtes."""

    def __init__(self, parent=None, *args, **kwargs):
        """Enregistre le menu des colonnes sans remplacer celui des lignes."""
        _CtrlWithPopupMenuMixin.__init__(self, parent, *args, **kwargs)
        if 'columnPopupMenu' in kwargs or not hasattr(self, 'columnPopupMenu'):
            self.columnPopupMenu = kwargs.get('columnPopupMenu')
        self._popup_column = None
        if self.columnPopupMenu is not None:
            self._bind_popup_dispatch()

    def onColumnPopupMenu(self, event):
        """Mémorise le nom logique et l'indice dans les colonnes visibles du viewer."""
        if self.identify_region(event.x, event.y) not in ('heading', 'separator'):
            return None
        self._popup_column = self.columnNameAt(event.x)
        menu = self.columnPopupMenu
        if self._popup_column is None or menu is None:
            return None
        viewer = getattr(menu, '_viewer', None)
        visible = getattr(viewer, 'visibleColumns', None)
        if callable(visible):
            menu.columnIndex = next((i for i, col in enumerate(visible())
                if (col.name() if callable(getattr(col, 'name', None)) else col)
                == self._popup_column), None)
        return self.show_popup_menu(event, menu)

    def popupColumn(self):
        """Retourne le nom de la colonne du dernier menu contextuel."""
        return self._popup_column


class _CtrlWithDropTargetMixin(_CtrlWithItemsMixin):
    """Dépôts externes ; le déplacement interne reste dans draganddroptk."""

    def __init__(self, parent=None, *args, **kwargs):
        """Installe les callbacks facultatifs sans rendre TkDnD obligatoire."""
        _CtrlWithItemsMixin.__init__(self, parent, *args, **kwargs)
        if not hasattr(self, '_external_drop_callbacks'):
            self._external_drop_callbacks = {}
        for key in ('onDropURL', 'onDropFiles', 'onDropMail'):
            if key in kwargs:
                self._external_drop_callbacks[key] = kwargs[key]
        if not hasattr(self, 'drop_target'):
            self.drop_target = None
        if not hasattr(self, '_external_drop_target'):
            self._external_drop_target = None
        self._setup_external_drop()

    def _setup_external_drop(self):
        """Active le dépôt lorsque le backend est disponible."""
        callbacks = self._external_drop_callbacks
        if self._external_drop_target is not None:
            return
        accepts_files = bool(callbacks.get('onDropFiles'))
        accepts_text = bool(callbacks.get('onDropURL') or callbacks.get('onDropMail'))
        if not (accepts_files or accepts_text):
            return
        if not all(hasattr(self, name) for name in ('drop_target_register', 'dnd_bind')):
            log.warning('Dépôts externes indisponibles : widget sans TkDnD')
            return
        try:
            # Le récepteur de bas niveau conserve l'événement et la valeur
            # de retour, contrairement au wrapper DropTarget actuel.
            target = draganddroptk.TkDnDDropTarget(
                self,
                on_files=self._external_files_event if accepts_files else None,
                on_text=self._external_text_event if accepts_text else None)
        except (RuntimeError, tk.TclError) as exc:
            log.warning('Dépôts externes indisponibles : %s', exc)
            return
        self._external_drop_target = target
        self.drop_target = target

    def _external_coordinates(self, event):
        """Convertit les coordonnées écran de TkinterDnD en coordonnées locales."""
        x_root = getattr(event, 'x_root', None)
        y_root = getattr(event, 'y_root', None)
        if x_root is not None and y_root is not None:
            return int(x_root) - self.winfo_rootx(), int(y_root) - self.winfo_rooty()
        return int(getattr(event, 'x', 0)), int(getattr(event, 'y', 0))

    def _external_files_event(self, files, event):
        """Route les fichiers déposés à partir de l'événement TkDnD réel."""
        x, y = self._external_coordinates(event)
        return self.onDropFiles(x, y, files)

    def _external_text_event(self, value, event):
        """Route les URL déposées à partir de l'événement TkDnD réel."""
        x, y = self._external_coordinates(event)
        return self._on_external_text(x, y, value)

    def _drop(self, key, x, y, data):
        """Route un dépôt aux coordonnées locales, y compris sur fond vide."""
        callback = self._external_drop_callbacks.get(key)
        if callback is None:
            return False
        item = self.identify_row(y) if self.identify_region(x, y) in ('tree', 'cell') else ''
        # Le mapping reste la source de vérité, même avec des tags graphiques.
        return callback(self._objectBelongingTo(item), data)

    def onDropURL(self, x, y, url):
        """Transmet une URL à la commande métier."""
        return self._drop('onDropURL', x, y, url)

    def onDropFiles(self, x, y, filenames):
        """Transmet les fichiers à la commande métier."""
        return self._drop('onDropFiles', x, y, filenames)

    def onDropMail(self, x, y, mail):
        """Transmet un courriel déjà décodé par un backend approprié."""
        return self._drop('onDropMail', x, y, mail)

    def _on_external_text(self, x, y, text):
        """Reconnaît les URL et mailto ; un texte arbitraire n'est pas un mail."""
        value = text.strip()
        # if value.lower().startswith(('http://', 'https://', 'ftp://', 'mailto:')):
        if value.lower().startswith(('http://', 'https://', 'ftp://')):
            return self.onDropURL(x, y, value)
        if value.lower().startswith('mailto:'):
            return self.onDropMail(x, y, value)
        return False

    def _handle_drop_callback(self, data, x=None, y=None):
        """Ancien point d'entrée ; utilise le pointeur, jamais le focus."""
        if x is None:
            x = self.winfo_pointerx() - self.winfo_rootx()
        if y is None:
            y = self.winfo_pointery() - self.winfo_rooty()
        if isinstance(data, (tuple, list)):
            return self.onDropFiles(x, y, data)
        if isinstance(data, str):
            return self._on_external_text(x, y, data)
        return False

    def onDragOver(self, x, y, defaultResult):
        """Conserve l'action externe proposée ; le DnD interne est indépendant."""
        return defaultResult

    def GetMainWindow(self):
        """Retourne le Toplevel contenant le contrôle."""
        return self.winfo_toplevel()

    def GetCustomTreeCtrlInstance(self):
        """Retourne le Treeview qui porte les lignes."""
        return self

    def OnDrop(self, drop_item, dragged_items, part, column=None):
        """Délègue le déplacement interne au mixin suivant, sans mutation visuelle."""
        handler = getattr(super(), 'OnDrop', None)
        if handler is not None:
            return handler(drop_item, dragged_items, part, column)
        return False


class CtrlWithToolTipMixin(_CtrlWithItemsMixin):
    """Info-bulle différée, unique, construite à partir du fournisseur métier.

    Réutilise SimpleToolTip sans hériter du cycle de destruction actuellement
    incompatible de tooltiptk.ToolTipMixin.
    """

    def __init__(self, parent=None, *args, **kwargs):
        """Installe une seule série de liaisons sur le Treeview lui-même."""
        _CtrlWithItemsMixin.__init__(self, parent, *args, **kwargs)
        if getattr(self, '_item_tooltip_initialized', False):
            return
        self._item_tooltip_initialized = True
        self._tooltip = None
        self._tooltip_provider = kwargs.get('tooltipProvider')
        self._tooltip_image_provider = kwargs.get('tooltipImageProvider')
        self._tooltip_enabled = bool(kwargs.get('tooltipsEnabled', True))
        self._tooltip_delay = max(0, int(kwargs.get('tooltipDelay', kwargs.get('delay', 200))))
        self._tooltip_after_id = None
        self._tooltip_iid = None
        self._tooltip_xy = (0, 0)
        self.bind('<Motion>', self.on_motion_update_tooltip, add='+')
        self.bind('<Leave>', self._on_tooltip_leave, add='+')
        self.bind('<ButtonPress>', self._on_tooltip_leave, add='+')
        self.bind('<Destroy>', self._on_tooltip_destroy, add='+')

    def _post_init_tooltip(self):
        """Compatibilité : l'initialisation est idempotente et différée."""
        CtrlWithToolTipMixin.__init__(self, getattr(self, 'master', None))

    def set_tooltip_provider(self, provider):
        """Accepte un callable ou un adaptateur getItemTooltipData(obj)."""
        self._tooltip_provider = provider
        self._on_tooltip_leave()

    def SetToolTipsEnabled(self, enabled):
        """Active ou désactive les info-bulles et annule les délais en cours."""
        self._tooltip_enabled = bool(enabled)
        if not enabled:
            self._on_tooltip_leave()

    def _tooltip_sections(self, data):
        """Normalise les chaînes et couples (icône, lignes) du viewer."""
        if data is None:
            return []
        if isinstance(data, str):
            data = [(None, data)]
        result = []
        for icon, lines in data:
            if lines is None:
                continue
            if isinstance(lines, str):
                lines = lines.splitlines()
            else:
                lines = [str(line) for line in lines if line is not None]
            if not any(lines):
                continue
            if isinstance(icon, str) and self._tooltip_image_provider:
                icon = self._tooltip_image_provider(icon)
            result.append((icon, lines))
        return result

    def OnBeforeShowToolTip(self, x, y):
        """Construit les données pour des coordonnées écran et retourne le popup."""
        local_x, local_y = x - self.winfo_rootx(), y - self.winfo_rooty()
        if self.identify_region(local_x, local_y) not in ('tree', 'cell'):
            return None
        obj = self._objectBelongingTo(self.identify_row(local_y))
        if obj is None:
            return None
        provider = self._tooltip_provider or getattr(self, 'getItemTooltipData', None)
        if provider is not None and not callable(provider):
            provider = getattr(provider, 'getItemTooltipData', None)
        if provider is None:
            return None
        sections = self._tooltip_sections(provider(obj))
        if not sections:
            return None
        if self._tooltip is None:
            self._tooltip = tooltiptk.SimpleToolTip(self)
        self._tooltip.SetData(sections)
        return self._tooltip

    def ShowTip(self, x, y):
        """Affiche l'info-bulle courante en la maintenant à l'écran."""
        if self._tooltip is not None:
            tip = self._tooltip
            tip.update_idletasks()
            w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
            x = max(0, min(x, tip.winfo_screenwidth() - w))
            y = max(0, min(y, tip.winfo_screenheight() - h))
            tip.Show(x, y, w, h, True)

    def DoShowTip(self, x, y, tip):
        """Affiche le popup fourni, en conservant une seule fenêtre."""
        if self._tooltip is not None and self._tooltip is not tip:
            self._tooltip.destroy()
        self._tooltip = tip
        self.ShowTip(x, y)

    def HideTip(self):
        """Masque le popup réutilisable."""
        if self._tooltip is not None:
            self._tooltip.Hide()

    def _cancel_tooltip_timer(self):
        """Annule le callback after, s'il est encore planifié."""
        if self._tooltip_after_id is not None:
            self.after_cancel(self._tooltip_after_id)
            self._tooltip_after_id = None

    def _on_tooltip_leave(self, event=None):
        """Annule le survol et masque l'info-bulle."""
        self._cancel_tooltip_timer()
        self._tooltip_iid = None
        self.HideTip()

    def _on_tooltip_destroy(self, event):
        """Annule le timer avant la destruction du widget."""
        if event.widget is self:
            self._cancel_tooltip_timer()
            self._tooltip = None  # le Toplevel enfant est détruit par Tk

    def _on_tooltip_timer(self):
        """Affiche seulement si le pointeur est toujours sur une ligne."""
        self._tooltip_after_id = None
        if not self._tooltip_enabled or not self._itemIsOk(self._tooltip_iid):
            return
        x, y = self._tooltip_xy
        tip = self.OnBeforeShowToolTip(x, y)
        if tip is not None:
            self.DoShowTip(x + 16, y + 12, tip)

    def on_motion_update_tooltip(self, event):
        """Planifie l'affichage lors d'un changement de ligne survolée."""
        item = self.identify_row(event.y) if self.identify_region(event.x, event.y) in ('tree', 'cell') else ''
        if not self._tooltip_enabled or not self._itemIsOk(item):
            self._on_tooltip_leave()
            return
        self._tooltip_xy = (event.x_root, event.y_root)
        if item != self._tooltip_iid:
            self._on_tooltip_leave()
            self._tooltip_iid = item
            self._tooltip_after_id = self.after(self._tooltip_delay, self._on_tooltip_timer)

    def _onMouseMotion(self, event):
        """Alias de compatibilité pour le survol."""
        return self.on_motion_update_tooltip(event)


class CtrlWithItemsMixin(_CtrlWithItemPopupMenuMixin, _CtrlWithDropTargetMixin,
                         CtrlWithToolTipMixin):
    """Combine explicitement les comportements communs aux lignes."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise chaque composant une seule fois après le widget Tk."""
        _CtrlWithItemPopupMenuMixin.__init__(self, parent, *args, **kwargs)
        _CtrlWithDropTargetMixin.__init__(self, parent, *args, **kwargs)
        CtrlWithToolTipMixin.__init__(self, parent, *args, **kwargs)


class _BaseCtrlWithColumnsMixin:
    """Registre maître des colonnes et traduction entre indices et noms."""

    def __init__(self, parent=None, *args, columns=None, displaycolumns=None, **kwargs):
        """Prépare les colonnes ; ne les applique qu'une fois le widget prêt."""
        self._all_columns = []
        self._columns = self._all_columns  # alias historique, pas un second registre
        self._visible_columns = []
        self._pending_columns_args = {}
        self._columns_applied = False
        self._heading_image_provider = kwargs.get('headingImageProvider')
        self._heading_images = {}
        self.setColumns(columns or (), displaycolumns=displaycolumns)

    def _widget_ready(self):
        """Détecte un widget Tk effectivement créé, pas seulement un parent."""
        return getattr(self, 'tk', None) is not None and hasattr(self, '_w')

    def setColumns(self, columns, displaycolumns=None):
        """Définit les colonnes logiques et leurs visibilités dans l'ordre maître.

        Les changements de schéma remappent les valeurs existantes par nom.
        #0 n'entre jamais dans l'option columns ni dans la liste values.
        """
        columns = [Column(c, c) if isinstance(c, str) else c for c in columns]
        if any(not isinstance(c, Column) for c in columns):
            raise TypeError('columns doit contenir des Column ou des noms')
        names = [c.name() for c in columns]
        if len(set(names)) != len(names):
            raise ValueError('Noms de colonnes dupliqués')
        if displaycolumns is None or displaycolumns == '#all' or displaycolumns == ('#all',):
            visible = names if displaycolumns is not None else [c.name() for c in columns if c.is_shown()]
        else:
            if isinstance(displaycolumns, str):
                displaycolumns = [displaycolumns]
            visible = [_name(c) for c in displaycolumns]
            if len(set(visible)) != len(visible) or not set(visible).issubset(names):
                raise ValueError(f'Colonnes visibles invalides : {visible!r}')
        # #0 a toujours la première position physique lorsqu'il est affiché.
        if '#0' in visible:
            visible.remove('#0')
            visible.insert(0, '#0')
        # Une colonne structurelle #0 non déclarée est indépendante de la visibilité logique.
        self._all_columns = columns
        self._columns = self._all_columns
        self._visible_columns = list(visible)
        self._sync_visibility()
        self._columns_applied = False
        self._apply_pending_columns()

    def _sync_visibility(self):
        """Synchronise les alias hérités et l'état des Column."""
        for col in self._all_columns:
            col.set_shown(col.name() in self._visible_columns)
        self.display_columns = self._visibleColumns()
        self._pending_columns_args['displaycolumns'] = tuple(n for n in self._visible_columns if n != '#0')

    def _apply_pending_columns(self):
        """Applique l'état différé sans masquer une erreur Tcl réelle."""
        if self._widget_ready() and not self._columns_applied:
            self._set_columns_now()

    def _set_columns_now(self):
        """Configure le schéma, les en-têtes et les données par identifiant."""
        old = tuple(self.tk.splitlist(self.cget('columns')))
        new = tuple(c.name() for c in self._all_columns if c.name() != '#0')
        rows = []
        if old != new:
            stack = list(self.get_children(''))
            while stack:
                iid = stack.pop()
                rows.append((iid, dict(zip(old, self.item(iid, 'values')))))
                stack.extend(self.get_children(iid))
            self.configure(displaycolumns=(), columns=new)
            for iid, values in rows:
                self.item(iid, values=[values.get(n, '') for n in new])
        self._set_columns()
        self._apply_visibility()
        self._columns_applied = True
        if getattr(self, 'sort_column', None) not in self.get_all_column_names():
            self.sort_column = None
        if hasattr(self, '_showSortImage'):
            self._showSortImage()

    def _set_columns(self):
        """Configure toutes les colonnes, y compris celles qui sont masquées."""
        self._heading_images.clear()
        for col in self._all_columns:
            name = col.name()
            image = None
            if self._heading_image_provider and col.headerImageIndex() not in (-1, None):
                image = self._heading_image_provider(col.headerImageIndex())
            if image is not None:
                self._heading_images[name] = image
            options = dict(text=col.header(), anchor=col.alignment(), image=image or '')
            if hasattr(self, 'sort_by'):
                options['command'] = (lambda n=name: self.sort_by(n))
            self.heading(name, **options)
            self.column(name, width=max(col.minwidth, col.width), minwidth=col.minwidth,
                        anchor=col.alignment(), stretch=col.stretch)

    def _setColumns(self):
        """Alias historique pour appliquer le schéma de colonnes."""
        self._columns_applied = False
        self._apply_pending_columns()

    def _apply_visibility(self):
        """Applique displaycolumns et gère #0 via l'option show."""
        self._sync_visibility()
        if not self._widget_ready():
            return
        self.configure(displaycolumns=self._pending_columns_args['displaycolumns'])
        if '#0' in self.get_all_column_names():
            show = [str(option) for option in self.tk.splitlist(self.cget('show'))]
            if '#0' in self._visible_columns and 'tree' not in show:
                show.insert(0, 'tree')
            elif '#0' not in self._visible_columns and 'tree' in show:
                show.remove('tree')
            self.configure(show=tuple(show))

    def _allColumns(self):
        """Retourne une copie du registre des objets Column."""
        return list(self._all_columns)

    def columns(self):
        """Retourne toutes les colonnes logiques, visibles ou non."""
        return self._allColumns()

    def get_all_columns(self):
        """Alias historique : retourne des objets Column."""
        return self._allColumns()

    def get_all_column_names(self):
        """Retourne les identifiants de toutes les colonnes logiques."""
        return [c.name() for c in self._all_columns]

    def get_visible_columns(self):
        """Retourne les noms logiques actuellement visibles."""
        return list(self._visible_columns)

    def _visibleColumns(self):
        """Retourne les descriptions des colonnes visibles, en ordre affiché."""
        lookup = {c.name(): c for c in self._all_columns}
        return [lookup[n] for n in self._visible_columns]

    def _getColumn(self, column):
        """Résout un nom, une Column ou un indice logique visible (zéro-based)."""
        if isinstance(column, int) and not isinstance(column, bool):
            if not 0 <= column < len(self._visible_columns):
                raise IndexError(column)
            column = self._visible_columns[column]
        name = _name(column)
        for col in self._all_columns:
            if col.name() == name:
                return col
        raise ValueError(f'Colonne inconnue : {name!r}')

    def _getColumnIndex(self, column):
        """Retourne l'indice visible logique, ou -1 pour une colonne masquée."""
        name = self._getColumn(column).name()
        return self._visible_columns.index(name) if name in self._visible_columns else -1

    def _getColumnHeader(self, column):
        """Retourne le libellé d'une colonne logique."""
        return self._getColumn(column).header()

    def columnNameAt(self, x):
        """Convertit identify_column (#1, #2...) en nom logique stable."""
        physical = self.identify_column(x)
        if not physical:
            return None
        if physical == '#0':
            return '#0' if '#0' in self.get_all_column_names() else None
        try:
            return ttk.Treeview.column(self, physical, 'id')
        except tk.TclError:
            return None

    def columnIndexAt(self, x):
        """Retourne l'indice logique visible sous x, ou -1 hors colonne."""
        name = self.columnNameAt(x)
        return self._visible_columns.index(name) if name in self._visible_columns else -1

    def GetColumnCount(self):
        """Retourne le nombre de colonnes logiques visibles."""
        return len(self._visible_columns)

    def GetColumnWidth(self, column):
        """Retourne la largeur affichée d'une colonne logique."""
        col = self._getColumn(column)
        if not self._widget_ready():
            return col.width
        return ttk.Treeview.column(self, col.name(), 'width')

    def SetColumnWidth(self, column, width):
        """Définit et mémorise explicitement la largeur d'une colonne."""
        col = self._getColumn(column)
        width = max(col.minwidth, int(width))
        if self._widget_ready():
            self.column(col.name(), width=width)
        return col.setWidth(width)

    def hasColumnImages(self, column):
        """Interroge les métadonnées d'images de la colonne."""
        return self._getColumn(column).hasImages()

    def set_heading_image_provider(self, provider):
        """Injecte un résolveur indice -> PhotoImage sans importer guitk."""
        self._heading_image_provider = provider
        self._setColumns()

    def updateItemValues(self, item):
        """Rend toutes les cellules depuis le modèle, sans changer l'ordre."""
        if not self._itemIsOk(item):
            return
        obj = self._objectBelongingTo(item)
        if obj is None:
            return
        values = {c.name(): c.render(obj) for c in self._all_columns}
        data = [values.get(name, '') for name in self.tk.splitlist(self.cget('columns'))]
        options = {'values': data}
        if '#0' in values:
            options['text'] = values['#0']
        self.item(item, **options)


class _CtrlWithHideableColumnsMixin(_BaseCtrlWithColumnsMixin):
    """Contrôle la visibilité sans effacer les valeurs masquées."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise le registre commun."""
        _BaseCtrlWithColumnsMixin.__init__(self, parent, *args, **kwargs)

    def showColumn(self, column, show=True):
        """Affiche ou masque un nom/Column, avec un état cohérent."""
        name = self._getColumn(column).name()
        visible = self._visible_columns
        if show and name not in visible:
            visible.append(name)
            order = self.get_all_column_names()
            visible.sort(key=lambda n: (-1 if n == '#0' else order.index(n)))
        elif not show and name in visible:
            visible.remove(name)
        self._apply_visibility()
        if getattr(self, '_columns_applied', False) and hasattr(self, '_showSortImage'):
            self._showSortImage()
        if getattr(self, '_columns_initialized', False):
            resize = getattr(self, 'resizeColumns', None)
            if callable(resize):
                resize()

    def is_column_visible(self, column):
        """Indique si la colonne est visible."""
        return _name(column) in self._visible_columns

    def isColumnVisible(self, column):
        """Alias historique acceptant un objet Column ou un nom."""
        return self.is_column_visible(column)


class _CtrlWithSortableColumnsMixin(_BaseCtrlWithColumnsMixin):
    """Tri métier et indicateurs visuels indépendants."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise le registre et l'état de tri."""
        self.sort_column = None
        self.sort_reverse = False
        _BaseCtrlWithColumnsMixin.__init__(self, parent, *args, **kwargs)

    def sort_by(self, column, event=None):
        """Exécute le callback métier ; tri local seulement sur option explicite.

        Ne trie jamais directement une présentation gérée par un viewer.
        """
        col = self._getColumn(column)
        if col.hasSortCallback():
            return col.sort(event)
        if not getattr(self, '_allow_local_sort', False):
            return None
        reverse = not self.sort_reverse if self.sort_column == col.name() else False
        # Préparer tous les ordres avant de modifier l'arbre ; tri stable par fratrie.
        plans = []
        stack = ['']
        while stack:
            parent = stack.pop()
            children = list(self.get_children(parent))
            stack.extend(children)
            def key(iid):
                """Lit la clé brute associée à une ligne de la fratrie."""
                resolver = getattr(self, "_objectBelongingTo", None)
                # obj = self._objectBelongingTo(iid)
                # # Or _CtrlWithSortableColumnsMixin n'hérite pas directement de _CtrlWithItemsMixin.
                # # Un contrôle utilisant uniquement le mixin de tri pourrait
                # # donc provoquer une AttributeError si le tri local est activé.
                obj = resolver(iid) if callable(resolver) else None

                if obj is not None:
                    return col.sortKey(obj)
                # return self.item(iid, 'text') if col.name() == '#0' else self.set(iid, col.name())
                if col.name() == "#0":
                    return self.item(iid, "text")

                return self.set(iid, col.name())

            try:
                ordered = sorted(children, key=key, reverse=reverse)
            except TypeError:
                ordered = sorted(children, key=lambda iid: str(key(iid)).casefold(), reverse=reverse)
            plans.append((parent, ordered))
        for parent, ordered in plans:
            for index, iid in enumerate(ordered):
                self.move(iid, parent, index)
        self.sort_reverse = reverse
        self.showSortColumn(col)

    def onColumnClick(self, event):
        """Traite un clic explicite sur un en-tête logique."""
        if self.identify_region(event.x, event.y) == 'heading':
            name = self.columnNameAt(event.x)
            if name is not None:
                return self.sort_by(name, event)
        return None

    def showSortColumn(self, column=_UNSET):
        """Affiche l'indicateur ; None efface le tri, omission actualise."""
        # Si la colonne n'est pas _UNSET
        if column is not _UNSET:
            # Alors l'indicateur est le nom de la colonne ou None
            self.sort_column = None if column is None else self._getColumn(column).name()
        self._showSortImage()
        return self.sort_column

    # def showSortColumn(self, column: Column = None):
    #     """Affiche l'indicateur de tri dans l'en-tête concerné."""
    #     # 'column' peut être un objet Column (de basetk) ou None (de sortBy)
    #
    #     # if hasattr(self, "sort_column") and self.sort_column:
    #     #     order = "↑" if not getattr(self, "sort_reverse", False) else "↓"
    #     #     log.debug(
    #     #         f"_CtrlWithSortableColumnsMixin.showSortColumn : Tri: {self.sort_column} {order}"
    #     #     )
    #     # # 1. Déterminer le nom de la colonne
    #     # # col_name = None
    #     # # if column:  # Appelé par basetk.initColumn
    #     if column is not None:
    #         # col_name = column.name()
    #         name = column.name() if hasattr(column, "name") else column
    #         if name not in {c.name() for c in getattr(self, "_all_columns", ())}:
    #             raise ValueError(f"Colonne inconnue: {name!r}")
    #         # self.sort_column = col_name  # Mémoriser
    #         self.sort_column = name
    #     # elif self.sort_column:  # Appelé par basetk.sortBy
    #     # else:
    #     #     col_name = self.sort_column
    #     # # if not col_name:
    #     if not self.sort_column:
    #         return  # Pas de colonne à trier
    #     # 2. Nettoyer les autres colonnes
    #     # for col_id in self["columns"]:
    #     for col in getattr(self, "_all_columns", ()):
    #         # if col_id != col_name:
    #         #     self.heading(col_id, image='')
    #         self.heading(col.name(), image="")
    #     # if col_name not in self['columns']:
    #     #     print(f"[ERREUR] showSortColumn appelé avec un nom de colonne inconnu: {col_name}")
    #     #     return
    #     # # 3. Définir la flèche actuelle
    #     # img = self._sort_arrow_down if self.sort_reverse else self._sort_arrow_up
    #     # # img = "sort_arrow_down" if self.sort_reverse else "sort_arrow_up"
    #     image = self._sort_arrow_down if self.sort_reverse else self._sort_arrow_up
    #     # self.heading(col_name, image=img)
    #     self.heading(self.sort_column, image=image)

    def showSortOrder(self, imageIndex=None, *, ascending=None):
        """Actualise l'ordre via booléen ascendant ou nom arrow_up/down_icon.

        Les anciens indices numériques d'images sont ambigus : le viewer doit
        fournir ascending=... (ou un nom de flèche), pas un indice de bitmap.
        """
        if ascending is None:
            if isinstance(imageIndex, bool):
                ascending = imageIndex
            elif imageIndex in ('arrow_up_icon', 'up', 'ascending'):
                ascending = True
            elif imageIndex in ('arrow_down_icon', 'down', 'descending'):
                ascending = False
            elif imageIndex is not None:
                raise ValueError('Utiliser showSortOrder(ascending=bool)')
        if ascending is not None:
            self.sort_reverse = not bool(ascending)
        self._showSortImage()
        return self.sort_reverse

    def _currentSortColumn(self):
        """Retourne la description de la colonne triée, ou None."""
        return self._getColumn(self.sort_column) if self.sort_column is not None else None

    def _clearSortImage(self):
        """Restaure les libellés sans supprimer leurs images statiques."""
        if self._widget_ready() and self._columns_applied:
            for col in self._all_columns:
                self.heading(col.name(), text=col.header())

    def _showSortImage(self):
        """Affiche une flèche textuelle, sans dépendance artprovidertk."""
        if not self._widget_ready() or not self._columns_applied:
            return
        self._clearSortImage()
        if self.sort_column in self._visible_columns:
            col = self._getColumn(self.sort_column)
            arrow = '↓' if self.sort_reverse else '↑'
            self.heading(col.name(), text=f'{col.header()} {arrow}')
            # self.heading(col.name(), text=f"{col.header()}", image=col.sort_image())


class _CtrlWithAutoResizedColumnsMixin(autowidthtk.AutoColumnWidthMixin):
    """Délègue le calcul des largeurs et persiste les gestes utilisateur."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise le mixin externe une seule fois et observe les séparateurs."""
        if getattr(self, '_item_autowidth_initialized', False):
            return
        self._item_autowidth_initialized = True
        kwargs.setdefault('resizeableColumn', getattr(self, 'resizeableColumn', None))
        autowidthtk.AutoColumnWidthMixin.__init__(self, parent, *args, **kwargs)
        self._resize_snapshot = None
        self.bind('<ButtonPress-1>', self._remember_column_widths, add='+')
        self.bind('<ButtonRelease-1>', self.onEndColumnResize, add='+')

    def _remember_column_widths(self, event):
        """Capture les largeurs avant un redimensionnement manuel."""
        self._resize_snapshot = None
        if self.identify_region(event.x, event.y) == 'separator':
            self._resize_snapshot = {c.name(): ttk.Treeview.column(self, c.name(), 'width')
                                     for c in self._visibleColumns()}

    def onEndColumnResize(self, event=None):
        """Notifie seulement les largeurs modifiées par un geste utilisateur."""
        before, self._resize_snapshot = self._resize_snapshot, None
        if before is None:
            return
        for name, old in before.items():
            if name in self.get_all_column_names():
                width = ttk.Treeview.column(self, name, 'width')
                if width != old:
                    self._getColumn(name).setWidth(width)


class CtrlWithColumnsMixin(_CtrlWithAutoResizedColumnsMixin,
                           _CtrlWithHideableColumnsMixin,
                           _CtrlWithSortableColumnsMixin,
                           _CtrlWithColumnPopupMenuMixin):
    """Point d'entrée unique des fonctionnalités de colonnes."""

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise chaque composant explicitement ; le registre n'est créé qu'une fois."""
        self._allow_local_sort = bool(kwargs.pop('allowLocalSort', False))
        _CtrlWithSortableColumnsMixin.__init__(self, parent, *args, **kwargs)
        _CtrlWithColumnPopupMenuMixin.__init__(self, parent, *args, **kwargs)
        _CtrlWithAutoResizedColumnsMixin.__init__(self, parent, *args, **kwargs)
