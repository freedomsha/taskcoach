#!/usr/bin/env python3
"""
SquareMap – portage Tkinter de la bibliothèque wxPython ``squaremap``.

Le widget affiche un arbre hiérarchique sous forme de rectangles imbriqués
(treemap). L'API historique de SquareMap est conservée autant que possible :
adapter, hot_map, selectedNode, highlightedNode, SetSelected(), SetHighlight(),
UpdateDrawing(), DrawBox(), LayoutChildren() et HotMapNavigator.

Événements virtuels Tk :
    <<SquareSelected>>
    <<SquareHighlighted>>
    <<SquareActivated>>

Les callbacks liés à ces événements reçoivent un SquareMapEvent (node, point,
map), afin de conserver l'information portée par les événements wx d'origine.
"""
# Le buffering wx (wx.BufferedDC) est remplacé par un Canvas
#
# Tkinter redessine suffisamment vite → pas besoin de double buffer complexe
#
# Les événements wx personnalisés (wx.lib.newevent)
# Remplacés par :
# event_generate("<<SquareSelected>>")
# event_generate("<<SquareHighlighted>>")
# event_generate("<<SquareActivated>>")
#
# wx.Rect
# Remplacé par un tuple (x, y, w, h) + fonction contains_point()
#
# wx.Pen / wx.Brush
# Remplacés par outline=, fill=, width=

from __future__ import annotations

import logging
import math
import operator
import os
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from typing import Any, Iterable, Optional, Sequence

log = logging.getLogger("squaremap")

EVT_SQUARE_HIGHLIGHTED = "<<SquareHighlighted>>"
EVT_SQUARE_SELECTED = "<<SquareSelected>>"
EVT_SQUARE_ACTIVATED = "<<SquareActivated>>"


@dataclass
class SquareMapEvent:
    """Données associées à un événement SquareMap."""

    node: Any
    point: Optional[tuple[int, int]]
    map: "SquareMap"
    type: str = ""


def _rect_parts(rect: Any) -> tuple[float, float, float, float]:
    """Accepte un rectangle wx-like ou un tuple (x, y, largeur, hauteur)."""
    if hasattr(rect, "Get"):
        values = rect.Get()
        return tuple(values[:4])  # type: ignore[return-value]
    if all(hasattr(rect, name) for name in ("x", "y", "width", "height")):
        return rect.x, rect.y, rect.width, rect.height
    x, y, w, h = rect
    return x, y, w, h


def contains_point(rect: Any, point: Sequence[float]) -> bool:
    """Indique si le point est dans le rectangle (bord droit/bas exclus)."""
    x, y, w, h = _rect_parts(rect)  # Décomposition du rectangle
    px, py = point  # Coordonnées du point
    return w > 0 and h > 0 and x <= px < x + w and y <= py < y + h  # Inclusion


class HotMapNavigator:
    """Outils de recherche et de navigation dans une hot_map."""

    @classmethod
    def findNode(
        cls, hot_map: Sequence, targetNode: Any, parentNode: Any = None
    ):
        """Retourne (parent, liste_des_frères, index), ou None."""
        for index, (_rect, node, children) in enumerate(hot_map):  # Parcours
            if node == targetNode:  # Nœud trouvé
                return parentNode, hot_map, index  # Retour infos
            result = cls.findNode(children, targetNode, node)  # Recherche récursive
            if result is not None:  # Résultat trouvé
                return result
        return None  # Aucun résultat

    @classmethod
    def findNodeAtPosition(
        cls, hot_map: Sequence, position: Sequence[float], parent: Any = None
    ):
        """Retourne le nœud le plus profond contenant la position."""
        for rect, node, children in hot_map:  # Parcours
            if contains_point(rect, position):  # Si le point est dedans
                return cls.findNodeAtPosition(children, position, node)  # Descente
        return parent  # Dernier parent valide

    @staticmethod
    def firstNode(hot_map: Sequence):
        """Premier nœud de la carte, ou None si elle est vide."""
        return hot_map[0][1] if hot_map else None

    @classmethod
    def lastNode(cls, hot_map: Sequence):
        """Dernier nœud de la carte, en descendant dans ses derniers enfants."""
        if not hot_map:
            return None
        children = hot_map[-1][2]
        return cls.lastNode(children) if children else hot_map[-1][1]

    @staticmethod
    def nextChild(hotmap: Sequence, index: int):
        """Frère suivant (reste sur le dernier si la limite est atteinte)."""
        if not hotmap:
            return None
        return hotmap[min(max(index, 0) + 1, len(hotmap) - 1)][1]

    @staticmethod
    def previousChild(hotmap: Sequence, index: int):
        """Frère précédent (reste sur le premier si la limite est atteinte)."""
        if not hotmap:
            return None
        return hotmap[max(0, min(index, len(hotmap) - 1) - 1)][1]

    @staticmethod
    def firstChild(hotmap: Sequence, index: int):
        """Premier enfant du nœud indiqué, ou le nœud lui-même."""
        if not hotmap:
            return None
        index = min(max(index, 0), len(hotmap) - 1)
        children = hotmap[index][2]
        return children[0][1] if children else hotmap[index][1]


def coord_bigger_than_padding(
    tail_coord: Optional[Sequence[float]], padding: float
) -> bool:
    """Indique si une zone est assez grande pour contenir un rectangle."""
    return bool(
        tail_coord
        and tail_coord[2] > padding * 2
        and tail_coord[3] > padding * 2
    )


def split_box(fraction: float, x: float, y: float, w: float, h: float):
    """Découpe un rectangle en deux zones selon une fraction de sa surface."""
    fraction = min(1.0, max(0.0, float(fraction)))
    if w <= 0 or h <= 0 or fraction <= 0:
        return None, None
    if fraction >= 1:
        return (x, y, w, h), None
    if w >= h:
        new_w = int(round(w * fraction))
        new_w = min(w, max(1, new_w))
        return (x, y, new_w, h), (x + new_w, y, w - new_w, h)
    new_h = int(round(h * fraction))
    new_h = min(h, max(1, new_h))
    return (x, y, w, new_h), (x, y + new_h, w, h - new_h)


def split_by_value(total: float, nodes: Sequence, headdivisor: float = 2.0):
    """Sépare les plus gros éléments d'une liste triée par poids croissant."""
    if not nodes or total <= 0:
        return (0, []), (total, list(nodes))
    target = total / max(float(headdivisor), 1.0)
    head_sum = 0.0
    divider = len(nodes)
    for index in range(len(nodes) - 1, -1, -1):
        if head_sum < target:
            head_sum += nodes[index][0]
            divider = index
        else:
            break
    return (head_sum, list(nodes[divider:])), (
        total - head_sum,
        list(nodes[:divider]),
    )


class SquareMap(tk.Frame):
    """Contrôle Tkinter de visualisation hiérarchique en rectangles imbriqués.

    Vue graphique de type treemap basée sur Canvas Tkinter.
    """

    BackgroundColour = "#808080"
    max_depth = None
    max_depth_seen = None

    def __init__(
        self,
        parent=None,
        id=-1,
        pos=None,
        size=None,
        style=None,
        name="SquareMap",
        model=None,
        adapter=None,
        labels=True,
        highlight=True,
        padding=2,
        margin=0,
        square_style=False,
        **kwargs,
    ):
        # Les paramètres id/pos/size/style/name sont conservés pour faciliter
        # le portage des appels wx ; ils n'ont pas d'équivalent direct en Tk.
        del id, pos, size, style, name
        background = kwargs.pop("background", kwargs.pop("bg", self.BackgroundColour))
        super().__init__(parent, background=background, **kwargs)  # Initialisation Frame

        self.model = model  # Modèle de données
        self.padding = max(0, int(padding))  # Padding interne
        self.margin = max(0, int(margin))  # Marges
        self.square_style = bool(square_style)
        self.labels = bool(labels)  # Affichage des labels
        self.highlight = bool(highlight)  # Surbrillance
        self.selectedNode = None  # Nœud sélectionné
        self.highlightedNode = None  # Nœud survolé
        self.hot_map = []  # Carte interactive
        self.adapter = adapter or DefaultAdapter()  # Adaptateur
        self.max_depth_seen = 0
        self._em_size_ = 8
        self._last_event = SquareMapEvent(None, None, self)
        self._virtual_bindings = {}
        self._redraw_after_id = None
        self._destroyed = False

        self.canvas = tk.Canvas(  # Canvas
            self,
            background=background,
            highlightthickness=0,
            borderwidth=0,
            takefocus=True,
        )
        self.canvas.pack(fill="both", expand=True)  # Placement

        self.font = tkfont.nametofont("TkDefaultFont")  # Police par défaut
        self._font = self.font
        self._em_size_ = max(1, self.font.measure("m"))  # Taille en m

        self.canvas.bind(
            "<Motion>",  # Survol
            self.OnMouse if self.highlight else self._on_motion
        )
        self.canvas.bind("<ButtonRelease-1>", self.OnClickRelease)  # Clic
        self.canvas.bind("<Double-Button-1>", self.OnDoubleClick)  # Double clic
        self.canvas.bind("<KeyRelease>", self.OnKeyUp)  # Clavier
        self.canvas.bind("<Configure>", self.OnSize)  # Redimensionnement
        self.canvas.bind("<Leave>", self._on_leave)
        self.bind("<Destroy>", self._on_destroy, add="+")  # Fermeture
        self.canvas.focus_set()  # Focus clavier

        # Le premier dessin est déclenché après la mise en géométrie du Canvas.
        self.after_idle(self.UpdateDrawing)

    # ---- Compatibilité événements Tk / événements wx -----------------
    def bind(self, sequence=None, func=None, add=None):  # noqa: A002
        """Pour les événements SquareMap, fournit un événement avec .node."""
        if sequence in (
            EVT_SQUARE_SELECTED,
            EVT_SQUARE_HIGHLIGHTED,
            EVT_SQUARE_ACTIVATED,
        ) and func is not None:
            def dispatch(_tk_event):
                result = func(self._last_event)
                return result
            return super().bind(sequence, dispatch, add)
        return super().bind(sequence, func, add)

    def _emit(self, sequence: str, node: Any, point=None):
        self._last_event = SquareMapEvent(node, point, self, sequence)
        try:
            self.event_generate(sequence, when="now")
        except tk.TclError:
            # Le widget peut être en cours de destruction.
            log.debug("Impossible d'émettre %s : widget indisponible", sequence)

    def _on_destroy(self, event):
        if event.widget is self:
            self._destroyed = True
            if self._redraw_after_id:
                try:
                    self.after_cancel(self._redraw_after_id)
                except tk.TclError:
                    pass
                self._redraw_after_id = None

    def _on_motion(self, event):
        return None

    def _on_leave(self, _event):
        if self.highlight:
            self.SetHighlight(None)

    # ---- Événements souris/clavier -----------------------------------
    def OnMouse(self, event):
        """Met en surbrillance le nœud situé sous le pointeur, le survol."""
        node = HotMapNavigator.findNodeAtPosition(
            self.hot_map, (event.x, event.y)
        )
        self.SetHighlight(node, (event.x, event.y))

    def OnClickRelease(self, event):
        """Sélectionne le nœud situé sous le pointeur, clic."""
        node = HotMapNavigator.findNodeAtPosition(
            self.hot_map, (event.x, event.y)
        )
        self.SetSelected(node, (event.x, event.y))

    def OnDoubleClick(self, event):
        """Active le nœud sous le pointeur, por un double clic."""
        node = HotMapNavigator.findNodeAtPosition(
            self.hot_map, (event.x, event.y)
        )
        if node is not None:
            self.SetSelected(node, (event.x, event.y))
            self._emit(EVT_SQUARE_ACTIVATED, node, (event.x, event.y))

    def OnKeyUp(self, event):
        """Navigation clavier équivalente à celle de la version wx."""
        if self.selectedNode is None or not self.hot_map:
            return
        found = HotMapNavigator.findNode(self.hot_map, self.selectedNode)
        if found is None:
            return
        parent, siblings, index = found
        key = event.keysym
        if key == "Home":
            self.SetSelected(HotMapNavigator.firstNode(self.hot_map))
        elif key == "End":
            self.SetSelected(HotMapNavigator.lastNode(self.hot_map))
        elif key == "Down":
            self.SetSelected(HotMapNavigator.nextChild(siblings, index))
        elif key == "Up":
            self.SetSelected(HotMapNavigator.previousChild(siblings, index))
        elif key == "Right":
            self.SetSelected(HotMapNavigator.firstChild(siblings, index))
        elif key == "Left" and parent is not None:
            self.SetSelected(parent)
        elif key in ("Return", "KP_Enter"):
            self._emit(EVT_SQUARE_ACTIVATED, self.selectedNode)

    def OnSize(self, _event=None):
        """Redessine après un changement de taille."""
        self.UpdateDrawing()

    # Noms Python utilisés par l'adaptateur widgetstk de Task Coach.
    on_mouse_move = OnMouse
    on_click = OnClickRelease
    on_double_click = OnDoubleClick
    on_key = OnKeyUp
    on_resize = OnSize

    # ---- API publique historique ------------------------------------
    def GetSelected(self):
        return self.selectedNode

    def SetSelected(self, node, point=None, propagate=True):
        """Définit la sélection et émet <<SquareSelected>> si elle change."""
        del propagate  # conservé pour compatibilité de signature
        if node == self.selectedNode:
            return
        self.selectedNode = node
        self.UpdateDrawing()
        self._emit(EVT_SQUARE_SELECTED, node, point)

    def SetHighlight(self, node, point=None, propagate=True):
        """Définit la surbrillance et émet <<SquareHighlighted>>."""
        del propagate
        if node == self.highlightedNode:
            return
        self.highlightedNode = node
        self.UpdateDrawing()
        self._emit(EVT_SQUARE_HIGHLIGHTED, node, point)

    def set_selected(self, node, point=None):
        """Alias Pythonique utilisé par l'adaptateur Tkinter de Task Coach."""
        self.SetSelected(node, point)

    def set_highlight(self, node, point=None):
        self.SetHighlight(node, point)

    def Refresh(self, eraseBackground=True, rect=None):
        """Équivalent Tk de wx.Window.Refresh()."""
        del eraseBackground, rect
        self.UpdateDrawing()

    def RefreshAllItems(self, count=0):
        del count
        self.UpdateDrawing()

    def RefreshItems(self, *items):
        del items
        self.UpdateDrawing()

    def UpdateDrawing(self):
        """Reconstruit la carte et son index spatial."""
        if self._destroyed:
            return
        if self._redraw_after_id is not None:
            try:
                self.after_cancel(self._redraw_after_id)
            except tk.TclError:
                pass
            self._redraw_after_id = None
        try:
            self._redraw_after_id = self.after_idle(self.Draw)
        except tk.TclError:
            self._redraw_after_id = None

    def redraw(self):
        """Alias conservé pour les anciens appels Tkinter."""
        self.UpdateDrawing()

    def draw_box(self, node, x, y, w, h, hot_map, depth=0):
        """Alias Pythonique de DrawBox."""
        return self.DrawBox(node, x, y, w, h, hot_map, depth)

    def OnPaint(self, _event=None):
        """Alias de compatibilité : Tkinter n'a pas d'événement paint wx."""
        self.Draw()

    def Draw(self, _dc=None):
        """Dessine le modèle dans le Canvas."""
        del _dc
        if self._destroyed:
            return
        self._redraw_after_id = None
        self.canvas.delete("all")
        self.hot_map = []
        width = max(0, self.canvas.winfo_width())
        height = max(0, self.canvas.winfo_height())
        self.max_depth_seen = 0
        self._em_size_ = max(1, self.font.measure("m"))
        if self.model is not None and width > 1 and height > 1:
            self.DrawBox(self.model, 0, 0, width, height, self.hot_map, 0)

    def DrawBox(self, node, x, y, w, h, hot_map, depth=0):
        """Dessine un nœud, puis calcule récursivement la zone de ses enfants."""
        if self.max_depth is not None and depth > self.max_depth:
            return
        if w <= 0 or h <= 0:
            return
        self.max_depth_seen = max(self.max_depth_seen or 0, depth)

        dx = x + self.margin
        dy = y + self.margin
        dw = max(0, w - self.margin * 2)
        dh = max(0, h - self.margin * 2)
        fill = self._color(self.BrushForNode(node, depth), self._default_color(depth))
        outline, line_width = self.PenForNode(node, depth)
        self.canvas.create_rectangle(
            dx, dy, dx + dw, dy + dh,
            fill=fill, outline=outline, width=line_width,
            tags=("squaremap", "node"),
        )

        children_hot_map = []
        hot_map.append(((x, y, w, h), node, children_hot_map))

        inner_x = x + self.padding
        inner_y = y + self.padding
        inner_w = max(0, w - self.padding * 2)
        inner_h = max(0, h - self.padding * 2)

        empty = self._safe_empty(node)
        icon_drawn = False
        if self.max_depth is not None and depth == self.max_depth:
            self.DrawIconAndLabel(None, node, inner_x, inner_y, inner_w, inner_h, depth)
            icon_drawn = True
        elif empty > 0:
            label_h = min(inner_h, max(0, int(inner_h * empty)))
            self.DrawIconAndLabel(None, node, inner_x, inner_y, inner_w, label_h, depth)
            icon_drawn = True
            inner_y += label_h
            inner_h -= label_h

        children = self._children(node)
        if children and inner_w > 0 and inner_h > 0:
            self.LayoutChildren(
                None, children, node, inner_x, inner_y, inner_w, inner_h,
                children_hot_map, depth + 1
            )
        elif not icon_drawn:
            self.DrawIconAndLabel(
                None, node, inner_x, inner_y, inner_w, inner_h, depth
            )

    def LayoutChildren(
        self, _dc, children, parent, x, y, w, h, hot_map, depth=0, node_sum=None
    ):
        """Répartit les enfants proportionnellement à leur poids."""
        if w <= 0 or h <= 0 or not children:
            return
        if node_sum is None:
            nodes = [
                (self._safe_value(child, parent), child)
                for child in children
            ]
            nodes = [(value, child) for value, child in nodes if value > 0]
            nodes.sort(key=operator.itemgetter(0))
            total = self._safe_children_sum([child for _, child in nodes], parent)
        else:
            nodes = list(children)
            total = float(node_sum)
        if total <= 0 or not nodes:
            return

        if self.square_style and len(nodes) > 5:
            (head_sum, head), (tail_sum, tail) = split_by_value(total, nodes)
            if head and tail and head_sum > 0 and tail_sum > 0:
                head_coord, tail_coord = split_box(
                    head_sum / float(total), x, y, w, h
                )
                if head_coord:
                    self.LayoutChildren(
                        None, head, parent, *head_coord, hot_map, depth,
                        node_sum=head_sum
                    )
                if coord_bigger_than_padding(
                    tail_coord, self.padding + self.margin
                ):
                    self.LayoutChildren(
                        None, tail, parent, *tail_coord, hot_map, depth,
                        node_sum=tail_sum
                    )
                return

        first_size, first_node = nodes[-1]
        if first_size <= 0:
            return
        head_coord, tail_coord = split_box(
            first_size / float(total), x, y, w, h
        )
        if head_coord:
            self.DrawBox(
                first_node, *head_coord, hot_map, depth
            )
        if (
            len(nodes) > 1
            and coord_bigger_than_padding(tail_coord, self.padding + self.margin)
        ):
            self.LayoutChildren(
                None, nodes[:-1], parent, *tail_coord, hot_map, depth,
                node_sum=total - first_size
            )

    def DrawIconAndLabel(self, _dc, node=None, x=None, y=None, w=None, h=None, depth=0):
        """Dessine une icône Tk éventuelle et le libellé du nœud.

        Le premier argument ``dc`` est conservé dans la signature historique ;
        il est ignoré car le dessin est réalisé directement dans le Canvas.
        """
        if w < max(4, self._em_size_ // 2) or h < max(4, self._em_size_ // 2):
            return
        icon = self._adapter_call("icon", node, node == self.selectedNode)
        icon_width = 0
        if isinstance(icon, tk.PhotoImage):
            if w >= icon.width() and h >= icon.height():
                self.canvas.create_image(x + 2, y + 2, image=icon, anchor="nw")
                icon_width = icon.width() + 2
        if self.labels and h >= self.font.metrics("linespace"):
            label = self._adapter_call("label", node, default="")
            if label is not None:
                foreground = self.TextForegroundForNode(node, depth)
                self.canvas.create_text(
                    x + icon_width + 2, y + 2,
                    text=str(label), anchor="nw", fill=foreground,
                    font=self.font, width=max(1, w - icon_width - 4),
                    tags=("squaremap", "label"),
                )

    def BrushForNode(self, node, depth):
        """Retourne la couleur de fond fournie par l'adaptateur."""
        return self._adapter_call("background_color", node, depth)

    def PenForNode(self, node, depth):
        """Retourne (couleur, épaisseur) pour le contour."""
        del depth
        if node == self.selectedNode:
            return "#ffffff", 2
        if self.highlight and node == self.highlightedNode:
            return "#ffff00", 2
        return "#202020", 1

    def TextForegroundForNode(self, node, depth):
        """Détermine la couleur du texte."""
        if node == self.selectedNode:
            return "#ffffff"
        color = self._adapter_call("foreground_color", node, depth)
        return self._color(color, "#202020")

    def FontForLabels(self, _dc=None):
        """Retourne la police Tk utilisée pour les libellés."""
        return self.font

    # ---- Adaptateur : appels tolérants et valeurs numériques ----------
    def _adapter_call(self, name, *args, default=None):
        method = getattr(self.adapter, name, None)
        if callable(method):
            try:
                return method(*args)
            except (AttributeError, TypeError, ValueError):
                log.debug("Erreur dans adapter.%s", name, exc_info=True)
        return default

    def _children(self, node):
        method = getattr(self.adapter, "get_tree_children", None)
        if not callable(method):
            method = getattr(self.adapter, "children", None)
        if callable(method):
            try:
                result = method(node)
                return list(result or ())
            except (AttributeError, TypeError, ValueError):
                log.exception("Impossible de récupérer les enfants de %r", node)
        return []

    def _safe_value(self, node, parent=None):
        value = self._adapter_call("value", node, parent, default=0)
        try:
            value = float(value)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return value if math.isfinite(value) and value > 0 else 0.0

    def _safe_children_sum(self, children, parent):
        method = getattr(self.adapter, "children_sum", None)
        if callable(method):
            try:
                value = float(method(children, parent))
                if math.isfinite(value) and value > 0:
                    return value
            except (TypeError, ValueError, OverflowError):
                log.debug("adapter.children_sum invalide", exc_info=True)
        return sum(self._safe_value(child, parent) for child in children)

    def _safe_empty(self, node):
        value = self._adapter_call("empty", node, default=0)
        try:
            value = float(value)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        if not math.isfinite(value):
            return 0.0
        return min(1.0, max(0.0, value))

    @staticmethod
    def _default_color(depth):
        return "#%02x%02x%02x" % (
            (depth * 10) % 255,
            (255 - depth * 5) % 255,
            (depth * 25) % 255,
        )

    @staticmethod
    def _color(value, fallback):
        """Convertit les couleurs wx-like ou Tk en couleur Tk."""
        if value is None:
            return fallback
        if isinstance(value, str):
            return value
        if isinstance(value, (tuple, list)) and len(value) >= 3:
            try:
                return "#%02x%02x%02x" % tuple(
                    min(255, max(0, int(component))) for component in value[:3]
                )
            except (TypeError, ValueError):
                return fallback
        # wx.Colour expose souvent Red/Green/Blue.
        channels = []
        for name in ("Red", "Green", "Blue"):
            component = getattr(value, name, None)
            if callable(component):
                component = component()
            if component is None:
                break
            channels.append(component)
        if len(channels) == 3:
            return SquareMap._color(channels, fallback)
        return fallback


class DefaultAdapter:
    """Adaptateur par défaut pour les arbres de nœuds."""

    def children(self, node):
        return getattr(node, "children", ())

    def value(self, node, parent=None):
        return getattr(node, "size", 0)

    def label(self, node):
        return getattr(node, "path", str(node))

    def overall(self, node):
        return sum(self.value(child, node) for child in self.children(node))

    def children_sum(self, children, node):
        return sum(self.value(child, node) for child in children)

    def empty(self, node):
        overall = self.overall(node)
        if overall:
            return max(
                0.0,
                (overall - self.children_sum(self.children(node), node))
                / float(overall),
            )
        return 0.0

    def background_color(self, node, depth):
        return None

    def foreground_color(self, node, depth):
        return None

    def icon(self, node, isSelected):
        return None

    def parents(self, node):
        return []


class Node:
    """Nœud simple utilisé par l'application de démonstration."""

    def __init__(self, path, size, children=()):
        self.path = path
        self.size = size
        self.children = list(children)

    def __repr__(self):
        return "%s(%r, %r, %r)" % (
            self.__class__.__name__, self.path, self.size, self.children
        )


def build_model(path):
    """Construit un arbre Node depuis un répertoire, sans suivre les liens."""
    children = []
    total_size = 0
    try:
        entries = sorted(os.scandir(path), key=lambda entry: entry.name.casefold())
    except OSError:
        log.exception("Impossible de lire le répertoire %s", path)
        return Node(path, 0, [])

    for entry in entries:
        try:
            if entry.is_symlink():
                continue
            if entry.is_file(follow_symlinks=False):
                size = entry.stat(follow_symlinks=False).st_size
                children.append(Node(entry.path, size, []))
                total_size += size
            elif entry.is_dir(follow_symlinks=False):
                child = build_model(entry.path)
                children.append(child)
                total_size += child.size
        except OSError:
            log.debug("Entrée ignorée pendant l'indexation : %s", entry.path, exc_info=True)
    return Node(path, total_size, children)


def main():
    """Lance une petite démonstration autonome."""
    if len(sys.argv) < 2:
        print("Usage: squaremaptk.py <directory>")
        return 2
    directory = sys.argv[1]
    if not os.path.isdir(directory):
        print("Répertoire introuvable : %s" % directory)
        return 2

    root = tk.Tk()
    root.title("SquareMap – Tkinter")
    root.geometry("900x650")
    model = build_model(directory)
    widget = SquareMap(root, model=model)
    widget.pack(fill="both", expand=True)
    root.mainloop()
    return 0


__all__ = [
    "EVT_SQUARE_HIGHLIGHTED",
    "EVT_SQUARE_SELECTED",
    "EVT_SQUARE_ACTIVATED",
    "SquareMapEvent",
    "HotMapNavigator",
    "SquareMap",
    "DefaultAdapter",
    "Node",
    "contains_point",
    "coord_bigger_than_padding",
    "split_box",
    "split_by_value",
    "build_model",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
