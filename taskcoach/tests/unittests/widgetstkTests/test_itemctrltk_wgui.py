"""test de itemctrltk qui avait de bonnes bases."""

import logging
import tkinter as tk
from tkinter import ttk, Menu

from taskcoachlib.widgetstk import itemctrltk
from taskcoachlib.widgetstk.itemctrltk import Column, CtrlWithColumnsMixin, CtrlWithItemsMixin, CtrlWithToolTipMixin

log = logging.getLogger(__name__)


class TaskTree(CtrlWithItemsMixin, CtrlWithColumnsMixin, CtrlWithToolTipMixin, ttk.Treeview):
    """Treeview autonome de démonstration ; pas un viewer métier de Task Coach."""

    def __init__(self, parent, *args, **kwargs):
        """Construit un Treeview autonome ; le parent gère sa géométrie."""
        keys = ('columns', 'displaycolumns', 'selectCommand', 'editCommand',
                'itemPopupMenu', 'columnPopupMenu', 'onDropURL', 'onDropFiles',
                'onDropMail', 'tooltipProvider', 'tooltipImageProvider',
                'tooltipDelay', 'delay', 'tooltipsEnabled', 'headingImageProvider',
                'resizeableColumn', 'resizeableColumnMinWidth', 'allowLocalSort')
        options = {k: kwargs.pop(k) for k in keys if k in kwargs}
        options.setdefault('allowLocalSort', True)
        kwargs.setdefault('show', 'tree headings')
        ttk.Treeview.__init__(self, parent, *args, **kwargs)
        CtrlWithItemsMixin.__init__(self, parent, **options)
        CtrlWithColumnsMixin.__init__(self, parent, **options)
        if self.selectCommand is not None:
            self.bind('<<TreeviewSelect>>', self.selectCommand, add='+')
        if self.editCommand is not None:
            self.bind('<Double-1>', self.editCommand, add='+')
        # Cela garantira que la colonne "Sujet" prend tout l'espace disponible,
        # comportement typique de TaskCoach.
        self.pack(fill=tk.BOTH, expand=True)
        self._columns_initialized = True

    def getItemTooltipData(self, item_data):
        """Fournit un texte simple pour l'exemple autonome."""
        return str(item_data)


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
