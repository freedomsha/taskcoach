"""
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

Info-bulles Tkinter de Task Coach (sans dépendance à wxPython).

ToolTipMixin reçoit des coordonnées locales du widget survolé dans
OnBeforeShowToolTip; ShowTip, DoShowTip et ToolTipBase.Show utilisent des
coordonnées écran. SimpleToolTip accepte les sections historiques
``(identifiant d'icône ou image, lignes)`` et les chaînes de texte.
Toutes les opérations Tk doivent être exécutées dans le thread graphique.
"""

import logging
import textwrap
import tkinter as tk
from tkinter import font as tkfont

log = logging.getLogger(__name__)

__all__ = ["ToolTipBase", "SimpleToolTip", "ToolTipMixin"]


def _screen_bounds(widget):
    """Retourne les limites du bureau virtuel exposées par Tk (en pixels).

    Tk ne fournit pas une API portable pour les zones utiles de chaque écran.
    En particulier, les panneaux du bureau peuvent occuper une partie de ces
    limites. Le gestionnaire de fenêtres conserve le dernier mot.
    """
    x, y = widget.winfo_vrootx(), widget.winfo_vrooty()
    w = widget.winfo_vrootwidth() or widget.winfo_screenwidth()
    h = widget.winfo_vrootheight() or widget.winfo_screenheight()
    return x, y, max(1, w), max(1, h)


def _exists(widget):
    """Indique si un widget Tk est encore utilisable."""
    try:
        return widget is not None and bool(widget.winfo_exists())
    except tk.TclError:
        return False


class ToolTipBase(tk.Toplevel):
    """Fenêtre flottante, non décorée, sans prise de focus ni grab."""

    def __init__(self, parent=None, **kwargs):
        """Crée une fenêtre initialement masquée, appartenant à son parent."""
        super().__init__(parent, **kwargs)
        self.withdraw()
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass  # Option non disponible sur certains gestionnaires.
        self.configure(background="#ffffe0", takefocus=False)
        # Le tag Toplevel reçoit également les événements de ses enfants.
        self.bind("<Motion>", self._on_tip_motion, add="+")

    def _on_tip_motion(self, event=None):
        """Masque une info-bulle qui intercepte le déplacement du pointeur."""
        self.Hide()

    def Show(self, x, y, width=None, height=None, show=True):
        """Affiche aux coordonnées écran, ou masque si ``show`` est faux.

        Les dimensions sont facultatives. La taille et la position sont
        limitées au bureau virtuel; le placement multi-écran précis dépend de Tk.
        """
        if not _exists(self):
            return
        if not show:
            self.Hide()
            return
        self.update_idletasks()
        if not _exists(self):
            return
        width = self.winfo_reqwidth() if width is None else int(width)
        height = self.winfo_reqheight() if height is None else int(height)
        left, top, sw, sh = _screen_bounds(self)
        width, height = max(1, min(width, sw)), max(1, min(height, sh))
        x = max(left, min(int(x), left + sw - width))
        y = max(top, min(int(y), top + sh - height))
        # Le '+' force un décalage depuis l'origine, même si x/y sont négatifs.
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.deiconify()
        self.lift()

    def Hide(self):
        """Masque sans détruire; la fenêtre peut être réutilisée."""
        if _exists(self):
            self.withdraw()


class SimpleToolTip(ToolTipBase):
    """Affiche des sections de texte séparées, avec des icônes facultatives.

    Une icône peut être une PhotoImage/ImageTk.PhotoImage, un nom d'image Tcl,
    un identifiant du catalogue Task Coach, ou None. Un fournisseur personnalisé
    ``icon_provider(name)`` peut être injecté; sinon getIcon est chargé à la
    demande pour éviter les dépendances circulaires au démarrage.
    """

    def __init__(self, parent=None, data=None, *, icon_provider=None,
                 max_width=None, wrap_chars=78, **kwargs):
        """Initialise le canevas, la police et les paramètres de présentation.

        max_width est une largeur maximale en pixels (None : écran); wrap_chars
        conserve la limite historique en caractères, en plus de la limite réelle.
        """
        wrap_chars = max(1, int(wrap_chars))
        max_width = None if max_width is None else max(1, int(max_width))
        super().__init__(parent, **kwargs)
        self.data = []
        self._images = []
        self._icon_provider = icon_provider
        self._max_width = max_width
        self._wrap_chars = wrap_chars
        self._padding = 4
        self._section_gap = 3
        self._icon_gap = 7
        self._font = tkfont.nametofont("TkDefaultFont", root=self)
        self._text_colour = "#000000"
        self._background = "#ffffe0"
        self._border_colour = self._text_colour
        self._canvas = tk.Canvas(self, highlightthickness=0, bd=0,
                                 background=self._background, takefocus=False)
        self._canvas.pack(fill="both", expand=True)
        self._canvas.bind("<Configure>", self.OnPaint, add="+")
        self.SetData(data)

    def _image_size(self, image):
        """Lit les dimensions réelles d'une image dans cet interpréteur Tcl."""
        if image is None:
            return 0, 0
        try:
            if getattr(image, "tk", self.tk) is not self.tk:
                return 0, 0
            return (int(self.tk.call("image", "width", str(image))),
                    int(self.tk.call("image", "height", str(image))))
        except tk.TclError:
            return 0, 0

    def _resolve_icon(self, icon):
        """Résout une image Tk ou un identifiant métier; sinon omet l'icône."""
        if icon is None or icon == "":
            return None
        if all(self._image_size(icon)):
            return icon
        if isinstance(icon, str):
            try:
                provider = self._icon_provider
                if provider is None:
                    from taskcoachlib.guitk.artprovidertk import getIcon
                    provider = getIcon
                image = provider(icon)
                if all(self._image_size(image)):
                    return image
            except Exception:
                # Une icône absente ne doit jamais empêcher la lecture du texte.
                log.debug("Impossible de charger l'icône d'info-bulle %r", icon,
                          exc_info=True)
        return None

    def _width_limit(self):
        """Calcule la largeur disponible pour le contenu, bordure comprise."""
        limit = max(1, _screen_bounds(self)[2] - 10)
        return min(limit, self._max_width) if self._max_width else limit

    def _wrap_pixels(self, line, limit):
        """Découpe une ligne selon la largeur réelle de la police.

        Préfère une coupure sur un espace, mais coupe aussi les mots/URL longs.
        Une lettre plus large que la limite est conservée pour garantir l'avancée.
        """
        if not line:
            return [""]
        result = []
        while line:
            if self._font.measure(line) <= limit:
                result.append(line)
                break
            lo, hi = 1, len(line)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if self._font.measure(line[:mid]) <= limit:
                    lo = mid
                else:
                    hi = mid - 1
            split = line.rfind(" ", 0, lo + 1)
            cut = split if split > 0 else lo
            result.append(line[:cut])
            line = line[cut:].lstrip(" ")
        return result

    def _wrapLongLines(self, data):
        """Normalise les sections et conserve les sauts de ligne explicites."""
        if data is None:
            return []
        if isinstance(data, str):
            data = [(None, data)]
        wrapper = textwrap.TextWrapper(width=self._wrap_chars,
                                       break_long_words=True,
                                       break_on_hyphens=False)
        result = []
        for icon, lines in data:
            if lines is None:
                lines = []
            elif isinstance(lines, str):
                lines = [lines]
            # Ne garde aucune section totalement vide, comme dans le rendu wx.
            lines = [str(line) if line is not None else "" for line in lines]
            if not any(lines):
                continue
            image = self._resolve_icon(icon)
            iw, _ = self._image_size(image)
            # Une icône hors format ne doit pas prendre toute la place du texte.
            if iw and iw + self._icon_gap + 2 * self._padding + 2 + self._font.measure("M") > self._width_limit():
                image, iw = None, 0
            reserve = iw + self._icon_gap if iw else 0
            limit = max(1, self._width_limit() - 2 * self._padding - reserve - 2)
            wrapped = []
            for line in lines:
                for paragraph in line.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
                    for part in wrapper.wrap(paragraph) or [""]:
                        wrapped.extend(self._wrap_pixels(part, limit))
            result.append((image, wrapped))
        return result

    def SetData(self, data):
        """Remplace les sections, conserve les références d'images et redessine."""
        sections = self._wrapLongLines(data)
        self.data = sections
        self._images = [image for image, _ in sections if image is not None]
        width, height = self._calculateSize()
        self._canvas.configure(width=width, height=height)
        self.geometry(f"{width}x{height}")
        self._redraw(width, height)

    def _calculateLineSize(self, line):
        """Mesure une ligne avec la police effective du canevas."""
        return self._font.measure(line), self._font.metrics("linespace")

    def _calculateSectionSize(self, section_index):
        """Mesure texte, image et espace avant une section non initiale."""
        image, lines = self.data[section_index]
        iw, ih = self._image_size(image)
        width = max((self._calculateLineSize(line)[0] for line in lines), default=0)
        height = len(lines) * (self._font.metrics("linespace") + 1)
        if iw:
            width += iw + self._icon_gap
        return width, max(height, ih) + (self._section_gap if section_index else 0)

    def _calculateSize(self):
        """Calcule la taille requise, limitée au bureau disponible."""
        sizes = [self._calculateSectionSize(i) for i in range(len(self.data))]
        width = max((w for w, _ in sizes), default=0) + 2 * self._padding + 2
        height = sum(h for _, h in sizes) + 2 * self._padding
        return min(width, self._width_limit()), min(height, max(1, _screen_bounds(self)[3] - 10))

    def _redraw(self, width=None, height=None):
        """Dessine le contenu et signale une troncature verticale par une ellipse."""
        if width is None or height is None:
            width, height = self._calculateSize()
        c = self._canvas
        c.delete("all")
        p = self._padding
        line_height = self._font.metrics("linespace") + 1
        full_height = sum(self._calculateSectionSize(i)[1] for i in range(len(self.data))) + 2 * p
        truncated = full_height > height
        bottom = height - p - (line_height if truncated else 0)
        y = p
        for i, (image, lines) in enumerate(self.data):
            if y >= bottom:
                break
            if i:
                c.create_line(p, y + 1, width - p, y + 1, fill=self._text_colour)
                y += self._section_gap
            iw, ih = self._image_size(image)
            x, top = p, y
            if iw and ih:
                # Ne dessine pas une image qui couvrirait l'indicateur de fin.
                if y + ih <= bottom:
                    c.create_image(x, y, image=image, anchor="nw")
                x += iw + self._icon_gap
            for line in lines:
                if y + line_height > bottom:
                    break
                c.create_text(x, y, text=line, anchor="nw", font=self._font,
                              fill=self._text_colour)
                y += line_height
            if iw:
                c.create_line(x - 3, top, x - 3, min(bottom, max(y, top + ih)),
                              fill=self._text_colour)
            # Le prochain séparateur doit suivre la plus haute des deux zones.
            y = top + max(len(lines) * line_height, ih)
        if truncated and height >= line_height + 2 * p:
            c.create_text(p, height - p - line_height, text="…", anchor="nw",
                          font=self._font, fill=self._text_colour)
        c.create_rectangle(0, 0, max(0, width - 1), max(0, height - 1),
                           outline=self._border_colour)

    def OnPaint(self, event=None):
        """Redessine lors d'un redimensionnement ou d'un appel explicite."""
        if event is not None and event.widget is self._canvas:
            self._redraw(event.width, event.height)
        else:
            self._redraw()


class ToolTipMixin:
    """Gère une info-bulle différée pour un widget ou un composant graphique.

    Deux modes sont acceptés : héritage coopératif avant le widget Tk, ou
    initialisation explicite après sa construction. Par défaut, le widget
    survolé est self (et non son conteneur). Pour un composant composite,
    passer ``tooltipWidget=canvas``; en composition, ``parent`` est la cible.

    OnBeforeShowToolTip(x, y) reçoit des coordonnées locales à cette cible
    (ou écran si tooltipCoordinates='screen'). Le mixin conserve la dernière
    fenêtre retournée pour permettre sa réutilisation et détruit celle qu'il
    remplace. Une fenêtre retournée est donc réservée à ce gestionnaire.
    """

    def __init__(self, parent=None, *args, **kwargs):
        """Initialise le widget si nécessaire, puis installe le survol une fois.

        Options : tooltipsEnabled (True), tooltipDelay/delay (200 ms),
        tooltipWidget (cible), tooltipCoordinates ('local' ou 'screen').
        En mode explicite, les autres arguments appartiennent déjà au widget.
        """
        if getattr(self, "_tooltip_initialized", False):
            return
        delay = kwargs.pop("tooltipDelay", kwargs.pop("delay", 200))
        enabled = kwargs.pop("tooltipsEnabled", True)
        target = kwargs.pop("tooltipWidget", None)
        coordinates = kwargs.pop("tooltipCoordinates", "local")
        if coordinates not in ("local", "screen"):
            raise ValueError("tooltipCoordinates doit être 'local' ou 'screen'")
        delay = max(0, int(delay))
        # Dans le MRO coopératif, le widget n'a pas encore son chemin Tcl.
        if isinstance(self, tk.Misc) and not getattr(self, "_w", None):
            super().__init__(parent, *args, **kwargs)
        if target is None:
            target = self if isinstance(self, tk.Misc) else parent
        if not isinstance(target, tk.Misc) or not _exists(target):
            raise TypeError("ToolTipMixin nécessite un widget Tkinter initialisé")
        self._tooltip_widget = target
        self._tooltip_initialized = True
        self._tooltip_enabled = bool(enabled)
        self._tooltip_delay = delay
        self._tooltip_coordinates = coordinates
        self._tooltip_after_id = None
        self._tooltip = None
        self._tooltip_position = None
        self._tooltip_menu = None
        self._tooltip_generation = 0
        # Tag privé : même sous Python < 3.13, le démontage ne supprime pas
        # les autres callbacks du widget, contrairement à unbind(sequence).
        self._tooltip_tag = f"TaskCoachToolTip_{id(self)}"
        self._tooltip_bindings = {}
        target.bindtags((self._tooltip_tag,) + target.bindtags())
        for sequence, callback in (
            ("<Enter>", self._on_tooltip_motion),
            ("<Motion>", self._on_tooltip_motion),
            ("<Leave>", self._on_tooltip_leave),
            ("<ButtonPress>", self._on_tooltip_leave),
            ("<MouseWheel>", self._on_tooltip_leave),
            ("<KeyPress>", self._on_tooltip_leave),
            ("<Unmap>", self._on_tooltip_leave),
            ("<Destroy>", self._on_tooltip_destroy),
        ):
            log.info("ToolTipMixin.__init__ : appel de bind_class avec le tag %s, la sequence %s et le callback %s.", self._tooltip_tag, sequence, callback)
            self._tooltip_bindings[sequence] = target.bind_class(self._tooltip_tag, sequence, callback)
        log.info("ToolTipMixin.__init__ : Initialisation terminée !")

    def SetToolTipsEnabled(self, enabled):
        """Active le survol, ou annule immédiatement le timer et l'affichage."""
        self._tooltip_enabled = bool(enabled)
        if not enabled:
            self.HideTip()

    def SetToolTipDelay(self, delay):
        """Change le délai en millisecondes et annule le survol en cours."""
        self._tooltip_delay = max(0, int(delay))
        self.HideTip()

    def PopupMenu(self, menu, x=None, y=None):
        """Masque l'info-bulle et poste un menu aux coordonnées écran fournies.

        Par défaut, le menu est posté sous la souris. Si la classe suivante
        propose PopupMenu et qu'aucune position n'est passée, elle est utilisée.
        """
        self.HideTip()
        self._tooltip_menu = menu
        delegate = getattr(super(), "PopupMenu", None)
        if callable(delegate) and x is None and y is None:
            return delegate(menu)
        widget = self._tooltip_widget
        px, py = widget.winfo_pointerxy()
        return menu.post(px if x is None else x, py if y is None else y)

    def _menu_is_open(self):
        """Empêche l'affichage tant que le dernier menu contextuel est visible."""
        menu = self._tooltip_menu
        if _exists(menu) and menu.winfo_ismapped():
            return True
        self._tooltip_menu = None
        return False

    def ShowTip(self, x, y):
        """Affiche la fenêtre courante à la position écran indiquée."""
        if not self._tooltip_enabled or self._menu_is_open() or not _exists(self._tooltip):
            return
        self._tooltip.Show(x, y)

    def DoShowTip(self, x, y, tip):
        """Adopte et affiche le popup; détruit l'ancienne fenêtre si différente."""
        self._cancel_tooltip_timer()
        if tip is not self._tooltip:
            previous, self._tooltip = self._tooltip, tip
            if _exists(previous):
                previous.destroy()
        if _exists(tip):
            if self._tooltip_enabled and not self._menu_is_open():
                self.ShowTip(x, y)
            else:
                tip.Hide()

    def HideTip(self):
        """Annule le timer et masque la fenêtre courante sans la perdre."""
        self._cancel_tooltip_timer()
        if _exists(getattr(self, "_tooltip", None)):
            self._tooltip.Hide()

    def OnBeforeShowToolTip(self, x, y):
        """Retourne un ToolTipBase ou None pour le point survolé.

        À redéfinir : x et y sont locaux au widget cible par défaut. La fenêtre
        est construite après le délai, et non à chaque mouvement de souris.
        """
        raise NotImplementedError

    def _cancel_tooltip_timer(self):
        """Annule le callback after et invalide toute préparation en cours."""
        self._tooltip_generation = getattr(self, "_tooltip_generation", 0) + 1
        after_id = getattr(self, "_tooltip_after_id", None)
        self._tooltip_after_id = None
        if after_id is not None:
            try:
                self._tooltip_widget.after_cancel(after_id)
            except tk.TclError:
                pass

    def _on_tooltip_motion(self, event):
        """Redémarre le délai au moindre mouvement, sans créer de fenêtre."""
        self.HideTip()
        if not self._tooltip_enabled or self._menu_is_open():
            return
        self._tooltip_position = (event.x_root, event.y_root)
        self._tooltip_after_id = self._tooltip_widget.after(self._tooltip_delay, self._on_tooltip_timer)

    def _on_tooltip_leave(self, event=None):
        """Annule le survol lors d'une sortie, d'un clic ou d'un défilement."""
        self.HideTip()
        self._tooltip_position = None

    def _on_tooltip_timer(self):
        """Résout le contenu sous le vrai pointeur et affiche hors du pointeur."""
        self._tooltip_after_id = None
        widget = self._tooltip_widget
        if not self._tooltip_enabled or not _exists(widget) or self._menu_is_open():
            return
        if not widget.winfo_viewable() or self._tooltip_position is None:
            return
        sx, sy = self._tooltip_position
        x, y = sx - widget.winfo_rootx(), sy - widget.winfo_rooty()
        if not (0 <= x < widget.winfo_width() and 0 <= y < widget.winfo_height()):
            return
        # Un menu, une autre fenêtre ou un déplacement pendant le délai peut
        # rendre le point obsolète, même sans notification de sortie.
        if widget.winfo_pointerxy() != (sx, sy) or widget.winfo_containing(sx, sy) is not widget:
            return
        generation = self._tooltip_generation
        coords = (sx, sy) if self._tooltip_coordinates == "screen" else (x, y)
        tip = self.OnBeforeShowToolTip(*coords)
        if tip is None:
            return
        if not isinstance(tip, ToolTipBase):
            raise TypeError("OnBeforeShowToolTip doit retourner ToolTipBase ou None")
        if generation != self._tooltip_generation or not _exists(widget):
            if tip is not self._tooltip and _exists(tip):
                tip.destroy()
            return
        if not _exists(tip):
            return
        tip.update_idletasks()
        if generation != self._tooltip_generation or not _exists(widget) or not _exists(tip):
            if tip is not self._tooltip and _exists(tip):
                tip.destroy()
            return
        left, top, sw, sh = _screen_bounds(widget)
        width, height = tip.winfo_reqwidth(), tip.winfo_reqheight()
        px, py = sx + 20, sy + 10
        if px + width > left + sw and sx - width - 10 >= left:
            px = sx - width - 10
        if py + height > top + sh and sy - height - 10 >= top:
            py = sy - height - 10
        self.DoShowTip(px, py, tip)

    def _on_tooltip_destroy(self, event):
        """Nettoie lors de la destruction de la cible, quel que soit le MRO."""
        if event.widget is self._tooltip_widget:
            self.detach_tooltip()

    def detach_tooltip(self):
        """Désinstalle uniquement ce gestionnaire, sans détruire le widget."""
        if not getattr(self, "_tooltip_initialized", False):
            return
        self._tooltip_initialized = False
        self._tooltip_enabled = False
        self._cancel_tooltip_timer()
        widget = self._tooltip_widget
        tip, self._tooltip = self._tooltip, None
        if _exists(tip):
            tip.destroy()
        self._tooltip_menu = None
        self._tooltip_position = None
        if _exists(widget):
            widget.bindtags(tuple(tag for tag in widget.bindtags() if tag != self._tooltip_tag))
        # bind_class enregistre les commandes Python sur la racine Tk.
        root = widget._root()
        for sequence, funcid in self._tooltip_bindings.items():
            try:
                widget.unbind_class(self._tooltip_tag, sequence)
                if funcid:
                    root.deletecommand(funcid)
            except tk.TclError:
                pass
        self._tooltip_bindings.clear()

    def destroy(self):
        """Nettoie et poursuit la destruction normale du widget si applicable."""
        self.detach_tooltip()
        delegate = getattr(super(), "destroy", None)
        if callable(delegate):
            return delegate()
