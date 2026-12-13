"""Menus Tkinter de Task Coach.

UICommand est responsable de la représentation et de l'état de chaque action.
Menu gère leur durée de vie, les cascades et les raccourcis de la barre principale.
Les menus contextuels ne créent pas de raccourcis globaux.
"""
import ast
import logging
import tkinter as tk
from tkinter import ttk
from os import path as ospath

from taskcoachlib import help, persistence
from taskcoachlib.i18n import _
from taskcoachlib.guitk import artprovidertk
from taskcoachlib.guitk.uicommand import (
    base_uicommandtk, settings_uicommandtk, uicommandcontainertk,
    uicommandtk as uicommand,
)

log = logging.getLogger(__name__)


class _ShortcutDispatcher:
    """Un binding par séquence et par barre principale, jamais bind_all()."""

    def __init__(self, window):
        self.window = window
        self.entries = {}
        self.bindings = {}

    def register(self, menu, command, sequence):
        candidates = self.entries.setdefault(sequence, [])
        if any(m is menu and c is command for m, c in candidates):
            return self.bindings.get(sequence)
        if sequence not in self.bindings:
            try:
                self.bindings[sequence] = self.window.bind(
                    sequence, lambda event, seq=sequence: self.invoke(seq, event), add="+"
                )
            except tk.TclError:
                self.entries.pop(sequence, None)
                log.warning("Invalid menu accelerator: %s", sequence, exc_info=True)
                return None
        candidates.append((menu, command))
        return self.bindings[sequence]

    def unregister(self, menu, command=None):
        for sequence, candidates in list(self.entries.items()):
            remaining = [(m, c) for m, c in candidates
                         if m is not menu or (command is not None and c is not command)]
            if remaining:
                self.entries[sequence] = remaining
            else:
                self.entries.pop(sequence, None)
                binding = self.bindings.pop(sequence, None)
                if binding:
                    try:
                        self.window.unbind(sequence, binding)
                    except tk.TclError:
                        pass  # The root can already be in destruction.

    @staticmethod
    def _native_editing(sequence, widget):
        """Ne rejoue pas une édition déjà traitée par les bindings de classe Tk."""
        if not isinstance(widget, (tk.Entry, tk.Text, tk.Spinbox, ttk.Entry,
                                   ttk.Combobox, ttk.Spinbox)):
            return False
        sequence = sequence.lower()
        return (sequence in {"<delete>", "<backspace>", "<return>", "<kp_enter>",
                             "<insert>", "<shift-insert>", "<shift-delete>"}
                or sequence in {f"<control-{key}>" for key in "acvxzy"}
                or sequence == "<control-shift-z>")

    def invoke(self, sequence, event):
        if self._native_editing(sequence, event.widget):
            return None
        for menu, command in tuple(self.entries.get(sequence, ())):
            if not menu._shortcutIsCurrent(command):
                continue
            if menu._invokeUICommand(command, event) == "break":
                return "break"
        return None


class Menu(uicommandcontainertk.UICommandContainerMixin, tk.Menu):
    """Menu natif Tk ; les actions restent des UICommand indépendantes."""

    def __init__(self, parent, parent_mainwindow=None, tearoff=0, *args, **kwargs):
        if parent is None:
            raise ValueError("A Tk parent is required")
        # MainWindow is an application controller, not a tkinter widget.
        if not isinstance(parent, tk.Misc):
            parent = getattr(parent, "root", None)
            if not isinstance(parent, tk.Misc):
                raise TypeError("Menu parent must be a Tk widget or own a Tk root")
        if parent_mainwindow is None:
            parent_mainwindow = (parent.mainWindow() if isinstance(parent, Menu)
                                 else parent.winfo_toplevel())
        uicommandcontainertk.UICommandContainerMixin.__init__(
            self, parent_window=parent_mainwindow, tearoff=tearoff)
        callback = kwargs.pop("postcommand", None)
        tk.Menu.__init__(self, parent, *args, tearoff=tearoff, **kwargs)
        self._window = self.__window = parent_mainwindow
        self.__parent = parent
        self._menu_entries = {}  # Strong references, keyed by command identity.
        self._submenus = {}      # Compatibility with UICommandContainerMixin.
        self._submenu_images = {}
        self._accels = []        # Own accelerators only; descendants computed on demand.
        self._dispatcher = getattr(parent, "_dispatcher", None) if isinstance(parent, Menu) else None
        self._menu_update_in_progress = False
        self._destroying = False
        self._post_callbacks = []
        if callback is not None:
            self.addPostCallback(callback)
        self.configure(postcommand=self._beforePost)
        self.bind("<Destroy>", self._onDestroy, add="+")

    def addPostCallback(self, callback):
        """Ajoute une préparation sans écraser le postcommand des UICommand."""
        if not callable(callback):
            raise TypeError("post callback must be callable")
        if callback not in self._post_callbacks:
            self._post_callbacks.append(callback)

    def _beforePost(self):
        for callback in tuple(self._post_callbacks):
            callback()
        self._prepareMenu()
        self._updateSubmenuStates()
        # base_uicommandtk._MenuCommandRegistry rafraîchit ensuite les actions.

    def _prepareMenu(self):
        """Hook de construction à l'ouverture, sur le thread Tk."""

    def _updateSubmenuStates(self):
        for index, submenu in self._cascadeEntries():
            enabled = getattr(submenu, "enabled", None)
            if callable(enabled):
                try:
                    state = tk.NORMAL if enabled() else tk.DISABLED
                except Exception:
                    log.exception("Unable to evaluate submenu %s", submenu)
                    state = tk.DISABLED
                self.entryconfigure(index, state=state)

    def _cascadeEntries(self):
        end = self.index(tk.END)
        if end is None:
            return
        for index in range(int(end) + 1):
            if self.type(index) == "cascade":
                try:
                    yield index, self.nametowidget(self.entrycget(index, "menu"))
                except (KeyError, tk.TclError):
                    continue

    def appendUICommand(self, uiCommand, position=None):
        """Délègue la création à UICommand et conserve son identité, pas son texte."""
        if uiCommand is None:
            self.add_separator() if position is None else self.insert_separator(position)
            return self.index(tk.END) if position is None else self.index(position)
        if not callable(getattr(uiCommand, "addToMenu", None)):
            raise TypeError("Expected a UICommand with addToMenu()")
        if getattr(uiCommand, "is_command", True) is False:
            if hasattr(uiCommand, "menu") and position is None:
                return self.appendMenu(uiCommand.menuText, uiCommand.menu)
            return uiCommand.addToMenu(menu=self, window=self.mainWindow(), position=position)
        if position is None:
            index = uiCommand.addToMenu(menu=self, window=self.mainWindow())
        else:
            index = uiCommand.addToMenu(menu=self, window=self.mainWindow(), position=position)
        indices = uiCommand.menuIndices(self)
        if index not in indices:
            raise RuntimeError(f"{type(uiCommand).__name__}.addToMenu returned an invalid index")
        self._menu_entries[id(uiCommand)] = {"command": uiCommand, "index": index}
        self.bindAccelerator(uiCommand)
        self.updateUICommandEntry(uiCommand)
        return index

    def appendMenu(self, text, subMenu, bitmap=None):
        """Ajoute une cascade avec mnémonique ; conserve l'image Tk éventuelle."""
        if not isinstance(subMenu, tk.Menu):
            raise TypeError("Expected tkinter.Menu")
        if isinstance(subMenu, Menu) and subMenu.mainWindow() is not self.mainWindow():
            raise AssertionError("Parent and submenu must share the main window")
        if subMenu.tk is not self.tk:
            raise ValueError("Submenu belongs to another Tk interpreter")
        label, underline = base_uicommandtk.UICommand._parse_label(str(text))
        options = dict(label=label, underline=underline, menu=subMenu)
        if bitmap:
            try:
                image = artprovidertk.getIcon(bitmap, (16, 16))
                if image is not None:
                    options.update(image=image, compound=tk.LEFT)
                    self._submenu_images[str(subMenu)] = image
            except Exception:
                log.warning("Unable to load submenu icon %r", bitmap, exc_info=True)
        self.add_cascade(**options)
        self._submenus[text] = subMenu
        return self.index(tk.END)

    def _reindexMenuEntries(self):
        """Recalcule les indices d'après les identités Tcl de UICommand."""
        for entry in list(self._menu_entries.values()):
            command = entry["command"]
            indices = command.menuIndices(self)
            if indices:
                entry["index"] = indices[0]
            else:
                self.forgetUICommand(command)

    def forgetUICommand(self, command):
        """Retire uniquement une commande qui n'a plus d'entrée dans ce menu."""
        if command.menuIndices(self):
            return
        self._menu_entries.pop(id(command), None)
        registry = getattr(self, "_uicommand_registry", None)
        if registry is not None:
            registry.commands.pop(id(command), None)
        if self._dispatcher is not None:
            self._dispatcher.unregister(self, command)
        self._accels[:] = list(dict.fromkeys(
            sequence for entry in self._menu_entries.values()
            for sequence in entry["command"].accelerators()))

    def delete(self, index1, index2=None):
        """Supprime une plage et nettoie les références, même via Tk.delete()."""
        first = self.index(index1)
        last = self.index(index1 if index2 is None else index2)
        if first is None or last is None or first > last:
            return
        cascades = [submenu for index, submenu in self._cascadeEntries()
                    if first <= index <= last]
        tk.Menu.delete(self, index1, index2)
        self._reindexMenuEntries()
        remaining = {str(submenu) for _, submenu in self._cascadeEntries()}
        for submenu in cascades:
            if str(submenu) in remaining:
                continue
            self._submenu_images.pop(str(submenu), None)
            self._submenus = {name: obj for name, obj in self._submenus.items()
                              if obj is not submenu}
            # Un menu externe peut être partagé et reste à son propriétaire.
            if submenu.master is self and submenu.winfo_exists():
                submenu.destroy()

    def DestroyItem(self, menuItem_id):
        """Compatibilité : l'identifiant est un index Tk, pas un ID wx."""
        self.delete(menuItem_id)

    def clearMenu(self):
        """Supprime les entrées, les sous-menus possédés et leurs raccourcis."""
        self.delete(int(bool(self._tearoff)), tk.END)
        for child in list(self.winfo_children()):
            if isinstance(child, tk.Menu) and child.winfo_exists():
                child.destroy()
        self._unbindAccelerators()
        self._menu_entries.clear()
        self._submenus.clear()
        self._submenu_images.clear()
        registry = getattr(self, "_uicommand_registry", None)
        if registry is not None:
            # Commands added through addToMenu directly may still be in the registry.
            for command in list(registry.commands.values()):
                command.menuIndices(self)
            registry.commands.clear()

    def _onDestroy(self, event):
        if event.widget is self:
            self._unbindAccelerators()
            self._menu_entries.clear()
            self._submenus.clear()
            self._submenu_images.clear()
            self._post_callbacks.clear()

    def destroy(self):
        if self._destroying:
            return
        self._destroying = True
        try:
            if self.winfo_exists():
                self.clearMenu()
                tk.Menu.destroy(self)
        except tk.TclError:
            log.debug("Menu already destroyed", exc_info=True)

    def accelerators(self):
        """Retourne les séquences Tk propres au menu et à ses cascades."""
        sequences = [sequence for entry in self._menu_entries.values()
                     for sequence in entry["command"].accelerators()]
        for _, submenu in self._cascadeEntries():
            if isinstance(submenu, Menu):
                sequences.extend(submenu.accelerators())
        return list(dict.fromkeys(sequences))

    def bindAccelerator(self, uiCommand):
        """Un seul propriétaire : la barre principale, jamais les popups."""
        if self._dispatcher is None:
            return None
        for sequence in uiCommand.accelerators():
            if sequence not in self._accels:
                self._accels.append(sequence)
            self._dispatcher.register(self, uiCommand, sequence)

    def _unbindAccelerators(self):
        if self._dispatcher is not None:
            self._dispatcher.unregister(self)
        self._accels.clear()

    @staticmethod
    def _convertAcceleratorToTkSequence(accelerator):
        return base_uicommandtk.UICommand._convert_accelerator(accelerator)

    @staticmethod
    def _splitMenuText(menu_text):
        label, _, accelerator = str(menu_text or "").partition("\t")
        return label, accelerator.strip() or None

    def _commandAccelerator(self, uiCommand):
        return uiCommand._menu_options()["accelerator"]

    def _commandLabel(self, uiCommand):
        return uiCommand._menu_options()["label"]

    def _shortcutIsCurrent(self, command):
        parent = self.master
        while isinstance(parent, Menu):
            if isinstance(parent, DynamicMenuThatGetsUICommandsFromViewer):
                if parent._activeViewer() is not parent._built_viewer:
                    return False
            parent = parent.master
        return bool(command.menuIndices(self))

    def _invokeUICommand(self, uiCommand, event=None):
        """Exécute exactement une activation, en conservant l'événement Tk."""
        if uiCommand._safe_enabled(event):
            uiCommand.onCommandActivate(event)
            return "break"
        return None

    def updateUICommandEntry(self, uiCommand):
        if not uiCommand.menuIndices(self):
            return False
        uiCommand._refresh_once()
        return True

    def updateUICommandEntries(self):
        """Synchronise l'état, les variables radio/check et les libellés."""
        self._reindexMenuEntries()
        commands = {key: entry["command"] for key, entry in self._menu_entries.items()}
        registry = getattr(self, "_uicommand_registry", None)
        if registry is not None:
            commands.update(registry.commands)
        for command in commands.values():
            self.updateUICommandEntry(command)
        self._updateSubmenuStates()

    def add_h_separator(self):
        self.add_separator()

    def invokeMenuItem(self, menuItem):
        self.updateUICommandEntries()
        return self.invoke(menuItem)

    def openMenu(self, x=None, y=None):
        """Sans coordonnées : prépare le menu ; sinon ouvre un menu popup."""
        if x is None and y is None:
            self._beforePost()
            self.updateUICommandEntries()
        elif x is not None and y is not None:
            self.post(x, y)
        else:
            raise ValueError("Both coordinates are required")


class DynamicMenu(Menu):
    """Construit à l'ouverture : pas d'abonnement permanent ni d'after orphelin."""

    def __init__(self, parent, parent_mainwindow, parentMenu=None, labelInParentMenu=""):
        super().__init__(parent, parent_mainwindow=parent_mainwindow)
        self._parent = parent
        self._parent_mainwindow = self.mainWindow()
        self._parentMenu = parentMenu
        self._labelInParentMenu = base_uicommandtk.UICommand._parse_label(labelInParentMenu)[0]
        self.registerForMenuUpdate()

    def registerForMenuUpdate(self):
        """Compatibilité : la reconstruction se fait dans le postcommand natif."""

    def onUpdateMenu(self, newValue=None, sender=None):
        """Notification éventuelle : aucune opération Tcl hors du thread Tk.

        Les menus sont relus systématiquement à l'ouverture ; les notifications
        n'ont donc pas besoin de programmer un rappel.
        """

    def _prepareMenu(self):
        self.updateMenu()

    def updateMenu(self):
        if self._menu_update_in_progress:
            return
        self._menu_update_in_progress = True
        try:
            self.updateMenuItems()
        except Exception:
            log.exception("Unable to rebuild %s", type(self).__name__)
            self.clearMenu()
            self.add_command(label=_("Menu unavailable"), state=tk.DISABLED)
        finally:
            self._menu_update_in_progress = False

    def updateMenuItems(self):
        commands = tuple(self.getUICommands() or ())
        self.clearMenu()
        self.fillMenu(commands)
        if self.index(tk.END) is None:
            self.add_command(label=_("No items available"), state=tk.DISABLED)

    def fillMenu(self, uiCommands):
        self.appendUICommands(*uiCommands)

    def getUICommands(self):
        raise NotImplementedError

    def enabled(self):
        return True


class DynamicMenuThatGetsUICommandsFromViewer(DynamicMenu):
    """Menu dont les actions sont fournies par le viewer actif."""

    def __init__(self, viewer, parentMenu=None, parent_mainwindow=None, labelInParentMenu=""):
        self._viewer = viewer
        self._built_viewer = None
        super().__init__(parentMenu, parent_mainwindow, parentMenu, labelInParentMenu)

    def _activeViewer(self):
        active = getattr(self._viewer, "activeViewer", None)
        return active() if callable(active) else self._viewer

    def _viewerCommands(self, getter, capability=None):
        viewer = self._activeViewer()
        if viewer is None:
            return ()
        if capability and not self._viewerCapability(capability):
            return ()
        method = getattr(viewer, getter, None)
        return tuple(method() or ()) if callable(method) else ()

    def _viewerCapability(self, name):
        method = getattr(self._activeViewer(), name, None)
        return bool(method()) if callable(method) else False

    def updateMenuItems(self):
        self._built_viewer = self._activeViewer()
        super().updateMenuItems()

    def _shortcutIsCurrent(self, command):
        return self._activeViewer() is self._built_viewer and super()._shortcutIsCurrent(command)



class MainMenu(Menu):
    """
    Le menu principal de l'application Task Coach, adapté pour Tkinter.

    Classe principale pour la barre de menus.

    Ce menu regroupe plusieurs menus, tels que
    les menus Fichier, Éditer, Affichage, Nouveau, Actions et Aide,
    ainsi que leurs sous-menus respectifs.

    """

    def __init__(self, parent, parent_window, settings, iocontroller, viewerContainer, taskFile):
        super().__init__(parent, parent_mainwindow=parent_window)
        self._dispatcher = _ShortcutDispatcher(parent_window)
        self.taskFile = taskFile
        self.settings = self._settings = settings
        self.viewerContainer = viewerContainer
        self._iocontroller = iocontroller
        self.parent = parent
        self.parent_window = parent_window
        try:
            self._create_menus()
        except Exception:
            self.destroy()
            raise

    def _create_menus(self):
        """Construit les six menus, dans l'ordre historique."""
        window = self.mainWindow()
        specs = (
            (_("&File"), FileMenu, self.settings, self._iocontroller, self.viewerContainer),
            (_("&Edit"), EditMenu, self.settings, self._iocontroller, self.viewerContainer),
            (_("&View"), ViewMenu, self.settings, self.viewerContainer, self.taskFile),
            (_("&New"), NewMenu, self.settings, self.taskFile, self.viewerContainer),
            (_("&Actions"), ActionMenu, self.settings, self.taskFile, self.viewerContainer),
            (_("&Help"), HelpMenu, self.settings, self._iocontroller),
        )
        for label, factory, *args in specs:
            self.appendMenu(label, factory(self, window, *args))


class FileMenu(Menu):
    """
    Classe pour le menu "Fichier", adapté pour Tkinter.
    """

    def __init__(
        self, parent, parent_window, settings, iocontroller, viewerContainer
    ):
        log.info("FileMenu : Création du menu Fichier.")
        log.info(
            f"FileMenu : self={self.__class__.__name__}, parent={parent.__class__.__name__}, parent_window={parent_window.__class__.__name__ if parent_window else 'None'}."
        )
        super().__init__(parent, parent_mainwindow=parent_window, tearoff=0)
        self.parent = parent
        self.__window = parent_window
        self.settings = settings
        self._iocontroller = iocontroller
        self._viewerContainer = viewerContainer
        self.add_file_commands()

    def add_file_commands(self):
        """Ajoute les commandes spécifiques au menu Fichier."""
        log.debug("FileMenu.add_file_commands : Ajout des commandes.")
        self.appendUICommands(
            uicommand.FileOpen(iocontroller=self._iocontroller),
            uicommand.FileMerge(iocontroller=self._iocontroller),
            uicommand.FileClose(iocontroller=self._iocontroller),
            None,
            uicommand.FileSave(iocontroller=self._iocontroller),
            uicommand.FileMergeDiskChanges(iocontroller=self._iocontroller),
            uicommand.FileSaveAs(iocontroller=self._iocontroller),
            uicommand.FileSaveSelection(
                iocontroller=self._iocontroller, viewer=self._viewerContainer
            ),
        )
        if not self.settings.getboolean("feature", "syncml"):
            self.appendUICommands(
                uicommand.FilePurgeDeletedItems(
                    iocontroller=self._iocontroller
                )
            )
        self.appendUICommands(
            None,
            uicommand.FileSaveSelectedTaskAsTemplate(
                iocontroller=self._iocontroller,
                viewer=self._viewerContainer,
            ),
            uicommand.FileImportTemplate(iocontroller=self._iocontroller),
            uicommand.FileEditTemplates(settings=self.settings),
            None,
            uicommand.PrintPageSetup(settings=self.settings),
            uicommand.PrintPreview(
                viewer=self._viewerContainer, settings=self.settings
            ),
            uicommand.Print(
                viewer=self._viewerContainer, settings=self.settings
            ),
            None,  # Séparateur
        )
        self.appendMenu(_("&Import"), ImportMenu(self, self.mainWindow(), self._iocontroller))
        self.appendMenu(_("&Export"), ExportMenu(self, self.mainWindow(), self._iocontroller, self.settings), "export")
        self.appendMenu(_("Recent &files"), RecentFilesMenu(self, self.mainWindow(), self.settings, self._iocontroller))
        self.appendUICommands(
            None,
            uicommand.FileManageBackups(
                iocontroller=self._iocontroller, settings=self.settings
            ),
        )
        if self.settings.getboolean("feature", "syncml"):
            try:
                import taskcoachlib.syncml.core  # pylint: disable=W0612,W0404
            except ImportError:
                pass
            else:
                self.appendUICommands(
                    uicommand.FileSynchronize(
                        iocontroller=self._iocontroller, settings=self.settings
                    )
                )
        self.appendUICommands(
            None,
            uicommand.FileQuit(),
        )
        log.debug("FileMenu : ajouté avec succès !")


class RecentFilesMenu(DynamicMenu):
    """Liste des fichiers récents, reconstruite à partir de la configuration."""

    def __init__(self, parent, parent_window, settings, iocontroller):
        self.settings = settings
        self.iocontroller = iocontroller
        super().__init__(parent, parent_window)

    def _recentFiles(self):
        limit = max(0, self.settings.getint("file", "maxrecentfiles"))
        return self.settings.getlist("file", "recentfiles")[:limit]

    def getUICommands(self):
        commands = []
        for index, filename in enumerate(self._recentFiles(), 1):
            command = uicommand.RecentFileOpen(filename=filename, index=index,
                                              iocontroller=self.iocontroller)
            command.menuText = f"&{index} {filename.replace('&', '&&')}"
            commands.append(command)
        return commands

    def enabled(self):
        return bool(self._recentFiles())


class ExportMenu(Menu):
    """
    Le sous-menu "Exporter", adapté pour Tkinter.
    """

    def __init__(self, parent, parent_window, iocontroller, settings):
        log.info("ExportMenu.__int__ : Création du menu Exporter.")
        log.info(
            f"ExportMenu.__init__ : self={self.__class__.__name__}, parent={parent.__class__.__name__}, parent_window={parent_window.__class__.__name__ if parent_window else 'None'}."
        )
        super().__init__(parent, parent_mainwindow=parent_window, tearoff=0)

        self.appendUICommands(
            uicommand.FileExportAsHTML(
                iocontroller=iocontroller, settings=settings
            ),
            uicommand.FileExportAsCSV(
                iocontroller=iocontroller, settings=settings
            ),
            uicommand.FileExportAsICalendar(
                iocontroller=iocontroller, settings=settings
            ),
            uicommand.FileExportAsTodoTxt(
                iocontroller=iocontroller, settings=settings
            ),
        )


class ImportMenu(Menu):
    """
    Le sous-menu "Importer", adapté pour Tkinter.
    """

    def __init__(self, parent, parent_window, iocontroller):
        log.info("ImportMenu : Création du menu Importer.")
        log.info(
            f"ImportMenu : self={self.__class__.__name__}, parent={parent.__class__.__name__}, parent_window={parent_window.__class__.__name__ if parent_window else 'None'}."
        )
        super().__init__(parent, parent_mainwindow=parent_window, tearoff=0)
        self.appendUICommands(
            uicommand.FileImportCSV(iocontroller=iocontroller),
            uicommand.FileImportTodoTxt(iocontroller=iocontroller),
        )


class TaskTemplateMenu(DynamicMenu):
    """Modèles de tâches relus à chaque ouverture ; un modèle invalide est isolé."""

    def __init__(self, parent, parent_window, taskList, settings):
        self.settings = settings
        self.taskList = taskList
        super().__init__(parent, parent_window)

    def onTemplatesSaved(self):
        self.onUpdateMenu()

    def getUICommands(self):
        path = self.settings.pathToTemplatesDir()
        commands = []
        for name in persistence.TemplateList(path).names():
            try:
                commands.append(uicommand.TaskTemplateNew(ospath.join(path, name), taskList=self.taskList, settings=self.settings))
            except Exception:
                log.exception("Invalid task template: %s", name)
        return commands


class EditMenu(Menu):
    """
    Le menu "Édition", adapté pour Tkinter.
    """

    def __init__(
        self, parent, parent_window, settings, iocontroler, viewerContainer
    ):
        log.info("EditMenu : Création du menu Édition.")
        super().__init__(parent, parent_mainwindow=parent_window, tearoff=0)
        self.appendUICommands(
            uicommand.EditUndo(),
            uicommand.EditRedo(),
            None,
            uicommand.EditCut(viewer=viewerContainer),
            uicommand.EditCopy(viewer=viewerContainer),
            uicommand.EditPaste(),
            uicommand.EditPasteAsSubItem(viewer=viewerContainer),
            None,
            uicommand.Edit(viewer=viewerContainer),
            uicommand.Delete(viewer=viewerContainer),
            None,
        )
        self.appendMenu(_("&Select"), SelectMenu(self, parent_window, viewerContainer))
        self.appendUICommands(None, uicommand.EditPreferences(settings=settings))


class SelectMenu(Menu):
    def __init__(self, parent, parent_window, viewerContainer):
        log.debug("Création du menu Select/Sélectionner.")

        super().__init__(parent, parent_mainwindow=parent_window)
        kwargs = dict(viewer=viewerContainer)
        self.appendUICommands(
            uicommand.SelectAll(**kwargs), uicommand.ClearSelection(**kwargs)
        )


class ViewMenu(Menu):
    """
    Menu View/Affichage dans Task Coach.

    Ce menu contient des options pour gérer l'affichage, les modes de vue, les filtres, les colonnes, etc.
    """

    def __init__(
        self, parent, parent_window, settings, viewerContainer, taskFile
    ):
        """
        Initialise le menu Voir avec divers sous-menus comme les options d'affichage et les colonnes.

        Args :
            parent :
            parent_window :
            settings :
            viewerContainer :
            taskFile :
        """
        log.info(
            f"ViewMenu : Création du menu View/Affichage. {self.__class__.__name__}"
        )

        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendMenu(
            _("&New viewer"),
            ViewViewerMenu(self, parent_window, settings, viewerContainer, taskFile
            ),
        )
        self.appendMenu(  # Nouveau sous-menu des viewers visibles
            _("&Visible viewers"),
            ViewerVisibilityMenu(
                self,
                parent_window,
                viewerContainer,
            ),
        )
        activateNextViewer = uicommand.ActivateViewer(
            viewer=viewerContainer,
            menuText=_("&Activate next viewer\tCtrl+PgDn"),
            helpText=help.viewNextViewer,
            forward=True,
            bitmap="activatenextviewer",
        )
        activatePreviousViewer = uicommand.ActivateViewer(
            viewer=viewerContainer,
            menuText=_("Activate &previous viewer\tCtrl+PgUp"),
            helpText=help.viewPreviousViewer,
            forward=False,
            bitmap="activatepreviousviewer",
        )
        self.appendUICommands(
            activateNextViewer,
            activatePreviousViewer,
            uicommand.RenameViewer(viewer=viewerContainer),
        )
        self.appendMenu(_("&Move viewer"), MoveViewerMenu(self, parent_window, viewerContainer))
        self.appendUICommands(None)
        self.appendMenu(
            _("&Mode"), ModeMenu(viewerContainer, self, parent_window, _("&Mode"))
        )

        self.appendMenu(
            _("&Filter"), FilterMenu(viewerContainer, self, parent_window, _("&Filter"))
        )
        self.appendMenu(
            _("&Sort"), SortMenu(viewerContainer, self, parent_window, _("&Sort"))
        )
        self.appendMenu(
            _("&Columns"), ColumnMenu(viewerContainer, self, parent_window, _("&Columns"))
        )
        self.appendMenu(
            _("&Rounding"),
            RoundingMenu(viewerContainer, self, parent_window, _("&Rounding")),
        )
        self.appendUICommands(None)
        self.appendMenu(
            _("&Tree options"),
            ViewTreeOptionsMenu(self, parent_window, viewerContainer),
        )
        self.appendUICommands(None)
        self.appendMenu(
            _("Main toolbar"), ToolBarMenu(self, parent_window, settings)
        )
        self.appendUICommands(
            settings_uicommandtk.UICheckCommand(
                settings=settings,
                section="view",
                setting="viewertoolbars",
                menuText=_("Viewer toolbars"),
                helpText=_("Show/hide viewer toolbars"),
            ),
            settings_uicommandtk.UICheckCommand(
                settings=settings,
                menuText=_("Status&bar"),
                helpText=_("Show/hide status bar"),
                setting="statusbar",
            )
        )
        self.appendUICommands(None, uicommand.ResetWindowLayout())
        log.debug("ViewMenu initialisé avec succès !")


class ViewerVisibilityMenu(Menu):
    """Menu dynamique de visibilité des visualiseurs.

    Permet de masquer et de réafficher les visualiseurs
    existants sans les détruire ni modifier leur position
    dans la perspective AUI.
    """

    def __init__(
        self,
        parent,
        parent_window,
        viewerContainer,
    ):
        """Initialise le menu et son actualisation dynamique.

        Args:
            parent: Menu parent.
            parent_window: Fenêtre principale Tkinter.
            viewerContainer: Conteneur des visualiseurs.
        """
        super().__init__(
            parent,
            parent_mainwindow=parent_window,
        )

        self._viewerContainer = viewerContainer
        self._viewer_variables = []


    def updateMenuItems(self):
        """Actualise les entrées avant l'ouverture du menu."""
        self._viewerContainer.populateViewerVisibilityMenu(
            self
        )

    def _prepareMenu(self):
        self.updateMenuItems()


class ViewViewerMenu(Menu):
    """Expose uniquement les classes validées par factorytk."""

    def __init__(self, parent, parent_window, settings, viewerContainer, taskFile):
        super().__init__(parent, parent_mainwindow=parent_window)
        from taskcoachlib.guitk.viewer.factorytk import supportedViewerClasses
        specs = {
            "Taskviewer": (_("&Task"), _("Open a new tab with a viewer that displays tasks")),
            "TaskStatsViewer": (_("Task &statistics"), _("Open a new tab with a viewer that displays task statistics")),
            "SquareTaskViewer": (_("Task &square map"), _("Open a new tab with a viewer that displays tasks in a square map")),
            "TimelineViewer": (_("T&imeline"), _("Open a new tab with a viewer that displays a timeline of tasks and effort")),
            "CalendarViewer": (_("&Calendar"), _("Open a new tab with a viewer that displays tasks in a calendar")),
            "HierarchicalCalendarViewer": (_("&Hierarchical calendar"), _("Open a new tab with a viewer that displays task hierarchy in a calendar")),
            "CategoryViewer": (_("&Category"), _("Open a new tab with a viewer that displays categories")),
            "Categoryviewer": (_("&Category"), _("Open a new tab with a viewer that displays categories")),
            "Effortviewer": (_("&Effort"), _("Open a new tab with a viewer that displays efforts")),
            "EffortViewerForSelectedTasks": (_("Eff&ort for selected task(s)"), _("Open a new tab with a viewer that displays efforts for the selected task")),
            "Noteviewer": (_("&Note"), _("Open a new tab with a viewer that displays notes")),
            "TaskInterdepsViewer": (_("&Dependency Graph"), _("Open a dependency graph viewer")),
        }
        for cls in supportedViewerClasses():
            label, description = specs.get(cls.__name__, (cls.__name__, cls.__name__))
            factory = (uicommand.ViewEffortViewerForSelectedTask
                       if cls.__name__ == "EffortViewerForSelectedTasks" else uicommand.ViewViewer)
            self.appendUICommand(factory(viewer=viewerContainer, taskFile=taskFile,
                                         settings=settings, viewerClass=cls,
                                         menuText=label, helpText=description))


class MoveViewerMenu(Menu):
    """Déplace le visualiseur actif par l'intermédiaire du gestionnaire AUI Tk."""

    def __init__(self, parent, parent_window, viewerContainer):
        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendUICommands(
            uicommand.MoveViewerLeft(viewer=viewerContainer),
            uicommand.MoveViewerRight(viewer=viewerContainer),
            uicommand.MoveViewerTop(viewer=viewerContainer),
            uicommand.MoveViewerBottom(viewer=viewerContainer), None,
            uicommand.MoveViewerLeftOuter(viewer=viewerContainer),
            uicommand.MoveViewerRightOuter(viewer=viewerContainer),
            uicommand.MoveViewerTopOuter(viewer=viewerContainer),
            uicommand.MoveViewerBottomOuter(viewer=viewerContainer), None,
            uicommand.MoveViewerCenter(viewer=viewerContainer),
        )


class ViewTreeOptionsMenu(Menu):
    def __init__(self, parent, parent_window, viewerContainer):
        log.info(
            "ViewTreeOptionsMenu : Création du menu des Options de vue Arborescente."
        )

        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendUICommands(
            uicommand.ViewExpandAll(viewer=viewerContainer),
            uicommand.ViewCollapseAll(viewer=viewerContainer),
        )


class ModeMenu(DynamicMenuThatGetsUICommandsFromViewer):
    """Options du visualiseur actif : getModeUICommands."""

    def enabled(self):
        return self._viewerCapability("hasModes")

    def getUICommands(self):
        return self._viewerCommands("getModeUICommands", "hasModes")


class FilterMenu(DynamicMenuThatGetsUICommandsFromViewer):
    """Options du visualiseur actif : getFilterUICommands."""

    def enabled(self):
        return self._viewerCapability("isFilterable")

    def getUICommands(self):
        return self._viewerCommands("getFilterUICommands", "isFilterable")


class ColumnMenu(DynamicMenuThatGetsUICommandsFromViewer):
    """Options du visualiseur actif : getColumnUICommands."""

    def enabled(self):
        return self._viewerCapability("hasHideableColumns")

    def getUICommands(self):
        return self._viewerCommands("getColumnUICommands", "hasHideableColumns")


class SortMenu(DynamicMenuThatGetsUICommandsFromViewer):
    """Options du visualiseur actif : getSortUICommands."""

    def enabled(self):
        return self._viewerCapability("isSortable")

    def getUICommands(self):
        return self._viewerCommands("getSortUICommands", "isSortable")


class RoundingMenu(DynamicMenuThatGetsUICommandsFromViewer):
    """Options du visualiseur actif : getRoundingUICommands."""

    def enabled(self):
        return self._viewerCapability("supportsRounding")

    def getUICommands(self):
        return self._viewerCommands("getRoundingUICommands", "supportsRounding")


class _ToolbarSizeCommand(settings_uicommandtk.UIRadioCommand):
    """Utilise des jetons Tcl scalaires pour les tuples de tailles et None."""

    def isSettingChecked(self):
        """Compare les valeurs Python, indépendamment du format du fichier INI."""
        section, setting = self._setting_location()
        current = self.settings.getvalue(section, setting)
        if current is False or current is None:
            current = None
        elif current is True:
            current = (22, 22)
        elif isinstance(current, int):
            current = (current, current)
        elif isinstance(current, list):
            current = tuple(current)
        return current == ast.literal_eval(self.value)

    def doCommand(self, event=None):
        section, setting = self._setting_location()
        # Tk stores a scalar token; the settings API receives the Python value.
        try:
            if not self.isSettingChecked():
                return self.settings.setvalue(section, setting, ast.literal_eval(self.value))
        finally:
            self._sync_variable()


class ToolBarMenu(Menu):
    """
    Création du menu de ToolBar.
    """

    def __init__(self, parent, parent_window, settings):
        log.info("Création du menu de la Barre d'Outils.")

        super().__init__(parent, parent_mainwindow=parent_window)
        toolbarCommands = []  # ?
        for value, menuText, helpText in [
            (None, _("&Hide"), _("Hide the toolbar")),
            (
                (16, 16),
                _("&Small images"),
                _("Small images (16x16) on the toolbar"),
            ),
            (
                (22, 22),
                _("&Medium-sized images"),
                _("Medium-sized images (22x22) on the toolbar"),
            ),
            (
                (32, 32),
                _("&Large images"),
                _("Large images (32x32) on the toolbar"),
            ),
        ]:
            toolbarCommands.append(
                _ToolbarSizeCommand(
                    settings=settings,
                    setting="toolbar",
                    value=str(value),
                    menuText=menuText,
                    helpText=helpText,
                )
            )
        self.appendUICommands(*toolbarCommands)
        self.appendUICommands(None)
        for side, label, help_text in (
            ("top", _("Toolbar at the top"), _("Move the main toolbar to the top")),
            ("bottom", _("Toolbar at the bottom"), _("Move the main toolbar to the bottom")),
        ):
            self.appendUICommand(settings_uicommandtk.UIRadioCommand(
                settings=settings, section="view", setting="toolbarposition",
                value=side, menuText=label, helpText=help_text,
            ))


class NewMenu(Menu):
    """
    Création du menu Nouveau dans la barre de Menu.
    """

    def __init__(
        self, parent, parent_window, settings, taskFile, viewerContainer
    ):
        log.info("Création du menu New/Nouveau.")

        super().__init__(parent, parent_mainwindow=parent_window)
        tasks = taskFile.tasks()
        self.appendUICommands(
            uicommand.TaskNew(taskList=tasks, settings=settings),
            uicommand.NewTaskWithSelectedTasksAsPrerequisites(
                taskList=tasks, viewer=viewerContainer, settings=settings
            ),
            uicommand.NewTaskWithSelectedTasksAsDependencies(
                taskList=tasks, viewer=viewerContainer, settings=settings
            ),
        )
        self.appendMenu(
            _("New task from &template"),
            TaskTemplateMenu(self, parent_window, taskList=tasks, settings=settings
            ),
        )
        self.appendUICommands(
            None,
            uicommand.EffortNew(
                viewer=viewerContainer,
                effortList=taskFile.efforts(),
                taskList=tasks,
                settings=settings,
            ),
            uicommand.CategoryNew(
                categories=taskFile.categories(), settings=settings
            ),
            uicommand.NoteNew(notes=taskFile.notes(), settings=settings),
            None,
            uicommand.NewSubItem(viewer=viewerContainer),
        )
        log.debug("NewMenu : devrait être ajouté !")


class ActionMenu(Menu):
    def __init__(
        self, parent, parent_window, settings, taskFile, viewerContainer
    ):
        log.info("Création du menu Action.")

        super().__init__(parent, parent_mainwindow=parent_window)
        tasks = taskFile.tasks()
        efforts = taskFile.efforts()
        categories = taskFile.categories()

        self._check_var = tk.BooleanVar(master=self)
        self.appendUICommands(
            uicommand.AddAttachment(viewer=viewerContainer, settings=settings),
            uicommand.OpenAllAttachments(
                viewer=viewerContainer, settings=settings
            ),
            None,
            uicommand.AddNote(viewer=viewerContainer, settings=settings),
            uicommand.OpenAllNotes(viewer=viewerContainer, settings=settings),
            None,
            uicommand.Mail(viewer=viewerContainer),
            None,
        )
        self.appendMenu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                parent=self,
                parent_window=parent_window,
                categories=categories,
                viewer=viewerContainer,
            ),
        )
        self.appendUICommands(
            None,
            uicommand.TaskMarkInactive(
                settings=settings, viewer=viewerContainer
            ),
            uicommand.TaskMarkActive(
                settings=settings, viewer=viewerContainer
            ),
            uicommand.TaskMarkCompleted(
                settings=settings, viewer=viewerContainer
            ),
            None,
        )
        self.appendMenu(
            _("Change task &priority"),
            TaskPriorityMenu(self, parent_window, tasks, viewerContainer),
        )
        self.appendUICommands(
            None,
            uicommand.EffortStart(viewer=viewerContainer, taskList=tasks),
            uicommand.EffortStop(
                viewer=viewerContainer, effortList=efforts, taskList=tasks
            ),
            uicommand.EditTrackedTasks(taskList=tasks, settings=settings),
        )

    def Check(self, checked):
        """Méthode de compatibilité wxPython pour cocher/décocher le menu"""
        if hasattr(self, "_check_var"):
            self._check_var.set(checked)


class TaskPriorityMenu(Menu):
    def __init__(self, parent, parent_window, taskList, viewerContainer):
        log.info("Création du menu Priorité de Tâche.")

        super().__init__(parent, parent_mainwindow=parent_window)
        kwargs = dict(taskList=taskList, viewer=viewerContainer)
        self.appendUICommands(
            uicommand.TaskIncPriority(**kwargs),
            uicommand.TaskDecPriority(**kwargs),
            uicommand.TaskMaxPriority(**kwargs),
            uicommand.TaskMinPriority(**kwargs),
        )


class HelpMenu(Menu):
    def __init__(self, parent, parent_window, settings, iocontroller):
        log.info("Création du menu Help/Aide.")

        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendUICommands(
            uicommand.Help(),
            uicommand.FAQ(),
            uicommand.Tips(settings=settings),
            uicommand.Anonymize(iocontroller=iocontroller),
            None,
            uicommand.RequestSupport(),
            uicommand.ReportBug(),
            uicommand.RequestFeature(),
            None,
            uicommand.HelpTranslate(),
            uicommand.Donate(),
            None,
            uicommand.HelpAbout(),
            uicommand.CheckForUpdate(settings=settings),
            uicommand.HelpLicense(),
        )
        log.debug("HelpMenu : devrait être ajouté !")


class TaskBarMenu(Menu):
    """Menu Tk de notification, si l'intégration tray fournit un widget Tk."""

    def __init__(self, taskBarIcon, settings, taskFile, viewer):
        super().__init__(taskBarIcon)
        window = self.mainWindow()
        tasks, efforts = taskFile.tasks(), taskFile.efforts()
        self.appendUICommands(uicommand.TaskNew(taskList=tasks, settings=settings))
        self.appendMenu(_("New task from &template"), TaskTemplateMenu(self, window, tasks, settings))
        self.appendUICommands(None,
            uicommand.EffortNew(viewer=viewer, effortList=efforts, taskList=tasks, settings=settings),
            uicommand.CategoryNew(categories=taskFile.categories(), settings=settings),
            uicommand.NoteNew(notes=taskFile.notes(), settings=settings), None)
        self.appendMenu(_("&Start tracking effort"), StartEffortForTaskMenu(self, tasks))
        self.appendUICommands(uicommand.EffortStop(viewer=viewer, effortList=efforts, taskList=tasks),
                              None, uicommand.MainWindowRestore(), uicommand.FileQuit())


class ToggleCategoryMenu(DynamicMenu):
    """Reconstruit les catégories et sous-catégories à chaque ouverture."""

    def __init__(self, parent, parent_window, categories, viewer):
        self.categories = categories
        self.viewer = viewer
        super().__init__(parent, parent_window)

    def getUICommands(self, categories=None):
        if categories is None:
            categories = self.categories.rootItems()
        return [uicommand.ToggleCategory(category=item, viewer=self.viewer)
                for item in sorted(categories, key=lambda item: item.subject().casefold())]

    def fillMenu(self, categories):
        self.addMenuItemsForCategories(categories, self)

    def updateMenuItems(self):
        categories = tuple(self.categories.rootItems())
        self.clearMenu()
        self.fillMenu(categories)
        if not categories:
            self.add_command(label=_("No items available"), state=tk.DISABLED)

    def addMenuItemsForCategories(self, categories, menuToAdd):
        categories = sorted(categories, key=lambda item: item.subject().casefold())
        menuToAdd.appendUICommands(*self.getUICommands(categories))
        children = [item for item in categories if item.children()]
        if children:
            menuToAdd.add_separator()
        for item in children:
            submenu = Menu(menuToAdd, self.mainWindow())
            self.addMenuItemsForCategories(item.children(), submenu)
            menuToAdd.appendMenu(self.subMenuLabel(item), submenu)

    @staticmethod
    def subMenuLabel(category):
        return _("%s (subcategories)") % category.subject().replace("&", "&&")

    def enabled(self):
        return bool(self.categories.rootItems())


class StartEffortForTaskMenu(DynamicMenu):
    """Démarrage du suivi pour une tâche non terminée et ses descendants."""

    def __init__(self, taskBarIcon, tasks, parentMenu=None, labelInParentMenu=""):
        self.tasks = tasks
        super().__init__(taskBarIcon, taskBarIcon.winfo_toplevel(), parentMenu, labelInParentMenu)

    def getUICommands(self):
        return [uicommand.EffortStartForTask(task=item, taskList=self.tasks)
                for item in self._trackableRootTasks()]

    def fillMenu(self, task):
        self.addMenuItemForTask(task, self)

    def updateMenuItems(self):
        tasks = sorted(self._trackableRootTasks(), key=lambda item: item.subject().casefold())
        self.clearMenu()
        for item in tasks:
            self.fillMenu(item)
        if not tasks:
            self.add_command(label=_("No items available"), state=tk.DISABLED)

    def addMenuItemForTask(self, task, menuItem):
        menuItem.appendUICommand(uicommand.EffortStartForTask(task=task, taskList=self.tasks))
        children = sorted((child for child in task.children()
                           if child in self.tasks and not child.completed()),
                          key=lambda child: child.subject().casefold())
        if children:
            submenu = Menu(menuItem, self.mainWindow())
            for child in children:
                self.addMenuItemForTask(child, submenu)
            menuItem.appendMenu(_("%s (subtasks)") % task.subject().replace("&", "&&"), submenu)

    def enabled(self):
        return bool(self._trackableRootTasks())

    def _trackableRootTasks(self):
        return [item for item in self.tasks.rootItems() if not item.completed()]


class TaskPopupMenu(Menu):
    """
    Menu contextuel pour les tâches dans Task Coach.

    Ce menu contextuel est utilisé pour afficher des options d'action sur les tâches telles que couper, copier, coller, ajouter une note, etc.

    Méthodes :
        __init__ (self, mainwindow, settings, tasks, efforts, categories, taskViewer) :
            Initialise le menu contextuel des tâches.
    """

    def __init__(
        self,
        parent,
        settings,
        tasks,
        efforts,
        categories,
        taskViewer,
        parent_window=None,
        **kwargs,
    ):
        log.info("TaskPopupMenu : Création du menu Popup de Tâche.")
        super().__init__(parent, parent_mainwindow=parent_window, **kwargs)

        self.appendUICommands(
            uicommand.EditCut(viewer=taskViewer),
            uicommand.EditCopy(viewer=taskViewer),
            uicommand.EditPaste(),
            uicommand.EditPasteAsSubItem(viewer=taskViewer),
            None,
            uicommand.Edit(viewer=taskViewer),
            uicommand.Delete(viewer=taskViewer),
            None,
            uicommand.AddAttachment(viewer=taskViewer, settings=settings),
            uicommand.OpenAllAttachments(viewer=taskViewer, settings=settings),
            None,
            uicommand.AddNote(viewer=taskViewer, settings=settings),
            uicommand.OpenAllNotes(viewer=taskViewer, settings=settings),
            None,
            uicommand.Mail(viewer=taskViewer),
            None,
        )
        self.appendMenu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                parent=self,
                parent_window=parent_window,
                categories=categories,
                viewer=taskViewer,
            ),
        )
        self.appendUICommands(
            None,
            uicommand.TaskMarkInactive(settings=settings, viewer=taskViewer),
            uicommand.TaskMarkActive(settings=settings, viewer=taskViewer),
            uicommand.TaskMarkCompleted(settings=settings, viewer=taskViewer),
            None,
        )
        self.appendMenu(
            _("&Priority"),
            TaskPriorityMenu(self, parent_window, tasks, taskViewer),
        )
        self.appendUICommands(
            None,
            uicommand.EffortNew(
                viewer=taskViewer,
                effortList=efforts,
                taskList=tasks,
                settings=settings,
            ),
            uicommand.EffortStart(viewer=taskViewer, taskList=tasks),
            uicommand.EffortStop(
                viewer=taskViewer, effortList=efforts, taskList=tasks
            ),
            None,
            uicommand.NewSubItem(viewer=taskViewer),
        )
        log.info("TaskPopupMenu : Terminée - Menu Popup de Tâche créé.")


class EffortPopupMenu(Menu):
    """Menu contextuel des efforts : seules des commandes métier réelles."""

    def __init__(self, parent, tasks, efforts, settings, effortViewer):
        log.info("Création du menu Popup Effort.")

        super().__init__(parent, parent_mainwindow=parent.winfo_toplevel(), tearoff=0)
        self.tasks = tasks
        self.efforts = efforts
        self.settings = settings
        self.effortViewer = effortViewer
        self.appendUICommands(
            uicommand.EditCut(viewer=effortViewer),
            uicommand.EditCopy(viewer=effortViewer),
            uicommand.EditPaste(),
            None,
            uicommand.Edit(viewer=effortViewer),
            uicommand.Delete(viewer=effortViewer),
            None,
            uicommand.EffortNew(
                viewer=effortViewer,
                effortList=efforts,
                taskList=tasks,
                settings=settings,
            ),
            uicommand.EffortStartForEffort(
                viewer=effortViewer, taskList=tasks
            ),
            uicommand.EffortStop(
                viewer=effortViewer, effortList=efforts, taskList=tasks
            ),
        )
        log.info("EffortPopupMenu : Menu Popup Effort créé !")


class CategoryPopupMenu(Menu):
    """
    Le menu CategoryPopupMenu s’appuie fortement sur UICommandContainerMixin,
    notamment avec 'self.appendUICommands([...])'.
    """

    def __init__(
        self,
        parent,
        parent_window,
        settings,
        taskFile,
        categoryViewer,
        localOnly=False,
    ):
        log.info("Création du menu Popup Catégorie.")

        super().__init__(parent, parent_mainwindow=parent_window)
        categories = categoryViewer.presentation()
        tasks = taskFile.tasks()
        notes = taskFile.notes()
        self.appendUICommands(
            uicommand.EditCut(viewer=categoryViewer),
            uicommand.EditCopy(viewer=categoryViewer),
            uicommand.EditPaste(),
            uicommand.EditPasteAsSubItem(viewer=categoryViewer),
            None,
            uicommand.Edit(viewer=categoryViewer),
            uicommand.Delete(viewer=categoryViewer),
            None,
            uicommand.AddAttachment(viewer=categoryViewer, settings=settings),
            uicommand.OpenAllAttachments(
                viewer=categoryViewer, settings=settings
            ),
            None,
            uicommand.AddNote(viewer=categoryViewer, settings=settings),
            uicommand.OpenAllNotes(viewer=categoryViewer, settings=settings),
            None,
            uicommand.Mail(viewer=categoryViewer),
        )
        if not localOnly:
            self.appendUICommands(
                None,
                uicommand.NewTaskWithSelectedCategories(
                    taskList=tasks,
                    settings=settings,
                    categories=categories,
                    viewer=categoryViewer,
                ),
                uicommand.NewNoteWithSelectedCategories(
                    notes=notes,
                    settings=settings,
                    categories=categories,
                    viewer=categoryViewer,
                ),
            )
        self.appendUICommands(
            None, uicommand.NewSubItem(viewer=categoryViewer)
        )
        log.info("CategoryPopupMenu : Menu Popup Catégorie créé !")


class NotePopupMenu(Menu):
    def __init__(
        self, parent, parent_window, settings, categories, noteViewer
    ):
        log.info("Création du menu Popup Note.")

        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendUICommands(
            uicommand.EditCut(viewer=noteViewer),
            uicommand.EditCopy(viewer=noteViewer),
            uicommand.EditPaste(),
            uicommand.EditPasteAsSubItem(viewer=noteViewer),
            None,
            uicommand.Edit(viewer=noteViewer),
            uicommand.Delete(viewer=noteViewer),
            None,
            uicommand.AddAttachment(viewer=noteViewer, settings=settings),
            uicommand.OpenAllAttachments(viewer=noteViewer, settings=settings),
            None,
            uicommand.Mail(viewer=noteViewer),
            None,
        )
        self.appendMenu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                parent=self,
                parent_window=parent_window,
                categories=categories,
                viewer=noteViewer,
            ),
        )
        self.appendUICommands(None, uicommand.NewSubItem(viewer=noteViewer))
        log.debug("NotePopupMenu : Menu créé !")


class ColumnPopupMenuMixin(object):
    """Mixin class for column header popup menu's. These menu's get the
    column index property set by the control popping up the menu to
    indicate which column the user clicked. See
    widgets._CtrlWithColumnPopupMenuMixin."""

    def __setColumn(self, columnIndex):
        self.__columnIndex = columnIndex  # pylint: disable=W0201

    def __getColumn(self):
        """Aucun en-tête n'a encore été sélectionné à la construction."""
        return getattr(self, '_ColumnPopupMenuMixin__columnIndex', None)

    columnIndex = property(__getColumn, __setColumn)

    def getUICommands(self):
        """Les commandes de colonne sont déterminées par le viewer."""
        return [uicommand.HideCurrentColumn(menu=self, viewer=self._viewer), None,
                *self._viewer.getColumnUICommands()]


class ColumnPopupMenu(Menu, ColumnPopupMenuMixin):
    """Menu de colonne, construit après l'initialisation complète du viewer."""

    def __init__(self, parent, parent_mainwindow, viewer=None):
        Menu.__init__(self, parent, parent_mainwindow)
        adapter = getattr(parent, "getAdapter", None)
        self._viewer = viewer if viewer is not None else adapter() if callable(adapter) else parent

    def _initializeColumnMenu(self):
        if self.index(tk.END) is None:
            self.appendUICommands(*self.getUICommands())

    def _prepareMenu(self):
        self._initializeColumnMenu()


class EffortViewerColumnPopupMenu(ColumnPopupMenuMixin, DynamicMenuThatGetsUICommandsFromViewer):
    """Les colonnes d'efforts suivent l'agrégation courante."""

    def onChangeAggregation(self):
        self.onUpdateMenu()


class AttachmentPopupMenu(Menu):
    def __init__(
        self, parent, parent_window, settings, attachments, attachmentViewer
    ):
        log.info("Création du menu Popup Attachment.")

        super().__init__(parent, parent_mainwindow=parent_window)
        self.appendUICommands(
            uicommand.EditCut(viewer=attachmentViewer),
            uicommand.EditCopy(viewer=attachmentViewer),
            uicommand.EditPaste(),
            None,
            uicommand.Edit(viewer=attachmentViewer),
            uicommand.Delete(viewer=attachmentViewer),
            None,
            uicommand.AddNote(viewer=attachmentViewer, settings=settings),
            uicommand.OpenAllNotes(viewer=attachmentViewer, settings=settings),
            None,
            uicommand.AttachmentOpen(
                viewer=attachmentViewer,
                attachments=attachments,
                settings=settings,
            ),
        )
