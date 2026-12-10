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

Gestion des modèles de tâches avec Tkinter.
"""

import logging
import tkinter as tk
from tkinter import ttk, messagebox

from taskcoachlib.domain.task import Task
from taskcoachlib.persistence.templatelist import TemplateList
from taskcoachlib.i18n import _
from taskcoachlib.thirdparty.deltaTime import nlTimeExpression

log = logging.getLogger(__name__)

__all__ = ["TimeExpressionEntry", "TemplatesDialog"]

_DATE_FIELDS = (
    ("plannedstartdatetmpl", "Planned start Date", "_plannedStartDateTimeCtrl"),
    ("duedatetmpl", "Due Date", "_dueDateTimeCtrl"),
    ("completiondatetmpl", "Completion Date", "_completionDateTimeCtrl"),
    ("remindertmpl", "Reminder", "_reminderDateTimeCtrl"),
)
_FIELDS = (("subject", "Subject", "_subjectCtrl"),) + _DATE_FIELDS
_MISSING = object()


class TimeExpressionEntry(ttk.Entry):
    """Saisie d'une expression temporelle relative, avec état ttk invalid.

    La chaîne vide signifie qu'aucune expression n'est définie. Une trace Tcl
    détecte aussi les collages et les modifications programmatiques.
    """

    def __init__(self, parent, **kwargs):
        """Initialise le champ et sa trace sans écraser une variable fournie."""
        variable = kwargs.pop("textvariable", None)
        if variable is None:
            variable = tk.StringVar(master=parent)
        elif isinstance(variable, str):
            variable = tk.StringVar(master=parent, name=variable)
        self.variable = variable
        style_name = kwargs.setdefault("style", "TemplateExpression.TEntry")
        super().__init__(parent, textvariable=variable, **kwargs)
        style = ttk.Style(self)
        if style_name == "TemplateExpression.TEntry":
            # Ne pas modifier le style TEntry de l'ensemble de l'application.
            style.map(style_name, fieldbackground=[("invalid", "!disabled", "#ffe1e1")])
        self.is_valid = True
        self._trace_id = variable.trace_add("write", self._onTextChanged)
        self.bind("<Destroy>", self._remove_trace, add="+")
        self._validate()

    @staticmethod
    def isValid(value):
        """Indique si le parseur accepte la chaîne entière (ou si elle est vide)."""
        if not isinstance(value, str):
            return False
        if not value.strip():
            return True
        try:
            # return "calculatedTime" in nlTimeExpression.parseString(
            return "calculatedTime" in nlTimeExpression.parse_string(
                # value.strip(), parseAll=True
                value.strip(), parse_all=True
            )
        except Exception:
            # Une expression incomplète pendant la frappe est normale.
            return False

    def _validate(self):
        """Actualise l'état ttk et retourne la validité courante."""
        self.is_valid = self.isValid(self.variable.get())
        self.state(["!invalid" if self.is_valid else "invalid"])
        return self.is_valid

    def _onTextChanged(self, *args):
        """Valide le nouveau texte et publie l'événement virtuel historique."""
        self._validate()
        self.event_generate("<<TimeExpressionChanged>>", when="tail")

    def _remove_trace(self, event=None):
        """Détache la trace même lorsque le parent détruit le widget."""
        if self._trace_id is not None:
            self.variable.trace_remove("write", self._trace_id)
            self._trace_id = None


class TemplatesDialog(tk.Toplevel):
    """Éditeur modal des modèles de tâches.

    Les changements restent dans des brouillons jusqu'à OK. Seules les racines
    sont ajoutées, supprimées ou déplacées ; leurs descendants sont éditables.
    La persistance est confiée à TemplateList.replaceTemplates().
    """

    def __init__(self, parent, settings=None, *args, title=None, **kwargs):
        """Construit le dialogue à partir de Settings ou d'une TemplateList.

        Le constructeur conserve l'ordre Tkinter (parent, settings), utilisé
        par FileEditTemplates. Le titre n'est pas une option Tcl de Toplevel.
        """
        if settings is None:
            raise ValueError("Settings or TemplateList required")
        self.settings = settings
        self._templates = (
            TemplateList(settings.pathToTemplatesDir())
            if hasattr(settings, "pathToTemplatesDir") else settings
        )
        self._original = list(self._templates.tasks())
        self._roots = list(self._original)
        self._edits = {}
        self._task_map = {}
        self._selected_item = None
        self._changing = False
        self._saving = False
        self._previous_grab = None
        self._previous_grab_status = None
        self._owns_grab = False
        self._traces = []
        self.result = None
        self._tree_root = ""  # Racine invisible native de ttk.Treeview.
        super().__init__(parent, *args, **kwargs)
        self.withdraw()
        try:
            self.title(title if title is not None else _("Task Templates"))
            owner = parent.winfo_toplevel() if parent is not None else None
            if owner is not None and owner.winfo_viewable():
                self.transient(owner)
            self._create_widgets()
            self._load_templates_into_tree()
            self.protocol("WM_DELETE_WINDOW", self.on_cancel)
            self.bind("<Escape>", self.on_cancel, add="+")
            self.bind("<Map>", self._on_map, add="+")
            self.bind("<Destroy>", self._on_destroy, add="+")
            self.Show()
        except Exception:
            self.destroy()
            raise

    def _create_widgets(self):
        """Construit le contenu extensible et les boutons de validation."""
        self.geometry("850x440")
        self.minsize(580, 280)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.createInterior(body)
        buttons = ttk.Frame(self, padding=8)
        buttons.pack(fill="x")
        self._btnOK = ttk.Button(buttons, text=_("OK"), command=self.on_ok)
        self._btnOK.pack(side="right", padx=3)
        self._btnCancel = ttk.Button(buttons, text=_("Cancel"), command=self.on_cancel)
        self._btnCancel.pack(side="right", padx=3)

    def createInterior(self, pane):
        """Construit l'arbre et le panneau d'édition."""
        pane.columnconfigure(0, weight=1)
        pane.columnconfigure(1, weight=1)
        pane.rowconfigure(0, weight=1)
        self.createTemplateList(pane)
        self.createTemplateEntries(pane)

    def createTemplateList(self, pane):
        """Crée le Treeview à sélection unique et sa barre de défilement."""
        panel = ttk.Frame(pane)
        panel.grid(row=0, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        self._template_tree = ttk.Treeview(panel, show="tree", selectmode="browse")
        self._templateList = self._template_tree
        self._template_tree.column("#0", width=260, minwidth=120)
        self._template_tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self._template_tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self._template_tree.configure(yscrollcommand=scroll.set)
        self._template_tree.bind("<<TreeviewSelect>>", self.on_selection_changed, add="+")
        self.createTemplateListButtons(panel)

    def createTemplateListButtons(self, pane):
        """Crée les commandes structurelles et conserve leurs références."""
        panel = ttk.Frame(pane)
        panel.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self._btnAdd = self.createButton(panel, "symbol_plus_icon", self.on_add)
        self._btnDelete = self.createButton(panel, "cross_red_icon", self.on_delete, False)
        self._btnUp = self.createButton(panel, "arrow_up_icon", self.on_up, False)
        self._btnDown = self.createButton(panel, "arrow_down_icon", self.on_down, False)

    def createButton(self, parent, bitmapName, handler, enable=True):
        """Crée un bouton ttk textuel correspondant à une ancienne commande wx."""
        labels = {"symbol_plus_icon": _("Add"), "cross_red_icon": _("Delete"),
                  "arrow_up_icon": _("Up"), "arrow_down_icon": _("Down")}
        button = ttk.Button(parent, text=labels.get(bitmapName, bitmapName), command=handler)
        button.pack(side="left", padx=2)
        button.state(["!disabled" if enable else "disabled"])
        return button

    def createTemplateEntries(self, pane):
        """Crée les cinq champs et conserve les noms utilisés historiquement."""
        self._edit_panel = ttk.Frame(pane, padding=(12, 0, 0, 0))
        self._editPanel = self._edit_panel
        self._edit_panel.grid(row=0, column=1, sticky="nsew")
        self._create_template_entries(self._edit_panel)
        self._enable_edit_panel(False)

    def _create_template_entries(self, parent):
        """Associe chaque champ à sa variable Tcl et à son attribut métier."""
        self._task_controls = {}
        self._variables = {}
        self._controls_by_attr = {}
        for row, (attr, label, legacy_name) in enumerate(_FIELDS):
            ttk.Label(parent, text=_(label)).grid(row=row, column=0, sticky="w", padx=(0, 6))
            var = tk.StringVar(master=self)
            cls = ttk.Entry if attr == "subject" else TimeExpressionEntry
            ctrl = cls(parent, textvariable=var)
            ctrl.grid(row=row, column=1, sticky="ew", pady=4)
            setattr(self, legacy_name, ctrl)
            self._task_controls[ctrl] = attr
            self._controls_by_attr[attr] = ctrl
            self._variables[attr] = var
            self._traces.append((var, var.trace_add("write", self._on_value_changed)))
        self._taskControls = tuple(self._task_controls)
        parent.columnconfigure(1, weight=1)

    def _enable_edit_panel(self, enable=True):
        """Active ou désactive tous les champs d'édition."""
        for ctrl in self._task_controls:
            ctrl.state(["!disabled" if enable else "disabled"])

    def _load_templates_into_tree(self):
        """Reconstruit l'arborescence à partir des racines et des brouillons."""
        self._capture()
        self._selected_item = None
        children = self._template_tree.get_children()
        if children:
            self._template_tree.delete(*children)
        self._task_map.clear()
        for task in self._roots:
            self._append_template(self._tree_root, task)
        self.on_selection_changed()

    def _populate_tree(self):
        """Recharge l'arbre (alias de l'ancienne conversion Tkinter)."""
        self._load_templates_into_tree()

    def _append_template(self, parent_id, task):
        """Insère récursivement la tâche et ses enfants, sans les modifier."""
        subject = self._edits.get(id(task), {}).get("subject", task.subject())
        iid = self._template_tree.insert(parent_id, "end", text=subject, open=True)
        self._task_map[iid] = task
        for child in task.children():
            self._append_template(iid, child)
        return iid

    @staticmethod
    def _task_value(task, attr):
        """Retourne la valeur affichable d'un attribut du modèle."""
        value = task.subject() if attr == "subject" else getattr(task, attr, None)
        return "" if value is None else str(value)

    def _values(self, task):
        """Fusionne les valeurs originales et les changements en attente."""
        values = {attr: self._task_value(task, attr) for attr, _, _ in _FIELDS}
        values.update(self._edits.get(id(task), {}))
        return values

    def _GetSelection(self):
        """Retourne l'identifiant Tk sélectionné, ou une chaîne vide."""
        selection = self._template_tree.selection()
        return selection[0] if selection and selection[0] in self._task_map else ""

    def on_selection_changed(self, event=None):
        """Enregistre l'ancien brouillon puis affiche le modèle sélectionné."""
        if self._changing:
            return
        self._capture()
        self._selected_item = self._GetSelection() or None
        task = self._task_map.get(self._selected_item)
        self._changing = True
        try:
            values = self._values(task) if task is not None else {}
            for attr, variable in self._variables.items():
                variable.set(values.get(attr, ""))
            self._enable_edit_panel(task is not None)
        finally:
            self._changing = False
        self._update_buttons()

    def _capture(self):
        """Mémorise le texte sans modifier les objets Task ni le disque."""
        if self._changing or self._saving:
            return
        iid = self._selected_item
        task = self._task_map.get(iid)
        if task is None or not self._template_tree.exists(iid):
            return
        values = {attr: var.get() for attr, var in self._variables.items()}
        changes = {attr: value for attr, value in values.items()
                   if value != self._task_value(task, attr)}
        if changes:
            self._edits[id(task)] = changes
        else:
            self._edits.pop(id(task), None)
        self._template_tree.item(iid, text=values["subject"])

    def _on_value_changed(self, *args):
        """Réagit à toute modification d'une variable Tcl."""
        self._capture()

    def _edit_template(self, event=None):
        """Affiche le modèle actuellement sélectionné."""
        self.on_selection_changed(event)

    def _select_root(self):
        """Retourne l'identifiant sélectionné seulement s'il est une racine."""
        iid = self._GetSelection()
        return iid if iid and not self._template_tree.parent(iid) else None

    def _update_buttons(self):
        """Active les commandes selon la sélection et la position de la racine."""
        iid = self._select_root()
        index = self._template_tree.index(iid) if iid is not None else -1
        for button, enabled in ((self._btnDelete, iid is not None),
                                (self._btnUp, index > 0),
                                (self._btnDown, 0 <= index < len(self._roots) - 1)):
            button.state(["!disabled" if enabled else "disabled"])

    def _select_item(self, iid):
        """Sélectionne et affiche une ligne sans attendre l'événement virtuel."""
        self._capture()
        if iid:
            self._template_tree.selection_set(iid)
            self._template_tree.focus(iid)
            self._template_tree.see(iid)
        else:
            selection = self._template_tree.selection()
            if selection:
                self._template_tree.selection_remove(*selection)
        self.on_selection_changed()

    def on_delete(self, event=None):
        """Supprime une racine et ses brouillons, sans toucher à la persistance."""
        iid = self._select_root()
        if iid is None or self._saving:
            return
        self._capture()
        index = self._template_tree.index(iid)
        del self._roots[index]
        descendants = [iid]
        for item in descendants:
            descendants.extend(self._template_tree.get_children(item))
        self._selected_item = None
        for item in descendants:
            task = self._task_map.pop(item)
            self._edits.pop(id(task), None)
        self._template_tree.delete(iid)
        roots = self._template_tree.get_children()
        self._select_item(roots[min(index, len(roots) - 1)] if roots else None)

    def _move(self, delta):
        """Déplace une racine avec toute sa branche et conserve ses identifiants."""
        iid = self._select_root()
        if iid is None or self._saving:
            return
        self._capture()
        i = self._template_tree.index(iid)
        j = i + delta
        if 0 <= j < len(self._roots):
            self._roots.insert(j, self._roots.pop(i))
            self._template_tree.move(iid, self._tree_root, j)
            self._select_item(iid)

    def on_up(self, event=None):
        """Remonte la racine sélectionnée d'une position."""
        self._move(-1)

    def on_down(self, event=None):
        """Descend la racine sélectionnée d'une position."""
        self._move(1)

    def on_add(self, event=None):
        """Ajoute un nouveau modèle vide en mémoire et sélectionne son sujet."""
        if self._saving:
            return
        self._capture()
        task = Task(subject=_("New task template"))
        for attr, label, legacy_name in _DATE_FIELDS:
            setattr(task, attr, None)
        self._roots.append(task)
        iid = self._append_template(self._tree_root, task)
        self._select_item(iid)
        self._subjectCtrl.focus_set()
        self._subjectCtrl.selection_range(0, "end")
        return iid

    def _first_invalid(self):
        """Recherche un champ invalide dans tous les modèles, enfants compris."""
        for iid, task in self._task_map.items():
            values = self._values(task)
            for attr, label, _ in _DATE_FIELDS:
                if not TimeExpressionEntry.isValid(values[attr]):
                    return iid, attr, label
        return None

    def _apply_edits(self, undo):
        """Applique les brouillons aux tâches en enregistrant les anciennes valeurs."""
        for task in self._task_map.values():
            for attr, value in self._edits.get(id(task), {}).items():
                if attr == "subject":
                    undo.append((task, attr, task.subject()))
                    task.setSubject(value)
                else:
                    undo.append((task, attr, getattr(task, attr, _MISSING)))
                    setattr(task, attr, value.strip() or None)

    @staticmethod
    def _restore_edits(undo):
        """Restaure au mieux les propriétés éditées après un échec de sauvegarde."""
        for task, attr, old in reversed(undo):
            try:
                if attr == "subject":
                    task.setSubject(old)
                elif old is _MISSING:
                    if hasattr(task, attr):
                        delattr(task, attr)
                else:
                    setattr(task, attr, old)
            except Exception:
                log.exception("Could not restore template attribute %s", attr)

    def on_ok(self, event=None):
        """Valide tous les brouillons puis demande une sauvegarde groupée.

        En cas d'échec, la boîte reste ouverte et les brouillons sont conservés.
        Aucun appel à addTemplate() n'a lieu avant la validation.
        """
        if self._saving:
            return False
        self._capture()
        invalid = self._first_invalid()
        if invalid is not None:
            iid, attr, label = invalid
            self._select_item(iid)
            messagebox.showerror(_("Error"), _("Invalid time expression") + ": " + _(label), parent=self)
            self._controls_by_attr[attr].focus_set()
            return False
        undo = []
        self._saving = True
        try:
            self._apply_edits(undo)
            self._templates.replaceTemplates(self._roots)
        except Exception:
            self._restore_edits(undo)
            log.exception("Could not save templates")
            messagebox.showerror(_("Error"), _("Could not save templates. Check files before retrying."), parent=self)
            return False
        finally:
            self._saving = False
        self.result = True
        self.destroy()
        return True

    def on_cancel(self, event=None):
        """Ferme la boîte sans appliquer les brouillons ni écrire les fichiers."""
        if not self._saving:
            self.result = False
            self.destroy()
        return "break"

    def Show(self, show=True):
        """Affiche le dialogue sans lancer une seconde boucle d'événements."""
        if show:
            self.deiconify()
            self.lift()
        else:
            self._release_grab()
            self.withdraw()
        return bool(show)

    def _on_map(self, event=None):
        """Prend le grab local quand la fenêtre devient effectivement visible."""
        if event is not None and event.widget is not self:
            return
        if self._owns_grab:
            return
        try:
            previous = self.grab_current()
            if previous is not None and previous is not self:
                self._previous_grab = previous
                self._previous_grab_status = previous.grab_status()
            self.grab_set()
            self._owns_grab = True
            self._template_tree.focus_set()
        except tk.TclError:
            log.debug("Template dialog could not acquire grab", exc_info=True)

    def _release_grab(self):
        """Libère le grab et restaure celui d'un éventuel dialogue parent."""
        if not self._owns_grab:
            return
        try:
            current = self.grab_current()
            if current is self:
                self.grab_release()
            if current is self or current is None:
                previous = self._previous_grab
                if previous is not None and previous.winfo_viewable():
                    if self._previous_grab_status == "global":
                        previous.grab_set_global()
                    else:
                        previous.grab_set()
        except tk.TclError:
            log.debug("Template dialog grab already released", exc_info=True)
        finally:
            self._owns_grab = False
            self._previous_grab = None
            self._previous_grab_status = None

    def _on_destroy(self, event):
        """Nettoie les traces et le grab même lors de la fermeture du parent."""
        if event.widget is not self:
            return
        self._release_grab()
        for variable, trace_id in self._traces:
            variable.trace_remove("write", trace_id)
        self._traces.clear()

    def destroy(self):
        """Libère le grab avant la destruction des widgets Tk."""
        self._release_grab()
        super().destroy()

    # Noms historiques conservés, sans réintroduire d'objets ou événements wx.
    enableEditPanel = _enable_edit_panel
    appendTemplate = _append_template
    onValueChanged = _on_value_changed
    OnSelectionChanged = on_selection_changed
    _on_tree_select = on_selection_changed
    onDelete = on_delete
    OnUp = on_up
    OnDown = on_down
    onAdd = on_add
    ok = on_ok
    cancel = on_cancel
