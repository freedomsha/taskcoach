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


Fenêtre principale de Task Coach sous Tkinter.
"""

import logging
import tkinter as tk
from tkinter import ttk, messagebox

from taskcoachlib import meta
from taskcoachlib.config.settings import Settings
from taskcoachlib.guitk import (
    artprovidertk,
    idlecontrollertk,
    remindercontrollertk,
    statustk,
    toolbarttk,
    windowdimensionstrackertk,
)
from taskcoachlib.guitk.viewer import containertk, factorytk
from taskcoachlib.guitk import menutk, timertk
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk.dialog.editor import Editor
# from taskcoachlib.guitk.timertk import GlobalTimer
from taskcoachlib.widgetstk import framettk
from taskcoachlib.i18n import _
from pubsub import pub


log = logging.getLogger(__name__)


class IPhoneSyncFrame(tk.Toplevel):
    """Affiche la progression et le journal facultatif de synchronisation."""

    def __init__(self, parent, settings):
        super().__init__(parent)
        self.title(_("iPhone/iPod"))
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.withdraw)
        self.label = ttk.Label(self, text=_("Synchronizing..."))
        self.label.pack(padx=12, pady=8)
        self.gauge = ttk.Progressbar(self, length=300)
        self.gauge.pack(fill="x", padx=12, pady=8)
        self.log = None
        if settings.getboolean("iphone", "showlog"):
            self.log = tk.Text(self, height=10, state="disabled")
            self.log.pack(fill="both", expand=True)
            self.button = ttk.Button(self, text=_("OK"), command=self.destroy, state="disabled")
            self.button.pack(pady=8)

    def Started(self):
        self.deiconify()

    def SetDeviceName(self, name):
        self.label.configure(text=_("Synchronizing with %s...") % name)

    def SetProgress(self, value, total):
        self.gauge["value"] = max(0, min(100, 100 * value / total)) if total > 0 else 0

    def AddLogLine(self, line):
        if self.log is not None:
            self.log.configure(state="normal")
            self.log.insert("end", str(line) + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")

    def Finished(self):
        if self.log is None:
            self.destroy()
        else:
            self.protocol("WM_DELETE_WINDOW", self.destroy)
            self.button.configure(state="normal")
            self.deiconify()


class MainWindow(framettk.AuiManagedFrameWithDynamicCenterPane):
    """Coordonne la racine Tk, les commandes, les visualiseurs et la fermeture."""

    def __init__(self, parent, iocontroller, taskFile, settings: Settings,
                 splash=None, *, quit_application=None, **kwargs):
        """Installe les composants avant de rétablir les préférences."""
        super().__init__(master=parent, title=meta.name, **kwargs)
        self.parent = self.root
        self.parent._taskcoach_mainwindow = self
        self._quit_application = quit_application
        self.iocontroller = iocontroller
        self.taskFile = taskFile
        self.settings = settings
        # Initialisation de l'état de nettoyage
        self.__shutdown = self._closing = False
        self._window_resources_cleaned = False
        self._is_hidden_when_iconified = False
        self._subscriptions = ()
        self._idleController = None

        self.__filename = None
        self.__dirty = False
        self.bonjourRegister = self.bonjourAcceptor = None
        self._last_size = None
        self.__dimensions_tracker = windowdimensionstrackertk.WindowDimensionsTracker(
            self.parent, settings
        )
        self._create_window_components()
        self.__init_window_components()
        self.__init_window()
        self.__register_for_window_component_changes()

        # Initialise le contrôleur de suivi de l'inactivité.
        log.debug(
            "MainWindow: Initialise le contrôleur d'inactivité "
            "pour le suivi des efforts"
        )
        self._idleController = idlecontrollertk.IdleController(
            self,
            self.root,
            self.settings,
            self.taskFile.efforts(),
        )
        self.parent.protocol("WM_DELETE_WINDOW", self.onClose)
        self.parent.bind("<Configure>", self.onResize, add="+")
        self.parent.bind("<Unmap>", self.onIconify, add="+")
        self.parent.bind("<Destroy>", self._on_destroy, add="+")

    def _create_window_components(self) -> None:
        """Crée les vues avant les menus puis initialise la disposition AUI."""
        log.info("MainWindow._create_window_components : création des composants :")

        # Ajouts tests
        self._globalTimer = timertk.GlobalTimer(self.root)
        self._globalTimer.start()

        from taskcoachlib.domain.base.appearance import ComputeStyles

        self._computeStyles = ComputeStyles(self.taskFile)
        #
        self._create_viewer_container()

        factorytk.addViewers(self.viewer_container, self.taskFile, self.settings)

        self._create_status_bar()

        self.__create_menu_bar()

        self.__create_reminder_controller()

        self.viewer_container.componentsCreated()

        self.parent.update_idletasks()
        self.manager.Update()
        self.parent.update_idletasks()

        log.info("MainWindow._create_window_components : terminé !")

    def _create_viewer_container(self) -> None:
        """Utilise le parent fourni par AUI pour les visualiseurs."""
        log.info("MainWindow._create_viewer_container : création du conteneur :")
        self.viewer_container = containertk.ViewerContainer(
            self.manager.pane_parent,
            self.settings,
            manager=self.manager,
            viewer_parent=self.manager.pane_parent,
        )

        log.debug(
            "viewer_container: manager=%s, mapped=%s, requested=%sx%s, actual=%sx%s",
            self.viewer_container.winfo_manager(),
            self.viewer_container.winfo_ismapped(),
            self.viewer_container.winfo_reqwidth(),
            self.viewer_container.winfo_reqheight(),
            self.viewer_container.winfo_width(),
            self.viewer_container.winfo_height(),
        )

        log.info(
            "MainWindow._create_viewer_container : conteneur créé, "
            "mapped=%s, size=%sx%s",
            self.viewer_container.winfo_ismapped(),
            self.viewer_container.winfo_width(),
            self.viewer_container.winfo_height(),
        )
        log.info("MainWindow._create_viewer_container : conteneur %s créé !", self.viewer_container)

    def _create_status_bar(self) -> None:
        """Place la barre d’état sous les vues et la barre d’outils."""
        log.info("MainWindow._create_status_bar : Création de la barre de statut :")
        self.status_bar = statustk.StatusBar(
            self._main_layout,
            self.viewer_container,
        )

        self.status_bar.grid(
            row=3,
            column=0,
            columnspan=3,
            sticky="ew",
        )
        log.info("MainWindow._create_status_bar : Terminé, barre de statut créée !")

    def __create_menu_bar(self) -> None:
        """Lie les menus et leurs raccourcis à la racine Tk."""

        log.info("MainWindow.__create_menu_bar : Création de la barre de menus")

        self.menu_bar = menutk.MainMenu(
            self.parent, self.parent, self.settings, self.iocontroller,
            self.viewer_container, self.taskFile
        )

        self.parent.config(menu=self.menu_bar)
        log.info(
            "MainWindow.__create_menu_bar: Barre de menus créée et associée à la fenêtre racine !"
        )

    def __create_reminder_controller(self) -> None:
        """Confie les rappels au contrôleur Tk de cette fenêtre."""
        log.info("MainWindow.__create_reminder_controller : Crée et initialise le contrôleur de rappels pour la gestion des tâches et des efforts.")
        self.reminderController = remindercontrollertk.ReminderControllerTk(
            self, self.taskFile.tasks(), self.taskFile.efforts(), self.settings
        )
        log.info("MainWindow.__create_reminder_controller : contrôleur de rappel créé !")

    def addPane(self, page, caption, name, floating: bool = False, dock_direction=None) -> None:
        """Enregistre un panneau auprès du gestionnaire AUI."""
        log.info("MainWindow.addPane: Ajout du volet %s à la fenêtre principale.", caption)
        log.debug("MainWindow.addPane: le volet page=%s flottant(%s), au nom de %s à la position %s.",
                  page,
                  floating,
                  name,
                  dock_direction,
                  )
        pane_name = name or page.settingsSection()
        super().addPane(
            page,
            caption,
            pane_name,
            floating=floating,
            dock_direction=dock_direction,
        )
        log.info("MainWindow.addPane: Volet %s ajouté à la fenêtre principale !", caption)

    def __init_window(self):
        """Initialise le titre, l’icône et le message d’accueil."""
        log.info("MainWindow._init_window : Initialisation de la fenêtre principale")

        self.__filename = self.taskFile.filename()
        self.__dirty = self.taskFile.isDirty()
        self.__setTitle()

        try:
            icon = artprovidertk.getIcon("taskcoach", (16, 16))
            if icon:
                self.parent.iconphoto(False, icon)
                self._icon_ref = icon
            else:
                for icon_name in ["taskcoach", "taskcoach16x16", "taskcoach_icon"]:
                    icon = artprovidertk.getIcon(icon_name, (16, 16))
                    if icon:
                        self.parent.iconphoto(False, icon)
                        self._icon_ref = icon
                        break
                if not icon:
                    log.warning("Icône Task Coach non trouvée")
                    self._icon_ref = None
        except Exception as e:
            log.warning(f"Impossible de définir l'icône : {e}")
            self._icon_ref = None

        self.displayMessage(
            _("Welcome to %(name)s version %(version)s")
            % {"name": meta.name, "version": meta.version},
            pane=0,
        )

        log.info("MainWindow._init_window : Fenêtre principale initialisée !")

    def __init_window_components(self):
        """Applique les préférences des barres et des panneaux."""
        log.info(
            "MainWindow.__init_window_components: ✅ Initialisation des composants principaux de la fenêtre et restauration de la perspective de la fenêtre :"
        )
        self._onToolbarPositionChanged(self.settings.get("view", "toolbarposition"))
        self.showToolBar(
            self.settings.getvalue("view", "toolbar")
        )

        self.showStatusBar(
            self.settings.getboolean("view", "statusbar")
        )

        self.__restore_perspective()

        log.info(
            "MainWindow.__init_window_components: ✅ Initialisation des composants principaux de la fenêtre terminée et perspective de la fenêtre restaurée !"
        )

    def __restore_perspective(self):
        """Charge une seule fois la disposition wxAUI ou JSON."""
        self._default_layout = self.manager.SavePerspective()
        layout = self.settings.get("view", "perspective").strip()
        if not layout or layout == "layout2|":
            self._ensureViewerPaneButtons()
            self.manager.Update()
            return
        try:
            if self.manager.LoadPerspective(layout, update=False, restorecaption=True):
                self._ensureViewerPaneButtons()
                self.manager.Update()
                return
        except (ValueError, TypeError, KeyError, OverflowError, tk.TclError):
            log.warning("Disposition AUI invalide", exc_info=True)
        log.warning("Retour à la disposition initiale")
        self._load_default_layout()
        self._ensureViewerPaneButtons()
        self.manager.Update()

    def _ensureViewerPaneButtons(self):
        """Réactive les boutons d'en-tête après la restauration."""
        ensure_buttons = getattr(self.viewer_container, "ensurePaneButtons", None)
        if callable(ensure_buttons):
            ensure_buttons()

    def _load_default_layout(self):
        """Restaure les panneaux existants en conservant leurs titres."""
        return self.manager.LoadPerspective(self._default_layout, restorecaption=True)

    def resetWindowLayout(self):
        """Rétablit les emplacements initiaux sans recréer les visualiseurs."""
        if not self._load_default_layout():
            return False
        self.__save_perspective()
        return True

    def __register_for_window_component_changes(self):
        """Les abonnements appartiennent à cette fenêtre."""
        self._subscriptions = (
            (self.__onFilenameChanged, "taskfile.filenameChanged"),
            (self.__onDirtyChanged, "taskfile.dirty"),
            (self.__onDirtyChanged, "taskfile.clean"),
            (self.showStatusBar, "settings.view.statusbar"),
            (self.showToolBar, "settings.view.toolbar"),
            (self._onToolbarPositionChanged, "settings.view.toolbarposition"),
        )
        self.parent.bind("<Destroy>", self._on_destroy, add="+")
        for listener, topic in self._subscriptions:
            pub.subscribe(listener, topic)

    def _on_destroy(self, event):
        """Nettoie uniquement lorsque la racine principale est détruite.

        Ignore la destruction des enfants de la racine.
        """
        # Le Destroy de la fenêtre principale doit toujours déclencher
        # le nettoyage, même si la destruction ne passe pas par onClose.
        if event.widget is not self.parent:
            return
        # for listener, topic in self._subscriptions:
        #     pub.unsubscribe(listener, topic)
        # self._subscriptions = ()
        self._cleanup_window_resources()

        if getattr(self.parent, "_taskcoach_mainwindow", None) is self:
            # TODO: Essayer peut-être avec _taskcoach_mainWindow !?
            try:
                del self.parent._taskcoach_mainwindow
            except AttributeError:
                pass
        # if self._idleController is not None:
        #     self._idleController.stop()
        #     self._idleController = None
        # Attention : ne pas arrêter le contrôleur lors d'une simple
        # réduction ou d'un masquage de la fenêtre.
        # Il doit continuer à surveiller les efforts.

    def __onFilenameChanged(self, filename):
        """Gère les changements de nom de fichier.

        Met à jour le titre de la fenêtre en conséquence.

        Args :
            filename (str) : Nom du fichier.
        """
        log.info("MainWindow.__onFilenameChanged : Changement de nom pour %s.", filename)
        self.__filename = filename
        self.__dirty = self.taskFile.isDirty()
        self.__setTitle()
        log.info("MainWindow.__onFilenameChanged : Nouveau nom de fichier : %s", self.__filename)

    def __onDirtyChanged(self, taskFile):
        """Gère les changements dans l'état de modification du fichier.

        Si le fichier de tâches a été modifié, cette méthode met à jour
        l'attribut interne `__dirty` et appelle la méthode `__setTitle`
        pour ajuster le titre de la fenêtre.

        Args :
            taskFile (TaskFile) : Le fichier de tâches dont l'état de modification a changé.
        """
        log.info("MainWindow.__onDirtyChanged : changement d'état du fichier %s.",
                 taskFile
                 )
        if taskFile is not self.taskFile:
            return
        self.__dirty = taskFile.isDirty()
        self.__setTitle()
        log.info("MainWindow.__onDirtyChanged : Le fichier %s est dirty(%s) !",
                 taskFile, self.__dirty
                 )

    def __setTitle(self):
        """
        Met à jour le titre de la fenêtre principale
        en fonction du fichier de tâches actuel.

        Si le fichier a été modifié sans être sauvegardé,
        un indicateur est ajouté au titre.
        """
        title = meta.name
        if self.__filename:
            title += f" - {self.__filename}"
        if self.__dirty:
            title += " *"
        self.parent.title(title)  # Définit le titre de la fenêtre racine

    def displayMessage(self, message, pane=0):
        """
        Affiche un message dans la barre de statut.

        Si une barre de statut est présente, le message est affiché dans le panneau spécifié.

        Args:
            message (str) : Le message à afficher.
            pane (int) : Le panneau de la barre de statut (0 par défaut).
        """
        log.info("MainWindow.displayMessage : Affichage d'un message dans la barre de statut :")
        log.debug("MainWindow.displayMessage : Affiche '%s' dans la barre de statut (panneau n° %s).",
                  message, pane)
        if hasattr(self, 'status_bar') and self.status_bar:
            self.status_bar.set_status_text(message, pane)
        log.info("MainWindow.displayMessage : Message '%s' affiché dans la barre de statut (panneau n° %s) !",
                 message, pane)

    def saveSettings(self):
        """Sauvegarde les paramètres actuels de la fenêtre.

        Y compris les dimensions, la perspective et le nombre de visionneuses.
        """
        log.info(
            "MainWindow.saveSettings : Sauvegarde les paramètres actuels de la fenêtre."
        )
        self.__save_viewer_counts()
        self.__save_perspective()
        self.__save_position()
        log.info("MainWindow.saveSettings : Sauvegarde des paramètres terminée !")

    def __save_viewer_counts(self):
        """Préserve les compteurs des vues uniquement disponibles sous wx.

        Ces compteurs sont utilisés pour restaurer les visualiseurs lors du prochain démarrage.
        Sauvegarde le nombre réel de visualiseurs présents.
        """
        supported_classes = tuple(factorytk.supportedViewerClasses())
        counts = {
            cls.__name__.lower(): 0
            # for cls in factorytk.supportedViewerClasses()}
            for cls in supported_classes
        }
        try:
            viewers = tuple(self.viewer_container)
        except TypeError:
            log.exception("Impossible d'énumérer les visualiseurs")
            viewers = ()
        # for viewer in self.viewer_container:
        for current_viewer in viewers:
            # key = type(viewer).__name__.lower()
            current_class = type(current_viewer)
            key = current_class.__name__.lower()
            # if key in counts:
            if current_class in supported_classes and key in counts:
                counts[key] += 1
        for key, count in counts.items():
            self.settings.set("view", key + "count", str(count))

    def __save_perspective(self):
        """Préserve la dernière disposition si le gestionnaire est vide."""
        log.info("MainWindow.__save_perspective: Sauvegarde la perspective AUITkinter.")
        try:
            perspective = self.manager.SavePerspective()
            if not perspective or perspective == "layout2|":
                log.warning(
                    "Perspective vide : ancienne disposition conservée."
                )
                return
            self.settings.set("view", "perspective", perspective)
            log.debug(
                "MainWindow.__save_perspective : perspective AUI sauvegardée : %s !",
                perspective,
            )
        except Exception as e:
            log.exception("Erreur lors de la sauvegarde de la perspective.")

    def __save_position(self) -> None:
        """Enregistre les dimensions de la fenêtre."""
        log.info(
            "MainWindow.__save_position: Sauvegarde de la position et la taille de la fenêtre principale."
        )
        try:
            self.__dimensions_tracker.save_position()
        except Exception as e:
            log.warning(f"Erreur lors de la sauvegarde de la position : {e}")
        log.info(
            "MainWindow.__save_position: Sauvegarde de la position et la taille de la fenêtre principale terminée !"
        )

    def closeEditors(self):
        """Valide les éditeurs imbriqués et respecte un refus de fermeture."""
        def editors(widget):
            for child in widget.winfo_children():
                yield from editors(child)
                if isinstance(child, Editor):
                    yield child

        for editor in list(editors(self.parent)):
            if editor.winfo_exists():
                editor.on_close_editor()
                if editor.winfo_exists():
                    editor.lift()
                    return False
        return True

    def setShutdownInProgress(self) -> None:
        """Indique que le processus d'arrêt de l'application est en cours."""
        log.info("MainWindow.setShutdownInProgress : Arrêt de l'application en cours :")
        self.__shutdown = True

    def _cleanup_window_resources(self):
        """Libère les ressources propres à cette fenêtre une seule fois.

        La fermeture normale de l'application est généralement pilotée par
        TkinterApplication._finish_quit(). Cette méthode sert de garde-fou
        pour les fermetures directes et les tests.
        """
        if getattr(self, "_window_resources_cleaned", False):
            return

        self._window_resources_cleaned = True

        # Les contrôleurs disposent de leur propre méthode de nettoyage.
        reminder_controller = getattr(self, "reminderController", None)
        if reminder_controller is not None:
            shutdown = getattr(reminder_controller, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    log.exception(
                        "Impossible d'arrêter le contrôleur de rappels"
                    )

        idle_controller = getattr(self, "_idleController", None)
        if idle_controller is not None:
            stop = getattr(idle_controller, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    log.exception(
                        "Impossible d'arrêter le contrôleur d'inactivité"
                    )
            self._idleController = None

        # Arrêt de Bonjour, si cette fenêtre l'a effectivement initialisé.
        register = getattr(self, "bonjourRegister", None)
        acceptor = getattr(self, "bonjourAcceptor", None)

        if register is not None:
            stop = getattr(register, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    log.exception(
                        "Impossible d'arrêter l'enregistrement Bonjour"
                    )

        if acceptor is not None:
            close = getattr(acceptor, "close", None)
            if not callable(close):
                close = getattr(acceptor, "Close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    log.exception(
                        "Impossible de fermer l'accepteur Bonjour"
                    )

        self.bonjourRegister = None
        self.bonjourAcceptor = None

        # Désabonnement des messages pubsub propres à la fenêtre.
        for listener, topic in getattr(self, "_subscriptions", ()):
            try:
                pub.unsubscribe(listener, topic)
            except Exception:
                log.exception(
                    "Impossible de désabonner %r du topic %s",
                    listener,
                    topic,
                )
        self._subscriptions = ()

        # Désinitialisation AUI si l'implémentation le fournit.
        manager = getattr(self, "manager", None)
        if manager is not None:
            for method_name in ("UnInit", "uninit", "shutdown"):
                method = getattr(manager, method_name, None)
                if callable(method):
                    try:
                        method()
                    except Exception:
                        log.exception(
                            "Impossible de désinitialiser le gestionnaire AUI"
                        )
                    break

    # TkinterApplication._finish_qui() possède déjà une pile de nettoyage qui arrête notamment :
    #
    # le fichier de tâches ;
    # le contrôleur de rappels ;
    # le contrôleur d’inactivité ;
    # l’autosave ;
    # l’import/export automatique ;
    # Bonjour, s’il est enregistré ;
    # le gestionnaire de session.
    #
    # Il ne faut donc pas arrêter ces services deux fois depuis MainWindow.onClose().
    def onClose(self, explicit_quit=False, event=None, *, force=False):
        """Ferme la fenêtre après validation.

        Seule la croix peut réduire la fenêtre.

        Une fermeture normale peut être transformée en iconification lorsque
        hidewhenclosed est activé. Dans ce cas, aucune ressource applicative
        ne doit être arrêtée.
        """
        # Attention : ne pas arrêter le contrôleur self._idleController
        # lors d'une simple réduction ou d'un masquage de la fenêtre.
        # Il doit continuer à surveiller les efforts.
        if self._closing:
            log.debug("MainWindow.onClose : Fermeture déjà en cours, demande ignorée.")
            return False
        self._closing = True
        try:
            # Une fermeture demandée par la croix peut simplement masquer la
            # fenêtre. Ce chemin ne doit arrêter aucun contrôleur.
            # if not (explicit_quit or self.__shutdown) and self.settings.getboolean("window", "hidewhenclosed"):
            if (
                    not explicit_quit
                    and not self.__shutdown
                    and self.settings.getboolean(
                "window",
                "hidewhenclosed"
                )
            ):
                log.debug(
                    "Fermeture transformée en iconification "
                    "car hidewhenclosed est activé"
                )
                self.parent.iconify()
                return False

            # Les éditeurs doivent être validés avant toute fermeture de
            # l'application ou du fichier.
            if not self.closeEditors():
                log.debug("MainWindow.onClose : Fermeture refusée par un éditeur.")
                return False
            if self._quit_application is not None:
                # TkinterApplication._finish_quit() effectue le nettoyage
                # global et appelle ensuite la destruction de la racine.
                if not self._quit_application(force=force):
                    return False
                else:
                    # Chemin utilisé lorsque MainWindow est créée sans
                    # TkinterApplication.
                    if not self.iocontroller.close(force=force):
                        return False

                self.saveSettings()
                self.settings.save()
                # elif not self._quit_application(force=force):
                #     return False
                self._cleanup_window_resources()
                self.parent.destroy()
                return True
        except Exception:
            log.exception("MainWindow.onClose : Échec de la fermeture de Task Coach")
            return False
        finally:
            self._closing = False

    def show(self):
        """Rend la fenêtre principale accessible depuis le bureau, visible et active."""
        try:
            self.parent.deiconify()
            self.parent.lift()
            self.parent.focus_force()
        except tk.TclError:
            log.debug(
                "Impossible de restaurer la fenêtre principale",
                exc_info=True,
            )
        finally:
            self._is_hidden_when_iconified = False

    def onIconify(self, event=None):
        """Garde la fenêtre accessible en l'absence d'icône de notification.

        Masque la fenêtre lorsqu'elle esr réellement iconifiée.
        """
        # if event is None or event.widget is self.parent:
        #     log.debug("État de la fenêtre %s", self.parent.state())
        if event is not None and event.widget is not self.parent:
            return

        try:
            state = self.parent.state()
        except tk.TclError:
            return

        if state != "iconic":
            return

        try:
            hide_when_iconified = self.settings.getboolean(
                "window",
                "hidewheniconized",
            )
        except Exception:
            log.exception("Impossible de lire window.hidewheniconized")
            hide_when_iconified = False
        # if (
        #     self.parent.state() == "iconic"
        #     and self.settings.getboolean("window", "hidewheniconized")
        # ):
        if hide_when_iconified:
            log.debug(
                "Fenêtre iconifiée, application de hidewheniconized"
            )
            self.parent.withdraw()
            self._is_hidden_when_iconified = True
        else:
            self._is_hidden_when_iconified = False
        # La méthode restore réaffichera la fenêtre avec deiconify() via show().

    # def restore(self,event=None):
    #     """Méthode pour réafficher la fenêtre"""
    #     self.show()

    def restore(self, event=None):
        """Réaffiche la fenêtre sans imposer un état propre à Windows.

        Restaure la fenêtre principale depuis le tray ou le bureau.
        """
        maximized = self.settings.getboolean("window", "maximized")
        self.show()
        if not maximized:
            return
        if maximized:
            try:
                self.parent.state("zoomed")
            except tk.TclError:
                try:
                    self.parent.attributes("-zoomed", True)
                except tk.TclError:
                    log.debug("Maximisation indisponible sur ce bureau.")

    def onResize(self, event=None):
        """Mémorise la dernière taille utile, sans programmer de rappel Tk."""
        if event is not None and event.widget is not self.parent:
            return
        size = (event.width, event.height) if event is not None else (
            self.parent.winfo_width(), self.parent.winfo_height())
        if min(size) > 1:
            self._last_size = size

    def showStatusBar(self, value: bool = True) -> None:
        """Affiche ou masque la barre d’état en préservant sa grille."""
        log.debug(
            "MainWindow.showStatusBar : Affichage de la barre de statut : %s :",
            value
        )
        if self.status_bar is None:
            return

        if value:
            self.status_bar.grid()
        else:
            self.status_bar.grid_remove()
        log.info("MainWindow.showStatusBar : Barre de statut affichée (%s) !", value)

    def createToolBarUICommands(self):
        """Construit les commandes de la barre principale dans leur ordre par défaut."""
        log.info("MainWindow.createToolBarUICommands: Création des commandes UI de la barre d'outils :")

        uiCommands = [
            uicommand.FileOpen(iocontroller=self.iocontroller),
            uicommand.FileSave(iocontroller=self.iocontroller),
            uicommand.FileMergeDiskChanges(iocontroller=self.iocontroller),
            uicommand.Print(viewer=self.viewer_container, settings=self.settings),
            None,
            uicommand.EditUndo(),
            uicommand.EditRedo(),
        ]

        uiCommands.extend([
            None,
            uicommand.EffortStartButton(taskList=self.taskFile.tasks()),
            uicommand.EffortStop(
                viewer=self.viewer_container,
                effortList=self.taskFile.efforts(),
                taskList=self.taskFile.tasks(),
            ),
        ])

        log.info("MainWindow.createToolBarUICommands: création des commandes UI de la barre d'outils terminé !")
        log.debug("MainWindow.createToolBarUICommands: retourne les commandes UI : %s",
                  uiCommands)
        return uiCommands

    def setToolbarPosition(self, side):
        """Déplace la barre principale et mémorise le côté choisi par la poignée."""
        if side not in ("top", "bottom"):
            raise ValueError(f"Position de barre d'outils invalide : {side!r}")
        self.settings.settext("view", "toolbarposition", side)
        self._onToolbarPositionChanged(side)

    def _onToolbarPositionChanged(self, value):
        """Applique la préférence (menu, démarrage ou poignée) sans reconstruction."""
        if value not in ("top", "bottom"):
            log.warning("Invalid toolbar position %r; using top", value)
            value = "top"
        if value != self._toolbar_side:
            self._toolbar_side = value
            self._place_toolbar()

    def getToolBarPerspective(self):
        """
        Retourne la perspective actuelle de la barre d'outils.

        C'est-à-dire l'organisation des boutons et des commandes dans la barre d'outils.

        Returns:
            str: La perspective de la barre d'outils.
        """
        log.info(
            "MainWindow.getToolBarPerspective: Récupération de la perspective de la barre d'outils."
        )
        return self.settings.get("view", "toolbarperspective")  # C'est dans defaults.py, ligne 44.

    def saveToolBarPerspective(self, perspective):
        """
        Sauvegarde la perspective de la barre d'outils.

        Args:
            perspective (str): La perspective à sauvegarder.
        """
        log.info(
            "MainWindow.saveToolBarPerspective: Sauvegarde de la perspective de la barre d'outils %s.", perspective
        )
        self.settings.set("view", "toolbarperspective", perspective)

    def showToolBar(self, value) -> None:
        """Remplace la barre principale selon la taille choisie, ou la masque."""
        log.info(f"MainWindow.showToolBar : Affichage de la barre d'outils (%s) :",
                  value)

        if self.toolbar is not None:
            if self.toolbar.winfo_exists():
                self.toolbar.destroy()

            self.toolbar = None

        if not value:
            return
        if value is True:
            value = (22, 22)
        elif isinstance(value, int):
            value = (value, value)
        elif isinstance(value, list):
            value = tuple(value)

        if value:
            self.toolbar = toolbarttk.MainToolBar(
                self._main_layout,
                self,
                self.settings,
                size=value
            )

            self.toolbar.SetGripperVisible(True)

            self._place_toolbar()

        log.info("MainWindow.showToolBar : Barre d'outils affichée (%s) !",
                 value)

    def onCloseToolBar(self, event=None) -> None:
        """Mémorise le masquage de la barre principale."""
        log.info("MainWindow.onCloseToolBar : Fermeture de la barre d'outils.")
        try:
            self.settings.setvalue("view", "toolbar", None)
        except Exception as e:
            log.exception("MainWindow.onCloseToolBar : Erreur : %s",
                          e, exc_info=True)
        log.info("MainWindow.onCloseToolBar : Barre d'outils fermée !")

    def _place_toolbar(self):
        """Place la barre au-dessus ou au-dessous de la zone AUI."""
        if self.toolbar is None:
            return

        self.toolbar.grid_forget()

        positions = {
            "top": {
                "row": 0,
                "column": 0,
                "columnspan": 3,
                "sticky": "ew",
            },
            "bottom": {
                "row": 2,
                "column": 0,
                "columnspan": 3,
                "sticky": "ew",
            },
        }

        position = positions.get(
            self._toolbar_side,
            positions["top"],
        )

        self.toolbar.grid(**position)

    def advanceSelection(self, forward) -> None:
        """
        Fait avancer la sélection des tâches dans les visionneuses.

        Args:
            forward (bool): Si True, avance vers l'élément suivant.
                            Si False, recule vers l'élément précédent.
        """
        log.debug(f"MainWindow.advanceSelection: Avance la sélection (forward: {forward})")
        self.viewer_container.advanceSelection(forward)

    def viewerCount(self):
        """Compte aussi les vues masquées."""
        return len(self.viewer_container)

    def OnPowerState(self, state: int) -> None:
        """
        Gère les changements d'état d'alimentation.

        Envoie un message via le système de publication/souscription (pubsub) pour signaler un changement d'état d'alimentation.

        Cette méthode est déclenchée lorsqu'un changement d'état d'alimentation (mise sous tension ou hors tension) est détecté.
        Elle envoie un message "powermgt.on" ou "powermgt.off" via pubsub pour notifier les autres composants du système.

        Args:
            state: L'état de l'alimentation.
        """
        from taskcoachlib.powermgt import PowerStateMixin
        if state == PowerStateMixin.POWERON:
            pub.sendMessage("powermgt.on")
        else:
            pub.sendMessage("powermgt.off")

    def createIPhoneProgressFrame(self):
        """Crée la vue de progression sur le thread Tk."""
        return IPhoneSyncFrame(self.parent, self.settings)

    def getIPhoneSyncType(self, guid):
        """Retourne le code historique 0, 1, 2 ou 3 (annulation)."""
        if guid and guid == self.taskFile.guid():
            return 0
        dialog = tk.Toplevel(self.parent)
        dialog.title(_("Synchronization type"))
        dialog.transient(self.parent)
        result = 3

        def choose(code):
            nonlocal result
            result = code
            dialog.destroy()

        ttk.Label(dialog, text=_("Choose which data to keep. The other copy will be replaced.")).pack(padx=12, pady=10)
        for code, label in ((1, _("Refresh from desktop")), (2, _("Refresh from device")), (3, _("Cancel"))):
            button = ttk.Button(dialog, text=label, command=lambda c=code: choose(c))
            button.pack(fill="x", padx=12, pady=4)
        button.focus_set()
        dialog.bind("<Escape>", lambda event: choose(3))
        dialog.grab_set()
        dialog.wait_window()
        return result

    def notifyIPhoneProtocolFailed(self):
        """Signale une incompatibilité de protocole."""
        messagebox.showerror(_("Error"), _("iPhone/iPod synchronization failed."), parent=self.parent)

    def clearTasks(self) -> None:
        """Efface toutes les tâches actuellement affichées.

        Cette méthode est souvent utilisée lors de la fermeture d'un fichier ou avant l'ouverture d'un nouveau fichier de tâches.
        """
        log.info("MainWindow.clearTasks : Effacement de toutes les tâches :")
        self.taskFile.clear(False)
        log.info("MainWindow.clearTasks : Toutes les tâches ont été effacées !")

    def restoreTasks(self, categories, tasks) -> None:
        """
        Restaure les catégories et tâches dans le fichier de tâches.

        Cette méthode efface d'abord les tâches et catégories actuelles,
        puis ajoute celles fournies en paramètre.

        Args:
            categories: Liste des catégories à restaurer.
            tasks: Liste des tâches à restaurer.
        """
        log.info(f"MainWindow.restoreTasks : Restauration de {len(categories)} catégories et {len(tasks)} tâches du fichier de tâches.")
        self.taskFile.clear(False)
        self.taskFile.categories().extend(categories)
        self.taskFile.tasks().extend(tasks)
        log.info("MainWindow.restoreTasks : %s catégories et %s tâches restaurés du ficher de tâches %s !",
                 len(categories), len(tasks), self.taskFile)

    def addIPhoneCategory(self, category) -> None:
        """Ajoute une catégorie synchronisée depuis un iPhone.

        Args:
            category (Category): La catégorie à ajouter."""
        log.info(f"Catégorie iPhone ajoutée : {category}")
        self.taskFile.categories().append(category)

    def removeIPhoneCategory(self, category) -> None:
        """Supprime une catégorie synchronisée avec un iPhone.

        Args:
            category (Category): La catégorie à supprimer."""
        log.info(f"MainWindow.removeIPhoneCategory : Catégorie iPhone supprimée : {category}")
        self.taskFile.categories().remove(category)

    def modifyIPhoneCategory(self, category, name) -> None:
        """Modifie le nom d'une catégorie synchronisée depuis un iPhone.

        Args:
            category (Category): La catégorie à modifier.
            name (str): Le nouveau nom de la catégorie."""
        log.info(f"Catégorie {category} iPhone modifiée, nouveau nom : {name}")
        category.setSubject(name)

    def addIPhoneTask(self, task, categories) -> None:
        """Ajoute une tâche synchronisée depuis un iPhone.

        Args:
            task (Task): La tâche à ajouter.
            categories (list): Les catégories à associer à la tâche.
        """
        log.info(f"Tâche iPhone {task} ajoutée avec {len(categories)} catégories")
        self.taskFile.tasks().append(task)
        for category in categories:
            task.addCategory(category)
            category.addCategorizable(task)

    def removeIPhoneTask(self, task) -> None:
        """Supprime une tâche synchronisée depuis un iPhone.

        Args :
            task (Task) : La tâche à supprimer."""
        log.info(f"Tâche iPhone supprimée : {task}")
        self.taskFile.tasks().remove(task)

    def addIPhoneEffort(self, task, effort) -> None:
        """Ajoute un effort à une tâche synchronisée depuis un iPhone.

        Args :
            task (Task) : La tâche à laquelle l'effort est ajouté.
            effort (Effort) : L'effort à ajouter."""
        log.info(f"Effort iPhone {effort} ajouté à la tâche {task}")
        if task is not None:
            task.addEffort(effort)

    def modifyIPhoneEffort(self, effort, subject, started, ended) -> None:
        """Modifie un effort synchronisé depuis un iPhone.

        Args :
            effort (Effort) : L'effort à modifier.
            subject (str) : Le sujet (nom) de l'effort.
            started (datetime) : La date et l'heure de début de l'effort.
            ended (datetime) : La date et l'heure de fin de l'effort.
        """
        log.info(f"MainWindow.modifyIPhoneEffort: Effort iPhone {effort} modifié")
        effort.setSubject(subject)
        effort.setStart(started)
        effort.setStop(ended)

    def modifyIPhoneTask(self, task, subject, description, plannedStartDateTime,
                         dueDateTime, completionDateTime, reminderDateTime,
                         recurrence, priority, categories) -> None:
        """Modifie une tâche synchronisée depuis un iPhone.

        Args :
            task (Task) : La tâche à modifier.
            subject (str) : Le sujet (nom) de la tâche.
            description (str) : La description de la tâche.
            plannedStartDateTime (datetime) : La date de début planifiée.
            dueDateTime (datetime) : La date d'échéance.
            completionDateTime (datetime) : La date de complétion de la tâche.
            reminderDateTime (datetime) : La date du rappel.
            recurrence (Recurrence) : La récurrence de la tâche.
            priority (int) : La priorité de la tâche.
            categories (set) : Ensemble des catégories à associer à la tâche.
        """
        log.info(f"Tâche iPhone modifiée : {task}")
        task.setSubject(subject)  # Modifie le sujet de la tâche.
        task.setDescription(description)  # Modifie la description.
        task.setPlannedStartDateTime(plannedStartDateTime)  # Modifie la date de début planifiée.
        task.setDueDateTime(dueDateTime)  # Modifie la date d'échéance.
        task.setCompletionDateTime(completionDateTime)  # Modifie la date de complétion.
        task.setReminder(reminderDateTime)  # Modifie la date du rappel.
        task.setRecurrence(recurrence)  # Modifie la récurrence.
        task.setPriority(priority)  # Modifie la priorité.

        if categories is not None:
            categories = set(categories)
            for toRemove in set(task.categories()) - categories:
                task.removeCategory(toRemove)
                toRemove.removeCategorizable(task)

            for toAdd in categories - set(task.categories()):
                task.addCategory(toAdd)
                toAdd.addCategorizable(task)
