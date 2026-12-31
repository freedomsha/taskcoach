# -*- coding: utf-8 -*-
"""AuiToolBar Tkinter, conversion de la classe wxPython AuiToolBar."""
# ---------------------------------------------------------------------------
# AuiToolBar: configuration, state, layout and interaction helpers
#
# This block groups the toolbar's property setters/getters and event-handling
# hooks. In the wxPython origin, these methods control visual state,
# tool metadata, layout metrics, and user interaction with the toolbar.
#
# The implementation is adapted to Tkinter and keeps the same conceptual
# API as the upstream AuiToolBar, while rendering the content on a Canvas.
# ---------------------------------------------------------------------------


import tkinter as tk
# from tkinter import ttk

try:
    from .tkauibar_event_item import AuiToolBarItem
    from .tkauibar_art import AuiDefaultToolBarArt
    from .aui_tk_constants import *
except ImportError:
    from tkauibar_event_item import AuiToolBarItem
    from tkauibar_art import AuiDefaultToolBarArt
    from aui_tk_constants import *


# class AuiToolBar(tk.Frame):
class AuiToolBarPopup(tk.Toplevel):
    """Fenêtre temporaire contenant les outils qui débordent d'une AuiToolBar.

    Les widgets Tkinter ne peuvent pas être réparentés comme les wx.Window.
    Les éléments ITEM_CONTROL sont donc volontairement représentés par leur
    libellé dans le popup ; le widget d'origine reste dans sa barre. Les outils
    de commande, check et radio sont copiés sans modifier les objets d'origine.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        self.transient(parent.winfo_toplevel())
        self._toolbar = None
        self._items = []
        self._buttons = []
        self._closing = False
        self._body = tk.Frame(self, borderwidth=1, relief="solid")
        self._body.pack(fill="both", expand=True)
        self.bind("<FocusOut>", self.OnActivate, add="+")
        self.bind("<Escape>", lambda _event: self.Cancel())
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event):
        if event.widget is self:
            self._closing = True

    def _clear(self):
        for child in self._body.winfo_children():
            child.destroy()
        self._buttons.clear()
        self._items.clear()

    def UpdateItems(self, toolbar, items):
        """Reconstruit le popup à partir des descripteurs de la barre source."""
        self._toolbar = toolbar
        self._clear()
        for source in items:
            kind = source.GetKind()
            if kind == ITEM_SEPARATOR:
                if self._body.winfo_children():
                    tk.Frame(self._body, height=1, background="#a0a0a0").pack(
                        fill="x", padx=3, pady=3
                    )
                continue
            if kind == ITEM_SPACER:
                tk.Frame(self._body, height=max(1, source.GetSpacerPixels())).pack()
                continue
            if kind == ITEM_CONTROL:
                # A Tk widget's master cannot be changed after construction.
                label = source.GetLabel() or ""
                tk.Label(self._body, text=label or " ").pack(
                    fill="x", padx=6, pady=2
                )
                continue
            if kind == ITEM_LABEL:
                tk.Label(self._body, text=source.GetLabel(), anchor="w").pack(
                    fill="x", padx=6, pady=2
                )
                continue

            state = tk.NORMAL if source.IsActive() else tk.DISABLED
            variable = None
            if kind == ITEM_CHECK:
                variable = tk.BooleanVar(self, value=bool(source.GetState()))
                button = tk.Checkbutton(
                    self._body, text=source.GetLabel(), variable=variable,
                    state=state, anchor="w", command=lambda i=source, v=variable:
                    self._invoke(i, bool(v.get()))
                )
            elif kind == ITEM_RADIO:
                variable = tk.BooleanVar(self, value=bool(source.GetState()))
                button = tk.Checkbutton(
                    self._body, text=source.GetLabel(), variable=variable,
                    state=state, anchor="w", command=lambda i=source, v=variable:
                    self._invoke(i, bool(v.get()), radio=True)
                )
            else:
                button = tk.Button(
                    self._body, text=source.GetLabel(), state=state,
                    anchor="w", relief="flat",
                    command=lambda i=source: self._invoke(i)
                )
            button.pack(fill="x", padx=2, pady=1)
            self._buttons.append(button)
            self._items.append(source)
        self.update_idletasks()
        self.geometry("%dx%d" % (
            max(1, self._body.winfo_reqwidth()),
            max(1, self._body.winfo_reqheight())
        ))

    def _invoke(self, item, checked=None, radio=False):
        toolbar = self._toolbar
        if toolbar is None:
            self.Cancel()
            return
        if item.GetKind() in (ITEM_CHECK, ITEM_RADIO):
            if radio:
                # Keep the radio group mutually exclusive.
                for candidate in toolbar._items:
                    if candidate.GetKind() == ITEM_RADIO:
                        candidate.SetState(1 if candidate.GetId() == item.GetId() else 0)
            else:
                item.SetState(1 if checked else 0)
            toolbar.ToggleTool(item.GetId(), bool(item.GetState()))
        toolbar._dispatch_tool(item)
        self.Cancel()

    def OnTool(self, event):
        """Compatibility handler for callers using the wx-style method name."""
        widget = event.widget
        index = self._buttons.index(widget) if widget in self._buttons else -1
        if 0 <= index < len(self._items):
            self._invoke(self._items[index])

    def OnActivate(self, event=None):
        """Close when focus moves outside the popup and its descendants."""
        try:
            focused = self.focus_get()
            if focused is not None and str(focused).startswith(str(self)):
                return
        except tk.TclError:
            pass
        self.Cancel()

    def Cancel(self):
        """Close the popup without destroying the reusable popup window."""
        if self._closing or not self.winfo_exists():
            return
        self.withdraw()
        self._clear()
        toolbar, self._toolbar = self._toolbar, None
        if toolbar is not None:
            try:
                toolbar.focus_set()
                toolbar.Refresh()
                manager = toolbar.GetAuiManager()
                if manager is not None and hasattr(manager, "Update"):
                    manager.Update()
            except tk.TclError:
                pass


class AuiToolBar(tk.LabelFrame):  # LabelFrame est temporaire !
    """AuiToolBar Tkinter, conversion de la classe wxPython AuiToolBar.

    AuiToolBar est un widget de barre d'outils complètement redessiné et adapté
    à Tkinter. Il permet de créer des barres d'outils avec des boutons, des
    séparateurs, des étiquettes, des contrôles, etc. Il est possible de
    personnaliser l'apparence de la barre d'outils en utilisant un art
    provider et de glisser-déposer la barre d'outils.

    Le theme par défaut est AuiDefaultToolBarArt. Il peut être modifié en
    utilisant la méthode SetArtProvider.
    """
    def __init__(self, parent, window=None, text="", id=-1, pos=None, size=None, style=None, agwStyle=0):
        """
        Constructeur de la classe AuiToolBar.

        Args:
            parent: Widget Tkinter maître de la barre d'outils
            window: Contrôleur logique de la barre d'outils
            text: Texte de la barre d'outils
            id: Identifiant de la barre d'outils
            pos: Position de la barre d'outils
            size: Taille de la barre d'outils
            style: Style de la barre d'outils
            agwStyle: Style AGW de la barre d'outils.

        Le style de la barre d'outils est initialisé à AUI_TBTOOL_HORIZONTAL=0.
        Il peut être modifié en utilisant la méthode SetStyle et les différentes
        constantes de style disponibles :
        ============================================
        Nom Valeur Description
        ======================== ======= ===========
        AUI_TB_TEXT Affiche le texte dans le bouton; par défaut, seuls les icônes sont affichées.
        AUI_TB_NO_TOOLTIPS Désactive l'affichage des tooltips.
        AUI_TB_NO_AUTORESIZE Désactive l'auto-redimensionnement.
        AUI_TB_GRIPPER Affiche le gripper.
        AUI_TB_OVERFLOW Peut contenir les boutons qui ne peuvent pas être affichés.
        AUI_TB_VERTICAL L'orientation de la barre d'outils est verticale.
        AUI_TB_HORZ_LAYOUT Affiche le texte et les icônes l'un au-dessus de l'autre, pas l'un à côté de l'autre.
        AUI_TB_PLAIN_BACKGROUND Utilise un arrière-plan uni, pas en dégradé.
        AUI_TB_HORZ_TEXT Affiche le texte à côté des icônes, combinaison de AUI_TB_TEXT et AUI_TB_HORZ_LAYOUT.
        AUI_TB_DOCKABLE Permet de faire glisser la barre d'outils.
        ======================= ======== ==========
        """
        super().__init__(parent, text=text)
        self.window = window
        self._agwStyle = agwStyle
        self._art = AuiDefaultToolBarArt()
        self._items = []
        self._tool_bitmap_size = (16, 16)
        self._tool_separation = 5
        self._border_padding = 2
        self._orientation = AUI_TBTOOL_HORIZONTAL
        self._packing = 1
        self._margins = (0, 0, 0, 0)
        self._gripper_visible = True
        self._overflow_visible = True
        self._auiManager = None
        self._popup = None
        self._hover_item = None
        self._pressed_item = None
        self._overflow_rect = (0, 0, 0, 0)
        self._overflow_items = []
        self._overflow_prepend = []
        self._overflow_append = []
        self._canvas = tk.Canvas(self, highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)
        self._canvas.bind("<Button-1>", self.OnLeftDown)
        self._canvas.bind("<ButtonRelease-1>", self.OnLeftUp)
        self._canvas.bind("<Motion>", self.OnMotion)
        self._canvas.bind("<Leave>", self.OnLeaveWindow)
        self._canvas.bind("<Configure>", self.OnSize)

    def SetWindowStyleFlag(self, style):
        """
        Règle le style de la fenêtre.

        Args:
            style: (int) Style de la fenêtre.

        Returns:
            None
        """
        self._style = style

    def SetAGWWindowStyleFlag(self, agwStyle):
        """
        Règle le style spécifique AGW de la fenêtre.

        Args:
            agwStyle: (int) Style spécifique AGW de la fenêtre.

        Returns:
            None

        Le style peut être modifié en utilisant les constantes de style disponibles :
        ============================================
        Nom Valeur Description
        ======================== ======= ===========
        AUI_TB_TEXT Affiche le texte dans le bouton ; par défaut, seuls les icônes sont affichées.
        AUI_TB_NO_TOOLTIPS Désactive l'affichage des tooltips.
        AUI_TB_NO_AUTORESIZE Désactive l'auto-redimensionnement.
        AUI_TB_GRIPPER Affiche le gripper.
        AUI_TB_OVERFLOW Peut contenir les boutons qui ne peuvent pas être affichés.
        AUI_TB_VERTICAL L'orientation de la barre d'outils est verticale.
        AUI_TB_HORZ_LAYOUT Affiche le texte et les icônes l'un au-dessus de l'autre, pas l'un à côté de l'autre.
        AUI_TB_PLAIN_BACKGROUND Utilise un arrière-plan uni, pas en dégradé.
        AUI_TB_HORZ_TEXT Affiche le texte à côté des icônes, combinaison de AUI_TB_TEXT et AUI_TB_HORZ_LAYOUT.
        AUI_TB_DOCKABLE Permet de faire glisser la barre d'outils.
        ======================= ======== ==========
        """
        self._agwStyle = agwStyle
        self._orientation = AUI_TBTOOL_VERT_CLOCKWISE if agwStyle & AUI_TB_VERTICAL else AUI_TBTOOL_HORIZONTAL
        if hasattr(self._art, "SetOrientation"):
            self._art.SetOrientation(self._orientation)
        self.Refresh()

    def GetAGWWindowStyleFlag(self):
        """
        Récupère le style spécifique AGW de la fenêtre.

        Returns :
            (int) Style spécifique AGW de la fenêtre.
        """
        return self._agwStyle

    def SetArtProvider(self, art):
        """
        Règle l'art provider de la fenêtre.

        Args:
            art: Un art provider.

        Returns:
            None
        """
        self._art = art
        if hasattr(self._art, "SetOrientation"):
            self._art.SetOrientation(self._orientation)
        self.Refresh()

    def GetArtProvider(self):
        """
        Récupère l'art provider de la fenêtre.

        Returns:
            Un art provider.
        """
        return self._art

    def AddTool(
        self,
        tool_id,
        label,
        bitmap=None,
        disabled_bitmap=None,
        kind=ITEM_NORMAL,
        short_help_string="",
        long_help_string="",
        client_data=None,
        target=None,
    ):
        """
        Ajoute un bouton à la barre d'outils.

        Args:
            tool_id: (int) Identifiant de l'outil.
            label: Etiquette de l'outil dans la toolbar.
            bitmap: Image de l'outil.
            disabled_bitmap: Image de l'outil quand il est désactivé.
            Kind: (int) Type de l'outil.
            Short_help_string: (str) Texte de l'outil. Version courte.
            Long_help_string: (str) Texte de l'outil. Version longue.
            client_data: Données client associées à l'outil.
            target: Cible de l'outil.

        Returns:
            L'objet AuiToolBarItem ajouté.

        ================================================
        Type d'outil Description
        =============== ================================
        ITEM_CONTROL Un contrôle personnalisé
        ITEM_LABEL Un label
        ITEM_SPACER Un espaceur
        ITEM_NORMAL Un bouton normal
        ITEM_SEPARATOR Un séparateur
        ITEM_CHECK Un bouton de type case à cocher
        ITEM_RADIO Un bouton de type radio
        ITEM_DROPDOWN Un bouton de type dropdown
        ================================================
        """
        toolbar_item = AuiToolBarItem()
        toolbar_item.SetId(tool_id)
        toolbar_item.SetLabel(label)
        toolbar_item.SetBitmap(bitmap)
        toolbar_item.SetDisabledBitmap(disabled_bitmap)
        toolbar_item.SetKind(kind)
        toolbar_item.SetShortHelp(short_help_string)
        toolbar_item.SetLongHelp(long_help_string)
        toolbar_item.SetUserData(client_data)
        toolbar_item.target = target
        self._items.append(toolbar_item)
        if hasattr(self, "_canvas"): self.Refresh()
        return toolbar_item

    def AddSimpleTool(
        self,
        tool_id,
        label,
        bitmap,
        short_help_string="",
        kind=ITEM_NORMAL,
        target=None,
    ):
        """
        Ajoute un bouton simple à la barre d'outils.
        C'est la plus simple méthode pour ajouter un bouton.

        Args:
            tool_id: tool_id: (int) Identifiant de l'outil.
            Label: (str) Etiquette de l'outil dans la toolbar.
            Bitmap: (wx. Bitmap) Image de l'outil.
            Short_help_string: (str) Texte de l'outil. Version courte.
            Kind: (int) Type de l'outil.
            Target: (wx. Window) Cible de l'outil.

        Returns:
            L'objet AuiToolBarItem ajouté.

        ================================================
        Type d'outil Description
        =============== ================================
        ITEM_CONTROL Un contrôle personnalisé
        ITEM_LABEL Un label
        ITEM_SPACER Un espaceur
        ITEM_NORMAL Un bouton normal
        ITEM_SEPARATOR Un séparateur
        ITEM_CHECK Un bouton de type case à cocher
        ITEM_RADIO Un bouton de type radio
        ITEM_DROPDOWN Un bouton de type dropdown
        ================================================
        """
        return self.AddTool(
            tool_id, label, bitmap, None, kind, short_help_string, "", None, target
        )

    def AddToggleTool(
        self,
        tool_id,
        bitmap,
        disabled_bitmap=None,
        toggle=False,
        client_data=None,
        short_help_string="",
        long_help_string="",
    ):
        """
        Ajoute un outil à la barre d'outils.

        Args:
            tool_id: Identifiant de l'outil.
            bitmap: Image/icone de l'outil.
            disabled_bitmap: Image/icone pour l'outil désactivé.
            toggle: Booléen définissant l'état caché ou non.
            client_data: Données client assicées à l'outil.
            short_help_string: Aide au format court.
            long_help_string: Aide au format long.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        i = self.AddTool(
            tool_id,
            "",
            bitmap,
            disabled_bitmap,
            ITEM_CHECK,
            short_help_string,
            long_help_string,
            client_data,
        )
        i.SetState(1 if toggle else 0)
        return i

    def AddCheckTool(self, *tool, **k):
        """
        Ajoute un outil de type case à cocher à la barre d'outils.

        Args:
            *tool: Outil à ajouter.
            **k: Liste d'outils.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        return self.AddTool(
            k.pop("tool_id", tool[0] if tool else 0),
            k.pop("label", ""),
            k.pop("bitmap", None),
            k.pop("disabled_bitmap", None),
            ITEM_CHECK,
            k.pop("short_help_string", ""),
            k.pop("long_help_string", ""),
            k.pop("client_data", None),
        )

    def AddRadioTool(self, *tool, **k):
        """
        Ajoute un nouvel outil avec case à cocher à la barre d'outils.

        Args:
            *tool: Outil à ajouter.
            **k: Liste d'outils.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        tool_id = k.pop("tool_id", tool[0] if tool else 0)
        label = k.pop("label", "")
        bitmap = k.pop("bitmap", None)
        disabled_bitmap = k.pop("disabled_bitmap", None)
        short_help = k.pop("short_help_string", "")
        long_help = k.pop("long_help_string", "")
        client_data = k.pop("client_data", None)
        target = k.pop("target", None)
        return self.AddTool(tool_id, label, bitmap, disabled_bitmap, ITEM_RADIO,
                            short_help, long_help, client_data, target)

    def AddControl(self, control, label=""):
        """
        Ajoute un contrôle personnalisé à la barre d'outils.

        Args:
            control: (tk) La contrôle à ajouter.
            label: (str) Le libellé du contrôle.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        item = self.AddTool(id(control), label, None, None, ITEM_CONTROL)
        item.SetWindow(control)
        return item

    def AddLabel(self, tool_id, label, width=0):
        """
        Ajoute une étiquette à l'outil.

        Args:
            tool_id: Identifiant de l'outil.
            label: Etiquette à ajouter.
            width: Largeur de l'outil.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        return self.AddTool(tool_id, label, None, None, ITEM_LABEL)

    def AddSeparator(self):
        """
        Ajoute un séparateur pour espacer les groupes d'outils.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        return self.AddTool(-1, "", None, None, ITEM_SEPARATOR)

    def AddSpacer(self, pixels):
        """
        Ajoute un espaceur.

        Args:
            pixels: Largeur de l'espaceur.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        item = self.AddTool(-1, "", None, None, ITEM_SPACER)
        item.SetSpacerPixels(pixels)
        return item

    def AddStretchSpacer(self, proportion=1):
        """
        Ajoute un espaceur réglable pour espacer les groupes d'outils.

        Args:
            proportion: Proportion de l'espaceur.

        Returns:
            L'objet AuiToolBarItem ajouté.
        """
        item = self.AddSpacer(0)
        item.SetProportion(proportion)
        return item

    def Clear(self):
        """
        Supprime tous les outils de la barre d'outils.
        """
        self.ClearTools()

    def ClearTools(self):
        """
        Supprime tous les outils de la barre d'outils.
        """
        self._items.clear()
        self._overflow_items.clear()
        self.OnPaint(None)

    def DeleteTool(self, tool):
        """
        Enlève les outils spécifiés de la barre d'outils et les supprime.

        Args:
            tool: L'outil à supprimer.

        Returns:
            True si l'outil a été supprimé, False sinon.
        """
        return self.DeleteToolByPos(
            self.GetToolIndex(tool if isinstance(tool, int) else tool.GetId())
        )

    def DeleteToolByPos(self, pos):
        """
        Enlève les outils spécifiés selon leur position.

        Args:
            pos: Position de l'outil à supprimer.

        Returns:
            True si l'outil a été supprimé, False sinon.
        """
        if 0 <= pos < len(self._items):
            self._items.pop(pos)
            self.OnPaint(None)
            return True
        return False

    def FindControl(self, id):
        """
        Retourne la fenêtre de contrôle identifiée par l'identifiant de l'outil.

        Args:
            id: Identifiant de l'outil.

        Returns:
            La fenêtre de contrôle si l'outil est trouvé, None sinon.
        """
        wnd = self.FindTool(id)
        return wnd.GetWindow() if wnd else None

    def FindTool(self, tool_id):
        """
        Trouve un outil pour l'identifiant donné.
        Args:
            tool_id: (int) Identifiant de l'outil.

        Returns:
            L'outil correspondant à l'identifiant donné, None sinon.
        """
        return next((item for item in self._items if item.GetId() == tool_id), None)

    def FindToolByLabel(self, label):
        """
        Trouve un outil pour le libellé donné.

        Args:
            label: Etiquette de l'outil.

        Returns:
            L'outil correspondant au label donné.
        """
        return next((item for item in self._items if item.GetLabel() == label), None)

    def FindToolByUserData(self, userData):
        """
        Trouve un outil pour l'utilisateur donné.

        Args:
            userData: Utilisateur.

        Returns:
            L'outil correspondant à l'utilisateur donné.
        """
        return next((item for item in self._items if item.GetUserData() == userData), None)

    def FindToolForPosition(self, x, y):
        """
        Trouve un outil pour la position donnée.

        Args:
            x: Position 'x' de la souris.
            y: Position 'y' de la souris.

        Returns:
            L'outil correspondant à la position donnée.
        """
        return self.FindToolByIndex(self.HitTest(x, y))

    def HitTest(self, x, y):
        """Retourne l'identifiant de l'outil situé au point local (x, y)."""
        for index, item in enumerate(self._items):
            rect = getattr(item, "rect", (0, 0, 0, 0))
            if rect[2] > 0 and rect[3] > 0 and rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]:
                return index
        return -1

    def FindToolForPositionWithPacking(self, x, y):
        """
        Trouve et retourne un outil pour la position, prise dans
        Args:
            x: Position 'x' de la souris.
            y: Position 'y' de la souris.

        Returns:
            L'outil correspondant à la position donnée.
        """
        return self.FindToolForPosition(x, y)

    def FindToolByIndex(self, pos):
        """
        Trouve un outils pour une position.

        Args:
            pos: (int) Position de l'outil dans la barre d'outils.

        Returns:
            L'outil correspondant à la position donnée.
        """
        return self._items[pos] if 0 <= pos < len(self._items) else None

    def SetToolBitmapSize(self, size):
        """
        Règle la taille des images des outils.

        Args:
            size: (int) Taille des images des outils.
        """
        self._tool_bitmap_size = size

    def GetToolBitmapSize(self):
        """
        Retourne la taille du bitmap que la barre d'outils utilise.

        Returns:
            La taille du bitmap.
        """
        return self._tool_bitmap_size

    def SetToolProportion(self, tool_id, proportion):
        """
        Règle la proportion de l'outil dans la barre d'outils.

        Args:
            tool_id: Identifiant de l'outil.
            proportion: Proportion de l'outil.

        Returns:
            None
        """
        self.FindTool(tool_id).SetProportion(proportion)

    def GetToolProportion(self, id):
        """
        Retourne la proportion de l'outil dans la barre d'outils.

        Args:
            id: Identifiant de l'outil.

        Returns:
            La proportion de l'outil.
        """
        return self.FindTool(id).GetProportion()

    def SetToolSeparation(self, separation):
        """
        Règle la taille de la séparation pour la barre d'outils.

        Args:
            separation: Taille de la séparation.

        Returns:
            None
        """
        self._tool_separation = separation

    def GetToolSeparation(self):
        """
        Retourne la taille de la séparation pour la barre d'outils, (en pixels ?!).

        Returns:
            La taille de la séparation.
        """
        return self._tool_separation

    def SetToolDropDown(self, tool_id, dropdown):
        """
        Règle un menu de fenêtre drop down de l'élément de la toolbar.

        Args:
            tool_id: Identifiant de l'outil.
            dropdown: Menu de fenêtre drop down.

        Returns:
            None
        """
        item = self.FindTool(tool_id)
        if item is None: return False
        item.SetHasDropDown(dropdown)
        self.Refresh()
        return True

    def GetToolDropDown(self, tool_id):
        """
        Returns whether the toolbar item identified by `tool_id` has an associated drop-down window menu or not.

        Retourne

        Args:
            tool_id: Identifiant de l'outil.

        Returns:
            L'outil correspondant
        """
        item = self.FindTool(tool_id)
        return bool(item.HasDropDown()) if item is not None else False

    def SetToolSticky(self, tool_id, sticky):
        """
        Règle l'élément de la barre d'outils comme collant ou non-collant.

        Args:
            tool_id: Identifiant de l'outil.
            sticky:

        Returns:

        """
        item = self.FindTool(tool_id)
        if item is None: return False
        item.SetSticky(sticky)
        self.Refresh()
        return True

    def GetToolSticky(self, tool_id):
        """
        Retourne l'état collé de l'élément identifié de la barre d'outils.

        Args:
            tool_id: Identifiant de l'outil.

        Returns:
            Le statut d'adhérence de l'outil.
        """
        item = self.FindTool(tool_id)
        return bool(item.IsSticky()) if item is not None else False

    def SetToolBorderPadding(self, padding):
        """
        Règle la padding entre le bord de l'outil

        Args:
            padding:

        Returns:
            None
        """
        self._border_padding = padding

    def GetToolBorderPadding(self):
        """
        Retourne le padding entre les bords de l'outil et l'étiquette, en pixels.

        Returns:
            Le padding entre les bords de l'outil et l'étiquette, en pixels.
        """
        return self._border_padding

    def SetToolTextOrientation(self, orientation):
        """
        Règle l'orientation de l'étiquette pour l'élément de la barre d'outil.

        Args:
            orientation: (int) Valeur de l'orientation de l'étiquette.

        Returns:
            None
        """
        self._art.SetTextOrientation(orientation)

    def GetToolTextOrientation(self):
        """
        Récupère et retourne l'orientation du texte de l'étiquette.

        Returns:
            (int) L'orientation du texte de l'étiquette.
        """
        return self._art.GetTextOrientation()

    def SetToolOrientation(self, orientation):
        """
        Règle l'orientation de l'outil pour l'élément de la barre d'outil.
        Args:
            orientation: (int) Valeur de l'orientation de l'outil.

        Returns:
            None
        """
        self.SetOrientation(orientation)

    def GetToolOrientation(self):
        """
        Récupère et retourne l'orientation de l'outil.

        Returns:
            (int) L'orientation de l'élément de la barre d'outils.
        """
        return self._orientation

    def SetToolPacking(self, packing):
        """
        Configure how toolbar tools are packed in the layout.

        Args:
            packing: Layout packing mode or spacing policy used by the toolbar.
        """
        self._packing = packing

    def GetToolPacking(self):
        """
        Return the current packing configuration used by the toolbar.

        Returns:
            The current packing value.
        """
        return self._packing

    def SetOrientation(self, v):
        """
        Set the toolbar orientation.

        This updates both the internal orientation state and the art provider so
        that drawing code uses the correct orientation for the current UI layout.

        Args:
            v: Orientation flag, typically a horizontal/vertical constant.
        """
        self._orientation = v
        self._art.SetOrientation(v)

    def SetMargins(self, left, right, top, bottom):
        """
        Set the toolbar margins for all sides.

        Args:
            left: Left margin in pixels.
            right: Right margin in pixels.
            top: Top margin in pixels.
            bottom: Bottom margin in pixels.
        """
        self._margins = (left, right, top, bottom)

    def SetMarginsSize(self, size):
        """
        Set symmetric horizontal and vertical margins from a 2-tuple.

        Args:
            size: Tuple of the form (horizontal, vertical).
        """
        self.SetMargins(size[0], size[0], size[1], size[1])

    def SetMarginsXY(self, x, y):
        """
        Set equal left/right and top/bottom margins using x and y values.

        Args:
            x: Horizontal margin to apply on both sides.
            y: Vertical margin to apply on both sides.
        """
        self.SetMargins(x, x, y, y)

    def GetGripperVisible(self):
        """
        Return whether the toolbar gripper is visible.

        Returns:
            True if the gripper is shown, otherwise False.
        """
        return self._gripper_visible

    def SetGripperVisible(self, v):
        """
        Enable or disable the toolbar gripper.

        Args:
            v: Boolean indicating whether the gripper should be displayed.
        """
        self._gripper_visible = v

    def GetOverflowVisible(self):
        """
        Return whether the overflow control is visible.

        Returns:
            True if overflow controls are visible, otherwise False.
        """
        return self._overflow_visible

    def SetOverflowVisible(self, v):
        """
        Enable or disable the overflow display state.

        Args:
            v: Boolean indicating whether overflow UI should be shown.
        """
        self._overflow_visible = v

    def SetFont(self, f):
        """
        Set the font used by the toolbar art provider.

        Args:
            f: Font object to assign to the toolbar rendering.
        """
        self._art.SetFont(f)

    def SetHoverItem(self, p):
        """
        Store the currently hovered toolbar item.

        Args:
            p: Toolbar item instance or None.
        """
        self._hover_item = p

    def SetPressedItem(self, p):
        """
        Store the currently pressed toolbar item.

        Args:
            p: Toolbar item instance or None.
        """
        self._pressed_item = p

    def RefreshOverflowState(self):
        """Recalcule la liste des outils visibles et celle du menu overflow."""
        self.OnPaint(None)
        return self.GetOverflowState()

    def ToggleTool(self, id, state):
        """
        Toggle a tool's checked/selected state.

        Args:
            id: Tool identifier.
            state: True to enable the checked state, False to clear it.
        """
        item = self.FindTool(id)
        if item is None: return False
        item.SetState(1 if state else 0)
        self.OnPaint(None)
        return True

    def GetToolToggled(self, id):
        """
        Return True if the tool with the given id is toggled/checked.

        Args:
            id: Tool identifier.

        Returns:
            Boolean indicating the tool's toggled state.
        """
        item = self.FindTool(id)
        return bool(item.GetState()) if item is not None else False

    def EnableTool(self, id, state):
        """
        Enable or disable a toolbar item.

        Args:
            id: Tool identifier.
            state: True to activate the tool, False to disable it.
        """
        item = self.FindTool(id)
        if item is None: return False
        item.SetActive(state)
        self.Refresh()
        return True

    def GetToolEnabled(self, id):
        """
        Return whether the given tool is active/enabled.

        Args:
            id: Tool identifier.

        Returns:
            True if the tool is enabled, otherwise False.
        """
        item = self.FindTool(id)
        return bool(item.IsActive()) if item is not None else False

    def GetToolLabel(self, id):
        """
        Return the text label associated with a toolbar tool.

        Args:
            id: Tool identifier.

        Returns:
            The label string or the tool's current text.
        """
        item = self.FindTool(id)
        return item.GetLabel() if item is not None else ""

    def SetToolLabel(self, id, v):
        """
        Update the label of a toolbar tool.

        Args:
            id: Tool identifier.
            v: New label string.
        """
        item = self.FindTool(id)
        if item is None: return False
        item.SetLabel(v)
        self.Refresh()
        return True

    def GetToolBitmap(self, id):
        """
        Return the normal bitmap for a tool.

        Return the bitmap associated with a toolbar tool.

        Args:
            id: Tool identifier.

        Returns:
            The bitmap object or None.
        """
        return self.FindTool(id).GetBitmap()

    def SetToolBitmap(self, id, v):
        """
        Set the normal bitmap of a tool.

        This is a convenience alias for SetToolNormalBitmap.

        Args:
            id: Tool identifier.
            v: Bitmap or image object.
        """
        self.SetToolNormalBitmap(id, v)

    def SetToolNormalBitmap(self, id, v):
        """
        Set the standard bitmap used for the tool in its enabled state.

        Args:
            id: Tool identifier.
            v: Bitmap or image object.
        """
        item = self.FindTool(id)
        if item is None: return False
        item.SetBitmap(v)
        self.Refresh()
        return True

    def SetToolDisabledBitmap(self, id, v):
        """
        Set the bitmap used for the tool in its disabled state.

        Args:
            id: Tool identifier.
            v: Disabled-state bitmap or image object.
        """
        item = self.FindTool(id)
        if item is None: return False
        item.SetDisabledBitmap(v)
        self.Refresh()
        return True

    def GetToolShortHelp(self, id):
        """
        Return the short help text for a tool.

        Args:
            id: Tool identifier.

        Returns:
            Short help string.
        """
        return self.FindTool(id).GetShortHelp()

    def SetToolShortHelp(self, id, v):
        """
        Set the short help text of a tool.

        Args:
            id: Tool identifier.
            v: Short help string shown in tooltips or status text.
        """
        self.FindTool(id).SetShortHelp(v)

    def GetToolLongHelp(self, id):
        """
        Return the long help text of a tool.

        Args:
            id: Tool identifier.

        Returns:
            Long help string.
        """
        return self.FindTool(id).GetLongHelp()

    def SetToolAlignment(self, alignment):
        """
        Set the alignment preference for tools within the toolbar.

        Args:
            alignment: Alignment constant or layout hint.
        """
        self._alignment = alignment

    def SetToolLongHelp(self, id, v):
        """
        Set the long help text of a tool.

        Args:
            id: Tool identifier.
            v: Long help string.
        """
        self.FindTool(id).SetLongHelp(v)

    def SetCustomOverflowItems(self, prepend, append):
        """
        Register custom overflow items appended before and after the default ones.

        Args:
            prepend: Items to add before the regular overflow elements.
            append: Items to add after the regular overflow elements.
        """
        self._overflow_prepend = prepend
        self._overflow_append = append

    def GetToolCount(self):
        """
        Return the number of tools currently stored in the toolbar.

        Returns:
            Integer count of toolbar items.
        """
        return len(self._items)

    def GetToolIndex(self, id):
        """
        Return the index of a tool by its identifier.

        Args:
            id: Tool identifier.

        Returns:
            Index of the matching tool, or -1 if not found.
        """
        return next((n for n, i in enumerate(self._items) if i.GetId() == id), -1)

    def GetToolPos(self, id):
        """
        Alias for GetToolIndex.

        Args:
            id: Tool identifier.

        Returns:
            Position index of the identified tool.
        """
        return self.GetToolIndex(id)

    def GetToolFitsByIndex(self, index):
        if not isinstance(index, int) or index < 0 or index >= len(self._items):
            return False
        rect = getattr(self._items[index], "rect", (0, 0, 0, 0))
        return rect[2] > 0 and rect[3] > 0 and self._items[index] not in self._overflow_items

    def GetToolFits(self, tool_id):
        item = self.FindTool(tool_id)
        return bool(item is not None and getattr(item, "rect", (0, 0, 0, 0))[2] > 0
                    and item not in self._overflow_items)

    def GetToolRect(self, id):
        """
        Return the toolbar-local rectangle for a tool.

        Args:
            id: Tool identifier.

        Returns:
            Tuple of (x, y, width, height) if found, otherwise None.
        """
        i = self.FindTool(id)
        return getattr(i, "rect", (0, 0, 0, 0)) if i else None

    def GetToolBarFits(self):
        return not bool(self._overflow_items)

    def Realize(self):
        """
        Force a toolbar redraw and finalize its current layout.

        Returns:
            True after painting has been triggered.
        """
        self.OnPaint(None)
        return True

    def GetOverflowState(self):
        return bool(self._overflow_items)

    def GetOverflowRect(self):
        return self._overflow_rect

    def GetLabelSize(self, label):
        """
        Measure the rendered size of a label using the current toolbar font.

        Args:
            label: Text to measure.

        Returns:
            Tuple of (width, height) computed from the active font.
        """
        return (
            self._art.GetFont().measure(label),
            self._art.GetFont().metrics("linespace"),
        )

    def GetAuiManager(self):
        """
        Return the AUI manager associated with the toolbar.

        Returns:
            The AUI manager instance. The linked AUI manager or None.
        """
        return self._auiManager

    def SetAuiManager(self, v):
        """
        Attach this toolbar to an AUI manager.

        Args:
            v: AUI manager instance.
        """
        self._auiManager = v

    def DoIdleUpdate(self):
        """
        Trigger a repaint during idle processing.

        This keeps the drawing state synchronized without requiring an explicit refresh.
        """
        self.OnPaint(None)

    def OnSize(self, event):
        """
        Handle a resize event for the toolbar canvas.

        Args:
            event: Tkinter resize event object.
        """
        self.OnPaint(event)

    def DoSetSize(self, x, y, width, height, sizeFlags=None):
        """
        Set the toolbar geometry explicitly.

        Args:
            x: Left coordinate.
            y: Top coordinate.
            width: Width in pixels.
            height: Height in pixels.
            sizeFlags: Additional sizing flags ignored by the Tk port.
        """
        self.place(x=x, y=y, width=width, height=height)

    def OnIdle(self, event):
        """
        Handle idle processing for the toolbar.

        Args:
            event: Tkinter idle event.
        """
        self.DoIdleUpdate()

    def DoGetBestSize(self):
        """
        Return a preferred default size for the toolbar.

        Returns:
            Tuple (width, height) representing the default preferred size.
        """
        if self._orientation == AUI_TBTOOL_VERT_CLOCKWISE:
            return (32, max(32, len(self._items) * 28))
        return (max(32, sum(max(28, self._art.GetToolSize(self._canvas, self, i)[0]) for i in self._items)), 32)

    def OnPaint(self, event=None):
        """Calcule et dessine la disposition, y compris les outils débordants."""
        if not hasattr(self, "_canvas") or not self._canvas.winfo_exists():
            return
        self._canvas.delete("all")
        horizontal = self._orientation != AUI_TBTOOL_VERT_CLOCKWISE
        cw = max(1, self._canvas.winfo_width())
        ch = max(1, self._canvas.winfo_height())
        left, right, top, bottom = self._margins
        pad = max(0, int(self._border_padding))
        avail_w, avail_h = max(1, cw-left-right-2*pad), max(1, ch-top-bottom-2*pad)
        overflow_enabled = bool(self._agwStyle & AUI_TB_OVERFLOW) and self._overflow_visible
        overflow_size = max(16, self._art.GetElementSize(AUI_TBART_OVERFLOW_SIZE)) if overflow_enabled else 0
        primary_limit = (avail_w if horizontal else avail_h) - overflow_size
        primary_limit = max(0, primary_limit)
        metrics=[]
        fixed=0
        stretch_total=0
        for item in self._items:
            kind=item.GetKind()
            if kind == ITEM_SPACER:
                amount=max(0, int(item.GetSpacerPixels()))
                prop=max(0, int(item.GetProportion()))
                metrics.append((item, amount, 1, prop))
                fixed += amount
                stretch_total += prop
            elif kind == ITEM_SEPARATOR:
                amount=max(1, int(self._art.GetElementSize(AUI_TBART_SEPARATOR_SIZE)))
                metrics.append((item, amount, 1, 0)); fixed += amount
            else:
                try: tw, th = self._art.GetToolSize(self._canvas, self, item)
                except Exception: tw, th = (28, 26)
                amount=max(1, int(tw if horizontal else th))
                cross=max(1, int(th if horizontal else tw))
                metrics.append((item, amount, cross, 0)); fixed += amount
        gaps=max(0, len(metrics)-1)*max(0,int(self._tool_separation))
        required=fixed+gaps
        # When constrained, move trailing items to overflow; preserve separators only when useful.
        hidden=[]
        if overflow_enabled and required > primary_limit:
            keep=[]; used=0
            for item, amount, cross, prop in metrics:
                cost=amount+(self._tool_separation if keep else 0)
                if used+cost <= primary_limit:
                    keep.append((item,amount,cross,prop)); used+=cost
                else:
                    hidden.append(item)
            metrics=keep
        else:
            hidden=[]
        self._overflow_items = list(self._overflow_prepend or []) + hidden + list(self._overflow_append or [])
        # Distribute stretch spacers over remaining room.
        used=sum(m[1] for m in metrics)+max(0,len(metrics)-1)*max(0,int(self._tool_separation))
        extra=max(0, primary_limit-used)
        if stretch_total:
            metrics=[(it, amount+(extra*prop//stretch_total if prop else 0), cross, prop)
                     for it,amount,cross,prop in metrics]
        x=left+pad; y=top+pad
        cross_extent=(avail_h if horizontal else avail_w)
        for item, amount, cross, prop in metrics:
            if horizontal:
                rect=(x,y,amount,cross_extent)
            else:
                rect=(x,y,cross_extent,amount)
            item.rect=rect
            kind=item.GetKind()
            if kind == ITEM_SEPARATOR:
                self._art.DrawSeparator(self._canvas,self,rect)
            elif kind == ITEM_SPACER:
                pass
            elif kind == ITEM_CONTROL:
                control=item.GetWindow()
                if control is not None:
                    try:
                        if str(control.master) == str(self._canvas) or str(control.master) == str(self):
                            if str(control.master) == str(self._canvas): control.place(x=rect[0],y=rect[1],width=rect[2],height=rect[3])
                    except (tk.TclError, AttributeError): pass
            elif kind == ITEM_LABEL:
                self._canvas.create_text(x+4,y+cross_extent//2,text=item.GetLabel(),anchor="w")
            else:
                if item is self._hover_item: item.SetState(item.GetState())
                if item.HasDropDown(): self._art.DrawDropDownButton(self._canvas,self,item,rect)
                else: self._art.DrawButton(self._canvas,self,item,rect)
            x += amount + max(0,int(self._tool_separation)) if horizontal else 0
            y += amount + max(0,int(self._tool_separation)) if not horizontal else 0
        self._overflow_rect=(0,0,0,0)
        if self._overflow_items:
            if horizontal:
                rect=(max(left+pad,cw-right-pad-overflow_size),top+pad,overflow_size,avail_h)
            else:
                rect=(left+pad,max(top+pad,ch-bottom-pad-overflow_size),avail_w,overflow_size)
            self._overflow_rect=rect
            self._art.DrawOverflowButton(self._canvas,self,rect, bool(self._hover_item is None and self._pressed_item is None))


    def OnEraseBackground(self, event):
        """
        No-op background erase handler.

        Tkinter canvas painting is handled directly by OnPaint, so background
        erasing is intentionally skipped.
        """
        pass

    def ShowDropDown(self, items):
        """Affiche les éléments fournis dans une fenêtre popup AUI.

        La position est calculée sous la barre d'outils, puis ajustée pour
        maintenir la fenêtre dans les limites de l'écran.
        """
        items = list(items or ())
        if not items:
            return None
        parent = self.winfo_toplevel()
        if self._popup is None or not self._popup.winfo_exists():
            self._popup = AuiToolBarPopup(parent)
        self._popup.UpdateItems(self, items)
        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()
        width = self._popup.winfo_reqwidth()
        height = self._popup.winfo_reqheight()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        if x + width > screen_w:
            x = max(0, screen_w - width)
        if y + height > screen_h:
            y = max(0, self.winfo_rooty() - height)
        self._popup.geometry("+%d+%d" % (x, y))
        self._popup.deiconify()
        self._popup.lift()
        self._popup.focus_force()
        return None

    def OnLeftDown(self, event):
        self._pressed_item = self.FindToolForPosition(event.x, event.y)
        if self._pressed_item is None and self._point_in_rect(event.x,event.y,self._overflow_rect):
            self._pressed_item = "__overflow__"

    @staticmethod
    def _point_in_rect(x, y, rect):
        rx, ry, rw, rh = rect
        return rw > 0 and rh > 0 and rx <= x < rx+rw and ry <= y < ry+rh

    def OnLeftUp(self, event):
        pressed, self._pressed_item = self._pressed_item, None
        if pressed == "__overflow__":
            self.ShowDropDown(self._overflow_items)
            return
        item=self.FindToolForPosition(event.x,event.y)
        if item is None or item is not pressed or not item.IsActive():
            return
        if item.HasDropDown():
            self.ShowDropDown([item])
            return
        kind=item.GetKind()
        if kind in (ITEM_CHECK, ITEM_RADIO):
            if kind == ITEM_RADIO:
                for candidate in self._items:
                    if candidate.GetKind()==ITEM_RADIO:
                        candidate.SetState(candidate is item)
            else:
                item.SetState(not bool(item.GetState()))
        self._dispatch_tool(item)
        self.Refresh()

    def _dispatch_tool(self, item):
        """Applique l'état puis appelle la cible Python déclarée par AddTool."""
        target=getattr(item,"target",None)
        if callable(target):
            try: target(item)
            except TypeError: target()
        elif target is not None:
            handler=getattr(target,"OnTool",None) or getattr(target,"on_tool",None)
            if callable(handler):
                try: handler(item)
                except TypeError: handler(item.GetId())
            elif callable(getattr(target,"ProcessEvent",None)):
                target.ProcessEvent(item)


    def OnRightDown(self, event):
        """
        Handle a right mouse-button press.

        Args:
            event: Tkinter mouse event.
        """
        pass

    def OnRightUp(self, event):
        """
        Handle a right mouse-button release.

        Args:
            event: Tkinter mouse event.
        """
        pass

    def OnMiddleDown(self, event):
        """
        Handle a middle mouse-button press.

        Args:
            event: Tkinter mouse event.
        """
        pass

    def OnMiddleUp(self, event):
        """
        Handle a middle mouse-button release.

        Args:
            event: Tkinter mouse event.
        """
        pass

    def OnMotion(self, event):
        """
        Handle mouse movement within the toolbar.

        Args:
            event: Tkinter mouse motion event.
        """
        self._hover_item = self.FindToolForPosition(event.x, event.y)

    def OnLeaveWindow(self, event):
        """
        Clear hover state when the cursor leaves the toolbar.

        Args:
            event: Tkinter leave event.
        """
        self._hover_item = None

    def OnSetCursor(self, event):
        """
        Hook for cursor handling.

        Currently unimplemented.
        """
        pass

    def OnCustomRender(self, dc, item, rect):
        """
        Hook for custom drawing of a toolbar item.

        Args:
            dc: Rendering context (unused in Tk port).
            item: Toolbar item being rendered.
            rect: Bounding rectangle for the item.
        """
        pass

    def IsPaneMinimized(self):
        """
        Return whether the toolbar is currently minimized as a pane.

        Returns:
            False in the current implementation.
        """
        return False

    def StartPreviewTimer(self):
        """
        Start any preview-timer logic for UI animations.

        This is currently not implemented.
        """
        pass

    def StopPreviewTimer(self):
        """
        Stop any preview-timer logic for UI animations.

        This is currently not implemented.
        """
        pass
