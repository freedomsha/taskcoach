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

Conversion vers Tkinter de templates.py.

Classe principale : TemplatesDialog

Cette classe implémente une boîte de dialogue pour la gestion des modèles de tâches
dans l'application Task Coach.
Elle permet de visualiser, modifier et supprimer des modèles de tâches existants,
ainsi que d'en créer de nouveaux.

Fonctionnalités principales

    Affichage d'une liste d'arborescence pour parcourir les modèles de tâches.
    Edition des propriétés d'un modèle de tâche sélectionné (sujet, dates de début, d'échéance, d'achèvement et de rappel).
    Suppression d'un modèle de tâche sélectionné.
    Déplacement d'un modèle de tâche vers le haut ou le bas dans la liste.
    Ajout d'un nouveau modèle de tâche.
    Sauvegarde des modifications apportées aux modèles de tâches.

Classes et méthodes utilisées

    TimeExpressionEntry : Une classe dérivée de wx.TextCtrl permettant la saisie et la validation d'expressions temporelles.
    createTemplateList : Crée la liste d'arborescence pour afficher les modèles de tâches.
    createTemplateEntries : Crée les champs d'édition pour les propriétés d'un modèle de tâche.
    enableEditPanel : Active ou désactive les champs d'édition en fonction de la sélection d'un modèle.
    appendTemplate : Ajoute un modèle de tâche et ses enfants à la liste d'arborescence.
    onValueChanged : Gère les modifications apportées aux champs d'édition d'un modèle de tâche.
    OnSelectionChanged : Gère la sélection d'un modèle de tâche dans la liste, met à jour les champs d'édition et active/désactive les boutons de suppression et de déplacement.
    onDelete : Supprime le modèle de tâche sélectionné.
    OnUp : Déplace le modèle de tâche sélectionné vers le haut dans la liste.
    OnDown : Déplace le modèle de tâche sélectionné vers le bas dans la liste.
    onAdd : Ajoute un nouveau modèle de tâche vide à la liste.
    ok : Sauvegarde les modifications apportées aux modèles de tâches lors de la validation de la boîte de dialogue.

Méthodes liées à l'interface utilisateur :

    createTemplateList, createTemplateEntries, createButton : Ces méthodes sont responsables de la construction de l'interface graphique de la boîte de dialogue, en créant les différents éléments tels que la liste d'arborescence, les champs de saisie et les boutons.
    enableEditPanel : Active ou désactive les champs d'édition en fonction de la sélection de l'utilisateur.
    appendTemplate : Ajoute un nouveau nœud à l'arbre des modèles de tâches.

Méthodes liées à la gestion des modèles de tâches :

    onValueChanged, OnSelectionChanged : Ces méthodes gèrent les événements utilisateur, tels que la modification du contenu d'un champ de saisie ou la sélection d'un élément dans la liste. Elles mettent à jour l'état interne de l'application en conséquence.
    onDelete, OnUp, OnDown, onAdd : Ces méthodes permettent à l'utilisateur de modifier la structure de l'arbre des modèles de tâches en supprimant, déplaçant ou ajoutant des éléments.
    ok : Cette méthode est appelée lorsque l'utilisateur clique sur le bouton "OK" de la boîte de dialogue. Elle sauvegarde les modifications apportées aux modèles de tâches.

Dialogues Tkinter pour la gestion des modèles.
Basé sur le fichier templates.py original de Task Coach.
"""
# Le fichier templates.py est beaucoup plus complexe, car
# il gère à la fois l'interface utilisateur
# (boîte de dialogue, liste d'arborescence, champs de saisie)
# et la logique de l'application (gestion des modèles, sauvegarde).
#
# J'ai réécrit le code pour utiliser Tkinter et sa bibliothèque ttk.
# Voici les principaux changements que j'ai effectués :
#
#     TemplatesDialog : Converti en une classe TemplatesDialog basée sur tk.Toplevel.
#     Elle est modale et gère la disposition des widgets.
#
#     TimeExpressionEntry : Converti en une classe TimeExpressionEntry basée sur ttk.Entry.
#     La validation de l'entrée est gérée par la méthode _onTextChanged.
#
#     TreeCtrl : J'ai utilisé ttk.Treeview pour l'affichage de l'arborescence.
#
#     Glisser-déposer : Le déplacement des éléments dans la liste (OnUp, OnDown)
#     est géré par la logique du Treeview. J'ai également créé des méthodes pour
#     ajouter (onAdd), supprimer (onDelete) et mettre à jour les éléments.
#
#     Passage de données : J'ai remplacé l'utilisation de wx.TreeItemData par
#     une approche plus simple où les objets de tâche sont stockés directement
#     dans un dictionnaire, lié à l'ID de l'élément de l'arborescence.
#
# Comme le fichier original dépend de plusieurs modules
# (thirdparty.deltaTime, domain.task, persistence, operating_system),
# j'ai dû créer des simulations simplifiées de ces classes et fonctions
# pour que le code soit auto-suffisant et exécutable.
# Vous devrez les remplacer par vos versions réelles pour intégrer ce code dans votre projet.

# Voici un aperçu des modifications :
#
#     Imports : J'ajouterai les imports pour Task, TemplateList, operating_system, nlTimeExpression et le traducteur _ à partir des fichiers que vous avez fournis.
#
#     Initialisation : J'adapterai l'initialisation de la classe TemplatesDialog pour utiliser l'objet TemplateList réel (que j'ai simulé par un chargement initial dans la méthode _init__) et la classe Task.
#
#     Fonctionnalités manquantes : J'implémenterai une version simplifiée des méthodes on_delete et _edit_template (pour l'édition du sujet) pour que la boîte de dialogue soit fonctionnelle, en alignement avec la logique de templates.py. J'ai également ajusté la logique de déplacement pour mieux correspondre à l'original.

# J'ai mis à jour le fichier templatestk.py en ajoutant les imports demandés, en implémentant la logique d'édition et de suppression (pour les tâches racines uniquement, pour rester cohérent avec l'original), et en corrigeant les méthodes de déplacement pour qu'elles mettent à jour à la fois le ttk.Treeview et l'objet TemplateList sous-jacent.
#
# Pour tester cette version, assurez-vous que les fichiers task.py, templatelist.py et __init__.py (qui contient la fonction _) sont accessibles par l'importateur Python. J'ai ajouté un bloc if __name__ == "__main__": pour vous permettre de lancer la boîte de dialogue pour la tester.

#
import logging
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, Toplevel, StringVar, Label, Entry, Button, LEFT, RIGHT
from typing import Any, Callable, Dict, List

# --- Imports des fichiers fournis par l'utilisateur ---
# Task
from taskcoachlib.domain.task.task import Task

# TemplateList
from taskcoachlib.persistence.templatelist import TemplateList

# Traduction (_)
from taskcoachlib.i18n import _

# Autres imports demandés
from taskcoachlib import operating_system
from taskcoachlib.thirdparty import deltaTime
nlTimeExpression = deltaTime.nlTimeExpression

log = logging.getLogger(__name__)

# # --- SIMULATIONS DE MODULES POUR LA DÉMONSTRATION ---
# # Dans votre code, vous importeriez les modules réels.
# class Task:
#     def __init__(self, subject: str):
#         self._subject = subject
#         self._children: List[Task] = []
#         self.plannedstartdatetmpl = None
#         self.duedatetmpl = None
#         self.completiondatetmpl = None
#         self.remindertmpl = None
#
#     def subject(self) -> str:
#         return self._subject
#
#     def setSubject(self, subject: str):
#         self._subject = subject
#
#     def get_domain_children(self) -> List['Task']:
#         return self._children
#
#
# class TemplateList:
#     def __init__(self, templates: List[Task]):
#         self._templates = templates
#
#     def tasks(self) -> List[Task]:
#         return self._templates
#
#     def addTemplate(self, template: Task) -> Task:
#         self._templates.append(template)
#         return template
#
#     def deleteTemplate(self, index: int):
#         del self._templates[index]
#
#     def swapTemplates(self, index1: int, index2: int):
#         self._templates[index1], self._templates[index2] = self._templates[index2], self._templates[index1]
#
#     def save(self):
#         print("Les modèles ont été sauvegardés.")
#
#
# # Simuler le module i18n
# def _(text):
#     return text


class TimeExpressionEntry(ttk.Entry):
    """Champ validant une expression temporelle sans option Tk invalide."""
    def __init__(self,parent,**kwargs):
        super().__init__(parent,**kwargs); self.is_valid=True
        style=ttk.Style(self); style.map('TemplateExpression.TEntry',fieldbackground=[('invalid','#fff0f0')]); self.configure(style='TemplateExpression.TEntry')
        self.bind('<KeyRelease>',self._onTextChanged,add='+'); self.bind('<FocusOut>',self._onTextChanged,add='+')
    @staticmethod
    def isValid(value):
        if not value: return True
        try: return 'calculatedTime' in nlTimeExpression.parseString(value,parseAll=True)
        except Exception: return False
    def _onTextChanged(self,event=None):
        self.is_valid=self.isValid(self.get()); self.state(['!invalid' if self.is_valid else 'invalid']); self.event_generate('<<TimeExpressionChanged>>')


class TemplatesDialog(tk.Toplevel):
    """Édite les modèles en mémoire ; aucune écriture avant validation."""
    def __init__(self,parent,settings=None,*args,**kwargs):
        super().__init__(parent,*args,**kwargs); self.title(_('Task Templates')); self.transient(parent)
        if settings is None: raise ValueError('Settings ou TemplateList requis')
        self._templates=TemplateList(settings.pathToTemplatesDir()) if hasattr(settings,'pathToTemplatesDir') else settings
        self._original=list(self._templates.tasks()); self._roots=list(self._original); self._edits={}; self._task_map={}; self._selected_item=None; self._changing=False
        self._create_widgets(); self._load_templates_into_tree(); self.protocol('WM_DELETE_WINDOW',self.on_cancel); self.bind('<Escape>',lambda e:self.on_cancel()); self.grab_set()
    def _create_widgets(self):
        self.geometry('850x440'); body=ttk.Frame(self,padding=10); body.pack(fill='both',expand=True)
        left=ttk.Frame(body); left.pack(side='left',fill='both',expand=True)
        self._template_tree=ttk.Treeview(left,selectmode='browse',show='tree'); self._template_tree.pack(side='left',fill='both',expand=True); scroll=ttk.Scrollbar(left,command=self._template_tree.yview); scroll.pack(side='right',fill='y'); self._template_tree.configure(yscrollcommand=scroll.set); self._template_tree.bind('<<TreeviewSelect>>',self.on_selection_changed)
        self._edit_panel=ttk.Frame(body,padding=10); self._edit_panel.pack(side='left',fill='both',expand=True); self._create_template_entries(self._edit_panel); self._enable_edit_panel(False)
        buttons=ttk.Frame(self,padding=8); buttons.pack(fill='x')
        for label,cb in [(_('Add'),self.on_add),(_('Delete'),self.on_delete),(_('Up'),self.on_up),(_('Down'),self.on_down),(_('Cancel'),self.on_cancel),(_('OK'),self.on_ok)]: ttk.Button(buttons,text=label,command=cb).pack(side='left',padx=3)
    def _create_template_entries(self,parent):
        self._task_controls={}
        for row,(attr,label) in enumerate([('subject',_('Subject')),('plannedstartdatetmpl',_('Planned start date')),('duedatetmpl',_('Due date')),('completiondatetmpl',_('Completion date')),('remindertmpl',_('Reminder'))]):
            ttk.Label(parent,text=label).grid(row=row,column=0,sticky='w'); ctrl=(ttk.Entry if attr=='subject' else TimeExpressionEntry)(parent); ctrl.grid(row=row,column=1,sticky='ew',pady=4); ctrl.bind('<KeyRelease>',self._on_value_changed,add='+'); ctrl.bind('<FocusOut>',self._on_value_changed,add='+'); self._task_controls[ctrl]=attr
        parent.columnconfigure(1,weight=1)
    def _enable_edit_panel(self,enable):
        for c in self._task_controls: c.state(['!disabled' if enable else 'disabled'])
    def _load_templates_into_tree(self):
        self._template_tree.delete(*self._template_tree.get_children()); self._task_map.clear()
        for task in self._roots: self._append_template('',task)
    def _populate_tree(self): self._load_templates_into_tree()
    def _append_template(self,parent_id,task):
        iid=self._template_tree.insert(parent_id,'end',text=self._edits.get(id(task),{}).get('subject',task.subject()),open=True); self._task_map[iid]=task
        for child in task.children(): self._append_template(iid,child)
        return iid
    def on_selection_changed(self,event=None):
        self._capture(); selected=self._template_tree.selection(); self._selected_item=selected[0] if selected else None; self._enable_edit_panel(bool(selected))
        if selected:
            task=self._task_map[selected[0]]; edited=self._edits.get(id(task),{}); self._changing=True
            try:
                for ctrl,attr in self._task_controls.items():
                    value=edited.get(attr,task.subject() if attr=='subject' else getattr(task,attr,None)); ctrl.delete(0,'end'); ctrl.insert(0,value or '')
                    if isinstance(ctrl,TimeExpressionEntry): ctrl.state(['!invalid' if ctrl.isValid(ctrl.get()) else 'invalid'])
            finally: self._changing=False
    _on_tree_select=on_selection_changed
    def _capture(self):
        if self._changing or self._selected_item not in self._task_map: return
        task=self._task_map[self._selected_item]; values={attr:ctrl.get() for ctrl,attr in self._task_controls.items()}; self._edits[id(task)]=values; self._template_tree.item(self._selected_item,text=values['subject'])
    def _on_value_changed(self,event=None): self._capture()
    def _edit_template(self,event=None): self.on_selection_changed(event)
    def _select_root(self):
        iid=self._selected_item
        return iid if iid and not self._template_tree.parent(iid) else None
    def on_delete(self):
        iid=self._select_root()
        if iid is None: return
        self._roots.remove(self._task_map[iid]); self._selected_item=None; self._load_templates_into_tree(); self._enable_edit_panel(False)
    def _move(self,delta):
        iid=self._select_root()
        if iid is None: return
        i=self._template_tree.index(iid); j=i+delta
        if 0<=j<len(self._roots): self._roots[i],self._roots[j]=self._roots[j],self._roots[i]; self._template_tree.move(iid,'',j)
    def on_up(self): self._move(-1)
    def on_down(self): self._move(1)
    def on_add(self):
        self._capture(); task=Task(subject=_('New task template')); self._roots.append(task); iid=self._append_template('',task); self._template_tree.selection_set(iid); self._template_tree.see(iid); self.on_selection_changed()
    def on_ok(self):
        self._capture()
        for task in self._task_map.values():
            values=self._edits.get(id(task),{})
            if any(attr!='subject' and not TimeExpressionEntry.isValid(value) for attr,value in values.items()): messagebox.showerror(_('Error'),_('Invalid time expression'),parent=self); return
        try:
            for task in self._task_map.values():
                for attr,value in self._edits.get(id(task),{}).items():
                    if attr=='subject': task.setSubject(value)
                    else: setattr(task,attr,value or None)
            roots=[]
            for task in self._roots:
                roots.append(task if task in self._original else self._templates.addTemplate(task))
            for i in reversed(range(len(self._templates.tasks()))):
                if self._templates.tasks()[i] not in roots: self._templates.deleteTemplate(i)
            for i,task in enumerate(roots):
                j=self._templates.tasks().index(task)
                if i!=j: self._templates.swapTemplates(i,j)
            self._templates.save()
        except Exception:
            log.exception('Could not save templates'); messagebox.showerror(_('Error'),_('Could not save templates. Check files before retrying.'),parent=self); return
        self.destroy()
    def on_cancel(self): self.destroy()
    ok=on_ok; cancel=on_cancel


# --- Code pour l'exécution et le test (optionnel) ---
if __name__ == "__main__":
    # Ce bloc de code simule le setup nécessaire pour exécuter la boîte de dialogue
    # Veuillez vous assurer que les fichiers task.py, templatelist.py et __init__.py
    # sont présents dans le même répertoire ou dans le PYTHONPATH pour que cela fonctionne.

    root = tk.Tk()
    root.title("Task Coach Main Window (Simulated)")
    # root.withdraw()  # Cacher la fenêtre principale

    # --- CORRECTION DE L'ERREUR 'settings' MANQUANT ---
    # La classe Task essaie probablement d'accéder à Task.settings.
    # Nous ajoutons un mock d'objet settings minimaliste à la classe Task.
    class MockSettings:
        """Objet factice (mock) pour simuler les paramètres de l'application."""
        def get(self, key, default=None):
            if key == 'defaulttaskduedate':  # Exemple de clé que Task pourrait chercher
                return None
            return default

        def getint(self, section, key):
            """Simule la lecture d'une valeur entière depuis les paramètres."""
            # D'après la trace d'erreur, Task cherche 'duesoonhours'
            if key == 'duesoonhours' and section == 'behavior':
                # Retourner une valeur par défaut raisonnable (par exemple, 48 heures)
                return 48
            # Si d'autres clés entières sont nécessaires, ajoutez-les ici.
            return 0  # Retourner 0 par défaut pour les autres entiers inconnus

        def isSettingEnabled(self, key):
            # Simuler que l'option d'attacher des tâches est désactivée par défaut
            if key == 'task.autocreatesubtaskfromtemplate':
                return False
            return False  # Retourner False pour les autres paramètres inconnus

    # Attacher l'instance de MockSettings à la classe Task
    Task.settings = MockSettings()
    # --------------------------------------------------

    # Simuler une TemplateList (nécessite un chemin valide)
    # Dans un environnement de test, assurez-vous que le dossier 'temp_templates' existe.
    # Pour un test simple, nous allons créer des modèles mockés si TemplateList n'est pas fonctionnelle.

    # Création d'un répertoire temporaire pour les tests de TemplateList
    import tempfile
    test_path = tempfile.mkdtemp()

    try:
        # Initialiser une TemplateList
        templates = TemplateList(test_path)

        # Si la TemplateList est vide, ajouter quelques modèles pour le test
        if not templates.tasks():
            t1 = templates.addTemplate(Task(subject=_("Template 1 (Root)")))
            t2 = templates.addTemplate(Task(subject=_("Template 2 (Root)")))
            t1.addChild(Task(subject=_("Sub-Template 1.1")))
            t1.addChild(Task(subject=_("Sub-Template 1.2")))

        dialog = TemplatesDialog(root, templates)
        root.mainloop()

        # Nettoyage
        import shutil
        shutil.rmtree(test_path)


    except Exception as e:
        # Affiche l'erreur complète pour le débogage si un autre problème survient
        import traceback
        print(f"Impossible d'exécuter l'exemple de TemplatesDialog. Assurez-vous que TemplateList est correctement implémentée. Erreur: {e}")
        # print(sys.exc_info())  # Commenté car sys.exc_info() n'est pas fiable en Python 3
        # Afficher la trace complète pour une meilleure compréhension
        traceback.print_exc(file=sys.stdout)
        root.destroy()
