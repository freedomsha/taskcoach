"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.
"""

import inspect
import logging
import re
import tkinter as tk
from tkinter import messagebox, ttk
import uuid
import weakref

from taskcoachlib.i18n import _
from taskcoachlib.guitk import artprovidertk

log = logging.getLogger(__name__)


class _MenuCommandRegistry:
    """Rafraîchit les commandes d'un menu lors de son ouverture.

    Un seul postcommand par menu, y compris les menus dynamiques. Un
    postcommand préexistant est appelé avant le rafraîchissement. Les
    références faibles évitent de retenir les commandes des menus reconstruits.
    """

    def __init__(self, menu):
        self.menu = menu
        self.commands = weakref.WeakValueDictionary()
        self.previous = ""
        self.callback = ""
        menu.bind("<Destroy>", self.destroyed, add="+")

    def register(self, command):
        self.commands[id(command)] = command
        current = str(self.menu.cget("postcommand"))
        if current != self.callback or not self.callback:
            # Réinstalle le wrapper si un menu dynamique a remplacé le hook.
            self.previous = current
            if not self.callback:
                self.callback = self.menu.register(self.refresh)
            self.menu.configure(postcommand=self.callback)

    def refresh(self):
        if self.previous:
            self.menu.tk.eval(self.previous)
        for key, command in list(self.commands.items()):
            if command.menuIndices(self.menu):
                command._refresh_once()
            else:
                self.commands.pop(key, None)

    def destroyed(self, event):
        if event.widget is self.menu:
            for command in list(self.commands.values()):
                command._on_attachment_destroyed(event)
            self.commands.clear()


class UICommand:
    """Action commune aux menus et barres d'outils de Task Coach.

    Les sous-classes spécialisent doCommand(event=None), enabled(event=None)
    et, si nécessaire, onUpdateUI(event=None). Les mixins utilisent super().
    Une commande peut être représentée par plusieurs entrées ou widgets.
    Les accès à Tk doivent se faire dans le thread de l'interface graphique.
    """

    UPDATE_INTERVAL = 500

    def __init__(self, menuText="", helpText="", bitmap="", kind="normal",
                 id=None, bitmap2=None, is_checked=False, *args, **kwargs):
        """Initialise les métadonnées sans créer de nouvelle racine Tk."""
        super().__init__()
        menuText = menuText or f"<{_('None')}>"
        self.menuText = menuText if "&" in menuText else f"&{menuText}"
        self.helpText = helpText
        self.bitmap = bitmap
        self.bitmap2 = bitmap2
        self.kind = kind
        self.id = str(uuid.uuid4()) if id is None else id
        self._kwargs = kwargs
        self._is_checked = bool(is_checked)
        self._mainWindow = None
        self.app = self.mainWindow()
        self.toolbar = None
        self.menuItems = []  # API historique : couples (menu, index).
        self._menu_refs = []  # (menu, option d'identité Tcl, valeur).
        self._menu_images = {}
        self._tool_widgets = []
        self._tool_parents = {}
        self._widget = None
        self._after_id = None
        self._after_owner = None
        self._refreshing = False
        self._refresh_error = None
        self._enabled_error = None
        self._bindings = []
        self._activating = False
        if self.kind == "checkbutton" and not isinstance(
            getattr(self, "_variable", None), tk.Variable
        ):
            master = self.app if isinstance(self.app, tk.Misc) else tk._default_root
            if master is not None:
                self._variable = tk.BooleanVar(master=master, value=self._is_checked)
            else:
                self._variable = None

    def __eq__(self, other):
        """Compare les instances, pas leurs libellés ni leurs identifiants."""
        return self is other

    __hash__ = object.__hash__

    def uniqueName(self):
        """Nom de classe utilisé notamment dans les perspectives de toolbar."""
        return type(self).__name__

    @staticmethod
    def _exists(widget):
        """Teste si un objet Tk est encore utilisable."""
        try:
            return widget is not None and bool(widget.winfo_exists())
        except (tk.TclError, AttributeError, RuntimeError):
            return False

    @staticmethod
    def _parse_label(text):
        """Convertit les mnémoniques wx (&, &&) en libellé et underline Tk."""
        label = []
        underline = -1
        i = 0
        while i < len(text):
            if text[i] == "&" and i + 1 < len(text):
                if text[i + 1] == "&":
                    label.append("&")
                    i += 2
                    continue
                if underline == -1:
                    underline = len(label)
                    i += 1
                    continue
            label.append(text[i])
            i += 1
        return "".join(label), underline

    def _menu_options(self):
        """Retourne les options de texte communes à une entrée Tk."""
        raw, _, embedded = str(self.getMenuText()).partition("\t")
        label, underline = self._parse_label(raw)
        accelerator = getattr(self, "accelerator", None) or embedded.strip()
        return dict(label=label, underline=underline, accelerator=accelerator or "")

    def _ensure_variable(self, master):
        """Réutilise la variable fournie par la sous-classe ou la crée."""
        variable = getattr(self, "_variable", None)
        if isinstance(variable, tk.Variable):
            if variable._tk is not master.tk:
                raise ValueError("UICommand variable belongs to another Tk interpreter")
            return variable
        if self.kind == "checkbutton":
            self._variable = tk.BooleanVar(master=master, value=self._is_checked)
        elif self.kind == "radiobutton":
            if not hasattr(self, "value") or self.value is None:
                raise ValueError("A radio command requires a value")
            initial = str(self.value) if self._is_checked else ""
            self._variable = tk.StringVar(master=master, value=initial)
        else:
            return None
        return self._variable

    def _isMenuItemChecked(self, event=None):
        """État courant de la variable d'une commande check/radio."""
        variable = getattr(self, "_variable", None)
        if variable is None:
            return self._is_checked
        if self.kind == "radiobutton":
            return str(variable.get()) == str(self.value)
        return bool(variable._tk.getboolean(variable.get()))

    def _safe_enabled(self, event=None):
        """Désactive une commande en erreur, sans masquer le diagnostic."""
        try:
            result = bool(self.enabled(event))
        except Exception as exc:
            error = (type(exc), str(exc))
            if error != self._enabled_error:
                log.exception("enabled() failed for %s", self.uniqueName())
            self._enabled_error = error
            return False
        self._enabled_error = None
        return result

    def _entry_indices(self, menu, option, token):
        """Recherche une entrée par identité Tcl, indépendamment de son texte."""
        if not self._exists(menu):
            return []
        end = menu.index(tk.END)
        result = []
        for index in range(int(end) + 1 if end is not None else 0):
            try:
                if str(menu.entrycget(index, option)) == token:
                    result.append(index)
            except tk.TclError:  # Séparateur, tearoff, ou type incompatible.
                continue
        return result

    def _live_menu_entries(self):
        """Recalcule les index et oublie les entrées supprimées ou détruites."""
        live, refs, used = [], [], set()
        for menu, option, token in self._menu_refs:
            try:
                indices = self._entry_indices(menu, option, token)
            except tk.TclError:
                continue
            for index in indices:
                key = (str(menu), index)
                if key not in used:
                    used.add(key)
                    refs.append((menu, option, token))
                    live.append((menu, index))
                    break
        self._menu_refs[:] = refs
        self.menuItems[:] = live
        self._menu_images = {key: image for key, image in self._menu_images.items()
                             if key in refs}
        return live

    def menuIndices(self, menu):
        """Index actuels des entrées de cette commande dans le menu donné."""
        return [index for owner, index in self._live_menu_entries() if owner is menu]

    def addToMenu(self, menu, window, position=None):
        """Ajoute ou insère une commande, renvoie son index Tk réel."""
        if not isinstance(menu, tk.Menu):
            raise TypeError("addToMenu requires a tkinter.Menu")
        if window is not None and self._mainWindow is None:
            self.setMainWindow(window)
        options = self._menu_options()
        options["state"] = tk.NORMAL if self._safe_enabled() else tk.DISABLED
        submenu_factory = getattr(self, "getMenu", None)
        if callable(submenu_factory):
            submenu = submenu_factory()
            if not isinstance(submenu, tk.Menu):
                raise TypeError("getMenu() must return a tkinter.Menu")
            kind = "cascade"
            options.pop("accelerator", None)
            options["menu"] = submenu
            identity_option = "menu"
        else:
            kind = {"normal": "command", "checkbutton": "checkbutton",
                    "radiobutton": "radiobutton"}.get(self.kind)
            if kind is None:
                raise ValueError(f"Unknown UICommand kind: {self.kind!r}")
            options["command"] = self._on_native_activate
            identity_option = "command"
            if kind != "command":
                options["variable"] = self._ensure_variable(menu)
                if kind == "radiobutton":
                    options["value"] = self.value
            # Les icônes de menu restent désactivées par choix de compatibilité
            # avec les menus existants ; addBitmapToMenuItem permet l'ajout explicite.
        if position is None:
            menu.add(kind, **options)
            index = int(menu.index(tk.END))
        else:
            # Tk traite « end » comme insertion après la dernière entrée.
            end = menu.index(tk.END)
            if position in (tk.END, "end") or end is None:
                index = 0 if end is None else int(end) + 1
            else:
                index = menu.index(position)
                if index is None:
                    raise ValueError(f"Invalid menu position: {position!r}")
                index = max(int(index), int(bool(menu.cget("tearoff"))))
            menu.insert(position, kind, **options)
            # Tk peut borner une position numérique au dernier emplacement.
            index = min(index, int(menu.index(tk.END)))
        token = str(menu.entrycget(index, identity_option))
        self._menu_refs.append((menu, identity_option, token))
        self._live_menu_entries()
        registry = getattr(menu, "_uicommand_registry", None)
        if registry is None:
            registry = menu._uicommand_registry = _MenuCommandRegistry(menu)
        registry.register(self)
        return index

    def addBitmapToMenuItem(self, menuItem):
        """Ajoute explicitement l'icône à un couple (menu, index) valide."""
        menu, index = menuItem
        if index not in self.menuIndices(menu) or menu.type(index) == "cascade":
            return
        image = self.__getBitmap(self.bitmap)
        if image is not None:
            options = {"image": image, "compound": tk.LEFT}
            secondary = None
            if menu.type(index) == "checkbutton" and self.bitmap2:
                secondary = self.__getBitmap(self.bitmap2)
                if secondary is not None:
                    # wx.SetBitmaps(checked, unchecked) : image Tk = non coché.
                    options.update(image=secondary, selectimage=image)
            menu.entryconfigure(index, **options)
            key = (menu, "command", str(menu.entrycget(index, "command")))
            self._menu_images[key] = (image, secondary)

    def removeFromMenu(self, menu, window=None):
        """Supprime toutes les représentations de cette commande dans un menu."""
        for index in reversed(self.menuIndices(menu)):
            menu.delete(index)
        self._live_menu_entries()
        registry = getattr(menu, "_uicommand_registry", None)
        if registry is not None:
            registry.commands.pop(id(self), None)
        forget = getattr(menu, "forgetUICommand", None)
        if callable(forget):
            forget(self)
        if not self._live_tool_widgets():
            self.stop_ui_binding()
            if not self._live_menu_entries() and window is not None:
                self.unbind(window)

    def _bitmap_size(self, toolbar):
        """Récupère la taille d'icône configurée par la barre d'outils."""
        try:
            size = toolbar.GetToolBitmapSize()
            if isinstance(size, int):
                return (size, size)
            if len(size) == 2 and all(int(n) > 0 for n in size):
                return tuple(int(n) for n in size)
        except (AttributeError, TypeError, ValueError, tk.TclError):
            pass
        return (16, 16)

    def appendToToolBar(self, toolbar):
        """Crée un bouton normal, checkbutton ou radiobutton et le retourne.

        Les contrôles spécialisés (recherche, combobox, curseur) restent dans
        leurs sous-classes ; un bouton radio n'est pas une Combobox.
        """
        if not self._exists(toolbar):
            raise ValueError("A live toolbar is required")
        self.toolbar = toolbar
        options = dict(command=self._on_native_activate, bd=0, relief="flat",
                       padx=5, pady=5,
                       state=tk.NORMAL if self._safe_enabled() else tk.DISABLED)
        label = self._menu_options()["label"]
        image = self.__getBitmap(self.bitmap, self._bitmap_size(toolbar))
        if image is None:
            options["text"] = label or "?"
        else:
            options["image"] = image
        if self.kind == "normal":
            widget = tk.Button(toolbar, **options)
        elif self.kind in ("checkbutton", "radiobutton"):
            options.update(variable=self._ensure_variable(toolbar), indicatoron=0)
            if self.kind == "radiobutton":
                options["value"] = self.value
                widget = tk.Radiobutton(toolbar, **options)
            else:
                widget = tk.Checkbutton(toolbar, **options)
        else:
            raise ValueError(f"Unknown UICommand kind: {self.kind!r}")
        if image is not None:
            widget.image = image
        widget.pack(side=tk.LEFT, padx=2, pady=2)
        return self._ensure_toolwidget(toolbar, widget)

    def _ensure_toolwidget(self, toolbar, widget):
        """Enregistre un contrôle existant, ou crée le fallback historique."""
        if widget is None:
            candidate = getattr(self, "_widget", None)
            if self._exists(candidate) and candidate.master is toolbar:
                widget = candidate
            else:
                log.warning("No toolbar widget returned by %s", self.uniqueName())
                widget = tk.Button(toolbar, text=self._menu_options()["label"],
                                   command=self._on_native_activate)
                widget.pack(side=tk.LEFT, padx=2, pady=2)
        self.toolbar = toolbar
        self._widget = widget
        self._kwargs["button"] = widget
        self._tool_parents[widget] = toolbar
        if widget not in self._tool_widgets:
            self._tool_widgets.append(widget)
            widget.bind("<Destroy>", self._on_attachment_destroyed, add="+")
            widget.bind("<Enter>", lambda e: self._show_tooltip(e, e.widget._long_help or e.widget._short_help), add="+")
            widget.bind("<Leave>", self._hide_tooltip, add="+")
        self.updateToolHelp()
        self._schedule_refresh()
        return widget

    def _live_tool_widgets(self):
        """Oublie les contrôles détruits et accepte les anciens widgets custom."""
        for candidate in (self._kwargs.get("button"), self._widget):
            if self._exists(candidate) and candidate not in self._tool_widgets:
                self._tool_widgets.append(candidate)
                self._tool_parents[candidate] = self.toolbar or candidate.master
        self._tool_widgets[:] = [w for w in self._tool_widgets if self._exists(w)]
        self._tool_parents = {w: parent for w, parent in self._tool_parents.items()
                              if w in self._tool_widgets}
        if self._tool_widgets:
            self._widget = self._tool_widgets[-1]
            self._kwargs["button"] = self._widget
            self.toolbar = self._tool_parents.get(self._widget, self._widget.master)
        else:
            self._widget = None
            self._kwargs.pop("button", None)
            self.toolbar = None
        return self._tool_widgets[:]

    def _on_native_activate(self):
        """Tk a déjà modifié la variable check/radio avant ce callback."""
        # Passer par la méthode publique pour respecter les surcharges.
        self._native_activation = True
        try:
            return self.onCommandActivate()
        finally:
            self._native_activation = False

    def onCommandActivate(self, event=None):
        """Vérifie l'état, exécute l'action une fois et conserve son résultat.

        Les clics Tk ont déjà basculé la variable. Une activation directe ou
        clavier reproduit cette bascule avant doCommand(). Une sous-classe
        check/radio doit donc consommer la valeur, et non l'inverser à nouveau.
        """
        if self._activating:
            return None
        if not self._safe_enabled(event):
            self._refresh_once()
            return None
        self._activating = True
        try:
            if not getattr(self, "_native_activation", False) and self.kind in ("checkbutton", "radiobutton"):
                variable = getattr(self, "_variable", None)
                if not isinstance(variable, tk.Variable):
                    master = self.mainWindow() or tk._default_root
                    master = getattr(master, "root", master)
                    if master is None:
                        raise RuntimeError("No Tk interpreter for check/radio command")
                    variable = self._ensure_variable(master)
                variable.set(not self._isMenuItemChecked() if self.kind == "checkbutton" else self.value)
            method = self.doCommand
            # Compatibilité avec les anciennes sous-classes sans argument event.
            try:
                inspect.signature(method).bind(event)
            except TypeError:
                return method()
            else:
                return method(event)
        except Exception as exc:
            log.exception("Command %s failed", self.uniqueName())
            parent = self.mainWindow() or tk._default_root
            parent = getattr(parent, "root", parent)
            if self._exists(parent):
                try:
                    messagebox.showerror(_("Error"), str(exc), parent=parent)
                except (tk.TclError, RuntimeError):
                    log.debug("Unable to show command error dialog", exc_info=True)
            return None
        finally:
            self._activating = False
            self._refresh_once()

    def __call__(self, *args, **kwargs):
        """Permet d'utiliser la commande comme callback, avec son résultat."""
        return self.onCommandActivate(*args, **kwargs)

    def doCommand(self, event=None):
        """Exécute l'action métier ; à implémenter dans les sous-classes."""
        raise NotImplementedError

    def enabled(self, event=None):
        """Base terminale de la chaîne MRO : active, sans dépendance au focus."""
        return True

    @staticmethod
    def _convert_accelerator(accelerator_str):
        """Convertit Ctrl+Shift+N, Ctrl:N, F5, DEL, ENTER en séquence Tk."""
        if not accelerator_str:
            return None
        text = str(accelerator_str).strip()
        if text.startswith("<") and text.endswith(">"):
            return text
        modifiers = {"ctrl": "Control", "control": "Control", "shift": "Shift",
                     "alt": "Alt", "meta": "Meta", "cmd": "Command", "command": "Command"}
        aliases = {"enter": "Return", "return": "Return", "del": "Delete",
                   "delete": "Delete", "esc": "Escape", "escape": "Escape",
                   "space": "space", "tab": "Tab", "backspace": "BackSpace",
                   "insert": "Insert", "home": "Home", "end": "End",
                   "pageup": "Prior", "pgup": "Prior", "pagedown": "Next",
                   "pgdn": "Next", "left": "Left", "right": "Right",
                   "up": "Up", "down": "Down", "plus": "plus", "minus": "minus"}
        if text.endswith("++"):
            text = text[:-1] + "plus"
        elif text.endswith("+-"):
            text = text[:-1] + "minus"
        parts = re.split(r"[+:-]", text)
        parts = [part.strip().lower() for part in parts]
        if not all(parts):
            return None
        if any(part not in modifiers for part in parts[:-1]):
            return None
        mods = [modifiers[part] for part in parts[:-1]]
        key = parts[-1]
        if re.fullmatch(r"f(?:[1-9]|[12][0-9]|3[0-5])", key):
            key = key.upper()
        elif key in aliases:
            key = aliases[key]
        elif len(key) == 1 and key.isalnum():
            if key.isalpha() and "Shift" in mods:
                key = key.upper()
        else:
            return None
        return "<" + "-".join(mods + [key]) + ">"

    def accelerators(self):
        """Séquences Tk déclarées par la commande, dont Entrée du pavé numérique."""
        sequence = self._convert_accelerator(self._menu_options()["accelerator"])
        if not sequence:
            return []
        result = [sequence]
        if sequence.endswith("Return>"):
            result.append(sequence[:-7] + "KP_Enter>")
        return result

    def bind(self, window=None, itemId=None):
        """Lie explicitement les raccourcis à un widget ou Toplevel.

        Menu.bindAccelerator reste propriétaire des bindings globaux Task Coach.
        Ne pas appeler les deux mécanismes pour la même commande.
        """
        window = window if window is not None else self.mainWindow()
        window = getattr(window, "root", window)
        if not self._exists(window):
            return
        for sequence in self.accelerators():
            if any(w is window and s == sequence for w, s, _ in self._bindings):
                continue
            def invoke(event):
                if self._safe_enabled(event):
                    self.onCommandActivate(event)
                    return "break"
                return None
            binding_id = window.bind(sequence, invoke, add="+")
            self._bindings.append((window, sequence, binding_id))

    def unbind(self, window=None, itemId=None):
        """Retire uniquement les bindings créés par cette instance."""
        window = getattr(window, "root", window)
        remaining = []
        for widget, sequence, binding_id in self._bindings:
            if window is not None and widget is not window:
                remaining.append((widget, sequence, binding_id))
                continue
            if self._exists(widget):
                try:
                    widget.unbind(sequence, binding_id)
                except tk.TclError:
                    log.debug("Binding already removed", exc_info=True)
        self._bindings[:] = remaining

    def onUpdateUI(self, event=None):
        """Actualise l'état et les libellés, sans programmer de rappel Tk."""
        enabled = self._safe_enabled(event)
        state = tk.NORMAL if enabled else tk.DISABLED
        options = self._menu_options()
        options["state"] = state
        for menu, index in self._live_menu_entries():
            entry_options = dict(options)
            if menu.type(index) == "cascade":
                entry_options.pop("accelerator", None)
            menu.entryconfigure(index, **entry_options)
        for widget in self._live_tool_widgets():
            try:
                if isinstance(widget, ttk.Widget):
                    widget.state(["!disabled" if enabled else "disabled"])
                elif "state" in widget.keys():
                    if widget.cget("state") != state:
                        widget.configure(state=state)
            except tk.TclError:
                log.debug("Toolbar widget unavailable", exc_info=True)
        self.updateToolHelp()

    def _refresh_once(self):
        """Appelle la surcharge onUpdateUI et journalise les erreurs sans spam."""
        if self._refreshing:
            return
        if not self._live_menu_entries() and not self._live_tool_widgets():
            return
        self._refreshing = True
        try:
            self.onUpdateUI()
        except Exception as exc:
            error = (type(exc), str(exc))
            if error != self._refresh_error:
                log.exception("onUpdateUI failed for %s", self.uniqueName())
            self._refresh_error = error
        else:
            self._refresh_error = None
        finally:
            self._refreshing = False

    def _schedule_refresh(self):
        """Ne programme jamais plus d'un rappel par commande."""
        if self._after_id is not None:
            return
        widgets = self._live_tool_widgets()
        if not widgets:
            return
        owner = widgets[0]
        # La racine survit à la reconstruction d'une toolbar ou d'un menu.
        self._after_owner = owner._root()
        try:
            self._after_id = self._after_owner.after(self.UPDATE_INTERVAL, self._refresh_tick)
        except tk.TclError:
            self._after_owner = None

    def _refresh_tick(self):
        """Rappel unique : reprogramme uniquement si une toolbar subsiste."""
        self._after_id = None
        self._after_owner = None
        self._refresh_once()
        self._schedule_refresh()

    def update_ui_binding(self):
        """Point d'entrée historique, idempotent pour la boucle de mise à jour."""
        self._refresh_once()
        self._schedule_refresh()

    def stop_ui_binding(self):
        """Annule le rappel after de cette instance, s'il existe."""
        owner, after_id = self._after_owner, self._after_id
        self._after_owner = self._after_id = None
        if owner is not None and after_id is not None:
            try:
                owner.after_cancel(after_id)
            except tk.TclError:
                pass

    def _on_attachment_destroyed(self, event):
        """Oublie immédiatement les références du widget en destruction."""
        widget = event.widget
        if widget in self._tool_widgets:
            self._tool_widgets.remove(widget)
            self._tool_parents.pop(widget, None)
            self._hide_tooltip(event)
        if self._kwargs.get("button") is widget:
            self._kwargs.pop("button", None)
        if self._widget is widget:
            self._widget = None
        self._menu_refs[:] = [ref for ref in self._menu_refs if ref[0] is not widget]
        self.menuItems[:] = [ref for ref in self.menuItems if ref[0] is not widget]
        self._menu_images = {key: image for key, image in self._menu_images.items()
                             if key[0] is not widget}
        if not self._tool_widgets:
            self.toolbar = None
            self.stop_ui_binding()

    def updateMenuText(self, menuText):
        """Modifie le texte et les mnémoniques de toutes les entrées encore vivantes."""
        self.menuText = menuText
        options = self._menu_options()
        for menu, index in self._live_menu_entries():
            entry_options = dict(options)
            if menu.type(index) == "cascade":
                entry_options.pop("accelerator", None)
            menu.entryconfigure(index, **entry_options)
        for widget in self._live_tool_widgets():
            if isinstance(widget, (tk.Button, tk.Checkbutton, tk.Radiobutton)) and not getattr(widget, "image", None):
                widget.configure(text=options["label"])
        self.updateToolHelp()

    def updateToolHelp(self):
        """Actualise les textes d'aide sans ajouter de nouveaux bindings."""
        for widget in self._live_tool_widgets():
            widget._short_help = self._menu_options()["label"]
            widget._long_help = self.getHelpText()

    def _show_tooltip(self, event, text):
        """Affiche une infobulle près du bouton, sans utiliser bbox('insert')."""
        widget = event.widget
        self._hide_tooltip(event)
        if not text or not self._exists(widget):
            return
        tooltip = tk.Toplevel(widget)
        tooltip.wm_overrideredirect(True)
        tooltip.wm_geometry(f"+{widget.winfo_rootx() + 10}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        tk.Label(tooltip, text=text, justify=tk.LEFT, background="#ffffe0",
                 relief=tk.SOLID, borderwidth=1).pack()
        widget._tooltip = tooltip

    def _hide_tooltip(self, event):
        """Détruit l'infobulle si elle existe encore."""
        widget = event.widget
        tooltip = getattr(widget, "_tooltip", None)
        if tooltip is not None:
            if self._exists(tooltip):
                tooltip.destroy()
            widget._tooltip = None

    def setMainWindow(self, window):
        """Enregistre la fenêtre fournie par le conteneur Task Coach."""
        self._mainWindow = window
        self.app = self.mainWindow()

    def mainWindow(self):
        """Résout la fenêtre explicitement fournie ou le singleton existant."""
        explicit = getattr(self, "_mainWindow", None)
        widget = getattr(explicit, "root", explicit)
        if self._exists(widget):
            root = widget._root()
            controller = getattr(root, "_taskcoach_mainwindow", None)
            if controller is not None:
                return controller
            return explicit
        # MainWindow is created before TkinterApplication.mainwindow is assigned.
        root = tk._default_root
        if self._exists(root):
            controller = getattr(root, "_taskcoach_mainwindow", None)
            if controller is not None:
                return controller
        try:
            from taskcoachlib.application.tkapplication import TkinterApplication
            app = TkinterApplication.getInstance()
            return getattr(app, "mainwindow", None)
        except (ImportError, AttributeError, RuntimeError, tk.TclError):
            return None
        except Exception:
            log.debug("MainWindow unavailable during initialization", exc_info=True)
            return None

    def getMenuText(self):
        """Retourne le texte historique, avec mnémonique et accélérateur."""
        return self.menuText

    def getHelpText(self):
        """Retourne l'aide longue de la commande."""
        return self.helpText

    def __getBitmap(self, bitmapName, bitmapSize=(16, 16)):
        """Retourne une image Tk ou None (fallback textuel)."""
        if not bitmapName:
            return None
        try:
            return artprovidertk.getIcon(bitmapName, bitmapSize)
        except Exception:
            log.warning("Unable to load icon %r", bitmapName, exc_info=True)
            return None

    def _safe_focus_get(self, main_window):
        """Retourne le widget focalisé ou None (menu, démarrage, destruction)."""
        try:
            widget = getattr(main_window, "root", main_window)
            return widget.focus_get() if widget is not None else None
        except (KeyError, tk.TclError, AttributeError, RuntimeError):
            return None
