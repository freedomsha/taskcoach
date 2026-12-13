# -*- coding: utf-8 -*-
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

    License: GNU General Public License (GPL) v3 or later.
    Description: Cette classe définit la fenêtre principale de l'application pour Task Coach.
    Imports: Various libraries like tkinter, PIL, and taskcoachlib modules.


Module mainwindow.py - Fenêtre principale de Task Coach.

Ce module définit la fenêtre principale de l'application Task Coach.
Il gère l'interface graphique, la gestion des événements,
ainsi que des fonctionnalités telles que la gestion de la barre d'outils, de la barre de statut, et des visionneuses de tâches.

Classes :
    - MainWindow : Classe principale représentant la fenêtre de l'application.

Fonctionnalités clés :

    Initialisation :
        Hérite de tkinter.Frame.
        Initialise les variables membres telles que iocontroller, taskFile, les paramètres et les indicateurs d'état sale et d'arrêt.
        # Lie les événements de fenêtre.
        Crée des composants de fenêtre tels que les visionneuses, la barre d'état, la barre de menus et le contrôleur de rappel.
        # Définit la fenêtre titre basé sur le nom de fichier et l'état sale.
        Met à jour le titre de la fenêtre racine en fonction du nom du fichier et de l'état sale.
    Gestion des fenêtres :
        Fournit des méthodes pour afficher/masquer la barre d'outils et la barre d'état.
        # Gère les événements comme la fermeture de la fenêtre, l'iconification et le redimensionnement.
    Interaction avec la visionneuse :
        Fournit des méthodes pour faire avancer la sélection et obtenir le nombre de spectateurs.
    Gestion de l'alimentation :
        Répond à l'état d'alimentation et envoie des notifications.
    Synchronisation iPhone :
        Crée un cadre de progression pour la synchronisation iPhone.
        Définit les méthodes de gestion des types de synchronisation iPhone, des échecs de protocole et de la modification/ajout/suppression de tâches et de catégories.
"""

# La conversion de mainwindow.py de wxPython à tkinter est une tâche complexe
# en raison des différences fondamentales entre les deux frameworks GUI,
# en particulier la gestion des mises en page (AUI),
# des événements et des composants spécifiques.
# Le fichier mainwindow.py s'appuie fortement sur des classes et
# des comportements spécifiques à wxPython provenant de taskcoachlib.
#
# Une conversion directe et fonctionnelle de l'ensemble du fichier n'est pas possible
# sans une réécriture significative des modules taskcoachlib dépendants
# (comme viewer, toolbar, menu, status, etc.) pour qu'ils fonctionnent avec tkinter.
#
# Cependant, je peux vous fournir une conversion conceptuelle de la structure
# de base de MainWindow vers tkinter, en remplaçant les éléments wxPython
# par leurs équivalents tkinter et en utilisant des placeholders
# pour les fonctionnalités complexes qui nécessiteraient une réimplémentation complète des dépendances.
#
# Voici les principales adaptations :
#
#     wx.Frame et AuiManagedFrameWithDynamicCenterPane sont remplacés par tkinter.Tk.
#     tkinter utilise un modèle de gestion de géométrie différent (pack, grid, place)
#     et n'a pas d'équivalent direct à AUI qui est converti.
#     Pour une application complexe comme Task Coach, cela nécessite
#     une refonte majeure de la mise en page.
#
#     La gestion des événements wx.EVT_CLOSE, wx.EVT_ICONIZE, wx.EVT_SIZE est
#     remplacée par les méthodes de protocole de fenêtre et les bind de tkinter.
#
#     Les barres d'état (wx.StatusBar) et les barres de menus (wx.MenuBar, wx.Menu)
#     sont remplacées par tkinter.Label (ou Frame) et tkinter.Menu.
#
#     Les appels à wx.ArtProvider et wx.MessageBox sont remplacés par
#     des équivalents Pillow (PIL.ImageTk.PhotoImage) et tkinter.messagebox.
#
#     Les dépendances taskcoachlib : C'est le plus grand défi.
#     Des modules comme viewer, toolbar, uicommand, remindercontroller,
#     windowdimensionstracker, iphone sont très probablement écrits
#     spécifiquement pour wxPython.
#     Pour que cette conversion soit pleinement fonctionnelle,
#     ces modules sontnt également convertis ou réimplémentés pour tkinter.
#
#
# Explication des changements et limitations :
#
#     Héritage de tk.Tk : La classe MainWindow hérite maintenant directement de tkinter.Tk,
#     la classe de base pour la fenêtre principale d'une application tkinter.
#     MainWindow hérite désormais de tk.Frame et prend le parent (tk.Tk) en argument dans son constructeur.
#
#     Initialisation :
#
#         super().__init__() initialise la fenêtre tkinter.
#         Le constructeur de MainWindow accepte maintenant un argument parent
#         qui est la fenêtre tk.Tk racine.
#
#         Les appels aux méthodes de fenêtre (comme title, geometry, protocol,
#         iconphoto et bind) ont été déplacés dans le bloc
#         if __name__ == "__main__": et sont appliqués à l'objet root,
#         qui est une instance de tk.Tk.
#         sont déplacés dans tkapplication.py.
#         self.title() définit le titre de la fenêtre.
#
#         self.geometry("800x600") définit une taille par défaut.
#
#         self.protocol("WM_DELETE_WINDOW", self.onClose) gère l'événement de fermeture de la fenêtre.
#
#         self.bind("<Unmap>", self.onIconify) gère la minimisation de la fenêtre
#         (l'événement <Unmap> est déclenché sur X11 lorsque la fenêtre est iconifiée).
#
#         self.bind("<Configure>", self.onResize) gère le redimensionnement.
#
#     Gestion des composants UI :
#
#         Barre de statut (_create_status_bar) : Etait remplacée par un tk.Label
#         packé en bas de la fenêtre. Maintenant, elle peut être gérée par
#         AUI version tkinter.
#
#         Barre de menus (__create_menu_bar) : Remplacée par un tk.Menu
#         configuré via self.config(menu=self.menu_bar).
#
#         Conteneur de visionneuses (_create_viewer_container) : La complexité
#         de la gestion des multiples vues et de leur disposition (AUI) est abstraite.
#
#         Barre d'outils (showToolBar) : La logique de AuiPaneInfo est complètement converti pour tkinter.
#
#     Gestion des événements :
#
#         onClose, onIconify, onResize sont adaptés pour les événements tkinter.
#         La logique de la méthode onClose est modifiée pour qu'elle
#         appelle self.parent.destroy() ou self.parent.withdraw(),
#         car c'est la fenêtre racine qui doit être fermée ou cachée,
#         et non le Frame. TODO : Attention pour la fermeture !
#
#         event.Skip() n'est pas utilisé dans tkinter de la même manière que dans wxPython.
#         Pour onClose, self.destroy() ferme la fenêtre, et self.withdraw() la cache.
#
#         De même, la méthode __setTitle a été modifiée pour définir le titre
#         de la fenêtre racine (self.parent.title(...))
#         au lieu d'essayer de le faire sur le Frame lui-même.
#
#     Dépendances taskcoachlib :
#
#         Toutes les classes de taskcoachlib (comme IOController, Settings,
#         ViewerContainer, ArtProvider, UICommand, etc.)
#         sont convertis pour tkinter pour que le code
#         de MainWindow puisse s'exécuter sans erreur.
#
#         Pour une application fonctionnelle, chaque module de taskcoachlib est
#         réécrit ou adapté pour tkinter, ce qui est une tâche considérable.
#
#     wx.CallAfter : Ce mécanisme de wxPython pour différer l'exécution
#     d'une fonction sur le thread principal de l'UI est généralement
#     remplacé par widget.after() dans tkinter, mais dans de nombreux cas,
#     il n'est plus nécessaire si la logique de disposition est gérée différemment.
#
#     AUI (wx.lib.agw.aui) : Le gestionnaire de mise en page AUI est une
#     fonctionnalité majeure de wxPython
#     qui n'a pas d'équivalent direct dans tkinter.
#     La gestion des "panes" (volets) et des "perspectives"
#     (__restore_perspective, __save_perspective) est donc complètement
#     converti vers tkinter.
#
# Cette conversion vous donne une base tkinter pour MainWindow,
# mais elle met en évidence l'ampleur du travail de réécriture nécessaire
# pour adapter une application wxPython complexe à tkinter.


import logging
import tkinter as tk
from tkinter import ttk, messagebox

from taskcoachlib import application, meta, operating_system
from taskcoachlib.config.settings import Settings
from taskcoachlib.guitk import (
    artprovidertk,
    # idlecontrollertk,
    iocontrollertk,
    remindercontrollertk,
    statustk,
    toolbarttk,
    # viewer, !!! viewer crée une boucle infinie d'import avec dialog.editor
    windowdimensionstrackertk,
)
from taskcoachlib.guitk.viewer import containertk, factorytk
from taskcoachlib.guitk import menutk
from taskcoachlib.guitk.uicommand import uicommandtk as uicommand
from taskcoachlib.guitk.dialog.editor import Editor
# from taskcoachlib.guitk.newidtk import IdProvider  # ? wx.newid n'a pas d'équivalent !
# from taskcoachlib.thirdparty.aui2 import AUI_DOCK_BOTTOM
from taskcoachlib.widgetstk import framettk
from taskcoachlib.i18n import _
from pubsub import pub

# Importation des constantes AUI pour Tkinter
from taskcoachlib.thirdparty.tk3rdparty.aui_ttk import aui_tk_constants as aui
from taskcoachlib.thirdparty.tk3rdparty.aui_ttk.aui_tk_constants import AUI_DOCK_BOTTOM
# from aui import AUI_DOCK_BOTTOM

log = logging.getLogger(__name__)


class MainWindow(framettk.AuiManagedFrameWithDynamicCenterPane):
    """
    Classe représentant le cadre/la fenêtre/frame principale de Task Coach pour Tkinter.

    Cette classe gère l'interface utilisateur de l'application,
    y compris les barres d'outils, les menus, la gestion des tâches,
    la synchronisation avec des dispositifs externes comme l'iPhone, et bien plus encore.

    Attributs :
        iocontroller : Contrôleur d'entrée/sortie pour les fichiers.
        taskFile : Fichier de tâches en cours.
        settings : Paramètres utilisateur.
        viewer_container : Conteneur des visionneuses de tâches.
        reminderController : Gère les rappels de tâches.
        bonjourRegister : Service Bonjour pour la synchronisation iPhone.
        bonjourAcceptor : Accepte les connexions iPhone.
    """

    def __init__(self, parent, iocontroller, taskFile, settings: Settings, *args, **kwargs):
        """
        Initialise la fenêtre principale de Task Coach avec les paramètres fournis.

        Cette méthode configure les variables membres, lie les événements, crée les composants de la fenêtre,
        et restaure la perspective de la fenêtre depuis les paramètres.

        Args:
            parent (tk.Tk): Fenêtre racine Tkinter. Classe parente contenant MainWindow.
            iocontroller (IOController): Contrôleur d'entrée/sortie pour gérer les fichiers.
            taskFile (TaskFile): Fichier de tâches à manipuler, contenant les tâches, catégories et efforts.
            settings (Settings): Paramètres utilisateur à appliquer à la fenêtre principale.
            *args, **kwargs: Arguments supplémentaires pour la fenêtre.

        Attributs :
            __filename (str) : Nom du fichier de tâches actuellement ouvert (None par défaut).
            __dirty (bool) : Indicateur indiquant si le fichier a été modifié sans être sauvegardé (initialisé à False).
            __shutdown (bool) : Indicateur indiquant si l'application est en cours d'arrêt (initialisé à False).
            bonjourRegister : Service Bonjour pour la synchronisation avec un iPhone (None par défaut).
            bonjourAcceptor : Accepte les connexions Bonjour pour la synchronisation (None par défaut).

        Composants créés :
            - Barre d'état (status bar).
            - Barre de menus (menu bar).
            - Visionneuses (pour afficher les tâches, catégories, etc.).
            - Composants pour le suivi des rappels de tâches.

        Méthodes appelées :
            - `_create_window_components` : Crée les composants de la fenêtre (barres d'outils, barre d'état, etc.).
            - `__init_window_components` : Initialise les composants supplémentaires après leur création.
            - `__init_window` : Restaure la perspective de la fenêtre à partir des paramètres sauvegardés.
            - `__register_for_window_component_changes` : S'enregistre pour les événements de changement de composants de la fenêtre.
            - `checkXFCE4` : Vérifie si le gestionnaire de fenêtres XFCE4 est utilisé pour afficher un avertissement.

        Liens d'événements :
            - EVT_CLOSE : Lie la fermeture de la fenêtre à la méthode `onClose`.
            - EVT_ICONIZE : Gère la minimisation de la fenêtre avec `onIconify`.
            - EVT_SIZE : Gère le redimensionnement de la fenêtre avec `onResize`.
        """
        log.info("Début d'initialisation de MainWindow (Tkinter)")
        log.debug(
            f"avec parent={parent}, iocontroller={iocontroller}, taskFile={taskFile}, settings={settings}, *args={args} et **kwargs={kwargs}."
        )
        self.__splash = kwargs.pop("splash", None)

        # Initialisation de la classe de base
        super().__init__(master=parent, title=meta.name, **kwargs)

        # Attributs
        self.parent = parent
        # The root is a Tk widget, MainWindow is the application controller.
        self.parent._taskcoach_mainwindow = self
        self.iocontroller = iocontroller
        self.taskFile = taskFile
        self.settings = settings
        self.__filename = None
        self.__dirty = False
        self.__shutdown = False
        self.bonjourRegister = None
        self.bonjourAcceptor = None
        self._handling_resize = False
        self._is_hidden_when_iconized = False
        self._last_size = None

        # Initialisation du tracker de dimensions de fenêtre
        self.__dimensions_tracker = windowdimensionstrackertk.WindowDimensionsTracker(
            self.parent, self.settings
        )

        # Initialisation des composants
        # Création des composants de la fenêtre (Les viewer, la barre de statut,
        # la barre de menu, les barres d'outils, et le contrôleur de rappel.)
        self._create_window_components()
        self.__init_window_components()

        try:
            self.__init_window()
        except Exception as e:
            log.exception(f"Problème avec __init_window() : {e}", exc_info=True)

        # Enregistrement pour les changements de composants
        self.__register_for_window_component_changes()

        # # Initialisation du contrôleur d'inactivité
        # # Contrôleur d'inactivité utilisé pour suivre les efforts sur les tâches. :
        # log.debug(
        #     "MainWindow: Initialise le contrôleur d'inactivité pour le suivi des efforts"
        # )
        # self._idleController = idlecontrollertk.IdleController(
        #     self.parent, self.settings, self.taskFile.efforts()
        # )

        # Vérification XFCE4
        self.parent.after(100, self.checkXFCE4)

        # Bind des événements de fenêtre
        self.parent.protocol("WM_DELETE_WINDOW", self.onClose)
        self.parent.bind("<Configure>", self.onResize)
        self.parent.bind("<Unmap>", self.onIconify)

        log.info("MainWindow : ✅ Initialisé avec succès !")

    def _create_window_components(self) -> None:
        """
        Crée et initialise les différents composants de la fenêtre,
        comme les visionneuses, les barres d'outils, les barres de statut,
        la barre de menu, le contrôleur de rappel et les autres éléments de
        l'interface graphique.
        """
        log.info("MainWindow._create_window_components : création des composants :")

        # Création du conteneur pour les visionneuses
        self._create_viewer_container()

        # Ajout des viewers
        factorytk.addViewers(self.viewer_container, self.taskFile, self.settings)

        # Création de la barre de statut
        self._create_status_bar()

        # Création de la barre de menu
        self.__create_menu_bar()

        # Création du contrôleur de rappel
        self.__create_reminder_controller()

        # Appel componentsCreated
        self.viewer_container.componentsCreated()

        self.parent.update_idletasks()
        self.manager.Update()
        self.parent.update_idletasks()

        # test:
        # for pane_name in ("viewer_container", "status_bar", "toolbar"):
        #     #  Le diagnostic ne doit plus chercher le pane viewer_container.
        #     #  Utilise plutôt les noms des viewers enregistrés :
        pane_names = [
            viewer.settingsSection()
            for viewer in self.viewer_container
        ]
        # pane_names.extend(("status_bar", "toolbar"))
        # Ces composants ne sont plus des panneaux AUI.

        for pane_name in pane_names:
            pane = self.manager.GetPane(pane_name)

            if pane.IsOk():
                window = pane.window
                log.warning(
                    "pane=%s, shown=%s, manager=%s, mapped=%s, size=%sx%s",
                    pane_name,
                    pane.IsShown(),
                    window.winfo_manager(),
                    window.winfo_ismapped(),
                    window.winfo_width(),
                    window.winfo_height(),
                )

        log.info("MainWindow._create_window_components : terminé !")

    def _create_viewer_container(self) -> None:
        """
        Crée le contrôleur des viewers, sans en faire un pane AUI.

        Crée le conteneur pour les visionneuses (tâches, notes, etc.) dans la fenêtre principale.

        Ce conteneur gère l'affichage et l'organisation des différentes visionneuses.
        """
        log.info("MainWindow._create_viewer_container : création du conteneur :")
        self.viewer_container = containertk.ViewerContainer(
            self.manager.pane_parent,
            self.settings,
            manager=self.manager,
            viewer_parent=self.manager.pane_parent,
        )

        # self.parent.update_idletasks()  # Prématuré

        log.debug(
            "viewer_container: manager=%s, mapped=%s, requested=%sx%s, actual=%sx%s",
            self.viewer_container.winfo_manager(),
            self.viewer_container.winfo_ismapped(),
            self.viewer_container.winfo_reqwidth(),
            self.viewer_container.winfo_reqheight(),
            self.viewer_container.winfo_width(),
            self.viewer_container.winfo_height(),
        )
        # # Ajout du conteneur au manager AUI qui gère les panneaux
        # self.addPane(
        #     self.viewer_container,
        #     caption=_("Tasks"),
        #     name="viewer_container",
        #     floating=False
        # )
        # pane = self.manager.GetPane("viewer_container")

        # log.debug(
        #     "viewer_container pane: ok=%s, shown=%s, floating=%s, "
        #     "min=%s, best=%s, window=%s",
        #     pane.IsOk(),
        #     pane.IsShown(),
        #     pane.IsFloating(),
        #     pane.min_size,
        #     pane.best_size,
        #     pane.window,
        # )
        # # Forcer la visibilité du panneau et actualiser AUI
        # if pane.IsOk():
        #     pane.Show(True)
        #     pane.MinSize((200, 200))
        #     pane.BestSize((200, 200))

        # self.manager.Update()  # Prématuré

        log.info(
            "MainWindow._create_viewer_container : conteneur créé, "
            "mapped=%s, size=%sx%s",
            self.viewer_container.winfo_ismapped(),
            self.viewer_container.winfo_width(),
            self.viewer_container.winfo_height(),
        )
        log.info("MainWindow._create_viewer_container : conteneur %s créé !", self.viewer_container)

    def _create_status_bar(self) -> None:
        """
        Crée et associe une barre de statut à la fenêtre principale.

        La barre d'état occupe toute la largeur de la fenêtre
        principale et conserve sa hauteur naturelle.
        Cette méthode importe le module `statustk`
        et utilise la classe `StatusBar`
        pour initialiser la barre de statut.
        La barre de statut est associée à la fenêtre principale
        et est utilisée pour afficher des messages d'état,
        des informations sur les tâches, etc.

        Modules importés :
            taskcoachlib.gui.status : Fournit la classe `StatusBar` pour gérer la barre de statut.

        Actions :
            - La barre de statut est créée en passant la fenêtre principale (`self`) et les visionneuses (`self.viewer`).
            - La barre de statut est ensuite associée à la fenêtre principale à l'aide de `SetStatusBar`.
        """
        log.info("MainWindow._create_status_bar : Création de la barre de statut :")
        self.status_bar = statustk.StatusBar(
            # self.manager.pane_parent,
            self._main_layout,
            self.viewer_container,
        )

        # Ajout de la barre de statut au manager AUI
        # self.addPane(
        #     self.status_bar,
        #     caption=_("Status"),
        #     name="status_bar",
        #     floating=False,
        #     dock_direction=AUI_DOCK_BOTTOM,
        # )  # Plus nécessaire de passer par addPane().
        self.status_bar.grid(
            row=3,
            column=0,
            columnspan=3,
            sticky="ew",
        )
        log.info("MainWindow._create_status_bar : Terminé, barre de statut créée !")

    def __create_menu_bar(self) -> None:
        """
        Crée et associe la barre de menus à la fenêtre principale.

        Cette méthode importe le module `menutk` et utilise la classe `MainMenu` pour
        initialiser la barre de menus. La barre de menus contient les différentes options
        du menu principal (Fichier, Édition, Voir, etc.) et est associée à la fenêtre principale.

        Modules importés :
            taskcoachlib.gui.menutk : Fournit la classe `MainMenu` pour gérer la barre de menus.

        Actions :
            - La barre de menus est créée en passant la fenêtre principale (`self`), les paramètres (`self.settings`),
              le contrôleur d'entrées/sorties (`self.iocontroller`), les visionneuses (`self.viewer`), et le fichier de tâches (`self.taskFile`).
            - La barre de menus est ensuite associée à la fenêtre principale à l'aide de `SetMenuBar`.
        """
        # Tkinter utilise self.config(menu=...) pour la barre de menus
        # Tkinter utilise self.parent.config(menu=...) pour la barre de menus de la fenêtre racine

        log.info("MainWindow.__create_menu_bar : Création de la barre de menus")

        # Création du menu principal
        # self.menu_bar = menu.MainMenu(
        #     parent=self.parent,
        #     parent_window=self.parent,
        #     settings=self.settings,
        #     iocontroller=self.iocontroller,
        #     viewerContainer=self.viewer_container,
        #     taskFile=self.taskFile,
        # )
        self.menu_bar = menutk.MainMenu(
            # self.parent, self.parent, self.settings, self.iocontroller,
            self.parent, self.parent, self.settings, self.iocontroller,
            self.viewer_container, self.taskFile
        )

        # Configuration du menu pour la fenêtre racine
        self.parent.config(menu=self.menu_bar)
        log.info(
            "MainWindow.__create_menu_bar: Barre de menus créée et associée à la fenêtre racine !"
        )

    def __create_reminder_controller(self) -> None:
        """
        Crée et initialise le contrôleur de rappels pour la gestion des tâches et des efforts.

        Cette méthode initialise un contrôleur de rappels (`ReminderController`), qui est
        utilisé pour gérer les rappels associés aux tâches et aux efforts de l'application. Le
        contrôleur surveille les tâches et les efforts et envoie des notifications à l'utilisateur
        lorsque des rappels sont définis.

        Modules utilisés :
            remindercontrollertk.ReminderControllerTk : Classe utilisée pour gérer les rappels dans Task Coach.

        Actions :
            - Le contrôleur de rappels est initialisé avec la fenêtre principale (`self`), la liste des tâches (`self.taskFile.tasks()`),
              la liste des efforts (`self.taskFile.efforts()`), et les paramètres utilisateur (`self.settings`).
            - Le contrôleur est ensuite assigné à l'attribut `reminderController` de la fenêtre principale.
        """
        log.info("MainWindow.__create_reminder_controller : Crée et initialise le contrôleur de rappels pour la gestion des tâches et des efforts.")
        self.reminderController = remindercontrollertk.ReminderControllerTk(
            self, self.taskFile.tasks(), self.taskFile.efforts(), self.settings
        )
        log.info("MainWindow.__create_reminder_controller : contrôleur de rappel créé !")

    def addPane(self, page, caption, name, floating: bool = False, dock_direction=None) -> None:
        """
        Ajoute un volet (pane) à la fenêtre principale.

        Args:
            page : Le volet à ajouter. window tk.Widget.
            caption (str) : Le titre du volet.
            name (str) : Nom unique du volet.
            floating (bool) : Indique si le volet doit être flottant.
            dock_direction : Direction d'ancrage du volet, si elle est imposée.
        """
        # Tkinter n'a pas de concept direct de "panes" comme AUI.
        log.info("MainWindow.addPane: Ajout du volet %s à la fenêtre principale.", caption)
        log.debug("MainWindow.addPane: le volet page=%s flottant(%s), au nom de %s à la position %s.",
                  page,
                  floating,
                  name,
                  dock_direction,
                  )
        # # Les fenêtres flottantes ne sont pas possibles sur wayland !
        # # TODO : A remettre si nécessaire !
        # # if operating_system.isWayland():
        # #     floating = False
        #
        # if not hasattr(page, 'settingsSection'):
        #     # Si le page n'a pas de méthode settingsSection, utiliser le name
        #     page.settingsSection = lambda: name
        #
        # name = page.settingsSection()
        pane_name = name or page.settingsSection()
        # Ajout du volet au manager AUI (de framettk)
        super().addPane(
            page,
            caption,
            # name,
            pane_name,
            floating=floating,
            dock_direction=dock_direction,
        )
        log.info("MainWindow.addPane: Volet %s ajouté à la fenêtre principale !", caption)

    def __init_window(self):
        """
        Initialise la fenêtre principale de Task Coach en définissant la disposition des composants
        et en appliquant les paramètres d'affichage sauvegardés.
        """
        log.info("MainWindow._init_window : Initialisation de la fenêtre principale")

        # Définition du nom du fichier de tâches
        self.__filename = self.taskFile.filename()
        self.__setTitle()

        # Définition de l'icône
        try:
            # Essayer d'obtenir une icône de taille appropriée
            icon = artprovidertk.getIcon("taskcoach", (16, 16))
            if icon:
                self.parent.iconphoto(False, icon)
                # Garder une référence pour éviter le garbage collection
                self._icon_ref = icon
            else:
                # Essayer avec d'autres noms possibles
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

        # Message de bienvenue
        self.displayMessage(
            _("Welcome to %(name)s version %(version)s")
            % {"name": meta.name, "version": meta.version},
            pane=0,
        )

        log.info("MainWindow._init_window : Fenêtre principale initialisée !")

    def __init_window_components(self):
        """Applique les réglages et restaure les visualiseurs.

        Initialise les composants principaux de la fenêtre (barre d'outils, barre d'état)
        et restaure la perspective de la fenêtre.

        Cette méthode affiche ou masque la barre d'outils et la barre d'état
        selon les paramètres utilisateur. Elle utilise `wx.CallAfter`
        pour éviter un problème où la barre d'état s'affiche en haut de la fenêtre
        lorsque celle-ci est initialement cachée, puis montrée.
        Enfin, elle appelle `__restore_perspective` pour restaurer la
        disposition des panneaux à partir des paramètres sauvegardés.

        Actions :
            - Affiche ou masque la barre d'outils en fonction du paramètre
              "toolbar" des réglages utilisateur.
            - Affiche ou masque la barre d'état en fonction du paramètre
              "statusbar" des réglages utilisateur.
            - Restaure la disposition des panneaux de la fenêtre en appelant
              `__restore_perspective`.
        """
        log.info(
            "MainWindow.__init_window_components: ✅ Initialisation des composants principaux de la fenêtre et restauration de la perspective de la fenêtre :"
        )
        # Restore the independent toolbar position before creating its widget.
        self._onToolbarPositionChanged(self.settings.get("view", "toolbarposition"))
        # Affichage de la barre d'outils
        self.showToolBar(
            self.settings.getvalue("view", "toolbar")
        )

        # Affichage de la barre de statut
        # self.parent.after(100, lambda: self.showStatusBar(  # after(100, ... n'est plus nécessaire.
        self.showStatusBar(
            self.settings.getboolean("view", "statusbar")
        )
        # )

        # Restauration de la perspective
        self.__restore_perspective()

        # # Réinitialisation de la position de la toolbar
        # self.parent.after(100, self._resetToolbarPosition)
        log.info(
            "MainWindow.__init_window_components: ✅ Initialisation des composants principaux de la fenêtre terminée et perspective de la fenêtre restaurée !"
        )

    def __restore_perspective(self):
        """
        Restaure la disposition des panneaux AUITkinter de la fenêtre (perspective)
        à partir des paramètres sauvegardés.

        Cette méthode tente de restaurer la perspective (disposition des panneaux) à partir du fichier de configuration. Elle vérifie également
        si le nombre de visionneuses diffère entre la perspective actuelle et les réglages. Si c'est le cas, elle utilise une perspective par défaut.
        Si la restauration échoue, un message d'erreur est affiché à l'utilisateur, et la perspective par défaut est utilisée.

        La perspective est lue dans les paramètres, puis transmise au
        gestionnaire AUI Tkinter. Si elle est absente, incompatible ou
        impossible à restaurer, la disposition initiale est conservée
        autant que possible.

        La méthode rend ensuite les panneaux visibles, actualise leurs
        titres et met à jour leur disposition.

        Actions :
            - Charge la perspective à partir du paramètre "view" -> "perspective" des réglages utilisateur.
            - Vérifie si le nombre de visionneuses correspond entre la perspective et les réglages, sinon réinitialise la perspective.
            - Si une erreur se produit lors du chargement de la perspective, elle affiche un message d'erreur et charge une perspective par défaut.
            - Rend visible tous les panneaux et actualise leurs titres pour correspondre aux traductions actuelles.

        Exceptions :
            - Affiche une boîte de dialogue d'erreur si la restauration de la perspective échoue.

        Notes :
            - Empêche l'apparition de "panneaux zombies" en s'assurant que tous les panneaux sont visibles.
            - Met à jour les titres des panneaux pour refléter la traduction correcte en cas de changement de langue.

        Returns:
            bool: True si la perspective a été restaurée, False sinon.
        """
        # Tkinter n'a pas de "perspective" AUI. Cette logique a été réimplémentée.
        log.info("MainWindow.__restore_perspective : Restauration de la perspective:")

        # perspective = self.settings.get("view", "perspective")
        perspective = self.settings.get("view", "perspective").strip()

        # ne vérifie la cohérence du nombre de visualiseurs que si une perspective existe réellement.
        # if not perspective:
        if not perspective or perspective == "layout2|":
            # TODO : Il faudra examiner ultérieurement le comportement
            #  de la sauvegarde lorsqu'un panneau est retiré
            #  ou lorsque le gestionnaire AUI est désinitialisé.
            #
            # Ton journal indique que la perspective était vide au démarrage
            # de cette session, mais il ne permet pas d'établir à lui seul
            # pourquoi elle avait été enregistrée ainsi.
            log.info(
                "Aucune perspective enregistrée : "
                "conservation de la disposition initiale."
            )

            self.manager.Update()
            return
        # TODO : à réintégrer une fois que tous les viewers seront réintégrés :
        # # Vérification des différences de nombre de viewers
        # try:
        #     for viewer_type in factorytk.viewerTypes():
        #         if self.__perspective_and_settings_viewer_count_differ(viewer_type):
        #             perspective = ""
        #             log.warning(
        #                 "__restore_perspective : Incompatibilité entre la perspective et les viewers"
        #             )
        #             break
        # except Exception as e:
        #     log.warning(f"Erreur lors de la vérification des viewers : {e}")
        #     perspective = ""
        restored = self.manager.LoadPerspective(perspective)

        if not restored:
            log.warning(
                "Perspective non reconnue : "
                "conservation de la disposition initiale."
            )
        else:
            log.debug(
                "Perspective AUI restaurée : %s",
                perspective,
            )

        try:
            self.manager.LoadPerspective(perspective)
        except ValueError as reason:
            log.error(f"__restore_perspective : Erreur : {reason}", exc_info=True)
            if self.__splash:
                self.__splash.destroy()
            tk.messagebox.showerror(
                _("%s settings error") % meta.name,
                _("Couldn't restore the pane layout from TaskCoach.ini:\n") + str(reason) +
                _("\n\nThe default pane layout will be used.\n")
            )
            self.manager.LoadPerspective("")

        # Sur Wayland, forcer tous les panneaux flottants à s'ancrer
        # TODO : à essayer avec tkinter ! Sinon remettre ces lignes
        # if operating_system.isWayland():
        #     try:
        #         for pane in self.manager.GetAllPanes():
        #             if pane.IsFloating():
        #                 pane.Dock()
        #     except Exception as e:
        #         log.warning(f"Erreur Wayland : {e}")

        # S'assurer que tous les panneaux sont visibles
        try:
            for pane in self.manager.GetAllPanes():
                # if pane.name == "toolbar" and pane.IsDocked():
                #     pane.Top().Position(0)
                # if not pane.IsShown():
                #     # Forcer tous les panneaux à être visibles après le chargement de la perspective.
                #     # TODO : Justement, il faut forcer leur affichage lors de leurs réintroduction dans le code !
                #     pane.Show()
                if hasattr(pane.window, "title"):
                    pane.Caption(pane.window.title())
                # if pane.name == "toolbar":
                #     # Récupère la hauteur demandée par le widget Tkinter.
                #     # best_size = pane.window.winfo_height()
                #     best_size = pane.window.winfo_reqheight()
                #     pane.MinSize((-1, best_size))
        except Exception as e:
            log.warning(f"Erreur lors de la mise à jour des panneaux : {e}")

        self.manager.Update()
        log.info("MainWindow.__restore_perspective : perspective restaurée !")

    # def __restore_perspective(self):
    #     log.debug("__restore_perspective : restauration désactivée pour diagnostic")
    #     return

    def __perspective_and_settings_viewer_count_differ(self, viewer_type):
        """
        Vérifie si le nombre de visionneuses dans la perspective actuelle
        diffère de celui sauvegardé.

        Args:
            viewer_type (str): Le type de visionneuse à vérifier.

        Returns :
            (bool) : True si le nombre de visionneuses diffère, sinon False.
        """
        log.info("MainWindow.__perspective_and_settings_viewer_count_differ : vérification du nombre de visionneuses.")
        # Cette logique est spécifique à AUI.
        # Dans Tkinter, cela dépendrait de votre gestionnaire de layout.
        perspective = self.settings.get("view", "perspective")
        # extraire le nombre de viewers du type viewer_type dans la perspective
        perspective_viewer_count = perspective.count(f"name={viewer_type}")
        # obtenir le nombre de viewers du type viewer_type dans les paramètres
        settings_viewer_count = self.settings.getint("view", f"{viewer_type}count")
        log.debug(
            "MainWindow.__perspective_and_settings_viewer_count_differ:"
            " perspective_viewer_count=%s, settings_viewer_count=%s, perspective=%s !",
            perspective_viewer_count, settings_viewer_count, perspective,
        )
        return perspective_viewer_count != settings_viewer_count

    def __register_for_window_component_changes(self):
        """
        S'enregistre pour recevoir des notifications de changement de
        composants de fenêtre, comme les barres d'outils et les barres de statut.

        Cela permet de mettre à jour l'affichage des composants en fonction des événements de l'application.
        """
        log.info("MainWindow.__register_for_window_component_changes: enregistrement aux notifications :")
        pub.subscribe(self.__onFilenameChanged, "taskfile.filenameChanged")
        pub.subscribe(self.__onDirtyChanged, "taskfile.dirty")
        pub.subscribe(self.__onDirtyChanged, "taskfile.clean")
        pub.subscribe(self.showStatusBar, "settings.view.statusbar")
        pub.subscribe(self.showToolBar, "settings.view.toolbar")
        pub.subscribe(self._onToolbarPositionChanged, "settings.view.toolbarposition")
        log.info(
            "MainWindow.__register_for_window_component_changes: ✅ Enregistrement effectué "
            "pour recevoir des notifications de changement de composants de fenêtre, "
            "comme les barres d'outils et les barres de statut !"
        )

    def __onFilenameChanged(self, filename):
        """Gère les changements de nom de fichier.

        Met à jour le titre de la fenêtre en conséquence.

        Args :
            filename (str) : Nom du fichier.
        """
        log.info("MainWindow.__onFilenameChanged : Changement de nom pour %s.", filename)
        self.__filename = filename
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
        # Met à jour l'état interne selon l'état "dirty" du fichier de tâches.
        self.__dirty = taskFile.isDirty()
        # Met à jour le titre de la fenêtre pour refléter cet état.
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
        # self.title(the_title)  # Définit le titre de la fenêtre principale Tkinter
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
            # self.status_bar.SetStatusText(message, pane)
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
        """Enregistre le nombre de visionneuses pour chaque type."""
        log.info(
            "MainWindow.__save_viewer_counts: Sauvegarde du nombre de visionneuses/viewers."
        )
        # Logique spécifique à AUI/wxPython réimplémentée pour Tkinter.
        try:
            for viewer_type in factorytk.viewerTypes():
                # for viewer_type in factorytk.supportedViewerClasses():
                if hasattr(self, 'viewer_container'):
                    count = len([v for v in self.viewer_container if v.__class__.__name__.lower() == viewer_type])
                else:
                    count = 0
                self.settings.set("view", viewer_type + "count", str(count))
                log.debug("MainWindow.__save_viewer_count : sauvegarde %s visionneuses de type %s dans 'view.%scount'.",
                          count, viewer_type, viewer_type)
        except Exception as e:
            log.exception("Erreur lors de l'enregistrement des comptes de viewers : %s", e)
        log.info(
            "MainWindow.__save_viewer_counts: Enregistrement du nombre visionneuses/viewers terminé !"
        )

    def __save_perspective(self):
        """Sauvegarde la perspective actuelle de la fenêtre.

        Soit la disposition native des panneaux AUI Tkinter,
        c'est-à-dire l'organisation des différents volets et composants
        (barre d'outils, visionneuses, etc.)."""
        # Sauvegarder :
        # - La liste des viewers ouverts
        # - Leur taille, position, etc. (si applicable)
        log.info("MainWindow.__save_perspective: Sauvegarde la perspective AUITkinter.")
        # # # Logique spécifique à AUI/wxPython à réimplémenter pour Tkinter.
        # # # Récupérer la liste des viewers ouverts
        # # # Récupérer le viewer actif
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
        """Sauvegarde la position et la taille actuelles de la fenêtre.

        Sauvegarder la position et la taille actuelles de la fenêtre principale
        dans les paramètres de l'application.
        Cela permet de restaurer la fenêtre à la même position lors de la prochaine ouverture.
        """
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

    def closeEditors(self) -> None:
        """Ferme tous les éditeurs ouverts dans la fenêtre principale."""
        log.info("MainWindow.closeEditors : Fermeture des éditeurs :")
        # Dans Tkinter, vous devriez garder une liste des Toplevels (éditeurs) ouverts
        # et les détruire ici.
        try:
            # Pour Tkinter, il faut parcourir toutes les fenêtres enfants
            for child in self.parent.winfo_children():
                if isinstance(child, Editor):
                    # child.Close()
                    child.quit()
        except Exception as e:
            log.exception(f"MainWindow.closeEditors : Erreur : {e}")
        log.info("MainWindow.closeEditors : Tous les éditeurs doivent être fermés !")

    def checkXFCE4(self):
        """
        Vérifie si l'utilisateur utilise le gestionnaire de fenêtres XFCE4.
        """
        log.info("MainWindow : Vérification de l'utilisation de XFCE4")
        if operating_system.isGTK():
            # À implémenter si nécessaire
            pass

    def setShutdownInProgress(self) -> None:
        """Indique que le processus d'arrêt de l'application est en cours."""
        log.info("MainWindow.setShutdownInProgress : Arrêt de l'application en cours :")
        self.__shutdown = True

    def onClose(self):
        """
        Ferme proprement et détruit la fenêtre principale ainsi que l'application.
        """
        log.info("MainWindow.onClose : Fermeture de la fenêtre :")

        if getattr(self, "_closing", False):
            return

        self._closing = True

        try:
            # app_instance = application.tkapplication.TkinterApplication.getInstance()
            # # Appel avant hidewhenclosed ! :
            # # should_quit = app_instance.quitApplication(force=True)  # Risque de fermer un fichier sans nom sans l'enregistrer !
            # should_quit = app_instance.quitApplication(force=False)
            should_hide = self.settings.getboolean(
                "window",
                "hidewhenclosed",
            )

            # if not should_quit:
            #     self._closing = False
            #     return
            #
            # # self.__save_perspective()
            # # self.__save_position()
            # # # self.closeEditors()
            # # try:
            # #     if self.parent.winfo_exists():
            # #         self.closeEditors()
            # # except tk.TclError:
            # #     pass

            if should_hide and not self.__shutdown:
                log.debug("MainWindow.onClose : Fenêtre masquée (hidewhenclosed)")
                if self.parent.winfo_exists():
                    self.parent.withdraw()
                # self._closing = False
                return

            app_instance = application.tkapplication.TkinterApplication.getInstance()
            if app_instance is not None:
                # should_quit = app_instance.quitApplication(force=True)
                should_quit = app_instance.quitApplication(force=False)
            else:
                should_quit = True

            if not should_quit:
                return

            # La méthode quitApplication() appelle déjà self.OnQuit() et self.taskFile.close().
            # Il faut donc éviter de refaire ces opérations après quitApplication().
            # if should_quit or self.__shutdown:
            #     log.debug("MainWindow.onClose: Quitter l'application")
            #     # self.taskFile.stop()
            #     try:
            #         self.taskFile.stop()
            #     except Exception:
            #         log.exception("Erreur pendant l'arrêt de TaskFile")
            #     # self._idleController.stop()
            #     # self.parent.destroy()
            #     try:
            #         if self.parent.winfo_exists():
            #             self.parent.destroy()
            #     except tk.TclError:
            #         pass
            # elif should_hide:
            #     log.debug("MainWindow.onClose: Fenêtre cachée")
            #     self.parent.withdraw()
            # else:
            #     log.debug("MainWindow.onClose: Fermeture par défaut")
            #     self.__save_perspective()
            #     self.__save_position()
            #     self.saveSettings()
            #     # self.taskFile.stop()
            #     try:
            #         self.taskFile.stop()
            #     except Exception:
            #         log.exception("Erreur pendant l'arrêt de TaskFile")
            #     # self._idleController.stop()
            #     # self.parent.destroy()
            #     try:
            #         if self.parent.winfo_exists():
            #             self.parent.destroy()
            #     except tk.TclError:
            #         pass
            if self.parent.winfo_exists():
                self.parent.destroy()
        except tk.TclError:
            # La fenêtre a déjà été détruite.
            pass
        except Exception as e:
            log.exception(f"MainWindow.onClose : Erreur pendant la fermeture : {e}")
        finally:
            self._closing = False

        # self._idleController.stop()
        # # Sécuriser le contrôleur d'inactivité
        # idle_controller = getattr(self, "_idleController", None)
        #
        # if idle_controller is not None:
        #     idle_controller.stop()
        log.info("MainWindow.onClose: Fenêtre principale fermée !")

    def show(self):
        """Affiche la fenêtre."""
        self.parent.deiconify()
        # # Pour test :
        # self.viewer_container.pack(
        #     side=tk.TOP,
        #     fill=tk.BOTH,
        #     expand=True,
        # )
        self.parent.lift()

    def onIconify(self, event=None):
        """
        Gère la minimisation de la fenêtre princpale.
        """
        if event is not None and event.widget is not self.parent:
            # La disparition d'un visualiseur ne signifie pas que la fenêtre principale a été minimisée.
            return
        log.info("MainWindow.onIconify : minimisation de la fenêtre principale :")
        try:
            if self.parent.state() == "iconic":
                if self.settings.getboolean("window", "hidewheniconized"):
                    self.parent.withdraw()
                    log.debug("MainWindow.onIconify: Fenêtre iconifiée et cachée")
                    self._is_hidden_when_iconized = True
                else:
                    self._is_hidden_when_iconized = False
            else:
                self._is_hidden_when_iconized = False
        except Exception as e:
            log.warning(f"Erreur dans onIconify : {e}")
        log.info("MainWindow.onIconify : Fenêtre principale minimisée !")

    def onResize(self, event=None):
        """
        Gère le redimensionnement de la fenêtre.

        Enregistre les véritables changements de taille
        de la fenêtre principale.
        """
        if event is not None and event.widget is not self.parent:
            return
        if self._handling_resize:
            return

        self._handling_resize = True
        new_width = self.parent.winfo_width()
        new_height = self.parent.winfo_height()
        new_size = (new_width, new_height)

        if min(new_size) <= 1:
            setattr(self, "_handling_resize", False)
            return

        if new_size == self._last_size:
            setattr(self, "_handling_resize", False)
            return

        self.parent.after(10, lambda: setattr(self, "_handling_resize", False))

        # self._last_size = new_size
        log.debug("MainWindow.onResize: Fenêtre redimensionnée à {new_width:%s}x{new_height:%s}", new_width, new_height)

        # # Mise à jour du lastSize pour éviter les redimensionnements répétés
        # if not hasattr(self, "_lastSize"):
        #     self._last_size = (new_width, new_height)

        if (new_width, new_height) != self._last_size:
            self._last_size = (new_width, new_height)
            log.info(f"MainWindow.onResize: Nouvelle taille enregistrée: {new_width}x{new_height}")

        # # Mise à jour du manager AUI
        # self.manager.Update()  # Inutile
        # Les PanedWindow, grid() et le Canvas gèrent déjà leur redimensionnement.
        # AuiManager.Update() doit principalement appliquer les changements
        # d'état et de disposition des panneaux.

    def showStatusBar(self, value: bool = True) -> None:
        """
        Affiche ou masque la barre de statut.

        grid_remove() conserve les paramètres de placement
        pour permettre une restauration ultérieure.

        Args:
            value (bool): True pour afficher, False pour masquer.
        """
        log.debug(
            "MainWindow.showStatusBar : Affichage de la barre de statut : %s :",
            value
        )
        if self.status_bar is None:
            return

        # # if hasattr(self, 'status_bar') and self.status_bar:
        # #     # Pour Tkinter, on utilise pack_forget ou pack
        # #     if value:
        # #         self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        # #     else:
        # #         self.status_bar.pack_forget()
        # pane = self.manager.GetPane("status_bar")
        #
        # if not pane.IsOk():
        #     log.warning(
        #         "MainWindow.showStatusBar : pane status_bar introuvable"
        #     )
        #     return
        #
        if value:
            self.status_bar.grid()
        else:
            self.status_bar.grid_remove()
        # pane.Show(bool(value))
        # self.manager.Update()
        # self.parent.update_idletasks()
        log.info("MainWindow.showStatusBar : Barre de statut affichée (%s) !", value)

    def createToolBarUICommands(self):
        """
        Crée les commandes UI à afficher dans la barre d'outils.

        Commandes d'interface utilisateur à mettre sur la barre d'outils de cette fenêtre.

        Returns:
            list: Une liste d'instances de commandes UI.
        """
        # La méthode createToolBarUICommands dans MainWindow
        # crée la liste des commandes UI qui doivent apparaître dans la barre d'outils.
        # La méthode appendToToolBar dans la classe UICommand
        # (dans base_uicommandtk.py) est responsable de la création du bouton Tkinter
        # pour chaque commande et de son ajout à la barre d'outils.
        # Il faut s'assurer que self.toolbar est correctement défini
        # et que le bouton est bien packé.
        log.info("MainWindow.createToolBarUICommands: Création des commandes UI de la barre d'outils :")

        # Cette liste est manuellement construite et peut contenir :
        #     - des instances de UICommand comme FileOpen, EditUndo, etc.
        #     - None pour indiquer un séparateur.
        #     - 1 pour un espace extensible.
        # Appelée par gui.toolbar.ToolBar.uiCommands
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
        # Retourne explicitement une liste d’instances de UICommand
        return uiCommands

    def setToolbarPosition(self, side):
        """Déplace la barre principale et mémorise le côté choisi par la poignée."""
        if side not in ("top", "bottom"):
            raise ValueError(f"Position de barre d'outils invalide : {side!r}")
        self.settings.settext("view", "toolbarposition", side)
        # Idempotent even before PubSub registration or if the value is unchanged.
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
        # def showToolBar(self, show: bool | int | tuple = True) -> None:
        """
        Affiche, cache ou reconstruit la barre d'outils.

        La barre d'outils est indépendante des panneaux AUI.
        Elle conserve sa hauteur naturelle et ne possède
        aucun séparateur redimensionnable.

        Cette méthode permet de gérer l'affichage de la barre d'outils dans la fenêtre principale de l'application.
        Si une barre d'outils existe déjà, elle est détachée et supprimée avant d'en créer une nouvelle si nécessaire.
        La nouvelle barre d'outils est alors ajoutée à la fenêtre selon les paramètres spécifiés, notamment sa position
        et son comportement de redockage.
        Cette méthode est responsable de la création et de l'affichage de la barre d'outils.
        Elle doit être appelée avec la valeur True pour afficher la barre.
        Elle vérifie d'abord si une barre d'outils existe déjà et,
        si c'est le cas, la détruit avant d'en créer une nouvelle.
        Elle crée une instance de toolbarttk.ToolBar
        et l'intègre dans la fenêtre principale en utilisant pack.
        Si la valeur est False, la barre d'outils est simplement masquée.

        Args:
            value: Taille des icônes ou valeur fausse pour
                masquer la barre d'outils.Si False, cache la barre.
                Sinon, affiche avec la taille spécifiée.

        Actions :
            1. Vérifie si une barre d'outils existe déjà :
               - Si oui, elle est détachée de la fenêtre et détruite.
            2. Si `value` est différent de `False`, une nouvelle barre d'outils est créée avec les paramètres actuels :
               - Elle est ajoutée au haut de la fenêtre (`Top()`).
               - Elle ne peut pas être redockée à gauche ou à droite.
               - La barre d'outils est configurée pour être détruite lors de sa fermeture.
            3. L'état de la fenêtre est mis à jour pour refléter les modifications.

        Notes :
            - `aui.AuiPaneInfo()` est utilisé pour configurer l'emplacement et le comportement de la barre d'outils.
            - `wx.CallAfter(bar.SetGripperVisible, False)` est utilisé pour masquer la poignée de redockage de la barre d'outils.

        Méthodes appelées :
            - `self.manager.GetPane("toolbar")` : Récupère le panneau de la barre d'outils actuelle.
            - `self.manager.DetachPane(pane)` : Détache un panneau de la fenêtre principale.
            - `bar.Destroy()` : Détruit la barre d'outils actuelle.
            - `self.manager.AddPane(pane, paneInfo)` : Ajoute un panneau à la fenêtre principale.
            - `self.manager.Update()` : Met à jour la disposition de la fenêtre après les modifications.
        """
        log.info(f"MainWindow.showToolBar : Affichage de la barre d'outils (%s) :",
                  value)

        # # Vérifier si une barre d'outils existe déjà
        # currentToolbar = self.manager.GetPane("toolbar")
        # if currentToolbar.IsOk():
        #     self.manager.DetachPane(currentToolbar.window)
        #     log.debug("MainWindow.showToolBar : Destruction de la barre d'outils actuelles %s.",
        #               currentToolbar)
        #     currentToolbar.window.destroy()

        # Supprimer l'ancienne barre avant une reconstruction.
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
            # Création de la nouvelle barre d'outils avec le nouveau parent
            # bar = toolbarttk.MainToolBar(
            self.toolbar = toolbarttk.MainToolBar(
                # self.manager.pane_parent,
                self._main_layout,
                self,
                self.settings,
                size=value
            )

            # # Ajout au manager AUI
            # self.addPane(
            #     bar,
            #     caption=_("Toolbar"),
            #     name="toolbar",
            #     floating=False,
            #     dock_direction=aui.AUI_DOCK_TOP,  # Mettre la toolbar en haut
            # )

            self.toolbar.SetGripperVisible(True)

            self._place_toolbar()

            # Masquer la poignée
            # self.parent.after(100, lambda: bar.SetGripperVisible(False))
            # log.debug("MainWindow.showToolBar : Barre d'outils à afficher : %s",
            #           bar)

        # self.manager.Update()
        # # # Second update()
        # self.parent.update_idletasks()
        # # self.manager.Update()
        log.info("MainWindow.showToolBar : Barre d'outils affichée (%s) !",
                 value)

    def onCloseToolBar(self, event=None) -> None:
        """
        Gère la fermeture de la barre d'outils.

        Si la barre d'outils est fermée, elle est masquée
        et les paramètres sont mis à jour.

        Args:
            event: L'événement de fermeture.
        """
        log.info("MainWindow.onCloseToolBar : Fermeture de la barre d'outils.")
        try:
            # Mettre à jour les paramètres
            self.settings.setvalue("view", "toolbar", None)
        except Exception as e:
            log.exception("MainWindow.onCloseToolBar : Erreur : %s",
                          e, exc_info=True)
        log.info("MainWindow.onCloseToolBar : Barre d'outils fermée !")

    def _place_toolbar(self):
        """Positionne la barre d'outils dans l'enveloppe fixe."""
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

    def _resetToolbarPosition(self):
        """Réinitialise la position de la toolbar."""
        log.info("MainWindow._resetToolbarPosition : réinitialisation de la position de la toolbar.")
        pane = self.manager.GetPane("toolbar")
        if not pane.IsOk() or pane.IsFloating():
            return

        direction = pane.dock_direction
        if direction not in (1, 2, 3, 4):  # top, right, bottom, left
            return

        if pane.dock_pos != 0:
            pane.Position(0)
            if direction in (1, 3):  # top/bottom
                pane.MinSize((self.parent.winfo_width(), -1))
            else:  # left/right
                pane.MinSize((-1, self.parent.winfo_height()))
            self.manager.Update()
        log.info("MainWindow._resetToolbarPosition : Toolbar %s repositionnée sur %s !",
                 pane, pane.dock_pos)

    def _onAuiRender(self, event):
        """Détecte le rendu AUI pour réinitialiser la position."""
        # Pour l'AUI Tkinter, on peut utiliser un système de tracking des actions
        # Cela dépend de l'implémentation spécifique de tk3rdparty.aui_ttk
        log.info("MainWindow._onAuiRender : Réinitialisation du rendu AUI :")
        try:
            action = getattr(self.manager, "_action", 0)
            prev_action = getattr(self, "_prev_manager_action", 0)

            # Détecter la transition de drag à idle
            if prev_action != 0 and action == 0:
                self.parent.after(100, self._resetToolbarPosition)

            # Détecter la transition floating->docked
            pane = self.manager.GetPane("toolbar")
            if pane.IsOk():
                was_floating = getattr(self, "_toolbar_was_floating", False)
                is_floating = pane.IsFloating()
                if was_floating and not is_floating:
                    self.parent.after(100, self._resetToolbarPosition)
                self._toolbar_was_floating = is_floating

            self._prev_manager_action = action
        except Exception as e:
            log.exception("MainWindow._onAuiRender : %s", e, exc_info=True)
        log.info("MainWindow._onAuiRender : Rendu AUI réinitialisé !")

    def advanceSelection(self, forward) -> None:
        """
        Fait avancer la sélection des tâches dans les visionneuses.

        Args:
            forward (bool): Si True, avance vers l'élément suivant.
                            Si False, recule vers l'élément précédent.
        """
        log.debug(f"MainWindow.advanceSelection: Avance la sélection (forward: {forward})")
        self.viewer_container.advanceSelection(forward)

    def viewerCount(self) -> int:
        """
        Retourne le nombre actuel de visionneuses actives.

        Returns:
            int: Le nombre de visionneuses.
        """
        # TODO : où l'utiliser ?
        log.debug(f"MainWindow.viewerCount: Retourne le nombre de viewers : {len(self.viewer_container)}.")
        log.debug("MainWindow.viewerCount: Sinon self.viewer_container.viewer_count=%s", self.viewer_container.viewer_count)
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
        # La logique de pubsub devrait être gérée indépendamment du framework GUI.
        if state == PowerStateMixin.POWERON:
            pub.sendMessage("powermgt.on")
        else:
            pub.sendMessage("powermgt.off")

    # Méthodes pour iPhone (à implémenter si nécessaire)
    def createIPhoneProgressFrame(self):
        """Crée une fenêtre de progression pour la synchronisation iPhone.

        Crée et retourne une fenêtre de progression pour la synchronisation avec un iPhone ou un iPod Touch.

        Cette méthode initialise une fenêtre de progression (`IPhoneSyncFrame`) utilisée pour afficher l'état de la synchronisation
        des tâches avec un appareil iPhone ou iPod Touch. Elle configure également l'icône de la fenêtre et son titre.

        Returns :
            IPhoneSyncFrame : La fenêtre de progression pour la synchronisation avec l'iPhone/iPod.
        """
        # À implémenter
        pass
        # log.debug(
        #     "MainWindow.createIPhoneProgressFrame: Création de la fenêtre de progression iPhone (mock)."
        # )
        # # Utilise MockIPhoneSyncFrame
        # return IPhoneSyncFrame(
        #     self.settings,
        #     _("iPhone/iPod"),
        #     # icon=artprovider.GetBitmap("taskcoach", "ART_FRAME_ICON", (16, 16)),  # Utilise MockArtProvider
        #     # utiliser artprovidertk.MockImage.GetBitmap() ou artprovidertk.IconProvider.getIcon() ?
        #     # icon=artprovidertk.MockImage.GetBitmap("taskcoach", "ART_FRAME_ICON", (16, 16)),  # Utilise ArtProviderTk
        #     icon=artprovidertk.ArtProviderTk.GetBitmap(
        #         "taskcoach", "ART_FRAME_ICON", (16, 16)
        #     ),  # Utilise ArtProviderTk
        #     parent=self,
        # )

    def getIPhoneSyncType(self, guid):
        """Détermine le type de synchronisation iPhone.

        Cette méthode compare l'identifiant unique (GUID) fourni avec celui du fichier de tâches actuel. Si les GUID correspondent,
        elle effectue une synchronisation bidirectionnelle (retourne `0`). Sinon, elle affiche une boîte de dialogue
        (`IPhoneSyncTypeDialog`) pour demander à l'utilisateur le type de synchronisation à utiliser.

        Args :
            guid (str) : L'identifiant unique (GUID) de l'appareil ou du fichier de tâches.

        Returns :
            (int) : 0 pour une synchronisation bidirectionnelle, ou une autre valeur en fonction du choix de l'utilisateur.
        """
        # À implémenter
        pass
        # log.debug(
        #     f"MainWindow.getIPhoneSyncType: Obtention du type de synchronisation iPhone pour GUID: {guid} (mock)."
        # )
        # if (
        #         guid == self.taskFile.filename()
        # ):  # Utilise le nom de fichier comme GUID factice
        #     return 0  # two-way. Synchronisation bidirectionnelle.
        # dlg = IPhoneSyncTypeDialog(self, _("Synchronization type"))
        # # dlg.ShowModal() # Tkinter utilise grab_set() pour les modales
        # dlg.grab_set()
        # self.wait_window(dlg)
        # return (
        #     dlg.value
        # )  # Retourne le type de synchronisation choisi par l'utilisateur.

    def notifyIPhoneProtocolFailed(self) -> None:
        """Affiche un message d'erreur pour l'échec du protocole iPhone.

        Affiche un message d'erreur si la négociation du protocole avec un appareil iPhone ou iPod échoue.

        Cette méthode est appelée lorsqu'un appareil iPhone ou iPod tente de se synchroniser avec le fichier de tâches actuel,
        mais que la négociation du protocole échoue. Un message d'erreur est affiché pour informer l'utilisateur et l'encourager
        à signaler un bogue.

        Notes :
            Cette situation ne devrait normalement jamais se produire, mais un message d'erreur est affiché par précaution.

        Actions :
            - Affiche une boîte de dialogue avec un message d'erreur.
        """
        # À implémenter
        pass
        # log.debug(
        #     "MainWindow.notifyIPhoneProtocolFailed: Notification d'échec du protocole iPhone (mock)."
        # )
        # messagebox.showerror(
        #     _("Error"),
        #     _(
        #         """An iPhone or iPod Touch device tried to synchronize with this\n"""
        #         """task file, but the protocol negotiation failed. Please file a\n"""
        #         """bug report."""
        #     ),
        # )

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
        # Ces listes sont étendues aux vraies listes de tâches/catégories
        # Ajouter les nouvelles catégories.
        self.taskFile.categories().extend(categories)
        # Ajouter les nouvelles tâches.
        self.taskFile.tasks().extend(tasks)
        log.info("MainWindow.restoreTasks : %s catégories et %s tâches restaurés du ficher de tâches %s !",
                 len(categories), len(tasks), self.taskFile)

    # Méthodes pour la gestion des catégories et tâches iPhone
    def addIPhoneCategory(self, category) -> None:
        """Ajoute une catégorie synchronisée depuis un iPhone.

        Args:
            category (Category): La catégorie à ajouter."""
        log.info(f"Catégorie iPhone ajoutée : {category}")
        # Ajoute la catégorie à la liste des catégories.
        self.taskFile.categories().append(category)

    def removeIPhoneCategory(self, category) -> None:
        """Supprime une catégorie synchronisée avec un iPhone.

        Args:
            category (Category): La catégorie à supprimer."""
        log.info(f"MainWindow.removeIPhoneCategory : Catégorie iPhone supprimée : {category}")
        # Supprime la catégorie de la liste.
        self.taskFile.categories().remove(category)

    def modifyIPhoneCategory(self, category, name) -> None:
        """Modifie le nom d'une catégorie synchronisée depuis un iPhone.

        Args:
            category (Category): La catégorie à modifier.
            name (str): Le nouveau nom de la catégorie."""
        log.info(f"Catégorie {category} iPhone modifiée, nouveau nom : {name}")
        # Modifie le sujet (nom) de la catégorie.
        category.setSubject(name)

    def addIPhoneTask(self, task, categories) -> None:
        """Ajoute une tâche synchronisée depuis un iPhone.

        Args:
            task (Task): La tâche à ajouter.
            categories (list): Les catégories à associer à la tâche.
        """
        log.info(f"Tâche iPhone {task} ajoutée avec {len(categories)} catégories")
        # Ajouter la tâche à la liste.
        self.taskFile.tasks().append(task)
        # Associer les catégories à la tâche.
        for category in categories:
            task.addCategory(category)
            category.addCategorizable(task)

    def removeIPhoneTask(self, task) -> None:
        """Supprime une tâche synchronisée depuis un iPhone.

        Args :
            task (Task) : La tâche à supprimer."""
        log.info(f"Tâche iPhone supprimée : {task}")
        # Supprimer la tâche de la liste.
        self.taskFile.tasks().remove(task)

    def addIPhoneEffort(self, task, effort) -> None:
        """Ajoute un effort à une tâche synchronisée depuis un iPhone.

        Args :
            task (Task) : La tâche à laquelle l'effort est ajouté.
            effort (Effort) : L'effort à ajouter."""
        log.info(f"Effort iPhone {effort} ajouté à la tâche {task}")
        if task is not None:
            # Ajoute l'effort à la tâche.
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
        # Modifie le sujet (nom) de l'effort.
        effort.setSubject(subject)
        # Modifie la date de début.
        effort.setStart(started)
        # Modifie la date de fin.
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
            for toRemove in task.categories() - categories:
                task.removeCategory(toRemove)
                toRemove.removeCategorizable(task)

            for toAdd in categories - task.categories():
                task.addCategory(toAdd)
                toAdd.addCategorizable(task)

    def restore(self, event=None) -> None:
        """
        Restaure la fenêtre principale à partir de la barre des tâches.
        """
        log.info("MainWindow.restore : réouvre la fenêtre principale depuis l'état minimisé :")
        if self.settings.getboolean("window", "maximized"):
            self.parent.state('zoomed')  # Pour Windows

        self.parent.deiconify()
        self.parent.lift()
        log.info("MainWindow.restore : Fenêtre principale réouverte !")


# # --- Exemple d'utilisation (pour tester la fenêtre Tkinter) ---
# if __name__ == "__main__":
#     # Configurez le logging pour voir les messages de débogage
#     logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
#
#     # Créez la fenêtre racine (root)
#     root = tk.Tk()
#     root.title(f"{meta.name} (Root Window)")
#     root.geometry("800x600")
#
#     # # Créez des instances factices pour les dépendances
#     # mock_iocontroller = MockIOController()
#     mock_iocontroller = iocontrollertk.IOController(root, mock_taskFile, "messageCallback", Settings)
#     # mock_taskfile = MockIOController()  # Utilisation de MockIOController comme mock pour TaskFile
#     mock_taskfile = mock_iocontroller  # Utilisation de MockIOController comme mock pour TaskFile
#     # mock_settings = MockSettings()
#     mock_settings = Settings()
#
#     # Créez et packez l'instance de MainWindow dans la fenêtre racine
#     # app = MainWindow(root, mock_iocontroller, mock_taskfile, mock_settings)
#     app = MainWindow(root, iocontroller, taskFile, settings)
#     # app.pack(fill=tk.BOTH, expand=True)
#     app.grid()
#
#     # Liez les événements de la fenêtre racine à l'instance de MainWindow
#     root.protocol("WM_DELETE_WINDOW", app.onClose)
#     root.bind("<Unmap>", app.onIconify)
#     root.bind("<Configure>", app.onResize)
#
#     # Définir l'icône de la fenêtre racine
#     root.iconphoto(False, artprovidertk.iconBundle("taskcoach"))
#
#     # Exécutez la boucle principale
#     root.mainloop()
# #     # Instanciez et exécutez la fenêtre principale
# #     app = MainWindow(mock_iocontroller, mock_taskfile, mock_settings)
# #     app.mainloop()
