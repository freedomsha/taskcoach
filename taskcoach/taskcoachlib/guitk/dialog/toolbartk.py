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
"""
import logging
import tkinter as tk
from tkinter import ttk, messagebox

from taskcoachlib.guitk import artprovidertk
from taskcoachlib.widgetstk import dialogtk
from taskcoachlib.help.balloontipstk import BalloonTipManager
from taskcoachlib.i18n import _

log = logging.getLogger(__name__)


def _name(command):
    """Return the persistent, untranslated identifier of a tool."""
    if command is None:
        return "Separator"
    if isinstance(command, int):
        return "Spacer"
    return command.uniqueName()


def _label(command):
    """Return a human-readable description, independent of persistence."""
    if command is None or isinstance(command, int):
        return _(_name(command))
    return command.getHelpText() or _name(command)


class _CommandIcons:
    """Cache d'images Tk propre au dialogue, jamais de commande exécutée."""

    def __init__(self):
        self._images = {}

    def get(self, command, size=(16, 16)):
        if command is None or isinstance(command, int):
            return None
        bitmap = getattr(command, "bitmap", None)
        if not isinstance(bitmap, str) or not bitmap or bitmap == "nobitmap":
            return None
        size = tuple(size)
        key = (bitmap, size)
        if key not in self._images:
            image = None
            try:
                image = artprovidertk.getIcon(bitmap, size)
                if image is None and size != (16, 16):
                    image = self.get(command, (16, 16))
            except Exception:
                log.warning("Unable to load toolbar editor icon %r", bitmap, exc_info=True)
            self._images[key] = image
        return self._images[key]


class _AutoWidthTree(ttk.Treeview):
    """Flat command list retaining Python objects outside Tcl."""

    def __init__(self, parent, icons=None, **kwargs):
        """Create a stretchable single-column list with persistent Tk images."""
        self._icons = icons if icons is not None else _CommandIcons()
        kwargs.setdefault("show", "tree")
        kwargs.setdefault("selectmode", "browse")
        super().__init__(parent, **kwargs)
        self.column("#0", width=250, stretch=True)
        self.tag_configure("disabled", foreground="gray")
        self._item_to_object = {}

    def append(self, command, enabled=True):
        """Insert a command with its icon and retain its original Python object."""
        image = self._icons.get(command)
        options = {"image": image} if image is not None else {}
        iid = self.insert("", "end", text=_label(command),
                          tags=() if enabled else ("disabled",), **options)
        self._item_to_object[iid] = command
        return iid

    def command(self, iid):
        """Retrieve the command associated with a row."""
        return self._item_to_object[iid]

    def delete(self, *items):
        """Delete rows and their associated Python references."""
        def descendants(iid):
            yield iid
            for child in self.get_children(iid):
                yield from descendants(child)
        removed = [child for iid in items for child in descendants(iid)]
        super().delete(*items)
        for iid in removed:
            self._item_to_object.pop(iid, None)

    def clear(self):
        """Remove all rows and their data."""
        self.delete(*self.get_children())

    def selected(self):
        """Return a valid selected row or None."""
        selection = self.selection()
        return selection[0] if selection and self.exists(selection[0]) else None

    def select(self, iid):
        """Select, focus and reveal a row."""
        self.selection_set(iid)
        self.focus(iid)
        self.see(iid)


class _ToolBarEditorInterior(ttk.Frame):
    """Edit a local copy of the toolbar configuration without executing tools."""

    def __init__(self, parent, toolbar, settings):
        """Build the preview, available tools and ordered visible tools."""
        super().__init__(parent)
        self._toolbar = toolbar
        self._settings = settings
        self._icons = _CommandIcons()
        size = toolbar.GetToolBitmapSize()
        self._preview_icon_size = (size, size) if isinstance(size, int) else tuple(size)
        self._visible = list(toolbar.visibleUICommands())
        catalogue = self.createToolBarUICommands()
        self._defaults = list(toolbar.defaultUICommands())
        self._available = {}
        for command in list(catalogue) + self._visible:
            if command is not None and not isinstance(command, int):
                self._available.setdefault(_name(command), command)
        self._drag = None
        self.columnconfigure(0, weight=1)
        self.columnconfigure(2, weight=1)
        self.rowconfigure(1, weight=1)
        preview = ttk.LabelFrame(self, text=_("Preview"))
        preview.grid(row=0, column=0, columnspan=4, sticky="ew", pady=5)
        self._canvas = tk.Canvas(preview, height=42, highlightthickness=0)
        self._canvas.pack(fill="x", expand=True)
        scroll = ttk.Scrollbar(preview, orient="horizontal", command=self._canvas.xview)
        scroll.pack(fill="x")
        self._canvas.configure(xscrollcommand=scroll.set)
        self._preview = ttk.Frame(self._canvas)
        self._canvas.create_window(0, 0, window=self._preview, anchor="nw")
        self._preview.bind("<Configure>", self._resize_preview)
        self._remaining = self._make_list(0, _("Available tools"))
        self._tools = self._make_list(2, _("Tools"))
        transfers = ttk.Frame(self)
        transfers.grid(row=1, column=1, padx=4)
        self._show = ttk.Button(transfers, text="→", command=self._add)
        self._hide = ttk.Button(transfers, text="←", command=self._remove)
        self._show.pack(pady=3)
        self._hide.pack(pady=3)
        moves = ttk.Frame(self)
        moves.grid(row=1, column=3, padx=4)
        self._up = ttk.Button(moves, text="↑", command=lambda: self._step(-1))
        self._down = ttk.Button(moves, text="↓", command=lambda: self._step(1))
        self._up.pack(pady=3)
        self._down.pack(pady=3)
        for tree in (self._remaining, self._tools):
            tree.bind("<<TreeviewSelect>>", self._update_buttons)
        self._remaining.bind("<Double-1>", self._double_add)
        self._tools.bind("<Delete>", self._delete_key)
        self._tools.bind("<Alt-Up>", lambda event: self._step_key(-1))
        self._tools.bind("<Alt-Down>", lambda event: self._step_key(1))
        self._tools.bind("<ButtonPress-1>", self._begin_drag, add="+")
        self._tools.bind("<ButtonRelease-1>", self._end_drag, add="+")
        self._refresh()

    def _make_list(self, column, title):
        """Create a vertically scrollable command list."""
        frame = ttk.LabelFrame(self, text=title)
        frame.grid(row=1, column=column, sticky="nsew", padx=3, pady=5)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        tree = _AutoWidthTree(frame, icons=self._icons)
        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=scrollbar.set)
        return tree

    def _resize_preview(self, event=None):
        """Keep the scrollable preview region aligned with its contents."""
        self._canvas.configure(scrollregion=self._canvas.bbox("all"),
                               height=max(42, self._preview.winfo_reqheight()))

    def _refresh(self, index=None):
        """Rebuild both lists from the single authoritative local model."""
        self._remaining.clear()
        self._tools.clear()
        names = {_name(c) for c in self._visible}
        for command in [None, 1, *self._available.values()]:
            self._remaining.append(command, command is None or
                                   isinstance(command, int) or _name(command) not in names)
        for command in self._visible:
            self._tools.append(command)
        if index is not None and self._visible:
            self._tools.select(self._tools.get_children()[min(index, len(self._visible)-1)])
        self._render_preview()
        self._update_buttons()

    def _render_preview(self):
        """Render inert labels, separators and spacers, never live commands."""
        for child in self._preview.winfo_children():
            child.destroy()
        for command in self._visible:
            if command is None:
                widget = ttk.Separator(self._preview, orient="vertical")
            elif isinstance(command, int):
                widget = ttk.Frame(self._preview, width=24)
            else:
                image = self._icons.get(command, self._preview_icon_size)
                if image is not None:
                    widget = ttk.Label(self._preview, image=image, relief="ridge", padding=4)
                    widget.image = image
                else:
                    widget = ttk.Label(self._preview, text=_label(command), relief="ridge", padding=4)
            widget.pack(side="left", fill="y", padx=3, pady=4)

    def _can_add(self, iid):
        """Reject absent or already visible commands; structural tools repeat."""
        return bool(iid and self._remaining.exists(iid) and
                    "disabled" not in self._remaining.item(iid, "tags"))

    def _selected_index(self):
        """Return the selected visible row index, if any."""
        iid = self._tools.selected()
        return self._tools.index(iid) if iid else None

    def _update_buttons(self, event=None):
        """Synchronize actions with selection and list boundaries."""
        i = self._selected_index()
        for button, enabled in ((self._show, self._can_add(self._remaining.selected())),
                                (self._hide, i is not None),
                                (self._up, i is not None and i > 0),
                                (self._down, i is not None and i < len(self._visible)-1)):
            button.state(["!disabled" if enabled else "disabled"])

    def _add(self):
        """Append the selected available tool if allowed."""
        iid = self._remaining.selected()
        if self._can_add(iid):
            self._visible.append(self._remaining.command(iid))
            self._refresh(len(self._visible)-1)

    def _double_add(self, event):
        """Add only the row actually double-clicked."""
        iid = self._remaining.identify_row(event.y)
        if self._can_add(iid):
            self._remaining.select(iid)
            self._add()
        return "break"

    def _remove(self):
        """Remove a selected visible tool and refresh availability by name."""
        i = self._selected_index()
        if i is not None:
            del self._visible[i]
            self._refresh(i)

    def _delete_key(self, event):
        """Handle keyboard removal without propagating the event."""
        self._remove()
        return "break"

    def _move(self, source, target):
        """Move a tool to a final index in the local model."""
        if 0 <= source < len(self._visible) and 0 <= target < len(self._visible):
            self._visible.insert(target, self._visible.pop(source))
            self._refresh(target)

    def _step(self, delta):
        """Move the selected tool one position."""
        i = self._selected_index()
        if i is not None:
            self._move(i, i + delta)

    def _step_key(self, delta):
        """Handle keyboard reordering."""
        self._step(delta)
        return "break"

    def _begin_drag(self, event):
        """Remember the row and pointer origin for an internal drag."""
        iid = self._tools.identify_row(event.y)
        self._drag = (iid, event.x, event.y) if iid else None

    def _end_drag(self, event):
        """Reorder on a valid release above or below a target row."""
        drag, self._drag = self._drag, None
        if not drag or max(abs(event.x-drag[1]), abs(event.y-drag[2])) < 5:
            return
        source = drag[0]
        if not self._tools.exists(source) or not (0 <= event.x < self._tools.winfo_width()):
            return
        target = self._tools.identify_row(event.y)
        if not target or target == source:
            return
        i, j = self._tools.index(source), self._tools.index(target)
        box = self._tools.bbox(target)
        if not box:
            return
        insertion = j + (event.y >= box[1] + box[3]/2)
        if i < insertion:
            insertion -= 1
        self._move(i, insertion)
        return "break"

    def resetToDefault(self):
        """Restore the factory command order locally, without saving."""
        self._visible = list(self._defaults)
        self._refresh()

    def getToolBarPerspective(self):
        """Serialize using the toolbar's canonical format, including an empty layout."""
        return self._toolbar.perspectiveForCommands(self._visible)

    def createToolBarUICommands(self):
        """Reuse the catalogue without recreating commands or model subscriptions."""
        return self._toolbar.uiCommands(cache=True)


class ToolBarEditor(BalloonTipManager, dialogtk.Dialog):
    """Modal toolbar customization dialog; commit only upon validation."""

    def __init__(self, toolbar, settings, parent, title=None, *args, **kwargs):
        """Accept the positional title supplied by EditToolBarPerspective."""
        self._toolbar = toolbar
        self._settings = settings
        super().__init__(parent, title or _("Customize Toolbar"), *args, **kwargs)
        self.geometry("900x600")
        self.minsize(520, 320)
        self.update_idletasks()
        self.center_on_parent(parent)
        self.bind("<Escape>", self.cancel)
        self._tip_job = self.after_idle(self._show_tip)

    def _show_tip(self):
        """Register the optional drag hint on the actual dialog manager."""
        self._tip_job = None
        try:
            self.AddBalloonTip(self._settings, "customizabletoolbars_dnd",
                               self._interior_frame._tools, title=_("Drag and drop"),
                               message=_("Reorder toolbar buttons by drag and dropping them in this list."))
        except Exception:
            log.exception("Unable to register toolbar editor balloon tip")

    def createInterior(self, parent):
        """Return the central editor frame expected by Dialog."""
        return _ToolBarEditorInterior(parent, self._toolbar, self._settings)

    def createButtons(self, parent):
        """Return the unmounted button frame expected by Dialog."""
        frame = super().createButtons(parent)
        ttk.Button(frame, text=_("Reset to Default"),
                   command=self._interior_frame.resetToDefault).pack(side="left", padx=5)
        return frame

    def ok_and_save(self, event=None):
        """Compatibility entry point for callers of the old editor."""
        return self.ok(event)

    def ok(self, event=None):
        """Save the selected perspective and close only on success."""
        try:
            self._toolbar.savePerspective(self._interior_frame.getToolBarPerspective())
        except Exception as error:
            log.exception("Unable to save toolbar perspective")
            messagebox.showerror(_("Customize Toolbar"), str(error), parent=self)
            return
        super().ok(event)

    def destroy(self):
        """Cancel any pending hint callback before destroying the window."""
        job = getattr(self, "_tip_job", None)
        if job is not None:
            self.after_cancel(job)
            self._tip_job = None
        super().destroy()
