"""test du vieille itemctrltk.bak qui avait de bonnes bases."""

import logging
import tkinter as tk
from tkinter import ttk, Menu

from taskcoachlib.widgetstk import itemctrltk
from taskcoachlib.widgetstk.itemctrltk import Column, CtrlWithColumnsMixin, CtrlWithItemsMixin, CtrlWithToolTipMixin

log = logging.getLogger(__name__)


# --- Classes principales combinées pour le Treeview ---
# Utilisée uniquement dans le test.
# TaskList est normalement dans domain.task.tasklist
# class TaskList(CtrlWithItemsMixin, CtrlWithColumnsMixin, ttk.Treeview):
class TaskTree(
    CtrlWithItemsMixin,
    CtrlWithColumnsMixin,
    CtrlWithToolTipMixin,
    ttk.Treeview,
):
    """
    Le Treeview principal de l'application, combinant toutes les fonctionnalités.

    La classe principale qui combine tous les mixins et hérite de ttk.Treeview.
    """

    def __init__(self, parent, *args, **kwargs):
        self._columns_initialized = False
        # Récupère les colonnes si elles sont passées
        # Extraire les colonnes et autres arguments spécifiques
        columns = kwargs.pop("columns", [])
        itemPopupMenu = kwargs.pop("itemPopupMenu", None)
        columnPopupMenu = kwargs.pop("columnPopupMenu", None)

        # super().__init__(master, columns=columns, **kwargs)
        # Initialiser ttk.Treeview avec seulement les arguments qu'il comprend
        ttk.Treeview.__init__(
            self,
            parent,
            columns=[c.name() for c in columns],
            show="tree headings",
            **kwargs,
        )
        # ttk.Treeview.__init__(self, master, columns=[c.name() for c in columns], show='tree headings', **kwargs)

        # Initialiser les mixins avec leurs arguments spécifiques
        # CtrlWithItemsMixin.__init__(self, itemPopupMenu=itemPopupMenu)
        CtrlWithItemsMixin.__init__(self, parent, itemPopupMenu=itemPopupMenu)
        log.debug(
            f"TaskTree : {len(columns)} colonnes ({columns}) avant CtrWithColumnsMixin."
        )
        # CtrlWithColumnsMixin.__init__(self, columns=columns, columnPopupMenu=columnPopupMenu)
        # CtrlWithColumnsMixin.__init__(self, master, columns=columns, columnPopupMenu=columnPopupMenu)
        CtrlWithColumnsMixin.__init__(
            self,
            parent,
            # columns=[c.name() for c in columns],
            columns=columns,
            columnPopupMenu=columnPopupMenu,
        )  # Or celui-ci et ses parents manipulent notamment col.name() et col.is_shown().
        # Il faut donc conserver les objets : columns = columns !
        # Attention : cela ne résout pas à lui seul la chaîne de constructeurs de TaskTree,
        # qui doit encore être harmonisée.
        log.debug(
            f"TaskTree : {len(columns)} colonnes ({columns}) après CtrWithColumnsMixin."
        )

        # Liez la colonne redimensionnable à l'événement de configuration
        # self.bind("<Configure>", self.on_resize)  # self._on_autowidth_resize or self.resizeColumns ?
        self.bind("<Configure>", self.resizeColumns)

        # self.bind("<Motion>", self.on_motion_update_tooltip)

        # self.resize_column = 'task_name'  # Définissez la colonne à redimensionner
        # Définir la colonne à étirer :
        # #     Dans TaskTree (ou TaskList dans itemctrltk.py),
        # #     après avoir créé les colonnes, vous devrez appeler :
        # self.SetResizeColumn(
        #     "task_name"
        # )  # ou 'subject', l'ID de la colonne principale
        # Cela garantira que la colonne "Sujet" prend tout l'espace disponible,
        # comportement typique de TaskCoach.
        self.pack(fill=tk.BOTH, expand=True)
        self._columns_initialized = True

    # def on_resize(self, event):
    #     """Ajuste la largeur de la colonne spécifiée en fonction de l'espace disponible."""
    #     if self.winfo_width() > 1:
    #         total_width = self.winfo_width()
    #         fixed_width = 0
    #
    #         # Calculer la largeur totale des colonnes à largeur fixe
    #         for col in self['columns']:
    #             if col != self.resize_column:
    #                 fixed_width += self.column(col)['width']
    #
    #         # Définir la largeur de la colonne redimensionnable
    #         resize_width = total_width - fixed_width
    #         if resize_width > 50:
    #             self.column(self.resize_column, width=resize_width)

    def getItemTooltipData(self, item_data):
        """
        Retourne le texte de l'info-bulle pour un élément.


        Cette méthode est utilisée par la classe CtrlWithToolTipMixin
        de itemctrltk.py pour obtenir le texte de l'info-bulle.
        Vous devez l'implémenter dans votre classe dérivée (par exemple,
        TaskList) pour retourner la chaîne d'info-bulle appropriée.

        Args:
            item_data:

        Returns:

        """
        # Implémentez la logique pour retourner la chaîne de l'info-bulle
        return f"Détails de l'élément : {item_data}"
        # Remplacez cette implémentation par une logique qui récupère
        # les informations pertinentes de l'objet de données associé
        # à l'élément et les formate en une chaîne à afficher dans l'info-bulle.

    def OnDrop(self, drop_item, dragged_items, part):
        """
        Gère le drop d'éléments.

        Cette méthode doit être surchargée dans la classe dérivée
        (TaskList ou une autre classe) qui utilise le mixin TreeCtrlDragAndDropMixin
        de draganddroptk.py. Elle définit ce qui se passe lorsqu'un élément est déposé.

        Args:
            drop_item:
            dragged_items:
            part:

        Returns:
            None
        """
        log.debug(
            "TaskTree OnDrop : Éléments glissés: %r sur %r à la position: %r.",
            dragged_items,
            drop_item,
            part,
        )
        # Exemple de déplacement simple
        for item in dragged_items:
            if part == "on":
                # Déplacer l'élément pour qu'il devienne un enfant
                self.move(item, drop_item, "end")
            else:
                # Déplacer l'élément au-dessus ou en-dessous
                index = self.index(drop_item)
                if part == "below":
                    index += 1
                self.move(item, self.parent(drop_item), index)


# --- Exemple d'utilisation ---

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG,  # DEBUG, Tu peux passer à INFO ou WARNING en production
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler("taskcoach.log", mode="w", encoding="utf-8"),
            logging.StreamHandler(),  # Affiche aussi dans la console
        ],
    )

    root = tk.Tk()
    root.title("Exemple de TaskList (Tkinter)")

    # # Définition des colonnes comme dans l'original
    # class Column:
    #     def __init__(self, name, header, width=100):
    #         self._name = name
    #         self._header = header
    #         self.width = width
    #     def name(self): return self._name
    #     def header(self): return self._header

    # Définition des colonnes
    columns = [
        Column("task_name", "Tâche", width=200),
        Column("due_date", "Date d’échéance", width=120),
        Column("priority", "Priorité", width=80),
    ]

    # Crée un menu contextuel de test
    item_menu = Menu(root, tearoff=0)
    item_menu.add_command(label="Modifier")
    item_menu.add_command(label="Supprimer")

    # Crée l'instance de la TaskList
    # task_list = TaskList(root, columns=columns, itemPopupMenu=item_menu, show="headings")
    task_list = TaskTree(root, columns=columns, itemPopupMenu=item_menu)

    # Définir la colonne redimensionnable
    task_list.resize_column = "task_name"

    # Insérer des données de test
    task_list.insert(
        "",
        "end",
        values=("Convertir itemctrl.py", "2025-09-01", "Haute"),
        tags=("task_1",),
    )
    task_list.insert(
        "",
        "end",
        values=("Réécrire la doc", "2025-09-15", "Moyenne"),
        tags=("task_2",),
    )

    root.mainloop()

