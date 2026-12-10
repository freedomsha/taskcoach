"""
Task Coach - Your friendly task manager
SquareMap viewer – version Tkinter
"""

import operator  # Opérateurs logiques
from functools import reduce  # Réduction logique
import tkinter as tk  # Interface graphique Tkinter

from taskcoachlib.thirdparty.tk3rdparty import squaremaptk as squaremap  # SquareMap Tkinter converti
from . import tooltiptk as tooltip  # Tooltip TaskCoach


# class SquareMap(tooltip.ToolTipMixin, squaremap.SquareMap):
class SquareMap(tooltip.ToolTipMixin, squaremap.SquareMap):
    """
    Adaptateur SquareMap pour TaskCoach (Tkinter).
    """

    def __init__(self, parent, rootNode, onSelect, onEdit, popupMenu, *, adapter=None):
        """Sépare le parent graphique du viewer et cible le Canvas pour les tooltips."""
        # Sélection courante
        self.__selection = []  # Liste des éléments sélectionnés
        owner = parent if adapter is None else adapter
        # Fonction tooltip fournie par le parent (viewer)
        self.getItemTooltipData = owner.getItemTooltipData  # Callback tooltip
        # Initialisation SquareMap Tkinter
        squaremap.SquareMap.__init__(self, parent, model=rootNode, adapter=owner, highlight=False)
        # Initialisation du mixin tooltip et de SimpleToolTip
        tooltip.ToolTipMixin.__init__(self, tooltipWidget=self.canvas)
        # Tooltip simple
        self.__tip = tooltip.SimpleToolTip(self)  # Instance tooltip
        # Commandes externes TaskCoach, Callback de sélection, édition et Menu contextuel
        self.selectCommand, self.editCommand, self.popupMenu = onSelect, onEdit, popupMenu
        # Bind événements SquareMap Tkinter
        self.bind('<<SquareSelected>>', self.onSelect, add='+')  # Sélection
        self.bind('<<SquareActivated>>', self.onEdit, add='+')  # Activation
        self.canvas.bind('<Button-3>', self.onPopup, add='+')  # Clic droit (menu contextuel)

    def RefreshAllItems(self, count=0):
        """Efface une sélection devenue invisible et redessine la carte."""
        if self.selectedNode is not None and self.selectedNode not in self.model.tasks:
            self.selectedNode = None
            self.onSelect()
        self.redraw()

    def RefreshItems(self, *items):
        """Une variation de poids peut modifier toute la géométrie."""
        self.RefreshAllItems()

    def onSelect(self, event=None):
        """Synchronise la sélection avant d'avertir le viewer."""
        node = self.selectedNode
        self.__selection = [node] if node is not None and node is not self.model else []
        if self.selectCommand:
            self.selectCommand()

    def select(self, items):
        """Sélection programmée d'un objet affiché, ou effacement."""
        items = list(items)
        self.set_selected(items[0] if items else None)
        self.__selection = [self.selectedNode] if self.selectedNode is not None and self.selectedNode is not self.model else []

    def onEdit(self, event):
        """
        Gestion de l’activation (double clic / entrée).
        """
        self.editCommand(event)  # Appel callback édition

    def OnBeforeShowToolTip(self, x, y):
        """
        Prépare l’affichage du tooltip si nécessaire.
        """
        # Recherche du nœud sous la souris
        item = squaremap.HotMapNavigator.findNodeAtPosition(
            self.hot_map,
            (x, y)
        )

        # Aucun tooltip pour la racine ou le vide
        if item is None or item == self.model:
            return None

        # Données tooltip fournies par TaskCoach
        tooltipData = self.getItemTooltipData(item)

        # Vérifie si au moins une ligne contient une valeur
        doShow = reduce(
            operator.__or__,
            list(map(bool, [data[1] for data in tooltipData])),
            False
        )

        if doShow:
            self.__tip.SetData(tooltipData)  # Injecte données
            return self.__tip  # Tooltip à afficher

        return None  # Rien à afficher

    def onPopup(self, event):
        """Sélectionne la cible du menu dans les coordonnées du Canvas."""
        # Sélectionne l’élément sous le curseur
        self.on_click(event)
        self.onSelect()
        # Donne le focus clavier
        self.canvas.focus_set()
        if self.__selection and self.popupMenu is not None:
            # Affiche le menu contextuel Tkinter
            try:
                self.popupMenu.tk_popup(event.x_root, event.y_root)
            finally:
                self.popupMenu.grab_release()

    def curselection(self):
        """
        Retourne la sélection courante.
        """
        return self.__selection

    def GetItemCount(self):
        """Nombre d'objets dans la présentation du modèle."""
        return len(self.model.tasks)

    def isAnyItemExpandable(self):
        """
        API TaskCoach – extensibilité.
        """
        return False

    isAnyItemCollapsable = isAnyItemExpandable  # Alias API

    def GetMainWindow(self):
        """
        Retourne la fenêtre principale.
        """
        return self

    MainWindow = property(GetMainWindow)  # Propriété TaskCoach
