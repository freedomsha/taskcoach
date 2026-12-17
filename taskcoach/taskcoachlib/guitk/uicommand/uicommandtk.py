# -*- coding: utf-8 -*-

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
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.

Explication des classes :

    Ce module définit les commandes d'interface utilisateur spécifiques à
    l'application Task Coach pour une implémentation avec Tkinter.
    Chaque classe représente une action que l'utilisateur peut
    déclencher, comme ouvrir un fichier, sauvegarder, ou gérer des tâches,
    des catégories, des notes, etc.
"""

import inspect
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import re
import operator
from functools import reduce

from pubsub import pub

from taskcoachlib import (
    patterns,
    meta,
    command,
    help,
    widgetstk,
    persistence,
    render,
    operating_system,
)

# from taskcoachlib.application import TkinterApplication
from taskcoachlib.domain import (
    base,
    task,
    note,
    category,
    attachment,
    effort,
    date,
)
from taskcoachlib.guitk import dialog
from taskcoachlib.guitk.dialog import (
    backupmanagertk,
    templatestk,
    editor,
    exporttk,
    preferencestk,
    syncpreferences,
)
from taskcoachlib.guitk.cvsimporttk import CSVImportWizard
from taskcoachlib.i18n import _
from taskcoachlib.mailer import sendMail
from taskcoachlib.render import exception
from taskcoachlib.tools import anonymize, openfile
from taskcoachlib.workarounds import ExceptionAsUnicode

from taskcoachlib.guitk.uicommand import base_uicommandtk
from taskcoachlib.guitk.uicommand import mixin_uicommandtk
from taskcoachlib.guitk.uicommand import settings_uicommandtk

# from taskcoachlib.guitk.artprovidertk import ArtProvider
from taskcoachlib.guitk.artprovidertk import getIcon

# from taskcoachlib.guitk.tkdialog import FileDialog  # Assumes this exists
# from taskcoachlib.application.tkapplication import TkinterApplication
from taskcoachlib.widgetstk import dialogtk, searchctrltk
from taskcoachlib.thirdparty.tkScheduler.tkSchedulerConstants import (
    SCHEDULER_NEXT,
    SCHEDULER_PREV,
    SCHEDULER_TODAY,
)

log = logging.getLogger(__name__)


def _get_calendar_printout(viewer, settings):
    """Return a supported calendar report generator or raise a clear error."""
    get_printout = getattr(viewer, "GetPrintout", None)
    if not callable(get_printout):
        raise RuntimeError(_("Printing is only available for calendar views."))
    printout = get_printout(settings)
    if printout is None or not callable(getattr(printout, "generate_report", None)):
        raise RuntimeError(_("This calendar does not support PostScript export."))
    return printout


def _open_print_preview(filename):
    """Open a generated PostScript file in the platform's default viewer."""
    if sys.platform == "win32":
        os.startfile(filename)
    else:
        command = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([command, filename])


def _send_to_printer(filename):
    """Submit PostScript to the default printer without invoking a shell."""
    if sys.platform == "win32":
        os.startfile(filename, "print")
        return

    printer_command = shutil.which("lp") or shutil.which("lpr")
    if printer_command is None:
        raise FileNotFoundError(_("Neither lp nor lpr is installed."))
    subprocess.run([printer_command, filename], check=True)


def _show_dialog(dialog_window):
    """Affiche un dialogue Tk ou un éditeur doté de son propre Show."""
    show = getattr(dialog_window, "Show", None)
    if callable(show):
        show()
    else:
        dialog_window.deiconify()
        dialog_window.lift()


def _close_application(main):
    """Déclenche un seul parcours de fermeture."""
    # self.mainWindow().onClose(explicit_quit=True)
    close = getattr(main, "onClose", None)
    if callable(close):
        try:
            inspect.signature(close).bind(explicit_quit=True)
        except TypeError:
            return close()
        return close(explicit_quit=True)

    from taskcoachlib.application.tkapplication import TkinterApplication

    app = TkinterApplication.getInstance()
    if app is not None:
        return app.quitApplication(force=False)


def _text_has_selection(widget):
    """Vérifie la sélection dans un Text, un Entry ou un Spinbox."""
    try:
        if isinstance(widget, tk.Text):
            return bool(widget.tag_ranges("sel"))
        return bool(widget.selection_present())
    except tk.TclError:
        return False


def _tk_parent(main):
    """Return the existing Tk parent without creating a default root."""
    return getattr(main, "root", main)


def _text_writable(widget):
    """Distinguish editable text from readonly/disabled controls."""
    try:
        if isinstance(widget, ttk.Widget):
            return not widget.instate(["disabled"]) and not widget.instate(["readonly"])
        return str(widget.cget("state")) == "normal"
    except (AttributeError, tk.TclError):
        return False


def _text_can_history(widget, action):
    """Only Text has a native undo/redo stack in Tk 8.6."""
    if not isinstance(widget, tk.Text) or not _text_writable(widget):
        return False
    try:
        return widget.tk.getboolean(widget.tk.call(widget._w, "edit", "can" + action))
    except tk.TclError:
        return False


def _text_can_delete(widget):
    if not _text_writable(widget):
        return False
    if _text_has_selection(widget):
        return True
    try:
        if isinstance(widget, tk.Text):
            return widget.compare("insert", "<", "end-1c")
        return widget.index(tk.INSERT) < widget.index(tk.END)
    except tk.TclError:
        return False


def _present_dialog(window, show=True):
    """Honor the editor API and the show=False contract."""
    if window is not None:
        if show:
            _show_dialog(window)
        else:
            window.withdraw()
    return window


class Separator:
    """Séparateur de menu ou de barre d'outils."""

    menuText = ""
    is_separator = isSeparator = True
    is_command = isCommand = False

    def addToMenu(self, menu, window, position=None):
        return menu.insert_separator("end" if position is None else position)

    def appendToToolBar(self, toolbar):
        widget = ttk.Separator(toolbar, orient=tk.VERTICAL)
        widget.pack(side=tk.LEFT, fill=tk.Y, padx=2)
        return widget


class Spacer(int):
    """Espace extensible reconnu par la barre d'outils."""

    is_spacer = isSpacer = True
    is_command = isCommand = False

    def __new__(cls, width=1):
        return super().__new__(cls, width)


class DisabledLabel:
    """Libellé informatif dans un menu."""

    is_command = isCommand = False

    def __init__(self, menuText):
        self.menuText = menuText

    def addToMenu(self, menu, window, position=None):
        return menu.insert_command(
            "end" if position is None else position,
            label=self.menuText,
            state=tk.DISABLED,
        )


class SubMenu:
    """Cascade regroupant des entrées dans un menu Tk."""

    is_command = isCommand = False

    def __init__(self, menuText, menu):
        self.menuText = menuText
        self.menu = menu

    def addToMenu(self, menu, window, position=None):
        return menu.insert_cascade(
            "end" if position is None else position,
            label=self.menuText,
            menu=self.menu,
        )


class IOCommand(base_uicommandtk.UICommand):
    """
    Commande d'entrée/sortie (IOCommand) de base qui gère les opérations d'entrée/sortie
    (comme ouvrir ou sauvegarder un fichier) via un contrôleur I/O.
    """

    def __init__(self, *args, **kwargs):
        self.iocontroller = kwargs.pop("iocontroller", None)
        super().__init__(*args, **kwargs)


class TaskListCommand(base_uicommandtk.UICommand):
    """
    Commande spécifique à la gestion d'une liste de tâches.
    """

    def __init__(self, *args, **kwargs):
        log.debug("TaskListCommand.__init__ : avec args=%s et kwargs=%s", args, kwargs)
        self.taskList = kwargs.pop("taskList", None)
        super().__init__(*args, **kwargs)


class EffortListCommand(base_uicommandtk.UICommand):
    """
    Commande spécifique à la gestion d'une liste d'efforts (suivi du temps).
    """

    def __init__(self, *args, **kwargs):
        self.effortList = kwargs.pop("effortList", None)
        super().__init__(*args, **kwargs)


class CategoriesCommand(base_uicommandtk.UICommand):
    """
    Commande pour gérer les catégories.
    """

    def __init__(self, *args, **kwargs):
        self.categories = kwargs.pop("categories", None)
        super().__init__(*args, **kwargs)


class NotesCommand(base_uicommandtk.UICommand):
    """
    Commande pour gérer les notes.
    """

    def __init__(self, *args, **kwargs):
        self.notes = kwargs.pop("notes", None)
        super().__init__(*args, **kwargs)


class AttachmentsCommand(base_uicommandtk.UICommand):
    """
    Commande pour gérer les fichiers joints.
    """

    def __init__(self, *args, **kwargs):
        self.attachments = kwargs.pop("attachments", None)
        super().__init__(*args, **kwargs)


class ViewerCommand(base_uicommandtk.UICommand):
    """
    Commande pour interagir avec une visionneuse (viewer).
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande avec une visionneuse fournie.

        Args :
            viewer (Viewer) : La visionneuse pour laquelle la commande est exécutée.
        """
        self.viewer = kwargs.pop("viewer", None)
        super().__init__(*args, **kwargs)


    # def __hash__(self) -> int:
    #     return hash(self.id)


# Début des commandes de menu
# --- Commands for File Menu ---


class FileOpen(IOCommand):
    """
    Commande pour ouvrir un fichier.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Open...\tCtrl+O"),
            helpText=help.fileOpen,
            bitmap="fileopen",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        return self.iocontroller.open()


class RecentFileOpen(IOCommand):
    """
    Commande pour ouvrir un fichier récemment utilisé.
    """

    def __init__(self, *args, **kwargs):
        self.__filename = kwargs.pop("filename")
        index = kwargs.pop("index")
        super().__init__(
            menuText=f"{index:d} {self.__filename}",
            helpText=_("Open %s") % self.__filename,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.open(self.__filename)


class FileMerge(IOCommand):
    """
    Commande pour fusionner des tâches d'un autre fichier.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Merge..."),
            helpText=_("Merge tasks from another file with the current file"),
            bitmap="merge",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.merge()


class FileClose(IOCommand):
    """
    Commande pour fermer le fichier actuel.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Close\tCtrl+W"),
            helpText=help.fileClose,
            bitmap="Close",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        # La logique de fermeture des éditeurs doit être gérée par MainWindow
        # et le contrôleur IO
        if self.mainWindow().closeEditors() is False:
            return False
        return self.iocontroller.close()


class FileSave(IOCommand):
    """
    Commande pour sauvegarder le fichier actuel.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Save\tCtrl+S"),
            helpText=help.fileSave,
            bitmap="save",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.save()

    def enabled(self, event=None):
        return self.iocontroller.needSave()


class FileMergeDiskChanges(IOCommand):
    """
    Commande pour fusionner les changements sur disque.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Merge &disk changes\tShift-Ctrl-M"),
            helpText=help.fileMergeDiskChanges,
            bitmap="mergedisk",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.mergeDiskChanges()

    def enabled(self, event=None):
        return self.iocontroller.changedOnDisk()


class FileSaveAs(IOCommand):
    """
    Commande pour sauvegarder le fichier actuel sous un autre nom.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("S&ave as...\tShift+Ctrl+S"),
            helpText=help.fileSaveAs,
            bitmap="saveas",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.saveas()


class FileSaveSelection(
    mixin_uicommandtk.NeedsSelectedTasksMixin, IOCommand, ViewerCommand
):  # TODO : vérifier si IOCommand en premier !
    """
    Commande pour sauvegarder les tâches sélectionnées dans un nouveau fichier de tâches.

    Attributs :
        viewer (Viewer) : La visionneuse de tâches utilisée pour obtenir les tâches sélectionnées.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Sa&ve selected tasks to new taskfile..."),
            helpText=_("Save the selected tasks to a separate taskfile"),
            bitmap="saveselection",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.saveselection(self.viewer.curselection())


class FileSaveSelectedTaskAsTemplate(
    mixin_uicommandtk.NeedsOneSelectedTaskMixin, IOCommand, ViewerCommand
):
    """
    Commande pour sauvegarder la tâche sélectionnée en tant que modèle de tâche.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour obtenir la tâche sélectionnée.
    """

    def __init__(self, *args, **kwargs):
        log.debug(
            f"FileSaveSelectedTaskAsTemplate : est appelé avec self={self}, *args={args} et **kwargs={kwargs}."
        )
        super().__init__(
            menuText=_("Save selected task as &template"),
            helpText=_("Save the selected task as a task template"),
            # bitmap="saveselection",  # n'existe pas pour tkinter !
            bitmap="",  # TODO : ajouter une icône appropriée si disponible
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """Exécute la commande pour sauvegarder la tâche sélectionnée en tant que modèle."""
        self.iocontroller.saveastemplate(self.viewer.curselection()[0])


class FileImportTemplate(IOCommand):
    """
    Commande pour importer un modèle depuis un fichier de modèles.

    Attributs :
        iocontroller (IOController) : Le contrôleur utilisé pour gérer les fichiers.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Import template..."),
            helpText=_("Import a new template from a template file"),
            bitmap="fileopen",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.iocontroller.importTemplate()


class FileEditTemplates(
    settings_uicommandtk.SettingsCommand, base_uicommandtk.UICommand
):
    """
    Commande pour éditer les modèles existants.

    Attributs :
        settings (Settings) : Les paramètres de l'application.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Edit templates..."),
            helpText=_("Edit existing templates"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """Affiche la boîte de dialogue pour éditer les modèles existants."""
        # templateDialog = dialog.templatestk.TemplatesDialog(
        #     self.mainWindow(), self.settings, title=_("Edit templates")
        # )
        # # templateDialog = dialog.templatestk.TemplatesDialog(
        # #     self.mainWindow(), self.settings
        # # )
        # # templateDialog.Show()
        template_dialog = templatestk.TemplatesDialog(_tk_parent(self.mainWindow()), self.settings)
        _show_dialog(template_dialog)
        return template_dialog


class FilePurgeDeletedItems(
    mixin_uicommandtk.NeedsDeletedItemsMixin, IOCommand
):
    """
    Commande pour purger définitivement les éléments supprimés (tâches et notes).

    Utilisée lorsque l'on souhaite supprimer de manière irréversible des éléments marqués comme supprimés.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Purge deleted items"),
            helpText=_(
                "Actually delete deleted tasks and notes "
                "(see the SyncML chapter in Help)"
            ),
            bitmap="delete",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Purge les éléments supprimés après confirmation de l'utilisateur.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        if (
            messagebox.askyesno(
                _("Warning"),
                _("""Purging deleted items is undoable.
                        If you're planning on enabling
                        the SyncML feature again with the
                        same server you used previously,
                        these items will probably come back.
    
                        Do you still want to purge?"""),
            )
            # == "YES"
        ):
            self.iocontroller.purgeDeletedItems()


# Explications et points importants :
#
# Imports : J'ai importé les modules tkinter et messagebox nécessaires.
# Héritage : J'ai conservé l'héritage des classes SettingsCommand et UICommand pour PrintPageSetup et UICommand pour les autres.
# doCommand : J'ai remplacé les implémentations wxPython par des commentaires TODO.
# PrintPageSetup : J'ai ajouté une boîte de dialogue d'information temporaire, car la configuration de la page avec Tkinter nécessitera la création d'une boîte de dialogue personnalisée.
# PrintPreview et Print : J'ai également ajouté des boîtes de dialogue d'information temporaires, car ces fonctionnalités nécessitent des implémentations plus complexes.
# TODOs : Les commentaires TODO indiquent les parties du code qui nécessitent une implémentation spécifique à Tkinter.
#
# Prochaines étapes :
#
# Création de la boîte de dialogue de configuration de la page : Vous devrez créer une classe pour une boîte de dialogue de configuration de la page en utilisant tk.Toplevel, tk.Label, tk.Entry, tk.OptionMenu, etc.
# Implémentation de l'aperçu de l'impression : Vous devrez utiliser un tk.Canvas pour afficher un aperçu de la page à imprimer.
# Implémentation de l'impression : Vous devrez utiliser les fonctionnalités d'impression du système d'exploitation ou une bibliothèque externe.
# Gestion des bitmaps : Vérifiez que les bitmaps utilisés existent et sont correctement chargés via ArtProviderTk.
# Tests : Testez minutieusement chaque fonctionnalité après l'avoir implémentée.
class _PrintPageSettingsDialog(simpledialog.Dialog):
    """Edit margins and orientation without changing legacy paper IDs."""
    def __init__(self, parent, settings):
        self.settings = settings
        super().__init__(parent, _("Page setup"))

    def body(self, master):
        self.entries = {}
        for row, (key, label) in enumerate((("margin_top", _("Top margin (mm)")), ("margin_bottom", _("Bottom margin (mm)")), ("margin_left", _("Left margin (mm)")), ("margin_right", _("Right margin (mm)")))):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky=tk.W, padx=4, pady=4)
            entry = ttk.Entry(master, width=12)
            entry.insert(0, str(self.settings.getint("printer", key)))
            entry.grid(row=row, column=1, padx=4, pady=4)
            self.entries[key] = entry
        self.orientation = tk.IntVar(master=master, value=self.settings.getint("printer", "orientation"))
        ttk.Radiobutton(master, text=_("Portrait"), variable=self.orientation, value=1).grid(row=4, column=0)
        ttk.Radiobutton(master, text=_("Landscape"), variable=self.orientation, value=2).grid(row=4, column=1)
        return next(iter(self.entries.values()))

    def validate(self):
        try:
            values = {key: int(entry.get()) for key, entry in self.entries.items()}
            if any(value < 0 for value in values.values()) or self.orientation.get() not in (1, 2):
                raise ValueError
        except (ValueError, tk.TclError):
            messagebox.showerror(_("Error"), _("Margins must be non-negative integers and orientation must be selected."), parent=self)
            return False
        self.result = dict(values, orientation=self.orientation.get())
        return True


class PrintPageSetup(
    settings_uicommandtk.SettingsCommand, base_uicommandtk.UICommand
):
    """
    Commande pour changer les paramètres de la page. Les paramètres de la page sont sauvegardés dans les réglages de l'application.

    Attributs :
        settings (Settings) : Les paramètres de l'application pour sauvegarder les configurations de la page.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande avec les options de texte et d'icône associées.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Page setup...\tShift+Ctrl+P"),
            helpText=help.printPageSetup,
            bitmap="pagesetup",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        window = _PrintPageSettingsDialog(_tk_parent(self.mainWindow()), self.settings)
        if window.result is not None:
            for key, value in window.result.items():
                self.settings.set("printer", key, str(value))
            return window.result
        # Il n'existe pas de boîte de dialogue de configuration de page intégrée
        # dans Tkinter comme celle de wxPython.
        # Pour reproduire la fonctionnalité de wx.PageSetupDialog,
        # il vous faudrait créer une fenêtre de dialogue personnalisée
        # avec des widgets Tkinter pour permettre à l'utilisateur
        # de modifier les paramètres de la page.
        #
        # Voici comment vous pouvez aborder cette conversion,
        # en créant une classe de dialogue simplifiée :
        # Explication des modifications :
        #
        #     Absence de wx.PageSetupDialog : Tkinter n'a pas d'équivalent direct.
        #     La solution est de créer une classe de dialogue personnalisée.
        #     Ici, j'ai utilisé tkinter.simpledialog.Dialog comme classe de base
        #     pour faciliter la gestion de l'affichage et de la récupération des données.
        #
        #     doCommand_tkinter : C'est la fonction qui remplace votre méthode doCommand.
        #     Elle prend la fenêtre principale (mainWindow) et les paramètres (settings)
        #     en argument.
        #
        #     PageSetupDialog : Cette classe gère l'interface utilisateur
        #     pour la configuration de la page.
        #
        #         __init__ : Le constructeur prend en charge la fenêtre parente
        #         et les données initiales.
        #
        #         body : Cette méthode est appelée par simpledialog.Dialog
        #         pour créer les widgets de la fenêtre. C'est ici que vous placeriez
        #         tous les champs (marges, orientation, etc.).
        #
        #         apply : Cette méthode est appelée lorsque l'utilisateur
        #         clique sur "OK". C'est là que vous récupérez les valeurs des champs
        #         et les stockez dans self.result.

        # import tkinter as tk
        # from tkinter import simpledialog
        #
        # # Remplacez ceci par votre propre classe de paramètres d'imprimante
        # class PrinterSettings:
        #     def __init__(self, settings):
        #         self.settings = settings
        #         self.page_setup_data = {}  # Simuler les données de configuration de page
        #
        #     def update_page_setup_data(self, new_data):
        #         self.page_setup_data.update(new_data)
        #         print("Page settings updated:", self.page_setup_data)
        #
        # class PageSetupDialog(simpledialog.Dialog):
        #     def __init__(self, parent, page_setup_data):
        #         self.page_setup_data = page_setup_data
        #         super().__init__(parent, "Configuration de la page")
        #
        #     def body(self, master):
        #         # Créer les widgets pour les paramètres de page
        #         tk.Label(master, text="Largeur de la marge gauche:").grid(row=0)
        #         self.left_margin_entry = tk.Entry(master)
        #         self.left_margin_entry.insert(0, self.page_setup_data.get("left_margin", "2.54"))
        #         self.left_margin_entry.grid(row=0, column=1)
        #
        #         # Vous pouvez ajouter d'autres champs ici pour les autres marges, l'orientation, etc.
        #
        #         return self.left_margin_entry # Mettre le focus sur ce widget
        #
        #     def apply(self):
        #         # Appliquer les données
        #         left_margin = self.left_margin_entry.get()
        #         self.result = {"left_margin": float(left_margin)}
        #
        # def doCommand_tkinter(mainWindow, settings):
        #     """
        #     Ouvre une boîte de dialogue personnalisée pour modifier les paramètres de la page.
        #     """
        # printer_settings = PrinterSettings(settings)
        #
        # # Créer et afficher la boîte de dialogue
        # dialog = PageSetupDialog(mainWindow, printer_settings.page_setup_data)
        #
        # # Le résultat est stocké dans dialog.result après la fermeture
        # if dialog.result is not None:
        #     new_data = dialog.result
        #     printer_settings.update_page_setup_data(new_data)
        #
        # # Exemple d'utilisation
        # if __name__ == "__main__":
        #     root = tk.Tk()
        #     root.title("Exemple Tkinter")
        #
        #     # Simuler les paramètres de l'application
        #     app_settings = {"default_printer": "PDF Printer"}
        #
        #     tk.Button(root, text="Configurer la page",
        #               command=lambda: doCommand_tkinter(root, app_settings)).pack(pady=20)
        #
        #     root.mainloop()


class PrintPreview(ViewerCommand, settings_uicommandtk.SettingsCommand):
    """
    Commande pour afficher un aperçu de l'impression du contenu actuel de la visionneuse.

    Attributs :
        viewer (Viewer) : La visionneuse de l'application dont le contenu sera imprimé.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Print preview..."),
            helpText=_("Show a preview of what the print will look like"),
            bitmap="printpreview",
            # id=wx.ID_PREVIEW,
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.PrintPreview command initialized")  # Débogage

    def doCommand(self, event=None):
        parent = _tk_parent(self.mainWindow())
        printout = _get_calendar_printout(self.viewer, self.settings)
        filename = filedialog.asksaveasfilename(
            parent=parent,
            title=_("Save print preview"),
            defaultextension=".ps",
            filetypes=[(_("PostScript files"), "*.ps")],
            initialfile="calendar-preview.ps",
        )
        if not filename:
            return

        printout.generate_report(filename)
        try:
            _open_print_preview(filename)
        except (OSError, tk.TclError) as error:
            log.exception("Unable to open print preview")
            messagebox.showerror(
                _("Print Preview Error"),
                _("The PostScript file was saved, but could not be opened:\n%s")
                % error,
                parent=parent,
            )

    def enabled(self, event=None):
        """Enable preview for widgets that provide a calendar printout."""
        try:
            return hasattr(self.viewer.getWidget(), "GetPrintout")
        except (AttributeError, RuntimeError):
            return False


class Print(ViewerCommand, settings_uicommandtk.SettingsCommand):
    """
    Commande pour imprimer le contenu actuel de la visionneuse.

    Attributs :
        viewer (Viewer) : La visionneuse dont le contenu sera imprimé.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Print...\tCtrl+P"),
            helpText=help.print_,
            bitmap="print",
            # id=wx.ID_PRINT,
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.Print command initialized")  # Débogage

    def doCommand(self, event=None):
        parent = _tk_parent(self.mainWindow())
        printout = _get_calendar_printout(self.viewer, self.settings)
        filename = filedialog.asksaveasfilename(
            parent=parent,
            title=_("Print calendar"),
            defaultextension=".ps",
            filetypes=[(_("PostScript files"), "*.ps")],
            initialfile="calendar.ps",
        )
        if not filename:
            return

        printout.generate_report(filename)
        try:
            _send_to_printer(filename)
        except (OSError, subprocess.SubprocessError) as error:
            log.exception("Unable to print calendar")
            messagebox.showerror(
                _("Printing Error"),
                _("The PostScript file was saved, but could not be printed:\n%s")
                % error,
                parent=parent,
            )
            return
        messagebox.showinfo(
            _("Printing"),
            _("The print job was sent to the default printer."),
            parent=parent,
        )

    def enabled(self, event=None):
        """Enable printing for widgets that provide a calendar printout."""
        try:
            return hasattr(self.viewer.getWidget(), "GetPrintout")
        except (AttributeError, RuntimeError):
            return False


class FileExportCommand(IOCommand, settings_uicommandtk.SettingsCommand):
    """
    Classe de base pour les actions d'exportation.

    Permet d'exporter des éléments depuis une visionneuse vers différents formats de fichier.
    """

    def doCommand(self, event=None):
        """Use ExportDialog.result, populated only on successful validation."""
        main = self.mainWindow()
        if main is None:
            return None
        window = self.getExportDialogClass()(_tk_parent(main), self.settings, main)
        if window.result is not None:
            viewer, options = window.result
            return self.exportFunction()(viewer, **options)

    @staticmethod
    def getExportDialogClass():
        """Retourne la classe à utiliser pour la boîte de dialogue d'exportation."""
        raise NotImplementedError

    def exportFunction(self):
        """Retourne une fonction qui effectue l'exportation réelle. Cette fonction prend la visionneuse sélectionnée et les options d'exportation en paramètres."""
        raise NotImplementedError  # pragma: no cover


class FileManageBackups(IOCommand, settings_uicommandtk.SettingsCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Manage backups..."),
            helpText=_("Manage all task file backups"),
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.FileManageBackups command initialized")  # Débogage

    def doCommand(self, event=None):
        window = backupmanagertk.BackupManagerDialog(_tk_parent(self.mainWindow()), self.settings, self.iocontroller.filename())
        if window.showModal() != "OK":
            return None
        filename = window.restoredFilename()
        if filename:
            try:
                return self.iocontroller.open(filename)
            except OSError as error:
                log.exception("Could not open restored backup")
                messagebox.showerror(_("Error"), str(error), parent=_tk_parent(self.mainWindow()))
        # Points clés de la conversion :
        #
        #     Uniformisation de la signature : J'ai conservé event=None pour rester cohérent avec les autres commandes du fichier.
        #
        #     Gestion du Dialogue : Contrairement à wxPython où ShowModal() est natif, en Tkinter, vous devez vous assurer que votre classe BackupManagerDialog (dans dialogtk) gère elle-même l'attente (via wait_window) et retourne une valeur de succès.
        #
        #     Destruction explicite : Il est de bonne pratique d'appeler dlg.destroy() en Tkinter pour s'assurer que les widgets sont bien supprimés de la mémoire après usage.
        #
        #     Retour d'erreur utilisateur : J'ai ajouté un messagebox.showerror pour informer l'utilisateur en cas d'échec de l'ouverture du fichier restauré, ce qui est plus ergonomique qu'un simple log en arrière-plan.
        #
        #     I18n : Les messages d'erreur utilisent la fonction de traduction _() pour rester localisables.
        #
        # Note : Assurez-vous que l'import from tkinter import messagebox est bien présent en haut de votre fichier uicommandtk.py.


class FileExportAsHTML(FileExportCommand):
    """
    Action pour exporter le contenu d'une visionneuse au format HTML.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Export as &HTML..."),
            helpText=_("Export items from a viewer in HTML format"),
            bitmap="exportashtml",
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.FileExportAsHTML command initialized")  # Débogage

    @staticmethod
    def getExportDialogClass():
        return exporttk.ExportAsHtmlDialog

    def exportFunction(self):
        return self.iocontroller.exportAsHTML

    def enabled(self, event=None):
        main = self.mainWindow()
        return bool(main is not None and any(main.viewer_container))


class FileExportAsCSV(FileExportCommand):
    """
    Action pour exporter le contenu d'une visionneuse au format CSV.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Export as &CSV..."),
            helpText=_(
                "Export items from a viewer in Comma Separated Values "
                "(CSV) format"
            ),
            bitmap="exportascsv",
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.FileExportAsCSV command initialized")  # Débogage

    @staticmethod
    def getExportDialogClass():
        return exporttk.ExportAsCSVDialog

    def exportFunction(self):
        return self.iocontroller.exportAsCSV

    def enabled(self, event=None):
        main = self.mainWindow()
        return bool(main is not None and any(main.viewer_container))


class FileExportAsICalendar(FileExportCommand):
    """
    Action pour exporter le contenu d'une visionneuse au format iCalendar.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Export as &iCalendar..."),
            helpText=_("Export items from a viewer in iCalendar format"),
            bitmap="exportasvcal",
            *args,
            **kwargs,
        )
        # print("tclib.guitk.uicommand.uicommand.FileExportAsICalendar command initialized")  # Débogage

    def exportFunction(self):
        return self.iocontroller.exportAsICalendar

    def enabled(self, event=None):
        """Indique si la commande est activable"""
        main_window = self.mainWindow()
        if main_window is None:
            # On désactive la commande plutôt que de planter
            return False
        return any(
            self.exportableViewer(viewer)
            for viewer in self.mainWindow().viewer_container
        )

    @staticmethod
    def getExportDialogClass():
        # return dialog.export.ExportAsICalendarDialog
        return exporttk.ExportAsICalendarDialog

    @staticmethod
    def exportableViewer(aViewer) -> bool:
        """Vérifie si la visionneuse peut être exportée au format iCalendar."""
        return aViewer.isShowingTasks() or (
            aViewer.isShowingEffort()
            and not aViewer.isShowingAggregatedEffort()
        )


class FileExportAsTodoTxt(FileExportCommand):
    """
    Action pour exporter le contenu d'une visionneuse au format Todo.txt.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Export as &Todo.txt..."),
            helpText=_(
                "Export items from a viewer in Todo.txt format "
                "(see todotxt.com)"
            ),
            bitmap="exportascsv",
            *args,
            **kwargs,
        )

    def exportFunction(self):
        return self.iocontroller.exportAsTodoTxt

    def enabled(self, event=None):
        """Indique si la commande est activable"""
        main_window = self.mainWindow()
        if main_window is None:
            # On désactive la commande plutôt que de planter
            return False
        return any(
            self.exportableViewer(viewer)
            for viewer in self.mainWindow().viewer_container
        )

    @staticmethod
    def getExportDialogClass():
        return exporttk.ExportAsTodoTxtDialog

    @staticmethod
    def exportableViewer(aViewer):
        """Vérifie si la visionneuse peut être exportée au format Todo.txt."""
        return aViewer.isShowingTasks()


class FileImportCSV(IOCommand):
    """
    Action pour importer des données à partir d'un fichier CSV dans le fichier de tâches actuel.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande d'importation de CSV avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Import CSV..."),
            helpText=_(
                "Import tasks from a Comma Separated Values (CSV) file"
            ),
            bitmap="exportascsv",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """Importe un CSV après validation du mappage des champs.

        Exécute la commande d'importation de CSV.
        Ouvre une boîte de dialogue pour sélectionner un fichier CSV
        et lance l'importation.
        """
        parent = _tk_parent(self.mainWindow())
        title = _("Import CSV")
        filename = filedialog.askopenfilename(
            parent=parent, title=title, filetypes=[(_("CSV files"), "*.csv")]
            # parent=parent.root, title=title, filetypes=[(_("CSV files"), "*.csv")]
        )
        if not filename:
            return
        try:
            empty = Path(filename).stat().st_size == 0
        except OSError as error:
            messagebox.showerror(title, str(error), parent=parent)
            return
        if empty:
            messagebox.showinfo(title, _("The selected file is empty."), parent=parent)
            return

        class ImportWizardWithResult(CSVImportWizard):
            result = None

            def show_next(self):
                if self.current_page is not self.mappingPage:
                    super().show_next()
                    if self.current_page is self.mappingPage:
                        self.next_button.configure(text=_("Import"))
                    return
                valid, message = self.mappingPage.CanGoNext()
                if not valid:
                    # messagebox.showinfo(title, message, parent=self)
                    messagebox.showinfo(title, message, parent=parent)
                    return
                self.result = self.GetOptions()
                self.destroy()

            def show_prev(self):
                super().show_prev()
                self.next_button.configure(text=_("Next"))

        wizard = ImportWizardWithResult(parent, filename)
        wizard.wait_window()
        if wizard.result is not None:
            return self.iocontroller.importCSV(**wizard.result)


class FileImportTodoTxt(IOCommand):
    """
    Action pour importer des données à partir d'un fichier Todo.txt dans le fichier de tâches actuel.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande d'importation de Todo.txt avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Import Todo.txt..."),
            helpText=_("Import tasks from a Todo.txt (see todotxt.com) file"),
            bitmap="exportascsv",
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.FileImportTodoTxt command initialized")  # Débogage

    def doCommand(self, event=None):
        """Importe un fichier Todo.txt si le contrôleur le permet.

        Exécute la commande d'importation de Todo.txt.

        Ouvre une boîte de dialogue pour sélectionner un fichier Todo.txt et lance l'importation.
        """
        import_todo = getattr(self.iocontroller, "importTodoTxt", None)
        if not callable(import_todo):
            return
        filename = filedialog.askopenfilename(
            parent=_tk_parent(self.mainWindow()),
            title=_("Import Todo.txt"),
            filetypes=[(_("Text files"), "*.txt")],
        )
        if filename:
            return import_todo(filename)

    def enabled(self, event=None):
        return callable(getattr(self.iocontroller, "importTodoTxt", None))


class FileSynchronize(IOCommand, settings_uicommandtk.SettingsCommand):
    """
    Action pour synchroniser le fichier de tâches actuel avec un serveur SyncML.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de synchronisation avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("S&yncML synchronization..."),
            helpText=_("Synchronize with a SyncML server"),
            bitmap="arrows_looped_icon",
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.FileSynchronize command initialized")  # Débogage

    def doCommand(self, event=None):
        """
        Exécute la commande de synchronisation. Lance le processus de synchronisation avec le serveur SyncML configuré.
        """
        self.iocontroller.synchronize()


class FileQuit(base_uicommandtk.UICommand):
    """
    Action pour quitter l'application.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour quitter avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Quit\tCtrl+Q"),
            helpText=help.fileQuit,
            bitmap="exit",
            # id=wx.ID_EXIT,
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.FileQuit command initialized")  # Débogage

    def doCommand(self, event=None):
        """Demande la fermeture de l'application.

        Exécute la commande pour quitter l'application.
        Ferme la fenêtre principale de l'application.
        """
        # log.debug(
        #     f"FileQuit.doCommand : Essaie de forcer à fermer {self.mainWindow()} pour {self.menuText}."
        # )
        # # self.mainWindow().Close(force=True)
        # # self.mainWindow().onClose(force=True)
        # # self.mainWindow().quitApplication()  # Ne fonctionne pas
        # from taskcoachlib.application.tkapplication import TkinterApplication
        #
        # app_instance = TkinterApplication.getInstance()
        # if app_instance:
        #     # # app_instance.quit()  # Termine proprement l'application
        #     # app_instance.quitApplication()  # Or cette méthode retourne True,
        #     app_instance.quitApplication(force=False)  # Or cette méthode retourne True,
        #     # mais ne détruit pas elle-même la fenêtre principale.
        #     # Je privilégierais une seule porte d'entrée pour la fermeture :
        #     self.mainWindow().onClose(explicit_quit=True)
        # else:
        #     log.error("Impossible d'obtenir l'instance de TkinterApplication.")

        log.debug(
            "FileQuit.doCommand : ferme self.mainWindow=%s !",
            self.mainWindow()
        )
        return _close_application(self.mainWindow())


class FileExit(IOCommand):
    """
    Commande pour quitter l'application.
    """

    # equivalent à FileQuit de gui.uicommand.uicommand
    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("E&xit\tCtrl+Q"),
            # helpText=help.fileExit,
            helpText=help.fileQuit,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """Demande la fermeture de l'application."""
        # log.info(f"FileExit.doCommand appelée pour {self.menuText}.")
        # from taskcoachlib.application import TkinterApplication
        #
        # # Conserver la confirmation des modifications non enregistrées.
        # # # self.app.quitApplication()
        # # self.mainWindow().quitApplication()
        # TkinterApplication.getInstance().quitApplication(force=False)
        # # Fermeture
        # self.mainWindow().onClose(explicit_quit=True)
        return _close_application(self.mainWindow())


# --- Commands for Edit Menu ---


class EditUndo(base_uicommandtk.UICommand):
    """
    Action pour annuler la dernière action effectuée par l'utilisateur.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour gérer les actions de l'utilisateur.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande d'annulation.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=self.getUndoMenuText(),
            helpText=help.editUndo,
            bitmap="undo",
            # id=wx.ID_UNDO,
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditUndo command initialized")  # Débogage

    @staticmethod
    def getUndoMenuText():
        """Retourne le texte du menu pour la commande d'annulation, en incluant la description de la dernière action utilisateur."""
        return "%s\tCtrl+Z" % patterns.CommandHistory().undostr(_("&Undo"))

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if _text_can_history(widget, "undo"):
                try:
                    return widget.edit_undo()
                except tk.TclError:
                    log.debug("Text undo unavailable", exc_info=True)
            return None
        if patterns.CommandHistory().hasHistory():
            return patterns.CommandHistory().undo()

    def onUpdateUI(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        self.updateMenuText(_("&Undo") + "\tCtrl+Z" if self.windowIsTextCtrl(widget) else self.getUndoMenuText())
        super().onUpdateUI(event)

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            return _text_can_history(widget, "undo")
        return bool(patterns.CommandHistory().hasHistory())

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class EditRedo(base_uicommandtk.UICommand):
    """
    Action pour rétablir la dernière action annulée par l'utilisateur.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour gérer les actions utilisateur.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de rétablissement.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=self.getRedoMenuText(),
            helpText=help.editRedo,
            bitmap="redo",
            # id=wx.ID_REDO,
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditRedo command initialized")  # Débogage

    @staticmethod
    def getRedoMenuText() -> str:
        """Retourne le texte du menu pour la commande de rétablissement, incluant une description de l'action suivante à rétablir."""
        # return "%s\tCtrl+Y" % patterns.CommandHistory().redostr(_("&Redo"))
        return f"{patterns.CommandHistory().redostr(_('&Redo'))}\tCtrl+Y"

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if _text_can_history(widget, "redo"):
                try:
                    return widget.edit_redo()
                except tk.TclError:
                    log.debug("Text redo unavailable", exc_info=True)
            return None
        if patterns.CommandHistory().hasFuture():
            return patterns.CommandHistory().redo()

    def onUpdateUI(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        self.updateMenuText(_("&Redo") + "\tCtrl+Y" if self.windowIsTextCtrl(widget) else self.getRedoMenuText())
        super().onUpdateUI(event)

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            return _text_can_history(widget, "redo")
        return bool(patterns.CommandHistory().hasFuture())

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class EditCut(mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand):
    """
    Action pour couper les éléments sélectionnés et les placer dans le presse-papier.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour gérer les éléments.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de découpage.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("Cu&t\tCtrl+X"),
            helpText=help.editCut,
            bitmap="cut",
            # id=wx.ID_CUT,
            # id=tk.
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditCut command initialized")  # Débogage

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if _text_writable(widget) and _text_has_selection(widget):
                return widget.event_generate("<<Cut>>")
            return None
        if not self.enabled(event):
            return None
        action = self.viewer.cutItemCommand()
        if action is not None:
            return action.do()
        # Pourquoi utiliser event_generate("<<Cut>>") ?
        #
        #     Standard Tkinter : Contrairement à wxPython qui a une méthode .Cut(), Tkinter utilise des événements virtuels (<<Cut>>, <<Copy>>, <<Paste>>) qui sont reconnus par tous les widgets de saisie standards.
        #
        #     Presse-papier : Cet événement gère nativement l'interaction avec le presse-papier du système d'exploitation (Windows, macOS ou Linux).
        #
        #     Sécurité : Si aucune sélection n'est présente dans le widget, l'événement ne fera simplement rien, ce qui évite de gérer des erreurs complexes.
        #
        # Note sur enabled :
        #
        # Votre implémentation de enabled
        # que vous avez fournie dans la question est déjà très bonne pour Tkinter.
        # L'utilisation de try...except tk.TclError avec "sel.first" est la méthode standard
        # et recommandée pour vérifier si du texte est sélectionné dans un widget tk.Text ou tk.Entry.

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            return _text_writable(widget) and _text_has_selection(widget)
        return bool(super().enabled(event))

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class EditCopy(mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand):
    """
    Action pour copier les éléments sélectionnés dans le presse-papier.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour gérer les éléments.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de copie.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Copy\tCtrl+C"),
            helpText=help.editCopy,
            bitmap="copy",
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditCopy command initialized")  # Débogage

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if _text_has_selection(widget):
                return widget.event_generate("<<Copy>>")
            return None
        if not self.enabled(event):
            return None
        action = command.CopyCommand(self.viewer.presentation(), self.viewer.curselection())
        if action is not None:
            return action.do()

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            return _text_has_selection(widget)
        return bool(super().enabled(event))

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class EditPaste(base_uicommandtk.UICommand):
    """
    Action pour coller le(s) élément(s) du presse-papier dans le fichier de tâches actuel.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour coller les éléments.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de collage.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Paste\tCtrl+V"),
            helpText=help.editPaste,
            bitmap="paste",
            # id=wx.ID_PASTE,
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditPaste command initialized")  # Débogage

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if self.enabled(event):
                return widget.event_generate("<<Paste>>")
            return None
        if not self.enabled(event):
            return None
        action = command.PasteCommand()
        if action is not None:
            return action.do()

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if not _text_writable(widget):
                return False
            try:
                return bool(widget.clipboard_get())
            except tk.TclError:
                return False
        return bool(command.Clipboard() and super().enabled(event))

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class EditPasteAsSubItem(
    mixin_uicommandtk.NeedsSelectedCompositeMixin, ViewerCommand
):
    """
    Action pour coller les éléments du presse-papier dans le fichier de tâches actuel,
    en tant que sous-élément de l'élément actuellement sélectionné.

    Attributs :
        viewer (Viewer) : La visionneuse utilisée pour coller les éléments en tant que sous-éléments.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande avec les options de menu et d'icône associées.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("P&aste as subitem\tShift+Ctrl+V"),
            helpText=help.editPasteAsSubitem,
            # bitmap="pasteintotask",  # problème de bitmap
            bitmap="",
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditPasteAsSubItem command initialized")  # Débogage

    def doCommand(self, event=None):
        """
        Exécute la commande de collage en tant que sous-élément.
        """
        pasteCommand = command.PasteAsSubItemCommand(
            items=self.viewer.curselection()
        )
        pasteCommand.do()

    def enabled(self, event=None):
        if not super().enabled(event):
            return False
        targets = list(self.viewer.curselection())
        pasted = list(command.Clipboard().peek())
        if not targets or not pasted:
            return False
        pasted_classes = [type(item) for item in pasted]
        return all(self.__targetAndPastedAreEqual(type(target), pasted_classes) or
                   self.__targetIsTaskAndPastedIsEffort(type(target), pasted_classes)
                   for target in targets)

    @classmethod
    def __targetIsTaskAndPastedIsEffort(
        cls, targetClass, pastedClasses
    ) -> bool:
        """Vérifie si la classe cible est une tâche et les éléments collés sont tous des efforts."""
        if targetClass != task.Task:
            return False

        return cls.__targetAndPastedAreEqual(effort.Effort, pastedClasses)

    @staticmethod
    def __targetAndPastedAreEqual(targetClass, pastedClasses):
        return bool(pastedClasses) and all(issubclass(pasted, targetClass) for pasted in pastedClasses)


class EditPreferences(settings_uicommandtk.SettingsCommand):
    """
    Action pour ouvrir la boîte de dialogue des préférences.

    Attributs :
        settings (Settings) : Les paramètres de l'application.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande des préférences avec les options de menu et d'icône associées.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Preferences...\tAlt+P"),
            helpText=help.editPreferences,
            bitmap="wrench_icon",
            # id=wx.ID_PREFERENCES,
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditPreferences command initialized")  # Débogage

    def doCommand(
        self, event=None, show: bool = True
    ):  # pylint: disable=W0221
        """
        Affiche la boîte de dialogue des préférences.

        Args :
            event (wx.Event) : L'événement déclencheur.
            show (bool) : Indique si la boîte de dialogue doit être affichée.
        """
        main = self.mainWindow()
        if not main:
            # Fenêtre pas encore prête → on désactive la commande
            return False

        # editor = dialog.preferences.Preferences(
        #     parent=_tk_parent(self.mainWindow()), title=_("Preferences"), settings=self.settings
        # )  # TODO : vérifier si c'est bien mainWindow() !
        # editor = dialog.preferencestk.PreferencesPage(
        editor = preferencestk.PreferencesDialog(
            # parent=main,
            parent=_tk_parent(main),
            settings=self.settings,
            # title=_("Preferences"),
        )  # TODO : vérifier si c'est bien mainWindow() !
        # editor.Show(show=show)
        if show:
            _show_dialog(editor)
        else:
            editor.withdraw()
        return editor


class EditSyncPreferences(IOCommand):
    """
    Action pour afficher les préférences de synchronisation SyncML.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande des préférences de synchronisation.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&SyncML preferences..."),
            helpText=_("Edit SyncML preferences"),
            bitmap="arrows_looped_icon",
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditSyncPreferences command initialized")  # Débogage

    def doCommand(
        self, event=None, show: bool = True
    ):  # pylint: disable=W0221
        """
        Affiche la boîte de dialogue des préférences de synchronisation SyncML.

        Args :
            event : L'événement déclencheur.
            show (bool) : Indique si la boîte de dialogue doit être affichée.
        """
        editor = syncpreferences.SyncMLPreferences(
            parent=_tk_parent(self.mainWindow()),
            iocontroller=self.iocontroller,
            title=_("SyncML preferences"),
        )
        # editor.Show(show=show)  # Méthode Show est une méthode wxpython. Adaptée ici à Tkinter
        if show:
            # self.wait_window(editor)  # Affiche le dialogue modal
            _show_dialog(editor)
        else:
            editor.withdraw()
        return editor


class EditToolBarPerspective(settings_uicommandtk.SettingsCommand):
    """
    Action pour éditer une barre d'outils personnalisable.

    Attributs :
        toolbar : La barre d'outils à personnaliser.
        editorClass (Class) : La classe utilisée pour éditer la barre d'outils.
    """

    def __init__(self, toolbar, editorClass, *args, **kwargs):
        """
        Initialise la commande pour personnaliser la barre d'outils.

        Args :
            toolbar : La barre d'outils à personnaliser.
            editorClass (Class) : La classe utilisée pour éditer la barre d'outils.
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        self.__toolbar = toolbar
        self.__editorClass = editorClass
        super().__init__(
            helpText=_("Customize toolbar"),
            bitmap="cogwheel_icon",
            menuText=_("Customize"),
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.EditToolBarPerspective command initialized")  # Débogage

    def doCommand(self, event=None):
        """
        Affiche la boîte de dialogue de personnalisation de la barre d'outils.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        # self.__editorClass(
        #     self.__toolbar, self.settings, self.mainWindow(), _("Customize toolbar")
        # ).ShowModal()
        editor = self.__editorClass(
            self.__toolbar,
            self.settings,
            _tk_parent(self.mainWindow()),
            _("Customize toolbar"),
        )
        # # editor.Show(show=True)
        # editor.withdraw()
        _show_dialog(editor)
        return editor


class SelectAll(mixin_uicommandtk.NeedsItemsMixin, ViewerCommand):
    """
    Action pour sélectionner tous les éléments dans une visionneuse.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour sélectionner tous les éléments avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&All\tCtrl+A"),
            helpText=help.editSelectAll,
            bitmap="selectall",
            # id=wx.ID_SELECTALL,
            id="<Control-a>",  # Tkinter shortcut à essayer TODO
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.SelectAll command initialized")  # Débogage

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if isinstance(widget, tk.Text):
            widget.tag_add("sel", "1.0", "end-1c")
        elif self.windowIsTextCtrl(widget):
            widget.selection_range(0, tk.END)
        elif self.enabled(event):
            return self.viewer.select_all()

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        return self.windowIsTextCtrl(widget) or super().enabled(event)

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)


class ClearSelection(
    mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand
):  # Mettre ViewerCommand en premier ?  Non, car NeedsSelectionMixin a besoin de viewer
    """
    Action pour désélectionner tous les éléments dans une visionneuse.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour désélectionner tous les éléments avec les options de menu appropriées.
        """
        super().__init__(
            menuText=_("&Clear selection"),
            helpText=_("Unselect all items"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Exécute la commande pour désélectionner tous les éléments.
        """
        self.viewer.clear_selection()


class ResetFilter(ViewerCommand):
    """
    Action pour réinitialiser tous les filtres afin que tous les éléments deviennent visibles dans toutes les visionneuses.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour réinitialiser tous les filtres avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Clear all filters\tShift-Ctrl-R"),
            helpText=help.resetFilter,
            bitmap="viewalltasks",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Exécute la commande pour réinitialiser tous les filtres actifs dans la visionneuse.
        """
        self.viewer.resetFilter()

    def enabled(self, event=None):
        """
        Vérifie si la commande est activée, c'est-à-dire s'il y a des filtres actifs à réinitialiser.
        """
        return self.viewer.hasFilter()


class ResetCategoryFilter(
    mixin_uicommandtk.NeedsAtLeastOneCategoryMixin, CategoriesCommand
):
    """
    Action pour réinitialiser tous les filtres de catégories afin que les éléments ne soient plus cachés en fonction des catégories.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour réinitialiser les filtres de catégories avec les options de menu appropriées.
        """
        super().__init__(
            menuText=_("&Reset all categories\tCtrl-R"),
            helpText=help.resetCategoryFilter,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Exécute la commande pour réinitialiser les filtres de catégories actifs.
        """
        self.categories.resetAllFilteredCategories()


class ToggleCategoryFilter(base_uicommandtk.UICommand):
    # class ToggleCategoryFilter(settings_uicommandtk.UICheckCommand):
    """
    Commande de filtre métier, sans préférence booléenne fictive.

    Action pour activer ou désactiver le filtrage sur une catégorie spécifique.
    """

    # def __init__(self, *args, **kwargs):
    def __init__(self, category, *args, **kwargs):
        """
        Initialise la commande de filtrage par catégorie avec les options de menu appropriées.
        """
        # self.category = kwargs.pop("category")
        self.category = category
        # subject = self.category.subject()
        subject = category.subject()
        # Would like to use wx.ITEM_RADIO for mutually exclusive categories, but
        # a menu with radio items always has to have at least of the items
        # checked, while we allow none of the mutually exclusive categories to
        # be checked. Dynamically changing between wx.ITEM_CHECK and
        # wx.ITEM_RADIO would be a work-around in theory, using wx.ITEM_CHECK
        # when none of the mutually exclusive categories is checked and
        # wx.ITEM_RADIO otherwise, but dynamically changing the type of menu
        # items isn't possible. Hence, we use wx.ITEM_CHECK, even for mutual
        # exclusive categories.
        # kind = wx.ITEM_CHECK
        super().__init__(
            menuText="&" + subject.replace("&", "&&"),
            helpText=_("Show/hide items belonging to %s") % subject,
            # kind=kind,
            kind="checkbutton",
            # is_checked=False,  # ou True
            is_checked=category.isFiltered(),
            *args,
            **kwargs,
        )
        # print("tclib.gui.uicommand.uicommand.ToggleCategoryFilter command initialized")  # Débogage

    def addToMenu(self, menu, window, position=None):
        self._ensure_variable(menu).set(self.category.isFiltered())
        return super().addToMenu(menu, window, position)

    def doCommand(self, event=None):
        from taskcoachlib.guitk.viewer.categorytk import setCategoryFilter
        result = setCategoryFilter(self.category, self._isMenuItemChecked(event))
        self._sync_category_filter()
        return result

    def _sync_category_filter(self):
        self._is_checked = bool(self.category.isFiltered())
        if self._variable is not None:
            self._variable.set(self._is_checked)

    def onUpdateUI(self, event=None):
        self._sync_category_filter()
        super().onUpdateUI(event)

    def onCommandActivate(self, event=None):
        if not getattr(self, "_native_activation", False):
            self._sync_category_filter()
        return super().onCommandActivate(event)
        # # Log de débogage optionnel
        # # log.debug(f"Category {self.category} filtered: {state}")


# --- Commands for View Menu ---


class ViewViewer(settings_uicommandtk.SettingsCommand, ViewerCommand):
    """
    Action pour ouvrir une nouvelle visionneuse d'une classe spécifique.

    Attributs :
        taskFile (TaskFile) : Le fichier de tâches utilisé par la visionneuse.
        viewerClass (class) : La classe de la visionneuse à ouvrir.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour ouvrir une nouvelle visionneuse.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires, y compris 'taskFile' et 'viewerClass'.
        """
        self.taskFile = kwargs.pop("taskFile")
        self.viewerClass = kwargs.pop("viewerClass")
        kwargs.setdefault("bitmap", self.viewerClass.defaultBitmap)
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        """
        Ouvre une nouvelle instance de la visionneuse spécifiée.
        """
        from taskcoachlib.guitk.viewer import factorytk

        factorytk.addOneViewer(
            self.viewer, self.taskFile, self.settings, self.viewerClass
        )
        self.increaseViewerCount()

    def increaseViewerCount(self):
        """
        Augmente le compteur de la classe visionneuses ouvertes,
        ouvre et enregistre la valeur dans les paramètres.
        """
        setting = self.viewerClass.__name__.lower() + "count"
        viewerCount = self.settings.getint("view", setting)
        self.settings.set("view", setting, str(viewerCount + 1))


class ViewEffortViewerForSelectedTask(
    settings_uicommandtk.SettingsCommand, ViewerCommand
):
    """
    Action pour ouvrir une visionneuse d'efforts pour les tâches sélectionnées.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour ouvrir une visionneuse d'efforts.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires, y compris 'taskFile'.
        """
        from taskcoachlib.guitk.viewer import efforttk

        self.viewerClass = efforttk.EffortViewerForSelectedTasks
        self.taskFile = kwargs.pop("taskFile")
        kwargs["bitmap"] = efforttk.Effortviewer.defaultBitmap
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        """
        Ouvre une visionneuse d'efforts pour les tâches sélectionnées.
        """
        from taskcoachlib.guitk.viewer import factorytk

        factorytk.addOneViewer(
            self.viewer, self.taskFile, self.settings, self.viewerClass
        )


class RenameViewer(ViewerCommand):
    """
    Action pour renommer la visionneuse sélectionnée.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande de renommage de la visionneuse.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Rename viewer..."),
            helpText=_("Rename the selected viewer"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Renomme la visionneuse active avec un nouveau nom.
        """
        # Fait : remplacer wx.TextEntryDialog par Tkinter
        activeViewer = self.viewer.activeViewer()
        # viewerNameDialog = wx.TextEntryDialog(
        #     self.mainWindow(),  # parent
        #     _("New title for the viewer:"),  # message
        #     _("Rename viewer"),  # caption
        #     activeViewer.title(),  # default value
        # )
        # Pour remplacer wx.TextEntryDialog() avec Tkinter,
        # utilisez simpledialog.askstring() ou créez une fenêtre avec un widget Entry et un bouton pour valider l'entrée texte.
        viewer_name_dialog = simpledialog.askstring(
            _("Rename viewer"),  # caption
            _("New title for the viewer:"),  # message
            initialvalue=activeViewer.title(),  # default value
            parent=_tk_parent(self.mainWindow()),  # parent
        )
        # if viewerNameDialog.ShowModal() == wx.ID_OK:
        #     activeViewer.setTitle(viewerNameDialog.GetValue())
        if viewer_name_dialog is not None:
            activeViewer.setTitle(viewer_name_dialog)
        # # # Nettoyage de la boîte de dialogue :
        # # viewerNameDialog.Destroy()
        # viewer_name_dialog.destroy()  # Retirer si problème
        return viewer_name_dialog

    def enabled(self, event=None):
        """
        Active la commande uniquement si une visionneuse est active.
        """
        return bool(self.viewer.activeViewer())


class ActivateViewer(ViewerCommand):
    """
    Action pour activer une autre visionneuse dans la direction spécifiée.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour changer de visionneuse.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        self.direction = kwargs.pop("forward")
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        """
        Change de visionneuse dans la direction spécifiée.
        """
        self.viewer.containerWidget.advanceSelection(self.direction)

    def enabled(self, event=None) -> bool:
        """
        Active la commande uniquement s'il y a plus d'une visionneuse.
        """
        # return self.viewer.containerWidget.viewerCount() > 1
        return self.viewer.containerWidget.viewer_count > 1


class HideCurrentColumn(ViewerCommand):
    """
    Action pour masquer la colonne actuellement sélectionnée dans la visionneuse.
    """

    def __init__(self, *args, menu=None, **kwargs):
        """
        Initialise la commande pour masquer la colonne sélectionnée.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        self._column_menu = menu
        super().__init__(
            menuText=_("&Hide this column"),
            helpText=_("Hide the selected column"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """Masque la colonne ciblée dans la visionneuse si le viewer l'autorise."""
        # columnPopupMenu = event.GetEventObject()
        index = self._column_index(event)
        # self.viewer.hideColumn(columnPopupMenu.columnIndex)
        if self._can_hide(index):
            self.viewer.hideColumn(index)

    # def enabled(self, event=None) -> bool:
    def enabled(self, event=None):
        """
        Vérifie si la commande peut être exécutée,
        en déterminant la colonne actuelle basée sur la position de la souris.

        Args :
            event : L'événement pour lequel la disponibilité de la commande est vérifiée.
        """
        # Returns :
        #     (bool) : True si la colonne peut être masquée, sinon False.
        #
        index = self._column_index(event)
        return self._can_hide(index)

    def _can_hide(self, index):
        return (
            index is not None
            and index < len(self.viewer.visibleColumns())
            and self.viewer.isHideableColumn(index)
        )

    def _column_index(self, event):
        """Résout la colonne mémorisée, sans confondre indice Tcl et indice métier."""
        for target in (self._column_menu, event):
            for name in ('columnIndex', 'column_index'):
                index = getattr(target, name, None)
                if isinstance(index, int) and not isinstance(index, bool) and index >= 0:
                    return index
        widget = self.viewer.getWidget()
        popup = getattr(widget, 'popupColumn', None)
        name = popup() if callable(popup) else None
        if name is None and self._column_menu is None:
            lookup = getattr(widget, 'columnNameAt', None)
            if callable(lookup):
                try:
                    name = lookup(widget.winfo_pointerx()-widget.winfo_rootx())
                except tk.TclError:
                    return None
        return next((i for i, col in enumerate(self.viewer.visibleColumns())
                     if (col.name() if callable(getattr(col, 'name', None)) else col) == name), None)
        # Points clés de la conversion :
        #
        #     Coordonnées de la souris :
        #
        #         wx.GetMousePosition() devient widget.winfo_pointerxy().
        #
        #         La conversion en coordonnées relatives se fait
        #         en soustrayant winfo_rootx() et winfo_rooty().
        #
        #     HitTest vs Identify :
        #
        #         Le HitTest de wx est remplacé par widget.identify_column(x).
        #
        #         Attention : identify_column renvoie l'identifiant visuel
        #         (ex: #1 pour la première colonne affichée).
        #         Si vos colonnes peuvent être déplacées par l'utilisateur,
        #         assurez-vous que self.viewer.isHideableColumn attend bien l'index visuel
        #         et non l'index logique du modèle.
        #
        #     Gestion de l'index -1 :
        #
        #         Dans la version wx, vous aviez un correctif pour le -1.
        #         Ici, le try...except et la vérification if not column_id gèrent les cas
        #         où la souris n'est pas au-dessus d'une colonne valide.
        #
        #     doCommand :
        #
        #         Pour que doCommand fonctionne avec votre event.GetEventObject().columnIndex,
        #         assurez-vous que le menu contextuel que vous ouvrez
        #         stocke bien l'index calculé au moment du clic droit
        #         (souvent via une variable temporaire dans le widget
        #         au moment de l'événement <Button-3>).


class ViewColumn(ViewerCommand, settings_uicommandtk.UICheckCommand):
    """
    Action pour afficher ou masquer une colonne spécifique dans la visionneuse.

    Cette commande contrôle la visibilité d'une colonne unique en fonction du nom de la colonne et de son état actuel (affiché ou masqué).
    """
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("kind", "checkbutton")
        super().__init__(*args, **kwargs)

    def _on_variable_changed(self, *args):
        """La commande, non la trace Tk, persiste l'état du viewer."""
        pass


    def isSettingChecked(self) -> bool:
        """
        Vérifie si la colonne est actuellement visible.

        Returns :
            (bool) : True si la colonne est visible, sinon False.
        """
        return self.viewer.isVisibleColumnByName(self.setting)

    def doCommand(self, event=None):
        """
        Exécute la commande pour afficher ou masquer la colonne en fonction de l'état du menu.

        Args :
            event : L'événement déclencheur.
        """
        self.viewer.showColumnByName(
            self.setting, self._isMenuItemChecked(event)
        )


class ViewColumns(ViewerCommand, settings_uicommandtk.UICheckCommand):
    """
    Action pour afficher ou masquer un groupe de colonnes dans la visionneuse.

    Cette commande contrôle la visibilité de plusieurs colonnes à la fois en fonction de leur nom.
    """

    def isSettingChecked(self) -> bool:
        """
        Vérifie si toutes les colonnes du groupe sont actuellement visibles.

        Returns :
            (bool) : True si toutes les colonnes sont visibles, sinon False.
        """
        for columnName in self.setting:
            if not self.viewer.isVisibleColumnByName(columnName):
                return False
        return True

    def doCommand(self, event=None):
        """
        Exécute la commande pour afficher ou masquer les colonnes en fonction de l'état du menu.

        Args :
            event : L'événement déclencheur.
        """
        show = self._isMenuItemChecked(event)
        for columnName in self.setting:
            self.viewer.showColumnByName(columnName, show)


class ViewExpandAll(mixin_uicommandtk.NeedsTreeViewerMixin, ViewerCommand):
    """
    Action pour étendre tous les éléments dans une visionneuse arborescente.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour étendre tous les éléments.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Expand all items\tShift+Ctrl+E"),
            helpText=help.viewExpandAll,
            *args,
            **kwargs,
        )

    def enabled(self, event=None) -> bool:
        """
        Active la commande uniquement s'il y a des éléments extensibles.
        """
        return super().enabled(event) and self.viewer.isAnyItemExpandable()

    def doCommand(self, event=None):
        """
        Étend tous les éléments dans la visionneuse.
        """
        self.viewer.expandAll()


class ViewCollapseAll(mixin_uicommandtk.NeedsTreeViewerMixin, ViewerCommand):
    """
    Action pour réduire tous les éléments dans une visionneuse arborescente.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour réduire tous les éléments.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("&Collapse all items\tShift+Ctrl+C"),
            helpText=help.viewCollapseAll,
            *args,
            **kwargs,
        )

    def enabled(self, event=None) -> bool:
        """
        Active la commande uniquement s'il y a des éléments réductibles.
        """
        return super().enabled(event) and self.viewer.isAnyItemCollapsable()

    def doCommand(self, event=None):
        """
        Réduit tous les éléments dans la visionneuse.
        """
        self.viewer.collapseAll()


# class ViewCollapseAll(mixin_uicommand.NeedsTreeViewerMixin, ViewerCommand):
#     """
#     Action pour réduire tous les éléments dans une visionneuse arborescente.
#     """
#     def __init__(self, *args, **kwargs):
#         super().__init__(
#             menuText=_("Collapse all"),
#             helpText=_("Collapse all items in the viewer"),
#             bitmap="collapseall",
#             *args,
#             **kwargs,
#         )
#
#     def doCommand(self, event=None):
#         # La méthode collapseAll doit être implémentée dans la classe de visionneuse Tkinter
#         self.viewer.collapseAll()


class ViewerSortByCommand(ViewerCommand, settings_uicommandtk.UIRadioCommand):
    """
    Action pour trier la visionneuse par une colonne spécifique.

    Méthodes :
        isSettingChecked() : Vérifie si la visionneuse est triée par la colonne spécifiée.
        doCommand(event) : Trie la visionneuse par la colonne spécifiée.
    """

    def isSettingChecked(self) -> bool:
        """
        Vérifie si la visionneuse est triée par la colonne spécifiée.

        Returns :
            (bool) : True si la visionneuse est triée par cette colonne, sinon False.
        """
        return self.viewer.isSortedBy(self.value)

    def doCommand(self, event=None):
        """
        Exécute la commande pour trier la visionneuse par la colonne spécifiée.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        self.viewer.sortBy(self.value)


class ViewerSortOrderCommand(
    ViewerCommand, settings_uicommandtk.UICheckCommand
):
    """
    Action pour définir l'ordre de tri de la visionneuse (ascendant ou descendant).

    Méthodes :
        isSettingChecked() : Vérifie si l'ordre de tri est ascendant.
        doCommand(event) : Change l'ordre de tri en fonction de l'état du menu.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Ascending"),
            helpText=_("Sort ascending (checked) or descending (unchecked)"),
            *args,
            **kwargs,
        )

    def isSettingChecked(self) -> bool:
        """
        Vérifie si l'ordre de tri est ascendant.

        Returns :
            (bool) : True si l'ordre est ascendant, sinon False.
        """
        return self.viewer.isSortOrderAscending()

    def doCommand(self, event=None):
        """
        Exécute la commande pour changer l'ordre de tri.

        Args :
            event : L'événement déclencheur.
        """
        self.viewer.setSortOrderAscending(self._isMenuItemChecked(event))


class ViewerSortCaseSensitive(
    ViewerCommand, settings_uicommandtk.UICheckCommand
):
    """
    Action pour définir si le tri est sensible à la casse.

    Méthodes :
        isSettingChecked() : Vérifie si le tri est sensible à la casse.
        doCommand(event) : Change la sensibilité à la casse du tri.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Sort &case sensitive"),
            helpText=_(
                "When comparing text, sorting is case sensitive "
                "(checked) or insensitive (unchecked)"
            ),
            *args,
            **kwargs,
        )

    def isSettingChecked(self) -> bool:
        """
        Vérifie si le tri est sensible à la casse.

        Returns :
            bool : True si le tri est sensible à la casse, sinon False.
        """
        return self.viewer.isSortCaseSensitive()

    def doCommand(self, event=None):
        """
        Exécute la commande pour activer ou désactiver la sensibilité à la casse du tri.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        self.viewer.setSortCaseSensitive(self._isMenuItemChecked(event))


class ViewerSortByTaskStatusFirst(
    ViewerCommand, settings_uicommandtk.UICheckCommand
):
    """
    Action pour trier les tâches par statut (actif/inactif/terminé) en priorité.

    Méthodes :
        isSettingChecked() : Vérifie si le tri est effectué d'abord par statut.
        doCommand(event) : Change la priorité de tri par statut.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Sort by status &first"),
            helpText=_(
                "Sort tasks by status (active/inactive/completed) " "first"
            ),
            *args,
            **kwargs,
        )

    def isSettingChecked(self) -> bool:
        """
        Vérifie si les tâches sont triées d'abord par statut.

        Returns :
            (bool) : True si les tâches sont triées par statut en premier, sinon False.
        """
        return self.viewer.isSortByTaskStatusFirst()

    def doCommand(self, event=None):
        """
        Exécute la commande pour trier les tâches en premier par leur statut.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        self.viewer.setSortByTaskStatusFirst(self._isMenuItemChecked(event))


class ViewerHideTasks(ViewerCommand, settings_uicommandtk.UICheckCommand):
    """
    Action pour masquer les tâches en fonction de leur statut.

    Méthodes :
        isSettingChecked() : Vérifie si les tâches avec un certain statut sont masquées.
        doCommand(event) : Masque ou affiche les tâches en fonction de leur statut.
    """

    def __init__(self, taskStatus, *args, **kwargs):
        """
        Initialise la commande avec le statut des tâches à masquer ou afficher.

        Args :
            taskStatus : Le statut des tâches (actif/inactif/terminé).
        """
        self.__taskStatus = taskStatus
        super().__init__(
            menuText=taskStatus.hideMenuText,
            helpText=taskStatus.hideHelpText,
            bitmap=taskStatus.getHideBitmap(kwargs["settings"]),
            *args,
            **kwargs,
        )

    def uniqueName(self) -> str:
        """
        Retourne un nom unique pour cette commande en fonction du statut des tâches.
        """
        return super().uniqueName() + "_" + str(self.__taskStatus)

    def isSettingChecked(self) -> bool:
        """
        Vérifie si les tâches avec le statut spécifié sont masquées.

        Returns :
            (bool) : True si ces tâches sont masquées, sinon False.
        """
        return self.viewer.isHidingTaskStatus(self.__taskStatus)

    def doCommand(self, event=None):
        """
        Exécute la commande pour masquer ou afficher les tâches avec le statut spécifié.

        Args :
            event : L'événement déclencheur.
        """
        # # if wx.GetKeyState(wx.WXK_SHIFT):
        # #     self.viewer.showOnlyTaskStatus(self.__taskStatus)
        # # else:
        # #     self.viewer.hideTaskStatus(
        # #         self.__taskStatus, self._isMenuItemChecked(event)
        # #     )
        # # La logique de gestion de SHIFT doit être adaptée à Tkinter si nécessaire.
        # # Pour l'instant, on se concentre sur l'état de la case à cocher.
        # self.viewer.hideTaskStatus(
        #     self.__taskStatus, self._isMenuItemChecked(event)
        # )
        # Pour convertir ViewerHideTasks.doCommand vers Tkinter, la difficulté réside dans le remplacement de wx.GetKeyState.
        #
        # En Tkinter, on ne peut pas interroger l'état du clavier de manière "globale" aussi facilement qu'avec wxPython au milieu d'une fonction, sauf si l'événement (event) est passé et contient les "state masks". Cependant, pour les commandes de menu, l'événement est souvent absent ou incomplet.
        #
        # Voici la conversion la plus robuste pour Tkinter :
        # En Tkinter, on vérifie si la touche Shift est pressée
        # via le masque d'état de l'événement
        # ou en interrogeant directement le système si l'événement est None.

        shift_pressed = False
        if event and hasattr(event, "state"):
            # 0x0001 est généralement le masque pour Shift dans Tkinter
            shift_pressed = bool(event.state & 0x0001)
        else:
            # Alternative si l'événement ne porte pas l'état :
            # On vérifie directement auprès du widget root (méthode spécifique à certains environnements)
            # Sinon, on considère Shift comme non pressé par défaut.
            try:
                # Cette approche fonctionne si vous avez accès au widget via le viewer
                # On utilise bindtags ou une astuce de focus, mais le plus simple
                # est souvent de passer l'état via la variable de contrôle.
                pass
            except:
                pass

        if shift_pressed:
            self.viewer.showOnlyTaskStatus(self.__taskStatus)
        else:
            # On utilise la variable liée au menu (tk.BooleanVar) pour l'état coché
            is_checked = self._isMenuItemChecked(event)
            self.viewer.hideTaskStatus(self.__taskStatus, is_checked)
        # Points importants pour la conversion :
        #
        #     Détection de la touche Shift :
        #
        #         Si doCommand est appelé par un raccourci clavier ou un clic
        #         (événement <Button>), event.state contiendra l'information. 0x0001 correspond au bit de la touche Shift.
        #
        #         Si c'est appelé depuis un menu standard Tkinter (command=...),
        #         l'objet event n'est pas transmis.
        #         Dans ce cas, la détection du "Shift + Clic sur menu" est très complexe en Tkinter pur sans bidouillages bas niveau.
        #         La plupart des applications Tkinter évitent ce comportement (Shift+Clic sur menu)
        #         car il n'est pas standard pour les menus natifs.
        #
        #     L'état "Checked" :
        #
        #         Comme pour vos commandes précédentes, j'utilise self._isMenuItemChecked(event).
        #         Assurez-vous que cette méthode pointe bien vers le .get() de votre tk.BooleanVar.
        #
        #     Alternative simplifiée : Si vous n'avez pas besoin du support de la touche Shift pour l'action de masquage (qui est un comportement très spécifique à wx), vous pourriez simplifier la commande pour ne garder que la logique else. Si le support de Shift est crucial, la méthode la plus fiable est de s'assurer que l'appelant de doCommand passe bien un événement Tkinter valide.


class ViewerHideCompositeTasks(
    ViewerCommand, settings_uicommandtk.UICheckCommand
):
    """
    Action pour masquer les tâches composites (ayant des sous-tâches).

    Méthodes :
        isSettingChecked() : Vérifie si les tâches composites sont masquées.
        doCommand(event) : Masque ou affiche les tâches composites.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour masquer les tâches composites.

        Args :
            *args : Arguments supplémentaires.
            **kwargs : Arguments nommés supplémentaires.
        """
        super().__init__(
            menuText=_("Hide c&omposite tasks"),
            helpText=_("Show/hide tasks with subtasks in list mode"),
            *args,
            **kwargs,
        )

    def isSettingChecked(self) -> bool:
        """
        Vérifie si les tâches composites sont actuellement masquées.

        Returns :
            bool : True si les tâches composites sont masquées, sinon False.
        """
        return self.viewer.isHidingCompositeTasks()

    def enabled(self, event=None) -> bool:
        """
        Active la commande uniquement si la visionneuse n'est pas en mode arborescence.

        Returns :
            (bool) : True si la visionneuse est en mode liste, sinon False.
        """
        return not self.viewer.isTreeViewer()

    def doCommand(self, event=None):
        """
        Exécute la commande pour masquer ou afficher les tâches composites.

        Args :
            event (wx.Event) : L'événement déclencheur.
        """
        self.viewer.hideCompositeTasks(self._isMenuItemChecked(event))


class Edit(mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand):
    """
    Commande pour modifier les éléments sélectionnés dans une visionneuse.

    Cette commande permet d'ouvrir un éditeur pour modifier l'élément sélectionné
    ou d'accepter les modifications dans un champ de texte en cours d'édition.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour éditer les éléments avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Edit...\tRETURN"),
            helpText=_("Edit the selected item(s)"),
            bitmap="edit",
            *args,
            **kwargs,
        )
        # La conversion de la classe Edit pour Tkinter nécessite de
        # remplacer la logique de recherche récursive du parent (le while windowWithFocus)
        # et de s'adapter au fonctionnement des éditeurs de cellules
        # (souvent des widgets temporaires comme Entry) dans un environnement ttk.Treeview.

    def doCommand(self, event=None, show=True):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        inline = self.findEditCtrl(widget)
        if inline is not None:
            for name in ("finish", "accept_changes"):
                method = getattr(inline, name, None)
                if callable(method):
                    return method()
            return None
        if not self.enabled(event):
            return None
        window = self.viewer.editItemDialog(self.viewer.curselection(), self.bitmap, getattr(event, "columnName", ""))
        return _present_dialog(window, show)

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.findEditCtrl(widget):
            return True
        if mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget):
            return False
        return bool(super().enabled(event))

    # @staticmethod
    def findEditCtrl(self, window_with_focus):
        return mixin_uicommandtk.TkUtilsMixin.findEditCtrl(window_with_focus)

    # Changements majeurs effectués :
    #
    #     Recherche du Parent (findEditCtrl):
    #
    #         En Tkinter, winfo_parent() renvoie le chemin sous forme de chaîne
    #         (ex: ".frame.button").
    #         Il faut utiliser nametowidget()
    #         pour récupérer l'objet Python correspondant
    #         afin de continuer la remontée de l'arbre.
    #
    #     Gestion de l'événement :
    #
    #         Utilisation de getattr(event, 'columnName', "")
    #         qui est plus propre que le bloc try/except pour Tkinter.
    #
    #     Validation de l'édition (Finish) :
    #
    #         Les widgets d'édition en ligne (inline editing)
    #         dans les Treeviews Tkinter n'ont pas de classe standard comme hypertreelist.EditCtrl.
    #         J'ai utilisé une vérification hasattr pour finish ou accept_changes,
    #         ce qui est plus flexible.
    #
    #     Affichage du dialogue :
    #
    #         Remplacement de editor.Show(show) par une logique compatible
    #         avec les Toplevel de Tkinter (deiconify ou show).


class EditTrackedTasks(TaskListCommand, settings_uicommandtk.SettingsCommand):
    """
    Modifier les tâches suivies.

    Cette commande permet de modifier les tâches actuellement suivies.

    Arguments :
        * aucun

    Paramètres :
        * aucun

    Retours :
        * une boîte de dialogue d'édition de tâche

    Exceptions :
        * aucune
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Edit &tracked task...\tShift-Alt-T"),
            helpText=_("Edit the currently tracked task(s)"),
            bitmap="edit",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show: bool = True):
        """
        Ouvre la boîte de dialogue de modification de la tâche suivie.

        Args :
            event :
            show :

        Returns :
        """
        editTaskDialog = editor.TaskEditor(
            _tk_parent(self.mainWindow()),
            self.taskList.tasksBeingTracked(),
            self.settings,
            self.taskList,
            self.mainWindow().taskFile,
            bitmap=self.bitmap,
        )
        # editTaskDialog.Show(show)
        if show:
            editTaskDialog.deiconify()
        else:
            editTaskDialog.withdraw()
        return editTaskDialog  # for testing purposes

    def enabled(self, event=None):
        """
        Vérifie si les tâches sont suivies.

        Args :
            event:

        Returns :
        """
        return any(self.taskList.tasksBeingTracked())


class Delete(mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand):
    """
    Commande pour supprimer les éléments sélectionnés dans une visionneuse.

    Cette commande permet de supprimer les éléments sélectionnés ou de simuler
    une suppression de texte dans un champ de texte actif.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande pour supprimer les éléments avec les options de menu et d'icône appropriées.
        """
        super().__init__(
            menuText=_("&Delete\tCtrl+DEL"),
            helpText=_("Delete the selected item(s)"),
            bitmap="delete",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            if not _text_can_delete(widget):
                return None
            try:
                if _text_has_selection(widget):
                    return widget.delete("sel.first", "sel.last")
                return widget.delete("insert")
            except tk.TclError:
                log.debug("Text deletion unavailable", exc_info=True)
            return None
        if self.enabled(event):
            categories = [item for item in self.viewer.curselection() if isinstance(item, category.Category)]
            assigned = self._getAssignedObjectsForCategories(categories)
            if assigned:
                self._showCategoryInUseDialog(assigned)
                return None
            action = self.viewer.deleteItemCommand()
            if action is not None:
                return action.do()
        # Explications des changements :
        #
        #     Distinction Text vs Entry :
        #
        #         Dans wxPython, wx.TextCtrl est unifié.
        #
        #         Dans Tkinter, un widget tk.Text (multi-ligne) et un tk.Entry (mono-ligne) gèrent la sélection différemment. J'ai ajouté des vérifications pour les deux.
        #
        #     Gestion de la sélection (GetSelection -> tag_ranges / selection_present) :
        #
        #         Pour tk.Text, on vérifie si le tag "sel" existe.
        #
        #         Pour tk.Entry, on utilise la méthode selection_present().
        #
        #     Suppression du caractère suivant (Simuler la touche "Suppr") :
        #
        #         Si aucune sélection n'est active, on supprime le caractère situé juste après le curseur d'insertion (tk.INSERT ou "insert"). C'est l'équivalent du pos, pos + 1 dans votre code wx original.
        #
        #     Sécurité : Le bloc try...except tk.TclError évite que l'application ne plante si l'index est invalide (par exemple si le curseur est à la toute fin du texte).

    def enabled(self, event=None):
        widget = self._safe_focus_get(_tk_parent(self.mainWindow()))
        if self.windowIsTextCtrl(widget):
            return _text_can_delete(widget)
        return bool(super().enabled(event))

    @staticmethod
    def windowIsTextCtrl(widget):
        return mixin_uicommandtk.TkUtilsMixin.windowIsTextCtrl(widget)

    @staticmethod
    def _getAssignedObjectsForCategories(categories):
        """Include descendants, even when they are not visible in the viewer."""
        assigned = {}
        for item in categories:
            for child in (item, *item.children(recursive=True)):
                objects = list(child.categorizables())
                if objects:
                    assigned[child] = objects
        return assigned

    def _findNoteOwner(self, targetNote, taskFile):
        for owner in (*taskFile.tasks(), *taskFile.categories()):
            if any(item is targetNote for item in owner.notes(recursive=True)):
                return owner
        return None

    def _getObjectDisplayPath(self, item, taskFile):
        label = "[%s] %s" % (type(item).__name__, item.subject(recursive=True))
        if isinstance(item, note.Note):
            owner = self._findNoteOwner(item, taskFile)
            if owner is not None:
                label = "[%s] %s -> %s" % (type(owner).__name__, owner.subject(recursive=True), label)
        return label

    def _showCategoryInUseDialog(self, assignedObjects):
        """List the objects blocking category deletion in a scrollable window."""
        main = self.mainWindow()
        parent = _tk_parent(main)
        window = tk.Toplevel(parent)
        window.title(_("Cannot Delete - Category In Use"))
        window.transient(parent)
        ttk.Label(window, text=_("Cannot delete the selected category/categories because they have assigned objects:"), wraplength=560).pack(fill=tk.X, padx=10, pady=10)
        frame = ttk.Frame(window)
        frame.pack(fill=tk.BOTH, expand=True, padx=10)
        contents = tk.Text(frame, wrap="word", width=72, height=18)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=contents.yview)
        contents.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        contents.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        for item, objects in assignedObjects.items():
            contents.insert(tk.END, _("Category: %s") % item.subject(recursive=True) + "\n")
            for obj in sorted(objects, key=lambda x: x.subject(recursive=True)):
                contents.insert(tk.END, "  - " + self._getObjectDisplayPath(obj, main.taskFile) + "\n")
            contents.insert(tk.END, "\n")
        contents.configure(state=tk.DISABLED)
        ttk.Label(window, text=_("Please remove these assignments before deleting the category."), wraplength=560).pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(window, text=_("OK"), command=window.destroy).pack(pady=(0, 10))
        window.bind("<Escape>", lambda event: window.destroy())
        window.grab_set()
        return window


# --- Commands for Task Menu ---


# class TaskNew(TaskListCommand, mixin_uicommand.NeedsSelectionMixin):
class TaskNew(TaskListCommand, settings_uicommandtk.SettingsCommand):
    """
    Commande pour créer une nouvelle tâche.
    """

    def __init__(self, *args, **kwargs):
        # Dictionnaire de mots-clés à utiliser pour la création de la tâche :
        self.taskKeywords = kwargs.pop("taskKeywords", dict())
        #  Liste de tâches dans laquelle créer la nouvelle tâche :
        taskList = kwargs["taskList"]
        if "menuText" not in kwargs:  # Provide for subclassing
            if hasattr(taskList, "newItemMenuText"):
                kwargs["menuText"] = taskList.newItemMenuText
            else:
                kwargs["menuText"] = ""
            if hasattr(taskList, "newItemHelpText"):
                kwargs["helpText"] = taskList.newItemHelpText
            else:
                kwargs["helpText"] = ""
        super().__init__(bitmap="new", *args, **kwargs)
        # super().__init__(
        #     menuText=_("New task\tCtrl+T"),
        #     # helpText=help.newTask,
        #     bitmap="task",
        #     *args,
        #     **kwargs,
        # )

    def doCommand(self, event=None, show: bool = True):
        # Cette partie est complexe car elle dépend de la structure de l'application
        # et des dialogues. Nous allons simuler la création de la commande
        # et l'affichage d'un dialogue.
        # Préparation des mots-clés de la tâche :
        # Copie les mots-clés fournis par l'utilisateur dans le constructeur (taskKeywords) :
        kwargs = self.taskKeywords.copy()
        # Vérifie si des paramètres par défaut doivent être appliqués pour les dates et rappels en fonction des paramètres de configuration :
        if self.__shouldPresetPlannedStartDateTime():
            kwargs.setdefault("plannedStartDateTime", (
                task.Task.suggestedPlannedStartDateTime()
            ))
        if self.__shouldPresetDueDateTime():
            kwargs.setdefault("dueDateTime", task.Task.suggestedDueDateTime())
        if self.__shouldPresetActualStartDateTime():
            kwargs.setdefault("actualStartDateTime", (
                task.Task.suggestedActualStartDateTime()
            ))
        if self.__shouldPresetCompletionDateTime():
            kwargs.setdefault("completionDateTime", (
                task.Task.suggestedCompletionDateTime()
            ))
        if self.__shouldPresetReminderDateTime():
            kwargs.setdefault("reminder", (
                task.Task.suggestedReminderDateTime()
            ))
        #  Création de la commande NewTaskCommand :
        #             Utilise la classe command.NewTaskCommand pour créer une nouvelle tâche en tenant compte des mots-clés préparés.
        #             Inclut les catégories, prérequis et dépendances définies par les méthodes categoriesForTheNewTask, prerequisitesForTheNewTask et dependenciesForTheNewTask.
        newTaskCommand = command.NewTaskCommand(
            self.taskList,
            categories=self.categoriesForTheNewTask(),
            prerequisites=self.prerequisitesForTheNewTask(),
            dependencies=self.dependenciesForTheNewTask(),
            **kwargs,
        )
        # newTaskCommand = command.NewTaskCommand(
        #     self.taskList,
        #     parentTask=self.curselection()
        # )
        # Exécution de la commande de création de tâche :
        #             Exécute la commande NewTaskCommand pour créer la nouvelle tâche dans la liste de tâches.
        newTaskCommand.do()
        # Supposons qu'un TaskEditor est disponible pour Tkinter
        # editor.TaskEditor(self.mainWindow(), ...).show()
        newTaskDialog = editor.TaskEditor(
            _tk_parent(self.mainWindow()),
            newTaskCommand.items,
            self.settings,
            self.taskList,
            self.mainWindow().taskFile,
            bitmap=self.bitmap,
            items_are_new=True,
        )
        # Affiche le dialogue d'édition de tâche (Show) avec l'option de contrôle de l'affichage (show).
        return _present_dialog(newTaskDialog, show)  # for testing purposes

    def categoriesForTheNewTask(self):
        """
        Détermine les catégories à attribuer à la nouvelle tâche.

        Retourne une liste de catégories filtrées à partir du fichier de tâches courant.
        """
        return self.mainWindow().taskFile.categories().filteredCategories()

    def prerequisitesForTheNewTask(self):
        """
        Détermine les tâches prérequises pour la nouvelle tâche.

        Actuellement, cette méthode retourne une liste vide, indiquant qu'aucune tâche
        n'est prérequise.
        """
        return []

    def dependenciesForTheNewTask(self):
        """
        Détermine les tâches dépendantes de la nouvelle tâche.

        Actuellement, cette méthode retourne une liste vide, indiquant qu'aucune tâche
        ne dépend de la nouvelle tâche.
        """
        return []

    def __shouldPresetPlannedStartDateTime(self):
        """
        Détermine si la date de début prévue doit être préremplie.

        Vérifie si une date de début n'a pas été spécifiée dans les mots-clés de la tâche
        et si le paramètre de configuration `defaultplannedstartdatetime` est défini sur "preset".

        Returns :
            bool : True si la date de début prévue doit être préremplie, False sinon.
        """
        return (
            "plannedStartDateTime" not in self.taskKeywords
            and self.settings.get(
                "view", "defaultplannedstartdatetime"
            ).startswith("preset")
        )

    def __shouldPresetDueDateTime(self):
        """
        Détermine si la date d'échéance doit être préremplie.

        Vérifie si une date d'échéance n'a pas été spécifiée dans les mots-clés de la tâche
        et si le paramètre de configuration `defaultduedatetime` est défini sur "preset".

        Returns :
            bool : True si la date d'échéance doit être préremplie, False sinon.
        """
        return (
            "dueDateTime" not in self.taskKeywords
            and self.settings.get(
                "view", "defaultduedatetime"
            ).startswith("preset")
        )

    def __shouldPresetActualStartDateTime(self):
        """
        Détermine si la date de début réelle doit être préremplie.

        Vérifie si une date de début réelle n'a pas été spécifiée dans les mots-clés de la tâche
        et si le paramètre de configuration `defaultactualstartdatetime` est défini sur "preset".

        Returns :
            bool : True si la date de début réelle doit être préremplie, False sinon.
        """
        return (
            "actualStartDateTime" not in self.taskKeywords
            and self.settings.get(
                "view", "defaultactualstartdatetime"
            ).startswith("preset")
        )

    def __shouldPresetCompletionDateTime(self):
        """
        Détermine si la date de fin doit être préremplie.

        Vérifie si une date de fin n'a pas été spécifiée dans les mots-clés de la tâche
        et si le paramètre de configuration `defaultcompletiondatetime` est défini sur "preset".

        Returns :
            bool : True si la date de fin doit être préremplie, False sinon.
        """
        return (
            "completionDateTime" not in self.taskKeywords
            and self.settings.get(
                "view", "defaultcompletiondatetime"
            ).startswith("preset")
        )

    def __shouldPresetReminderDateTime(self):
        """
        Détermine si la date de rappel doit être préremplie.

        Vérifie si une date de rappel n'a pas été spécifiée dans les mots-clés de la tâche
        et si le paramètre de configuration `defaultreminderdatetime` est défini sur "preset".

        Returns :from taskcoachlib import patterns, persistence, help  # pylint: disable=W0622
            bool : True si la date de rappel doit être préremplie, False sinon.
        """
        return "reminder" not in self.taskKeywords and self.settings.get(
            "view", "defaultreminderdatetime"
        ).startswith("preset")


# class TaskTemplateNew(TaskListCommand, mixin_uicommand.NeedsSelectionMixin, mixin_uicommand.NeedsFileMixin):
class TaskTemplateNew(TaskNew):
    """
    Commande pour créer une nouvelle tâche à partir d'un modèle.
    """

    def __init__(self, filename, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__filename = filename
        # Read the template task to get the menu text
        templateTask = self.__readTemplate()
        self.menuText = "&" + templateTask.subject().replace("&", "&&")
        self.helpText = (
            _("Create a new task from the template %s") % self.__filename
        )

    def __readTemplate(self):
        with open(self.__filename, "r", newline=None, encoding="utf-8") as source:
            return persistence.TemplateXMLReader(source).read()

    def doCommand(self, event=None, show: bool = True):
        # Le modèle de tâche est lu à chaque fois car c'est le
        # TemplateXMLReader qui évalue les valeurs dynamiques (Now()
        # doit être évalué lors de la création de la tâche par exemple).
        templateTask = self.__readTemplate()
        # La logique de création et d'affichage de la boîte de dialogue
        # est à adapter pour Tkinter.
        log.info(f"Creating new task from template: {self.__filename}")
        # Créer et exécuter la commande...
        kwargs = templateTask.__getcopystate__()  # pylint: disable=E1103
        kwargs["categories"] = self.categoriesForTheNewTask()
        # Création d'une nouvelle tâche :
        newTaskCommand = command.NewTaskCommand(self.taskList, **kwargs)
        # Exécution de la commande de création :
        newTaskCommand.do()
        # pylint: disable=W0142
        # Ouverture du dialogue d'édition :
        newTaskDialog = editor.TaskEditor(
            _tk_parent(self.mainWindow()),
            newTaskCommand.items,
            self.settings,
            self.taskList,
            self.mainWindow().taskFile,
            bitmap=self.bitmap,
            items_are_new=True,
        )
        return _present_dialog(newTaskDialog, show)  # for testing purposes


# class TaskNewFromTemplateButton(
#     mixin_uicommandtk.PopupButtonMixin,
#     TaskListCommand,
#     settings_uicommandtk.SettingsCommand,
# ):
# --- PopupButtonMixin a été converti car il utilisait des fonctionnalités
# wxPython qui n'ont pas d'équivalent direct dans Tkinter ---
# Historical wx name, without breaking the name used by menutk.
TaskNewFromTemplate = TaskTemplateNew


class TaskNewFromTemplateButton(
    mixin_uicommandtk.PopupButtonMixin,
    TaskListCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour créer une nouvelle tâche à partir d'un modèle.

    Cette classe combine les fonctionnalités de `mixin_uicommandtk.PopupButtonMixin`,
    `TaskListCommand` et `settings_uicommandtk.SettingsCommand` pour fournir une
    commande de bouton contextuel qui ouvre un menu de modèles de tâches.

    Lorsqu'un modèle de tâche est sélectionné, une nouvelle tâche est créée en
    utilisant le modèle comme base.
    """

    # Important
    # Après avoir effectué cette modification, il est crucial de tester la fonctionnalité de création de tâches à partir de modèles pour s'assurer qu'elle fonctionne toujours correctement. Si vous rencontrez d'autres problèmes, n'hésitez pas à me le faire savoir.
    # De plus, si PopupButtonMixin est toujours nécessaire pour d'autres boutons, assurez-vous qu'il est correctement adapté à Tkinter et qu'il ne reçoit pas d'arguments inattendus.
    def doCommand(self, event=None):
        return self.show_popup_menu(event)

    def createPopupMenu(self):
        """
        Crée le menu contextuel pour la commande.

        Cette méthode crée un menu contextuel contenant des options pour créer une nouvelle
        tâche à partir de différents modèles de tâches.

        Returns :
            (tk.Menu) : Le menu contextuel créé.
        """
        from taskcoachlib.guitk import menutk

        root = _tk_parent(self.mainWindow())

        return menutk.TaskTemplateMenu(
            # # self, self.mainWindow(), self.taskList, self.settings
            # _tk_parent(self.mainWindow()), self.mainWindow(), self.taskList, self.settings
            root, root, self.taskList, self.settings
        )

    def getMenuText(self):
        """
        Obtient le texte à afficher pour la commande dans le menu principal.

        Returns :
            (str) : Le texte à afficher dans le menu.
        """
        return _("New task from &template")

    def getHelpText(self):
        """
        Obtient le texte d'aide pour la commande.

        Returns :
            (str) : Le texte d'aide à afficher pour la commande.
        """
        return _("Create a new task from a template")


class NewTaskWithSelectedCategories(TaskNew, ViewerCommand):
    """
    Commande d'interface utilisateur pour créer une nouvelle tâche avec les catégories sélectionnées.

    Cette classe hérite de `TaskNew` et `ViewerCommand` pour créer une nouvelle tâche avec les catégories
    actuellement sélectionnées dans la vue courante.

    Args :
        *args, **kwargs : Arguments supplémentaires passés au constructeur de la classe de base.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("New task with selected &categories..."),
            helpText=_(
                "Insert a new task with the selected categories checked"
            ),
            *args,
            **kwargs,
        )

    def categoriesForTheNewTask(self):
        """
        Détermine les catégories à attribuer à la nouvelle tâche en fonction des catégories sélectionnées dans la vue courante.

        Returns :
            (list) : Une liste des catégories sélectionnées.
        """
        return self.viewer.curselection()

    def enabled(self, event=None):
        return bool(self.viewer is not None and self.viewer.isShowingCategories() and self.viewer.curselection() and super().enabled(event))


class NewTaskWithSelectedTasksAsPrerequisites(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskNew, ViewerCommand
):
    """
    Commande d'interface utilisateur pour créer une nouvelle tâche avec les tâches sélectionnées comme prérequis.

    Cette classe hérite de `mixin_uicommand.NeedsSelectedTasksMixin`, `TaskNew` et `ViewerCommand`.
    Elle crée une nouvelle tâche avec les tâches sélectionnées dans la vue courante comme prérequis.

    Args :
        *args, **kwargs : Arguments supplémentaires passés au constructeur de la classe de base.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("New task with selected tasks as &prerequisites..."),
            helpText=_(
                "Insert a new task with the selected tasks as prerequisite tasks"
            ),
            *args,
            **kwargs,
        )

    def prerequisitesForTheNewTask(self):
        """
        Détermine les tâches prérequises pour la nouvelle tâche en fonction des tâches sélectionnées dans la vue courante.

        Returns :
            (list) : Une liste des tâches sélectionnées en tant que prérequis.
        """
        return self.viewer.curselection()


class NewTaskWithSelectedTasksAsDependencies(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskNew, ViewerCommand
):
    """
    Commande d'interface utilisateur pour créer une nouvelle tâche avec les tâches sélectionnées comme dépendances.

    Cette classe hérite de `mixin_uicommand.NeedsSelectedTasksMixin`, `TaskNew` et `ViewerCommand`.
    Elle crée une nouvelle tâche avec les tâches sélectionnées dans la vue courante comme dépendances.

    Args :
        *args, **kwargs : Arguments supplémentaires passés au constructeur de la classe de base.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("New task with selected tasks as &dependents..."),
            helpText=_(
                "Insert a new task with the selected tasks as dependent tasks"
            ),
            *args,
            **kwargs,
        )

    def dependenciesForTheNewTask(self):
        """
        Détermine les tâches dépendantes de la nouvelle tâche en fonction des tâches sélectionnées dans la vue courante.

        Returns :
            (list) : Une liste des tâches sélectionnées en tant que dépendances.
        """
        return self.viewer.curselection()


class NewSubItem(
    mixin_uicommandtk.NeedsOneSelectedCompositeItemMixin, ViewerCommand
):
    """
    Commande d'interface utilisateur pour créer un nouvel élément enfant.

    Cette classe hérite de `mixin_uicommand.NeedsOneSelectedCompositeItemMixin` et `ViewerCommand`.
    Elle permet de créer un nouvel élément enfant (sous-tâche, sous-note ou sous-catégorie)
    pour l'élément sélectionné dans la vue courante.

    Le texte du menu et l'icône de la commande sont adaptés en fonction du type de l'élément
    parent sélectionné.
    """

    shortcut = (
        "\tCtrl+INS" if operating_system.isWindows() else "\tShift+Ctrl+N"
    )
    # defaultMenuText = _('New &subitem...') + shortcut
    # TypeError: unsupported operand type(s) for +: 'NoneType' and 'str'
    defaultMenuText = _("New &subitem...") + shortcut
    labels = {
        task.Task: _("New &subtask..."),
        note.Note: _("New &subnote..."),
        category.Category: _("New &subcategory..."),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.defaultMenuText,
            helpText=_("Insert a new subitem of the selected item"),
            bitmap="newsub",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show=True):
        return _present_dialog(self.viewer.newSubItemDialog(bitmap=self.bitmap), show)

    def onUpdateUI(self, event=None):
        super().onUpdateUI(event)
        self.updateMenuText(self.__menuText())

    def __menuText(self):
        for class_ in self.labels:
            if self.viewer.curselectionIsInstanceOf(class_):
                return self.labels[class_] + self.shortcut
        return self.defaultMenuText


class TaskMarkActive(
    mixin_uicommandtk.NeedsSelectedTasksMixin,
    settings_uicommandtk.SettingsCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour marquer des tâches comme actives.

    Cette classe permet de marquer les tâches sélectionnées comme actives. Une tâche est
    considérée active si sa date de début réelle est antérieure à la date actuelle ou si
    elle est déjà marquée comme terminée.

    La commande nécessite la sélection d'au moins une tâche et vérifie si les tâches
    sélectionnées peuvent être marquées comme actives avant d'exécuter l'action.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap=task.active.getBitmap(kwargs["settings"]),
            menuText=_("Mark task &active\tAlt+RETURN"),
            helpText=_("Mark the selected task(s) active"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        command.MarkActiveCommand(
            self.viewer.presentation(), self.viewer.curselection()
        ).do()

    def enabled(self, event=None):
        def canBeMarkedActive(aTask):
            if aTask:
                return (
                    aTask.actualStartDateTime() > date.Now() or aTask.completed()
                )
            return False

        return super().enabled(event) and any(
            [canBeMarkedActive(task) for task in self.viewer.curselection()]
        )


class TaskMarkInactive(
    mixin_uicommandtk.NeedsSelectedTasksMixin,
    settings_uicommandtk.SettingsCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour marquer des tâches comme inactives.

    Cette classe permet de marquer les tâches sélectionnées comme inactives. Une tâche peut
    être marquée inactive si elle n'est pas déjà inactive et n'est pas considérée en retard.

    La commande nécessite la sélection d'au moins une tâche et vérifie si les tâches
    sélectionnées peuvent être marquées comme inactives avant d'exécuter l'action.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap=task.inactive.getBitmap(kwargs["settings"]),
            menuText=_("Mark task &inactive\tCtrl+Alt+RETURN"),
            helpText=_("Mark the selected task(s) inactive"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        command.MarkInactiveCommand(
            self.viewer.presentation(), self.viewer.curselection()
        ).do()

    def enabled(self, event=None):
        def canBeMarkedInactive(aTask):
            return not aTask.inactive() and not aTask.late()

        return super().enabled(event) and any(
            [canBeMarkedInactive(task) for task in self.viewer.curselection()]
        )


class TaskMarkCompleted(
    mixin_uicommandtk.NeedsSelectedTasksMixin,
    settings_uicommandtk.SettingsCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour marquer des tâches comme terminées.

    Cette classe permet de marquer les tâches sélectionnées comme terminées.
    Une tâche est considérée terminée si elle n'est pas déjà marquée comme terminée.

    La commande nécessite la sélection d'au moins une tâche et vérifie si les tâches
    sélectionnées peuvent être marquées comme terminées avant d'exécuter l'action.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap=task.completed.getBitmap(kwargs["settings"]),
            menuText=_("Mark task &completed\tCtrl+RETURN"),
            helpText=_("Mark the selected task(s) completed"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        markCompletedCommand = command.MarkCompletedCommand(
            self.viewer.presentation(), self.viewer.curselection()
        )
        markCompletedCommand.do()

    def enabled(self, event=None):
        def canBeMarkedCompleted(task):
            return not task.completed()

        return super().enabled(event) and any(
            [canBeMarkedCompleted(task) for task in self.viewer.curselection()]
        )


class TaskPriorityParentMenu(mixin_uicommandtk.NeedsSelectedTasksMixin, ViewerCommand):
    """Commande passive représentant le sous-menu de priorité."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("menuText", _("Priority"))
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        """Le choix d'une priorité est traité par les entrées du sous-menu."""


class TaskMaxPriority(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskListCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour définir la priorité maximale des tâches sélectionnées.

    Cette classe permet de définir la priorité maximale pour les tâches sélectionnées.
    Elle utilise la commande `MaxPriorityCommand` pour effectuer l'action.

    La commande nécessite la sélection d'au moins une tâche avant de pouvoir être exécutée.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Maximize priority\tShift+Ctrl+I"),
            helpText=help.taskMaxPriority,
            bitmap="maxpriority",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        maxPriority = command.MaxPriorityCommand(
            self.taskList, self.viewer.curselection()
        )
        maxPriority.do()


class TaskMinPriority(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskListCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour définir la priorité minimale des tâches sélectionnées.

    Cette classe permet de définir la priorité minimale pour les tâches sélectionnées.
    Elle utilise la commande `MinPriorityCommand` pour effectuer l'action.

    La commande nécessite la sélection d'au moins une tâche avant de pouvoir être exécutée.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Minimize priority\tShift+Ctrl+D"),
            helpText=help.taskMinPriority,
            bitmap="minpriority",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        minPriority = command.MinPriorityCommand(
            self.taskList, self.viewer.curselection()
        )
        minPriority.do()


class TaskIncPriority(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskListCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour augmenter la priorité des tâches sélectionnées.

    Cette classe permet d'augmenter la priorité des tâches sélectionnées d'un niveau.
    Elle utilise la commande `IncPriorityCommand` pour effectuer l'action.

    La commande nécessite la sélection d'au moins une tâche avant de pouvoir être exécutée.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Increase priority\tCtrl+I"),
            helpText=help.taskIncreasePriority,
            bitmap="incpriority",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        incPriority = command.IncPriorityCommand(
            self.taskList, self.viewer.curselection()
        )
        incPriority.do()


class TaskDecPriority(
    mixin_uicommandtk.NeedsSelectedTasksMixin, TaskListCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour diminuer la priorité des tâches sélectionnées.

    Cette classe permet de diminuer la priorité des tâches sélectionnées d'un niveau.
    Elle utilise la commande `DecPriorityCommand` pour effectuer l'action.

    La commande nécessite la sélection d'au moins une tâche avant de pouvoir être exécutée.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Decrease priority\tCtrl+D"),
            helpText=help.taskDecreasePriority,
            bitmap="decpriority",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        decPriority = command.DecPriorityCommand(
            self.taskList, self.viewer.curselection()
        )
        decPriority.do()


class DragAndDropCommand(ViewerCommand):
    """
    Classe abstraite de base pour gérer les opérations de glisser-déposer dans la vue.

    Cette classe de base définit le comportement commun pour les opérations de glisser-déposer
    dans la vue. Elle fournit des méthodes pour activer la commande (`onCommandActivate`) et
    exécuter l'action de glisser-déposer (`doCommand`).

    La méthode `createCommand` est une implémentation abstraite qui doit être redéfinie
    par les classes filles pour créer la commande spécifique en fonction des éléments
    glissés et déposés, de la partie de la vue affectée et de la colonne concernée (si applicable).

    La classe ne gère pas le traitement spécifique de l'opération de glisser-déposer.
    Les classes filles doivent implémenter la logique de déplacement des éléments.
    """

    def onCommandActivate(self, dropItem, dragItems, part, column):
        if isinstance(column, int):
            columns = self.viewer.visibleColumns()
            if column == -1:
                column = None
            elif 0 <= column < len(columns):
                column = columns[column]
            else:
                return None
        return self.doCommand(dropItem, dragItems, part, column=column)

    def doCommand(self, dropItem, dragItems, part, column):
        if not dragItems:
            return None
        action = self.createCommand(dropItem=dropItem, dragItems=dragItems, part=part, column=column, isTree=self.viewer.isTreeViewer())
        if action is not None and action.canDo():
            action.do()
            return action
        return None

    def createCommand(self, dropItem, dragItems, part, column, isTree):
        """Méthode abstraite à implémenter pour créer la commande de glisser-déposer.

        Cette méthode doit être redéfinie par les classes filles pour créer la commande
        spécifique en fonction des informations fournies (élément de dépôt, éléments glissés,
        partie de la vue et structure arborescente).

        La commande créée doit encapsuler la logique de déplacement des éléments.
        """
        raise NotImplementedError  # pragma: no cover


class OrderingDragAndDropCommand(DragAndDropCommand):
    """
    Classe concrète qui gère les opérations de glisser-déposer pour l'ordre des éléments.

    Cette classe hérite de `DragAndDropCommand` et implémente un comportement supplémentaire
    pour les opérations de glisser-déposer qui affectent l'ordre des éléments dans la vue.
    Si une opération de tri est détectée après l'exécution de la commande de base,
    une commande de tri supplémentaire est déclenchée pour garantir un ordre correct.

    Cette classe gère le cas spécifique où le glisser-déposer a pour but de réorganiser
    les éléments.
    """

    def doCommand(self, dropItem, dragItems, part, column):
        result = super().doCommand(dropItem, dragItems, part, column)
        if result is not None and result.isOrdering():
            self.viewer.sortBy("ordering")
        return result


class TaskDragAndDrop(OrderingDragAndDropCommand, TaskListCommand):
    """
    Commande de glisser-déposer spécifique aux tâches.

    Cette classe combine les fonctionnalités de `OrderingDragAndDropCommand` et
    `TaskListCommand` pour gérer le glisser-déposer des tâches. Elle crée une
    commande `DragAndDropTaskCommand` spécifique aux tâches en fonction des éléments
    glissés et déposés, de la partie de la vue affectée et de la colonne concernée.

    Cette classe permet de déplacer des tâches et de maintenir l'ordre de la liste
    de tâches à jour après un glisser-déposer.
    """

    def createCommand(self, dropItem, dragItems, part, column, isTree):
        return command.DragAndDropTaskCommand(
            self.taskList,
            dragItems,
            drop=[dropItem],
            part=part,
            column=column,
            isTree=isTree,
        )


class ToggleCategory(
    mixin_uicommandtk.NeedsSelectedCategorizableMixin, ViewerCommand
):
    """
    Commande d'interface utilisateur pour activer/désactiver une catégorie pour les éléments sélectionnés.

    Cette classe hérite de `mixin_uicommand.NeedsSelectedCategorizableMixin` et `ViewerCommand`.
    Elle permet d'activer ou de désactiver une catégorie spécifique pour les éléments sélectionnés
    dans la vue courante.

    La commande gère les catégories mutuellement exclusives, mais en raison de limitations de wxPython,
    elle utilise des cases à cocher (wx.ITEM_CHECK) même si la sélection de plusieurs catégories mutuellement
    exclusives n'est pas autorisée.

    La commande met à jour son texte d'affichage en fonction du libellé de la catégorie et vérifie son état d'activation
    pour les éléments sélectionnés avant l'exécution.

    Attributes :
        category (Category) : La catégorie à activer/désactiver.
    """

    def __init__(self, *args, **kwargs):
        self.category = kwargs.pop("category")
        subject = self.category.subject()
        # J'aimerais utiliser wx.ITEM_RADIO pour les catégories mutuellement exclusives, mais
        # un menu avec des éléments radio doit toujours avoir au moins des éléments
        # cochés, alors que nous n'autorisons aucune des catégories mutuellement exclusives à
        # être vérifié. Changer dynamiquement entre wx.ITEM_CHECK et
        # wx.ITEM_RADIO serait une solution de contournement en théorie, en utilisant wx.ITEM_CHECK
        # lorsqu'aucune des catégories mutuellement exclusives n'est cochée et
        # wx.ITEM_RADIO sinon, mais changer dynamiquement le type d'éléments du menu
        # n'est pas possible. Par conséquent, nous utilisons wx.ITEM_CHECK,
        # même pour les catégories exclusives mutuelles.
        # kind = wx.ITEM_CHECK
        super().__init__(
            menuText="&" + subject.replace("&", "&&"),
            helpText=_("Toggle %s") % subject,
            # kind=kind,
            kind="checkbutton",
            is_checked=False,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        if self.enabled(event):
            return command.ToggleCategoryCommand(category=self.category, items=self.viewer.curselection()).do()

    def onUpdateUI(self, event=None):
        self._is_checked = bool(self.enabled(event) and self.__all_selected_items_are_in_category())
        if self._variable is not None:
            self._variable.set(self._is_checked)
        super().onUpdateUI(event)

    def __all_selected_items_are_in_category(self):
        items = list(self.viewer.curselection())
        return bool(items) and all(self.category in item.categories() for item in items)

    def enabled(self, event=None):
        viewerHasSelection = super().enabled(event)
        if not viewerHasSelection or self.viewer.isShowingCategories():
            return False
        mutual_exclusive_ancestors = [
            ancestor
            for ancestor in self.category.ancestors()
            if ancestor.isMutualExclusive()
        ]
        for categorizable in self.viewer.curselection():
            for ancestor in mutual_exclusive_ancestors:
                if ancestor not in categorizable.categories():
                    return False  # Not all mutually exclusive ancestors are checked
        return True  # All mutually exclusive ancestors are checked


class Mail(mixin_uicommandtk.NeedsSelectionMixin, ViewerCommand):
    """
    Commande d'interface utilisateur pour envoyer un email à partir des éléments sélectionnés.

    Cette classe permet d'envoyer un email en utilisant les informations des éléments sélectionnés
    dans la vue courante.

    La commande gère la génération du sujet, du corps du message, de la liste des destinataires principaux
    (To) et en copie (Cc) en se basant sur les attributs et la description des éléments sélectionnés.

    Elle prend en charge également la gestion des cas d'erreur lors de l'envoi de l'email.

    Attributes :
        rx_attr (re.compile) : Expression régulière pour extraire les destinataires (To et Cc)
            à partir des attributs des éléments sélectionnés.
    """

    rx_attr = re.compile(r"(cc|to)=(.*)")

    def __init__(self, *args, **kwargs):
        menuText = (
            _("&Mail...\tShift-Ctrl-M")
            if operating_system.isMac()
            else _("&Mail...\tCtrl-M")
        )
        super().__init__(
            menuText=menuText,
            helpText=help.mailItem,
            bitmap="envelope_icon",
            *args,
            **kwargs,
        )

    def doCommand(
        self, event=None, mail=sendMail, showerror=messagebox.showerror
    ):  # pylint: disable=W0221
        items = self.viewer.curselection()
        subject = self.subject(items)
        body = self.body(items)
        to = self.to(items)
        cc = self.cc(items)
        self.mail(to, cc, subject, body, mail, showerror)

    # @staticmethod
    def subject(self, items):
        assert items
        if len(items) > 2:
            return _("Several things")
        elif len(items) == 2:
            subjects = [item.subject(recursive=True) for item in items]
            return " ".join([subjects[0], _("and"), subjects[1]])
        else:
            return items[0].subject(recursive=True)

    def body(self, items):
        if len(items) > 1:
            bodyLines = []
            for item in items:
                bodyLines.extend(self.itemToLines(item))
        else:
            bodyLines = items[0].description().splitlines()
        return "\r\n".join(bodyLines)

    def to(self, items):
        return self._mailAttr("to", items)

    def cc(self, items):
        return self._mailAttr("cc", items)

    # @staticmethod
    def _mailAttr(self, name, items):
        sets = []
        for item in items:
            sets.append(
                set(
                    [
                        value[len(name) + 1 :]
                        for value in item.customAttributes("mailto")
                        if value.startswith("%s=" % name)
                    ]
                )
            )
        return reduce(operator.or_, sets)

    # @staticmethod
    def itemToLines(self, item):
        lines = []
        subject = item.subject(recursive=True)
        lines.append(subject)
        if item.description():
            lines.extend(item.description().splitlines())
            lines.extend("\r\n")
        return lines

    # @staticmethod
    def mail(self, to, cc, subject, body, mail, showerror):
        try:
            return mail(to, subject, body, cc=cc)
        except Exception as reason:
            log.exception("Cannot open mail client")
            return showerror(_("%s mail error") % meta.name, _("Cannot send email:\n%s") % ExceptionAsUnicode(reason))


class AddNote(
    mixin_uicommandtk.NeedsSelectedNoteOwnersMixin,
    ViewerCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour ajouter une note à des éléments sélectionnés.

    Cette classe permet d'ajouter une note aux éléments sélectionnés dans la vue courante.
    Elle utilise la commande `AddNoteCommand` pour créer la note et ensuite ouvre une fenêtre d'édition
    pour la saisie du contenu de la note.

    La commande nécessite la sélection d'éléments qui possèdent des notes.

    Attributes :
        bitmap (str) : Le chemin vers l'icône de la commande (facultatif).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Add &note...\tCtrl+B"),
            helpText=help.addNote,
            bitmap="note_icon",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show=True):  # pylint: disable=W0221
        addNoteCommand = command.AddNoteCommand(
            self.viewer.presentation(), self.viewer.curselection()
        )
        addNoteCommand.do()
        editDialog = editor.NoteEditor(
            _tk_parent(self.mainWindow()),
            addNoteCommand.items,
            self.settings,
            self.viewer.presentation(),
            self.mainWindow().taskFile,
            bitmap=self.bitmap,
        )
        return _present_dialog(editDialog, show)  # à des fins de tests


class OpenAllNotes(
    mixin_uicommandtk.NeedsSelectedNoteOwnersMixinWithNotes,
    ViewerCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour ouvrir toutes les notes des éléments sélectionnés.

    Cette classe permet d'ouvrir toutes les notes associées aux éléments sélectionnés
    dans la vue courante.

    La commande nécessite la sélection d'éléments qui possèdent des notes.

    Attributes :
        bitmap (str) : Le chemin vers l'icône de la commande (facultatif).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Open all notes...\tShift+Ctrl+B"),
            helpText=help.openAllNotes,
            bitmap="edit",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        for item in self.viewer.curselection():
            for note in item.notes():
                editDialog = editor.NoteEditor(
                    _tk_parent(self.mainWindow()),
                    [note],
                    self.settings,
                    self.viewer.presentation(),
                    self.mainWindow().taskFile,
                    bitmap=self.bitmap,
                )
                editDialog.Show()


class EffortNew(
    mixin_uicommandtk.NeedsAtLeastOneTaskMixin,
    ViewerCommand,
    EffortListCommand,
    TaskListCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour créer un nouvel effort pour une tâche sélectionnée.

    Cette classe permet de créer un nouvel effort lié à une tâche sélectionnée dans la vue courante.
    Elle utilise la commande `NewEffortCommand` pour créer l'effort et ensuite ouvre une fenêtre d'édition
    pour la saisie des détails de l'effort.

    La commande nécessite la sélection d'au moins une tâche.

    Attributes:
        bitmap (str) : Le chemin vers l'icône de la commande (facultatif).
        effortList (EffortList) : La liste d'efforts utilisée pour gérer les efforts.
    """

    def __init__(self, *args, **kwargs):
        effortList = kwargs["effortList"]
        super().__init__(
            bitmap="new",
            menuText=getattr(
                effortList, "newItemMenuText", _("&New effort...\tCtrl+E")
            ),
            helpText=getattr(effortList, "newItemHelpText", help.effortNew),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show=True):
        if self.viewer is not None and self.viewer.isShowingTasks() and self.viewer.curselection():
            selected = self.viewer.curselection()
        elif self.viewer is not None and self.viewer.isShowingEffort():
            selected = self.viewer.defaultEffortTasks()
        else:
            selected = [self.firstTask(self.taskList)]
        selected = [item for item in selected if item is not None]
        if not selected:
            return None
        action = command.NewEffortCommand(self.effortList, selected)
        action.do()
        main = self.mainWindow()
        window = editor.EffortEditor(_tk_parent(main), action.items, self.settings, self.effortList, main.taskFile, bitmap=self.bitmap, items_are_new=True)
        return _present_dialog(window, show)

    @staticmethod
    def firstTask(tasks):
        """Select deterministically by subject, never compare Task objects."""
        return min(tasks, key=lambda item: item.subject(recursive=True), default=None)


class EffortStart(
    mixin_uicommandtk.NeedsSelectedTasksMixin, ViewerCommand, TaskListCommand
):
    """UICommand pour commencer à suivre l’effort pour la ou les tâches sélectionnées.

    Commande d'interface utilisateur pour démarrer le suivi des efforts pour les tâches sélectionnées.

    Cette classe permet de lancer le suivi des efforts pour les tâches sélectionnées dans la vue courante.
    Elle utilise la commande `StartEffortCommand` pour démarrer le suivi.

    La commande nécessite la sélection de tâches qui ne sont pas terminées et qui ne sont pas déjà en cours de suivi.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap="clock_icon",
            menuText=_("&Start tracking effort\tCtrl-T"),
            helpText=help.effortStart,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        start = command.StartEffortCommand(
            self.taskList, self.viewer.curselection()
        )
        start.do()

    def enabled(self, event=None):
        return super().enabled(event) and any(
            not task.completed() and not task.isBeingTracked()
            for task in self.viewer.curselection()
        )  # AttributeError: 'NoneType' object has no attribute 'completed'


class EffortStartForEffort(
    mixin_uicommandtk.NeedsSelectedEffortMixin, ViewerCommand, TaskListCommand
):
    """UICommand pour démarrer le suivi des tâches des efforts sélectionnés.

    Commande d'interface utilisateur pour démarrer le suivi des efforts pour les tâches associées aux efforts sélectionnés.

    Cette classe permet de lancer le suivi des efforts pour les tâches associées aux efforts sélectionnés
    dans la vue courante. Elle utilise la commande `StartEffortCommand` pour démarrer le suivi.

    La commande nécessite la sélection d'efforts.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap="clock_icon",
            menuText=_("&Start tracking effort"),
            helpText=_(
                "Start tracking effort for the task(s) of the selected effort(s)"
            ),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        start = command.StartEffortCommand(
            self.taskList, self.trackableTasks()
        )
        start.do()

    def enabled(self, event=None):
        return super().enabled(event) and self.trackableTasks()

    def trackableTasks(self):
        tasks = set([effort.task() for effort in self.viewer.curselection()])
        return [
            task
            for task in tasks
            if not task.completed() and not task.isBeingTracked()
        ]


class EffortStartForTask(TaskListCommand):
    """UICommand(Commande d'interface utilisateur) pour démarrer le suivi d’une tâche spécifique.


    Cette commande peut être utilisée pour créer un menu avec des éléments de menu séparés pour toutes les tâches.
    Voir guitk.menutk.StartEffortForTaskMenu.

    Cette classe permet de lancer le suivi des efforts pour une tâche spécifique. Elle peut être utilisée
    pour créer un menu contextuel avec des options de démarrage de suivi pour chaque tâche.

    Attributes :
        task (Task) : La tâche pour laquelle démarrer le suivi des efforts.
    """

    def __init__(self, *args, **kwargs):
        self.task = kwargs.pop("task")
        subject = self.task.subject() or _("(No subject)")
        super().__init__(
            bitmap=self.task.icon(recursive=True),
            menuText="&" + subject.replace("&", "&&"),
            helpText=_("Start tracking effort for %s") % subject,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        start = command.StartEffortCommand(self.taskList, [self.task])
        start.do()

    def enabled(self, event=None):
        return not self.task.isBeingTracked() and not self.task.completed()


class EffortStartButton(mixin_uicommandtk.PopupButtonMixin, TaskListCommand):
    # --- PopupButtonMixin a été converti car il utilisait des fonctionnalités
    # wxPython qui n'ont pas d'équivalent direct dans Tkinter ---
    # class EffortStartButton(TaskListCommand):
    """
    Bouton de la barre d'outils pour démarrer le suivi des efforts.

    Ce bouton affiche un menu contextuel avec des options de démarrage de suivi pour chaque tâche de la liste de tâches.

    La commande nécessite la présence d'au moins une tâche non terminée dans la liste de tâches.
    """

    def __init__(self, *args, **kwargs):
        kwargs["taskList"] = base.filter.DeletedFilter(kwargs["taskList"])
        super().__init__(
            bitmap="clock_menu_icon",
            menuText=_("&Start tracking effort"),
            helpText=_(
                "Select a task via the menu and start tracking effort for it"
            ),
            *args,
            **kwargs,
        )

    def createPopupMenu(self):
        from taskcoachlib.guitk import menutk

        return menutk.StartEffortForTaskMenu(_tk_parent(self.mainWindow()), self.taskList)

    def enabled(self, event=None):
        return any(not task.completed() for task in self.taskList)


class EffortStop(EffortListCommand, TaskListCommand, ViewerCommand):
    """
        Commande d'interface utilisateur pour arrêter ou reprendre le suivi des efforts.

         Cette classe permet d'arrêter le suivi des efforts en cours ou de reprendre le suivi
         du dernier arrêt. Elle utilise la commande `StopEffortCommand` pour arrêter le suivi
         et `StartEffortCommand` pour le reprendre.

         La commande peut être utilisée via un bouton de la barre d'outils avec un menu contextuel
         qui affiche des options en fonction de l'état actuel du suivi.

         Le comportement de la commande change en fonction de l'état du suivi des efforts:

         * Si un ou plusieurs efforts sont en cours de suivi, la commande les arrête.
         * Si aucun effort n'est en cours de suivi mais qu'il y a eu des arrêts précédents,
           la commande reprend le suivi de la dernière tâche arrêtée.

         Attributes :
             defaultMenuText (str) : Texte par défaut du menu ("Stop tracking or resume tracking effort\tShift+Ctrl+T")
             defaultHelpText (str) : Texte d'aide par défaut ("Stop or resume tracking effort")
             stopMenuText (str) : Texte du menu pour arrêter le suivi ("Stop tracking %s\tShift+Ctrl+T")
             stopHelpText (str) : Texte d'aide pour arrêter le suivi ("Stop tracking effort for the active task(s)")
             resumeMenuText (str) : Texte du menu pour reprendre le suivi ("Resume tracking %s\tShift+Ctrl+T")
             resumeHelpText (str) : Texte d'aide pour reprendre le suivi ("Resume tracking effort for the last tracked task")
             bitmap (str) : Chemin vers l'icône de la commande pour le suivi en cours (facultatif).
             bitmap2 (str) : Chemin vers l'icône de la commande pour le suivi arrêté (facultatif).

        Les méthodes clés de cette classe sont les suivantes :
    **Méthodes de gestion de l'état et de l'interface utilisateur :**

        __onEffortsChanged(efforts) : Cette méthode privée est appelée lorsqu'il y a une modification dans la liste des efforts. Elle déclenche la mise à jour de l'interface utilisateur pour refléter les changements d'état.
        updateUI() : Cette méthode met à jour l'interface utilisateur en fonction de l'état actuel du suivi :
            État du bouton de la barre d'outils : Active ou désactive le bouton en fonction de si des efforts peuvent être démarrés ou arrêtés.
            Icône du bouton : Change l'icône du bouton en fonction de si le suivi est en cours ou arrêté.
            Texte du menu : Met à jour le texte du menu pour indiquer l'action à effectuer (arrêter ou reprendre).
            État des éléments de menu : Met à jour l'état des éléments de menu pour refléter l'état du suivi.

    **Méthodes de récupération des informations sur l'état du suivi :**

        efforts () : Cette méthode retourne un ensemble des efforts actuellement suivis, en tenant compte de la sélection de l'utilisateur et de l'état des efforts dans la liste.
        anyStoppedEfforts () : Cette méthode indique s'il y a eu des efforts arrêtés précédemment.
        anyTrackedEfforts () : Cette méthode indique s'il y a des efforts actuellement en cours de suivi.
        mostRecentTrackedTask () : Cette méthode retourne la tâche pour laquelle le suivi a été arrêté le plus récemment.

    **Méthodes pour effectuer les actions de démarrage et d'arrêt :**

        doCommand (event=None) : Cette méthode est appelée lorsque l'utilisateur clique sur le bouton ou le menu. Elle détermine si le suivi doit être démarré ou arrêté en fonction de l'état actuel et exécute la commande correspondante (StartEffortCommand ou StopEffortCommand).

    **Méthodes utilitaires :**

        trimmedSubject (subject, maxLength=35, postFix="...") : Cette méthode tronque un sujet trop long pour l'affichage dans le menu.

    **Fonctionnement général :**

        Initialisation : Lors de la création de l'instance, la classe s'abonne aux événements de modification de la liste des efforts pour pouvoir mettre à jour l'interface utilisateur en temps réel.
        Mise à jour de l'interface utilisateur : L'interface utilisateur est mise à jour régulièrement pour refléter l'état actuel du suivi. Le texte du menu, l'icône du bouton et l'état des éléments de menu sont ajustés en conséquence.
        Exécution de la commande : Lorsque l'utilisateur clique sur le bouton ou le menu, la méthode doCommand est appelée. Elle détermine l'action à effectuer (démarrer ou arrêter le suivi) et exécute la commande correspondante.

    En résumé, cette classe offre une interface utilisateur flexible et réactive pour gérer le démarrage et l'arrêt du suivi des efforts dans une application de gestion de tâches. Elle s'adapte aux différents états du système et fournit à l'utilisateur des informations claires sur l'action en cours.

    Points clés:

        Flexibilité: La classe peut gérer différents scénarios (aucun effort en cours, plusieurs efforts en cours, reprise d'un effort arrêté).
        Réactivité: L'interface utilisateur est mise à jour en temps réel pour refléter les changements d'état.
        Clarté: Les textes des menus et les icônes sont clairs et concis.
        Extensibilité: La classe peut être facilement adaptée à d'autres types d'applications de gestion de tâches.
    """

    defaultMenuText = _(
        "Stop tracking or resume tracking effort\tShift+Ctrl+T"
    )
    defaultHelpText = help.effortStopOrResume
    stopMenuText = _("St&op tracking %s\tShift+Ctrl+T")
    stopHelpText = _("Stop tracking effort for the active task(s)")
    resumeMenuText = _("&Resume tracking %s\tShift+Ctrl+T")
    resumeHelpText = _("Resume tracking effort for the last tracked task")

    def __init__(self, *args, **kwargs):
        """Lors de la création de l'instance,
        la classe s'abonne aux événements de modification de la liste des efforts
        pour pouvoir mettre à jour l'interface utilisateur en temps réel."""
        super().__init__(
            bitmap="clock_resume_icon",
            bitmap2="clock_stop_icon",
            menuText=self.defaultMenuText,
            helpText=self.defaultHelpText,
            # kind=wx.ITEM_CHECK,
            *args,
            **kwargs,
        )
        self.__tracker = effort.EffortListTracker(self.effortList)
        for subtype in ["", ".added", ".removed"]:
            self.__tracker.subscribe(
                self.__onEffortsChanged, "effortlisttracker%s" % subtype
            )
        self.__currentBitmap = None  # Don't know yet what our bitmap is

    def __onEffortsChanged(self, efforts):
        # The base class refreshes attached controls on the Tk event loop.
        # Never touch widgets from an arbitrary model notification thread.
        self.__currentBitmap = None

    def efforts(self):
        tracked = set(self.__tracker.trackedEfforts())
        selected = set()
        if self.viewer is not None:
            for item in self.viewer.curselection():
                if isinstance(item, task.Task):
                    selected.update(item.efforts())
                elif isinstance(item, effort.Effort):
                    selected.add(item)
        return (selected & tracked) or tracked

    def doCommand(self, event=None):
        tracked = self.efforts()
        if tracked:
            return command.StopEffortCommand(self.effortList, tracked).do()
        item = self.mostRecentTrackedTask()
        if item is not None:
            return command.StartEffortCommand(self.taskList, [item]).do()

    def enabled(self, event=None):
        """S'il y a des efforts suivis, cette commande les arrêtera. S'il y a
        efforts non suivis, cette commande les reprendra. Sinon, cette commande
        est désactivée."""
        return self.anyTrackedEfforts() or self.anyStoppedEfforts()

    def onUpdateUI(self, event=None):
        super().onUpdateUI(event)
        self.updateUI()

    def updateUI(self):
        tracked = self.anyTrackedEfforts()
        bitmap = self.bitmap2 if tracked else self.bitmap
        self.updateToolState(tracked)
        self.updateToolBitmap(bitmap)
        self.__currentBitmap = bitmap
        self.updateMenuItems(not tracked and self.anyStoppedEfforts())

    def updateToolState(self, tracking):
        for widget in self._live_tool_widgets():
            if isinstance(widget, ttk.Widget):
                widget.state(["pressed" if tracking else "!pressed"])
            elif "relief" in widget.keys():
                widget.configure(relief="sunken" if tracking else "raised")
        # Note sur getToolWidget(self.id) : Cette conversion suppose
        # que votre objet self.toolbar possède une méthode
        # pour retrouver le widget correspondant à un identifiant.
        # Si ce n'est pas le cas, vous devrez peut-être stocker une référence au bouton
        # lors de sa création dans la barre d'outils.

    def updateToolBitmap(self, bitmapName):
        for widget in self._live_tool_widgets():
            if getattr(widget, "_taskcoach_effort_bitmap", None) == bitmapName:
                continue
            try:
                image = getIcon(bitmapName, self._bitmap_size(widget.master))
                if image is not None:
                    widget.configure(image=image)
                    widget.image = image
                    widget._taskcoach_effort_bitmap = bitmapName
            except (tk.TclError, TypeError, ValueError):
                log.debug("Unable to refresh effort icon", exc_info=True)

            # 'Realize()' n'est pas nécessaire en Tkinter,
            # la mise à jour est immédiate après .config()
        # Pourquoi c'est mieux pour vous :
        #
        #     Structure inchangée : self.tools reste une list(), ce qui évite de casser les boucles for tool in self.tools que vous avez peut-être ailleurs dans le code.
        #
        #     Transparence : L'ajout de l'attribut ui_command_id directement sur le widget bouton est une pratique courante en Tkinter pour lier des données métier à des objets graphiques sans créer de structures de données complexes.
        #
        #     Compatibilité : Les méthodes GetToolState et ToggleTool dans toolbarttk.ToolBar simulent le comportement de wxWidgets tout en travaillant sur votre liste de widgets Tkinter existante.

    def updateMenuItems(self, paused):
        self.updateMenuText(self.getMenuText(paused))
        self.updateToolHelp()

    def getMenuText(self, paused=None):  # pylint: disable=W0221
        if self.anyTrackedEfforts():
            trackedEfforts = list(self.efforts())
            subject = (
                _("multiple tasks")
                if len(trackedEfforts) > 1
                else trackedEfforts[0].task().subject()
            )
            return self.stopMenuText % self.trimmedSubject(subject)
        if paused is None:
            paused = self.anyStoppedEfforts()
        if paused:
            return self.resumeMenuText % self.trimmedSubject(
                self.mostRecentTrackedTask().subject()
            )
        else:
            return self.defaultMenuText

    def getHelpText(self, paused=None):  # pylint: disable=W0221
        if self.anyTrackedEfforts():
            return self.stopHelpText
        if paused is None:
            paused = self.anyStoppedEfforts()
        return self.resumeHelpText if paused else self.defaultHelpText

    def anyStoppedEfforts(self):
        return self.mostRecentTrackedTask() is not None

    def anyTrackedEfforts(self):
        """Cette méthode indique s'il y a des efforts actuellement en cours de suivi."""
        return bool(self.efforts())

    def mostRecentTrackedTask(self):
        stopped = [(item.getStop(), item) for item in self.effortList
                   if item.getStop() is not None and not item.task().completed()]
        latest = max(stopped, key=lambda pair: pair[0], default=None)
        return latest[1].task() if latest else None

    @staticmethod
    def trimmedSubject(subject, maxLength=35, postFix="..."):
        """Cette méthode tronque un sujet trop long pour l'affichage dans le menu."""
        trim = len(subject) > maxLength
        return (
            subject[: maxLength - len(postFix)] + postFix if trim else subject
        )


class CategoryNew(CategoriesCommand, settings_uicommandtk.SettingsCommand):
    """
    Commande d'interface utilisateur pour créer une nouvelle catégorie.

    Cette classe permet de créer une nouvelle catégorie via un menu contextuel
    ou un bouton de la barre d'outils.

    Attributes :
        bitmap (str) : Chemin vers l'icône de la commande (facultatif).
        menuText (str) : Texte du menu contextuel ("New category...\tCtrl-G").
        helpText (str) : Texte d'aide pour la commande.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            bitmap="new",
            menuText=_("New category...\tCtrl-G"),
            helpText=help.categoryNew,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show=True):  # pylint: disable=W0221
        newCategoryCommand = command.NewCategoryCommand(self.categories)
        newCategoryCommand.do()
        taskFile = self.mainWindow().taskFile
        newCategoryDialog = editor.CategoryEditor(
            _tk_parent(self.mainWindow()),
            newCategoryCommand.items,
            self.settings,
            taskFile.categories(),
            taskFile,
            bitmap=self.bitmap,
            items_are_new=True,
        )
        return _present_dialog(newCategoryDialog, show)


class CategoryDragAndDrop(OrderingDragAndDropCommand, CategoriesCommand):
    """
    Commande de gestion du glisser-déposer pour les catégories.

    Cette classe permet de réorganiser les catégories par glisser-déposer.
    Elle utilise la commande `DragAndDropCategoryCommand` pour effectuer
    l'opération de réorganisation.

    Elle hérite de deux classes :
     - `OrderingDragAndDropCommand` : Fournit les fonctionnalités de base
       pour le glisser-déposer avec réorganisation.
     - `CategoriesCommand` : Permet d'accéder aux informations et aux
       fonctionnalités liées aux catégories.

    Attributes :
        # Héritées de OrderingDragAndDropCommand
        # ... (attributs de OrderingDragAndDropCommand)
        # Héritées de CategoriesCommand
        # ... (attributs de CategoriesCommand)
    """

    def createCommand(self, dropItem, dragItems, part, column, isTree):
        """
        Crée une commande `DragAndDropCategoryCommand` pour effectuer
        l'opération de réorganisation de catégorie.

        Args :
            dropItem : L'élément de catégorie sur lequel on dépose.
            dragItems : Les éléments de catégorie à déplacer.
            part : La partie de la liste des catégories concernée (par ex.,
                   toutes les catégories, celles d'une tâche spécifique).
            column : La colonne de la liste des catégories concernée
                   (pas utilisé pour les catégories).
            isTree : Indique s'il s'agit d'un glisser-déposer d'arborescence
                   (pas applicable pour les catégories).

        Returns :
            Une instance de `DragAndDropCategoryCommand` configurée pour
            l'opération de réorganisation.
        """
        return command.DragAndDropCategoryCommand(
            self.categories,
            dragItems,
            drop=[dropItem],
            part=part,
            column=column,
            isTree=isTree,
        )


class CategoryCheckAll(ViewerCommand):
    """Check category filters using the viewer's exclusive-group rules."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, bitmap="checkall", menuText=_("Check &all categories"), helpText=_("Check all category checkboxes"), **kwargs)

    def enabled(self, event=None):
        return callable(getattr(self.viewer, "checkAllCategories", None)) and super().enabled(event)

    def doCommand(self, event=None):
        return self.viewer.checkAllCategories()


class CategoryUncheckAll(ViewerCommand):
    """Clear category filters through the viewer's domain API."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, bitmap="uncheckall", menuText=_("&Uncheck all categories"), helpText=_("Uncheck all category checkboxes"), **kwargs)

    def enabled(self, event=None):
        return callable(getattr(self.viewer, "uncheckAllCategories", None)) and super().enabled(event)

    def doCommand(self, event=None):
        return self.viewer.uncheckAllCategories()


class NoteNew(
    NotesCommand, settings_uicommandtk.SettingsCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour créer une nouvelle note.

    Cette classe permet de créer une nouvelle note via un menu contextuel
    ou un bouton de la barre d'outils.

    Le comportement de la commande dépend du contexte d'utilisation :

    * Si la visionneuse affiche des notes, la commande ouvre une fenêtre d'édition
      vide pour la création d'une nouvelle note.
    * Si la visionneuse n'affiche pas de notes, la commande crée d'abord la
      nouvelle note en interne puis ouvre une fenêtre d'édition pour la modifier.

    Attributes :
        menuText (str) : Texte du menu contextuel ("New note...\tCtrl-J").
        helpText (str) : Texte d'aide pour la commande.
        bitmap (str) : Chemin vers l'icône de la commande (facultatif).
    """

    menuText = _("New note...\tCtrl-J")
    helpText = help.noteNew

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap="new",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None, show=True):  # pylint: disable=W0221
        if self.viewer and self.viewer.isShowingNotes():
            noteDialog = self.viewer.newItemDialog(bitmap=self.bitmap)
        else:
            newNoteCommand = command.NewNoteCommand(
                self.notes, categories=self.categoriesForTheNewNote()
            )
            newNoteCommand.do()
            # noteDialog = dialog.editortk.NoteEditor(
            noteDialog = editor.NoteEditor(
                _tk_parent(self.mainWindow()),
                newNoteCommand.items,
                self.settings,
                self.notes,
                self.mainWindow().taskFile,
                bitmap=self.bitmap,
            )
        # noteDialog.Show(show)
        return _present_dialog(noteDialog, show)  # à des fins de tests

    def categoriesForTheNewNote(self):
        """
        Retourne les catégories à utiliser pour la nouvelle note.

        Cette méthode est appelée pour déterminer les catégories associées à
        la nouvelle note. Son comportement peut être personnalisé pour répondre
        à des besoins spécifiques (par exemple, filtrage des catégories).

        Returns :
            Une liste des catégories à associer à la nouvelle note.
        """
        return self.mainWindow().taskFile.categories().filteredCategories()


class NewNoteWithSelectedCategories(NoteNew, ViewerCommand):
    """
    Commande d'interface utilisateur pour créer une nouvelle note avec
    les catégories sélectionnées.

    Cette classe est une extension de la classe `NoteNew`.
    Elle crée une nouvelle note en utilisant les catégories actuellement
    sélectionnées dans la visionneuse.

    Attributes :
        menuText (str) : Texte du menu contextuel ("New note with selected categories...")
        helpText (str) : Texte d'aide pour la commande.
    """

    menuText = _("New &note with selected categories...")
    helpText = _("Insert a new note with the selected categories checked")

    def categoriesForTheNewNote(self):
        """
        Retourne les catégories sélectionnées dans la visionneuse.

        Cette méthode est une surcharge de la méthode héritée de `NoteNew`.
        Elle retourne les catégories sélectionnées dans la visionneuse
        plutôt que d'utiliser les catégories filtrées de la tâche.

        Returns :
            Une liste des catégories sélectionnées dans la visionneuse.
        """
        return self.viewer.curselection()

    def enabled(self, event=None):
        return bool(self.viewer is not None and self.viewer.isShowingCategories() and self.viewer.curselection() and super().enabled(event))


class NoteDragAndDrop(OrderingDragAndDropCommand, NotesCommand):
    """
    Commande de gestion du glisser-déposer pour les notes.

    Cette classe permet de réorganiser les notes par glisser-déposer.
    Elle utilise la commande `DragAndDropNoteCommand` pour effectuer
    l'opération de réorganisation.

    Elle hérite de deux classes :
     - `OrderingDragAndDropCommand` : Fournit les fonctionnalités de base
       pour le glisser-déposer avec réorganisation.
     - `NotesCommand` : Permet d'accéder aux informations et aux
       fonctionnalités liées aux notes.

    Attributes :
        # Héritées de OrderingDragAndDropCommand
        # ... (attributs de OrderingDragAndDropCommand)
        # Héritées de NotesCommand
        # ... (attributs de NotesCommand)
    """

    def createCommand(self, dropItem, dragItems, part, column, isTree):
        """
        Crée une commande `DragAndDropNoteCommand` pour effectuer
        l'opération de réorganisation de note.

        Args :
            dropItem : L'élément de note sur lequel on dépose.
            dragItems : Les éléments de note à déplacer.
            part : La partie de la liste des notes concernée (par ex.,
                   toutes les notes, celles d'une tâche spécifique).
            column : La colonne de la liste des notes concernée
                   (pas utilisé pour les notes).
            isTree : Indique s'il s'agit d'un glisser-déposer d'arborescence
                   (pas applicable pour les notes).
        """
        return command.DragAndDropNoteCommand(
            self.notes,
            dragItems,
            drop=[dropItem],
            part=part,
            column=column,
            isTree=isTree,
        )


class AttachmentNew(
    AttachmentsCommand, ViewerCommand, settings_uicommandtk.SettingsCommand
):
    """
    Commande d'interface utilisateur pour créer une nouvelle pièce jointe.

    Cette classe permet de créer une nouvelle pièce jointe via une fenêtre de
    dialogue. Le texte du menu et l'aide contextuelle sont récupérés
    automatiquement à partir de la classe `AttachmentsCommand`.

    Attributes :
        bitmap (str) : Chemin vers l'icône de la commande (facultatif).
        # Héritées de AttachmentsCommand et ViewerCommand
        # ... (attributs de AttachmentsCommand et ViewerCommand)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande en récupérant le texte du menu et l'aide
        contextuelle à partir de la classe `AttachmentsCommand`.

        Args :
            *args : Arguments supplémentaires passés au constructeur parent.
            **kwargs : Arguments supplémentaires passés au constructeur parent.
        """
        attachments = kwargs["attachments"]
        if "menuText" not in kwargs:
            kwargs["menuText"] = attachments.newItemMenuText
            kwargs["helpText"] = attachments.newItemHelpText
        super().__init__(bitmap="new", *args, **kwargs)

    def doCommand(self, event=None, show=True):  # pylint: disable=W0221
        """
        Ouvre une fenêtre de dialogue pour la création d'une nouvelle
        pièce jointe et l'affiche.

        Args :
            event : L'événement déclenchant la commande (peut être None).
            show : Indique si la fenêtre de dialogue doit être affichée
                  immédiatement (utilisé pour les tests).

        Returns :
            La fenêtre de dialogue pour la création d'une pièce jointe.
        """
        attachmentDialog = self.viewer.newItemDialog(bitmap=self.bitmap)
        # attachmentDialog.Show(show)
        if show:
            attachmentDialog.deiconify()
            attachmentDialog.lift()
        else:
            attachmentDialog.withdraw()
        return attachmentDialog  # à des fins de tests


class AddAttachment(
    mixin_uicommandtk.NeedsSelectedAttachmentOwnersMixin,
    ViewerCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour ajouter une pièce jointe
    sélectionnée depuis le système de fichiers.

    Cette classe permet de sélectionner un fichier sur le système
    de fichiers et de l'ajouter comme pièce jointe aux éléments sélectionnés
    dans la visionneuse.

    Attributes :
        menuText (str) : Texte du menu contextuel ("Add attachment...\tShift-Ctrl-A").
        helpText (str) : Texte d'aide pour la commande.
        bitmap (str) : Chemin vers l'icône de la commande ("paperclip_icon").
        # Héritées de NeedsSelectedAttachmentOwnersMixin, ViewerCommand et SettingsCommand
        # ... (attributs hérités)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialiser la commande en définissant le texte du menu, l'aide
        contextuelle, l'icône et d'autres paramètres.

        Args :
            *args : Arguments supplémentaires passés au constructeur parent.
            **kwargs : Arguments supplémentaires passés au constructeur parent.
        """
        super().__init__(
            menuText=_("&Add attachment...\tShift-Ctrl-A"),
            helpText=help.addAttachment,
            bitmap="paperclip_icon",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Ouvre un sélecteur de fichiers pour choisir une pièce jointe
        à ajouter et l'ajoute aux éléments sélectionnés dans la visionneuse.

        Args :
            event : L'événement déclenchant la commande.
        """
        log.debug(
            "uicommand.AddAttachment.doCommand : 📌 [DEBUG] Ajout d’un attachement."
        )
        # filename = widgetstk.dialogtk.AttachmentSelector()
        filename = dialogtk.AttachmentSelector(parent=_tk_parent(self.mainWindow()))
        if not filename:
            return
        attachmentBase = self.settings.get("file", "attachmentbase")
        if attachmentBase:
            filename = attachment.getRelativePath(filename, attachmentBase)
        addAttachmentCommand = command.AddAttachmentCommand(
            self.viewer.presentation(),
            self.viewer.curselection(),
            attachments=[attachment.FileAttachment(filename)],
        )
        addAttachmentCommand.do()


def openAttachments(attachments, settings, showerror):
    """
    Ouvre une liste de pièces jointes.

    Cette fonction ouvre une par une les pièces jointes fournies dans la liste.
    Elle utilise le chemin de base des pièces jointes stocké dans les paramètres
    pour construire le chemin complet du fichier à ouvrir. En cas d'erreur
    d'ouverture, un message d'erreur est affiché à l'utilisateur.

    Args :
        attachments (list) : Une liste d'objets `Attachment`.
        settings (dict) : Dictionnaire contenant les paramètres de l'application.
        showerror (func) : Fonction utilisée pour afficher les messages d'erreur.
    """
    attachmentBase = settings.get("file", "attachmentbase")
    for eachAttachment in attachments:
        try:
            log.debug(f"openAttachments essaie d'ouvrir {attachmentBase}.")
            eachAttachment.open(attachmentBase)
        except Exception as instance:  # pylint: disable=W0703
            showerror(
                _("Error opening attachment"),
                render.exception(Exception, instance),
            )


class AttachmentOpen(
    mixin_uicommandtk.NeedsSelectedAttachmentsMixin,
    ViewerCommand,
    AttachmentsCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour ouvrir les pièces jointes
    sélectionnées.

    Cette classe permet d'ouvrir les pièces jointes des éléments actuellement
    sélectionnés dans la visionneuse. Elle utilise la fonction `openAttachments`
    pour effectuer l'ouverture.

    Attributes :
        bitmap (str) : Chemin vers l'icône de la commande ("fileopen").
        menuText (str) : Texte du menu contextuel (défini par la classe `AttachmentsCommand`).
        helpText (str) : Texte d'aide pour la commande (défini par la classe `AttachmentsCommand`).
        # Héritées de NeedsSelectedAttachmentsMixin, ViewerCommand, AttachmentsCommand et SettingsCommand
        # ... (attributs hérités)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande en récupérant le texte du menu et l'aide
        contextuelle à partir de la classe `AttachmentsCommand`.

        Args :
            *args : Arguments supplémentaires passés au constructeur parent.
            **kwargs : Arguments supplémentaires passés au constructeur parent.
        """
        attachments = kwargs["attachments"]
        super().__init__(
            bitmap="fileopen",
            menuText=attachments.openItemMenuText,
            helpText=attachments.openItemHelpText,
            *args,
            **kwargs,
        )

    def doCommand(
        self, event=None, showerror=messagebox.showerror
    ):  # pylint: disable=W0221
        """
        Ouvre les pièces jointes des éléments sélectionnés dans la visionneuse.

        Args :
            event : L'événement déclenchant la commande.
            showerror (func) : Fonction utilisée pour afficher les messages d'erreur.
        """
        openAttachments(self.viewer.curselection(), self.settings, showerror)


class OpenAllAttachments(
    mixin_uicommandtk.NeedsSelectionWithAttachmentsMixin,
    ViewerCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour ouvrir toutes les pièces jointes
    des éléments sélectionnés.

    Cette classe permet d'ouvrir toutes les pièces jointes présentes dans
    les éléments sélectionnés de la visionneuse. Elle collecte toutes les
    pièces jointes des éléments sélectionnés puis les ouvre à l'aide de
    la fonction `openAttachments`.

    Attributes :
        menuText (str) : Texte du menu contextuel ("Open all attachments...\tShift-Ctrl-O").
        helpText (str) : Texte d'aide pour la commande (défini par `help.openAllAttachments`).
        bitmap (str) : Chemin vers l'icône de la commande ("paperclip_icon").
       # Héritées de NeedsSelectedAttachmentsMixin, ViewerCommand, AttachmentsCommand et SettingsCommand
       # ... (attributs hérités)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande en définissant le texte du menu, l'aide
        contextuelle, l'icône et d'autres paramètres.

        Args :
            *args : Arguments supplémentaires passés au constructeur parent.
            **kwargs : Arguments supplémentaires passés au constructeur parent.
        """
        super().__init__(
            menuText=_("&Open all attachments...\tShift+Ctrl+O"),
            helpText=help.openAllAttachments,
            bitmap="paperclip_icon",
            *args,
            **kwargs,
        )

    def doCommand(
        self, event=None, showerror=messagebox.showerror
    ):  # pylint: disable=W0221
        """
        Ouvre toutes les pièces jointes des éléments sélectionnés dans la visionneuse.

        Args :
            event : L'événement déclenchant la commande.
            showerror (func) : Fonction utilisée pour afficher les messages d'erreur.
        """
        allAttachments = []
        for item in self.viewer.curselection():
            allAttachments.extend(item.attachments())
        openAttachments(allAttachments, self.settings, showerror)


# --- Commands for Help menu ---


class DialogCommand(base_uicommandtk.UICommand):
    """
    Commande d'interface utilisateur pour afficher une boîte de dialogue
    personnalisée.

    Cette classe permet d'afficher une boîte de dialogue HTML avec un titre,
    un texte et des options de personnalisation. La commande est désactivée
    tant que la boîte de dialogue précédente n'est pas fermée.

    Attributes :
        _dialogTitle (str) : Titre de la boîte de dialogue.
        _dialogText (str) : Texte HTML affiché dans la boîte de dialogue.
        _direction (wx.HORIZONTAL ou wx.VERTICAL, optionnel) :
            Direction de l'alignement du contenu. Par défaut, None (horizontal).
        closed (bool) : Indique si la boîte de dialogue précédente est fermée
                       (True) ou ouverte (False).
        bitmap (str, optionnel) : Chemin vers l'icône de la commande.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande en stockant les paramètres de la boîte de dialogue.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent :
                - dialogTitle (str) : Titre de la boîte de dialogue.
                - dialogText (str) : Texte HTML affiché dans la boîte de dialogue.
                - direction (wx.HORIZONTAL ou wx.VERTICAL, optionnel) :
                    Direction de l'alignement du contenu (par défaut, None).
                - bitmap (str, optionnel) : Chemin vers l'icône de la commande.
        """
        self._dialogTitle = kwargs.pop("dialogTitle")
        self._dialogText = kwargs.pop("dialogText")
        self._direction = kwargs.pop("direction", None)
        self.closed = True
        self.dialog = None
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        if not self.closed and self._exists(self.dialog):
            self.dialog.lift()
            return self.dialog
        self.dialog = dialogtk.HTMLDialog(_tk_parent(self.mainWindow()), self._dialogTitle, self._dialogText)
        self.closed = False
        self.dialog.bind("<Destroy>", self._on_dialog_destroyed, add="+")
        return _present_dialog(self.dialog)

    def onClose(self, explicit_quit=False, event=None):
        if self._exists(self.dialog):
            self.dialog.destroy()
        self.closed = True
        self.dialog = None

    def enabled(self, event=None):
        """
        Indique si la commande est activée ou désactivée.

        La commande est activée uniquement si la boîte de dialogue précédente
        est fermée (attribut 'closed' est True).

        Args :
            event : L'événement déclenchant la vérification d'activation
                   (peut être None).

        Returns :
            bool : True si la commande est activée, False sinon.
        """
        return self.closed

    def _on_dialog_destroyed(self, event):
        if event.widget is self.dialog:
            self.closed = True
            self.dialog = None


# --- Commands for Help Menu ---


class Help(DialogCommand):
    """
    Commande d'interface utilisateur pour afficher l'aide de l'application.

    Cette classe hérite de `DialogCommand` pour afficher une boîte de dialogue HTML
    contenant le contenu de l'aide de l'application. Le texte du menu et
    l'aide contextuelle sont définis en fonction du système d'exploitation
    utilisé (Mac OS X ou autre).

    Attributes :
        # Héritées de DialogCommand
        # ... (attributs de DialogCommand)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialise la commande en définissant le texte du menu, l'aide
        contextuelle, les icônes et d'autres paramètres en fonction du système
        d'exploitation.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent.
        """
        if operating_system.isMac():
            # Utiliser le raccourci clavier par défaut pour Mac OS X :
            menuText = _("&Help contents\tCtrl+?")
        else:
            # Utilisez une lettre, car « Ctrl- ? » ne fonctionne pas sous Windows :
            menuText = _("&Help contents\tCtrl+H")
        super().__init__(
            menuText=menuText,
            helpText=help.help,
            bitmap="led_blue_questionmark_icon",
            dialogTitle=_("Help"),
            dialogText=help.helpHTML,
            # id=wx.ID_HELP,
            *args,
            **kwargs,
        )


class Tips(settings_uicommandtk.SettingsCommand):
    """
    Commande d'interface utilisateur pour afficher des conseils d'utilisation.

    Cette classe permet d'afficher des conseils d'utilisation de l'application
    dans une fenêtre distincte.

    Attributes :
        menuText (str) : Texte du menu contextuel ("Tips").
        helpText (str) : Texte d'aide pour la commande ("Tips about the program").
        bitmap (str) : Chemin vers l'icône de la commande ("lamp_icon").
        # Héritées de SettingsCommand
        # ... (attributs de SettingsCommand)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialiset la commande en définissant le texte du menu, l'aide
        contextuelle et l'icône.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent.
        """
        super().__init__(
            menuText=_("&Tips"),
            helpText=_("Tips about the program"),
            bitmap="lamp_icon",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Affiche une fenêtre de conseils d'utilisation.

        Args :
            event : L'événement déclenchant la commande.
        """
        help.showTips(self.mainWindow(), self.settings)


class Anonymize(IOCommand):
    """
    Commande d'interface utilisateur pour anonymiser un fichier de tâche.

    Cette classe permet d'anonymiser un fichier de tâche afin de le joindre à
    un rapport de bogue. L'anonymisation supprime les informations sensibles
    contenues dans le fichier.

    Attributes :
        menuText (str) : Texte du menu contextuel ("Anonymize").
        helpText (str) : Texte d'aide pour la commande
                        ("Anonymize a task file to attach it to a bug report").
        # Héritées de IOCommand
        # ... (attributs de IOCommand)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialiser la commande en définissant le texte du menu et l'aide
        contextuelle.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent.
        """
        super().__init__(
            menuText=_("Anonymize"),
            helpText=_("Anonymize a task file to attach it to a bug report"),
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Anonymise le fichier de tâche en cours et affiche un message de
        confirmation.

        Args :
            event : L'événement déclenchant la commande.
        """
        anonymized_filename = anonymize(self.iocontroller.filename())
        # TODO : A VERIFIER
        messagebox.askokcancel(
            _("Finished"),
            _("Your task file has been anonymized and saved to:")
            + "\n"
            + anonymized_filename,
        )

    def enabled(self, event=None):
        """
        Indique si la commande est activée ou désactivée.

        La commande est activée uniquement si un fichier de tâche est ouvert
        (vérifié par la méthode `filename` de l'IOController).

        Args :
            event : L'événement déclenchant la vérification d'activation
                   (peut être None).

        Returns :
            bool : True si la commande est activée, False sinon.
        """
        return bool(self.iocontroller.filename())


class HelpAbout(base_uicommandtk.UICommand):
    """
    Commande pour afficher la boîte de dialogue "À propos".
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&About..."),
            # helpText=help.about,
            helpText=help.aboutHTML,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        # Utilisation de messagebox de Tkinter
        version = meta.version.prettyVersion()
        message = (
            f"Task Coach {version}\n\n"
            "Your friendly task manager\n"
            "Copyright (C) 2004-2016 Task Coach developers\n"
            "<developers@taskcoach.org>\n"
            "License: GNU General Public License (GPL) v3 or later."
        )
        messagebox.showinfo(title=_("About Task Coach"), message=message)


class HelpLicense(DialogCommand):
    """
    Commande d'interface utilisateur pour afficher la boîte de dialogue de licence.

    Cette classe hérite de `DialogCommand` pour afficher une boîte de dialogue HTML
    contenant la licence de l'application.

    Attributes :
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&License"),
            helpText=_("%s license") % meta.name,
            dialogTitle=_("%s license") % meta.name,
            dialogText=meta.licenseHTML,
            # direction=wx.Layout_LeftToRight,  # TODO
            bitmap="document_icon",
            *args,
            **kwargs,
        )


class CheckForUpdate(settings_uicommandtk.SettingsCommand):
    """
    Commande d'interface utilisateur pour rechercher une mise à jour.

    Cette classe permet de vérifier la disponibilité d'une nouvelle version
    de l'application. Elle utilise le vérificateur de version de la librairie
    `meta` et démarre la vérification en mode verbeux (affichage des messages).

    Attributes :
        menuText (str) : Texte du menu contextuel ("Check for update").
        helpText (str) : Texte d'aide pour la commande
                        ("Check for the availability of a new version of %s") % meta.name.
        bitmap (str) : Chemin vers l'icône de la commande ("box_icon").
        # Héritées de SettingsCommand
        # ... (attributs de SettingsCommand)
    """

    def __init__(self, *args, **kwargs):
        """
        Initialiser la commande en définissant le texte du menu, l'aide
        contextuelle et l'icône.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent.
        """
        super().__init__(
            menuText=_("Check for update"),
            helpText=_("Check for the availability of a new version of %s")
            % meta.name,
            bitmap="box_icon",
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        """
        Démarre la vérification de la mise à jour.

        Args :
            event : L'événement déclenchant la commande.
        """
        root = _tk_parent(self.mainWindow())._root()
        return root._taskcoach_application.check_version(verbose=True)


class URLCommand(base_uicommandtk.UICommand):
    """
    Commande d'interface utilisateur pour ouvrir une URL.

    Cette classe de base permet d'ouvrir une URL externe dans le navigateur
    web par défaut de l'utilisateur.

    Attributes :
        url (str) : URL à ouvrir.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialiser la commande en stockant l'URL et en appelant le
        constructeur parent.

        Args :
            *args : Arguments supplémentaires transmis au constructeur parent.
            **kwargs : Arguments supplémentaires transmis au constructeur parent :
                - url (str) : URL à ouvrir.
                - urlpo (str, optionnel) : Attribut non utilisé (probablement une erreur de frappe).
        """
        self.url = kwargs.pop("url")
        # self.url = kwargs.pop("urlpo")
        super().__init__(*args, **kwargs)

    def doCommand(self, event=None):
        try:
            return openfile.openFile(self.url)
        except Exception as reason:
            log.exception("Cannot open URL")
            messagebox.showerror(_("%s URL error") % meta.name, _("Cannot open URL:\n%s") % reason, parent=_tk_parent(self.mainWindow()))


class FAQ(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de FAQ.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page de questions
    fréquentes de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de FAQ, définie dans `meta.faq_url`.

    **Méthodes :**
    - `__init__(self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        """Initialiser la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés."""
        super().__init__(
            menuText=_("&Frequently asked questions"),
            helpText=_("Browse the frequently asked questions and answers"),
            bitmap="led_blue_questionmark_icon",
            url=meta.faq_url,
            *args,
            **kwargs,
        )


class ReportBug(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de rapport de bug.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page de rapport
    de bug de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de rapport de bug, définie dans `meta.known_bugs_url`.

    **Méthodes :**
    - `__init__(self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        """Initialiser la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés."""
        super().__init__(
            menuText=_("Report a &bug..."),
            helpText=_("Report a bug or browse known bugs"),
            bitmap="bug_icon",
            url=meta.known_bugs_url,
            *args,
            **kwargs,
        )


class RequestFeature(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de demande de fonctionnalité.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page de demande
    de fonctionnalité de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de demande de fonctionnalité, définie dans `meta.feature_request_url`.

    **Méthodes :**
    - `__init__(self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        """Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés."""
        super().__init__(
            menuText=_("Request a &feature..."),
            helpText=_("Request a new feature or vote for existing requests"),
            bitmap="cogwheel_icon",
            url=meta.feature_request_url,
            *args,
            **kwargs,
        )


class RequestSupport(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de demande de support.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page permettant
    de demander de l'aide aux développeurs de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de demande de support, définie dans `meta.support_request_url`.

    **Méthodes :**
    - `__init__ (self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Request &support..."),
            helpText=_("Request user support from the developers"),
            bitmap="life_ring_icon",
            url=meta.support_request_url,
            *args,
            **kwargs,
        )


class HelpSupportRequest(base_uicommandtk.UICommand):
    """
    Commande pour ouvrir le navigateur sur la page de demande d'aide.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Support &request..."),
            helpText=help.supportRequest,  # n'existe pas ! voir ligne 4959 de guitk.uicommand.uicommand
            *args,
            **kwargs,
        )
        self.url = meta.support_request_url

    def doCommand(self, event=None):
        # Utiliser `webbrowser` ou `operating_system.openUrl` pour ouvrir l'URL
        try:
            operating_system.openUrl(self.url)
        except Exception as e:
            messagebox.showerror(
                _("Error"), _("Failed to open URL: %(url)s\n%(error)s") % {"url": self.url, "error": e}
            )


class HelpTranslate(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de contribution à la traduction.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page permettant
    de contribuer à la traduction de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de contribution à la traduction, définie dans `meta.translations_url`.

    **Méthodes :**
    - `__init__ (self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("Help improve &translations..."),
            helpText=_("Help improve the translations of %s") % meta.name,
            bitmap="person_talking_icon",
            url=meta.translations_url,
            *args,
            **kwargs,
        )


class Donate(URLCommand):
    """
    Commande d'interface utilisateur pour ouvrir la page de don.

    Cette classe hérite de `URLCommand` et est spécialisée pour ouvrir la page permettant
    de faire un don pour soutenir le développement de l'application.

    **Attributs :**
    - `url` (str) : L'URL de la page de don, définie dans `meta.donate_url`.

    **Méthodes :**
    - `__init__ (self, *args, **kwargs)` : Initialise la commande avec le texte du menu,
        l'aide contextuelle et l'icône appropriés.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Donate..."),
            helpText=_("Donate to support the development of %s") % meta.name,
            bitmap="heart_icon",
            url=meta.donate_url,
            *args,
            **kwargs,
        )


class MainWindowRestore(base_uicommandtk.UICommand):
    """
    Commande d'interface utilisateur pour restaurer la fenêtre principale.

    Cette classe permet de créer une commande qui, lorsqu'exécutée, restaure la fenêtre
    principale de l'application à son état précédent (taille et position).

    **Méthodes :**
    - `doCommand (self, event)` : Restaure la fenêtre principale.
    - `mainWindow (self)` (méthode interne) : Renvoie la référence à la fenêtre principale.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Restore"),
            helpText=_("Restore the window to its previous state"),
            bitmap="restore",
            *args,
            **kwargs,
        )

    def doCommand(self, event):
        """Restaure la fenêtre principale."""
        self.mainWindow().restore(event)


class ResetWindowLayout(base_uicommandtk.UICommand):
    """Restaure la disposition initiale des panneaux."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, menuText=_("Reset &window layout"), helpText=_("Reset all panes to their default positions"), bitmap="reset", **kwargs)

    def enabled(self, event=None):
        return callable(getattr(self.mainWindow(), "resetWindowLayout", None))

    def doCommand(self, event=None):
        if self.enabled(event):
            return self.mainWindow().resetWindowLayout()


class Search(ViewerCommand, settings_uicommandtk.SettingsCommand):
    # Search can only be attached to a real viewer, not to a viewercontainer
    """
    Commande d'interface utilisateur pour la recherche dans la vue.

    Cette classe permet d'ajouter un contrôle de recherche à la barre d'outils de la vue,
    et de gérer les événements liés à la recherche, tels que la saisie de texte, la modification
    des options de recherche et la navigation dans les résultats.

    **Attributs :**
    - `searchControl` : Le contrôle de recherche ajouté à la barre d'outils.
    - `__bound` : Indique si le contrôle de recherche est lié à la vue.

    **Méthodes :**
    - `onFind (searchString, matchCase, includeSubItems, searchDescription, regularExpression)` :
        Met à jour le filtre de recherche de la vue avec les paramètres spécifiés.
    - `appendToToolBar (toolbar)` : Ajoute le contrôle de recherche à la barre d'outils,
        lie les événements clavier appropriés et initialise le contrôle avec les paramètres
        de recherche courants.
    - `bindKeyDownInViewer (self)` : Lie l'événement `wx.EVT_KEY_DOWN` à la méthode `onViewerKeyDown`
        pour détecter la combinaison de touches Ctrl+F.
    - `bindKeyDownInSearchCtrl (self)` : Lie l'événement `wx.EVT_KEY_DOWN` au contrôle de recherche
        pour détecter les touches Escape et Ctrl+Flèche Bas.
    - `unbind (self, window, id_)` : Détache les liaisons d'événements du contrôle de recherche.
    - `onViewerKeyDown (self, event)` : Gère l'événement `wx.EVT_KEY_DOWN` sur la vue pour
        détecter la combinaison de touches Ctrl+F et déplacer le focus vers le contrôle de recherche.
    - `onSearchCtrlKeyDown (self, event)` : Gère l'événement `wx.EVT_KEY_DOWN` sur le contrôle de recherche
        pour détecter les touches Escape et Ctrl+Flèche Bas et effectuer les actions appropriées.
    - `doCommand (self, event)` : Cette méthode n'est pas utilisée dans cette classe.
    """

    # La conversion de la classe Search pour Tkinter nécessite de
    # remplacer les mécanismes de liaison d'événements (Bind) par bind
    # et de s'adapter à la manière dont Tkinter gère le focus et les touches modificatrices.
    def __init__(self, *args, **kwargs):
        self.searchControl = None
        self.__bound = False
        super().__init__(*args, helpText=_("Search"), **kwargs)
        # On s'assure que le viewer supporte la recherche
        assert self.viewer.isSearchable()

    def onFind(
        self,
        searchString,
        matchCase,
        includeSubItems,
        searchDescription,
        regularExpression,
    ):
        """Met à jour le filtre de recherche de la vue avec les paramètres spécifiés."""
        if self.__bound:
            self.viewer.setSearchFilter(
                searchString,
                matchCase,
                includeSubItems,
                searchDescription,
                regularExpression,
            )

    def appendToToolBar(self, toolbar):
        """Ajoute le contrôle de recherche à la barre d'outils,
        lie les événements clavier appropriés et initialise le contrôle avec les paramètres
        de recherche courants."""
        log.debug("Search.appendToToolBar : ajoute le contrôle de recherche à la barre d'outils %s.", toolbar)
        self.__bound = True
        (
            searchString,
            matchCase,
            includeSubItems,
            searchDescription,
            regularExpression,
        ) = self.viewer.getSearchFilter()
        # pylint: disable=W0201
        # Création et Initialisation du widget de recherche (doit être converti en widget Tkinter)
        # Note : widgets.SearchCtrl doit être une classe ttk.Frame personnalisée
        self.searchControl = widgetstk.searchctrltk.SearchCtrl(
            toolbar,
            # style=wx.TE_PROCESS_ENTER,
            callback=self.onFind,
            matchCase=matchCase,
            includeSubItems=includeSubItems,
            searchDescription=searchDescription,
            regularExpression=regularExpression,
            value=searchString,
        )
        # toolbar.AddControl(self.searchControl)  # code wx à remplacer !
        # toolbar.add(self.searchControl)  # Use add method for Tkinter
        # toolbar.insert(self.searchControl)  # A remplacer !?
        # Intégration dans la barre d'outils (utilisation de pack comme dans toolbarttk.py)
        self.searchControl.pack(
            side=tk.LEFT, padx=2, pady=2
        )  # Use pack method
        self.bindKeyDownInViewer()
        self.bindKeyDownInSearchCtrl()
        self.searchControl.bind("<Destroy>", self._search_destroyed, add="+")
        return self._ensure_toolwidget(toolbar, self.searchControl)

    def bindKeyDownInViewer(self, retries=10):
        if not self.__bound:
            return
        widget = self.viewer.getWidget()
        if not self._exists(widget):
            if retries > 0 and self._exists(self.searchControl):
                self._search_retry = self.searchControl.after(100, lambda: self.bindKeyDownInViewer(retries - 1))
            return
        self._search_retry = None
        self._bind_search(widget, "<Control-f>", self.onViewerKeyDown)
        self._bind_search(widget, "<Control-F>", self.onViewerKeyDown)

    def bindKeyDownInSearchCtrl(self):
        if self._exists(self.searchControl):
            entry = self.searchControl.getTextCtrl()
            if self._exists(entry):
                self._bind_search(entry, "<Escape>", self.onSearchCtrlKeyDown)
                self._bind_search(entry, "<Alt-Down>", self.onSearchCtrlKeyDown)

    def unbind(self, window=None, id_=None):
        self.__bound = False
        retry = getattr(self, "_search_retry", None)
        if retry and self._exists(self.searchControl):
            self.searchControl.after_cancel(retry)
        self._search_retry = None
        for widget, sequence, binding in getattr(self, "_search_bindings", []):
            if self._exists(widget):
                try:
                    widget.unbind(sequence, binding)
                except tk.TclError:
                    pass
        self._search_bindings = []
        super().unbind(window, id_)

    def onViewerKeyDown(self, event=None):
        """Gère l'événement `wx.EVT_KEY_DOWN` sur la vue pour
        détecter la combinaison de touches Ctrl+F et déplacer le focus vers le contrôle de recherche.

        Sur Ctrl-F, déplace le focus vers le contrôle de recherche."""
        # if event.KeyCode == ord("F") and event.CmdDown() and not event.AltDown():
        #     self.searchControl.SetFocus()
        # else:
        #     event.Skip()
        if self.searchControl:
            self.searchControl.setFocus()
        return "break"  # Empêche la propagation de l'événement dans Tkinter

    def onSearchCtrlKeyDown(self, event=None):
        """Gère l'événement `wx.EVT_KEY_DOWN` sur le contrôle de recherche
        pour détecter les touches Escape et Ctrl+Flèche Bas et effectuer les actions appropriées.

        Gère Escape (focus au viewer) et Alt-Down (menu)."""
        if (
            event.keysym == "Escape"
        ):  # TODO : ne serait-se pas plutôt "<Escape>" ?
            self.viewer.getWidget().focus_set()
            return "break"
        elif event.keysym == "Down" and (
            event.state & 0x0008
        ):  # 0x0008 est souvent Alt
            if hasattr(self.searchControl, "showMenu"):
                self.searchControl.showMenu()
            return "break"

    def doCommand(self, event=None):
        return self.onViewerKeyDown(event)

    def _bind_search(self, widget, sequence, callback):
        if not hasattr(self, "_search_bindings"):
            self._search_bindings = []
        if not any(w is widget and seq == sequence for w, seq, _ in self._search_bindings):
            binding = widget.bind(sequence, callback, add="+")
            self._search_bindings.append((widget, sequence, binding))

    def _search_destroyed(self, event):
        if event.widget is self.searchControl:
            self.unbind()

    # Points clés de la conversion Tkinter :
    #
    #     Gestion des événements (bind) :
    #
    #         wx.EVT_KEY_DOWN est remplacé par des séquences spécifiques comme <Control-f> ou <Escape>.
    #
    #         Le retour "break" à la fin des gestionnaires d'événements est l'équivalent Tkinter pour empêcher l'événement de se propager aux autres liaisons (similaire à ne pas appeler event.Skip() en wx).
    #
    #     Focus :
    #
    #         SetFocus() devient focus_set() (ou une méthode setFocus personnalisée dans votre SearchCtrl).
    #
    #     Touches Modificatrices :
    #
    #         Au lieu de event.CmdDown(), on utilise les séquences de bind de Tkinter (ex: <Control-f>) qui sont plus explicites. Pour Alt, on vérifie event.state ou on utilise le bind <Alt-Down>.
    #
    #     Structure du Widget :
    #
    #         La méthode appendToToolBar utilise pack(side=tk.LEFT) pour rester cohérente avec la gestion des outils dans votre toolbarttk.py.
    #
    #     Recherche de la fenêtre :
    #
    #         Tkinter n'a pas besoin de GetMainWindow(). On lie directement l'événement au widget de la vue (self.viewer.getWidget()).


class ToolbarChoiceCommandMixin(object):
    """
    Mixin pour ajouter un contrôle de choix à une barre d'outils.

    Ce mixin fournit des fonctionnalités pour ajouter un contrôle de choix
    (combobox / option menu) dans la barre d'outils
    et gérer les événements liés aux sélections.

    Les classes qui utilisent ce mixin doivent fournir soit :
     - choiceLabels : liste des labels à afficher (optionnel)
     - choiceData   : liste des valeurs « métiers » correspondantes aux labels (optionnel)
     - default_choice : label par défaut (optionnel)
    Ou bien surcharger getChoices()/getChoiceData()/getDefaultChoice().
    et doivent implémenter onChoiceChanged(value) ou doChoice(value) si besoin.

    **Attribut :**
    - `currentChoice` : L'indice de l'option actuellement sélectionnée.
    - `choiceCtrl` : Le contrôle de choix ajouté à la barre d'outils.

    **Méthodes :**
    - `appendToToolBar (toolbar)` : Ajoute le contrôle de choix à la barre d'outils spécifiée.
    - `unbind (window, id_)` : Détache les liaisons d'événements du contrôle de choix.
    - `onChoice (event)` : Gère l'événement de sélection d'une option dans le contrôle de choix.
    - `doChoice (choice)` : Méthode abstraite à implémenter dans les classes dérivées pour gérer
        l'action à effectuer en fonction de l'option sélectionnée.
    - `doCommand (event)` : Cette méthode n'est pas utilisée.
    - `setChoice (choice)` : Définit l'option sélectionnée programmatiquement.
    - `enable (enable=True)` : Active ou désactive le contrôle de choix.
    """

    def __init__(self, *args, **kwargs):
        self._var = None
        self._widget = None
        self._choices = None
        self.currentChoice = None
        self.choiceCtrl = None
        super().__init__(*args, **kwargs)

    def appendToToolBar(self, toolbar):
        choices = self.getChoices()
        data = self.getChoiceData()
        if data is not None and len(data) != len(choices):
            raise ValueError("Choice labels and values must have the same length")
        self._var = tk.StringVar(master=toolbar)
        combo = ttk.Combobox(toolbar, textvariable=self._var, values=choices,
                             state="readonly" if choices else "disabled",
                             width=max(8, max(map(len, map(str, choices)), default=8)))
        self._choices = choices
        self.choiceCtrl = self._widget = combo
        self.currentChoice = None
        combo.bind("<<ComboboxSelected>>", self._on_combobox_selected, add="+")
        combo.bind("<Return>", self._on_combobox_selected, add="+")
        combo.bind("<Destroy>", self._choice_destroyed, add="+")
        combo.pack(side=tk.LEFT, padx=2, pady=2)
        self.setChoice(self.getDefaultChoice())
        return self._ensure_toolwidget(toolbar, combo)

    def unbind(self, window=None, id_=None):
        self._unsubscribe_choice()
        widget = self.choiceCtrl
        if self._exists(widget):
            widget.destroy()
        self.choiceCtrl = self._widget = None
        super().unbind(window, id_)

    def onChoice(self, event=None):
        return self._on_combobox_selected(event)

    def _on_combobox_selected(self, event=None):
        if not self._safe_enabled(event) or not self._exists(self._widget):
            return None
        index = self._widget.current()
        if index < 0 or index == self.currentChoice:
            return None
        data = self.getChoiceData()
        value = data[index] if data is not None else self._choices[index]
        result = self.doChoice(value)
        self.currentChoice = self._widget.current() if self._exists(self._widget) else None
        return result

    def doChoice(self, choice):
        """Méthode abstraite par défaut à implémenter dans les classes dérivées
        pour gérer l'action à effectuer en fonction de l'option sélectionnée.
        """
        raise NotImplementedError  # pragma: no cover

    def doCommand(self, event=None):
        """Cette méthode n'est pas utilisée."""
        pass  # Non utilisée

    def getChoices(self):
        """
        Retourne la liste de labels à afficher.

        Returns:
            La liste de labels à afficher
        """
        # # retourne la liste de labels à afficher
        # if hasattr(self, "choiceLabels"):
        #     return list(self.choiceLabels)
        # # fallback : chercher attribut 'choices' sinon liste vide
        # return getattr(self, "choices", []) or []
        return list(getattr(self, "choiceLabels", []) or [])

    def getChoiceData(self):
        """
        Retourne les données métiers si définies (mappage parallèle à getChoices).

        Returns:
            Les données métiers si définies (mappage parallèle à getChoices)
        """
        # retourne les données métiers si définies (mappage parallèle à getChoices)
        return getattr(self, "choiceData", None)

    def getDefaultChoice(self):
        """
        Retourne la valeur par défaut.

        Returns:
            valeur par défaut : default_choice ou premier label
        """
        # valeur par défaut : default_choice ou premier label
        if hasattr(self, "default_choice"):
            return self.default_choice
        choices = self.getChoices()
        return choices[0] if choices else ""

    def setChoice(self, choice):
        if not self._exists(self._widget) or not self._choices:
            return
        data = self.getChoiceData()
        if data is not None:
            for index, value in enumerate(data):
                if type(value) is type(choice) and value == choice:
                    self._widget.current(index)
                    self.currentChoice = index
                    return
        if choice in self._choices:
            index = self._choices.index(choice)
            self._widget.current(index)
            self.currentChoice = index

    def enable(self, enabled=True):
        """Active ou désactive le contrôle de choix."""
        # if self.choiceCtrl is not None:
        #     # self.choiceCtrl.Enable(enabled)
        #     state = "readonly" if enabled else "disabled"  # ou tk.DISABLED
        #     self.choiceCtrl.config(state=state)
        # if self._widget is None:
        if not getattr(self, "_widget", None):
            return
        state = "readonly" if enabled else "disabled"
        try:
            self._widget.config(state=state)
        except Exception:
            try:
                # # OptionMenu n'utilise pas state de la même façon
                # # OptionMenu ne supporte pas toujours state
                # if enabled:
                #     self._widget.config(state="normal")
                # else:
                #     self._widget.config(state="disabled")
                self._widget.config(state="normal" if enabled else "disabled")
            except Exception:
                pass

    def _choice_destroyed(self, event):
        if event.widget is self.choiceCtrl:
            self._unsubscribe_choice()
            self.choiceCtrl = None
            self._var = None
            self.currentChoice = None

    def _subscribe_choice(self, topic):
        self._unsubscribe_choice()
        pub.subscribe(self.on_setting_changed, topic)
        self._choice_topic = topic

    def _unsubscribe_choice(self):
        topic = getattr(self, "_choice_topic", None)
        if topic is not None:
            pub.unsubscribe(self.on_setting_changed, topic)
            self._choice_topic = None
                # Points clés de la conversion pour Tkinter :

    #
    #     Widget Utilisé : Le wx.Choice est remplacé par ttk.Combobox.
    #     L'option state="readonly" est cruciale pour que l'utilisateur ne puisse choisir
    #     que parmi les options proposées, sans pouvoir taper du texte.
    #
    #     L'Événement : L'événement wx.EVT_CHOICE devient l'événement virtuel Tkinter <<ComboboxSelected>>.
    #
    #     Gestion de l'Index :
    #
    #         En wx, on utilise Selection.
    #
    #         En Tkinter, on utilise la méthode .current() : appelée sans argument,
    #         elle retourne l'index ; avec un argument entier, elle définit la sélection.
    #
    #     L'État (Enable/Disable) :
    #
    #         Pour désactiver un ttk.Combobox, on passe l'état à tk.DISABLED.
    #
    #         Pour le réactiver, on le repasse à "readonly" (et non simplement tk.NORMAL)
    #         pour conserver la protection contre l'écriture manuelle.
    #
    #     Intégration ToolBar : La méthode appendToToolBar utilise pack(side=tk.LEFT) pour s'aligner avec les boutons et les séparateurs définis dans votre fichier toolbarttk.py.


class EffortViewerAggregationChoice(
    ToolbarChoiceCommandMixin,
    settings_uicommandtk.SettingsCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour choisir le mode d'agrégation des efforts.

    Cette classe permet de choisir le mode d'agrégation des efforts affichés dans la vue.
    Elle utilise un contrôle de choix pour sélectionner le mode d'agrégation souhaité.

    **Attributs :**
    - `choiceLabels` : Liste des labels pour les différentes options d'agrégation.
    - `choiceData` : Liste des valeurs correspondantes aux options d'agrégation.

    **Méthodes :**
    - `appendToToolBar (self, *args, **kwargs)` : Ajoute le contrôle de choix à la barre d'outils
        et initialise la sélection en fonction des paramètres enregistrés.
    - `doChoice (self, choice)` : Enregistre le choix d'agrégation dans les paramètres de l'application.
    - `on_setting_changed (self, value)` : Met à jour le choix dans le contrôle en fonction du paramètre enregistré.
    """

    choiceLabels = [
        _("Effort details"),
        _("Effort per day"),
        _("Effort per week"),
        _("Effort per month"),
    ]
    choiceData = ["details", "day", "week", "month"]

    def __init__(self, **kwargs):
        super().__init__(helpText=_("Aggregation mode"), **kwargs)

    def appendToToolBar(self, *args, **kwargs):
        widget = super().appendToToolBar(*args, **kwargs)
        section = self.viewer.settingsSection()
        self.setChoice(self.settings.gettext(section, "aggregation"))
        self._subscribe_choice("settings.%s.aggregation" % section)
        return widget

    def doChoice(self, choice):
        """Enregistre le choix d'agrégation dans les paramètres de l'application."""
        self.settings.settext(
            self.viewer.settingsSection(), "aggregation", choice
        )

    def on_setting_changed(self, value):
        """Met à jour le choix dans le contrôle en fonction du paramètre enregistré."""
        self.setChoice(value)


class EffortViewerAggregationOption(
    settings_uicommandtk.UIRadioCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour sélectionner une option d'agrégation des efforts.

    Cette classe permet de sélectionner une option d'agrégation des efforts dans un menu ou
    une boîte de dialogue. Elle utilise les paramètres de l'application pour déterminer
    l'état initial de l'option.

    **Méthodes :**
    - `isSettingChecked (self)` : Vérifie si l'option d'agrégation est actuellement sélectionnée.
    - `doCommand (self, event)` : Enregistre l'option d'agrégation dans les paramètres de l'application.
    """

    def isSettingChecked(self):
        """Vérifie si l'option d'agrégation est actuellement sélectionnée."""
        return (
            self.settings.gettext(self.viewer.settingsSection(), "aggregation")
            == self.value
        )

    def doCommand(self, event=None):
        """Enregistre l'option d'agrégation dans les paramètres de l'application."""
        self.settings.settext(
            self.viewer.settingsSection(), "aggregation", self.value
        )


class TaskViewerTreeOrListChoice(
    ToolbarChoiceCommandMixin,
    settings_uicommandtk.UICheckCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour choisir le mode d'affichage des tâches.

    Cette classe permet de choisir entre l'affichage des tâches sous forme d'arborescence
    ou sous forme de liste. Elle utilise un contrôle de choix pour sélectionner le mode
    d'affichage souhaité.

    **Attributs :**
    - `choiceLabels` : Liste des labels pour les différentes options d'affichage.
    - `choiceData` : Liste des valeurs booléennes correspondantes aux options d'affichage.

    **Méthodes :**
    - `appendToToolBar (self, *args, **kwargs)` : Ajoute le contrôle de choix à la barre d'outils
        et initialise la sélection en fonction des paramètres enregistrés.
    - `doChoice (self, choice)` : Enregistre le choix d'affichage dans les paramètres de l'application.
    - `on_setting_changed (self, value)` : Met à jour le choix dans le contrôle en fonction du paramètre enregistré.
    """

    choiceLabels = [_("Tree"), _("List")]
    choiceData = [True, False]

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.choiceLabels[0],
            helpText=_(
                "When checked, show tasks as tree, "
                "otherwise show tasks as list"
            ),
            *args,
            **kwargs,
        )

    def isSettingChecked(self):
        """Retourne le mode d'affichage actuel du viewer."""
        return self.settings.getboolean(
            self.viewer.settingsSection(),
            "treemode",
        )

    def appendToToolBar(self, *args, **kwargs):
        widget = super().appendToToolBar(*args, **kwargs)
        section = self.viewer.settingsSection()
        self.setChoice(self.settings.getboolean(section, "treemode"))
        self._subscribe_choice("settings.%s.treemode" % section)
        return widget

    def doChoice(self, choice):
        """Enregistre le choix d'affichage dans les paramètres de l'application."""
        self.settings.setboolean(
            self.viewer.settingsSection(), "treemode", choice
        )

    def on_setting_changed(self, value):
        """Met à jour le choix dans le contrôle en fonction du paramètre enregistré."""
        self.setChoice(value)

    def doCommand(self, event=None):
        """Applique le mode demandé par la commande."""
        self.doChoice(self._isMenuItemChecked(event))


class TaskViewerTreeOrListOption(
    settings_uicommandtk.UIRadioCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour sélectionner le mode d'affichage des tâches.

    Cette classe permet de sélectionner le mode d'affichage des tâches dans un menu ou
    une boîte de dialogue. Elle utilise les paramètres de l'application pour déterminer
    l'état initial de l'option.

    **Méthodes :**
    - `isSettingChecked (self)` : Vérifie si l'option d'affichage est actuellement sélectionnée.
    - `doCommand (self, event)` : Enregistre l'option d'affichage dans les paramètres de l'application.
    """

    def isSettingChecked(self):
        """Vérifie si l'option d'affichage est actuellement sélectionnée."""
        return (
            self.settings.getboolean(self.viewer.settingsSection(), "treemode")
            == self.value
        )

    def doCommand(self, event=None):
        """Enregistre l'option d'affichage dans les paramètres de l'application."""
        self.settings.setboolean(
            self.viewer.settingsSection(), "treemode", self.value
        )


class CategoryViewerFilterChoice(
    ToolbarChoiceCommandMixin, settings_uicommandtk.UICheckCommand
):
    """
    Sélectionne la combinaison ET/OU des filtres de catégories.

    Commande d'interface utilisateur pour choisir le mode de filtrage des catégories.

    Cette classe permet de choisir entre deux modes de filtrage des catégories :
    - Filtrer sur toutes les catégories sélectionnées
    - Filtrer sur n'importe quelle catégorie sélectionnée

    Elle utilise un contrôle de choix pour sélectionner le mode de filtrage souhaité.

    **Attributs :**
    - `choiceLabels` : Liste des labels pour les différentes options de filtrage.
    - `choiceData` : Liste des valeurs booléennes correspondantes aux options de filtrage.

    **Méthodes :**
    - `appendToToolBar (self, *args, **kwargs)` : Ajoute le contrôle de choix à la barre d'outils
        et initialise la sélection en fonction du paramètre enregistré.
    - `isSettingChecked (self)` : Vérifie si le mode de filtrage "toutes les catégories" est sélectionné.
    - `doChoice (self, choice)` : Enregistre le mode de filtrage dans les paramètres de l'application.
    - `doCommand (self, event)` : Enregistre le mode de filtrage en fonction de l'état de la case à cocher.
    - `on_setting_changed (self, value)` : Met à jour le choix dans le contrôle en fonction du paramètre enregistré.
    """

    choiceLabels = [
        _("Filter on all checked categories"),
        _("Filter on any checked category"),
    ]
    choiceData = [True, False]

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("section", "view")
        kwargs.setdefault("setting", "categoryfiltermatchall")
        kwargs.setdefault("kind", "checkbutton")
        super().__init__(
            menuText=self.choiceLabels[0],
            helpText=_(
                "When checked, filter on all checked categories, "
                "otherwise on any checked category"
            ),
            *args,
            **kwargs,
        )

    def getDefaultChoice(self):
        return self.choiceLabels[self.choiceData.index(self.isSettingChecked())]


    def _on_variable_changed(self, *args):
        """Seules les actions utilisateur écrivent la préférence."""
        pass


    def appendToToolBar(self, *args, **kwargs):
        widget = super().appendToToolBar(*args, **kwargs)
        self.setChoice(self.isSettingChecked())
        self._subscribe_choice("settings.view.categoryfiltermatchall")
        return widget


    def isSettingChecked(self):
        """Vérifie si le mode de filtrage "toutes les catégories" est sélectionné."""
        return self.settings.getboolean("view", "categoryfiltermatchall")

    def doChoice(self, choice):
        """Enregistre le mode de filtrage dans les paramètres de l'application."""
        # self.settings.setboolean("view", "categoryfiltermatchall", choice)
        self.settings.setboolean("view", "categoryfiltermatchall", bool(choice))

    def doCommand(self, event=None):
        """Enregistre le mode de filtrage en fonction de l'état de la case à cocher."""
        # self.settings.setboolean(
        #     "view", "categoryfiltermatchall", self._isMenuItemChecked(event)
        # )
        self.doChoice(self._isMenuItemChecked(event))

    def on_setting_changed(self, value):
        self.setChoice(value)
        if self._variable is not None:
            self._variable.set(bool(value))


class SquareTaskViewerOrderChoice(
    ToolbarChoiceCommandMixin,
    settings_uicommandtk.SettingsCommand,
    ViewerCommand,
):
    """
    Commande d'interface utilisateur pour choisir le critère de tri des tâches.

    Cette classe permet de choisir le critère de tri des tâches dans la vue.
    Elle utilise un contrôle de choix pour sélectionner le critère de tri souhaité.

    **Attributs :**
    - `choiceLabels` : Liste des labels pour les différents critères de tri.
    - `choiceData` : Liste des valeurs correspondantes aux critères de tri.

    **Méthodes :**
    - `appendToToolBar (self, *args, **kwargs)` : Ajoute le contrôle de choix à la barre d'outils
        et initialise la sélection en fonction du paramètre enregistré.
    - `doChoice (self, choice)` : Enregistre le critère de tri dans les paramètres de l'application.
    - `on_setting_changed (self, value)` : Met à jour le choix dans le contrôle en fonction du paramètre enregistré.
    """

    choiceLabels = [
        _("Budget"),
        _("Time spent"),
        _("Fixed fee"),
        _("Revenue"),
        _("Priority"),
    ]
    choiceData = ["budget", "timeSpent", "fixedFee", "revenue", "priority"]

    def __init__(self, **kwargs):
        super().__init__(helpText=_("Order choice"), **kwargs)

    def appendToToolBar(self, *args, **kwargs):
        widget = super().appendToToolBar(*args, **kwargs)
        section = self.viewer.settingsSection()
        self.setChoice(self.settings.gettext(section, "sortby"))
        self._subscribe_choice("settings.%s.sortby" % section)
        return widget

    def doChoice(self, choice):
        """Enregistre le critère de tri dans les paramètres de l'application."""
        self.settings.settext(self.viewer.settingsSection(), "sortby", choice)

    def on_setting_changed(self, value):
        """Met à jour le choix dans le contrôle en fonction du paramètre enregistré."""
        self.setChoice(value)


class SquareTaskViewerOrderByOption(
    settings_uicommandtk.UIRadioCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour sélectionner le critère de tri des tâches.

    Cette classe permet de sélectionner le critère de tri des tâches dans un menu ou
    une boîte de dialogue. Elle utilise les paramètres de l'application pour déterminer
    l'état initial de l'option.

    **Méthodes :**
    - `isSettingChecked (self)` : Vérifie si l'option de tri est actuellement sélectionnée.
    - `doCommand (self, event)` : Enregistre le critère de tri dans les paramètres de l'application.
    """

    def isSettingChecked(self):
        """Vérifie si l'option de tri est actuellement sélectionnée."""
        return (
            self.settings.gettext(self.viewer.settingsSection(), "sortby")
            == self.value
        )

    def doCommand(self, event=None):
        """Enregistre le critère de tri dans les paramètres de l'application."""
        self.settings.settext(
            self.viewer.settingsSection(), "sortby", self.value
        )


class CalendarViewerConfigure(ViewerCommand):
    """
    Commande d'interface utilisateur pour configurer l'affichage du calendrier.

    Cette classe permet d'ouvrir une boîte de dialogue de configuration pour le
    calendrier.

    **Attributs :**
    - `menuText` : Texte affiché dans le menu.
    - `helpText` : Infobulle affichée au survol de la commande.
    - `bitmap` : Nom de l'icône associée à la commande.
    """

    menuText = _("&Configure")
    helpText = _("Configure the calendar viewer")
    bitmap = "wrench_icon"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap=self.bitmap,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.viewer.configure()


class HierarchicalCalendarViewerConfigure(CalendarViewerConfigure):
    helpText = _("Configure the hierarchical calendar viewer")


class CalendarViewerNavigationCommand(ViewerCommand):
    """
    Commande d'interface utilisateur pour la navigation dans le calendrier.

    Cette classe fournie une base pour les commandes de navigation dans le calendrier.
    Elle gèle temporairement l'affichage du calendrier pour éviter des conflits lors
    de la modification de la vue, puis appelle la méthode `SetViewType` du widget
    calendrier pour modifier la période affichée.

    **Attributs :**
    - `menuText` : Texte affiché dans le menu.
    - `helpText` : Infobulle affichée au survol de la commande.
    - `bitmap` : Nom de l'icône associée à la commande.
    - `calendarViewType` (Abstract) : Valeur à passer à la méthode `SetViewType`
        pour définir la période à afficher.

    **Méthodes :**
    - `doCommand (self, event)` : Gèle le calendrier, modifie la vue, puis le débloque.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap=self.bitmap,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        if not self.enabled(event):
            return None
        self.viewer.freeze()
        try:
            return self.viewer.SetViewType(self.calendarViewType)
        finally:
            self.viewer.thaw()

    def enabled(self, event=None):
        return getattr(self, "calendarViewType", None) is not None and callable(getattr(self.viewer, "SetViewType", None)) and super().enabled(event)


# **Concrete Navigation Classes**
#
# Ces classes fournissent des fonctionnalités spécifiques pour naviguer dans le calendrier :
class CalendarViewerNextPeriod(CalendarViewerNavigationCommand):
    """
    Commande d'interface utilisateur pour afficher la période suivante.

    Cette classe permet d'afficher la période suivante dans le calendrier.
    """

    menuText = _("&Next period")
    helpText = _("Show next period")
    bitmap = "next"
    calendarViewType = SCHEDULER_NEXT


# **3. HierarchicalCalendarViewer Classes**
#
# Ces classes sont spécifiques aux visionneuses de calendrier hiérarchiques et
# peuvent implémenter la navigation différemment.
#
# ### Classe `HierarchicalCalendarViewerConfigure` (hérite de `CalendarViewerConfigure`)
#
# Ceci la classe hérite de `CalendarViewerConfigure` et ajoute potentiellement des fonctionnalités spécifiques à la configuration hiérarchique du calendrier.
#
# ### Classes `HierarchicalCalendarViewerNextPeriod`, `HierarchicalCalendarViewerPreviousPeriod` et `HierarchicalCalendarViewerToday`
#
# Ces classes peuvent ne pas hériter de `CalendarViewerNavigationCommand` et implémenter leur propre logique de navigation spécifique aux calendriers hiérarchiques.
#
# **Remarques :**
#
# - L'attribut `calendarViewType` dans `CalendarViewerNavigationCommand` est marqué comme abstrait car il doit être défini par des sous-classes avec une valeur spécifique des constantes `wxSCHEDULER_XXX`.
# - L'implémentation de la navigation pour `HierarchicalCalendarViewerToday` peut différer et pourrait appeler directement une méthode sur le attribut `widget` au lieu d'utiliser `SetViewType`.
class HierarchicalCalendarViewerNextPeriod(ViewerCommand):
    menuText = _("&Next period")
    helpText = _("Show next period")
    bitmap = "next"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap=self.bitmap,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.viewer.widget.Next()

    def enabled(self, event=None):
        return callable(getattr(getattr(self.viewer, "widget", None), "Next", None)) and super().enabled(event)


class CalendarViewerPreviousPeriod(CalendarViewerNavigationCommand):
    """
    Commande d'interface utilisateur pour afficher la période précédente.

    Cette classe permet d'afficher la période précédente dans le calendrier.
    """

    menuText = _("&Previous period")
    helpText = _("Show previous period")
    bitmap = "prev"
    calendarViewType = SCHEDULER_PREV


class HierarchicalCalendarViewerPreviousPeriod(ViewerCommand):
    menuText = _("&Previous period")
    helpText = _("Show previous period")
    bitmap = "prev"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap=self.bitmap,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.viewer.widget.Prev()

    def enabled(self, event=None):
        return callable(getattr(getattr(self.viewer, "widget", None), "Prev", None)) and super().enabled(event)


class CalendarViewerToday(CalendarViewerNavigationCommand):
    """
    Commande d'interface utilisateur pour afficher la vue "Aujourd'hui".

    Cette classe permet d'afficher la vue "Aujourd'hui" dans le calendrier.
    """

    menuText = _("&Today")
    helpText = _("Show Today")
    bitmap = "calendar_icon"
    calendarViewType = SCHEDULER_TODAY


class HierarchicalCalendarViewerToday(ViewerCommand):
    menuText = _("&Today")
    helpText = _("Show Today")
    bitmap = "calendar_icon"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=self.menuText,
            helpText=self.helpText,
            bitmap=self.bitmap,
            *args,
            **kwargs,
        )

    def doCommand(self, event=None):
        self.viewer.widget.Today()  # Today or Today ?

    def enabled(self, event=None):
        return callable(getattr(getattr(self.viewer, "widget", None), "Today", None)) and super().enabled(event)


class ToggleAutoColumnResizing(
    settings_uicommandtk.UICheckCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour activer/désactiver le redimensionnement automatique des colonnes.

    Cette classe permet de contrôler le redimensionnement automatique des colonnes dans la vue.
    Elle utilise un contrôle de type case à cocher pour activer ou désactiver cette fonctionnalité.

    **Méthodes :**
    - `updateWidget()` : Met à jour l'état du redimensionnement automatique dans le widget de la vue.
    - `isSettingChecked()` : Vérifie si le redimensionnement automatique est actuellement activé.
    - `doCommand (self, event)` : Enregistre l'état du redimensionnement automatique dans les paramètres de l'application et met à jour le widget.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            menuText=_("&Automatic column resizing"),
            helpText=_(
                "When checked, automatically resize columns to fill"
                " available space"
            ),
            kind="checkbutton",
            is_checked=False,
            *args,
            **kwargs,
        )
        # wx.CallAfter(self.updateWidget)  # Méthode wxPython !
        # self.updateWidget.after()  # Méthode tkinter !

    def updateWidget(self):
        """Met à jour l'état du redimensionnement automatique dans le widget de la vue."""
        # self.viewer.getWidget().ToggleAutoResizing(self.isSettingChecked())
        widget = self.viewer.getWidget()
        if hasattr(widget, "ToggleAutoResizing"):
            widget.ToggleAutoResizing(self.isSettingChecked())

    def _on_variable_changed(self, *args):
        """La commande, non la trace Tk, persiste l'état du viewer."""
        pass


    def isSettingChecked(self):
        """Vérifie si le redimensionnement automatique est actuellement activé."""
        return self.settings.getboolean(
            self.viewer.settingsSection(), "columnautoresizing"
        )

    def doCommand(self, event=None):
        self.settings.setboolean(self.viewer.settingsSection(), "columnautoresizing", self._isMenuItemChecked(event))
        self.updateWidget()


class ViewerPieChartAngle(ViewerCommand, settings_uicommandtk.SettingsCommand):
    """
    Commande d'interface utilisateur pour régler l'angle du diagramme circulaire.

    Cette classe permet de régler l'angle du diagramme circulaire dans la vue à l'aide d'un curseur
    ajouté à la barre d'outils.

    **Attributs :**
    - `sliderCtrl` : Le contrôle de curseur ajouté à la barre d'outils.

    **Méthodes :**
    - `appendToToolBar (self, toolbar)` : Ajoute le contrôle de curseur à la barre d'outils spécifiée
        et initialise sa valeur en fonction des paramètres enregistrés.
    - `unbind (self, window, itemId)` : Détache les liaisons d'événements du contrôle de curseur.
    - `onSlider (self, event)` : Gère l'événement de changement de valeur du curseur et enregistre
        la nouvelle valeur dans les paramètres de l'application.
    - `getCurrentAngle()` : Récupère l'angle actuel enregistré dans les paramètres de l'application.
    - `setCurrentAngle()` : Enregistre la valeur actuelle du curseur dans les paramètres de l'application.
    """

    def __init__(self, *args, **kwargs):
        self.sliderCtrl = None
        super().__init__(helpText=_("Set pie chart angle"), *args, **kwargs)

    def appendToToolBar(self, toolbar):
        self.sliderCtrl = ttk.Scale(toolbar, from_=0, to=90, orient="horizontal")
        self.sliderCtrl.set(self.getCurrentAngle())
        self.sliderCtrl.configure(command=self.onSlider)
        self.sliderCtrl.pack(side=tk.LEFT, padx=2, pady=2)
        return self._ensure_toolwidget(toolbar, self.sliderCtrl)

    def unbind(self, window=None, itemId=None):
        if self._exists(self.sliderCtrl):
            self.sliderCtrl.destroy()
        self.sliderCtrl = None
        super().unbind(window, itemId)
        # if self.sliderCtrl is not None:
        #     self.sliderCtrl.Unbind(wx.EVT_SLIDER)
        #     self.sliderCtrl = None
        # super().unbind(window, itemId)

    def onSlider(self, event=None):
        self.setCurrentAngle()

    def doCommand(self, event=None):
        if self._exists(self.sliderCtrl):
            self.sliderCtrl.focus_set()

    def getCurrentAngle(self):
        """Récupère l'angle actuel enregistré dans les paramètres de l'application."""
        return self.settings.getint(
            self.viewer.settingsSection(), "piechartangle"
        )

    def setCurrentAngle(self):
        """Enregistre la valeur actuelle du curseur dans les paramètres de l'application."""
        if self.sliderCtrl is not None:
            self.settings.setint(
                self.viewer.settingsSection(),
                "piechartangle",
                # self.sliderCtrl.GetValue(),
                int(self.sliderCtrl.get()),  # TODO : Adapter pour Tkinter
            )


class RoundingPrecision(
    ToolbarChoiceCommandMixin,
    ViewerCommand,
    settings_uicommandtk.SettingsCommand,
):
    """
    Commande d'interface utilisateur pour choisir la précision d'arrondi.

    Cette classe permet de choisir la précision d'arrondi des durées affichées dans la vue.
    Elle utilise un contrôle de choix pour sélectionner la précision souhaitée.

    **Attributs :**
    - `roundingChoices` : Liste des options de précision en minutes.
    - `choiceData` : Liste des valeurs correspondantes en secondes.

    **Méthodes :**
    - `doChoice (self, choice)` : Enregistre la précision d'arrondi dans les paramètres de l'application.
    """

    roundingChoices = (0, 1, 3, 5, 6, 10, 15, 20, 30, 60)  # Minutes
    choiceData = [minutes * 60 for minutes in roundingChoices]  # Seconds
    # choiceLabels = [_('No rounding'), _('1 minute')] + [_('%d minutes') % minutes for minutes in roundingChoices[2:]]
    choiceLabels = [
        _("No rounding"),
        _("1 minute")
    ] + [
        # _("{} minutes".format(minutes for minutes in roundingChoices[2:]))
        _("%d minutes") % minutes for minutes in roundingChoices[2:]
    ]
    # choiceLabels = [_("No rounding"), _("1 minute")] + [
    #     _(f"{minutes for minutes in roundingChoices[2:]} minutes")
    # ]

    def __init__(self, **kwargs):
        super().__init__(helpText=_("Rounding precision"), **kwargs)

    def doChoice(self, choice):
        """Enregistre la précision d'arrondi dans les paramètres de l'application."""
        self.settings.setint(self.viewer.settingsSection(), "round", choice)

    @staticmethod
    def firstTask(tasks):
        """Compare les sujets, jamais les objets Task en cas d'égalité."""
        return min(tasks, key=lambda task: task.subject(recursive=True), default=None)

    def enabled(self, event=None):
        viewer = self.viewer
        if viewer is not None and viewer.isShowingEffort() and hasattr(viewer, 'defaultEffortTasks'):
            return bool(viewer.defaultEffortTasks())
        return super().enabled(event)

    def appendToToolBar(self, toolbar):
        widget = super().appendToToolBar(toolbar)
        section = self.viewer.settingsSection()
        self.setChoice(self.settings.getint(section, "round"))
        self._subscribe_choice("settings.%s.round" % section)
        return widget

    def on_setting_changed(self, value):
        self.setChoice(value)


class RoundBy(settings_uicommandtk.UIRadioCommand, ViewerCommand):
    """
    Commande d'interface utilisateur pour sélectionner une option d'arrondi.

    Cette classe permet de sélectionner une option d'arrondi parmi plusieurs choix.
    Elle utilise les paramètres de l'application pour déterminer l'option actuellement sélectionnée.

    **Méthodes :**
    - `isSettingChecked (self)` : Vérifie si l'option d'arrondi est actuellement sélectionnée.
    - `doCommand (self, event)` : Enregistre l'option d'arrondi dans les paramètres de l'application.
    """

    def isSettingChecked(self):
        """Vérifie si l'option d'arrondi est actuellement sélectionnée."""
        return (
            self.settings.getint(self.viewer.settingsSection(), "round")
            == self.value
        )

    def doCommand(self, event=None):
        """Enregistre l'option d'arrondi dans les paramètres de l'application."""
        self.settings.setint(
            self.viewer.settingsSection(), "round", self.value
        )


class AlwaysRoundUp(settings_uicommandtk.UICheckCommand, ViewerCommand):
    """
    Commande d'interface utilisateur pour activer/désactiver l'arrondi au supérieur.

    Cette classe permet d'activer ou désactiver l'arrondi au supérieur des durées.
    Elle utilise une case à cocher pour contrôler cette option.

    **Attributs :**
    - `checkboxCtrl` : Le contrôle de la case à cocher.

    **Méthodes :**
    - `appendToToolBar (self, toolbar)` : Ajoute la case à cocher à la barre d'outils.
    - `unbind (self, window, itemId)` : Détache les liaisons d'événements de la case à cocher.
    - `isSettingChecked ()` : Vérifie si l'arrondi au supérieur est activé.
    - `onCheck (self, event)` : Enregistre l'état de l'arrondi au supérieur dans les paramètres de l'application.
    - `doCommand (self, event)` : Enregistre l'état de l'arrondi au supérieur dans les paramètres de l'application.
    - `setSetting (self, alwaysRoundUp)` : Enregistre l'état de l'arrondi au supérieur dans les paramètres de l'application.
    - `setValue (self, value)` : Définit l'état de la case à cocher.
    - `enable (self, enable=True)` : Active ou désactive la case à cocher.
    """

    def __init__(self, *args, **kwargs):
        self.checkboxCtrl = None
        viewer = kwargs.get("viewer")
        kwargs["setting"] = "alwaysroundup"
        kwargs["kind"] = "checkbutton"
        if viewer is not None:
            kwargs["section"] = viewer.settingsSection()

        super().__init__(
            menuText=_("&Always round up"),
            helpText=_("Always round up to the next rounding increment"),
            *args,
            **kwargs,
        )

    def appendToToolBar(self, toolbar):
        self._ensure_variable(toolbar)
        self.checkboxCtrl = ttk.Checkbutton(toolbar, text=self.menuText.replace("&", ""),
                                            variable=self._variable, command=self._on_native_activate)
        self.checkboxCtrl.pack(side=tk.LEFT, padx=2, pady=2)
        return self._ensure_toolwidget(toolbar, self.checkboxCtrl)

    def unbind(self, window=None, itemId=None):
        if self._exists(self.checkboxCtrl):
            self.checkboxCtrl.destroy()
        self.checkboxCtrl = None
        super().unbind(window, itemId)

    def isSettingChecked(self):
        """Vérifie si l'arrondi au supérieur est activé."""
        return self.settings.getboolean(
            self.viewer.settingsSection(), "alwaysroundup"
        )

    def onCheck(self, event=None):
        return self._on_native_activate()

    def doCommand(self, event=None):
        value = self._isMenuItemChecked(event)
        if value != self.isSettingChecked():
            return self.setSetting(value)

    def setSetting(self, alwaysRoundUp):
        """Enregistre l'état de l'arrondi au supérieur dans les paramètres de l'application."""
        self.settings.setboolean(
            # self.viewer.settingsSection(), "alwaysroundup", alwaysRoundUp
            self.viewer.settingsSection(), "alwaysroundup", bool(alwaysRoundUp)
        )

    def setValue(self, value):
        if self._variable is not None:
            self._variable.set(bool(value))

    def enable(self, enable=True):
        if self._exists(self.checkboxCtrl):
            self.checkboxCtrl.state(["!disabled" if enable else "disabled"])


class ConsolidateEffortsPerTask(
    settings_uicommandtk.UICheckCommand, ViewerCommand
):
    """
    Commande d'interface utilisateur pour activer/désactiver la consolidation des efforts par tâche.

    Cette classe permet de contrôler si les efforts pour une même tâche doivent être additionnés en un seul effort avant l'arrondi.
    Elle utilise une case à cocher pour activer ou désactiver cette option.

    **Attributs :**
    - `checkboxCtrl` : Le contrôle de la case à cocher.

    **Méthodes :**
    - `appendToToolBar (self, toolbar)` : Ajoute la case à cocher à la barre d'outils.
    - `unbind (self, window, itemId)` : Détache les liaisons d'événements de la case à cocher.
    - `isSettingChecked ()` : Vérifie si la consolidation des efforts est activée.
    - `onCheck (self, event)` : Enregistre l'état de la consolidation dans les paramètres de l'application.
    - `doCommand (self, event)` : Enregistre l'état de la consolidation dans les paramètres de l'application.
    - `setSetting (self, consolidateEffortsPerTask)` : Enregistre l'état de la consolidation dans les paramètres de l'application.
    - `setValue (self, value)` : Définit l'état de la case à cocher.
    - `enable (self, enable=True)` : Active ou désactive la case à cocher.
    """

    def __init__(self, *args, **kwargs):
        self.checkboxCtrl = None
        self._consolidate_var = None
        super().__init__(
            menuText=_("&Consolidate efforts per task"),
            helpText=_(
                "Consolidate all efforts per task to a single effort before rounding"
            ),
            *args,
            **kwargs,
        )

    def appendToToolBar(self, toolbar):
        self._ensure_variable(toolbar)
        self.checkboxCtrl = ttk.Checkbutton(toolbar, text=self.menuText.replace("&", ""),
                                            variable=self._variable, command=self._on_native_activate)
        self.checkboxCtrl.pack(side=tk.LEFT, padx=2, pady=2)
        return self._ensure_toolwidget(toolbar, self.checkboxCtrl)

    # def unbind(self, window, itemId):
    def unbind(self, window=None, itemId=None):
        if self._exists(self.checkboxCtrl):
            self.checkboxCtrl.destroy()
        self.checkboxCtrl = None
        super().unbind(window, itemId)

    def isSettingChecked(self):
        """Vérifie si la consolidation des efforts est activée."""
        return self.settings.getboolean(
            self.viewer.settingsSection(), "consolidateeffortspertask"
        )

    # Pourquoi ne pas utiliser _isMenuItemChecked(event) ?
    # Cette méthode provient de la logique wxPython, où l’état est récupéré depuis un événement de menu ou une wx.CheckBox.
    # Avec Tkinter, le contrôle est directement lié à :
    # self._consolidate_var
    # L’état se récupère donc ainsi :
    # self._consolidate_var.get()
    # Le callback de ttk.Checkbutton est également appelé sans événement :
    # command=self.onCheck
    # D’où la signature :
    # def onCheck(self, event=None):
    def onCheck(self, event=None):
        return self._on_native_activate()

    def doCommand(self, event=None):
        value = self._isMenuItemChecked(event)
        if value != self.isSettingChecked():
            return self.setSetting(value)

    def setSetting(self, consolidateEffortsPerTask):
        """Enregistre l'état de la consolidation dans les paramètres de l'application."""
        value = bool(consolidateEffortsPerTask)

        self.settings.setboolean(
            self.viewer.settingsSection(),
            "consolidateeffortspertask",
            # consolidateEffortsPerTask,
            value,
        )

    def setValue(self, value):
        if self._variable is not None:
            self._variable.set(bool(value))

    def enable(self, enable=True):
        if self._exists(self.checkboxCtrl):
            self.checkboxCtrl.state(["!disabled" if enable else "disabled"])


# --- Other commands (simulated/adapted) ---

# class ToggleEffortTracking(TaskListCommand, mixin_uicommand.NeedsTrackedEffortsMixin, mixin_uicommand.NeedsStoppedEffortsMixin):
#     """
#     Commande pour démarrer ou arrêter le suivi du temps sur les tâches.
#     """
#     def __init__(self, *args, **kwargs):
#         super().__init__(
#             menuText=_("Toggle tracking"),
#             helpText=_("Start or stop tracking time for the selected tasks"),
#             bitmap="starttracking",
#             *args,
#             **kwargs,
#         )
#
#     def doCommand(self, event=None):
#         # Cette logique est complexe et dépend de l'état du suivi.
#         # Nous allons simplement loguer l'action pour le moment.
#         if self.anyTrackedEfforts():
#             log.info("Stopping effort tracking...")
#         else:
#             log.info("Starting effort tracking...")
#
#     def enabled(self):
#         # Dépend de l'état du suivi
#         return self.anyTrackedEfforts() or self.anyStoppedEfforts()
#
#     def updateUI(self):
#         # Mettre à jour le texte du menu et l'icône
#         if self.anyTrackedEfforts():
#             self.updateMenuText(_("Stop tracking"))
#             self.bitmap = "stoptracking"
#         else:
#             self.updateMenuText(_("Start tracking"))
#             self.bitmap = "starttracking"


class MoveViewerCommand(ViewerCommand):
    """Dock the active viewer via the existing Tk AUI manager."""
    def __init__(self, *args, direction, layer=0, **kwargs):
        self.direction, self.layer = direction, layer
        super().__init__(*args, **kwargs)

    def _manager_and_pane(self):
        main = self.mainWindow()
        manager = getattr(main, "manager", None)
        active = getattr(self.viewer, "activeViewer", None)
        viewer = active() if callable(active) else self.viewer
        if manager is None or viewer is None:
            return None, None
        pane = manager.GetPane(viewer)
        return (manager, pane) if pane.IsOk() else (manager, None)

    def enabled(self, event=None):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_CENTER
        manager, pane = self._manager_and_pane()
        if pane is None:
            return False
        if pane.dock_direction == AUI_DOCK_CENTER and self.direction != AUI_DOCK_CENTER:
            return False  # keep the mandatory central viewer
        if self.direction == AUI_DOCK_CENTER:
            return not any(other is not pane and other.dock_direction == AUI_DOCK_CENTER for other in manager.GetAllPanes())
        return True

    def doCommand(self, event=None):
        if not self.enabled(event):
            return None
        manager, pane = self._manager_and_pane()
        pane.Direction(self.direction).Layer(self.layer).Position(0)
        return manager.DockPane(pane)


class MoveViewerLeft(MoveViewerCommand):
    """Dock the current viewer to the left."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_LEFT
        kwargs.setdefault("menuText", _("Move viewer &Left"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the left"))
        super().__init__(*args, direction=AUI_DOCK_LEFT, layer=0, **kwargs)


class MoveViewerRight(MoveViewerCommand):
    """Dock the current viewer to the right."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_RIGHT
        kwargs.setdefault("menuText", _("Move viewer &Right"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the right"))
        super().__init__(*args, direction=AUI_DOCK_RIGHT, layer=0, **kwargs)


class MoveViewerTop(MoveViewerCommand):
    """Dock the current viewer to the top."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_TOP
        kwargs.setdefault("menuText", _("Move viewer &Top"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the top"))
        super().__init__(*args, direction=AUI_DOCK_TOP, layer=0, **kwargs)


class MoveViewerBottom(MoveViewerCommand):
    """Dock the current viewer to the bottom."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_BOTTOM
        kwargs.setdefault("menuText", _("Move viewer &Bottom"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the bottom"))
        super().__init__(*args, direction=AUI_DOCK_BOTTOM, layer=0, **kwargs)


class MoveViewerLeftOuter(MoveViewerCommand):
    """Dock the current viewer to the far left."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_LEFT
        kwargs.setdefault("menuText", _("Move viewer &Left (Outer)"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the far left"))
        super().__init__(*args, direction=AUI_DOCK_LEFT, layer=1, **kwargs)


class MoveViewerRightOuter(MoveViewerCommand):
    """Dock the current viewer to the far right."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_RIGHT
        kwargs.setdefault("menuText", _("Move viewer &Right (Outer)"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the far right"))
        super().__init__(*args, direction=AUI_DOCK_RIGHT, layer=1, **kwargs)


class MoveViewerTopOuter(MoveViewerCommand):
    """Dock the current viewer to the far top."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_TOP
        kwargs.setdefault("menuText", _("Move viewer &Top (Outer)"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the far top"))
        super().__init__(*args, direction=AUI_DOCK_TOP, layer=1, **kwargs)


class MoveViewerBottomOuter(MoveViewerCommand):
    """Dock the current viewer to the far bottom."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_BOTTOM
        kwargs.setdefault("menuText", _("Move viewer &Bottom (Outer)"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the far bottom"))
        super().__init__(*args, direction=AUI_DOCK_BOTTOM, layer=1, **kwargs)


class MoveViewerCenter(MoveViewerCommand):
    """Dock the current viewer to the center."""
    def __init__(self, *args, **kwargs):
        from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_CENTER
        kwargs.setdefault("menuText", _("Move viewer &Center"))
        kwargs.setdefault("helpText", _("Dock the current viewer to the center"))
        super().__init__(*args, direction=AUI_DOCK_CENTER, layer=0, **kwargs)
