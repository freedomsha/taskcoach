"""Task Coach: barres d'outils Tkinter natives et personnalisables.

Les UICommand possèdent leurs widgets, variables, callbacks et infobulles.
La barre possède leur disposition et leur index, pas leur logique métier.
Le parent graphique et le contrôleur de perspective restent distincts.
"""

import logging
import tkinter as tk
from tkinter import ttk

from taskcoachlib.guitk.uicommand import uicommandcontainertk

log = logging.getLogger(__name__)

# Une chaîne vide historique signifie « utiliser les commandes par défaut ».
# Ce marqueur permet de sauvegarder une barre volontairement vide ; wx ignore
# les noms inconnus et obtient également une liste vide.
EMPTY_PERSPECTIVE = "__empty__"
CUSTOMIZE = "EditToolBarPerspective"


def _exists(widget):
    """Return whether the Tk widget is still alive."""
    try:
        return widget is not None and bool(widget.winfo_exists())
    except (AttributeError, tk.TclError):
        return False


def _separator(command):
    """Recognize both historical None and the explicit Separator object."""
    return (command is None or getattr(command, "is_separator", False) is True
            or getattr(command, "isSeparator", False) is True)


def _normalize(command):
    """Normalize structural elements for the editor and persistence."""
    if _separator(command):
        return None
    if isinstance(command, bool):
        raise TypeError("A boolean is not a toolbar spacer")
    if isinstance(command, int):
        if command < 1:
            raise ValueError("A stretch spacer must be positive")
        return int(command)
    if not callable(getattr(command, "appendToToolBar", None)):
        raise TypeError(f"Unsupported toolbar element: {command!r}")
    return command


def _name(command):
    """Return the historical persistent identifier of a toolbar element."""
    command = _normalize(command)
    if command is None:
        return "Separator"
    if isinstance(command, int):
        return "Spacer"
    name = command.uniqueName()
    if not isinstance(name, str) or not name.strip() or ',' in name:
        raise ValueError(f"Invalid toolbar command name: {name!r}")
    return name


class _Toolbar(tk.Frame):
    """Native horizontal toolbar; no independently painted AUI canvas."""

    def __init__(self, parent, window, text="", style=None, **kwargs):
        """Initialize the frame and the native toolbar registry."""
        kwargs.setdefault("relief", "raised")
        kwargs.setdefault("borderwidth", 1)
        super().__init__(parent, **kwargs)
        self.parent = parent
        self._tool_bitmap_size = (16, 16)
        self._tool_by_id = {}
        self.tools = []
        self._margins = (0, 0, 0, 0)
        self._auiManager = None
        self._gripper_visible = False
        self._agwStyle = 0

    def SetToolBitmapSize(self, size):
        """Set the icon size used by subsequently created UICommands."""
        if isinstance(size, bool):
            raise TypeError("A boolean is not an icon size")
        if isinstance(size, int):
            size = (size, size)
        width, height = size
        if any(isinstance(n, bool) or not isinstance(n, int) or n <= 0
               for n in (width, height)):
            raise ValueError("Icon dimensions must be positive integers")
        self._tool_bitmap_size = (width, height)

    def GetToolBitmapSize(self):
        """Return the actual configured icon size."""
        return self._tool_bitmap_size

    @property
    def tool_bitmap_size(self):
        """Compatibility property for the historical public attribute."""
        return self.GetToolBitmapSize()

    @tool_bitmap_size.setter
    def tool_bitmap_size(self, size):
        self.SetToolBitmapSize(size)

    def GetToolSize(self):
        """Return the historical nominal tool size (icon dimensions)."""
        return self.GetToolBitmapSize()

    def SetMargins(self, *args):
        """Apply symmetric (x,y) or explicit (left,right,top,bottom) margins."""
        if len(args) == 1:
            args = tuple(args[0])
        if len(args) == 2:
            x, y = args
            args = (x, x, y, y)
        if len(args) != 4:
            raise TypeError("SetMargins expects two or four dimensions")
        if any(not isinstance(n, int) or n < 0 for n in args):
            raise ValueError("Margins must be nonnegative integers")
        self._margins = tuple(args)
        # Frame supports symmetric padding only; asymmetric padding is
        # represented by a border-independent pack padding on each tool.
        left, right, top, bottom = self._margins
        self.configure(padx=min(left, right), pady=min(top, bottom))
        self._apply_margins()

    def _apply_margins(self):
        """Apply asymmetric remainder to first/last and all tool edges."""
        widgets = self.pack_slaves()
        left, right, top, bottom = self._margins
        for index, widget in enumerate(widgets):
            if not hasattr(widget, "_toolbar_base_padding"):
                info = widget.pack_info()
                widget._toolbar_base_padding = (info['padx'], info['pady'])
            x, y = widget._toolbar_base_padding
            def pair(value):
                values = self.tk.splitlist(value) if isinstance(value, str) else value
                if not isinstance(values, (tuple, list)):
                    values = (values,)
                values = tuple(self.winfo_pixels(v) for v in values)
                return values * 2 if len(values) == 1 else values
            x1, x2 = pair(x)
            y1, y2 = pair(y)
            widget.pack_configure(padx=(x1 + (max(0, left-right) if index == 0 else 0),
                                        x2 + (max(0, right-left) if index == len(widgets)-1 else 0)),
                                  pady=(y1+max(0, top-bottom), y2+max(0, bottom-top)))

    def SetMarginsXY(self, x, y):
        """Set symmetric margins."""
        self.SetMargins(x, y)

    def SetMarginsSize(self, size):
        """Set symmetric margins from a pair."""
        self.SetMargins(*size)

    def GetMargins(self):
        """Return left, right, top and bottom margins."""
        return self._margins

    def _register_widget(self, widget, tool_id=None):
        """Index a direct child exactly once and remove it when destroyed."""
        if not isinstance(widget, tk.Misc) or not _exists(widget) or widget.master is not self:
            raise ValueError("A toolbar tool must be a live direct child")
        if tool_id is not None:
            previous = self.getToolWidget(tool_id)
            if previous is not None and previous is not widget:
                raise ValueError(f"Duplicate toolbar tool id: {tool_id!r}")
            widget.ui_command_id = tool_id
            self._tool_by_id[tool_id] = widget
        if widget not in self.tools:
            self.tools.append(widget)
            widget.bind("<Destroy>", self._forget_widget, add="+")
        if not widget.winfo_manager():
            widget.pack(side=tk.LEFT, padx=2, pady=2)
        elif widget.winfo_manager() != "pack":
            raise ValueError("Toolbar children must use pack()")
        if any(self._margins):
            self._apply_margins()
        return widget

    def _forget_widget(self, event):
        """Forget the exact destroyed widget, not a replacement with its ID."""
        widget = event.widget
        if widget in self.tools:
            self.tools.remove(widget)
        tool_id = getattr(widget, "ui_command_id", None)
        if self._tool_by_id.get(tool_id) is widget:
            del self._tool_by_id[tool_id]

    def getToolWidget(self, tool_id):
        """Return the live native widget for the command identifier."""
        widget = self._tool_by_id.get(tool_id)
        if _exists(widget):
            return widget
        self._tool_by_id.pop(tool_id, None)
        return None

    def FindTool(self, tool_id):
        """Native equivalent of looking up a tool by its ID."""
        return self.getToolWidget(tool_id)

    def FindControl(self, tool_id):
        """Return a native control by its ID."""
        return self.getToolWidget(tool_id)

    def GetToolCount(self):
        """Return the number of registered graphical elements."""
        return len(self.tools)

    def GetToolIndex(self, tool_id):
        """Return the position of a tool, or -1 if absent."""
        widget = self.getToolWidget(tool_id)
        return self.tools.index(widget) if widget in self.tools else -1

    GetToolPos = GetToolIndex

    def FindToolByIndex(self, pos):
        """Return a tool at a zero-based position."""
        return self.tools[pos] if 0 <= pos < len(self.tools) else None

    def DeleteTool(self, tool):
        """Destroy a tool by ID or by native widget."""
        widget = tool if isinstance(tool, tk.Misc) else self.getToolWidget(tool)
        if widget not in self.tools:
            return False
        widget.destroy()
        return True

    def DeleteToolByPos(self, pos):
        """Destroy the registered tool at a given position."""
        return self.DeleteTool(self.tools[pos]) if 0 <= pos < len(self.tools) else False

    def AddControl(self, control, label=""):
        """Register a native child created by a specialized command."""
        return self._register_widget(control, getattr(control, "ui_command_id", id(control)))

    def add_separator(self):
        """Add a vertical separator to the horizontal toolbar."""
        widget = ttk.Separator(self, orient=tk.VERTICAL)
        widget.pack(side=tk.LEFT, fill=tk.Y, padx=3, pady=2)
        return self._register_widget(widget)

    AddSeparator = AppendSeparator = add_separator

    def AddSpacer(self, pixels):
        """Add a fixed-width horizontal spacer."""
        return self._register_widget(ttk.Frame(self, width=max(0, int(pixels))))

    def AddStretchSpacer(self, proportion=1):
        """Add an expanding spacer; pack distributes excess space equally."""
        if isinstance(proportion, bool) or not isinstance(proportion, int) or proportion < 1:
            raise ValueError("Spacer proportion must be a positive integer")
        widget = ttk.Frame(self, width=1)
        widget.pack(side=tk.LEFT, expand=True, fill=tk.X)
        return self._register_widget(widget)

    AppendStretchSpacer = AddStretchSpacer

    def EnableTool(self, tool_id, state):
        """Set native widget availability without executing its action."""
        widget = self.getToolWidget(tool_id)
        if isinstance(widget, ttk.Widget):
            widget.state(["!disabled" if state else "disabled"])
        elif widget is not None and "state" in widget.keys():
            widget.configure(state=tk.NORMAL if state else tk.DISABLED)

    def GetToolEnabled(self, tool_id):
        """Return whether a tool exists and is not disabled."""
        widget = self.getToolWidget(tool_id)
        if isinstance(widget, ttk.Widget):
            return not widget.instate(["disabled"])
        return bool(widget is not None and ("state" not in widget.keys()
                    or str(widget.cget("state")) != tk.DISABLED))

    @staticmethod
    def _variable_state(widget):
        """Return Tcl variable name, selected value and deselected value."""
        variable = str(widget.cget("variable"))
        if isinstance(widget, (tk.Radiobutton, ttk.Radiobutton)):
            return variable, widget.cget("value"), ""
        return variable, widget.cget("onvalue"), widget.cget("offvalue")

    def GetToolState(self, tool_id):
        """Read the real check/radio state or the normal button's pressed state."""
        widget = self.getToolWidget(tool_id)
        if isinstance(widget, (ttk.Checkbutton, ttk.Radiobutton)):
            return widget.instate(["selected"])
        if isinstance(widget, (tk.Checkbutton, tk.Radiobutton)):
            variable, selected, _ = self._variable_state(widget)
            try:
                return bool(widget.tk.call("string", "equal", widget.getvar(variable), selected))
            except tk.TclError:
                return False
        if isinstance(widget, ttk.Button):
            return widget.instate(["pressed"])
        return isinstance(widget, tk.Button) and str(widget.cget("relief")) == "sunken"

    GetToolToggled = GetToolState

    def ToggleTool(self, tool_id, state):
        """Update selection without invoking the command or changing its settings."""
        widget = self.getToolWidget(tool_id)
        if isinstance(widget, (tk.Checkbutton, tk.Radiobutton, ttk.Checkbutton, ttk.Radiobutton)):
            variable, selected, deselected = self._variable_state(widget)
            if state:
                widget.setvar(variable, selected)
            elif self.GetToolState(tool_id):
                widget.setvar(variable, deselected)
        elif isinstance(widget, ttk.Button):
            widget.state(["pressed" if state else "!pressed"])
        elif isinstance(widget, tk.Button):
            widget.configure(relief="sunken" if state else "raised")

    def SetToolBitmap(self, tool_id, bitmap):
        """Replace a widget image and retain its Python reference."""
        widget = self.getToolWidget(tool_id)
        if widget is not None and "image" in widget.keys():
            widget.configure(image=bitmap if bitmap is not None else "")
            widget.image = bitmap

    SetToolNormalBitmap = SetToolBitmap

    def GetToolBitmap(self, tool_id):
        """Return the retained native image, if present."""
        return getattr(self.getToolWidget(tool_id), "image", None)

    def MakeDisabledBitmap(self, bitmap):
        """Return a grayscale Tk image preserving transparency, if possible."""
        if bitmap is None or isinstance(bitmap, str):
            return None
        try:
            from PIL import Image, ImageOps, ImageTk
            if isinstance(bitmap, Image.Image):
                image = bitmap.convert("RGBA")
            elif isinstance(bitmap, ImageTk.PhotoImage):
                image = ImageTk.getimage(bitmap).convert("RGBA")
            elif isinstance(bitmap, tk.PhotoImage):
                import io
                image = Image.open(io.BytesIO(bitmap.tk.call(str(bitmap), "data", "-format", "png"))).convert("RGBA")
            else:
                return None
            gray = ImageOps.grayscale(image).convert("RGBA")
            gray.putalpha(image.getchannel("A"))
            return ImageTk.PhotoImage(gray, master=self)
        except (ImportError, OSError, TypeError, ValueError, tk.TclError):
            log.debug("No separate disabled image; use native disabled state", exc_info=True)
            return None

    def AddLabelTool(self, id, label, bitmap1=None, bitmap2=None, kind="normal", **kwargs):
        """Compatibility entry point for direct native tools, not UICommands.

        Use appendUICommand for Task Coach actions. Direct tools must supply
        a command callback explicitly; no AUI paint or event synthesis occurs.
        """
        command = kwargs.pop("command", None)
        variable = kwargs.pop("variable", None)
        value = kwargs.pop("value", id)
        short = kwargs.pop("shortHelp", "")
        long = kwargs.pop("longHelp", "")
        if kwargs:
            raise TypeError(f"Unsupported tool options: {', '.join(kwargs)}")
        if self.getToolWidget(id) is not None:
            raise ValueError(f"Duplicate toolbar tool id: {id!r}")
        options = dict(text=label, command=command, compound=tk.LEFT)
        if bitmap1 is not None and not isinstance(bitmap1, str):
            options['image'] = bitmap1
        # Numeric values are the constants of this project's aui_tk_constants.
        kind = {0: "normal", 1: "checkbutton", 3: "radiobutton"}.get(kind, kind)
        if kind in ("check", "checkbutton"):
            variable = variable if variable is not None else tk.BooleanVar(master=self)
            widget = tk.Checkbutton(self, variable=variable, indicatoron=False, **options)
        elif kind in ("radio", "radiobutton"):
            variable = variable if variable is not None else tk.StringVar(master=self)
            widget = tk.Radiobutton(self, variable=variable, value=value, indicatoron=False, **options)
        elif kind == "normal":
            widget = tk.Button(self, **options)
        else:
            raise ValueError(f"Unsupported native tool kind: {kind!r}")
        widget.image = options.get('image')
        widget._toolbar_variable = variable
        widget._short_help, widget._long_help = short, long
        widget._disabled_image = bitmap2
        return self._register_widget(widget, id)

    def SetGripperVisible(self, visible):
        """The independent native toolbar has no AUI docking grip."""
        if visible:
            raise NotImplementedError("Native toolbar docking grips are not implemented")
        self._gripper_visible = False

    def GetGripperVisible(self):
        """Return False for the independent toolbar."""
        return False

    def GetAuiManager(self):
        """Return the optional manager reference, not a docking guarantee."""
        return self._auiManager

    def SetAuiManager(self, manager):
        """Retain a manager reference for legacy callers."""
        self._auiManager = manager

    def Realize(self):
        """Native geometry managers already schedule layout; no resize callback."""
        return True

    def clear(self):
        """Destroy children and reset registries; callbacks run on Destroy."""
        for widget in self.winfo_children():
            widget.destroy()
        self.tools.clear()
        self._tool_by_id.clear()

    def Clear(self):
        """Compatibility alias using the subclass's clear implementation."""
        self.clear()

    ClearTools = Clear


class ToolBar(_Toolbar, uicommandcontainertk.UICommandContainerMixin):
    """Customizable toolbar for a MainWindow or viewer controller."""

    def __init__(self, parent, window, settings, size=(32, 32), **kwargs):
        """Create the toolbar; parent_window may explicitly identify MainWindow."""
        main = kwargs.pop("parent_window", None)
        customizable = kwargs.pop("customizable", True)
        # MainWindow is normally the application's Tk root. _root() follows
        # widget ownership rather than a potentially floating wm toplevel.
        if main is None:
            root = parent._root()
            controller = getattr(root, "_taskcoach_mainwindow", None)
            if isinstance(window, (tk.Tk, tk.Toplevel)):
                main = window
            elif isinstance(controller, (tk.Tk, tk.Toplevel)):
                main = controller
            else:
                main = root
        super().__init__(parent, window, **kwargs)
        self.__window = window
        self.__settings = settings
        self.__cache = None
        self.__visibleUICommands = []
        self.__customizeId = None
        self.__customizable = bool(customizable)
        self._command_by_widget = {}
        self._visible_widgets = []
        try:
            uicommandcontainertk.UICommandContainerMixin.__init__(self, main)
            self.SetToolBitmapSize((32, 32) if size is True else size)
            self.loadPerspective(window.getToolBarPerspective(), customizable)
        except Exception:
            self.destroy()
            raise

    @staticmethod
    def perspectiveForCommands(commands):
        """Serialize stable historical names, including an explicit empty list."""
        names = [_name(command) for command in commands]
        return ','.join(names) if names else EMPTY_PERSPECTIVE

    def uiCommands(self, cache=True):
        """Return a copy of the owner's command catalogue.

        Only an explicit refresh recreates commands; the editor should reuse
        the existing catalogue (some viewer factories have side effects).
        """
        if self.__cache is None or not cache:
            commands = [_normalize(c) for c in self.__window.createToolBarUICommands()]
            self.__cache = [c for c in commands if _name(c) != CUSTOMIZE]
        return self.__cache[:]

    def _filterCommands(self, perspective, cache=True):
        """Resolve names without duplicates; retain repeated structural tools."""
        catalogue = self.uiCommands(cache=cache)
        if perspective is None or (isinstance(perspective, str) and not perspective.strip()):
            names = [_name(command) for command in catalogue]
        elif not isinstance(perspective, str):
            raise TypeError("A toolbar perspective must be a string or None")
        elif perspective.strip() == EMPTY_PERSPECTIVE:
            return []
        else:
            names = [name.strip() for name in perspective.split(',')]
        index = {}
        for command in catalogue:
            name = _name(command)
            if name in index and name not in ("Separator", "Spacer"):
                log.warning("Duplicate catalogue command: %s", name)
            index.setdefault(name, command)
        index.update(Separator=None, Spacer=1)
        commands, seen = [], set()
        for name in names:
            if not name or name == CUSTOMIZE:
                continue
            if name not in index:
                log.warning("Unknown toolbar command: %s", name)
            elif name in ("Separator", "Spacer") or name not in seen:
                commands.append(index[name])
                seen.add(name)
        return commands

    def getDefaultPerspective(self):
        """Read the configured factory perspective, as in the wx toolbar."""
        section = self.__window.settingsSection() if hasattr(self.__window, 'settingsSection') else 'view'
        return self.__settings.getDefault(section, 'toolbarperspective')

    def defaultUICommands(self):
        """Return the factory-visible subset of the existing catalogue."""
        return self._filterCommands(self.getDefaultPerspective())

    def _render(self, commands, customizable):
        """Build native children and record the actual successful layout."""
        self.clear()
        try:
            self.appendUICommands(*commands)
            if customizable:
                if not any(isinstance(c, int) for c in commands):
                    self.AddStretchSpacer()
                from taskcoachlib.guitk.dialog.toolbartk import ToolBarEditor
                from taskcoachlib.guitk.uicommand.uicommandtk import EditToolBarPerspective
                command = EditToolBarPerspective(self, ToolBarEditor, settings=self.__settings)
                gear = self.appendUICommand(command)
                # Reserve the gear's space before packing left-hand tools, so
                # customization remains accessible even when width is scarce.
                first = self.pack_slaves()[0]
                if first is not gear:
                    gear.pack_configure(side=tk.RIGHT, before=first)
                else:
                    gear.pack_configure(side=tk.RIGHT)
                if any(self._margins):
                    self._apply_margins()
                self.__customizeId = command.id
            self.Realize()
        except Exception:
            self.clear()
            raise

    def loadPerspective(self, perspective, customizable=None, cache=True):
        """Apply a perspective; restore the previous layout on rendering failure."""
        if customizable is None:
            customizable = self.__customizable
        previous = self.__visibleUICommands[:]
        previous_custom = self.__customizable
        previous_cache = self.__cache
        had_layout = bool(self.tools)
        try:
            commands = self._filterCommands(perspective, cache=cache)
        except Exception:
            self.__cache = previous_cache
            raise
        try:
            self._render(commands, bool(customizable))
        except Exception:
            self.__cache = previous_cache
            if had_layout:
                try:
                    self._render(previous, previous_custom)
                except Exception:
                    log.exception("Unable to restore previous toolbar layout")
            raise
        self.__customizable = bool(customizable)

    def perspective(self):
        """Serialize only user-selected commands, never the customization gear."""
        return self.perspectiveForCommands(self.__visibleUICommands)

    def savePerspective(self, perspective):
        """Apply and persist the canonical layout; roll back the UI on failure."""
        previous = self.__visibleUICommands[:]
        self.loadPerspective(perspective)
        try:
            self.__window.saveToolBarPerspective(self.perspective())
        except Exception:
            try:
                self._render(previous, self.__customizable)
            except Exception:
                log.exception("Unable to restore toolbar after save failure")
            raise

    def visibleUICommands(self):
        """Return a copy of visible user commands, excluding internal controls."""
        return self.__visibleUICommands[:]

    def getToolIdByCommand(self, commandName):
        """Return the actual command ID (which may be a UUID), or None."""
        if commandName == CUSTOMIZE:
            return self.__customizeId if self.getToolWidget(self.__customizeId) is not None else None
        for widget, command in self._command_by_widget.items():
            if _exists(widget) and _name(command) == commandName:
                return command.id
        return None

    def appendUICommand(self, ui_command):
        """Append a command using its native widget creation contract."""
        ui_command = _normalize(ui_command)
        if ui_command is None:
            return self.add_separator()
        if isinstance(ui_command, int):
            widget = self.AddStretchSpacer(ui_command)
            self.__visibleUICommands.append(ui_command)
            self._visible_widgets.append(widget)
            return widget
        tool_id = ui_command.id
        if self.getToolWidget(tool_id) is not None:
            raise ValueError(f"Duplicate toolbar command id: {tool_id!r}")
        before = set(self.winfo_children())
        try:
            widget = ui_command.appendToToolBar(self)
            if widget is None:
                new = [w for w in self.winfo_children() if w not in before]
                if len(new) != 1:
                    raise RuntimeError(f"{_name(ui_command)} did not return a unique toolbar widget")
                widget = new[0]
            if widget in before:
                raise ValueError("A UICommand must create a new toolbar widget")
            self._register_widget(widget, tool_id)
            self._command_by_widget[widget] = ui_command
            if _name(ui_command) != CUSTOMIZE:
                self.__visibleUICommands.append(ui_command)
                self._visible_widgets.append(widget)
            return widget
        except Exception:
            for child in self.winfo_children():
                if child not in before:
                    child.destroy()
            raise

    def add_separator(self):
        """Append a separator, preserving the public visible model."""
        widget = super().add_separator()
        self.__visibleUICommands.append(None)
        self._visible_widgets.append(widget)
        return widget

    AddSeparator = AppendSeparator = add_separator

    def _forget_widget(self, event):
        """Remove a dead widget and its associated command reference."""
        self._command_by_widget.pop(event.widget, None)
        if event.widget in self._visible_widgets:
            index = self._visible_widgets.index(event.widget)
            self._visible_widgets.pop(index)
            self.__visibleUICommands.pop(index)
        super()._forget_widget(event)

    def clear(self):
        """Remove all graphical attachments, retaining the command catalogue."""
        super().clear()
        self._command_by_widget.clear()
        self._visible_widgets.clear()
        self.__visibleUICommands = []
        self.__customizeId = None

    def detach(self):
        """Release the toolbar's widgets and cached commands; safe to repeat."""
        if _exists(self):
            self.clear()
        self.__cache = None

    def destroy(self):
        """Destroy native children before the frame and release the catalogue."""
        if _exists(self):
            self.detach()
            super().destroy()


class MainToolBar(ToolBar):
    """MainWindow toolbar; its parent grid controls top/bottom placement.

    No synthetic resize events, after timers or parent minimum-size changes
    are necessary for the native toolbar.
    """

    def __init__(self, parent, window, settings, size=(32, 32), **kwargs):
        """Keep the logical position controller separate from the Tk parent."""
        self._position_controller = window
        self._grip = None
        self._drag_origin = None
        super().__init__(parent, window, settings, size, **kwargs)
        self.SetGripperVisible(True)

    def SetGripperVisible(self, visible):
        """Show a native drag handle, independent of the command registry."""
        self._gripper_visible = bool(visible)
        self._sync_gripper()

    def GetGripperVisible(self):
        """Return whether the drag handle is enabled."""
        return self._gripper_visible

    def _sync_gripper(self):
        """Recreate the handle after a perspective rebuild, if necessary."""
        if not self._gripper_visible:
            if _exists(self._grip):
                self._grip.destroy()
            self._grip = None
            self._drag_origin = None
            return
        if not _exists(self._grip):
            grip = tk.Canvas(self, width=14, height=24, highlightthickness=0,
                             borderwidth=0, cursor="fleur", takefocus=False,
                             background=self.cget("background"))
            self._grip = grip
            grip.bind("<Configure>", self._draw_gripper)
            grip.bind("<ButtonPress-1>", self._begin_toolbar_drag)
            grip.bind("<ButtonRelease-1>", self._end_toolbar_drag)
        first = next((w for w in self.pack_slaves() if w is not self._grip), None)
        options = dict(side=tk.LEFT, fill=tk.Y, padx=(2, 4))
        if first is not None:
            options["before"] = first
        self._grip.pack(**options)

    def _draw_gripper(self, event):
        """Draw two columns of dots centred in the actual handle height."""
        grip = event.widget
        grip.delete("dots")
        for x in (4, 9):
            for offset in (-7, 0, 7):
                y = event.height // 2 + offset
                grip.create_oval(x-1, y-1, x+1, y+1, fill="#777777",
                                 outline="", tags="dots")

    def _begin_toolbar_drag(self, event):
        """Remember root coordinates; Tk supplies the implicit pointer grab."""
        self._drag_origin = (event.x_root, event.y_root)
        return "break"

    def _end_toolbar_drag(self, event):
        """Drop inside the layout's upper/lower half; ignore clicks/outside drops."""
        origin, self._drag_origin = self._drag_origin, None
        if origin is None or abs(event.y_root - origin[1]) < 8:
            return "break"
        host = self.master
        x = event.x_root - host.winfo_rootx()
        y = event.y_root - host.winfo_rooty()
        if 0 <= x < host.winfo_width() and 0 <= y < host.winfo_height():
            side = "top" if y < host.winfo_height() / 2 else "bottom"
            setter = getattr(self._position_controller, "setToolbarPosition", None)
            if callable(setter):
                setter(side)
        return "break"

    def clear(self):
        """Forget the handle before clearing; Realize recreates it if enabled."""
        self._drag_origin = None
        super().clear()
        self._grip = None

    def Realize(self):
        """Finalize native layout and reserve the handle before other tools."""
        result = super().Realize()
        self._sync_gripper()
        return result
