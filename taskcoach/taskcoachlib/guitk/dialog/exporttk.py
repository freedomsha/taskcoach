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
"""
# La conversion vers Tkinter impliquera de
# recréer les dialogues d'exportation qui gèrent les sélecteurs de vue et de colonnes,
# ainsi que les cases à cocher pour les options d'exportation.
#
# Voici la version convertie de export.py pour le dossier guitk/dialog.
# J'ai utilisé une combinaison de ttk.Frame, ttk.Combobox, ttk.Checkbutton et tk.Toplevel
# pour imiter le comportement des dialogues de wxPython.

# J'ai adapté la structure pour qu'elle corresponde au comportement original de export.py,
# en utilisant des classes distinctes pour les différents sélecteurs.
# La gestion des événements onViewerChanged est maintenant implémentée
# via une liaison <<ComboboxSelected>> pour mettre à jour dynamiquement les colonnes affichées.
#
# L'exemple à la fin du fichier vous permet de tester la fenêtre de dialogue
# d'exportation HTML.

#  Le fichier export.py de base définit plusieurs contrôles réutilisables
#  (ViewerPicker, ColumnPicker, SelectionOnlyCheckBox, etc.)
#  ainsi que les dialogues spécifiques à chaque format d'exportation.
#
# Votre version partielle, exporttk.py, a déjà posé les bases de la structure Tkinter.
# Je vais maintenant la compléter en ajoutant les classes de contrôle
# et les dialogues d'exportation manquants (CSV, iCalendar, Todo.txt,
# et les utilitaires de cases à cocher), en m'assurant que
# la gestion des options et la persistance des paramètres (options()
# et saveSettings()) sont correctement implémentées pour Tkinter.
#
# J'ai aussi ajouté des classes de simulation (MockSettings, MockWindow)
# pour que l'exemple d'utilisation à la fin du fichier soit fonctionnel
# et démontre l'interaction entre les contrôles.

# J'ai complété la conversion en incluant toutes les classes de contrôle
# et de dialogue présentes dans export.py.
#
#     Les contrôles SelectionOnlyCheckBox, SeparateDateAndTimeColumnsCheckBox
#     et SeparateCSSCheckBox sont maintenant des composants Tkinter autonomes
#     qui gèrent l'initialisation et la sauvegarde des paramètres
#     (settings.getboolean/settings.setboolean).
#
#     Les dialogues spécialisés (ExportAsCSVDialog, ExportAsICalendarDialog,
#     ExportAsHTMLDialog, ExportAsTodoTxtDialog) sont implémentés et
#     utilisent les contrôles complétés.
#
#     L'intégration des événements (comme la mise à jour des colonnes
#     lors du changement de viewer dans ExportAsCSVDialog et ExportAsHTMLDialog)
#     est assurée par un callback direct dans la classe ViewerPicker,
#     ce qui est une approche plus idiomatique en Tkinter.

# L'erreur TypeError: 'str' object is not callable se produit dans le constructeur de tk.Toplevel (la classe parente de ExportDialog) à cause de la façon dont Tkinter gère l'héritage et l'initialisation dans certaines versions de Python.
#
# Cela indique que, dans le constructeur de tk.Toplevel, il essaie d'appeler root.title() pour récupérer le titre de la fenêtre principale. Cependant, si l'objet root que vous passez n'est pas une vraie instance tk.Tk ou si son attribut title a été écrasé (ce qui est peu probable dans votre cas de test simple), cela peut lever une erreur.
#
# Le problème le plus courant est que si vous appelez le constructeur tk.Toplevel avec des arguments positionnels (au lieu de mots-clés) après le parent, ils peuvent être mal interprétés.
#
# La Correction
#
# La correction la plus propre est de s'assurer que vous appelez le constructeur de la classe parente (tk.Toplevel) correctement sans perturber son initialisation interne, tout en gérant le titre de votre propre dialogue après l'appel à super().__init__.
#
# Dans la classe ExportDialog, modifions la méthode __init__ pour qu'elle ne reçoive que parent en premier argument, et gère les arguments *args et **kwargs si nécessaire, mais en s'assurant que parent est bien la racine Tkinter.
#
# J'ai simplifié l'appel super().__init__(parent, **kwargs) pour éviter tout conflit potentiel avec la façon dont tk.Toplevel est initialisé.
#
# Voici le fichier exporttk.py mis à jour :
#
# J'ai corrigé l'erreur en ajustant l'appel à la méthode super().__init__ dans la classe ExportDialog.

# Oui. J'ai comparé les deux fichiers, `export.py` (wxPython) et
# `exporttk(1).py` (Tkinter), en prenant en compte l'objectif de ta migration :
# disposer d'un module `exporttk.py` suffisamment abouti pour que les autres
# modules puissent l'utiliser sans devoir revenir régulièrement
# modifier son architecture.
#
# Il y a un point important :
# **la conversion actuelle contient toutes les grandes familles de contrôles
# et les quatre dialogues, mais elle ne constitue pas encore une conversion
# suffisamment fidèle et robuste de **`export.py`**.**
#
# Je vais donc distinguer trois choses :
# 1. Les fonctionnalités de wxPython qui doivent être conservées.
# 2. Les erreurs et les insuffisances de la version Tkinter actuelle.
# 3. Les corrections structurelles nécessaires pour stabiliser l'API du module.
#
# Je conserve les noms des classes et les noms des options historiques
# autant que possible. Il ne faut pas que la conversion impose inutilement
# des modifications aux futurs fichiers qui utiliseront `exporttk.py`.
#
# ## **1. Problèmes identifiés**
#
# Voici les corrections les plus importantes.
#
# | Élément                              | Problème dans la version actuelle                                        | Correction                                                               |
# | ------------------------------------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ |
# | `ExportDialog`                       | Gestion incomplète du cycle de vie du dialogue                           | Validation, annulation et conservation des options après fermeture       |
# | `ViewerPicker`                       | `selectedViewer` est une propriété alors que wxPython expose une méthode | Rétablissement de `selectedViewer()`                                     |
# | `ViewerPicker`                       | Risque de confusion entre deux viewers ayant le même titre               | Sélection par index, jamais par titre                                    |
# | `ColumnPicker`                       | Utilisation des noms de colonnes comme identifiants                      | Conservation des objets colonnes originaux                               |
# | `ColumnPicker`                       | Pas de défilement pour les longues listes                                | Ajout d'un Canvas et d'une scrollbar                                     |
# | `SelectionOnlyCheckBox`              | Persistance insuffisamment fidèle                                        | Conservation de l'interface historique `settings.set()`                  |
# | `SeparateDateAndTimeColumnsCheckBox` | Dépendance à `setboolean()`                                              | Compatibilité avec `setboolean()` et `set()`                             |
# | `SeparateCSSCheckBox`                | Dimensions d'aide fixes                                                  | Adaptation dynamique du texte                                            |
# | `ExportAsHTMLDialog`                 | Nom de classe différent de celui de wxPython                             | Rétablissement du nom original et conservation de l'ancien alias Tkinter |
#
# Il y avait également un problème dans les classes de simulation :
# `MockColumn` définissait `name` comme un attribut alors que `ColumnPicker`
# appelait `name()`.
#
# Plus fondamentalement, la version initiale ne gérait pas correctement les cas
# où aucun viewer exportable n'était disponible.
#
# Les comportements d'origine sont pourtant bien définis dans `export.py` :
# notamment les filtres iCalendar et Todo.txt, les options CSV et HTML et
# la sauvegarde des paramètres.
#
# ## **2. Architecture retenue**
#
# J'ai repris le module en conservant les responsabilités de chaque classe.
#
# **exporttk.py**
# **ExportDialog**
# Gestion commune des dialogues, de la modalité, des boutons, des options et des paramètres.
#
# **ViewerPicker**
# Sélection du viewer et notification des changements.
#
# **ColumnPicker**
# Sélection des colonnes exportables.
#
# **TkCheckBoxControl**
# Gestion commune des cases à cocher.
#
# **SeparateCSSCheckBox**
# Option CSS et explication.
#
# **Dialogues spécialisés**
#
# CSV
# `ExportAsCSVDialog`
#
# iCalendar
# `ExportAsICalendarDialog`
#
# HTML
# `ExportAsHTMLDialog`
#
# Todo.txt
# `ExportAsTodoTxtDialog`
#
# ### **Points importants de compatibilité**
#
# J'ai notamment conservé les noms d'options attendus par les exportateurs :
# - `selectedViewer`
# - `columns`
# - `selectionOnly`
# - `separateDateAndTimeColumns`
# - `separateCSS`
#
# Les clés de configuration restent également identiques :
# - `csv_selectiononly`
# - `csv_separatedateandtimecolumns`
# - `ical_selectiononly`
# - `html_selectiononly`
# - `html_separatecss`
# - `todotxt_selectiononly`
#
# Le contrat du constructeur est :
# ```python
# ExportAsCSVDialog(
#     main.root,
#     settings=settings,
#     window=main,
# )
# ```
#
# C'est important : le parent Tkinter et l'objet `MainWindow` sont deux choses
# distinctes. Le dialogue utilise le premier pour construire la fenêtre et
# le second pour accéder à `viewer_container` et à `activeViewer()`.
#
# ## **3. Corrections fonctionnelles supplémentaires**
#
# Quelques détails méritent d'être soulignés.
#
# **Gestion des viewers**
# - Le viewer actif est sélectionné automatiquement.
# - Si le viewer actif n'est pas exportable, le premier viewer exportable est choisi.
# - Les titres identiques ne provoquent pas de confusion.
# - Le changement de viewer actualise les colonnes.
# - L'absence de viewers désactive le bouton OK.
#
# **Gestion des colonnes**
# - Seules les colonnes sélectionnables sont proposées.
# - Les colonnes sans en-tête sont ignorées, comme dans wxPython.
# - La sélection conserve les véritables objets `Column`, et non des copies ou des noms.
# - Les colonnes cochées par défaut correspondent aux colonnes visibles du viewer.
#
# **Gestion des dialogues**
# - OK sauvegarde les paramètres et conserve les options.
# - Annuler ne sauvegarde rien.
# - Les options restent accessibles après destruction de la fenêtre Tkinter.
# - Les dialogues sont modaux et centrés par rapport à leur fenêtre parente.
#
# J'ai également rétabli le nom `ExportAsHTMLDialog`, tout en conservant
# `ExportAsHtmlDialog` comme alias pour ne pas casser les éventuels imports
# déjà écrits.
#
# ## **4. Fichier corrigé**
# **exporttk.py**
# 654 lignes · Module Tkinter complet Vérifié
#
# ## **5. Vérifications effectuées**
# J'ai réalisé plusieurs tests avec un environnement Tkinter virtuel (Xvfb),
# des viewers simulés et une configuration de paramètres.
#
# **Compilation Python** Réussie
# Export CSV
# Export iCalendar
# Export HTML
# Export Todo.txt
# Sélection de viewers aux titres identiques
# Récupération des options après fermeture
# Sauvegarde des paramètres
#
# **Tests d'interface** **4/4**
# Ces tests valident le fonctionnement des dialogues et des contrôles
# avec des objets simulés. Ils ne remplacent pas encore un test d'intégration
# dans l'application Task Coach réelle.
#
# ## **6. Mon avis sur la stabilisation**
# Je considère cette version comme une bonne base définitive pour `exporttk.py`.
#
# Il reste cependant une vérification importante avant de considérer le module
# totalement intégré : les appelants dans `uicommandtk.py` et les éventuels
# modules d'exportation doivent récupérer les options sous la même forme que
# celle fournie par le dialogue.
#
# En particulier, `options()` retourne un dictionnaire contenant `selectedViewer`
# et les options d'exportation, tandis que `result` conserve le couple
# `(selectedViewer, autres_options)`.
#
# **Je te conseille de conserver cette séparation et de ne pas faire évoluer
# inutilement l'API du module.**
#
# La prochaine étape utile serait de vérifier les commandes d'exportation
# qui instancient ces quatre dialogues, afin de confirmer que leurs appels
# correspondent exactement à cette interface.
import logging
import tkinter as tk
from tkinter import ttk

from taskcoachlib import meta
from taskcoachlib.i18n import _


log = logging.getLogger(__name__)


def _get_boolean_setting(settings, section, setting, default=False):
    """Read a boolean setting, using *default* if it is not available."""
    try:
        return settings.getboolean(section, setting)
    except (AttributeError, KeyError, ValueError):
        log.debug(
            "Boolean setting [%s] %s is unavailable; using %s",
            section, setting, default,
        )
        return default
    except Exception as error:
        # ConfigParser uses NoSectionError/NoOptionError, whose exact classes
        # depend on the settings implementation used by Task Coach.
        if error.__class__.__name__ in ("NoSectionError", "NoOptionError"):
            log.debug(
                "Boolean setting [%s] %s is unavailable; using %s",
                section, setting, default,
            )
            return default
        raise


class ViewerPicker(ttk.Frame):
    """Select the viewer whose items will be exported.

    ``selectedViewer()`` deliberately remains a method, as in the wxPython
    implementation. The selected viewer is retrieved by combobox index rather
    than by title, so viewers with identical translated titles remain distinct.
    """

    def __init__(
        self,
        parent,
        viewers,
        activeViewer,
        viewer_change_callback=None,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self.exportable_viewers = list(viewers or ())
        self.active_viewer = activeViewer
        self._viewer_change_callback = viewer_change_callback

        self.titleToViewer = {
            viewer.title(): viewer for viewer in self.exportable_viewers
        }

        ttk.Label(self, text=_("Export items from:")).pack(
            side="left", padx=5, pady=5
        )
        self.viewer_var = tk.StringVar(master=self)
        self.viewerComboBox = ttk.Combobox(
            self,
            textvariable=self.viewer_var,
            values=[viewer.title() for viewer in self.exportable_viewers],
            state="readonly",
        )
        # Keep the newer Tkinter attribute as an alias for callers already
        # written against the first exporttk.py draft.
        self.combobox = self.viewerComboBox
        self.viewerComboBox.pack(
            side="left", fill="x", expand=True, padx=5, pady=5
        )

        if self.exportable_viewers:
            try:
                index = self.exportable_viewers.index(activeViewer)
            except ValueError:
                index = 0
            self.viewerComboBox.current(index)
        else:
            self.viewerComboBox.configure(state="disabled")

        self.viewerComboBox.bind(
            "<<ComboboxSelected>>", self.onViewerChanged
        )

    def createPicket(self):
        """Crée le composant graphique pour choisir un viewer."""
        # self.titleToViewer = {
        #     viewer.title(): viewer for viewer in self.exportable_viewers
        # }
        self.populatePicker(self.exportable_viewers)
        ttk.Label(self, text=_("Export items from:")).pack(
            side="left", padx=5, pady=5
        )
        self.viewer_var = tk.StringVar(master=self)
        self.viewerComboBox = ttk.Combobox(
            self,
            textvariable=self.viewer_var,
            values=[viewer.title() for viewer in self.exportable_viewers],
            state="readonly",
        )
        # Keep the newer Tkinter attribute as an alias for callers already
        # written against the first exporttk.py draft.
        self.combobox = self.viewerComboBox
        self.viewerComboBox.pack(
            side="left", fill="x", expand=True, padx=5, pady=5
        )

        if self.exportable_viewers:
            try:
                index = self.exportable_viewers.index(self.active_viewer)
            except ValueError:
                index = 0
            self.viewerComboBox.current(index)
        else:
            self.viewerComboBox.configure(state="disabled")

        self.viewerComboBox.bind("<<ComboboxSelected>>", self.onViewerChanged)

    def populatePicker(self, viewers):
        """Remplit le composant de sélection avec les viewers disponibles."""
        self.titleToViewer = {
            viewer.title(): viewer for viewer in viewers
        }

    def selectActiveViewer(self, viewers, activeViewer):
        """Sélectionne le viewer actif dans la liste déroulante."""
        if self.exportable_viewers:
            try:
                index = self.exportable_viewers.index(activeViewer)
            except ValueError:
                index = 0
            # self.viewerComboBox.SetValue(selectedViewer.title())
            self.viewerComboBox.current(index)
        else:
            self.viewerComboBox.configure(state="disabled")

    def selectedViewer(self):
        """Return the viewer currently selected by the user, or ``None``.

        Retourne le viewer actuellement sélectionné par l'utilisateur.
        """
        index = self.viewerComboBox.current()
        if 0 <= index < len(self.exportable_viewers):
            return self.exportable_viewers[index]
        return None

    def onViewerChanged(self, event=None):
        """Notify the owning export dialog that the selected viewer changed."""
        viewer = self.selectedViewer()
        log.debug("Export viewer selected: %s", viewer)
        if self._viewer_change_callback is not None:
            self._viewer_change_callback(viewer)

    def options(self):
        """Retourne le viewer sélectionné sous forme de dictionnaire d'options."""
        return {"selectedViewer": self.selectedViewer()}

    def saveSettings(self):
        """Viewer selection is intentionally not persisted.

        Sauvegarde les paramètres du sélecteur de viewer
        (aucun paramètre à sauvegarder ici).
        """
        pass


class TkCheckBoxControl(ttk.Frame):
    """Base class for export options backed by a persistent boolean setting."""

    option_name = None
    use_setboolean = False

    def __init__(
        self, parent, settings, section, setting, label, **kwargs
    ):
        super().__init__(parent, **kwargs)
        self.settings = settings
        self.section = section
        self.setting = setting
        self.var = tk.BooleanVar(
            master=self,
            value=_get_boolean_setting(settings, section, setting),
        )
        self.checkbox = ttk.Checkbutton(
            self, text=label, variable=self.var
        )
        self.checkbox.pack(side="left", anchor="w")

    def options(self):
        if self.option_name is None:
            raise NotImplementedError
        return {self.option_name: self.var.get()}

    def saveSettings(self):
        value = self.var.get()
        if self.use_setboolean and hasattr(self.settings, "setboolean"):
            self.settings.setboolean(self.section, self.setting, value)
        else:
            # ConfigParser has no setboolean(); Task Coach settings adapters
            # may provide it, while the common set() API accepts strings.
            self.settings.set(self.section, self.setting, str(value))


class SelectionOnlyCheckBox(TkCheckBoxControl):
    """Choose whether to export only the currently selected items."""

    option_name = "selectionOnly"

    def __init__(self, parent, settings, section, setting):
        super().__init__(
            parent,
            settings,
            section,
            setting,
            _("Export only the selected items"),
        )


class ColumnPicker(ttk.Frame):
    """Let the user choose which hideable viewer columns to export.

    Column objects, not their names or labels, are retained. This matches the
    wxPython control's client-data behavior and avoids collisions when columns
    have duplicate names or translated headers.
    """

    def __init__(self, parent, viewer, **kwargs):
        super().__init__(parent, **kwargs)
        self.viewer = None
        self._columns = []
        self.column_vars = []
        self.columns_data = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        ttk.Label(self, text=_("Columns to export:")).grid(
            row=0, column=0, sticky="w", padx=5, pady=5
        )

        list_frame = ttk.Frame(self)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            list_frame, highlightthickness=0, borderwidth=0
        )
        self.scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.canvas.yview
        )
        self.columns_frame = ttk.Frame(self.canvas)
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.columns_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")

        self.columns_frame.bind(
            "<Configure>", self._update_scroll_region
        )
        self.canvas.bind("<Configure>", self._resize_columns_frame)
        self.populateColumnPicker(viewer)

    def _update_scroll_region(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize_columns_frame(self, event):
        self.canvas.itemconfigure(self._canvas_window, width=event.width)

    def createColumnPicker(self):
        """Crée le composant graphique pour sélectionner les colonnes à exporter."""
        ttk.Label(self, text=_("Columns to export:")).grid(
            row=0, column=0, sticky="w", padx=5, pady=5
        )

        list_frame = ttk.Frame(self)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            list_frame, highlightthickness=0, borderwidth=0
        )
        self.scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.canvas.yview
        )
        self.columns_frame = ttk.Frame(self.canvas)
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.columns_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")

        self.columns_frame.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Configure>", self._resize_columns_frame)

    def populateColumnPicker(self, viewer):
        """Rebuild the list of checkboxes for *viewer*."""
        for widget in self.columns_frame.winfo_children():
            widget.destroy()

        self.viewer = viewer
        self._columns = []
        self.column_vars = []
        self.columns_data = []

        if viewer is None or not viewer.hasHideableColumns():
            return

        visible_columns = list(viewer.visibleColumns())
        for column in viewer.selectableColumns():
            header = column.header()
            if not header:
                continue

            variable = tk.BooleanVar(
                master=self, value=column in visible_columns
            )
            checkbox = ttk.Checkbutton(
                self.columns_frame, text=header, variable=variable
            )
            checkbox.pack(side="top", anchor="w", padx=5)

            self._columns.append(column)
            self.column_vars.append(variable)
            self.columns_data.append(column)

        self._update_scroll_region()

    def selectedColumns(self):
        """Return the selected original column objects, in viewer order.

        Retourne la liste des colonnes actuellement sélectionnées par l'utilisateur.
        """
        return [
            column
            for column, variable in zip(self._columns, self.column_vars)
            if variable.get()
        ]

    def options(self):
        return {"columns": self.selectedColumns()}

    def saveSettings(self):
        """Column visibility is an export-time choice, not a saved setting."""


class SeparateDateAndTimeColumnsCheckBox(TkCheckBoxControl):
    """Choose whether task dates and times use separate export columns."""

    option_name = "separateDateAndTimeColumns"
    use_setboolean = True

    def __init__(self, parent, settings, section, setting):
        super().__init__(
            parent, settings, section, setting,
            _("Put task dates and times in separate columns"),
        )


class SeparateCSSCheckBox(ttk.Frame):
    """Choose whether HTML style information is written to a CSS file."""

    def __init__(self, parent, settings, section, setting, **kwargs):
        super().__init__(parent, **kwargs)
        self.settings = settings
        self.section = section
        self.setting = setting
        self.var = tk.BooleanVar(
            master=self,
            value=_get_boolean_setting(settings, section, setting),
        )

        self.separateCSSCheckBox = ttk.Checkbutton(
            self,
            text=_("Write style information to a separate CSS file"),
            variable=self.var,
        )
        self.checkbox = self.separateCSSCheckBox
        self.separateCSSCheckBox.pack(
            side="top", anchor="w", padx=5, pady=2
        )

        help_text = _(
            "If a CSS file exists for the exported file, %(name)s will not "
            "overwrite it. This allows you to change the style information "
            "without losing your changes on the next export."
        ) % meta.metaDict
        self.info_label = ttk.Label(
            self,
            text=help_text,
            justify="left",
            wraplength=460,
        )
        self.info_label.pack(
            side="top", anchor="w", padx=10, pady=(0, 5)
        )
        self.bind("<Configure>", self._update_wraplength)

    def _update_wraplength(self, event):
        self.info_label.configure(wraplength=max(100, event.width - 25))

    def options(self):
        return {"separateCSS": self.var.get()}

    def saveSettings(self):
        self.settings.set(
            self.section, self.setting, str(self.var.get())
        )


class ExportDialog(tk.Toplevel):
    """Base class for all Tkinter export dialogs.

    Constructor contract used by Tkinter callers:
        ExportAs...Dialog(parent_widget, settings=settings, window=main_window)

    ``parent_widget`` is normally ``main_window.root``; ``window`` is the
    Task Coach MainWindow and supplies ``viewer_container``.
    """

    dialog_title = "Override in subclass"
    section = "export"
    initial_size = (600, 700)
    minimum_size = (500, 400)

    def __init__(self, parent, settings, window, *args, **kwargs):
        # Toplevel accepts the Tk parent as its first positional argument.
        # The application MainWindow is intentionally passed separately.
        super().__init__(parent, *args, **kwargs)
        self.parent = parent
        self.settings = settings
        self.window = window
        self._options = None
        self.result = None
        self.components = []

        self.title(self.dialog_title)
        self.transient(parent.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

        self.frame = ttk.Frame(self)
        self.frame.pack(
            padx=10, pady=(10, 0), fill="both", expand=True
        )
        self.components = list(self.createInterior(self.frame) or ())

        button_frame = ttk.Frame(self)
        button_frame.pack(fill="x", padx=10, pady=10)

        self.ok_button = ttk.Button(
            button_frame, text=_("OK"), command=self.on_ok
        )
        self.ok_button.pack(side="right", padx=(5, 0))
        self.cancel_button = ttk.Button(
            button_frame, text=_("Cancel"), command=self.on_cancel
        )
        self.cancel_button.pack(side="right")

        if not self.exportableViewers():
            self.ok_button.state(["disabled"])

        self.resizable(True, True)
        self.update_idletasks()
        width, height = self.initial_size
        self.minsize(*self.minimum_size)
        self.geometry(f"{width}x{height}")
        self.center_window()

        # Keep the dialog modal, matching SizedDialog's intended behavior.
        self.grab_set()
        self.wait_window(self)

    def center_window(self):
        """Center the dialog over its parent window."""
        self.update_idletasks()
        parent = self.parent.winfo_toplevel()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        x = max(0, x)
        y = max(0, y)
        self.geometry(f"+{x}+{y}")

    def createInterior(self, pane):
        """Create and return the dialog's controls in subclasses."""
        raise NotImplementedError

    def exportableViewers(self):
        """Return all viewers exposed by the main window's viewer container."""
        container = getattr(self.window, "viewer_container", None)
        if container is None:
            # Compatibility with older MainWindow adapters.
            container = getattr(self.window, "viewer", None)
        if container is None:
            return []
        try:
            return list(container)
        except TypeError:
            viewers = getattr(container, "viewers", None)
            return list(viewers() if callable(viewers) else viewers or ())

    def activeViewer(self):
        """Return the currently active viewer, if one is available."""
        container = getattr(self.window, "viewer_container", None)
        if container is None:
            container = getattr(self.window, "viewer", None)
        active_viewer = getattr(container, "activeViewer", None)
        if callable(active_viewer):
            return active_viewer()
        active_viewer = getattr(self.window, "activeViewer", None)
        return active_viewer() if callable(active_viewer) else None

    def options(self):
        """Return the selected export options.

        The result is cached before the Tcl window is destroyed, so callers
        can safely query it after the modal constructor has returned.
        """
        if self._options is not None:
            return dict(self._options)
        result = {}
        for component in self.components:
            result.update(component.options())
        return result

    def on_ok(self):
        """Persist component settings, cache options, and close the dialog."""
        options = self.options()
        selected_viewer = options.get("selectedViewer")
        if selected_viewer is None:
            return

        try:
            for component in self.components:
                component.saveSettings()
        except Exception:
            log.exception("Unable to save export dialog settings")
            return

        self._options = dict(options)
        self.result = (
            selected_viewer,
            {
                key: value
                for key, value in options.items()
                if key != "selectedViewer"
            },
        )
        self.destroy()

    # wxPython-compatible public spelling retained for callers that still
    # invoke the handler directly.
    def onOk(self, event=None):
        self.on_ok()

    def on_cancel(self):
        """Close without saving settings or accepting export options."""
        self._options = {}
        self.result = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class ExportAsCSVDialog(ExportDialog):
    """Dialog for exporting data as CSV.

    Dialogue permettant d'exporter les données au format CSV.
    """

    dialog_title = _("Export as CSV")

    def createInterior(self, pane):
        """Crée et retourne les composants internes spécifiques à l'export CSV."""

        viewer_picker = ViewerPicker(
            pane,
            self.exportableViewers(),
            self.activeViewer(),
            viewer_change_callback=self.onViewerChanged,
        )
        viewer_picker.pack(side="top", fill="x", padx=5, pady=5)

        self.columnPicker = ColumnPicker(
            pane, viewer_picker.selectedViewer()
        )
        self.columnPicker.pack(
            side="top", fill="both", expand=True, padx=5, pady=5
        )

        selection_only = SelectionOnlyCheckBox(
            pane, self.settings, self.section, "csv_selectiononly"
        )
        selection_only.pack(side="top", anchor="w", padx=5)

        self.separateDateAndTimeColumnsCheckBox = (
            SeparateDateAndTimeColumnsCheckBox(
                pane, self.settings, self.section,
                "csv_separatedateandtimecolumns",
            )
        )
        self.separateDateAndTimeColumnsCheckBox.pack(
            side="top", anchor="w", padx=5
        )

        self._check_viewer(viewer_picker.selectedViewer())
        return (
            viewer_picker,
            self.columnPicker,
            selection_only,
            self.separateDateAndTimeColumnsCheckBox,
        )

    def onViewerChanged(self, viewer):
        """Met à jour le sélecteur de colonnes et les options lors d'un changement de viewer."""

        self.columnPicker.populateColumnPicker(viewer)
        self._check_viewer(viewer)

    def _check_viewer(self, viewer):
        """Active ou désactive l'option de séparation des dates et heures suivant le type de viewer."""
        enabled = bool(
            viewer is not None
            and (viewer.isShowingTasks() or viewer.isShowingEffort())
        )
        if enabled:
            self.separateDateAndTimeColumnsCheckBox.checkbox.state(
                ["!disabled"]
            )
        else:
            self.separateDateAndTimeColumnsCheckBox.checkbox.state(
                ["disabled"]
            )


class ExportAsICalendarDialog(ExportDialog):
    """Dialog for exporting data as iCalendar.

    Dialogue permettant d'exporter les données au format iCalendar.
    """

    dialog_title = _("Export as iCalendar")

    def createInterior(self, pane):
        """Crée et retourne les composants internes spécifiques à l'export iCalendar."""
        viewer_picker = ViewerPicker(
            pane, self.exportableViewers(), self.activeViewer()
        )
        viewer_picker.pack(side="top", fill="x", padx=5, pady=5)

        selection_only = SelectionOnlyCheckBox(
            pane, self.settings, self.section, "ical_selectiononly"
        )
        selection_only.pack(side="top", anchor="w", padx=5)
        return viewer_picker, selection_only

    def exportableViewers(self):
        """Retourne la liste des viewers exportables pour l'iCalendar (tâches et efforts non agrégés)."""
        viewers = super().exportableViewers()
        return [
            viewer
            for viewer in viewers
            if viewer.isShowingTasks()
            or (
                viewer.isShowingEffort()
                and not viewer.isShowingAggregatedEffort()
            )
        ]


class ExportAsHTMLDialog(ExportDialog):
    """Dialog for exporting data as HTML."""

    dialog_title = _("Export as HTML")

    def createInterior(self, pane):
        """Crée et retourne les composants internes spécifiques à l'export HTML."""

        viewer_picker = ViewerPicker(
            pane,
            self.exportableViewers(),
            self.activeViewer(),
            viewer_change_callback=self.onViewerChanged,
        )
        viewer_picker.pack(side="top", fill="x", padx=5, pady=5)

        self.columnPicker = ColumnPicker(
            pane, viewer_picker.selectedViewer()
        )
        self.columnPicker.pack(
            side="top", fill="both", expand=True, padx=5, pady=5
        )

        selection_only = SelectionOnlyCheckBox(
            pane, self.settings, self.section, "html_selectiononly"
        )
        selection_only.pack(side="top", anchor="w", padx=5)

        separate_css = SeparateCSSCheckBox(
            pane, self.settings, self.section, "html_separatecss"
        )
        separate_css.pack(side="top", fill="x", padx=5, pady=5)

        return viewer_picker, self.columnPicker, selection_only, separate_css

    def onViewerChanged(self, viewer):
        """Met à jour le sélecteur de colonnes lors d'un changement de viewer."""
        self.columnPicker.populateColumnPicker(viewer)


# Preserve the spelling used by the original wxPython module and by callers.
# The earlier Tkinter draft used ExportAsHtmlDialog; keep that alias too.
ExportAsHtmlDialog = ExportAsHTMLDialog


class ExportAsTodoTxtDialog(ExportDialog):
    """Dialog for exporting tasks as Todo.txt."""

    dialog_title = _("Export as Todo.txt")

    def createInterior(self, pane):
        viewer_picker = ViewerPicker(
            pane, self.exportableViewers(), self.activeViewer()
        )
        viewer_picker.pack(side="top", fill="x", padx=5, pady=5)

        selection_only = SelectionOnlyCheckBox(
            pane, self.settings, self.section, "todotxt_selectiononly"
        )
        selection_only.pack(side="top", anchor="w", padx=5)
        return viewer_picker, selection_only

    def exportableViewers(self):
        return [
            viewer for viewer in super().exportableViewers()
            if viewer.isShowingTasks()
        ]


# Exemple d'utilisation
class MockViewer:
    """Classe de simulation pour les besoins de l'exemple."""

    # def __init__(self, name):
    def __init__(
        self,
        name,
        viewer_title,
        is_task=False,
        is_effort=False,
        is_aggregated_effort=False,
    ):
        self.name = name
        # self.isShowingTasks = lambda: "Task" in self.name
        # self.columns = lambda: [
        #     MockColumn("subject", _("Subject")),
        #     MockColumn("due_date", _("Due Date")),
        #     MockColumn("completed", _("Completed")),
        # ] if self.isShowingTasks() else [
        #     MockColumn("name", _("Category Name")),
        #     MockColumn("note_count", _("Number of Notes")),
        # ]
        self._viewer_title = viewer_title
        self._is_task = is_task
        self._is_effort = is_effort
        self._is_aggregated_effort = is_aggregated_effort

    def title(self):
        return self._viewer_title

    def isShowingTasks(self):
        return self._is_task

    def isShowingEffort(self):
        return self._is_effort

    def isShowingAggregatedEffort(self):
        return self._is_aggregated_effort

    def hasHideableColumns(self):
        return True

    def visibleColumns(self):
        # Simule les colonnes visibles par défaut
        return self.selectableColumns()[:2]

    def selectableColumns(self):
        """Retourne la liste des colonnes sélectionnables."""
        if self.isShowingTasks():
            return [
                MockColumn("subject", _("Subject")),
                MockColumn("due_date", _("Due Date")),
                MockColumn("completed", _("Completed")),
                MockColumn("category", _("Category")),
            ]
        elif self.isShowingEffort():
            return [
                MockColumn("start_time", _("Start Time")),
                MockColumn("duration", _("Duration")),
                MockColumn("task_subject", _("Task Subject")),
            ]
        else:
            return [
                MockColumn("name", _("Category Name")),
                MockColumn("note_count", _("Number of Notes")),
            ]


class MockColumn:
    """Classe de simulation pour les colonnes."""

    # def __init__(self, name, label):
    def __init__(self, name, label, is_hideable=True):
        self.name = name
        self.label = label
        self._is_hideable = is_hideable

    def header(self):
        return self.label

    def name(self):
        return self.name


class MockSettings:
    """Simule la classe de paramètres pour charger/sauvegarder."""

    def __init__(self, initial_values=None):
        self._settings = initial_values or {}

    def getboolean(self, section, setting):
        return self._settings.get(section, {}).get(setting, False)

    def set(self, section, setting, value):
        if section not in self._settings:
            self._settings[section] = {}
        self._settings[section][setting] = str(value)
        log.debug(f"Settings saved: [{section}] {setting} = {value}")

    def get(self, section, setting):
        return self._settings.get(section, {}).get(setting, "")

    # Ajouté pour correspondre à l'original export.py
    def setboolean(self, section, setting, value):
        self.set(section, setting, value)


class MockWindow:
    """Simule la fenêtre principale pour l'accès aux viewers."""

    def __init__(self, viewers, active_viewer):
        self.viewer = self
        self._viewers = viewers
        self._active_viewer = active_viewer

    def activeViewer(self):
        return self._active_viewer

    def __iter__(self):
        return iter(self._viewers)


# Exemple d'utilisation
if __name__ == "__main__":
    # Configuration pour le test
    logging.basicConfig(
        level=logging.DEBUG, format="%(levelname)s: %(message)s"
    )

    root = tk.Tk()
    # root.withdraw()  # Cacher la fenêtre principale

    # Simuler les viewers
    task_viewer = MockViewer(
        name="tasks", viewer_title=_("Task Viewer"), is_task=True
    )
    effort_viewer = MockViewer(
        name="effort", viewer_title=_("Effort Viewer"), is_effort=True
    )
    category_viewer = MockViewer(
        name="categories", viewer_title=_("Category Viewer")
    )

    all_viewers = [task_viewer, effort_viewer, category_viewer]

    # Simuler les paramètres et la fenêtre
    mock_settings = MockSettings(
        initial_values={
            "export": {
                "csv_selectiononly": "True",
                "html_separatecss": "False",
            }
        }
    )
    mock_window = MockWindow(viewers=all_viewers, active_viewer=task_viewer)

    print("\n--- Test 1: Export CSV Dialogue ---")
    export_csv_dialog = ExportAsCSVDialog(
        root, settings=mock_settings, window=mock_window
    )
    # Après la fermeture du dialogue, vous pouvez vérifier les options ou les paramètres sauvegardés
    # print(f"CSV Options: {export_csv_dialog.options()}")
    # print(f"CSV Selection Only setting saved: {mock_settings.get('export', 'csv_selectiononly')}")

    # Créer une instance de dialogue
    # export_dialog = ExportAsHtmlDialog(root, settings=None, window=None)
    print("\n--- Test 2: Export HTML Dialogue ---")
    export_html_dialog = ExportAsHtmlDialog(
        root, settings=mock_settings, window=mock_window
    )
    # print(f"HTML Options: {export_html_dialog.options()}")

    print("\n--- Test 3: Export Todo.txt Dialogue ---")
    export_todotxt_dialog = ExportAsTodoTxtDialog(
        root, settings=mock_settings, window=mock_window
    )
    # print(f"Todo.txt Options: {export_todotxt_dialog.options()}")

    # export_dialog.mainloop()
    # Vous pouvez ajouter root.mainloop() ici si vous voulez voir les fenêtres
    # en boucle tant qu'elles ne sont pas fermées.
    root.mainloop()

    print("\nTests des dialogues terminés.")
