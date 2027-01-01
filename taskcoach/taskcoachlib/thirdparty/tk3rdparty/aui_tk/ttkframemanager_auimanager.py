# -*- coding: utf-8 -*-
"""Gestionnaire AUI basé sur ttk.PanedWindow ou grid et ttk.Notebook.

Cette version conserve l'API de tkframemanager_auimanager.py pour les
opérations de panneaux, mais utilise une disposition ttk explicite.
"""

import logging
import json
import tkinter as tk
# from tkinter import ttk

from .tkframemanager_elements import (
    AuiDockInfo,
    AuiDockingGuideInfo,
    AuiDockUIPart,
    AuiPaneButton,
    AuiManagerEvent,
    AuiPaneInfo,
)
from .tkframemanager_floating import ManagedFrame, TtkFloatingFrame
from .ttkframemanager_guides import DockingGuides
from .ttkframemanager_layouttree import (
    NotebookNode,
    PaneNode,
    SplitNode,
    build_layout_tree,
)
from .ttkauibook import AuiNotebook
from .aui_tk_constants import *
from .tkdockart import AuiDefaultDockArt

log = logging.getLogger(__name__)

NonePaneInfo = AuiPaneInfo()


def _EscapeDelimiters(s):
    """Protège les séparateurs utilisés par le format de sérialisation AUI.

    Les caractères « | » et « ; » sont échappés afin qu'ils puissent être
    conservés dans les valeurs textuelles d'un panneau.

    Args:
        s (str): Texte à protéger.

    Returns:
        str: Texte dans lequel les deux séparateurs sont échappés.
    """
    return s.replace("|", "\\|").replace(";", "\\;")


class TtkPanePlacement:
    """Paramètres de placement d'un panneau dans une grille."""

    POSITIONS = {"left", "right", "top", "bottom", "center"}
    RELATIONS = {"global", "intermediaire", "unitaire"}

    def __init__(
            self,
            relation="unitaire",
            position="center",
            rank="last",
    ):
        """Initialise les paramètres de placement."""
        if relation not in self.RELATIONS:
            raise ValueError("relation doit être global, intermediaire ou unitaire")
        if position not in self.POSITIONS:
            raise ValueError(f"position inconnue : {position}")
        if rank != "last" and not isinstance(rank, int):
            raise TypeError("rank doit être 'last' ou un entier")
        log.debug(
            "TtkPanePlacement.__init__ : %s se place de cette manière"
            " relation:%s, position:%s et rank:%s",
            self.__class__.__name__, relation, position, rank,
        )
        self.relation, self.position, self.rank = relation, position, rank


class TtkGridLayout:
    """Projection déterministe d'une disposition AUI vers tkinter.grid().

    La grille logique comporte trois lignes et trois colonnes(A revoir !!!). Les panneaux
    sont classés par direction, layer, row puis dock_pos. La reconstruction
    complète après chaque changement rend l'ajout, le retrait et le
    réordonnancement idempotents.
    """

    def __init__(self, parent, scrollable=True):
        """Construit le conteneur de panneaux et, si demandé, son dispositif de défilement.

        En mode défilant, les panneaux sont placés dans une frame intégrée à un
        Canvas. La barre verticale n'est affichée que lorsque le contenu dépasse
        la hauteur visible.

        Args:
            parent (tk.Misc) : Widget Tkinter qui accueillera le gestionnaire.
            scrollable (bool) : Active l'enveloppe Canvas et la barre de défilement.
        """
        self.root = None  # Fenêtre principale
        self.canvas = None  # Outil de dessin
        self.scrollbar = None  # Barre de défilement
        self._canvas_window = None  # Fenêtre de dessin
        self._scrollbar_update_pending = False  #
        self._scrollbar_update_id = None  # Nom de la barre de défilement
        self._scrollbar_visible = False  # Choix de l'affichage de la barre de défilement
        self._entries = []  # Liste
        self._split = None  # Séparateur
        self._slots = {}  #
        self._notebook_page_hosts = {}
        # Si l'enveloppe Canvas et la barre de défilement sont activées
        if scrollable:
            self.root = tk.Frame(parent)
            self.root.grid(row=0, column=0, sticky="nsew")
            parent.rowconfigure(0, weight=1)
            parent.columnconfigure(0, weight=1)

            self.canvas = tk.Canvas(self.root, highlightthickness=0)
            self.scrollbar = tk.Scrollbar(
                self.root, orient="vertical", command=self.canvas.yview
            )
            self.canvas.configure(yscrollcommand=self.scrollbar.set)
            self.canvas.grid(row=0, column=0, sticky="nsew")
            self.scrollbar.grid(row=0, column=1, sticky="ns")
            self.scrollbar.grid_remove()
            self.root.rowconfigure(0, weight=1)
            self.root.columnconfigure(0, weight=1)

            self.parent = tk.Frame(self.canvas)
            self._canvas_window = self.canvas.create_window(
                0, 0, window=self.parent, anchor="nw"
            )
            self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")
            self.parent.bind("<Configure>", self._on_content_configure, add="+")
        else:
            self.parent = parent
        self._balance_pending = False
        self._balance_after_id = None
        self._layout_signature = None
        self._tree = None
        self._tree_widget = None
        self._splitters = []
        self._slots = {}
        # Les barres d'outils sont disposées hors de l'arbre des visualiseurs.
        self._toolbar_hosts = {}
        self._toolbar_slots = {}
        self._toolbar_signature = None
        self.rebuild()

    @property
    def pane_parent(self):
        """Retourne le widget parent à utiliser pour créer les panneaux.

        Les widgets gérés doivent être enfants de ce conteneur afin de pouvoir
        être repositionnés dans la grille sans changer leur hiérarchie Tk.
        """
        log.debug(
            "TtkGridLayout.pane_parent : %s est le parent à utiliser"
            " pour créer les panneaux repositionnable !",
            self.parent
        )
        return self.parent

    def _on_canvas_configure(self, event):
        # """Adapte la largeur de la fenêtre Canvas à celle de la zone visible.
        """Adapte le conteneur AUI à la zone visible du Canvas.

        Args:
            event: Événement Configure contenant les nouvelles dimensions du Canvas.
        """
        if event.widget is not self.canvas:
            return

        if event.width <= 1 or event.height <= 1:
            return

        # self.canvas.itemconfigure(self._canvas_window, width=event.width)
        self.canvas.itemconfigure(
            self._canvas_window,
            width=event.width,
            height=event.height,  # Risque de blocage de défilement vertical !?
        )  # Sauf que je crois que la version historique est plutôt comme ceci.
        # En tout cas, au 01/01/2027, c'est visuellement mieux avec height !
        # Auparavant, la hauteur était volontairement commentée.
        # Pourquoi c'est problématique ? :
        # Le Canvas contient un Frame qui héberge les panneaux AUI.
        # La hauteur de ce Frame doit pouvoir suivre celle de son contenu.
        # Or, le nouveau code impose la hauteur de la zone visible du Canvas.
        # Cela entre en contradiction avec _update_scrollbar_visibility(),
        # qui compare précisément la hauteur du contenu avec celle de la zone
        # visible pour déterminer si la barre de défilement est nécessaire.
        # Scénario affecté :
        # - Disposition AUI comportant plusieurs panneaux verticaux.
        # - Contenu plus haut que la fenêtre disponible.
        # - Redimensionnement de la fenêtre principale.
        # - Risque de réduction artificielle du conteneur
        #   et de disparition du défilement nécessaire.
        # La largeur doit suivre le Canvas, mais
        # la hauteur doit rester déterminée par le contenu.

        self._schedule_scrollbar_update()

    def _on_content_configure(self, _event=None):
        """Met à jour la région défilable après un changement de taille du contenu.

        Args:
            _event: Événement Configure Tkinter (facultatif).
        """
        self.canvas.configure(
            scrollregion=self.canvas.bbox("all") or (0, 0, 0, 0)
        )
        self._schedule_scrollbar_update()

    def _schedule_scrollbar_update(self):
        """Programme une vérification différée de la nécessité de la barre verticale.

        Plusieurs événements Configure successifs sont regroupés en une seule
        tâche after_idle pour éviter des recalculs redondants pendant le
        réagencement des widgets.
        """
        if self._scrollbar_update_pending or self.root is None:
            return
        self._scrollbar_update_pending = True
        self._scrollbar_update_id = self.root.after_idle(
            self._update_scrollbar_visibility
        )

    def _update_scrollbar_visibility(self):
        """Affiche ou masque la barre de défilement selon la hauteur du contenu.

        La comparaison est effectuée entre la hauteur réelle du contenu dans le
        Canvas et celle de la zone visible. Si le défilement devient inutile,
        la vue est replacée en haut.
        """
        self._scrollbar_update_pending = False
        self._scrollbar_update_id = None
        if self.root is None or not self.root.winfo_exists():
            return

        bounds = self.canvas.bbox(self._canvas_window)
        content_height = bounds[3] - bounds[1] if bounds else 0
        viewport_height = self.canvas.winfo_height()
        needs_scrollbar = viewport_height > 1 and content_height > viewport_height
        if needs_scrollbar == self._scrollbar_visible:
            return

        self._scrollbar_visible = needs_scrollbar
        if needs_scrollbar:
            self.scrollbar.grid()
        else:
            self.scrollbar.grid_remove()
            self.canvas.yview_moveto(0)

    @staticmethod
    def _direction(pane):
        """
        Retourne la direction du panneau.

        A gauche(par défaut), à droite, au-dessus, en-dessous ou au centre.

        Args:
            pane: Panneau choisi.

        Returns:
            La direction du panneau.
        """
        direction = getattr(pane, "dock_direction", AUI_DOCK_LEFT)
        return {
            AUI_DOCK_LEFT: "left",
            AUI_DOCK_RIGHT: "right",
            AUI_DOCK_TOP: "top",
            AUI_DOCK_BOTTOM: "bottom",
        }.get(direction, "center")

    @staticmethod
    def _sort_key(entry):
        """
        Retourne la clé de tri pour un panneau.

        Args:
            entry: Le nom du panneau.

        Returns:
            La clé de tri pour le panneau.
        """
        pane = entry["pane"]
        return (
            getattr(pane, "dock_layer", 0),
            getattr(pane, "dock_row", 0),
            getattr(pane, "dock_pos", 0),
            entry["order"],
        )

    def add(self, widget, pane):
        """Enregistre un panneau dans la disposition.

        Ajoute un widget.

        Args:
            widget: Widget à ajouter.
            pane: Panneau où l'ajouter.

        Returns:

        """
        # # Retirer le widget s'il est déjà présent
        # self.remove(widget, rebuild=False)
        for entry in self._entries:
            if entry["widget"] is widget:
                entry["pane"] = pane
                self.rebuild()
                return
        # Ajouter le widget à la grille
        self._entries.append(
            {"widget": widget, "pane": pane, "order": len(self._entries)}
        )
        # Reconstruire la grille
        self.rebuild()

    def remove(self, widget, rebuild=True):
        """
        Retire un widget.

        Args:
            widget: Widget à retirer.
            rebuild: Indique si la reconstruction doit être effectuée.

        Returns:
            True si le widget a été retiré, False sinon.

        """
        found = False
        for entry in list(self._entries):
            if entry["widget"] is widget:
                try:
                    widget.grid_forget()
                except tk.TclError:
                    pass
                self._entries.remove(entry)
                found = True
        if rebuild and found:
            self.rebuild()
        return found

    # def _slot(self, pane, side_index):
    def _slot(self, pane, side_index, nb_left, nb_right, nb_top, nb_bottom, has_center, top_offset, left_offset, central_height, central_width, nb_rows, nb_cols):
        """
        Positionne le panneau avec un index.

        Args:
            pane: Panneau à positionner.
            side_index: Index sur le côté.

        Returns:
            Les coordonnées de la position du panneau.
        """
        # TODO : à revoir avec la ToolBar et la barre d'info.
        direction = self._direction(pane)
        if direction == "left":
            # return side_index, 0, 1, 1
            return top_offset + side_index, 0, 1, 1
        if direction == "right":
            # return side_index, 2, 1, 1
            return top_offset + side_index, nb_cols - 1, 1, 1
        if direction == "top":
            # return 0, side_index, 1, 1
            return 0, left_offset + side_index, 1, 1
        if direction == "bottom":
            # return 2, side_index, 1, 1
            return nb_rows - 1, left_offset + side_index, 1, 1
        # return 1, 1, 1, 1
        return top_offset + central_height // 2, left_offset + central_width // 2, 1, 1

    @staticmethod
    def _splitter(parent, orient):
        """ Crée un séparateur PanedWindow."""
        return tk.PanedWindow(parent, orient=orient, showhandle=True,
                              sashwidth=8, handlesize=8, borderwidth=0)

    @staticmethod
    def _arrange(split, children):
        """Synchronise les enfants d'un PanedWindow.

        Ne touche aux séparateurs que si leurs enfants changent.
        Préserve les séparateurs lorsque la disposition est inchangée.
        Retourne True si la structure a été modifiée.
        """
        children = list(children)
        current = list(map(str, split.panes()))
        wanted = list(map(str, children))
        if current == wanted:
            # return
            return False
        for child in current:
            if child not in wanted:
                split.forget(child)

        horizontal = str(split.cget("orient")) == "horizontal"
        min_size = 100 if horizontal else 50
        # Attention : les valeurs de 100 et 50 pixels constituent
        # des tailles minimales initiales que je propose,
        # et non des valeurs imposées par Task Coach.
        # TODO : Les barres d'outils et d'état devront faire l'objet
        #  d'un traitement particulier pour ne pas occuper une place excessive.

        for index, child in enumerate(children):
            current = list(map(str, split.panes()))
            if index < len(current) and current[index] == str(child):
                continue
            if str(child) in current:
                split.forget(child)
                current = list(map(str, split.panes()))
            # options = dict(before=current[index]) if index < len(current) else {}
            options = {
                "stretch": "always",
                "minsize": min_size,
            }
            if index < len(current):
                options["before"] = current[index]
            # split.add(child, stretch="always", **options)
            # # stretch="always" ne garantit ni une taille minimale convenable,
            # # ni une répartition équilibrée des panneaux déjà présents.
            split.add(child, **options)

        return True

    @staticmethod
    def _balance_split(split, fixed_sizes=None):
        """Répartit l'espace disponible entre les panneaux.

        Cette méthode permet de répartir les panneaux flexibles équitablement
        et de réserver une hauteur spécifique à la barre d'état.

        Elle doit être appelée uniquement lorsque la structure change :
        ajout, suppression, déplacement ou réamarrage d'un panneau.
        Il ne faut surtout pas l'appeler à chaque événement <Configure>,
        sinon les déplacements manuels des séparateurs seront continuellement
        annulés.

        Args:
            split : PanedWindow à équilibrer.
            fixed_sizes : Dictionnaire associant le chemin Tk d'un panneau
             à une taille fixe en pixels.

        Returns:
            None
        """
        children = list(split.panes())

        if len(children) < 2:
            return

        fixed_sizes = fixed_sizes or {}

        horizontal = str(split.cget("orient")) == "horizontal"

        total = (
            split.winfo_width()
            if horizontal
            else split.winfo_height()
        )

        sash_size = int(split.cget("sashwidth"))

        available = total - sash_size * (len(children) - 1)

        if available <= 0:
            return

        fixed_total = sum(
            fixed_sizes.get(str(child), 0)
            for child in children
        )

        flexible_count = sum(
            str(child) not in fixed_sizes
            for child in children
        )

        if flexible_count == 0:
            return

        flexible_size = (
                                available - fixed_total
                        ) // flexible_count

        if flexible_size <= 0:
            return

        position = 0

        for index, child in enumerate(children[:-1]):
            size = fixed_sizes.get(
                str(child), flexible_size
            )

            position += size

            if horizontal:
                split.sash_place(index, position, 0)
            else:
                split.sash_place(index, 0, position)

            position += sash_size

    def _schedule_balance(self):
        """Regroupe les demandes de rééquilibrage."""
        if self._balance_pending:
            return

        if not self.parent.winfo_exists():
            return
        self._balance_pending = True
        self._balance_after_id = self.parent.after_idle(self._balance_layout)

    def _balance_layout(self):
        """Dimensionne les séparateurs du plus général au plus local-particulier.

        Équilibre récursivement les séparateurs.

        Seuls les PanedWindow sont équilibrés, pas les visualiseurs.
        Seuls les visualiseurs appartiennent désormais
        au système de PanedWindow.
        """
        self._balance_pending = False
        self._balance_after_id = None

        if not self.parent.winfo_exists():
            return

        # if self._split is None:
        if self._tree_widget is None:
            return

        # if not self._split.winfo_exists():
        if not self._tree_widget.winfo_exists():
            return

        # Laisse Tkinter terminer les calculs de géométrie.
        self.parent.update_idletasks()

        # if not self._split.winfo_ismapped():
        if not self._tree_widget.winfo_ismapped():
            # Le premier affichage déclenchera le calcul.
            return

        # fixed_sizes = {}
        #
        # # Ne pas étirer verticalement les barres
        # # d'outils et d'état comme des visualiseurs.
        # for side in ("top", "bottom"):
        #     entries = [
        #         entry for entry in self._entries
        #         if self._direction(entry["pane"]) == side
        #     ]
        #
        #     if entries and all(
        #             entry["pane"].name in ("toolbar", "status_bar")
        #             for entry in entries
        #     ):
        #         group = self._groups[side]
        #
        #         height = max(
        #             entry["widget"].winfo_reqheight()
        #             for entry in entries
        #         )
        #
        #         height = max(24, height)
        #
        #         fixed_sizes[str(group)] = height
        #
        #         self._split.paneconfigure(
        #             group,
        #             minsize=height,
        #             stretch="never",
        #             height=height,
        #         )

        # Les séparateurs sont enregistrés dans l'ordre
        # de construction, du parent vers les descendants.
        for splitter in self._splitters:
            if splitter.winfo_exists():
                # # 1. Répartir verticalement les grandes zones.
                # # self._balance_split(self._split, fixed_sizes)
                # self._balance_split(self._split)
                self._balance_split(splitter)
                self.parent.update_idletasks()

        # Il n'existe alors plus de traitement spécifique pour _middle, _groups["top"], _groups["right"], etc.
        # # 2. Répartir horizontalement gauche/centre/droite.
        # self._balance_split(self._middle)
        # self.parent.update_idletasks()
        #
        # # 3. Répartir les visualiseurs de chaque groupe.
        # for group in self._groups.values():
        #     self._balance_split(group)

    # Cette méthode transforme récursivement l'arbre logique en widgets.
    def _render_node(self, node, parent, entries):
        """Construit récursivement les widgets de disposition.

        Les visualiseurs conservent leur parent Tkinter initial.
        Seuls les PanedWindow et leurs emplacements sont créés
        dans la nouvelle hiérarchie graphique.

        Args:
            node: PaneNode, NotebookNode ou SplitNode.
            parent: Parent graphique du nouvel emplacement.
            entries: Panneaux indexés par leur nom.
        """
        if isinstance(node, NotebookNode):
            entry = entries[node.name]
            widget = entry["widget"]

            slot = tk.Frame(parent)
            slot.rowconfigure(0, weight=1)
            slot.columnconfigure(0, weight=1)

            widget.grid(
                in_=slot,
                row=0,
                column=0,
                sticky="nsew",
            )

            widget.lift()

            self._slots[widget] = slot

            for page in node.pages:
                page_entry = entries.get(page.name)
                host_info = self._notebook_page_hosts.get(
                    page_entry["widget"]
                ) if page_entry is not None else None
                if host_info is not None:
                    host_info[1].rowconfigure(0, weight=1)
                    host_info[1].columnconfigure(0, weight=1)
                    page_entry["widget"].grid(
                        in_=host_info[1],
                        row=0,
                        column=0,
                        sticky="nsew",
                    )

            return slot

        if isinstance(node, PaneNode):
            entry = entries[node.name]
            widget = entry["widget"]

            slot = tk.Frame(parent)
            slot.rowconfigure(0, weight=1)
            slot.columnconfigure(0, weight=1)

            widget.grid(
                in_=slot,
                row=0,
                column=0,
                sticky="nsew",
            )

            widget.lift()

            self._slots[widget] = slot

            return slot

        if isinstance(node, SplitNode):
            splitter = self._splitter(
                parent,
                node.orient,
            )

            self._splitters.append(splitter)

            children = [
                self._render_node(
                    child,
                    splitter,
                    entries,
                )
                for child in node.children
            ]

            self._arrange(splitter, children)

            return splitter

        raise TypeError(
            f"Type de nœud inconnu : {type(node)}"
        )

    def _destroy_tree(self):
        """Détruit la disposition sans détruire les visualiseurs."""

        for widget in list(self._slots):
            try:
                widget.grid_forget()
            except tk.TclError:
                pass

        if self._tree_widget is not None:
            if self._tree_widget.winfo_exists():
                self._tree_widget.destroy()

        self._tree_widget = None
        self._tree = None

        self._slots.clear()
        self._splitters.clear()

    # # version pour grid
    # def rebuild(self):
    #     """
    #     Reconstruit la grille Tkinter correspondant aux panes AUI.
    #
    #     Contient le principe de construction des panneaux.
    #     """
    #     # Retirer tous les widgets actuellement placés
    #     for entry in self._entries:
    #         try:
    #             entry["widget"].grid_forget()
    #         except tk.TclError:
    #             pass
    #
    #     groups = {
    #         "left": [],
    #         "right": [],
    #         "top": [],
    #         "bottom": [],
    #         "center": [],
    #     }
    #
    #     # Regrouper les widgets par direction, classer réellement chaque pane dans son groupe
    #     for entry in self._entries:
    #         # groups[self._direction(entry["pane"])].append(entry)
    #         direction = self._direction(entry["pane"])
    #         groups[direction].append(entry)
    #     # Tri des widgets par ordre d'ajout, conserver l'ordre AUI
    #     for entries in groups.values():
    #         entries.sort(key=self._sort_key)
    #
    #     nb_left = len(groups["left"])
    #     nb_right = len(groups["right"])
    #     nb_top = len(groups["top"])
    #     nb_bottom = len(groups["bottom"])
    #     has_center = len(groups["center"]) > 0
    #
    #     top_offset = 1 if nb_top > 0 else 0
    #     left_offset = 1 if nb_left > 0 else 0
    #
    #     # Les panneaux gauche/droit déterminent la hauteur de la zone centrale ;
    #     # les panneaux haut/bas en déterminent la largeur. Une cellule centrale
    #     # est réservée lorsqu’au moins un panneau central est présent.
    #     central_height = max(nb_left, nb_right, 1 if has_center else 0)
    #     central_width = max(nb_top, nb_bottom, 1 if has_center else 0)
    #
    #     nb_rows = top_offset + central_height + (1 if nb_bottom > 0 else 0)
    #     nb_cols = left_offset + central_width + (1 if nb_right > 0 else 0)
    #
    #     # Placer les widgets dans la grille
    #     # _slot() traduit l’index de chaque groupe en coordonnées de grille.
    #     # Les cellules sont ensuite étirées pour occuper tout l’espace disponible.
    #     for direction, entries in groups.items():
    #         for index, entry in enumerate(entries):
    #             # Calculer la position du widget
    #             # row, column, rowspan, columnspan = self._slot(entry["pane"], index)
    #             row, column, rowspan, columnspan = self._slot(
    #                 entry["pane"], index, nb_left, nb_right, nb_top, nb_bottom,
    #                 has_center, top_offset, left_offset, central_height, central_width, nb_rows, nb_cols
    #             )
    #             # Stocker la position du widget
    #             entry["grid"] = (row, column, rowspan, columnspan)
    #             # Placer le widget dans la grille
    #             entry["widget"].grid(
    #                 row=row,
    #                 column=column,
    #                 rowspan=rowspan,
    #                 columnspan=columnspan,
    #                 sticky="nsew",
    #                 padx=1,
    #                 pady=1,
    #             )
    #     # Configurer l'expansion des lignes et des colonnes
    #     # for i in range(3):
    #     #     self.parent.rowconfigure(i, weight=1 if i == 1 else 0)
    #     #     self.parent.columnconfigure(i, weight=1 if i == 1 else 0)
    #     for row in range(nb_rows):
    #         weight = 1 if top_offset <= row < top_offset + central_height else 0
    #         self.parent.rowconfigure(row, weight=weight)
    #     for column in range(nb_cols):
    #         weight = 1 if left_offset <= column < left_offset + central_width else 0
    #         self.parent.columnconfigure(column, weight=weight)

    def _ensure_toolbar_hosts(self):
        """Crée les quatre zones fixes réservées aux barres d'outils."""
        if self._toolbar_hosts:
            return
        for side in ("top", "bottom", "left", "right"):
            self._toolbar_hosts[side] = tk.Frame(
                self.parent, borderwidth=0, highlightthickness=0
            )
        self.parent.rowconfigure(0, weight=0)
        self.parent.rowconfigure(1, weight=1)
        self.parent.rowconfigure(2, weight=0)
        self.parent.columnconfigure(0, weight=0)
        self.parent.columnconfigure(1, weight=1)
        self.parent.columnconfigure(2, weight=0)
        self._toolbar_hosts["top"].grid(row=0, column=1, sticky="ew")
        self._toolbar_hosts["left"].grid(row=1, column=0, sticky="ns")
        self._toolbar_hosts["right"].grid(row=1, column=2, sticky="ns")
        self._toolbar_hosts["bottom"].grid(row=2, column=1, sticky="ew")

    def _set_toolbar_orientation(self, toolbar, side):
        """Synchronise l'orientation interne de l'AuiToolBar avec son dock."""
        vertical = side in ("left", "right")
        vertical_flag = globals().get("AUI_TB_VERTICAL")
        setter = getattr(toolbar, "SetAGWWindowStyleFlag", None)
        if vertical_flag is not None and callable(setter):
            style = int(getattr(toolbar, "_agwStyle", 0))
            style = style | vertical_flag if vertical else style & ~vertical_flag
            setter(style)
            return
        orientation = (
            globals().get("AUI_TBTOOL_VERT_CLOCKWISE", 1)
            if vertical else globals().get("AUI_TBTOOL_HORIZONTAL", 0)
        )
        if hasattr(toolbar, "_orientation"):
            toolbar._orientation = orientation
            art = getattr(toolbar, "_art", None)
            if art is not None and callable(getattr(art, "SetOrientation", None)):
                art.SetOrientation(orientation)
            refresh = getattr(toolbar, "Refresh", None)
            if callable(refresh):
                refresh()

    def _rebuild_toolbars(self):
        """Place les barres d'outils dans des zones fixes hors des PanedWindow."""
        toolbars = [
            entry for entry in self._entries
            if entry["pane"].IsToolbar()
            and entry["pane"].IsShown()
            and not entry["pane"].IsFloating()
        ]
        ordered = sorted(toolbars, key=self._sort_key)
        signature = tuple(
            (str(e["widget"]), self._direction(e["pane"]),
             getattr(e["pane"], "dock_layer", 0),
             getattr(e["pane"], "dock_row", 0),
             getattr(e["pane"], "dock_pos", 0))
            for e in ordered
        )
        if signature == self._toolbar_signature:
            return
        self._ensure_toolbar_hosts()

        for widget, slot in list(self._toolbar_slots.items()):
            try:
                widget.grid_forget()
            except tk.TclError:
                pass
            try:
                slot.destroy()
            except tk.TclError:
                pass
        self._toolbar_slots.clear()

        for host in self._toolbar_hosts.values():
            for child in host.winfo_children():
                try:
                    child.destroy()
                except tk.TclError:
                    pass
            host.grid_remove()

        grouped = {side: [] for side in ("top", "bottom", "left", "right")}
        for entry in ordered:
            side = self._direction(entry["pane"])
            if side not in grouped:
                side = "top"
            grouped[side].append(entry)

        for side, side_entries in grouped.items():
            if not side_entries:
                continue
            host = self._toolbar_hosts[side]
            host.grid()
            for index, entry in enumerate(side_entries):
                pane, widget = entry["pane"], entry["widget"]
                slot = tk.Frame(host, borderwidth=0, highlightthickness=0)
                if side in ("top", "bottom"):
                    row = max(0, int(getattr(pane, "dock_row", 0)))
                    column = index
                else:
                    row = index
                    column = max(0, int(getattr(pane, "dock_row", 0)))
                slot.grid(row=row, column=column, sticky="nsew")
                slot.rowconfigure(0, weight=1)
                slot.columnconfigure(0, weight=1)
                try:
                    widget.grid(in_=slot, row=0, column=0, sticky="nsew")
                except tk.TclError:
                    slot.destroy()
                    continue
                self._toolbar_slots[widget] = slot
        self._toolbar_signature = signature

    # Version pour PanedWindows
    def rebuild(self):
        """Projette les directions AUI dans des séparateurs imbriqués.

        Cette méthode est appelée après chaque ajout, suppression ou modification.

        Synchronise les PanedWindow avec les coordonnées AUI.

        L'arbre est recalculé depuis les AuiPaneInfo.

        La disposition graphique est reconstruite uniquement
        lorsqu'une modification de sa structure est détectée.
        """
        entries = {
            entry["pane"].name: entry
            for entry in self._entries
            if not entry["pane"].IsToolbar()
        }
        self._rebuild_toolbars()
        # if self._split is None:
        #     if not self._entries:
        #         return
        #     self._split = self._splitter(self.parent, tk.VERTICAL)
        #     self._split.grid(sticky="nsew", row=0, column=0)
        #     self.parent.rowconfigure(0, weight=1)
        #     self.parent.columnconfigure(0, weight=1)
        #     self._middle = self._splitter(self._split, tk.HORIZONTAL)
        #     self._groups = {}
        #     for side in ("top", "bottom", "left", "center", "right"):
        #         horizontal = side in ("top", "bottom")
        #         self._groups[side] = self._splitter(
        #             self._split if horizontal else self._middle,
        #             tk.HORIZONTAL if horizontal else tk.VERTICAL)
        #     self._split.bind(
        #         "<Map>",
        #         lambda event: self._schedule_balance(),
        #         add="+",
        #     )
        tree = build_layout_tree(
            entry["pane"]
            for entry in self._entries
        )

        log.debug(
            "TtkGridLayout.rebuild : arbre=%r",
            tree,
        )

        for entry in self._entries:
            pane = entry["pane"]

            log.debug(
                "AUI : name=%s, direction=%s, "
                "layer=%s, row=%s, pos=%s, "
                "shown=%s, floating=%s, proportion=%s",
                pane.name,
                pane.dock_direction,
                pane.dock_layer,
                pane.dock_row,
                pane.dock_pos,
                pane.IsShown(),
                pane.IsFloating(),
                pane.dock_proportion,
            )

        # groups = {side: [] for side in self._groups}
        # used = set()
        # for entry in sorted(self._entries, key=self._sort_key):
        #     widget = entry["widget"]
        #     side = self._direction(entry["pane"])
        #     group = self._groups[side]
        #     slot = self._slots.get(widget)
        #     if slot is None or slot.master is not group:
        #         if slot is not None:
        #             widget.grid_forget()
        #             slot.destroy()
        #         slot = self._slots[widget] = ttk.Frame(group)
        #         slot.rowconfigure(0, weight=1)
        #         slot.columnconfigure(0, weight=1)
        #         widget.grid(in_=slot, row=0, column=0, sticky="nsew")
        #         widget.lift()
        #     groups[side].append(slot)
        #     used.add(widget)
        # for widget in self._slots.keys() - used:
        #     self._slots.pop(widget).destroy()
        # for side, slots in groups.items():
        #     self._arrange(self._groups[side], slots)
        # middle = [self._groups[s] for s in ("left", "center", "right") if groups[s]]
        # self._arrange(self._middle, middle)
        # rows = [self._groups["top"]] if groups["top"] else []
        # if middle:
        #     rows.append(self._middle)
        # if groups["bottom"]:
        #     rows.append(self._groups["bottom"])
        # self._arrange(self._split, rows)
        # signature = tuple(
        #     (
        #         str(entry["widget"]),
        #         self._direction(entry["pane"]),
        #         self._sort_key(entry),
        #     )
        #     for entry in sorted(
        #         self._entries,
        #         key=self._sort_key
        #     )
        # )
        signature = (
            tree,
            tuple(sorted(
                (name, str(entry["widget"]))
                for name, entry in entries.items()
            )),
        )

        # if signature != self._layout_signature:
        #     self._layout_signature = signature
        #     self._schedule_balance()

        # Préserver les séparateurs et leurs dimensions lorsque
        # la structure ainsi que les widgets sont inchangés.
        if signature == self._layout_signature:
            return

        self._destroy_tree()

        self._tree = tree

        if tree is None:
            self._layout_signature = signature
            return

        self._tree_widget = self._render_node(
            tree,
            self.parent,
            entries,
        )

        self.parent.rowconfigure(1, weight=1)
        self.parent.columnconfigure(1, weight=1)

        self._tree_widget.grid(
            row=1,
            column=1,
            sticky="nsew",
        )

        self._tree_widget.bind(
            "<Map>",
            lambda event: self._schedule_balance(),
            add="+",
        )

        self._layout_signature = signature

        self._schedule_balance()

    def clear(self):
        """
        Retire tous les widgets/tous les panneaux de la disposition.
        """
        if self._balance_after_id is not None:
            try:
                self.parent.after_cancel(self._balance_after_id)
            except tk.TclError:
                pass

            self._balance_after_id = None

        self._balance_pending = False
        for widget, slot in list(self._toolbar_slots.items()):
            try:
                widget.grid_forget()
            except tk.TclError:
                pass
            try:
                slot.destroy()
            except tk.TclError:
                pass
        self._toolbar_slots.clear()
        for host in self._toolbar_hosts.values():
            try:
                host.destroy()
            except tk.TclError:
                pass
        self._toolbar_hosts.clear()
        self._toolbar_signature = None
        # for entry in list(self._entries):
        #     try:
        #         entry["widget"].grid_forget()
        #     except tk.TclError:
        #         pass
        self._destroy_tree()
        self._entries.clear()
        # if self._split is not None:
        #     self._split.destroy()
        #     self._split = None
        #     self._slots.clear()
        self._layout_signature = None
        # if self.canvas is not None and self.canvas.winfo_exists():
        if self.canvas is not None:
            if self.canvas.winfo_exists():
                self.canvas.configure(
                    scrollregion=(
                            self.canvas.bbox("all")
                            or (0, 0, 0, 0)
                    )
                )
                self._schedule_scrollbar_update()

    def destroy(self):
        """Annule les tâches différées puis détruit l'enveloppe graphique.

        La frame parente n'est pas détruite lorsque le gestionnaire fonctionne
        en mode non défilant (root vaut alors None).
        """
        if self.root is None:
            return

        if self._scrollbar_update_id is not None:
            try:
                self.root.after_cancel(self._scrollbar_update_id)
            except tk.TclError:
                pass
            self._scrollbar_update_id = None
        try:
            if self.root.winfo_exists():
                self.root.destroy()
        except tk.TclError:
            pass


class AuiManager:
    """Gère les panneaux d'une interface Tkinter selon une API compatible wxAUI.

    Le gestionnaire conserve les objets AuiPaneInfo et traduit leur état en
    placements dans une grille Tkinter. Il prend également en charge le
    masquage, le flottement dans des fenêtres Toplevel et la sauvegarde ou la
    restauration des perspectives de disposition.

    Args:
        managed_window (tk.Misc, optional): Fenêtre principale à gérer.
        agwFlags (int, optional): Options de fonctionnement AUI.
    """
    def __init__(self, managed_window=None, agwFlags=None):
        """Initialise le gestionnaire AUI adapté à Tkinter.

            Args:
                managed_window (tk.Misc, optional): Fenêtre ou frame dont les
                    panneaux seront gérés.
                agwFlags (int, optional): Drapeaux de configuration AUI.
                    Les valeurs par défaut sont utilisées si l'argument est omis.
        """
        self._frame = None
        self._panes = []
        self._notebooks = {}
        self._notebook_page_hosts = {}
        self._docks = []
        self._uiparts = []
        self._art = None
        self._agwFlags = AUI_MGR_DEFAULT if agwFlags is None else agwFlags
        self._active_pane = None
        self._updating = False
        self._dock_hosts = {}
        self._layout = None
        self._pane_parent = None
        self._docking_guides = None
        self._dock_size_constraint = (0.0, 0.0)
        self._pane_button_canvases = {}
        self._pane_button_parts = {}
        self._pane_button_callbacks = {}
        self._hovered_button = None
        self._pressed_button = None
        self._maximized_pane = None
        self._maximized_visibility = None
        self._art = AuiDefaultDockArt()
        if managed_window is not None:
            self.SetManagedWindow(managed_window)

    def GetArtProvider(self):
        """Retourne le fournisseur de rendu associé au gestionnaire.

            Returns:
                object: Fournisseur d'apparence, ou None si aucun n'est défini.
        """
        return self._art

    def SetArtProvider(self, art):
        """Définit le fournisseur de rendu associé au gestionnaire.

            Args:
                art: Fournisseur d'apparence à conserver.
        """
        if art is None:
            raise ValueError("art ne peut pas être None")
        self._art = art
        self.LayoutAll()

    def FireEvent(self, event_type, pane=None, button=None, dc=None):
        """Crée un événement AUI associé au gestionnaire."""

        event = AuiManagerEvent(
            manager=self,
            pane=pane,
            button=button,
            dc=dc,
        )

        event.event_type = event_type
        return event

    def AttachPaneButtonCanvas(
        self, pane, canvas, on_close=None, on_minimize=None
    ):
        """Relie un Canvas d'en-tête au rendu et aux actions AUI."""
        self._pane_button_canvases[pane] = canvas
        self._pane_button_callbacks[pane] = {
            AUI_BUTTON_CLOSE: on_close,
            AUI_BUTTON_MINIMIZE: on_minimize,
        }
        canvas.bind(
            "<Configure>",
            lambda event, item=pane: self._onPaneButtonCanvasConfigure(
                item, event
            ),
            add="+",
        )
        canvas.bind(
            "<Motion>",
            lambda event, item=pane: self._onPaneButtonMotion(item, event),
            add="+",
        )
        canvas.bind(
            "<Leave>",
            lambda _event, item=pane: self._onPaneButtonLeave(item),
            add="+",
        )
        canvas.bind(
            "<ButtonPress-1>",
            lambda event, item=pane: self._onPaneButtonPress(item, event),
            add="+",
        )
        canvas.bind(
            "<ButtonRelease-1>",
            lambda event, item=pane: self._onPaneButtonRelease(item, event),
            add="+",
        )
        canvas.bind(
            "<Destroy>",
            lambda event, item=pane: self._onPaneButtonCanvasDestroy(
                item, event
            ),
            add="+",
        )
        self.LayoutPaneButtons(pane)
        self.Render()

    def _onPaneButtonCanvasConfigure(self, pane, _event):
        self.LayoutPaneButtons(pane)
        self.Render(pane)

    def _onPaneButtonCanvasDestroy(self, pane, event):
        if event.widget is not self._pane_button_canvases.get(pane):
            return
        self._pane_button_canvases.pop(pane, None)
        parts = self._pane_button_parts.pop(pane, ())
        if self._hovered_button in parts:
            self._hovered_button = None
        if self._pressed_button in parts:
            self._pressed_button = None
        self._pane_button_callbacks.pop(pane, None)
        self._uiparts = [
            part
            for existing in self._pane_button_parts.values()
            for part in existing
        ]

    def LayoutPaneButtons(self, pane=None):
        """Calcule les rectangles des boutons dans leurs Canvas d'en-tête."""
        panes = (
            (pane,)
            if pane is not None
            else tuple(self._pane_button_canvases)
        )
        visible_pane_count = sum(
            item.IsShown() for item in self._pane_button_canvases
        )
        button_size = max(
            1, self._art.GetMetric(AUI_DOCKART_PANE_BUTTON_SIZE)
        )
        for item in panes:
            canvas = self._pane_button_canvases.get(item)
            if canvas is None or not canvas.winfo_exists():
                continue
            if visible_pane_count > 1 and item.IsShown():
                canvas.grid()
                buttons = item.buttons
            else:
                canvas.grid_remove()
                buttons = ()
            width = max(1, len(buttons) * button_size + 4)
            height = button_size + 4
            if (
                int(canvas.cget("width")) != width
                or int(canvas.cget("height")) != height
            ):
                canvas.configure(width=width, height=height)
            parts = []
            for index, button in enumerate(buttons):
                rect = (2 + index * button_size, 2, button_size, button_size)
                button.rect = rect
                part = AuiDockUIPart()
                part.type = AuiDockUIPart.typePaneButton
                part.pane = item
                part.button = button
                part.rect = rect
                parts.append(part)
            self._pane_button_parts[item] = parts
        self._uiparts = [
            part
            for parts in self._pane_button_parts.values()
            for part in parts
        ]

    def _renderPaneButtons(self, pane=None):
        """Dessine les boutons AUI via l'art provider sur chaque Canvas."""
        panes = (
            (pane,)
            if pane is not None
            else tuple(self._pane_button_canvases)
        )
        for item in panes:
            canvas = self._pane_button_canvases.get(item)
            if canvas is None or not canvas.winfo_exists():
                continue
            width = max(1, canvas.winfo_width(), int(canvas.cget("width")))
            height = max(1, canvas.winfo_height(), int(canvas.cget("height")))
            canvas.delete("all")
            self._art.DrawCaptionBackground(
                canvas, (0, 0, width, height), item
            )
            for part in self._pane_button_parts.get(item, ()):
                self.DrawPaneButton(canvas, part)

    def DrawPaneButton(self, canvas, part):
        """Dessine un bouton et applique son état de survol ou d'appui."""
        state = AUI_BUTTON_STATE_NORMAL
        if part is self._pressed_button:
            state = AUI_BUTTON_STATE_PRESSED
        elif part is self._hovered_button:
            state = AUI_BUTTON_STATE_HOVER
        part.button.state = state
        self._art.DrawPaneButton(
            canvas,
            canvas,
            part.button.button_id,
            state,
            part.rect,
            part.pane,
        )

    def HitTestPaneButton(self, pane, x, y):
        """Retourne l'élément de bouton situé sous les coordonnées du Canvas."""
        for part in self._pane_button_parts.get(pane, ()):
            left, top, width, height = part.rect
            if left <= x < left + width and top <= y < top + height:
                return part
        return None

    def RefreshButton(self, part):
        """Redessine le Canvas de l'en-tête contenant le bouton."""
        self.Render(part.pane)
        # TODO :
        #  Cette méthode ne redessine pas réellement un seul bouton :
        #  elle redessine tous les boutons du panneau.
        #
        #  Ce n'est pas nécessairement incorrect visuellement.
        #  D'ailleurs, ton ArtProvider dessine directement sur un Canvas
        #  et ne semble pas encore utiliser de tags permettant d'effacer
        #  proprement un bouton isolé.
        #
        #  Je préfère donc conserver ce fonctionnement pour le moment.
        #  Nous pourrons optimiser le rafraîchissement
        #  après avoir stabilisé le cycle global,
        #  en ajoutant une gestion explicite des éléments graphiques
        #  de chaque bouton.

    def _onPaneButtonMotion(self, pane, event):
        part = self.HitTestPaneButton(pane, event.x, event.y)
        if part is not self._hovered_button:
            self._hovered_button = part
            self.RefreshButton(part) if part is not None else self.Render(pane)

    def _onPaneButtonLeave(self, pane):
        if self._hovered_button in self._pane_button_parts.get(pane, ()):
            self._hovered_button = None
            self.Render(pane)

    def _onPaneButtonPress(self, pane, event):
        self._pressed_button = self.HitTestPaneButton(pane, event.x, event.y)
        if self._pressed_button is not None:
            self.RefreshButton(self._pressed_button)
            return "break"

    def _onPaneButtonRelease(self, pane, event):
        pressed = self._pressed_button
        released = self.HitTestPaneButton(pane, event.x, event.y)
        self._pressed_button = None
        self._hovered_button = released
        self.Render(pane)
        if pressed is not None and pressed is released:
            self.OnPaneButton(pane, pressed.button.button_id)
            return "break"

    def OnPaneButton(self, pane, button):
        """Exécute l'action associée à un bouton de panneau AUI."""
        if button == AUI_BUTTON_CLOSE:
            callback = self._pane_button_callbacks.get(pane, {}).get(button)
            if callable(callback):
                callback()
            else:
                self.ClosePane(pane)
        elif button == AUI_BUTTON_MINIMIZE:
            pane.SetFlag(pane.optionMinimized, not pane.IsMinimized())
            callback = self._pane_button_callbacks.get(pane, {}).get(button)
            if callable(callback):
                callback()
            self.Update()
        elif button == AUI_BUTTON_MAXIMIZE_RESTORE:
            if pane.IsMaximized():
                self.RestorePane(pane)
            else:
                self.MaximizePane(pane)
        elif button == AUI_BUTTON_PIN and pane.IsFloatable():
            self.FloatPane(pane)
        self.Render()

    def MaximizePane(self, pane):
        """Maximise un panneau en masquant temporairement ses voisins."""
        if not pane.IsOk() or pane.IsFloating():
            return False
        if self._maximized_pane is pane:
            return self.RestorePane(pane)
        if self._maximized_pane is not None:
            self.RestorePane(self._maximized_pane)
        self._maximized_visibility = {
            item: item.IsShown() for item in self._panes
        }
        self._maximized_pane = pane
        for item in self._panes:
            item.Show(item is pane)
        pane.Maximize()
        self.Update()
        return True

    def RestorePane(self, pane):
        """Restaure la visibilité des panneaux après une maximisation."""
        if pane is not self._maximized_pane:
            pane.Restore()
            self.Update()
            return False
        visibility = self._maximized_visibility or {}
        pane.Restore()
        for item in self._panes:
            item.Show(visibility.get(item, item.IsShown()))
        self._maximized_pane = None
        self._maximized_visibility = None
        self.Update()
        return True

    def GetAGWFlags(self):
        """Retourne les drapeaux de configuration AUI actifs.

        Returns:
            int: Combinaison des options du gestionnaire.
        """
        return self._agwFlags

    def SetAGWFlags(self, flags):
        """Remplace les drapeaux de configuration AUI.

        Args:
            flags (int): Nouvelle combinaison d'options.
        """
        self._agwFlags = flags

    def GetManagedWindow(self):
        """Retourne le widget principal géré par ce gestionnaire.

        Returns:
            tk.Misc or None: Fenêtre ou frame associée.
        """
        return self._frame

    def GetFrame(self):
        """Retourne la fenêtre principale associée au gestionnaire.

        Cette méthode est conservée pour assurer la compatibilité avec l'API AUI.
        """
        return self._frame

    def SetFrame(self, frame):
        """Associe directement une fenêtre principale au gestionnaire.

        Contrairement à SetManagedWindow(), cette méthode ne crée pas la
        disposition et ne lie pas les événements Tkinter.

        Args:
            frame (tk.Misc): Fenêtre ou frame à mémoriser.
        """
        self._frame = frame

    def SetManagedWindow(self, managed_window):
        """Associe la fenêtre gérée et initialise le système de disposition.

        Les événements de redimensionnement et de destruction sont observés
        afin de recalculer la disposition et de libérer les ressources.

        Args:
            managed_window (tk.Misc): Widget racine des panneaux.

        Returns:
            bool: True lorsque l'association a été effectuée.

        Raises:
            ValueError: Si managed_window vaut None.
        """
        if managed_window is None:
            raise ValueError("managed_window ne peut pas être None")
        self.UnInit()
        self._frame = managed_window
        if isinstance(managed_window, tk.Misc):
            managed_window.bind("<Configure>", self.OnSize, add="+")
            managed_window.bind("<Destroy>", self._on_destroy_event, add="+")
        self._layout = TtkGridLayout(managed_window)
        self._pane_parent = self._layout.pane_parent
        return True

    @property
    def pane_parent(self):
        """Parent widget to use when creating panes managed by this AUI manager."""
        return self._pane_parent

    def _prepare_pane_parent(self, window):
        """Vérifie et prépare le parent Tkinter utilisé par un panneau.

        Tous les panneaux doivent partager le parent fourni par pane_parent.
        Si aucun panneau n'a encore été ajouté, le gestionnaire peut remplacer
        son conteneur défilant par un conteneur direct lorsque le widget fourni
        est enfant immédiat de la fenêtre gérée.

        Args:
            window (tk.Misc): Widget destiné à devenir un panneau.

        Raises:
            ValueError: Si le widget n'a pas le parent requis ou si le
                conteneur ne peut plus être remplacé après l'ajout de panneaux.
        """
        if not isinstance(window, tk.Misc) or self._frame is None:
            return
        if self._layout is None:
            self._layout = TtkGridLayout(self._frame)
            self._pane_parent = self._layout.pane_parent
        if self._layout.root is not None and window.master is self._frame:
            if self._layout._entries:
                raise ValueError(
                    "All docked panes must be children of manager.pane_parent"
                )
            self._layout.destroy()
            self._layout = TtkGridLayout(self._frame, scrollable=False)
            self._pane_parent = self._layout.pane_parent
        elif window.master is not self._layout.pane_parent:
            raise ValueError(
                "Pane widgets must be created with manager.pane_parent as parent"
            )

    def _on_destroy_event(self, event):
        """Désinitialise le gestionnaire lorsque sa fenêtre principale est détruite.

        Args:
            event: Événement Destroy émis par Tkinter.
        """
        if event.widget is self._frame:
            self.UnInit()

    def GetPaneByWidget(self, window):
        """Recherche les informations du panneau associé à un widget.

        Args:
            window (tk.Misc): Widget du panneau recherché.

        Returns:
            AuiPaneInfo: Informations du panneau, ou NonePaneInfo si absent.
        """
        return next(
            (pane for pane in self._panes if pane.window is window), NonePaneInfo
        )

    def GetPaneByName(self, name):
        """Recherche un panneau à partir de son nom logique.

        Args:
            name (str): Nom attribué au panneau.

        Returns:
            AuiPaneInfo: Panneau trouvé, ou NonePaneInfo si absent.
        """
        return next((pane for pane in self._panes if pane.name == name), NonePaneInfo)

    def GetPane(self, item):
        """Recherche un panneau par son nom ou par son widget.

        Args:
            item (str or tk.Misc): Nom du panneau ou widget associé.

        Returns:
            AuiPaneInfo: Informations du panneau, ou NonePaneInfo si absent.
        """
        return (
            self.GetPaneByName(item)
            if isinstance(item, str)
            else self.GetPaneByWidget(item)
        )

    def GetAllPanes(self):
        """Retourne la liste interne des panneaux gérés.

        Returns:
            list[AuiPaneInfo]: Panneaux enregistrés dans le gestionnaire.
        """
        log.info("AuiManager.GetAllPanes : retourne la liste interne des panneaux gérés.")
        log.debug("AuiManager.GetAllPanes : %s", self._panes)
        return self._panes
        # manager.GetAllPanes() doit contenir les viewers eux-mêmes
        # — par exemple taskviewer, effortviewer, categoryviewer —
        # ainsi que la barre d’état et la toolbar.
        # L’AUI peut alors les nommer, les placer et sauvegarder une perspective qui les inclut.

    def AddPane(self, window, arg1=None, arg2=None, target=None):
        """
        Ajoute un panneau AUI.

        Dépend du type de l'argument arg1.

        Args:
            window: Panneau à ajouter.
            arg1: Si c'est un int, il s'agit d'une direction, sinon
                  il s'agit d'une info de panneau.
            arg2: Si arg1 est une direction, arg2 est le nom du panneau.
            target: Position du panneau.

        Returns:
            L'objet ``AuiPaneInfo`` créé.
        """
        if target is not None:
            return self.AddPane4(window, arg1, target)
        if isinstance(arg1, int):
            return self.AddPane2(window, arg1, arg2 or "")

        return self.AddPane1(window, arg1)

    def AddPane1(self, window, pane_info=None, update=True):
        """
        Ajoute un panneau AUI ayant déjà une direction, une position, etc.

        Args:
            window: Panneau à ajouter
            pane_info: Informations sur le panneau
            update: Indique si la disposition doit être actualisée.

        Returns:
            L'objet ``AuiPaneInfo`` créé.

        """
        self._prepare_pane_parent(window)

        # Création du panneau
        pane = pane_info or AuiPaneInfo()
        pane.window = pane.window or window
        # ToolbarPane() doit être reconnu même si une ancienne version de
        # AuiPaneInfo n'active pas encore optionToolbar.
        is_toolbar_widget = (
            callable(getattr(pane.window, "SetAGWWindowStyleFlag", None))
            and hasattr(pane.window, "_items")
            and hasattr(pane.window, "_canvas")
        )
        if is_toolbar_widget and not pane.IsToolbar():
            pane.SetFlag(AuiPaneInfo.optionToolbar, True)
        if pane.IsToolbar():
            try:
                pane.window._auiManager = self
                pane.window._auiPane = pane
            except (AttributeError, tk.TclError):
                pass

        # Génération du nom du panneau si nécessaire
        if not pane.name:
            base = pane.caption.strip() or "pane"
            name = base
            index = 0
            while any(item.name == name for item in self._panes):
                index += 1
                name = f"{base}_{index}"
            pane.name = name

        # Un nom AUI doit identifier un seul panneau.
        if any(existing.name == pane.name for existing in self._panes):
            raise ValueError(
                f"AuiManager.AddPane1 : "
                f"Un panneau nommé {pane.name!r} existe déjà."
            )

        # Ajout du panneau à la liste des panneaux
        self._panes.append(pane)

        try:
            if update:
                self.Update()
        except Exception:
            if pane.frame is None and not any(
                entry["pane"] is pane for entry in self._layout._entries
            ):
                self._panes.remove(pane)
            raise
        return pane

    def AddPane2(self, window, direction=AUI_DOCK_LEFT, caption=""):
        """
        Ajoute un panneau AUI avec une direction et un nom.

        Args:
            window: Panneau à ajouter.
            direction: Direction du panneau
            caption: Nom du panneau à afficher

        Returns:
            L'objet ``AuiPaneInfo`` créé.
        """
        pane = (
            AuiPaneInfo()
            .Window(window)
            .Caption(caption)
            .Direction(direction)
            .DefaultPane()
        )
        return self.AddPane1(window, pane)

    def AddPane3(self, window, direction=AUI_DOCK_LEFT, pos=(0, 0)):
        """
        Ajoute un panneau AUI flottant avec une direction et une position.

        Args:
            window: Panneau à ajouter.
            direction: Direction du panneau.
            pos: Position du panneau.

        Returns:
            L'objet ``AuiPaneInfo`` créé.
        """
        pane = self.AddPane2(window, direction)
        pane.floating_pos = pos
        return pane

    def AddPane4(self, window, pane_info, target):
        """
        Ajoute un panneau AUI avec une direction, une position, une taille,
        une note, une note


        Args:
            window: Panneau à ajouter.
            pane_info: Informations sur le panneau.
            target: Endroit de placement du panneau.

        Returns:
            L'objet ``AuiPaneInfo`` créé.
        """
        if not isinstance(target, AuiPaneInfo) or target not in self._panes:
            raise ValueError("target doit être un panneau géré par cet AuiManager")
        if not target.IsOk():
            raise ValueError("target ne représente pas un panneau valide")

        pane_info = pane_info or AuiPaneInfo()
        self._prepare_pane_parent(window)
        if pane_info.name and any(
            pane.name == pane_info.name for pane in self._panes
        ):
            raise ValueError(
                f"Un panneau nommé {pane_info.name!r} existe déjà."
            )
        if not pane_info.IsNotebookDockable():
            return self.AddPane1(window, pane_info)
        if not target.IsNotebookDockable() and not target.IsNotebookControl():
            return self.AddPane1(window, pane_info)

        if not target.HasNotebook():
            self.CreateNotebookBase(self._panes, target)

        pane_info.NotebookPage(
            target.notebook_id,
            tab_position=pane_info.dock_pos or 1000,
        )
        pane = self.AddPane1(window, pane_info, update=False)
        self.Update()
        return pane

    def InsertPane(self, window, pane_info, direction=AUI_DOCK_LEFT):
        """
        Incorpore le panneau dans la liste des panneaux.

        Args:
            window: Panneau à entrer.
            pane_info: Informations sur le panneau.
            direction: Position du panneau.

        Returns:
            L'objet ``AuiPaneInfo`` créé.
        """
        self._prepare_pane_parent(window)
        pane = pane_info or AuiPaneInfo()
        pane.window = window
        self._panes.insert(0, pane)
        self.Update()
        return pane

    def DetachPane(self, window):
        """Retire un panneau du gestionnaire sans détruire son widget.

        Le widget est d'abord désamarré, puis les informations du panneau sont
        retirées de la liste et la disposition restante est recalculée.

        Args:
            window (tk.Misc): Widget du panneau à détacher.
        """
        pane = self.GetPane(window)
        if pane.IsOk():
            if pane is self._maximized_pane:
                self.RestorePane(pane)
            self._release_floating_frame(pane)
            self._undock_pane(pane)
            self._panes.remove(pane)
            if pane.IsToolbar() and pane.window is not None:
                try:
                    pane.window._auiManager = None
                    pane.window._auiPane = None
                except (AttributeError, tk.TclError):
                    pass
            pane.window = None
            self.Update()

    def ClosePane(self, pane):
        """Ferme et retire un panneau, en appliquant sa politique de destruction.

        La fenêtre flottante est détruite si elle existe. Le widget contenu
        n'est détruit que si IsDestroyOnClose() l'indique.

        Args:
            pane (AuiPaneInfo): Panneau à fermer.
        """
        if pane is self._maximized_pane:
            self.RestorePane(pane)
        self._release_floating_frame(pane, preserve=not pane.IsDestroyOnClose())
        self._undock_pane(pane)
        # if pane.frame is not None:
        #     pane.frame.destroy()
        #     pane.frame = None
        window = pane.window
        if window is not None and pane.IsDestroyOnClose() and window.winfo_exists():
            window.destroy()
        if pane in self._panes:
            self._panes.remove(pane)
        self.Update()

    def ShowPane(self, window, show=True):
        """Affiche ou masque un panneau puis actualise la disposition.

        Args:
            window (tk.Misc): Widget du panneau concerné.
            show (bool): True pour afficher le panneau, False pour le masquer.
        """
        pane = self.GetPane(window)
        if pane.IsOk():
            if self._maximized_pane is pane and not show:
                self.RestorePane(pane)
                pane.Hide()
            elif self._maximized_pane is not None and pane is not self._maximized_pane:
                self._maximized_visibility[pane] = bool(show)
                pane.Hide()
            else:
                pane.Show(show)
            self.Update()

    def ActivatePane(self, pane):
        """Mémorise le panneau actuellement actif.

        Args:
            pane (AuiPaneInfo): Panneau à considérer comme actif.
        """
        previous = self._active_pane
        if previous is not None and previous is not pane:
            previous.SetFlag(AuiPaneInfo.optionActive, False)
        self._active_pane = pane
        if pane is not None:
            pane.SetFlag(AuiPaneInfo.optionActive, True)
        self.Render()

    def CreateNotebook(self, parent=None):
        """Crée un notebook AUI Tkinter et l'enregistre auprès du gestionnaire.

        Args:
            parent (tk.Misc, optional): Parent du notebook. La fenêtre gérée
                    est remplacée par le parent des panneaux si disponible.

        Returns:
            AuiNotebook: Notebook nouvellement créé.
        """
        notebook = AuiNotebook(parent or self._pane_parent or self._frame)
        notebook_id = max(self._notebooks, default=-1) + 1
        self._notebooks[notebook_id] = notebook
        return notebook

    def GetNotebooks(self):
        """Retourne les notebooks créés par ce gestionnaire.

            Returns:
                dict[int, AuiNotebook]: Notebooks indexés par leur identifiant.
        """
        return self._notebooks

    def SetMasterManager(self, manager):
        """Définit le gestionnaire AUI parent de celui-ci.

            Args:
                manager (AuiManager): Gestionnaire maître.
        """
        self._masterManager = manager

    def SetAutoNotebookTabArt(self, art):
        """Définit le fournisseur d'apparence des onglets automatiques.

            Args:
                art: Fournisseur d'apparence des onglets.
        """
        self._autoNBTabArt = art

    def GetAutoNotebookTabArt(self):
        """Retourne le fournisseur d'apparence des onglets automatiques.

            Returns:
                object or None: Fournisseur précédemment défini.
        """
        return getattr(self, "_autoNBTabArt", None)

    def SetAutoNotebookStyle(self, style):
        """Définit le style appliqué aux notebooks automatiques.

            Args:
                style (int): Combinaison des options de style.
        """
        self._autoNBStyle = style

    def GetAutoNotebookStyle(self):
        """Retourne le style des notebooks automatiques.

            Returns:
                int: Style configuré, ou AUI_NB_DEFAULT_STYLE par défaut.
        """
        return getattr(self, "_autoNBStyle", AUI_NB_DEFAULT_STYLE)

    def CreateNotebookBase(self, panes, pane_info):
        """Transforme un panneau en première page d'un notebook automatique."""
        notebook_ids = set(self._notebooks)
        notebook_ids.update(
            pane.notebook_id
            for pane in panes
            if pane.IsNotebookControl()
        )
        notebook_id = max(notebook_ids, default=-1) + 1
        while any(
            pane.name == f"__notebook_{notebook_id}"
            for pane in panes
        ):
            notebook_id += 1

        base_info = (
            AuiPaneInfo()
            .SetDockPos(
                pane_info.dock_direction,
                pane_info.dock_layer,
                pane_info.dock_row,
                pane_info.dock_pos,
            )
            .NotebookControl(notebook_id)
            .CloseButton(False)
            .SetNameFromNotebookId()
            .NotebookDockable(False)
            .Floatable(pane_info.IsFloatable())
        )
        base_info.best_size = pane_info.best_size
        panes.append(base_info)
        pane_info.NotebookPage(notebook_id)
        return base_info

    def UpdateNotebook(self, notebook=None):
        """Synchronise les notebooks automatiques avec les panneaux gérés."""
        if self._layout is not None:
            self._layout._notebook_page_hosts = self._notebook_page_hosts

        page_panes = {}
        control_panes = {}
        for pane in self._panes:
            if pane.IsNotebookPage():
                page_panes.setdefault(pane.notebook_id, []).append(pane)
            elif pane.IsNotebookControl():
                control_panes[pane.notebook_id] = pane

        for notebook_id, pages in list(page_panes.items()):
            if notebook_id not in control_panes:
                base = (
                    AuiPaneInfo()
                    .SetDockPos(
                        AUI_DOCK_LEFT,
                        pages[0].dock_layer,
                        pages[0].dock_row,
                        pages[0].dock_pos,
                    )
                    .NotebookControl(notebook_id)
                    .CloseButton(False)
                    .SetNameFromNotebookId()
                    .NotebookDockable(False)
                    .Floatable(pages[0].IsFloatable())
                )
                if any(
                    pane.name == base.name for pane in self._panes
                ):
                    raise ValueError(
                        f"Le nom de notebook {base.name!r} est déjà utilisé."
                    )
                self._panes.append(base)
                control_panes[notebook_id] = base

        for notebook_id, control in control_panes.items():
            active_notebook = self._notebooks.get(notebook_id)
            if active_notebook is None or not active_notebook.winfo_exists():
                active_notebook = AuiNotebook(
                    self._pane_parent or self._frame
                )
                self._notebooks[notebook_id] = active_notebook
                active_notebook._notebook.bind(
                    "<<NotebookTabChanged>>",
                    lambda _event, nid=notebook_id:
                        self._sync_notebook_selection(nid),
                    add="+",
                )
            control.window = active_notebook

        for notebook_id in set(self._notebooks) | set(control_panes):
            active_notebook = self._notebooks.get(notebook_id)
            control = control_panes.get(notebook_id)
            pages = sorted(
                page_panes.get(notebook_id, ()),
                key=lambda pane: pane.dock_pos,
            )

            if active_notebook is None:
                continue

            expected_windows = {pane.window for pane in pages}
            current_selection = active_notebook.GetCurrentPage()
            selected_window = next(
                (
                    window
                    for window, (page_id, host) in self._notebook_page_hosts.items()
                    if page_id == notebook_id and host is current_selection
                ),
                None,
            )
            for page_index in reversed(range(active_notebook.GetPageCount())):
                host = active_notebook.GetPage(page_index)
                pane_window = next(
                    (
                        window
                        for window, (page_id, page_host)
                        in self._notebook_page_hosts.items()
                        if page_id == notebook_id and page_host is host
                    ),
                    None,
                )
                if pane_window not in expected_windows:
                    active_notebook.RemovePage(page_index)
                    if pane_window is not None:
                        self._notebook_page_hosts.pop(pane_window, None)
                        try:
                            pane_window.grid_forget()
                        except tk.TclError:
                            pass
                    host.destroy()

            ordered_existing = [
                pane.window
                for index in range(active_notebook.GetPageCount())
                for host in (active_notebook.GetPage(index),)
                for pane in pages
                if self._notebook_page_hosts.get(pane.window)
                == (notebook_id, host)
            ]
            if ordered_existing != [
                pane.window for pane in pages if pane.window in ordered_existing
            ]:
                for page_index in reversed(
                        range(active_notebook.GetPageCount())
                ):
                    active_notebook.RemovePage(page_index)

            for page_order, page in enumerate(pages):
                host_info = self._notebook_page_hosts.get(page.window)
                if host_info is None or host_info[0] != notebook_id:
                    host = tk.Frame(active_notebook._notebook)
                    host.rowconfigure(0, weight=1)
                    host.columnconfigure(0, weight=1)
                    self._notebook_page_hosts[page.window] = (
                        notebook_id,
                        host,
                    )
                    host_info = (notebook_id, host)
                host = host_info[1]
                page_index = active_notebook.GetPageIndex(host)
                title = page.caption or page.name
                if page_index < 0:
                    active_notebook.InsertPage(
                        page_order,
                        host,
                        title,
                        False,
                        page.icon,
                        tooltip=getattr(page, "tooltip", ""),
                    )
                    page_index = active_notebook.GetPageIndex(host)
                    page.window.grid(
                        in_=host,
                        row=0,
                        column=0,
                        sticky="nsew",
                    )
                else:
                    active_notebook.SetPageText(page_index, title)
                    active_notebook.SetPageBitmap(page_index, page.icon)
                    active_notebook.SetPageTooltip(
                        page_index,
                        getattr(page, "tooltip", ""),
                    )

                active_notebook.HidePage(page_index, not page.IsShown())

            if active_notebook.GetPageCount() == 1:
                page = pages[0]
                if control is not None:
                    page.SetDockPos(
                        control.dock_direction,
                        control.dock_layer,
                        control.dock_row,
                        control.dock_pos,
                    )
                    if control.IsFloating():
                        page.Float()
                    if self._layout is not None:
                        self._layout.remove(active_notebook, rebuild=False)
                    if control in self._panes:
                        self._panes.remove(control)

                host_info = self._notebook_page_hosts.pop(page.window, None)
                if host_info is not None:
                    page_index = active_notebook.GetPageIndex(host_info[1])
                    if page_index >= 0:
                        active_notebook.RemovePage(page_index)
                    page.window.grid_forget()
                    host_info[1].destroy()
                page.notebook_id = -1
                active_notebook.destroy()
                self._notebooks.pop(notebook_id, None)
                continue

            if active_notebook.GetPageCount() == 0:
                if control is not None:
                    if self._layout is not None:
                        self._layout.remove(active_notebook, rebuild=False)
                    if control in self._panes:
                        self._panes.remove(control)
                active_notebook.destroy()
                self._notebooks.pop(notebook_id, None)
                continue

            visible_pages = [page for page in pages if page.IsShown()]
            if control is not None:
                control.Show(bool(visible_pages))
            if visible_pages:
                selected_page = next(
                    (
                        page for page in visible_pages
                        if page.window is selected_window
                    ),
                    next(
                        (
                            page for page in visible_pages
                            if page.HasFlag(AuiPaneInfo.optionActive)
                        ),
                        visible_pages[0],
                    ),
                )
                host = self._notebook_page_hosts[selected_page.window][1]
                active_notebook.SetSelectionToWindow(host)
                for page in pages:
                    page.SetFlag(
                        AuiPaneInfo.optionActive,
                        page is selected_page,
                    )
            else:
                active_notebook.ClearSelection()
                for page in pages:
                    page.SetFlag(AuiPaneInfo.optionActive, False)

        for notebook_id in list(self._notebooks):
            if notebook_id in control_panes or notebook_id in page_panes:
                continue
            active_notebook = self._notebooks.pop(notebook_id)
            if active_notebook.winfo_exists():
                active_notebook.destroy()

    def _sync_notebook_selection(self, notebook_id):
        """Synchronise les flags actifs après un changement d'onglet utilisateur."""
        notebook = self._notebooks.get(notebook_id)
        if notebook is None:
            return
        selected_host = notebook.GetCurrentPage()
        selected_window = next(
            (
                window
                for window, (page_id, host) in self._notebook_page_hosts.items()
                if page_id == notebook_id and host is selected_host
            ),
            None,
        )
        for pane in self._panes:
            if pane.IsNotebookPage() and pane.notebook_id == notebook_id:
                pane.SetFlag(
                    AuiPaneInfo.optionActive,
                    pane.window is selected_window,
                )

    # def SavePaneInfo(self, pane):
    #     return json.dumps(
    #         {
    #             "name": pane.name,
    #             "caption": pane.caption,
    #             "state": pane.state,
    #             "dir": pane.dock_direction,
    #             "layer": pane.dock_layer,
    #             "row": pane.dock_row,
    #             "pos": pane.dock_pos,
    #             "prop": pane.dock_proportion,
    #             "best": list(pane.best_size),
    #             "min": list(pane.min_size),
    #             "max": list(pane.max_size),
    #             "floatpos": list(pane.floating_pos),
    #             "floatsize": list(pane.floating_size),
    #             "notebookid": pane.notebook_id,
    #             "transparent": pane.transparent,
    #         }
    #     )
    def SavePaneInfo(self, pane):
        """
        Sérialise les informations d'un panneau au format texte historique de wxAUI.

        Le format produit est compatible avec SavePaneInfo() de wxPython
        et peut être utilisé dans une perspective commençant par ``layout2|``.

        Args:
            pane (AuiPaneInfo): Instance de AuiPaneInfo à sérialiser. Panneau dont les propriétés doivent être sauvegardées.

        Returns:
            str: Propriétés du panneau séparées par des points-virgules.
        """
        # # Prépare les propriétés dans l'ordre du format wxAUI.
        # values = [
        #     ("name", pane.name),
        #     ("caption", pane.caption),
        #     ("state", pane.state),
        #     ("dir", pane.dock_direction),
        #     ("layer", pane.dock_layer),
        #     ("row", pane.dock_row),
        #     ("pos", pane.dock_pos),
        #     ("prop", pane.dock_proportion),
        #     ("bestw", pane.best_size[0]),
        #     ("besth", pane.best_size[1]),
        #     ("minw", pane.min_size[0]),
        #     ("minh", pane.min_size[1]),
        #     ("maxw", pane.max_size[0]),
        #     ("maxh", pane.max_size[1]),
        #     ("floatx", pane.floating_pos[0]),
        #     ("floaty", pane.floating_pos[1]),
        #     ("floatw", pane.floating_size[0]),
        #     ("floath", pane.floating_size[1]),
        # ]
        #
        # # Convertit chaque propriété en une paire clé=valeur.
        # parts = []
        #
        # # Parcourt toutes les propriétés à sérialiser.
        # for key, value in values:
        #     # Convertit la valeur en texte.
        #     value = str(value)
        #
        #     # Protège les antislashs déjà présents dans les valeurs.
        #     value = value.replace("\\", "\\\\")
        #
        #     # Protège les séparateurs de panneaux présents dans les valeurs.
        #     value = value.replace("|", "\\|")
        #
        #     # Protège les séparateurs de propriétés présents dans les valeurs.
        #     value = value.replace(";", "\\;")
        #
        #     # Ajoute la propriété au résultat.
        #     parts.append(f"{key}={value}")
        #
        # # Assemble les propriétés en utilisant le séparateur wxAUI.
        # return ";".join(parts)
        # Échappe les caractères réservés dans les valeurs textuelles.
        result = "name=" + _EscapeDelimiters(pane.name) + ";"

        # Enregistre le titre du panneau en échappant les délimiteurs.
        result += "caption=" + _EscapeDelimiters(pane.caption) + ";"

        # Enregistre la cible de minimisation uniquement si elle existe.
        if pane.minimize_target:
            result += "minitarget=" + _EscapeDelimiters(pane.minimize_target) + ";"

        # Enregistre le mode de minimisation.
        result += "minimode=%u;" % pane.minimize_mode

        # Enregistre l'état et les paramètres d'ancrage.
        result += "state=%u;" % pane.state
        result += "dir=%d;" % pane.dock_direction
        result += "layer=%d;" % pane.dock_layer
        result += "row=%d;" % pane.dock_row
        result += "pos=%d;" % pane.dock_pos
        result += "prop=%d;" % pane.dock_proportion

        # Enregistre la taille préférée.
        result += "bestw=%d;" % pane.best_size[0]
        result += "besth=%d;" % pane.best_size[1]

        # Enregistre la taille minimale.
        result += "minw=%d;" % pane.min_size[0]
        result += "minh=%d;" % pane.min_size[1]

        # Enregistre la taille maximale.
        result += "maxw=%d;" % pane.max_size[0]
        result += "maxh=%d;" % pane.max_size[1]

        # Enregistre la position de la fenêtre flottante.
        result += "floatx=%d;" % pane.floating_pos[0]
        result += "floaty=%d;" % pane.floating_pos[1]

        # Enregistre la taille de la fenêtre flottante.
        result += "floatw=%d;" % pane.floating_size[0]
        result += "floath=%d;" % pane.floating_size[1]

        # Enregistre l'identifiant du notebook associé.
        result += "notebookid=%d;" % pane.notebook_id

        # Enregistre la transparence en dernier, comme dans wxPython.
        result += "transparent=%d" % pane.transparent

        # Retourne la chaîne au format historique.
        return result

    # def LoadPaneInfo(self, pane_part, pane):
    #     try:
    #         data = json.loads(pane_part)
    #     except (TypeError, ValueError):
    #         return pane
    #     pane.name = data.get("name", pane.name)
    #     pane.caption = data.get("caption", pane.caption)
    #     pane.state = data.get("state", pane.state)
    #     pane.dock_direction = data.get("dir", pane.dock_direction)
    #     pane.dock_layer = data.get("layer", pane.dock_layer)
    #     pane.dock_row = data.get("row", pane.dock_row)
    #     pane.dock_pos = data.get("pos", pane.dock_pos)
    #     pane.dock_proportion = data.get("prop", pane.dock_proportion)
    #     pane.best_size = tuple(data.get("best", pane.best_size))
    #     pane.min_size = tuple(data.get("min", pane.min_size))
    #     pane.max_size = tuple(data.get("max", pane.max_size))
    #     pane.floating_pos = tuple(data.get("floatpos", pane.floating_pos))
    #     pane.floating_size = tuple(data.get("floatsize", pane.floating_size))
    #     pane.notebook_id = data.get("notebookid", pane.notebook_id)
    #     pane.transparent = data.get("transparent", pane.transparent)
    #     return pane
    def LoadPaneInfo(self, pane_part, pane):
        """
        Restaure les propriétés d'un panneau depuis wxAUI ou depuis l'ancien JSON.

        Args:
            pane_part (str): Texte sérialisé ou ancien dictionnaire JSON.
            pane (AuiPaneInfo): Panneau existant à modifier.

        Returns:
            AuiPaneInfo: Panneau modifié, ou inchangé si les données sont invalides.
        """
        # Importe JSON pour assurer la lecture des anciennes sauvegardes.
        import json

        # Essaie d'abord de reconnaître l'ancien format JSON.
        try:
            data = json.loads(pane_part)
        # Le format texte wxAUI n'est pas du JSON.
        except (TypeError, ValueError):
            data = None

        # Traite les anciennes sauvegardes JSON.
        if isinstance(data, dict):
            # Restaure le nom sans remplacer la fenêtre Tkinter.
            pane.name = data.get("name", pane.name)

            # Restaure la légende enregistrée.
            pane.caption = data.get("caption", pane.caption)

            # Restaure l'état et les propriétés de positionnement.
            pane.state = data.get("state", pane.state)
            pane.dock_direction = data.get("dir", pane.dock_direction)
            pane.dock_layer = data.get("layer", pane.dock_layer)
            pane.dock_row = data.get("row", pane.dock_row)
            pane.dock_pos = data.get("pos", pane.dock_pos)
            pane.dock_proportion = data.get("prop", pane.dock_proportion)

            # Restaure les tailles en conservant leur représentation sous forme de tuples.
            pane.best_size = tuple(data.get("best", pane.best_size))
            pane.min_size = tuple(data.get("min", pane.min_size))
            pane.max_size = tuple(data.get("max", pane.max_size))
            pane.floating_pos = tuple(data.get("floatpos", pane.floating_pos))
            pane.floating_size = tuple(data.get("floatsize", pane.floating_size))

            # Restaure les propriétés propres à l'ancienne implémentation Tkinter.
            pane.notebook_id = data.get("notebookid", pane.notebook_id)
            pane.transparent = data.get("transparent", pane.transparent)

            pane.ResetButtons()
            # Retourne le panneau après restauration de l'ancien format.
            return pane

        # Vérifie que les données reçues sont une chaîne de caractères.
        if not isinstance(pane_part, str):
            return pane

        # Prépare un dictionnaire contenant les propriétés décodées.
        properties = {}

        # Sépare les propriétés en ignorant les points-virgules échappés.
        parts = []
        current = []
        escaped = False

        # Parcourt les caractères pour ne pas couper les valeurs contenant des séparateurs.
        for char in pane_part:
            # Ajoute le caractère courant sans le traiter comme séparateur s'il est échappé.
            if escaped:
                current.append(char)
                escaped = False
            # Mémorise la présence d'un antislash d'échappement.
            elif char == "\\":
                escaped = True
                current.append(char)
            # Termine une propriété sur un point-virgule non échappé.
            elif char == ";":
                parts.append("".join(current))
                current = []
            # Accumule les autres caractères.
            else:
                current.append(char)

        # Ajoute la dernière propriété après la boucle.
        if current:
            parts.append("".join(current))

        # Décode chaque propriété clé=valeur.
        for part in parts:
            # Ignore les éléments vides ou qui ne contiennent pas de signe égal.
            if "=" not in part:
                continue

            # Sépare la clé et la valeur au premier signe égal.
            key, value = part.split("=", 1)

            # Retire les espaces superflus autour de la clé.
            key = key.strip()

            # Décode les caractères échappés dans la valeur.
            value = value.replace("\\;", ";").replace("\\|", "|")
            value = value.replace("\\\\", "\\")

            # Enregistre la propriété décodée.
            properties[key] = value

        # Définit les propriétés numériques à restaurer.
        integer_fields = {
            "state": "state",
            "dir": "dock_direction",
            "layer": "dock_layer",
            "row": "dock_row",
            "pos": "dock_pos",
            "prop": "dock_proportion",
            "notebookid": "notebook_id",
        }

        # Restaure les propriétés numériques lorsqu'elles sont valides.
        for key, attribute in integer_fields.items():
            # Ignore les propriétés absentes.
            if key not in properties:
                continue

            # Convertit la valeur en entier sans interrompre le chargement en cas d'erreur.
            try:
                setattr(pane, attribute, int(properties[key]))
            except (TypeError, ValueError):
                pass

        pane.ResetButtons()
        # Restaure le nom et la légende du panneau.
        pane.name = properties.get("name", pane.name)
        pane.caption = properties.get("caption", pane.caption)

        # Définit les paires de propriétés correspondant aux tailles.
        size_fields = {
            "best": ("bestw", "besth"),
            "min": ("minw", "minh"),
            "max": ("maxw", "maxh"),
            "floatpos": ("floatx", "floaty"),
            "floatsize": ("floatw", "floath"),
        }

        # Parcourt les différentes paires de dimensions.
        for attribute, (key_x, key_y) in size_fields.items():
            # Ignore les paires dont aucune valeur n'est enregistrée.
            if key_x not in properties and key_y not in properties:
                continue

            # Récupère la valeur actuelle pour préserver les dimensions absentes.
            current_value = getattr(pane, {
                "best": "best_size",
                "min": "min_size",
                "max": "max_size",
                "floatpos": "floating_pos",
                "floatsize": "floating_size",
            }[attribute])

            # Convertit chaque dimension indépendamment.
            try:
                x = int(properties.get(key_x, current_value[0]))
                y = int(properties.get(key_y, current_value[1]))
            except (TypeError, ValueError, IndexError):
                continue

            # Affecte le tuple de dimensions à l'attribut correspondant.
            if attribute == "best":
                pane.best_size = (x, y)
            elif attribute == "min":
                pane.min_size = (x, y)
            elif attribute == "max":
                pane.max_size = (x, y)
            elif attribute == "floatpos":
                pane.floating_pos = (x, y)
            elif attribute == "floatsize":
                pane.floating_size = (x, y)

        # Retourne le panneau existant sans toucher à sa fenêtre ni à son icône.
        return pane

    # def SavePerspective(self):
    #     return json.dumps(
    #         {"panes": [json.loads(self.SavePaneInfo(pane)) for pane in self._panes]}
    #     )
    def SavePerspective(self):
        """
        Sérialise et Sauvegarde la disposition au format historique wxAUI layout2.

        Returns:
            str: Disposition sérialisée, compatible avec le format texte wxAUI.
                 Perspective commençant par ``layout2|``.
        """
        # Initialise le résultat avec la version de format historique.
        result = "layout2|"

        # Sérialise et ajoute les panneaux existants dans leur ordre actuel.
        for pane in self._panes:
            # Ajoute les propriétés du panneau et le séparateur historique.
            result += self.SavePaneInfo(pane) + "|"

        # Ajoute les tailles des docks lorsqu'elles ont été enregistrées.
        for dock in self._docks:
            # Sérialise la direction, la couche, la rangée et la taille du dock.
            result += "dock_size(%d,%d,%d)=%d|" % (
                dock.dock_direction,
                dock.dock_layer,
                dock.dock_row,
                dock.size,
            )

        # Retourne la disposition de la perspective complète.
        return result

    # def LoadPerspective(self, layout):
    #     """
    #     Charge une disposition AUI à partir d'une sérialisation JSON
    #     créée avec la méthode SavePerspective.
    #
    #     Si update est True, la fenêtre est automatiquement mise à jour.
    #
    #     Args:
    #         layout: Une chaîne de caractères qui contient la sérialisation JSON.
    #         update: Pour mettre à jour immédiatement la fenêtre ou pas.
    #         restorecaption: Si False, les captions des pages seront restaurées,
    #                         sinon utiliser les dispositions définies dans le code.
    #         restoreminimize: Si False, restaure les paramètres enregistrés,
    #                          sinon utilise minimize_toolbar et
    #                          minimize_mode définis dans le code.
    #
    #     Returns:
    #         bool: True si la disposition a été chargée avec succès, False sinon.
    #     """
    #     # try:
    #     #     data = json.loads(layout)
    #     # except (TypeError, ValueError):
    #     #     return False
    #     # for item in data.get("panes", []):
    #     #     pane = AuiPaneInfo()
    #     #     self.LoadPaneInfo(json.dumps(item), pane)
    #     #     self._panes.append(pane)
    #     # self.Update()
    #     # return True
    #     try:
    #         data = json.loads(layout)
    #     except (TypeError, ValueError):
    #         return False
    #
    #     if not isinstance(data, dict):
    #         return False
    #
    #     saved_panes = data.get("panes", [])
    #     if not isinstance(saved_panes, list):
    #         return False
    #
    #     panes_by_name = {
    #         pane.name: pane
    #         for pane in self._panes
    #         if getattr(pane, "name", None)
    #     }
    #
    #     for item in saved_panes:
    #         if not isinstance(item, dict):
    #             continue
    #
    #         name = item.get("name")
    #         pane = panes_by_name.get(name)
    #
    #         if pane is None:
    #             continue
    #
    #         self.LoadPaneInfo(json.dumps(item), pane)
    #
    #     self.Update()
    #     return True

    # def LoadPerspective(
    #         self,
    #         layout,
    #         update=True,
    #         restorecaption=False,
    #         restoreminimize=False,
    # ):
    #     """
    #     Restaure une disposition des panneaux à partir d'une sérialisation JSON.
    #
    #     La disposition doit avoir été créée par SavePerspective(). Les panneaux
    #     sont recherchés parmi ceux déjà enregistrés dans le gestionnaire.
    #     Les panneaux inconnus sont ignorés afin de ne pas créer de fenêtres
    #     ou de composants inexistants.
    #
    #     Les icônes définies dans le code sont préservées. Les paramètres
    #     restorecaption et restoreminimize permettent de conserver les valeurs
    #     définies par le programme plutôt que celles enregistrées dans la
    #     disposition.
    #
    #     Args:
    #         layout (str): Chaîne JSON représentant la disposition à restaurer.
    #         update (bool): Met à jour l'affichage si True.
    #         restorecaption (bool): Conserve les légendes définies dans le code.
    #         restoreminimize (bool): Conserve les paramètres de minimisation
    #             définis dans le code.
    #
    #     Returns:
    #         bool: True si la disposition a été traitée, False si elle est invalide.
    #     """
    #     # Importe le module JSON si cet import n'existe pas déjà au niveau du fichier.
    #     import json
    #
    #     # Essaie de décoder la disposition enregistrée au format JSON.
    #     try:
    #         data = json.loads(layout)
    #     # Refuse les chaînes JSON invalides ou les types non acceptés par json.loads().
    #     except (TypeError, ValueError):
    #         return False
    #
    #     # Vérifie que la racine JSON est un dictionnaire.
    #     if not isinstance(data, dict):
    #         return False
    #
    #     # Récupère la liste des panneaux enregistrés dans la disposition.
    #     saved_panes = data.get("panes", [])
    #
    #     # Vérifie que la liste des panneaux possède le type attendu.
    #     if not isinstance(saved_panes, list):
    #         return False
    #
    #     # Indexe les panneaux déjà connus du gestionnaire à partir de leur nom.
    #     panes_by_name = {
    #         pane.name: pane
    #         for pane in self._panes
    #         if getattr(pane, "name", None)
    #     }
    #
    #     # Prépare un dictionnaire pour conserver les légendes définies dans le code.
    #     saved_captions = {}
    #
    #     # Prépare un dictionnaire pour conserver les icônes définies dans le code.
    #     saved_icons = {}
    #
    #     # Prépare un dictionnaire pour conserver les paramètres de minimisation.
    #     saved_minimize = {}
    #
    #     # Parcourt les panneaux existants avant de restaurer la disposition.
    #     for name, pane in panes_by_name.items():
    #         # Conserve la légende actuelle lorsque l'attribut existe.
    #         if hasattr(pane, "caption"):
    #             saved_captions[name] = pane.caption
    #
    #         # Conserve l'icône actuelle lorsqu'elle est définie.
    #         if hasattr(pane, "icon"):
    #             saved_icons[name] = pane.icon
    #
    #         # Conserve les paramètres de minimisation lorsqu'ils existent.
    #         if hasattr(pane, "minimize_target") and hasattr(pane, "minimize_mode"):
    #             saved_minimize[name] = (
    #                 pane.minimize_target,
    #                 pane.minimize_mode,
    #             )
    #
    #     # Parcourt les panneaux présents dans la disposition enregistrée.
    #     for item in saved_panes:
    #         # Ignore les entrées qui ne sont pas des dictionnaires.
    #         if not isinstance(item, dict):
    #             continue
    #
    #         # Récupère le nom du panneau à restaurer.
    #         name = item.get("name")
    #
    #         # Recherche le panneau correspondant parmi les panneaux existants.
    #         pane = panes_by_name.get(name)
    #
    #         # Ignore les panneaux qui n'existent pas dans l'interface actuelle.
    #         if pane is None:
    #             continue
    #
    #         # Restaure les propriétés enregistrées dans la disposition.
    #         self.LoadPaneInfo(json.dumps(item), pane)
    #
    #         # Réapplique la légende définie dans le code si demandé.
    #         if restorecaption and name in saved_captions:
    #             pane.Caption(saved_captions[name])
    #
    #         # Réapplique l'icône définie dans le code si elle existait.
    #         if name in saved_icons:
    #             pane.icon = saved_icons[name]
    #
    #         # Réapplique les paramètres de minimisation si demandé.
    #         if restoreminimize and name in saved_minimize:
    #             pane.minimize_target, pane.minimize_mode = saved_minimize[name]
    #
    #     # Met à jour l'interface uniquement si le paramètre le demande.
    #     if update:
    #         self.Update()
    #
    #     # Signale que la disposition a été traitée.
    #     return True

    def LoadPerspective(
            self,
            layout,
            update=True,
            restorecaption=False,
            restoreminimize=False,
    ):
        """
        Restaure une disposition depuis un fichier wxAUI ou un ancien fichier JSON.

        Args:
            layout (str): Disposition enregistrée.
            update (bool): Met à jour l'interface si True.
            restorecaption (bool): Conserve les légendes définies dans le code.
            restoreminimize (bool): Conserve les paramètres de minimisation du code.

        Returns:
            bool: True si la disposition a été reconnue, False sinon.
        """
        # Importe JSON pour lire les anciennes sauvegardes Tkinter.
        import json

        # Refuse les valeurs qui ne sont pas des chaînes.
        if not isinstance(layout, str):
            return False

        # Conserve la chaîne initiale pour détecter le format JSON historique.
        try:
            data = json.loads(layout)
        except (TypeError, ValueError):
            data = None

        # Traite les anciens fichiers JSON de Tkinter.
        if isinstance(data, dict):
            # Récupère la liste des panneaux enregistrés.
            saved_panes = data.get("panes", [])

            # Vérifie que cette liste est valide.
            if not isinstance(saved_panes, list):
                return False

            # Indexe les panneaux déjà existants par leur nom.
            panes_by_name = {
                pane.name: pane
                for pane in self._panes
                if getattr(pane, "name", None)
            }
            # Parcourt les panneaux sauvegardés.
            for item in saved_panes:
                # Ignore les éléments mal formés.
                if not isinstance(item, dict):
                    continue

                # Recherche le panneau existant correspondant.
                pane = panes_by_name.get(item.get("name"))

                # Ignore les panneaux qui n'existent plus.
                if pane is None:
                    continue

                # Préserve les propriétés non sérialisées avant la restauration.
                icon = pane.icon
                caption = pane.caption
                minimize_target = pane.minimize_target
                minimize_mode = pane.minimize_mode

                # Restaure les propriétés depuis l'ancien JSON.
                self.LoadPaneInfo(json.dumps(item), pane)

                # Préserve toujours l'icône définie dans le code.
                pane.icon = icon

                # Préserve la légende définie dans le code si demandé.
                if restorecaption:
                    pane.caption = caption

                # Préserve les paramètres de minimisation si demandé.
                if restoreminimize:
                    pane.minimize_target = minimize_target
                    pane.minimize_mode = minimize_mode

            # Met à jour l'affichage uniquement si demandé.
            if update:
                self.Update()

            # Signale que l'ancien format JSON a été traité.
            return True

        # Vérifie que la disposition utilise le format historique wxAUI.
        if not layout.startswith("layout2|"):
            return False

        # Retire l'identifiant de format situé avant le premier séparateur.
        input_text = layout[len("layout2|"):]

        # Protège les séparateurs échappés avant de découper les panneaux.
        input_text = input_text.replace("\\|", "\a")
        input_text = input_text.replace("\\;", "\b")

        # Sépare les panneaux et les informations sur les docks.
        parts = input_text.split("|")

        # Indexe les panneaux existants par leur nom.
        panes_by_name = {
            pane.name: pane
            for pane in self._panes
            if getattr(pane, "name", None)
        }

        # Conserve les légendes, les icônes et les paramètres de minimisation du code.
        saved_properties = {
            name: (
                pane.caption,
                pane.icon,
                pane.minimize_target,
                pane.minimize_mode,
            )
            for name, pane in panes_by_name.items()
        }

        # Prépare la liste des informations de docks restaurées.
        restored_docks = []

        # Parcourt chaque segment de la disposition.
        for part in parts:
            # Restaure les séparateurs protégés dans le segment.
            part = part.replace("\a", "|").replace("\b", ";")

            # Ignore les segments vides.
            if not part.strip():
                continue

            # Détecte une information de taille de dock.
            if part.startswith("dock_size("):
                # Analyse le format dock_size(direction,layer,row)=size.
                try:
                    dock_key, size_text = part.split("=", 1)
                    coordinates = dock_key[len("dock_size("):-1].split(",")

                    # Convertit les quatre valeurs en entiers.
                    direction, layer, row = map(int, coordinates)
                    size = int(size_text)

                    # Crée un objet de dock avec les valeurs restaurées.
                    dock = AuiDockInfo()
                    dock.dock_direction = direction
                    dock.dock_layer = layer
                    dock.dock_row = row
                    dock.size = size

                    # Ajoute le dock restauré à la liste temporaire.
                    restored_docks.append(dock)

                # Ignore les informations de dock mal formées.
                except (ValueError, TypeError):
                    continue

                # Passe au segment suivant.
                continue

            # Crée un panneau temporaire pour extraire son nom.
            temporary_pane = AuiPaneInfo()

            # Restaure les propriétés dans le panneau temporaire.
            self.LoadPaneInfo(part, temporary_pane)

            # Recherche le panneau existant correspondant au nom restauré.
            pane = panes_by_name.get(temporary_pane.name)

            # Ignore les panneaux inconnus sans créer de nouvelle fenêtre.
            if pane is None:
                continue

            # Récupère les propriétés du code enregistrées avant la restauration.
            caption, icon, minimize_target, minimize_mode = saved_properties[pane.name]

            # Restaure les propriétés de disposition dans le panneau existant.
            self.LoadPaneInfo(part, pane)

            # Préserve toujours l'icône définie dans le code.
            pane.icon = icon

            # Restaure la légende du code si le paramètre le demande.
            if restorecaption:
                pane.caption = caption

            # Restaure les paramètres de minimisation du code si demandé.
            if restoreminimize:
                pane.minimize_target = minimize_target
                pane.minimize_mode = minimize_mode

        # Remplace les informations de docks uniquement si des docks ont été lus.
        # if restored_docks:
        #    # Si la nouvelle perspective ne contient aucune taille de dock, les anciennes restent en mémoire.
        self._docks = restored_docks

        # Met à jour l'affichage uniquement si demandé.
        if update:
            self.Update()

        # Signale que le format wxAUI a été reconnu et traité.
        return True

    def _direction(self, pane):
        """Convertit la constante de direction AUI en nom de côté Tk.

            Args:
                pane (AuiPaneInfo): Panneau dont on examine l'ancrage.

            Returns:
                str: ``left``, ``right``, ``top``, ``bottom`` ou ``top`` par défaut.
        """
        return {
            AUI_DOCK_LEFT: "left",
            AUI_DOCK_RIGHT: "right",
            AUI_DOCK_TOP: "top",
            AUI_DOCK_BOTTOM: "bottom",
        }.get(pane.dock_direction, "top")

    def _host_for(self, pane):
        """Retourne le conteneur dans lequel les panneaux sont hébergés.

            Crée la disposition à la demande si SetManagedWindow() ne l'a pas
            encore initialisée.

            Args:
                pane (AuiPaneInfo): Panneau concerné (réservé à la compatibilité).

            Returns:
                tk.Misc: Parent des widgets de panneau.
        """
        if self._layout is None:
            self._layout = TtkGridLayout(self._frame)
            self._pane_parent = self._layout.pane_parent
        return self._layout.pane_parent

    def _placement_for(self, pane):
        """Construit la description de placement Tk correspondant à un panneau AUI.

        La relation est actuellement globale ; la direction AUI est traduite
        en côté de la grille et dock_pos est conservé comme rang.

        Args:
            pane (AuiPaneInfo): Panneau à convertir.

        Returns:
            TtkPanePlacement: Paramètres de placement calculés.
        """
        position = self._direction(pane)
        position = {
            "left": "left",
            "right": "right",
            "top": "top",
            "bottom": "bottom",
        }.get(position, "center")
        return TtkPanePlacement(
            "global", position, getattr(pane, "dock_pos", "last")
        )

    def _undock_pane(self, pane):
        """Retire le widget du panneau de la grille et des gestionnaires de géométrie.

        Plusieurs méthodes *forget* sont tentées pour tolérer les widgets qui
        auraient été placés auparavant avec pack, grid ou place.

        Args:
            pane (AuiPaneInfo): Panneau à désamarrer.
        """
        window = pane.window
        if window is None:
            return
        if self._layout is not None:
            self._layout.remove(window)
        for method in ("pack_forget", "grid_forget", "place_forget"):
            try:
                getattr(window, method)()
            except (AttributeError, tk.TclError):
                pass

    def _capture_pane_view_state(self, window):
        """Capture l'état graphique facultatif exposé par un visualiseur.

        Le widget Tkinter ne peut pas être reparenté. Le visualiseur doit donc
        fournir une fabrique de vue et, s'il possède un état local, les méthodes
        ``get_view_state`` et ``set_view_state``.
        """
        state = None
        getter = getattr(window, "get_view_state", None)
        if callable(getter):
            state = getter()
        return state

    _view_factories = ("rebuild_view", "create_view", "clone_for_parent")

    def _rebuild_pane_window(self, pane, parent):
        """Reconstruit la vue d'un panneau sous ``parent``.

        Le modèle métier reste porté par l'objet existant. La vue graphique est
        recréée par l'une des fabriques explicites du visualiseur. Cette
        convention évite de prétendre qu'un ``pack(in_=...)`` change le parent
        Tcl d'un widget existant.
        """
        old_window = pane.window
        if old_window.master is parent:
            return old_window
        state = self._capture_pane_view_state(old_window)

        factory = None
        # for name in ("rebuild_view", "create_view", "clone_for_parent"):
        for name in self._view_factories:
            candidate = getattr(old_window, name, None)
            if callable(candidate):
                factory = candidate
                break
        if factory is None:
            raise TypeError(
                "Le panneau flottant doit exposer rebuild_view(parent), "
                "create_view(parent) ou clone_for_parent(parent) pour être "
                "reconstruit dans un nouveau Toplevel"
            )

        new_window = factory(parent)
        if new_window is None or not isinstance(new_window, tk.Misc):
            raise TypeError("La fabrique de vue doit retourner un widget Tkinter")

        # pane.window = new_window
        if new_window.master is not parent or not new_window.winfo_exists():
            raise ValueError("La fabrique doit créer un enfant du parent demandé")
        try:
            restore = getattr(new_window, "set_view_state", None)
            if state is not None and callable(restore):
                restore(state)
        except Exception:
            new_window.destroy()
            raise

        self._undock_pane_from_widget(old_window)
        pane.window = new_window
        # try:
        #     if old_window.winfo_exists() and old_window is not new_window:
        old_window.destroy()
        # except tk.TclError:
        #     pass
        return new_window

    def _undock_pane_from_widget(self, window):
        """Retire un widget de tous les gestionnaires de géométrie connus."""
        if self._layout is not None:
            self._layout.remove(window)
        for method in ("pack_forget", "grid_forget", "place_forget"):
            try:
                getattr(window, method)()
            except (AttributeError, tk.TclError):
                pass

    def _float_pane(self, pane):
        """Affiche le cadre natif du visualiseur ou une vue reconstruite à flot.

        Reconstruit la vue du panneau dans une fenêtre flottante.

        Place le contenu du panneau dans une fenêtre Tkinter indépendante.

        La fenêtre Toplevel est créée si nécessaire, reçoit le titre du panneau
        et retrouve sa position et sa taille enregistrées lorsqu'elles sont
        disponibles.

        Args:
            pane (AuiPaneInfo): Panneau à rendre flottant.

        Returns:
            tk.Toplevel: Fenêtre flottante contenant le widget.
        """
        # if pane.frame is None or not pane.frame.winfo_exists():
        #     pane.frame = tk.Toplevel(self._frame)
        floating = pane.frame
        # floating.title(pane.caption or pane.name)
        # self._undock_pane(pane)
        if floating is None:
            window = pane.window
            # if isinstance(window, tk.Frame) and not any(  # Sauf qu'il faut pouvoir aussi l'utiliser avec LabelFrame !
            # Les panneaux ttk.Frame nécessiteront toujours une reconstruction ou un conteneur natif adapté.
            if isinstance(window, (tk.Frame, tk.LabelFrame)) and not any(
                callable(getattr(window, name, None)) for name in self._view_factories
            ):
                floating = ManagedFrame(window, self, pane)
                self._layout.remove(window)
            else:
                floating = TtkFloatingFrame(self._frame, self, pane)
            pane.frame = floating
            floating.last_geometry = (None, None)
            floating.wm_deiconify()
        elif floating.wm_state() == "withdrawn":
            floating.wm_deiconify()

        title = pane.caption or pane.name
        if floating.wm_title() != title:
            floating.wm_title(title)
        size, pos = pane.floating_size, pane.floating_pos
        last_size, last_pos = floating.last_geometry
        geometry = ""
        if size != last_size and size and min(size) > 0:
            geometry = f"{size[0]}x{size[1]}"
        if pos != last_pos and pos and tuple(pos) != (-1, -1):
            geometry += f"+{pos[0]}+{pos[1]}"
        if geometry:
            floating.wm_geometry(geometry)
        floating.last_geometry = (size, pos)
        return floating

    def _release_floating_frame(self, pane, preserve=True):
        """Libère la fenêtre flottante, en gardant le contenu si demandé."""
        frame = pane.frame
        if frame is None:
            return
        if isinstance(frame, ManagedFrame):
            frame.dock()
        else:
            if preserve:
                self._rebuild_pane_window(pane, self._host_for(pane))
            frame.destroy()
        pane.frame = None

    def _get_docking_guides(self):
        """Instancie le contrôleur des guides à la demande."""
        if self._docking_guides is None:
            self._docking_guides = DockingGuides(self)

        return self._docking_guides

    def show_docking_guides(self, pane, x, y):
        """Actualise les guides et l'aperçu d'ancrage."""
        return self._get_docking_guides().update(
            pane, x, y
        )

    def hide_docking_guides(self):
        """Masque les guides et l'aperçu d'ancrage."""
        if self._docking_guides is not None:
            self._docking_guides.hide()

    # def drop_viewer(self, pane, x, y):
    #     """Interprète le dépôt du bandeau en coordonnées écran."""
    #     if not pane.IsMovable():
    #         return
    #     host = self._layout.canvas or self._layout.parent
    #     dx = (x - host.winfo_rootx()) / max(1, host.winfo_width())
    #     dy = (y - host.winfo_rooty()) / max(1, host.winfo_height())
    #     if not (0 <= dx <= 1 and 0 <= dy <= 1):
    #         if pane.IsFloatable():
    #             pane.FloatingPosition(x, y)
    #             self.FloatPane(pane)
    #         return
    #     edges = [(dx, AUI_DOCK_LEFT, pane.IsLeftDockable()),
    #              (1-dx, AUI_DOCK_RIGHT, pane.IsRightDockable()),
    #              (dy, AUI_DOCK_TOP, pane.IsTopDockable()),
    #              (1-dy, AUI_DOCK_BOTTOM, pane.IsBottomDockable())]
    #     distance, direction, allowed = min(edges, key=lambda edge: edge[0])
    #     if distance > 0.25:
    #         direction, allowed = AUI_DOCK_CENTER, pane.IsDockable()
    #     if not allowed:
    #         return
    #     peers = [p.dock_pos for p in self._panes
    #              if p is not pane and p.dock_direction == direction]
    #     pane.Direction(direction).Position(max(peers, default=-1) + 1)
    #     self.DockPane(pane)
    #     self._layout.rebuild()

    def drop_viewer(self, pane, x, y):
        """Dépose le panneau sur la destination sélectionnée.

        En dehors de la zone AUI, le panneau devient flottant
        si ses propriétés l'autorisent.

        Sans destination valide, le déplacement est annulé.
        """
        return self._get_docking_guides().drop(
            pane, x, y
        )

    def _dock_pane(self, pane):
        """Réintègre le panneau dans son conteneur d'amarrage.

        Réintègre le widget d'un panneau dans la grille principale.

        Une fenêtre flottante existante est masquée, puis le widget est ajouté
        à la disposition s'il n'y figure pas déjà.

        Args:
            pane (AuiPaneInfo): Panneau à réamarrer.
        """
        self._release_floating_frame(pane)
        window = pane.window
        if window is None:
            return
        # if pane.frame is not None and pane.frame.winfo_exists():
        #     pane.frame.withdraw()
        # if self._layout is None:
        #     self._layout = TtkGridLayout(self._frame)
        #     self._pane_parent = self._layout.pane_parent
        self._host_for(pane)
        if not any(e["widget"] is window for e in self._layout._entries):
            # Ajoute un nouveau panneau
            self._layout.add(window, pane)

    def Update(self):
        """Synchronise les états AUI et la disposition Tkinter.

        Applique l'état courant de chaque panneau à la disposition Tkinter.

        Les panneaux flottants sont transférés dans un Toplevel, les panneaux
        visibles sont placés dans la grille et les panneaux masqués sont
        désamarrés. Le verrou _updating évite les appels récursifs.

        Raises:
            Exception: Toute erreur provenant du placement Tkinter est propagée ;
                le verrou est néanmoins réinitialisé dans le bloc finally.
        """
        if self._updating:
            return

        self._updating = True
        try:
            self.UpdateNotebook()
            for pane in self._panes:
                if pane.window is None:
                    continue

                if pane.IsToolbar():
                    try:
                        pane.window._auiManager = self
                        pane.window._auiPane = pane
                    except (AttributeError, tk.TclError):
                        pass
                    self._layout._set_toolbar_orientation(
                        pane.window, self._layout._direction(pane)
                    )

                if not pane.IsShown():
                    if pane.IsNotebookPage() and not pane.IsFloating():
                        if self._layout is not None and not any(
                            entry["widget"] is pane.window
                            for entry in self._layout._entries
                        ):
                            self._layout.add(pane.window, pane)
                    elif pane.IsFloating() and pane.frame is not None:
                        if pane.frame.wm_state() != "withdrawn":
                            pane.frame.wm_withdraw()
                    else:
                        self._release_floating_frame(pane)
                        self._undock_pane(pane)
                elif pane.IsFloating():
                    self._float_pane(pane)
                else:
                    self._dock_pane(pane)
            # Appliquer aussi les changements de direction,
            # de position, de ligne et de couche.
            if self._layout is not None:
                self._layout.rebuild()
            self.LayoutPaneButtons()
            self.Render()

        finally:
            self._updating = False

    def LayoutAll(self):
        """Reconstruit ou actualise la disposition de tous les panneaux.
        """
        self.Update()
        # self.LayoutPaneButtons()
        # self.Render()

    def SetDockSizeConstraint(self, width_pct, height_pct):
        """Définit les proportions maximales des zones de docking."""

        width_pct = float(width_pct)
        height_pct = float(height_pct)

        if not 0.0 <= width_pct <= 1.0:
            raise ValueError("width_pct doit être compris entre 0 et 1")

        if not 0.0 <= height_pct <= 1.0:
            raise ValueError("height_pct doit être compris entre 0 et 1")

        self._dock_size_constraint = (width_pct, height_pct)

    def GetDockSizeConstraint(self):
        """Retourne les proportions maximales des zones de docking."""

        return self._dock_size_constraint

    def OnSize(self, event=None):
        """Rafraîchit la disposition lorsque la fenêtre gérée est redimensionnée.

        Laisse Tkinter gérer le redimensionnement natif.

        Args:
            event: Événement Configure Tkinter (facultatif).
        """
        # self.Update()
        if event is not None and event.widget is not self._frame:
            return
        # Les gestionnaires de géométrie Tkinter
        # assurent automatiquement le redimensionnement.

    def RecalculatePaneSizes(self):
        """Point de compatibilité AUI ; aucun recalcul distinct n'est requis ici.
        """
        return None

    def Render(self, pane=None):
        """Redessine les boutons des panneaux avec le fournisseur d'art."""
        self._renderPaneButtons(pane)

    def OnRender(self, _event=None):
        """Point d'entrée Tkinter équivalent à l'événement EVT_AUI_RENDER."""
        self.Render()

    def FloatPane(self, pane):
        """Détache le contenu du panneau et l'affiche dans un Toplevel."""
        if not pane.IsOk():
            return None
        was_floating = pane.IsFloating()
        pane.Float()
        try:
            self.Update()
        except Exception:
            if not was_floating and pane.frame is None:
                pane.Dock()
            raise
        return pane.frame

    def DockPane(self, pane):
        """Réintègre le contenu du panneau dans sa zone d'amarrage."""
        if not pane.IsOk():
            return False
        pane.Dock()
        try:
            self.Update()
        except Exception:
            if pane.frame is not None:
                pane.Float()
            raise
        return True

    def CreateFloatingFrame(self, pane):
        """Crée ou récupère la fenêtre flottante associée à un panneau.

            Args:
                pane (AuiPaneInfo): Panneau à détacher.

            Returns:
                tk.Toplevel: Fenêtre flottante.
        """
        return self._float_pane(pane)

    def Initialize(self):
        """Initialise l'affichage des panneaux en appliquant leur état courant.

            Returns:
                None: Valeur renvoyée par Update().
        """
        return self.Update()

    def UnInit(self):
        """Libère les fenêtres flottantes et les ressources de disposition.

        Les widgets de contenu ne sont pas détruits par cette méthode ; seules
        les fenêtres flottantes et l'enveloppe créée par le gestionnaire le sont.

        Attention : UnInit() ne doit pas détruire les widgets de contenu
        appartenant à l'application. Il doit simplement libérer les ressources
        du gestionnaire et abandonner ses références.
        """
        if self._docking_guides is not None:
            self._docking_guides.destroy()
            self._docking_guides = None
        for pane in getattr(self, "_panes", []):
            if pane.frame is not None and pane.frame.winfo_exists():
                self._release_floating_frame(pane)
        for window in list(self._notebook_page_hosts):
            try:
                window.grid_forget()
            except tk.TclError:
                pass
        for notebook in self._notebooks.values():
            if notebook.winfo_exists():
                notebook.destroy()
        self._notebooks.clear()
        self._notebook_page_hosts.clear()
        for pane in self._panes:
            if pane.IsNotebookControl():
                pane.window = None
        if self._layout is not None:
            self._layout.clear()
            self._layout.destroy()
            self._layout = None
            self._pane_parent = None
        self._dock_hosts = {}
        self._pane_button_canvases.clear()
        self._pane_button_parts.clear()
        self._pane_button_callbacks.clear()
        self._uiparts.clear()
        self._panes.clear()
        self._docks.clear()

        self._maximized_pane = None
        self._maximized_visibility = None

    def OnDestroy(self):
        """Désinitialise le gestionnaire lors de la destruction de son environnement.
        """
        self.UnInit()


class AuiManager_DCP(AuiManager):
    """Variante de compatibilité du gestionnaire AUI.

    Cette classe conserve le nom attendu par les composants qui utilisent
    l'ancienne API ; elle ne surcharge actuellement aucun comportement.
    """
    pass
