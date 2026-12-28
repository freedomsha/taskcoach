
# -*- coding: utf-8 -*-
"""Construction d'un arbre de disposition depuis une perspective AUI.

Les informations historiques AuiPaneInfo restent la référence.
L'arbre représente les docks dans des PanedWindow imbriqués et les pages
dans des notebooks automatiques, sans format de sauvegarde supplémentaire.
"""

from dataclasses import dataclass

from .aui_tk_constants import (
    AUI_DOCK_LEFT,
    AUI_DOCK_RIGHT,
    AUI_DOCK_TOP,
    AUI_DOCK_BOTTOM,
    AUI_DOCK_CENTER,
)


@dataclass(frozen=True)
class PaneNode:
    """Feuille représentant un panneau AUI."""

    name: str


@dataclass(frozen=True)
class NotebookNode:
    """Conteneur représentant un notebook automatique et ses pages."""

    name: str
    notebook_id: int
    pages: tuple


@dataclass(frozen=True)
class SplitNode:
    """Branche contenant plusieurs éléments redimensionnables de disposition."""

    orient: str
    children: tuple
    key: tuple = ()


# def make_split(orient, children):
def make_split(orient, children, key=()):
    """Construit une branche uniquement lorsqu'elle est nécessaire.

    Les éléments absents sont ignorés. Une branche vide retourne
    None et une branche à enfant unique retourne directement
    cet enfant.
    """
    children = tuple(
        child
        for child in children
        if child is not None
    )

    if not children:
        return None

    if len(children) == 1:
        return children[0]

    return SplitNode(orient, children, key)


def build_layout_tree(panes):
    """Construit l'arbre depuis les coordonnées historiques wxAUI.

    Les panneaux sont regroupés par direction, couche et rangée.
    Chaque dock est organisé selon dock_pos.

    Les couches sont ensuite assemblées de l'intérieur vers
    l'extérieur, conformément au principe de LayoutAll de wxAUI.

    Args:
        panes: Collection d'instances AuiPaneInfo.

    Returns:
        PaneNode, NotebookNode, SplitNode ou None.
    """
    groups = {}
    notebook_pages = {}

    for pane in panes:
        if pane.IsNotebookPage():
            notebook_pages.setdefault(pane.notebook_id, []).append(pane)
            continue

        if not pane.IsShown():
            continue

        if pane.IsFloating():
            continue

        if pane.IsToolbar():
            continue

        if pane.name in ("toolbar", "status_bar"):
            continue

        key = (
            pane.dock_direction,
            pane.dock_layer,
            pane.dock_row,
        )

        groups.setdefault(key, []).append(pane)

    def build_dock(key):
        """Construit les éléments d'un même dock."""
        direction = key[0]

        members = sorted(
            groups[key],
            key=lambda pane: pane.dock_pos,
        )

        orientation = (
            "horizontal"
            if direction in (
                AUI_DOCK_TOP,
                AUI_DOCK_BOTTOM,
                AUI_DOCK_CENTER,
            )
            else "vertical"
        )

        return make_split(
            orientation,
            [
                NotebookNode(
                    pane.name,
                    pane.notebook_id,
                    tuple(
                        PaneNode(page.name)
                        for page in sorted(
                            notebook_pages.get(pane.notebook_id, ()),
                            key=lambda page: page.dock_pos,
                        )
                    ),
                )
                if pane.IsNotebookControl()
                else PaneNode(pane.name)
                for pane in members
            ],
            key=("dock", *key),
        )

    def docks(direction, layer=None, reverse=False):
        """Retourne les docks correspondant à une direction."""
        keys = [
            key
            for key in groups
            if key[0] == direction
            and (layer is None or key[1] == layer)
        ]

        keys.sort(
            key=lambda key: (key[1], key[2]),
            reverse=reverse,
        )

        return [build_dock(key) for key in keys]

    # Construire le contenu central.
    tree = make_split(
        "horizontal",
        docks(AUI_DOCK_CENTER),
        key=("center",),
    )

    # Les couches supérieures enveloppent les couches inférieures.
    layers = sorted({
        key[1]
        for key in groups
        if key[0] != AUI_DOCK_CENTER
    })

    for layer in layers:
        middle = make_split(
            "horizontal",
            [
                *docks(AUI_DOCK_LEFT, layer),
                tree,
                *docks(AUI_DOCK_RIGHT, layer, reverse=True),
            ],
            key=("layer", layer, "horizontal"),
        )

        tree = make_split(
            "vertical",
            [
                *docks(AUI_DOCK_TOP, layer),
                middle,
                *docks(AUI_DOCK_BOTTOM, layer, reverse=True),
            ],
            key=("layer", layer, "vertical"),
        )

    return tree
