# -*- coding: utf-8 -*-

"""
Task Coach - Votre gestionnaire de tâches amical
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach est un logiciel libre : vous pouvez le redistribuer et/ou le modifier
selon les termes de la Licence Publique Générale GNU telle que publiée par
la Free Software Foundation, soit la version 3 de la Licence, ou
(à votre option) toute version ultérieure.

Task Coach est distribué dans l'espoir qu'il sera utile,
mais SANS AUCUNE GARANTIE ; sans même la garantie implicite de
COMMERCIALISATION ou D'ADÉQUATION À UN USAGE PARTICULIER. Voir la
Licence Publique Générale GNU pour plus de détails.

Vous auriez dû recevoir une copie de la Licence Publique Générale GNU
avec ce programme. Si ce n'est pas le cas, consultez <http://www.gnu.org/licenses/>.

Adaptation importante des constructeurs de contrôles
Il y a une différence fondamentale entre wx.ScrolledPanel
 et le mécanisme de défilement Tkinter : les contrôles doivent être enfants de la Frame interne intégrée au Canvas.

Par conséquent, dans les classes qui héritent de ScrolledBookPage,
 il faudra remplacer :
 self._entry = ttk.Entry(self)
par :
 self._entry = ttk.Entry(self.content)

Même chose pour les autres contrôles :
self._label = ttk.Label(self.content, text="...")
self._button = ttk.Button(self.content, text="...")
self._text = tk.Text(self.content)


Les appels à self.addEntry() et self.addLine() restent inchangés.

Attention : cette adaptation concerne uniquement les contrôles destinés à être
placés dans la grille défilante. Les autres éléments extérieurs peuvent
continuer à avoir self comme parent.

exemple :
class ExamplePage(ScrolledBookPage):

    def __init__(self, parent):
        super().__init__(
            parent,
            columns=2,
            growableColumn=1
        )

        self.addEntry(
            "Nom :",
            ttk.Entry(self.content)
        )

        self.addEntry(
            "Description :",
            tk.Text(self.content, height=8),
            growable=True
        )

        self.addLine()

        self.addEntry(
            "Adresse :",
            ttk.Entry(self.content)
        )

        self.fit()
"""
# J'ai converti le widget Notebook de wxPython vers tkinter et ttk.
# Ce widget est utilisé pour gérer plusieurs pages ou onglets dans une interface graphique.
# La version originale utilisait wx.lib.agw.aui.AuiNotebook,
# un widget de carnet de notes plus avancé, mais
# ttk.Notebook est l'équivalent le plus proche et
# le plus courant dans la bibliothèque standard de tkinter.
#
# Pour que le code soit fonctionnel et autonome,
# j'ai également inclus des classes factices pour GridCursor, widgets, et artprovider.

# Points clés de la conversion :
#
#     Remplacement des classes : La classe Notebook hérite désormais de
#                                ttk.Notebook, l'équivalent standard de Tkinter.
#
#     Adaptation des méthodes :
#
#         La méthode AddPage a été modifiée pour utiliser la syntaxe de
#         ttk.Notebook.add().
#         L'option bitmap n'est pas nativement supportée par ttk.Notebook,
#         donc elle est simulée et ignorée dans l'implémentation.
#
#         La méthode ok parcourt les onglets du ttk.Notebook et
#         appelle la méthode ok sur chaque page (si elle existe),
#         comme dans l'original.
#
#     Simplification des styles : Les styles complexes de wx.lib.agw.aui ont
#                                 été remplacés par une utilisation standard
#                                 et plus simple de ttk.Notebook.

# Principales modifications et explications :
#
# Importation des modules : Utilisation de tkinter et tkinter.ttk.
# Héritage : La classe BookPage hérite de ttk.Frame .
# GridCursor : J'ai inclus la classe GridCursor car elle est utilisée pour positionner les éléments dans la page.  Elle est légèrement simplifiée pour Tkinter.
# Initialisation : Le constructeur __init__ initialise les attributs, y compris le nombre de colonnes, la colonne étirable, et la bordure. Les valeurs par défaut sont gérées directement dans la définition des arguments.
# Suppression de SetSizerAndFit : La méthode fit est vide car Tkinter gère la taille des widgets différemment de wxPython.  La taille est gérée par le gestionnaire de géométrie (grid dans ce cas).
# Gestion de la disposition avec grid : Au lieu d'utiliser un wx.GridBagSizer, j'utilise directement la méthode grid des widgets Tkinter pour les positionner.  J'utilise grid_columnconfigure pour configurer la colonne étirable .
# Gestion des flags : J'ai adapté les flags de wxPython à leurs équivalents Tkinter. Par exemple, wx.EXPAND est remplacé par tk.E+tk.W (Est + Ouest) pour étirer le widget horizontalement.
# Remplacement de wx.StaticLine : wx.StaticLine est remplacé par ttk.Separator pour créer une ligne de séparation horizontale.
# Remplacement de wx.StaticText : wx.StaticText est remplacé par ttk.Label.
# Adaptation des méthodes addEntry, addLine, __addControl et __createStaticTextControlIfNeeded : Ces méthodes ont été adaptées pour utiliser les widgets et les méthodes de positionnement de Tkinter.
#

import logging
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
from taskcoachlib.guitk import artprovidertk

# Logger pour ce fichier
log = logging.getLogger(__name__)

# # Simulation des classes externes
# class widgets:
#     class Dialog(tk.Toplevel):
#         def __init__(self, parent, *args, **kwargs):
#             super().__init__(parent, *args, **kwargs)
#             self.transient(parent)
#             self.grab_set()
#
#         def ok(self, event=None):
#             self.destroy()
#
# class artprovider:
#     @staticmethod
#     def GetBitmap(icon_name, size, scale):
#         # Simuler un objet bitmap
#         return f"SimulatedBitmap({icon_name})"


class GridCursor:
    """Curseur de positionnement équivalent à celui de la version wxPython.

    Classe utilitaire pour aider lors de l’ajout de contrôles à un GridBagSizer.
    Implémentation simplifiée pour Tkinter.
    """
    def __init__(self, columns):
        if not isinstance(columns, int) or columns < 1:
            raise ValueError("columns doit être un entier supérieur ou égal à 1")
        self.__columns = columns
        self.__nextPosition = (0, 0)

    def __updatePosition(self, colspan):
        if not isinstance(colspan, int) or colspan < 1:
            raise ValueError(
                "colspan doit être un entier supérieur ou égal à 1"
            )
        if colspan > self.__columns:
            raise ValueError(
                "colspan ne peut pas dépasser le nombre de colonnes"
            )

        row, column = self.__nextPosition

        if column + colspan > self.__columns:
            row += 1
            column = 0

        column += colspan

        if column == self.__columns:
            row += 1
            column = 0

        self.__nextPosition = (row, column)

    def next(self, colspan=1):
        position = self.__nextPosition
        self.__updatePosition(colspan)
        return position

    def maxRow(self):
        row, column = self.__nextPosition
        return max(0, row - 1) if column == 0 else row

    def getPosition(self, colspan=1):
        position = self.__nextPosition
        self.__updatePosition(colspan)
        return position


# Classe des pages
class BookPage(ttk.Frame):
    """Une page dans un cahier (notebook)."""
    def __init__(self, parent, *args, columns=None, growableColumn=None, **kwargs):
        """Initialise l'instance BookPage."""
        super().__init__(parent, *args, **kwargs)

        self._columns = columns if columns is not None else 2  # Valeur par défaut si columns n'est pas fourni
        self._position = GridCursor(self._columns)
        self._growableColumn = growableColumn if growableColumn is not None else self._columns - 1
        self._borderWidth = 5

        self._grid_columnconfigure = {}
        self._grid_rowconfigure = {}

        # Utilisation de grid au lieu de sizer
        self.grid_columnconfigure(self._growableColumn, weight=1)  # Colonne étirable

    def fit(self):
        """Adapte la taille de la page à son contenu."""
        # Pas besoin de SetSizerAndFit dans Tkinter, la gestion de la taille est différente
        pass

    def __defaultFlags(self, controls):
        """Convertit les flags wxPython en options sticky Tkinter.

        Renvoie les indicateurs par défaut pour placer une liste de contrôles.

        Args :
            controls (list) : La liste des contrôles.

        Returns :
            (list) : La liste des indicateurs par défaut.
        """
        if not controls:
            return []
        label_in_first_column = isinstance(controls[0], str)
        flags = []
        for columnIndex in range(len(controls)):
            # flag = tk.ALL | tk.CENTER
            # flag = tk.NSEW  # Remplacer par tk.NSEW pour étirer dans toutes les directions
            if columnIndex == 0 and label_in_first_column:
                # flag |= tk.LEFT
                # flag += tk.W  # Aligner à gauche si c'est le label en première colonne
                flags.append("w")
            else:
                # flag |= tk.E + tk.W  # Remplace wx.EXPAND par tk.E + tk.W
                # flag += tk.E + tk.W  # Étirer horizontalement
                flags.append("ew")
            # flags.append(flag)
        return flags

    def __determineFlags(self, controls, flags_passed):
        """Fusionne les drapeaux par défaut avec ceux passés.

        Retourne un flag Tkinter pour chaque contrôle.
        """
        default_flags = self.__defaultFlags(controls)

        if flags_passed is None:
            return default_flags
        # flags_passed = flags_passed or [None] * len(controls)
        flags_passed = list(flags_passed)
        # default_flags = self.__defaultFlags(controls)
        if len(flags_passed) < len(controls):
            flags_passed.extend([None] * (len(controls) - len(flags_passed)))
        return [
            default_flags if flags_passed is None else flags_passed
            for flag_passed, default_flag in zip(flags_passed, default_flags)
        ]

    def addEntry(self, *controls, **kwargs):
        """Ajoute une ligne de contrôles dans la page."""

        controls = [
            control
            for control in controls
            if control is not None
        ]

        if not controls:
            return
        flags = self.__determineFlags(controls, kwargs.get("flags", None))
        controls = [
            self.__createStaticTextControlIfNeeded(control)
            for control in controls
        ]
        lastColumnIndex = len(controls) - 1

        for columnIndex, control in enumerate(controls):
            self.__addControl(
                columnIndex,
                control,
                flags[columnIndex],
                lastColumn=columnIndex == lastColumnIndex
            )

        if kwargs.get("growable", False):
            self.grid_rowconfigure(self._position.maxRow(), weight=1)

    def addLine(self):
        """Ajoute une ligne horizontale."""
        line = ttk.Separator(self, orient=tk.HORIZONTAL)  # Remplace wx.StaticLine par ttk.Separator
        self.__addControl(
            0, line, flag=tk.E+tk.W, lastColumn=True
        )  # Remplace wx.GROW par tk.E+tk.W

    def __addControl(self, columnIndex, control, flag, lastColumn):
        """Ajoute un contrôle à la grille."""
        # colspan = max(self._columns - columnIndex, 1) if not lastColumn else 1
        colspan = max(self._columns - columnIndex, 1) if lastColumn else 1
        # position = self._position.next(colspan)
        row, column = self._position.next(colspan)
        control.grid(
            # row=position[0],
            row=row,
            # column=position[1],
            column=column,
            columnspan=colspan,
            sticky=flag,
            padx=self._borderWidth,
            pady=self._borderWidth
        )

    def __createStaticTextControlIfNeeded(self, control):
        """Crée un StaticText si nécessaire."""
        if isinstance(control, str):
            control = ttk.Label(self, text=control)  # Remplace wx.StaticText par ttk.Label
        return control


class ScrolledBookPage(ttk.Frame):
    """
    Page défilante d'un Notebook.

    Équivalent Tkinter de wx.lib.scrolledpanel.ScrolledPanel.

    La page possède :
      - une zone de contenu défilante ;
      - des barres de défilement horizontale et verticale ;
      - une grille configurable ;
      - des colonnes et lignes extensibles ;
      - les méthodes addEntry(), addLine() et fit().

    Les contrôles ajoutés doivent avoir self.content comme parent.
    """

    _outerMargin = 10
    _vgap = 0
    _hgap = 5
    _borderWidth = 5

    def __init__(
        self,
        parent,
        columns,
        growableColumn=None,
        *args,
        **kwargs
    ):
        if not isinstance(columns, int) or columns < 1:
            raise ValueError("columns doit être un entier positif")

        super().__init__(parent, *args, **kwargs)

        self._columns = columns
        self._position = GridCursor(columns)

        self._growableColumn = (
            columns - 1
            if growableColumn is None
            else growableColumn
        )

        if not 0 <= self._growableColumn < columns:
            raise ValueError(
                "growableColumn doit désigner une colonne existante"
            )

        self._borderWidth = self.__class__._borderWidth
        self._growableColumnConfigured = False
        self._growableRows = set()

        # ---------------------------------------------------------
        # Conteneur principal
        # ---------------------------------------------------------

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ---------------------------------------------------------
        # Canvas : zone de défilement
        # ---------------------------------------------------------

        self._canvas = tk.Canvas(
            self,
            highlightthickness=0,
            borderwidth=0,
            background=self._get_background()
        )

        self._canvas.grid(
            row=0,
            column=0,
            sticky=tk.NSEW
        )

        # ---------------------------------------------------------
        # Barres de défilement
        # ---------------------------------------------------------

        self._verticalScrollbar = ttk.Scrollbar(
            self,
            orient=tk.VERTICAL,
            command=self._canvas.yview
        )

        self._horizontalScrollbar = ttk.Scrollbar(
            self,
            orient=tk.HORIZONTAL,
            command=self._canvas.xview
        )

        self._verticalScrollbar.grid(
            row=0,
            column=1,
            sticky=tk.NS
        )

        self._horizontalScrollbar.grid(
            row=1,
            column=0,
            sticky=tk.EW
        )

        self._canvas.configure(
            yscrollcommand=self._verticalScrollbar.set,
            xscrollcommand=self._horizontalScrollbar.set
        )

        # ---------------------------------------------------------
        # Frame interne contenant les contrôles
        # ---------------------------------------------------------

        self.content = ttk.Frame(self._canvas)

        self._content = self.content

        self._canvasWindow = self._canvas.create_window(
            self._outerMargin,
            self._outerMargin,
            window=self.content,
            anchor=tk.NW
        )

        # Mise à jour de la zone de défilement
        self.content.bind(
            "<Configure>",
            self._on_content_configure,
            add="+"
        )

        self._canvas.bind(
            "<Configure>",
            self._on_canvas_configure,
            add="+"
        )

        # Défilement à la molette
        self._bind_mousewheel()

    def _get_background(self):
        """Récupère la couleur de fond adaptée au thème Tk."""
        try:
            return ttk.Style().lookup(
                "TFrame",
                "background"
            ) or self.cget("background")
        except tk.TclError:
            return "SystemButtonFace"

    def _on_content_configure(self, event=None):
        """Actualise la zone défilante après modification du contenu."""
        self._update_scrollregion()

    def _on_canvas_configure(self, event=None):
        """
        Actualise le Canvas sans imposer une largeur au contenu.

        Cela permet le défilement horizontal lorsque les contrôles
        dépassent la largeur visible.
        """
        self._update_scrollregion()

    def _update_scrollregion(self):
        """Recalcule la zone virtuelle du Canvas."""
        try:
            self._canvas.configure(
                scrollregion=self._canvas.bbox("all")
            )
        except tk.TclError:
            pass

    def _bind_mousewheel(self):
        """Active le défilement vertical et horizontal."""
        self._canvas.bind(
            "<MouseWheel>",
            self._on_mousewheel,
            add="+"
        )

        self._canvas.bind(
            "<Shift-MouseWheel>",
            self._on_shift_mousewheel,
            add="+"
        )

        # Linux : événements de la molette X11
        self._canvas.bind(
            "<Button-4>",
            lambda event: self._canvas.yview_scroll(-3, "units"),
            add="+"
        )

        self._canvas.bind(
            "<Button-5>",
            lambda event: self._canvas.yview_scroll(3, "units"),
            add="+"
        )

        self.content.bind(
            "<MouseWheel>",
            self._on_mousewheel,
            add="+"
        )

        self.content.bind(
            "<Shift-MouseWheel>",
            self._on_shift_mousewheel,
            add="+"
        )

        self.content.bind(
            "<Button-4>",
            lambda event: self._canvas.yview_scroll(-3, "units"),
            add="+"
        )

        self.content.bind(
            "<Button-5>",
            lambda event: self._canvas.yview_scroll(3, "units"),
            add="+"
        )

    def _on_mousewheel(self, event):
        """Gère la molette verticale selon la plateforme."""
        if event.delta:
            if abs(event.delta) >= 120:
                units = int(-event.delta / 120) * 3
            else:
                units = -1 if event.delta > 0 else 1

            self._canvas.yview_scroll(units, "units")

        return "break"

    def _on_shift_mousewheel(self, event):
        """Gère le défilement horizontal avec Shift + molette."""
        if event.delta:
            units = -1 if event.delta > 0 else 1
            self._canvas.xview_scroll(units * 3, "units")

        return "break"

    def fit(self):
        """
        Actualise la disposition et la zone de défilement.

        Équivalent Tkinter de SetupScrolling() et Layout().
        """
        self.update_idletasks()
        self._update_scrollregion()

    def __defaultFlags(self, controls):
        """Retourne les paramètres sticky par défaut."""
        return ["nw"] * len(controls)

    def __determineFlags(self, controls, flagsPassed):
        """Fusionne les paramètres sticky par défaut et ceux fournis."""
        defaults = self.__defaultFlags(controls)

        if flagsPassed is None:
            return defaults

        if isinstance(flagsPassed, str):
            flagsPassed = [flagsPassed]

        flagsPassed = list(flagsPassed)

        if len(flagsPassed) > len(controls):
            raise ValueError(
                "Le nombre de flags dépasse le nombre de contrôles"
            )

        flagsPassed.extend(
            [None] * (len(controls) - len(flagsPassed))
        )

        return [
            default if passed is None else passed
            for passed, default in zip(flagsPassed, defaults)
        ]

    def addEntry(self, *controls, **kwargs):
        """
        Ajoute plusieurs contrôles sur une même ligne.

        Les contrôles sont placés dans la grille interne.
        Le dernier contrôle occupe les colonnes restantes.

        Args:
            controls: Widgets Tkinter ou chaînes de caractères.
            flags: Liste de paramètres sticky.
            growable: Rend la ligne extensible verticalement.
        """
        flags = self.__determineFlags(
            controls,
            kwargs.get("flags")
        )

        controls = [
            self.__createStaticTextControlIfNeeded(control)
            for control in controls
            if control is not None
        ]

        if not controls:
            return

        lastColumnIndex = len(controls) - 1

        for columnIndex, control in enumerate(controls):
            self.__addControl(
                columnIndex,
                control,
                flags[columnIndex],
                columnIndex == lastColumnIndex
            )

        # Ligne extensible
        if kwargs.get("growable", False):
            row = self._position.maxRow()
            self._growableRows.add(row)
            self.content.grid_rowconfigure(
                row,
                weight=1
            )

        # Configuration de la colonne extensible
        if not self._growableColumnConfigured:
            if self._position.maxRow() >= 0:
                self.content.grid_columnconfigure(
                    self._growableColumn,
                    weight=1
                )
                self._growableColumnConfigured = True

    def addLine(self):
        """Ajoute une séparation horizontale sur toute la largeur."""
        line = ttk.Separator(
            self.content,
            orient=tk.HORIZONTAL
        )

        colspan = max(self._columns, 1)

        row, column = self._position.next(colspan)

        line.grid(
            row=row,
            column=column,
            columnspan=colspan,
            sticky=tk.EW,
            padx=self._borderWidth,
            pady=5
        )

    def __addControl(
        self,
        columnIndex,
        control,
        flag,
        lastColumn
    ):
        """Ajoute un contrôle à la grille interne."""
        colspan = (
            max(self._columns - columnIndex, 1)
            if lastColumn
            else 1
        )

        row, column = self._position.next(colspan)

        # Vérification du parent : Tkinter ne permet pas de
        # déplacer directement un widget entre deux conteneurs.
        if control.master is not self.content:
            raise ValueError(
                "Le contrôle doit être créé avec "
                "ScrolledBookPage.content comme parent. "
                f"Parent reçu : {control.master!r}"
            )

        control.grid(
            row=row,
            column=column,
            columnspan=colspan,
            sticky=flag,
            padx=self._borderWidth,
            pady=self._borderWidth
        )

    def __createStaticTextControlIfNeeded(self, control):
        """Transforme une chaîne en ttk.Label."""
        if isinstance(control, str):
            return ttk.Label(
                self.content,
                text=control
            )

        return control

    def scrollToTop(self):
        """Ramène le défilement vertical au début."""
        self._canvas.yview_moveto(0)

    def scrollToBottom(self):
        """Positionne le défilement vertical à la fin."""
        self._canvas.yview_moveto(1)

    def destroy(self):
        """Détruit proprement la page et ses contrôles."""
        super().destroy()


# Classe de base pour un carnet de notes
class BookMixin:
    """
    Un mixin pour les classes de carnet de notes.
    """
    def __init__(self, *args, **kwargs):
        self._bitmapSize = kwargs.pop("bitmap_size", (16, 16))
        super().__init__(*args, **kwargs)

    def __getitem__(self, index):
        """Retourne la page située à l'index demandé."""

        tabs = self.tabs()

        if not isinstance(index, int):
            raise TypeError("L'index de page doit être un entier")

        if index < 0 or index >= len(tabs):
            raise IndexError(index)

        return self.nametowidget(tabs[index])

    def AdvanceSelectionForward(self):
        """Sélectionne l'onglet suivant."""

        tabs = self.tabs()

        if not tabs:
            return

        current = self.index("current")
        self.select((current + 1) % len(tabs))

    def AdvanceSelectionBackward(self):
        """Sélectionne l'onglet précédent."""

        tabs = self.tabs()

        if not tabs:
            return

        current = self.index("current")
        self.select((current - 1) % len(tabs))

    def AddPage(self, page, name, bitmap=None):
        """
        Ajoute une page au carnet de notes.

        Args :
            page (tk.Frame) : L'objet de la page.
            name (str) : Le nom de la page.
            bitmap (str, optional) : Le nom du bitmap. La valeur par défaut est None.
        """
        options = {
            "text": name,
        }
        if bitmap:
            bitmap_image = artprovidertk.ArtProviderTk.GetBitmap(
                bitmap,
                artprovidertk.ART_MENU,
                self._bitmapSize,
            )

            if bitmap_image is not None:
                options["image"] = bitmap_image
                options["compound"] = "left"

                # Conservation explicite de la référence Tkinter.
                page._notebook_bitmap = bitmap_image

        self.add(page, **options)
        # add est valable pour ttk.Notebook !

    def ok(self, *args, **kwargs):
        """
        Effectue l'action « ok » pour toutes les pages.
        """
        for page_id in self.tabs():
            page_widget = self.nametowidget(page_id)
            if hasattr(page_widget, "ok"):
                page_widget.ok(*args, **kwargs)


class Notebook(BookMixin, ttk.Notebook):
    """
    Un Notebook doté de fonctionnalités.
    """
    def __init__(self, parent, *args, **kwargs):
        # La logique de style est simplifiée pour Tkinter :
        # defaultStyle = kwargs.get("agwStyle", aui.AUI_NB_DEFAULT_STYLE)
        # kwargs["agwStyle"] = (
        #     defaultStyle
        #     & ~aui.AUI_NB_CLOSE_ON_ACTIVE_TAB
        #     & ~aui.AUI_NB_MIDDLE_CLICK_CLOSE
        # )
        super().__init__(parent, *args, **kwargs)
        self.bind("<MouseWheel>", self.__onTabMouseWheel)
        self.bind("<Button-4>", self.__onTabMouseWheel)
        self.bind("<Button-5>", self.__onTabMouseWheel)

    def __onTabMouseWheel(self, event):
        """Change d'onglet avec la molette de la souris."""

        if getattr(event, "num", None) == 4:
            self.AdvanceSelectionBackward()
            return "break"

        if getattr(event, "num", None) == 5:
            self.AdvanceSelectionForward()
            return "break"

        delta = getattr(event, "delta", 0)

        if delta > 0:
            self.AdvanceSelectionBackward()
        elif delta < 0:
            self.AdvanceSelectionForward()

        return "break"


# Comment utiliser cette classe :
#
# Intègre cette classe dans ton fichier notebooktk.py.
# Dans ta classe Notebook, tu peux maintenant créer et ajouter des BookPage comme suit :
# Exemple d'utilisation
if __name__ == "__main__":
    root = tk.Tk()
    root.title("Tkinter Notebook Example")
    root.geometry("400x300")

    notebook = Notebook(root)
    notebook.pack(fill="both", expand=True, padx=10, pady=10)

    # # Création de pages
    # page1 = ttk.Frame(notebook)
    # page2 = ttk.Frame(notebook)
    # Exemple d'utilisation dans la classe Notebook (notebooktk.py)(utiliser self au lieu de notebook)
    # page1 = BookPage(self, columns=2, growableColumn=1)  # self fait référence au Notebook
    page1 = BookPage(notebook, columns=2, growableColumn=1)  # self fait référence au Notebook
    page2 = BookPage(notebook, columns=2, growableColumn=1)  # self fait référence au Notebook
    page3 = BookPage(notebook, columns=2, growableColumn=1)  # self fait référence au Notebook

    page1.addEntry("Label 1:", ttk.Entry(page1))
    page1.addEntry("Label 2:", ttk.Entry(page1))
    # self.add(page1, text="Page 1") # Utilise la méthode add du Notebook (héritée de ttk.Notebook)
    # notebook.add(page1, text="Page 1") # Utilise la méthode add du Notebook (héritée de ttk.Notebook)

    # # Ajout de contenu aux pages
    label1 = ttk.Label(page1, text="This is Page 1")
    # label1.pack(padx=20, pady=20)
    # page1.__createStaticTextControlIfNeeded("This is Page 1")
    page1.addEntry("Texte 1", label1)

    label2 = ttk.Label(page2, text="This is Page 2")
    # label2.pack(padx=20, pady=20)
    page2.addEntry("Texte 2", label2)  # "This is Page 2" non visible !
    #

    label3 = ttk.Label(page3, text="This is Page 3")
    label3.pack(padx=20, pady=20)
    # # Ajout des pages au notebook
    notebook.AddPage(page1, "Page 1", bitmap="icon1")
    notebook.AddPage(page2, "Page 2", bitmap="icon2")
    notebook.AddPage(page3, "Page 3", bitmap="icon3")

    root.mainloop()

# Points importants :
#
# grid_columnconfigure et grid_rowconfigure : Ces méthodes sont utilisées
# pour configurer le comportement des colonnes et des lignes dans la grille.
# weight=1 indique que la colonne ou la ligne doit s'étirer pour
# remplir l'espace disponible.
# sticky : L'option sticky dans la méthode grid est utilisée pour
# spécifier comment le widget doit être aligné et étiré dans sa cellule de grille.
# tk.E+tk.W signifie "étirer à l'Est et à l'Ouest" (horizontalement).
# tk.ALL (ou tk.NSEW) signifie "étirer dans toutes les directions".
# Adaptation à Taskcoach : Tu devras adapter le contenu de chaque BookPage
# en fonction des besoins spécifiques de Taskcoach.
# Cela impliquera de recréer les widgets et
# la logique de chaque page de l'interface wxPython d'origine.
