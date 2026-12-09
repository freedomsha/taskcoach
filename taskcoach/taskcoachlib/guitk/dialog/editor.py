# -*- coding: utf-8 -*-

"""
Task Coach - Votre gestionnaire de tâches amical
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2012 Nicola Chiapolini <nicola.chiapolini@physik.uzh.ch>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Carl Zmola <zmola@acm.org>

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


Module `editor.py` - Gère les pages d'édition des objets dans Task Coach.

Ce module contient diverses classes pour représenter des pages d'édition pour différents
types d'objets (tâches, catégories, notes, etc.) dans Task Coach. Il fournit également
les mécanismes pour observer les changements sur ces objets et les refléter dans
l'interface utilisateur.
"""

# C'est un bon point de départ car il gère les boîtes de dialogue d'édition pour divers objets.
#
# Voici une première version convertie en utilisant le module tkinter et tkinter.ttk pour une apparence plus moderne. J'ai gardé les commentaires en français pour plus de clarté. Notez que j'ai dû simplifier certaines fonctionnalités de WxPython, car elles n'ont pas d'équivalent direct dans Tkinter. J'ai aussi ajouté des commentaires expliquant les choix de conception et les différences entre les deux frameworks.

# Ce code fournit un point de départ fonctionnel pour la migration. Il imite la structure de classes de votre fichier editor.py tout en utilisant les widgets et la logique de Tkinter.
#
# Points clés de la conversion :
#
#     Classes de dialogue : wx.Dialog est remplacé par tk.Toplevel pour créer une fenêtre de dialogue séparée.
#
#     Widgets : wx.Notebook est remplacé par ttk.Notebook. Les autres widgets comme wx.TextCtrl et wx.StaticText sont remplacés par ttk.Entry et ttk.Label.
#
#     Gestion des événements : Les liaisons Bind de wxPython sont remplacées par la méthode bind de Tkinter.
#
#     Structure de classe : L'approche modulaire avec les classes Page et Editor est maintenue, ce qui facilite la migration.

# En examinant votre fichier editortk.py, je vois que c'est un bon début de conversion, mais il y a plusieurs points importants à améliorer pour maintenir la fidélité avec l'architecture complexe d'editor.py. Voici mes observations :
# Points positifs
#
# La structure de base avec les classes Page et Editor est correcte
# L'utilisation de ttk.Notebook pour remplacer wx.Notebook est appropriée
# La gestion des événements avec bind suit la logique Tkinter
#
# Problèmes majeurs identifiés
# 1. Architecture simplifiée à l'excès
# Votre version actuelle ne capture pas la complexité de l'original :
# # Dans editor.py, il y a une hiérarchie complexe :
# class Page(patterns.Observer, widgets.BookPage):  # Héritage multiple
# class PageWithViewer(Page):  # Pages avec visualiseurs intégrés
# class EditBook(widgets.Notebook):  # Conteneur de pages avec gestion des perspectives
# 2. Gestion des objets de domaine
# L'original gère des collections d'items avec synchronisation :
# # editor.py
# def __init__(self, items, parent, settings, *args, **kwargs):
#     self.items = items  # Liste d'objets, pas un seul
#     self._subjectSync = attributesync.AttributeSync(...)
# Votre version ne gère qu'un seul item par page.
# 3. Pages manquantes
# L'original a de nombreuses pages spécialisées que vous n'avez pas encore converties :
#
# DatesPage, ProgressPage, BudgetPage
# CategoriesPage, NotesPage, AttachmentsPage
# Pages avec visualiseurs complexes
#
# Suggestions d'amélioration :
# Corrections architecturales importantes
# 1. Gestion des collections d'items
# # Au lieu de gérer un seul item par page
# self.items = items  # Liste d'objets comme dans l'original
# 2. Structure de pages plus fidèle
#
# Ajout de addEntry() pour gérer la mise en page
# Système de entries() pour retrouver les widgets
# Gestion des flags et options de croissance
#
# 3. Pages spécialisées complètes
#
# TaskSubjectPage avec gestion de priorité
# CategorySubjectPage avec sous-catégories exclusives
# AttachmentSubjectPage avec sélection de fichiers
#
# 4. EditBook fidèle à l'original
#
# Utilise ttk.Notebook correctement
# Gère les pages selon le type d'objet
# Support pour l'édition multiple conditionnelle
#
# Points restants à implémenter
# 1. Pages manquantes
# Vous devrez encore ajouter :
#
# DatesPage, ProgressPage, BudgetPage
# CategoriesPage, NotesPage, AttachmentsPage (avec visualiseurs)
# TaskAppearancePage
#
# 2. Synchronisation des données
# L'original utilise attributesync.AttributeSync. Vous devrez implémenter :
# class AttributeSync:
#     """Synchronise les widgets Tkinter avec les objets de domaine"""
#     def __init__(self, attr_name, widget, initial_value, items, command_class, event, event_type):
#         # Implémentation de la synchronisation
#         pass
# 3. Gestion des événements
# Remplacer le système patterns.Observer de l'original par les événements Tkinter.
# 4. Perspectives et configuration
# L'original sauvegarde la disposition des pages. Vous pourriez utiliser :
# def save_perspective(self):
#     """Sauvegarde l'état actuel de l'interface"""
#     pass
#

# Voici une approche pour convertir ces classes, en tenant compte des
# équivalents Tkinter et des défis potentiels :
#
# TaskAppearancePage :
#
# Objectif : Gérer l'apparence des tâches (couleur, police, icône).
# editor.py : Utilise wx.ColourDialog, wx.FontDialog, et des contrôles personnalisés (entry.ColorEntry, entry.FontEntry, entry.IconEntry).
# editortk.py : Implémentation de base définie.
# Conversion :
# Remplacer wx.ColourDialog par tk.colorchooser.askcolor.
# Remplacer wx.FontDialog par tk.fontchooser.askfont (peut nécessiter une installation séparée).
# Adapter ou recréer les contrôles personnalisés avec des widgets Tkinter standard (par exemple, ttk.Frame, ttk.Label, ttk.Entry, ttk.Button).
#
# DatesPage :
#
# Objectif : Éditer les dates liées aux tâches (début planifié, échéance, etc.).
# editor.py : ,  Utilise smartdatetimectrl (probablement un contrôle date/heure personnalisé de taskcoachlib).
# editortk.py : Non implémenté.
# Conversion :
#
# Rechercher un équivalent Tkinter pour smartdatetimectrl ou utiliser tkcalendar (nécessite une installation séparée) ou ttk.DateEntry.
# Gérer les options relatives de date/heure avec des menus déroulants ou des entrées Tkinter.
#
# ProgressPage :
#
# Objectif : Suivre et modifier l'avancement d'une tâche (pourcentage d'achèvement).
# editor.py : Utilise un contrôle personnalisé entry.PercentageEntry.
# editortk.py : Non implémenté.
# Conversion :
# Remplacer entry.PercentageEntry par un ttk.Scale (curseur) ou une combinaison de ttk.Entry et ttk.Spinbox.
#
# BudgetPage :
#
# Objectif : Gérer le budget alloué à une tâche (coûts prévus, dépenses réelles).
# editor.py : Utilise entry.TimeDeltaEntry et entry.AmountEntry (contrôles personnalisés).
# editortk.py : Non implémenté.
# Conversion :
#
# Remplacer entry.TimeDeltaEntry par une combinaison de ttk.Entry et de sélecteurs d'unité (jours, heures, minutes).
# Remplacer entry.AmountEntry par ttk.Entry avec validation d'entrée.
#
# PageWithViewer :
#
# Objectif : Classe de base pour les pages qui affichent un visualiseur (catégories, notes, pièces jointes, prérequis).
# editor.py : Agit comme une classe de base abstraite.
# editortk.py : Ne semble pas avoir cette notion, il faudra l'implémenter.
# Conversion :
# Créer une classe de base PageWithViewer en Tkinter qui gère la création et l'intégration d'un widget "visualiseur" (par exemple, un ttk.Treeview ou une zone de texte).
#
# EffortPage :
#
# Objectif : Gérer l'effort alloué à une tâche (suivi du temps).
# editor.py : Utilise EffortViewer (un contrôle personnalisé).
# editortk.py : Non implémenté.
# Conversion :
# Adapter EffortViewer en utilisant ttk.Treeview ou un autre widget d'affichage de liste Tkinter.
# Gérer les actions de suivi du temps avec des boutons et des mises à jour d'interface.
#
# LocalCategoryViewer, CategoriesPage :
#
# Objectif : Afficher et gérer les catégories associées à un objet.
# editor.py : Utilise BaseCategoryViewer et un wx.CheckListBox.
# editortk.py : Non implémenté.
# Conversion :
# Remplacer wx.CheckListBox par un ttk.Treeview avec des cases à cocher.
# Adapter la logique de BaseCategoryViewer pour Tkinter.
#
# LocalAttachmentViewer, AttachmentsPage :
#
# Objectif : Afficher et gérer les pièces jointes associées à un objet.
# editor.py : Utilise AttachmentViewer (un contrôle personnalisé).
# editortk.py : Non implémenté.
# Conversion :
# Adapter AttachmentViewer en utilisant ttk.Treeview ou un autre widget d'affichage de liste Tkinter.
# Gérer les actions d'ouverture, de suppression et de modification des pièces jointes.
#
# LocalNoteViewer, NotesPage :
#
# Objectif : Afficher et gérer les notes associées à un objet.
# editor.py : Utilise BaseNoteViewer (un contrôle personnalisé).
# editortk.py : Non implémenté.
# Conversion :
# Adapter BaseNoteViewer en utilisant tk.Text ou un autre widget d'affichage de texte Tkinter.
# Gérer les actions d'ajout, de suppression et de modification des notes.
#
# LocalPrerequisiteViewer, PrerequisitesPage :
#
# Objectif : Afficher et gérer les prérequis d'une tâche.
# editor.py : Utilise CheckableTaskViewer (un contrôle personnalisé).
# editortk.py : Non implémenté.
# Conversion :
# Remplacer CheckableTaskViewer par un ttk.Treeview avec des cases à cocher.
#
# EffortEditBook :
#
# Objectif : Fournir une interface d'édition pour les entrées d'effort.
# editor.py : Gère la sélection des tâches, les heures de début et de fin, et la description de l'effort.
# editortk.py : Non implémenté.
# Conversion :
# Créer une classe EffortEditBook en Tkinter qui utilise les widgets appropriés
# (par exemple, ttk.Combobox pour la sélection des tâches,
# ttk.Entry pour les heures de début et de fin,
# tk.Text pour la description).

# Puisque nous n'avons pas la version Tkinter complète de tous les widgets personnalisés (ColorEntry, FontEntry, IconEntry) ni du système de synchronisation (AttributeSync), je vais créer des versions simplifiées (mocks) en Tkinter pour ces contrôles personnalisés. Cela permettra à la page d'être fonctionnelle et de refléter la structure de l'original en wxPython.
#
# Pour que la nouvelle page fonctionne, nous devons également ajouter
# une implémentation simplifiée de la méthode addEntry
# (qui gère la mise en page en grille) à la classe de base Page de editortk.py,
# si elle n'existe pas déjà. Je vais supposer que vous avez une classe Page
# basée sur ttk.Frame et que je dois ajouter les utilitaires.


import logging
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
from tkinter import colorchooser, font as tk_font  # Ajout pour l'apparence
from tkinter import simpledialog, messagebox  # (Utile pour les mocks)
from abc import ABC, abstractmethod
from pubsub import pub

from taskcoachlib.i18n import _
from taskcoachlib import (
    meta,
    widgetstk,
    patterns,
    command,
    operating_system,
    render,
)
from taskcoachlib.guitk.dialog import entrytk as entry
from taskcoachlib.guitk.dialog import attributesynctk as attributesync

# L'import devient local dans LocalCategoryViewer

# ImportError: cannot import name 'CheckableTaskViewer' from partially initialized module 'taskcoachlib.guitk.viewer.tasktk' (most likely due to a circular import)
from taskcoachlib.domain import task, date, note, attachment

# from taskcoachlib.widgetstk import notebooktk, textctrltk, dialogtk, datectrltk

log = logging.getLogger(__name__)

# Note sur la migration :
# Tkinter ne dispose pas des concepts de "SizedDialog", "Notebook" ou "EditBook"
# de manière native. Nous utilisons des widgets standard de Tkinter et des
# classes pour imiter ces fonctionnalités.
# Le modèle de gestion d'événements est basé sur les `bind` de Tkinter,
# et non sur les `Bind` de wxPython.


# class Page(ttk.Frame):
class Page(patterns.Observer, ttk.Frame):
    """Page d’édition, propriétaire des synchronisations et abonnements."""
    pageName, pageTitle, pageIcon, columns = 'base', 'Base Page', None, 2
    def __init__(self, items, parent, settings=None, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.items = list(items)
        if not self.items: raise ValueError('Aucun objet à éditer')
        self.settings = settings
        self.entries_dict = {}
        self._next_row = 0
        self._closed = False
        self._subscriptions = []
        self.columnconfigure(1 if self.columns > 1 else 0, weight=1)

    def selected(self):
        """Point d’extension pour les pages chargées à la demande."""

    def addEntry(self, label, widget, *extra, row=None, flags=None, growable=False):
        """Place les contrôles d’une ligne, même sans libellé."""
        if row is None: row = self._next_row
        self._next_row = max(self._next_row, row+1)
        if label:
            ttk.Label(self, text=label).grid(row=row, column=0, sticky='w', padx=5, pady=2)
        col = 1 if label else 0
        widget.grid(row=row, column=col, columnspan=max(1,self.columns-col-len(extra)), sticky='nsew' if growable else 'ew', padx=5,pady=2)
        for i,control in enumerate(extra): control.grid(row=row,column=self.columns-len(extra)+i,sticky='ew',padx=5)
        if growable and (isinstance(widget, tk.Text) or self.columns==1): self.rowconfigure(row,weight=1)
        if label: self.entries_dict[label.lower().replace(' ','_')] = widget

    def addEntries(self):
        """Construit les champs dans les sous-classes."""

    def entries(self):
        """Retourne les contrôles accessibles par leur nom de colonne."""
        return self.entries_dict

    def setFocusOnEntry(self, entry_name):
        """Cible un champ ou le premier champ de la page."""
        controls = self.entries(); control = controls.get(entry_name) or controls.get('firstEntry')
        if control is not None: control.focus_set()

    def focusTextControl(self):
        self.setFocusOnEntry('firstEntry')

    def _sync(self, key, widget, value, commandClass, event=None, topic=None, **kwargs):
        """Installe et conserve une synchronisation métier."""
        sync = attributesync.AttributeSync(key, widget, value, self.items, commandClass,
            event or widget.ValueChangedEventType, topic or getattr(self.items[0], key+'ChangedEventType')(), **kwargs)
        setattr(self, '_'+key+'Sync', sync)
        self.entries_dict[key] = widget
        self.entries_dict.setdefault('firstEntry', widget)
        return sync

    def _observe(self, callback, topic, source):
        if topic.startswith('pubsub'):
            pub.subscribe(callback, topic); self._subscriptions.append((callback, topic))
        else:
            self.registerObserver(callback,eventType=topic,eventSource=source)

    def close(self):
        """Libère toutes les synchronisations et observations de la page."""
        if self._closed: return
        self._closed = True
        for value in tuple(vars(self).values()):
            if isinstance(value, attributesync.AttributeSync):
                value.close()
        for callback,topic in self._subscriptions:
            pub.unsubscribe(callback,topic)
        self._subscriptions.clear()
        self.removeInstance()


class SubjectPage(Page):
    """
    Gère l'édition du sujet d'un objet.

    Page d'édition pour modifier le sujet d'un objet dans Task Coach.
    """

    # pageTitle = _("Subject")
    pageName = "subject"
    pageTitle = _("Description")
    pageIcon = "pencil_icon"

    # def __init__(self, parent, item, *args, **kwargs):
    def __init__(self, items, parent, settings, *args, **kwargs):
        self._settings = settings
        # super().__init__(parent, *args, **kwargs)
        super().__init__(items, parent, *args, **kwargs)
        # self.item = item
        self._modificationTextEntry = None
        self._descriptionSync = None
        self._subjectSync = None
        # self.addEntries()
        # Entre les deux appels, certains attributs sont remis à None.
        # Conséquence : création répétée des widgets et des mécanismes
        # de synchronisation, avec un risque de callbacks multiples
        # ou de références perdues.
        # Correction : initialiser tous les attributs avant la création des champs,
        # puis appeler addEntries() une seule fois.
        self.subject_entry = None
        self._descriptionEntry = None
        self._settings = settings
        #
        # # Le widget de sujet (similaire à wx.TextCtrl)
        # self.subject_label = ttk.Label(self, text=_("Subject:"))
        # self.subject_label.pack(side="left", padx=5, pady=5)
        # self.subject_entry = ttk.Entry(self)
        # self.subject_entry.pack(side="left", fill="x", expand=True, padx=5, pady=5)
        #
        # # Mettre à jour la valeur initiale
        # self.subject_entry.insert(0, self.item.subject())
        #
        # # Lier l'événement de modification pour mettre à jour le titre de la fenêtre.
        # # Le concept de "on_subject_changed" est géré ici par la liaison.
        # self.subject_entry.bind('<KeyRelease>', self.on_subject_changed)
        # Ajouter les champs d'entrée (comme les textCtrl pour le sujet et la description) :
        self.addEntries()

    def addEntries(self):
        """
        Ajoute les champs d'entrée spécifiques pour l'édition du sujet.
        """
        # Ajoute les widgets pour éditer le sujet.
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addSubjectEntry(self):
        """Édite le sujet avec une commande, y compris pour plusieurs objets."""
        current = self.items[0].subject() if len(self.items)==1 else _('Edit to change all subjects')
        self.subject_entry = ttk.Entry(self); self.subject_entry.insert(0,current)
        self.addEntry(_('Subject'),self.subject_entry)
        self._subjectSync = self._sync('subject', self.subject_entry,current,command.EditSubjectCommand,('<FocusOut>','<Return>'))

    def __modification_text(self):
        # def __modification_text(self) -> str:
        """Calculer la modification du texte pour la page.

        Cette méthode privée calcule le texte à afficher pour la date de modification,
        en tenant compte des dates minimale et maximale.
        """
        modification_datetimes = [
            item.modificationDateTime() for item in self.items
        ]
        # TODO: A ESSAYER :
        # modification_datetimes: List[datetime.datetime] = [
        #     item.modificationDateTime() for item in self.items
        # ]
        # # essai:
        # try:
        #     return render.dateTime_range(min(modification_datetimes), max(modification_datetimes))
        #     # return render.dateRange(min(modification_datetimes), max(modification_datetimes))
        #     # return render.dateTime(range(min(modification_datetimes), max(modification_datetimes)))  # TODO : A essayer !
        #     return render.dateTimePeriod(min(modification_datetimes), max(modification_datetimes))
        # except ReferenceError or AttributeError as e:
        #     # print(f"tclib.gui.dialog.editor: {str(e)}")
        #     logging.error(f"tclib.gui.dialog.editor: {str(e)}")
        #     # vieux code:
        min_modification_datetime = min(modification_datetimes)
        max_modification_datetime = max(modification_datetimes)
        modification_text = render.dateTime(
            min_modification_datetime, humanReadable=True
        )
        if (
            max_modification_datetime - min_modification_datetime
            > date.ONE_MINUTE
        ):
            modification_text += " - %s" % render.dateTime(
                max_modification_datetime, humanReadable=True
            )
        return modification_text

    def addDescriptionEntry(self):
        """Synchronise réellement le texte multiligne."""
        from taskcoachlib.guitk.dialog.preferencestk import (
            applyDescriptionFont,
        )
        current = self.items[0].description() if len(self.items)==1 else _('Edit to change all descriptions')+'\n\n'+'\n\n'.join(i.description() for i in self.items)
        self._descriptionEntry = tk.Text(self,height=6,wrap='word',undo=True)
        applyDescriptionFont(
            self._descriptionEntry,
            self.settings,
        )
        self._descriptionEntry.insert('1.0',current)
        self.addEntry(_('Description'),self._descriptionEntry,growable=True)
        self._descriptionSync = self._sync('description',self._descriptionEntry,current,command.EditDescriptionCommand,'<FocusOut>')

    def addDateTimeEntries(self,label,attribute_name):
        """Affiche une plage de dates sans tenter de créer un range de DateTime."""
        values=[getattr(i,attribute_name)() for i in self.items]
        text=render.dateTime(min(values),humanReadable=True)
        if max(values)-min(values)>date.ONE_MINUTE: text+=' - '+render.dateTime(max(values),humanReadable=True)
        control=ttk.Label(self,text=text); self.addEntry(label,control); self.entries_dict[attribute_name]=control
        return control

    def addCreationDateTimeEntry(self):
        self._creationTextEntry=self.addDateTimeEntries(_('Creation date'),'creationDateTime')

    def addModificationDateTimeEntry(self):
        self._modificationTextEntry=self.addDateTimeEntries(_('Modification date'),'modificationDateTime')
        for topic in self.items[0].modificationEventTypes():
            if topic.startswith('pubsub'):
                self._observe(self.onAttributeChanged,topic,self.items[0])
            else:
                for item in self.items:
                    self._observe(self.on_subject_changed,topic,item)

    def on_subject_changed(self,event=None):
        if self._modificationTextEntry is not None: self._modificationTextEntry.configure(text=self.__modification_text())

    def update_item_value(self):
        self._subjectSync.onAttributeEdited()

    def close(self):
        super().close()

    def entries(self):
        return self.entries_dict

    def onAttributeChanged(self,newValue,sender):
        if sender in self.items: self.on_subject_changed()


class TaskSubjectPage(SubjectPage):
    """
    Page d'édition pour le sujet et la priorité d'une tâche.
    """

    # pageTitle = _("Task Subject")
    def addEntries(self):
        """
        Ajoute les champs d'entrée pour le sujet et la priorité de la tâche.
        """
        # Ajoute les widgets pour éditer le sujet et la priorité de la tâche.
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addPriorityEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addPriorityEntry(self):
        current=self.items[0].priority() if len(self.items)==1 else 0
        self._priorityEntry=ttk.Spinbox(self,from_=0,to=10,width=10)
        self._priorityEntry.set(current)
        self.addEntry(_('Priority'),self._priorityEntry)
        sync=self._sync('priority',self._priorityEntry,current,command.EditPriorityCommand,('<Return>','<FocusOut>'))
        self._priorityEntry.configure(command=sync.onAttributeEdited)

    def entries(self):
        """Retourne un dictionnaire contenant les références aux contrôles.

        This method overrides the entries method from the parent class.
        It calls the parent's entries method to get a dictionary containing references to existing controls.
        It adds a new key-value pair to the dictionary, where the key is "priority" and the value is the reference to the spin control (self._priorityEntry).
        It returns the updated dictionary containing references to all controls on the page.
        """
        entries = super().entries()
        # entries["priority"] = self._priorityEntry
        entries["priority"] = self.entries_dict["priority"]
        return entries


class CategorySubjectPage(SubjectPage):
    """
    Page d'édition pour le sujet des catégories.
    """

    # pageTitle = _("Category Subject")
    def addEntries(self):
        """
        Ajoute les entrées de l'interface, y compris les sous-catégories exclusives.
        """
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addExclusiveSubcategoriesEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addExclusiveSubcategoriesEntry(self):
        current=self.items[0].hasExclusiveSubcategories() if len(self.items)==1 else False
        control=entry.ChoiceEntry(self,[(False,_('No')),(True,_('Yes'))],current)
        self.addEntry(_('Mutually exclusive subcategories'),control)
        self._sync('hasExclusiveSubcategories',control,current,command.EditExclusiveSubcategoriesCommand,topic=self.items[0].exclusiveSubcategoriesChangedEventType())


# class NoteSubjectPage(SubjectPage):
#     pageTitle = _("Note Subject")


class AttachmentSubjectPage(SubjectPage):
    """
    Page d'édition pour les pièces jointes.
    """

    # pageTitle = _("Attachment Subject")
    def addEntries(self):
        """
        Ajoute les champs d'édition spécifiques aux pièces jointes.
        """
        self.addSubjectEntry()
        self.addLocationEntry()
        self.addDescriptionEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addLocationEntry(self):
        current=self.items[0].location() if len(self.items)==1 else _('Edit to change location of all attachments')
        frame=ttk.Frame(self); self._locationEntry=ttk.Entry(frame); self._locationEntry.insert(0,current)
        self._locationEntry.pack(side='left',fill='x',expand=True)
        if all(i.type_=='file' for i in self.items): ttk.Button(frame,text=_('Browse'),command=self.on_browse_location).pack(side='right')
        self.addEntry(_('Location'),frame)
        self._locationSync=self._sync('location',self._locationEntry,current,command.EditAttachmentLocationCommand,('<FocusOut>','<Return>'))

    def on_browse_location(self):
        from tkinter import filedialog
        filename=filedialog.askopenfilename(parent=self)
        if filename:
            self._locationSync.setValue(filename); self._locationSync.onAttributeEdited()


class TaskAppearancePage(Page):
    """
    Page d'édition de l'apparence des tâches.

    Page d'édition pour modifier l'apparence (couleur, police, icône) d'une tâche.
    Cette page permet de modifier des éléments visuels liés aux tâches, comme la couleur,
    la mise en forme, ou d'autres attributs visuels.

    Objectif : Gérer l'apparence des tâches (couleur, police, icône).

    Méthodes :
        addEntries (self) : Ajoute les champs d'entrée pour l'édition de l'apparence.
    """

    pageName = "appearance"
    pageTitle = _("Appearance")
    # pageIcon = "palette_icon"
    pageIcon = "eye_icon"
    columns = 5

    # j'ai ajouté __init__
    def __init__(self, items, parent, settings, *args, **kwargs):
        # Initialisation des références pour la synchronisation
        self._foregroundColorSync = None
        self._backgroundColorSync = None
        self._fontSync = None
        self._iconSync = None

        self._foregroundColorEntry = None
        self._backgroundColorEntry = None
        self._fontEntry = None
        self._iconEntry = None

        super().__init__(items, parent, settings, *args, **kwargs)
        self.addEntries()

    def addEntries(self):
        """
        Ajoute les champs d'entrée pour modifier l'apparence de la tâche (couleur, style, etc.).
        """
        # 1. Couleur de premier plan (Foreground Color)
        # 2. Couleur d'arrière-plan (Background Color)
        self.addColorEntries()
        # 3. Police (Font)
        self.addFontEntry()
        # 4. Icône (Icon)
        self.addIconEntry()

    def addColorEntries(self):
        self.addColorEntry(_('Foreground color'),'foreground','#000000')
        self.addColorEntry(_('Background color'),'background','#FFFFFF')

    def addColorEntry(self, labelText, colorType, defaultColor):
        currentColor = (
            getattr(self.items[0], "%sColor" % colorType)(recursive=False)
            if len(self.items) == 1
            else None
        )
        colorEntry = entry.ColorEntry(self, currentColor, defaultColor)
        setattr(self, "_%sColorEntry" % colorType, colorEntry)
        commandClass = getattr(
            command, "Edit%sColorCommand" % colorType.capitalize()
        )
        colorSync = attributesync.AttributeSync(
            "%sColor" % colorType,
            colorEntry,
            currentColor,
            self.items,
            commandClass,
            # entry.EVT_COLORENTRY,
            "<<ColorEntryChanged>>",
            self.items[0].appearanceChangedEventType(),
        )
        setattr(self, "_%sColorSync" % colorType, colorSync)
        # self.addEntry(labelText, colorEntry, flags=[None, wx.ALL])
        # self.addEntry(labelText, colorEntry, flags=[wx.ALIGN_RIGHT, wx.ALL])
        self.addEntry(labelText, colorEntry)

    def addFontEntry(self):
        current=self.items[0].font() if len(self.items)==1 else None
        self._fontEntry=entry.FontEntry(self,current)
        self._fontSync=self._sync('font',self._fontEntry,current,command.EditFontCommand,topic=self.items[0].appearanceChangedEventType())
        self.addEntry(_('Font'),self._fontEntry)

    def addIconEntry(self):
        current=self.items[0].icon() if len(self.items)==1 else ''
        self._iconEntry=entry.IconEntry(self,current)
        self._iconSync=self._sync('icon',self._iconEntry,current,command.EditIconCommand,topic=self.items[0].appearanceChangedEventType())
        self.addEntry(_('Icon'),self._iconEntry)

    def entries(self):
        """Retourne les entrées pour le focus et la navigation."""
        return dict(
            firstEntry=self._foregroundColorEntry,
            foregroundColor=self._foregroundColorEntry,
            backgroundColor=self._backgroundColorEntry,
            font=self._fontEntry,
            iconName=self._iconEntry,
        )


# Cette page gère l'édition des dates de début, d'échéance et de récurrence de la tâche.
# Ce code utilise :
#
#     entry.DateTimeEntry(self) : Pour les champs de date de début et d'échéance.
#     entry.RecurrenceEntry(self, ...) : Pour le champ de récurrence.
#     attributesync.AttributeSync(...) : Pour lier chaque widget au modèle de données de la tâche (items) et déclencher les commandes d'édition appropriées (command.EditStartDateCommand, etc.) lors des modifications du widget.
#     entry.DateTimeEntry.ValueChangedEventType et entry.RecurrenceEntry.ValueChangedEventType : Ce sont les événements personnalisés que vos widgets Tkinter doivent générer pour notifier AttributeSync d'un changement, simulant le comportement de wx.EVT_KILL_FOCUS.
class DatesPage(Page):
    """Édition des dates réelles du domaine Task, du rappel et de la récurrence."""
    pageName,pageTitle,pageIcon='dates',_('Dates'),'calendar_icon'
    def __init__(self,items,parent,settings,*args,**kwargs):
        self.items_are_new=kwargs.pop('items_are_new',False)
        super().__init__(items,parent,settings,*args,**kwargs); self.addEntries()
    def addEntries(self):
        for key,label in [('plannedStartDateTime',_('Planned start date')),('dueDateTime',_('Due date')),('actualStartDateTime',_('Actual start date')),('completionDateTime',_('Completion date')),('reminder',_('Reminder'))]:
            self.addDateEntry(label,key)
        self.addRecurrenceEntry()
    def addDateEntry(self,label,key):
        item=self.items[0]; current=getattr(item,key)() if len(self.items)==1 else date.DateTime()
        control=entry.DateTimeEntry(self,self.settings,current)
        commandClass=getattr(command,'Edit'+key[0].upper()+key[1:]+'Command') if key!='reminder' else command.EditReminderDateTimeCommand
        options={}
        if key in ('plannedStartDateTime','dueDateTime'):
            tied=self.settings.get('view','datestied'); options['keep_delta']=(tied=='startdue' and key=='plannedStartDateTime') or (tied=='duestart' and key=='dueDateTime')
        self._sync(key,control,current,commandClass,**options); self.addEntry(label,control)
        setattr(self,'_'+key+'Entry',control)
    def addRecurrenceEntry(self):
        current=self.items[0].recurrence() if len(self.items)==1 else date.Recurrence()
        self._recurrenceEntry=entry.RecurrenceEntry(self,current,self.settings)
        self._sync('recurrence',self._recurrenceEntry,current,command.EditRecurrenceCommand)
        self.addEntry(_('Recurrence'),self._recurrenceEntry)
    def entries(self):
        controls=super().entries(); controls['reminderDateTime']=controls['reminder']; return controls


# Cette page gère le statut d'achèvement (completion) et la priorité (priority) d'une tâche.
#
# Nous allons nous appuyer sur vos classes existantes attributesynctk.py et entrytk.py, en supposant que entrytk.py contient des widgets Tkinter pour IntegerEntry et PercentEntry (pour le pourcentage d'achèvement) ou que nous devons les implémenter. Pour être sûr, je vais m'inspirer de la version originale de TaskCoach et utiliser des widgets standards (ou mockés si nécessaire) liés à AttributeSync.


# Documentation et Raisonnement
#
#     entry.ChoiceEntry pour le Statut : Le statut de la tâche (en attente, démarrée, terminée) est un choix dans une liste. ChoiceEntry (que j'assume exister dans entrytk.py) est l'équivalent Tkinter de wx.Choice ou wx.ComboBox pour cette fonction. J'ai ajouté une logique pour récupérer les valeurs de statut à partir de task_file.
#     entry.IntEntry pour le Pourcentage : Le pourcentage d'achèvement est un nombre entier entre 0 et 100. L'utilisation de IntEntry assure que seules des valeurs numériques valides sont saisies, reproduisant le contrôle wx.SpinCtrl ou wx.TextCtrl validé.
#     entry.DurationEntry pour l'Effort Estimé : L'effort estimé est généralement stocké sous forme de durée (par exemple, en secondes) et affiché dans un format lisible (par exemple, HH:MM). DurationEntry gère cette conversion pour l'utilisateur.
#     attributesync.AttributeSync : Comme pour la page précédente, chaque champ est lié à l'attribut du domaine et à la commande d'édition correspondante (command.EditStatusCommand, command.EditProgressCommand, etc.) via AttributeSync pour maintenir la cohérence MVC (Modèle-Vue-Contrôleur).
class ProgressPage(Page):
    """Édition du pourcentage et du comportement d’achèvement des tâches."""
    pageName,pageTitle,pageIcon='progress',_('Progress'),'progress_icon'
    def __init__(self,items,parent,settings,*args,**kwargs):
        super().__init__(items,parent,settings,*args,**kwargs); self.addEntries()
    @staticmethod
    def averagePercentageComplete(items):
        return round(sum(i.percentageComplete() for i in items)/len(items))
    def addEntries(self):
        self.addProgressEntry(); self.addBehaviorEntry()
    def addProgressEntry(self):
        current=self.averagePercentageComplete(self.items)
        self._percentageCompleteEntry=entry.PercentageEntry(self,current)
        self._sync('percentageComplete',self._percentageCompleteEntry,current,command.EditPercentageCompleteCommand)
        self.addEntry(_('Progress (%)'),self._percentageCompleteEntry)
    def addBehaviorEntry(self):
        key='shouldMarkCompletedWhenAllChildrenCompleted'
        current=getattr(self.items[0],key)() if len(self.items)==1 else None
        self._shouldMarkCompletedEntry=entry.ChoiceEntry(self,[(None,_('Use application-wide setting')),(False,_('No')),(True,_('Yes'))],current)
        self._sync(key,self._shouldMarkCompletedEntry,current,command.EditShouldMarkCompletedCommand)
        self.addEntry(_('Mark task completed when all children are completed?'),self._shouldMarkCompletedEntry)


# Note sur l'implémentation
#
# Cette conversion suit la structure des précédentes :
#
#     Utilisation de widgets spécialisés (entry.FloatEntry) pour garantir le type de saisie (nombres décimaux).
#     Chaque champ est lié à son attribut de domaine ("budget" ou "cost") et à sa commande d'édition (command.EditBudgetCommand ou command.EditCostCommand) via attributesync.AttributeSync.
#     Les valeurs sont initialisées en récupérant l'attribut du premier élément (self.items[0].budget()).
class BudgetPage(Page):
    """Budget temporel et tarifs, avec totaux en lecture seule."""
    pageName,pageTitle,pageIcon='budget',_('Budget'),'money_icon'
    def __init__(self,items,parent,settings,*args,**kwargs):
        super().__init__(items,parent,settings,*args,**kwargs); self.addEntries()
        self._refresh_id=self.after(1000,self._refresh_totals)
    def addEntries(self):
        for key,label,cls,cmd,default in [('budget',_('Budget'),entry.TimeDeltaEntry,command.EditBudgetCommand,date.TimeDelta()),('hourlyFee',_('Hourly fee'),entry.AmountEntry,command.EditHourlyFeeCommand,0.0),('fixedFee',_('Fixed fee'),entry.AmountEntry,command.EditFixedFeeCommand,0.0)]:
            current=getattr(self.items[0],key)() if len(self.items)==1 else default
            control=cls(self,current); self._sync(key,control,current,cmd); self.addEntry(label,control)
        for key,label,cls,zero in [('timeSpent',_('Time spent'),entry.TimeDeltaEntry,date.TimeDelta()),('budgetLeft',_('Budget left'),entry.TimeDeltaEntry,date.TimeDelta()),('revenue',_('Revenue'),entry.AmountEntry,0.0)]:
            control=cls(self,sum((getattr(i,key)() for i in self.items),zero),readonly=True)
            self.entries_dict[key]=control; self.addEntry(label,control)
    def _refresh_totals(self):
        if self._closed: return
        for key,zero in [('timeSpent',date.TimeDelta()),('budgetLeft',date.TimeDelta()),('revenue',0.0)]:
            self.entries_dict[key].SetValue(sum((getattr(i,key)() for i in self.items),zero))
        self._refresh_id=self.after(1000,self._refresh_totals)
    def close(self):
        if not self._closed: self.after_cancel(self._refresh_id)
        super().close()


# La classe PageWithViewer est essentielle car elle introduit un Viewer (visualiseur) pour les pages qui gèrent des collections d'éléments (Catégories, Pièces jointes, Notes, etc.).
#
# Dans wxPython, ce viewer est souvent un wx.ListCtrl ou wx.DataViewCtrl. Dans Tkinter, l'équivalent le plus proche pour afficher des données tabulaires ou en liste est le tkinter.ttk.Treeview.
#
# Nous devons convertir PageWithViewer en une classe de base Tkinter, en adaptant notamment la gestion du viewer.
#
# 1. Conversion de PageWithViewer en Tkinter
#
# Voici la version Tkinter de PageWithViewer, à placer dans editortk.py. J'ai adapté la méthode addEntries pour utiliser le système de grille de Tkinter/Ttk, et j'ai remplacé l'appel à wx.CallAfter (qui retarde l'exécution) par une simple exécution, car la suppression des objets Tkinter est souvent synchrone ou gérée par Python/Tkinter lui-même dans ce contexte simple.


# Prochaine étape : Le Viewer de Catégories (LocalCategoryViewer)
#
# Maintenant que la classe de base est prête, nous devons créer le Viewer réel qui sera utilisé par CategoriesPage.
#
# La classe de Taskcoach s'appelle LocalCategoryViewer dans editor.py. Elle doit probablement hériter d'une classe de base de Viewer (TaskFileViewer ou similaire) qui utilise ttk.Treeview.
class PageWithViewer(Page):
    """
    Classe de base pour les pages d'édition qui contiennent un Viewer (Treeview)
    pour afficher et gérer une collection d'éléments (Catégories, Efforts, Notes, etc.).
    """

    columns = 1

    # Nous n'avons pas besoin de self.viewer = None ici car il sera initialisé
    # dans __init__ après l'appel à super().__init__.
    def __init__(
        self,
        items,
        parent,
        taskFile,
        settings,
        settingsSection,
        *args,
        **kwargs,
    ):
        # Référence au modèle de données et aux réglages
        self.__taskFile = taskFile
        self.__settings = settings
        self.__settingsSection = settingsSection
        self.viewer = None  # Initialiser la référence

        super().__init__(items, parent, *args, **kwargs)
        # Note : La méthode addEntries() est appelée ici par les classes
        # enfants, donc nous allons l'exécuter à la fin du constructeur,
        # comme c'est la pratique courante dans les classes Page,
        # SAUF si la classe enfant a une raison de ne pas le faire.
        self.addEntries()

    def addEntries(self):
        if self.viewer is None:
            self.viewer=self.createViewer(self.__taskFile,self.__settings,self.__settingsSection)
            self.addEntry(None,self.viewer,growable=True)
        # pass

    def entries(self):
        """Retourne le Viewer comme première entrée pour le focus."""
        return {"firstEntry": self.viewer}

    def createViewer(self, taskFile, settings, settingsSection):
        """
        Méthode abstraite. Doit être implémentée par les classes enfants
        pour créer le Viewer spécifique (ex: LocalCategoryViewer).
        """
        raise NotImplementedError(
            "La classe enfant doit implémenter createViewer()"
        )

    def close(self):
        if self.viewer is not None:
            try: self.viewer.detach()
            finally: self.deleteViewer()
        super().close()

    def deleteViewer(self):
        if self.viewer is not None:
            self.viewer.destroy(); self.viewer=None


# Excellent ! La classe CategoriesPage est la première page concrète à hériter de PageWithViewer, et elle montre une logique d'initialisation intéressante : elle ne crée son contenu (le Viewer) que lorsque la page est sélectionnée pour la première fois (selected()).
#
# Voici la conversion complète de CategoriesPage pour votre fichier editortk.py.
# Explication de l'approche
#
# L'aspect le plus important de cette conversion est la gestion de l'initialisation :
#
#     __realized et selected() : La page utilise un drapeau __realized pour différer la création du contenu lourd (LocalCategoryViewer). Le contenu n'est créé (via super().addEntries(), qui appelle createViewer()) que la première fois que l'utilisateur sélectionne l'onglet correspondant.
#
#     addEntries() neutralisé : La méthode addEntries de cette classe est vide (pass) pour empêcher que le contenu soit ajouté prématurément par l'initialisation de la classe de base.
#
#     Observateurs : createViewer() enregistre la méthode onCategoryChanged pour écouter les événements de modification de catégorie (categoryAddedEventType, categoryRemovedEventType) sur l'élément en cours d'édition. Cela garantit que le viewer est mis à jour si un changement survient ailleurs (par exemple, via le menu contextuel du viewer ou une autre opération).
class CategoriesPage(PageWithViewer):
    """
    Page d'édition des catégories d'un objet.

    Permet d'assigner des catégories à un objet comme une tâche ou une note.
    Elle hérite de PageWithViewer qui gère l'affichage d'un visualiseur de contenu.
    """

    # Constantes :
    pageName = "categories"
    pageTitle = _("Categories")
    pageIcon = "folder_blue_arrow_icon"  # Nom de l'icône associée à la page

    def __init__(self, *args, **kwargs):
        """Initialise la page d'édition des catégories."""
        # Indique si les champs d'édition ont été ajoutés (évite les doublons d'ajout)
        self.__realized = False

        # Note : On n'appelle PAS super().__init__ tout de suite ici,
        # car PageWithViewer l'appelle et exécute self.addEntries(),
        # ce qui est prématuré pour CategoriesPage.
        # Dans le modèle Taskcoach, PageWithViewer.__init__ est parfois contourné
        # ou ajusté pour ce cas. Ici, nous allons ajuster le flux.

        # Puisque la classe CategoriesPage que vous avez fournie appelle
        # super().__init__ AVANT de définir le comportement de addEntries/selected,
        # nous devons neutraliser addEntries dans la classe de base
        # si elle est appelée automatiquement, ou, plus simplement,
        # s'assurer que l'appel est fait au bon moment.

        # Pour maintenir la fidélité au code original qui gère 'realized'
        # et appelle addEntries() dans selected():
        super().__init__(
            *args, **kwargs
        )  # Ceci initialise self.items, self.parent, etc.

    def addEntries(self):
        """
        Neutralise l'appel automatique de addEntries par PageWithViewer ou la classe de base Page.
        Le contenu est ajouté uniquement dans selected().
        """
        pass

    def selected(self):
        """
        Gère la sélection de la page et ajoute les champs d'édition
        seulement lors du premier affichage.
        """
        if not self.__realized:
            self.__realized = True
            # Appelle la version de PageWithViewer.addEntries pour créer et ajouter le viewer
            # Note: Si la classe PageWithViewer que j'ai implémentée avait déjà
            # appelé self.addEntries() dans son __init__, nous devrions être vigilants.
            # Pour l'instant, on suppose que l'appel de super().addEntries() est nécessaire.
            PageWithViewer.addEntries(self)

            # La méthode fit() est un concept wxPython pour ajuster la taille.
            # En Tkinter, si le parent est bien géré par un gestionnaire de géométrie (grid/pack),
            # on peut souvent l'omettre, ou appeler un éventuel gestionnaire de géométrie
            # du conteneur parent si nécessaire. On l'omet pour le moment.
            # self.fit()

    def createViewer(self, taskFile, settings, settingsSection):
        """Crée le visualiseur de catégories associé à l'objet (LocalCategoryViewer)."""
        # On suppose que l'édition de catégories n'est permise que pour un seul élément à la fois
        assert len(self.items) == 1
        item = self.items[0]

        # Enregistrement des observateurs pour rafraîchir la page si les catégories de l'élément changent
        for eventType in (
            item.categoryAddedEventType(),
            item.categoryRemovedEventType(),
        ):
            # Utilisation de la méthode d'enregistrement de la classe de base Page/Observer
            self.registerObserver(
                self.onCategoryChanged, eventType=eventType, eventSource=item
            )

        # Retourne l'instance de LocalCategoryViewer implémentée précédemment
        return _local_viewer_class("LocalCategoryViewer")(
            self.items,
            self,
            taskFile,
            settings,
            settingsSection=settingsSection,
            # use_separate_settings_section est spécifique à Taskcoach, on l'inclut pour la fidélité
            use_separate_settings_section=False,
        )

    def onCategoryChanged(self, event):
        """Rafraîchit les éléments affichés dans le visualiseur de catégories en fonction des modifications."""
        # On suppose que self.viewer a une méthode refreshItems qui peut gérer une liste de valeurs
        if self.__realized and hasattr(self, "viewer"):
            # L'original utilise event.values(), qui renvoie les objets de catégorie modifiés/ajoutés/supprimés.
            # On passe ces valeurs à une méthode du viewer (à implémenter dans LocalCategoryViewer)
            # self.viewer.refreshItems(*list(event.values()))

            # Comme LocalCategoryViewerTK n'a qu'un simple refresh(), on l'appelle :
            self.viewer.refresh()  # Rafraîchissement complet pour simplifier

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page, y compris le visualiseur de catégories (si affiché)."""
        if self.__realized and hasattr(self, "viewer"):
            # Dans Taskcoach, le viewer est souvent le premier élément de focus
            return dict(firstEntry=self.viewer, categories=self.viewer)
        return dict()


# class EffortSubjectPage(SubjectPage):
#     pageTitle = _("Effort Subject")


class EffortPage(PageWithViewer):
    """
    Page d'édition de l'effort d'une tâche.

    Permet de gérer l'effort alloué à une tâche, souvent utilisé pour le suivi du temps.

    Méthodes :
        addEntries (self) : Ajoute les champs d'entrée pour l'édition de l'effort.
                            Lancé dans PageWithViewer.
    """

    pageName = "effort"
    pageTitle = _("Effort")
    pageIcon = "clock_icon"

    def __init__(
        self,
        items,
        parent,
        taskFile,
        settings,
        settingsSection,
        *args,
        **kwargs,
    ):
        super().__init__(
            items, parent, taskFile, settings, settingsSection, *args, **kwargs
        )
        # self.addEntries()  # Le constructeur de PageWithViewer l'appelle déjà.

    def createViewer(self,taskFile,settings,settingsSection):
        from taskcoachlib.guitk.viewer.efforttk import Effortviewer
        return Effortviewer(self,taskFile,settings,settingsSection=settingsSection,use_separate_settings_section=False,tasksToShowEffortFor=task.TaskList(self.items))

    def entries(self):
        if hasattr(self, "viewer"):
            return dict(firstEntry=self.viewer, timeSpent=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        PageWithViewer.addEntries(self)


# Puisque cette classe hérite de BaseCategoryViewer (qui n'est pas fourni) et utilise des méthodes spécifiques à wxPython (self.widget.GetItemPyData, event.GetItem()), je dois :
#
#     Créer un BaseCategoryViewerTK minimal (ou TreeviewViewerTK) qui fournit le squelette nécessaire (ttk.Treeview) pour Tkinter.
#
#     Convertir LocalCategoryViewer en adaptant les appels aux événements de Treeview de Tkinter.
#
# J'assume que la structure du Treeview est implémentée dans un Viewer de base qui hérite de ttk.Frame et encapsule un ttk.Treeview.
#
# Voici l'implémentation pour editortk.py.
# Cette conversion remplace les spécificités de wxPython par :
#
#     BaseCategoryViewerTK : Un mock basé sur ttk.Frame et ttk.Treeview pour servir de base Tkinter.
#
#     Affichage : Le Treeview est rempli via refresh(). L'état coché/décoché est simulé à l'aide de tags du Treeview ('checked', 'unchecked').
#
#     Gestion des événements : Le gestionnaire onCheck de l'original est remplacé par _on_treeview_click de Tkinter, qui retrouve l'objet de catégorie et exécute directement command.ToggleCategoryCommand.
#
# Nous avons maintenant le Viewer. La prochaine étape est simple : intégrer ce Viewer dans la page d'édition correspondante, CategoriesPage. Voulez-vous que je continue avec cette classe ?
class BaseTreeviewViewerTK(ttk.Frame, patterns.Observer):
    """
    Classe de base pour les Viewers basés sur ttk.Treeview.
    Gère la mise en place du Treeview et les méthodes d'observateur.
    """

    def __init__(self, taskFile, settings, settingsSection, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.taskFile = taskFile
        self.settings = settings
        self.settingsSection = settingsSection
        self.widget = ttk.Treeview(
            self, selectmode="none", show="tree headings"
        )  # Le Treeview lui-même
        self.widget.pack(expand=True, fill="both")

        # Initialisation de l'observation
        self.taskFile.addObserver(self)
        self.taskFile.taskFileChangedEvent().addObserver(self)

    # Méthode mock pour la création du menu contextuel
    def createCategoryPopupMenu(self, localOnly=False):
        # Ceci serait normalement le menu contextuel pour ajouter/éditer des catégories
        return None

    # Méthodes d'observateur nécessaires par patterns.Observer
    def update(self, *args, **kwargs):
        # Gérer les mises à jour du domaine (par ex., après une édition)
        self.refresh()

    def detach(self):
        # Arrêter l'observation
        self.taskFile.removeObserver(self)
        self.taskFile.taskFileChangedEvent().removeObserver(self)

    def refresh(self):
        # Recharger les données dans le Treeview (à implémenter dans les classes filles)
        pass


# Renommons-le pour correspondre au nom de base requis par LocalCategoryViewer
# BaseCategoryViewerTK = BaseTreeviewViewerTK
# BaseCategoryViewerTK = BaseCategoryViewer
# BaseCategoryViewerTK = categorytk.BaseCategoryViewer(self)
# Nouveau code pour briser la dépendance :
# Importez BaseCategoryViewer directement ici, car 'categorytk' est déjà
# un module connu mais incomplet. Nous utilisons un autre nom pour éviter
# un conflit de noms avec un éventuel import de BaseCategoryViewer ailleurs.
# from taskcoachlib.guitk.viewer.categorytk import BaseCategoryViewer as _BaseCategoryViewer


class _LocalCategoryViewerMixin:
    # class LocalCategoryViewer(categorytk.BaseCategoryViewer):
    """
    Viewer pour l'édition locale des catégories d'une tâche.
    Affiche toutes les catégories et permet de cocher celles qui sont associées
    aux tâches en cours d'édition (self.__items).
    """

    # Nous désactivons l'avertissement car BaseCategoryViewerTK est un mock simplifié
    # pylint: disable=W0223, W0221

    def __init__(self,items,*args,**kwargs):
        self.__items=list(items); super().__init__(*args,**kwargs)

    # def domainObjectsToView(self):
    #     """Mock: Renvoie la liste des objets de domaine à afficher (les catégories)."""
    #     # Dans TaskCoach, c'est généralement taskFile.categories()
    #     return self.taskFile.categories()

    def refresh(self,*args,**kwargs):
        return super().refresh(*args,**kwargs)

    def getIsItemChecked(self,category):
        count=sum(category in i.categories() for i in self.__items)
        return False if count == 0 else True if count == len(self.__items) else None

    def _on_treeview_click(self, event):
        """Gère le clic sur un élément du Treeview pour simuler l'événement onCheck."""
        iid = self.widget.identify_row(event.y)
        if not iid:
            return

        # Récupérer l'objet de catégorie correspondant à l'iid (identifiant Tkinter)
        # Dans une implémentation Treeview complète, on stockerait l'objet de domaine
        # dans une structure de données liée à l'iid. Ici, nous devons le retrouver.
        category = self._get_category_from_iid(iid)

        if category:
            # Exécuter la commande de bascule (simule onCheck avec final=True)
            self._do_toggle_command(category)

            # Rafraîchir l'affichage après la commande
            self.refresh()

    def _get_category_from_iid(self, iid):
        """Mock: Trouve l'objet catégorie à partir de son IID (simulé par id())."""
        # Ceci est une recherche inverse, nécessaire car Tkinter ne stocke pas
        # directement les objets Python comme wx.SetItemPyData
        for category in self.domainObjectsToView():
            if str(id(category)) == iid:
                return category
        return None

    def _do_toggle_command(self, category):
        """Exécute la commande de bascule de catégorie."""
        # L'événement wxPython est géré directement ici.
        command.ToggleCategoryCommand(
            None, self.__items, category=category
        ).do()

    def createCategoryPopupMenu(self, localOnly=True):
        """Appelle la version de la classe de base en forçant localOnly à True."""
        return super().createCategoryPopupMenu(True)

    def onCheck(self,event,final=True):
        if final:
            item=event.GetItem() if hasattr(event,'GetItem') else event
            category=self.widget.GetItemPyData(item)
            self._do_toggle_command(category)


class _LocalAttachmentViewerMixin:  # pylint: disable=W0223
    """
    Viewer pour l'édition locale des pièces jointes d'une tâche.
    """

    def __init__(self, *args, **kwargs):
        # Récupère l'objet propriétaire (tâche ou note)
        self.attachmentOwner = kwargs.pop("owner")

        # Crée la liste d'attachements à afficher
        attachments = attachment.AttachmentList(
            self.attachmentOwner.attachments()
        )

        # Initialisation de la classe de base
        # On passe attachmentsToShow au parent (AttachmentViewerTK)
        super().__init__(attachmentsToShow=attachments, *args, **kwargs)

    def newItemCommand(self, *args, **kwargs):
        """Crée une commande pour ajouter une nouvelle pièce jointe à l'objet propriétaire."""
        return command.AddAttachmentCommand(
            None, [self.attachmentOwner], *args, **kwargs
        )

    def deleteItemCommand(self):
        """Crée une commande pour supprimer les pièces jointes sélectionnées."""
        # Utilise curselection() du viewer pour obtenir les objets à supprimer
        return command.RemoveAttachmentCommand(
            None, [self.attachmentOwner], attachments=self.curselection()
        )

    def cutItemCommand(self):
        """Crée une commande pour couper les pièces jointes sélectionnées."""
        # Utilise curselection() du viewer pour obtenir les objets à couper
        return command.CutAttachmentCommand(
            None, [self.attachmentOwner], attachments=self.curselection()
        )


class AttachmentsPage(PageWithViewer):
    """
    Page d'édition des pièces jointes d'un objet.
    """

    # Attributs :
    pageName = "attachments"
    pageTitle = _("Attachments")
    pageIcon = "paperclip_icon"

    def __init__(
        self,
        items,
        parent,
        taskFile,
        settings,
        settingsSection,
        *args,
        **kwargs,
    ):
        # Cette page crée immédiatement son contenu (le Viewer)
        super().__init__(
            items, parent, taskFile, settings, settingsSection, *args, **kwargs
        )

    def createViewer(self, taskFile, settings, settingsSection):
        """Crée un visualiseur d'attachements local pour l'objet."""
        assert len(self.items) == 1
        item = self.items[0]

        # 1. Enregistrement de l'observateur pour les changements de la liste d'attachements
        self.registerObserver(
            self.onAttachmentsChanged,
            eventType=item.attachmentsChangedEventType(),
            eventSource=item,
        )

        # 2. Création et retour du Viewer
        return _local_viewer_class("LocalAttachmentViewer")(
            self,  # Parent (la page elle-même)
            # taskFile,
            taskFile=taskFile,
            # settings,
            settings=settings,
            settingsSection=settingsSection,
            use_separate_settings_section=False,
            owner=item,  # Passage de l'objet propriétaire au viewer
        )  # Cannot instantiate abstract class 'LocalAttachmentViewer'

    def onAttachmentsChanged(self, event):  # pylint: disable=W0613
        """Rafraîchit le visualiseur d'attachements lorsque la liste des pièces jointes change."""
        if hasattr(self, "viewer") and self.viewer:
            # TODO : Il serait préférable, ultérieurement, de synchroniser
            #  uniquement les pièces jointes ajoutées ou supprimées.
            # Vider la liste affichée dans le Viewer
            self.viewer.domainObjectsToView().clear()
            # Étendre la liste interne du viewer avec les pièces jointes actuelles
            self.viewer.domainObjectsToView().extend(
                self.items[0].attachments()
            )
            # Rafraîchir l'affichage du Treeview
            self.viewer.refresh()

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page,
        y compris le visualiseur d'attachements."""
        if hasattr(self, "viewer"):
            return dict(firstEntry=self.viewer, attachments=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        PageWithViewer.addEntries(self)


# Continuons avec la conversion des classes de gestion des notes : LocalNoteViewer et NotesPage.
#
# C'est très similaire aux pièces jointes, mais le Viewer de notes gère en plus la structure hiérarchique (sous-notes). Nous allons nous appuyer sur le mock BaseTreeviewViewerTK créé précédemment pour l'affichage hiérarchique dans le ttk.Treeview.
# Cette classe définit les commandes d'action spécifiques aux notes (Ajouter, Ajouter une sous-note, Supprimer).
class _LocalNoteViewerMixin:  # pylint: disable=W0223
    """
    Viewer pour l'édition locale des notes d'une tâche ou d'un objet.
    Gère la hiérarchie des notes.
    """

    def __init__(self, *args, **kwargs):
        # Récupère l'objet propriétaire (tâche ou autre)
        self.__note_owner = kwargs.pop("owner")

        # Crée un NoteContainer à partir des notes de l'objet propriétaire
        notes = note.NoteContainer(self.__note_owner.notes())

        # Initialisation de la classe de base
        super().__init__(notesToShow=notes, *args, **kwargs)

    def newItemCommand(self, *args, **kwargs):
        """Crée une commande pour ajouter une nouvelle note (au niveau racine) à l'objet propriétaire."""
        return command.AddNoteCommand(None, [self.__note_owner])

    def newSubItemCommand(self):
        """Crée une commande pour ajouter une note enfant à la note sélectionnée."""
        # La note parent est l'élément sélectionné
        selected_notes = self.curselection()
        if selected_notes:
            return command.AddSubNoteCommand(
                None, selected_notes, owner=self.__note_owner
            )
        # Retourne None si aucune note n'est sélectionnée ou si la commande ne peut être exécutée
        return None

    def deleteItemCommand(self):
        """Crée une commande pour supprimer les notes sélectionnées."""
        # Utilise curselection() du viewer pour obtenir les objets à supprimer
        return command.RemoveNoteCommand(
            None, [self.__note_owner], notes=self.curselection()
        )


# Cette classe intègre le visualiseur de notes dans la page et gère les mises à jour lorsque la liste des notes change.
class NotesPage(PageWithViewer):
    """
    Page d'édition des notes d'un objet.
    Permet d'ajouter ou modifier des notes attachées à un objet.
    """

    # Attributs :
    pageName = "notes"
    pageTitle = _("Notes")
    pageIcon = "note_icon"

    def __init__(
        self,
        items,
        parent,
        taskFile,
        settings,
        settingsSection,
        *args,
        **kwargs,
    ):
        # Cette page crée immédiatement son contenu (le Viewer)
        super().__init__(
            items, parent, taskFile, settings, settingsSection, *args, **kwargs
        )
        # Note : self.addEntries() est déjà appelé par super().__init__ (PageWithViewer)

    def createViewer(self, taskFile, settings, settingsSection):
        """Crée un visualiseur de notes local pour l'objet."""
        assert len(self.items) == 1
        item = self.items[0]

        # 1. Enregistrement de l'observateur pour les changements de la liste de notes
        self.registerObserver(
            self.onNotesChanged,
            eventType=item.notesChangedEventType(),
            eventSource=item,
        )

        # 2. Création et retour du Viewer
        return _local_viewer_class("LocalNoteViewer")(
            self,  # Parent (la page elle-même)
            taskFile,
            settings,
            settingsSection=settingsSection,
            use_separate_settings_section=False,
            owner=item,  # Passage de l'objet propriétaire au viewer
        )

    def onNotesChanged(self, event):  # pylint: disable=W0613
        """Rafraîchit le visualiseur de notes lorsque la liste des notes change."""
        if hasattr(self, "viewer") and self.viewer:
            # Vider la liste affichée dans le Viewer
            self.viewer.domainObjectsToView().clear()
            # Étendre la liste interne du viewer avec les notes actuelles
            # Note : item.notes() retourne la liste de notes de niveau supérieur
            self.viewer.domainObjectsToView().extend(self.items[0].notes())
            # Rafraîchir l'affichage du Treeview
            self.viewer.refresh()

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page, y compris le visualiseur de notes."""
        if hasattr(self, "viewer"):
            return dict(firstEntry=self.viewer, notes=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        PageWithViewer.addEntries(self)


# Cette classe concrétise les méthodes de vérification pour les prérequis.
class _LocalPrerequisiteViewerMixin:  # pylint: disable=W0223
    """
    Viewer pour l'édition locale des prérequis d'une tâche.
    """

    def __init__(self, items, *args, **kwargs):
        # La liste des tâches dont on gère les prérequis (le/les objet(s) édité(s))
        self.__items = items
        # taskFile est passé dans **kwargs et géré par la classe de base
        super().__init__(*args, **kwargs)

    def getIsItemChecked(self, item):
        """Détermine si une tâche donnée est sélectionnée comme prérequis."""
        # On suppose que l'édition est pour un seul élément (assert len(self.__items) == 1)
        return item in self.__items[0].prerequisites()

    def getIsItemCheckable(self, item):
        """Détermine si une tâche donnée peut être sélectionnée comme prérequis."""
        # Une tâche ne peut pas être son propre prérequis ni le prérequis d'une autre tâche éditée
        return item not in self.__items

    def onCheck(self,event,final=True):
        if not final: return
        item=event.domain_item if hasattr(event,'domain_item') else self.widget.GetItemPyData(event.GetItem())
        checked=self.widget.GetItemCheckState(event.GetItem()) is True
        if self.getIsItemCheckable(item) and checked!=self.getIsItemChecked(item):
            command.TogglePrerequisiteCommand(None,self.__items,checkedPrerequisites=[item] if checked else [],uncheckedPrerequisites=[] if checked else [item]).do()


# Cette classe gère l'initialisation tardive du viewer (comme CategoriesPage) et la mise à jour lors du changement des prérequis.
class PrerequisitesPage(PageWithViewer):
    """
    Page d'édition des prérequis d'une tâche.
    """

    pageName = "prerequisites"
    pageTitle = _("Prerequisites")
    pageIcon = "trafficlight_icon"

    def __init__(self, *args, **kwargs):
        self.__realized = False
        super().__init__(*args, **kwargs)
        # Note : addEntries est neutralisé par défaut dans cette implémentation
        # et est appelé dans selected()

    def addEntries(self):
        """
        Attend la sélection de l'onglet avant de créer sa vue.

        Appel explicite de la méthode de base PageWithViewer.addEntries.
        """
        # # Appel du parent pour créer et ajouter self.viewer
        # PageWithViewer.addEntries(self)
        pass

    def selected(self):
        """Gère la sélection de la page et ajoute les champs d'édition
        seulement lors du premier affichage.
        """
        # Initialisation différée :
        if not self.__realized:
            self.__realized = True
            # # Appelle la version explicite de addEntries (qui appelle PageWithViewer.addEntries)
            # self.addEntries()
            # Appelle la version de PageWithViewer.addEntries pour créer et ajouter le viewer
            # Note: Si la classe PageWithViewer que j'ai implémentée avait déjà
            # appelé self.addEntries() dans son __init__, nous devrions être vigilants.
            # Pour l'instant, on suppose que l'appel de super().addEntries() est nécessaire.
            PageWithViewer.addEntries(self)
            # fit() est une fonction wxPython. On l'omet en Tkinter.
            # self.fit()

    def createViewer(self,taskFile,settings,settingsSection):
        item=self.items[0]; self._observe(self.onPrerequisitesChanged,item.prerequisitesChangedEventType(),item)
        return _local_viewer_class('LocalPrerequisiteViewer')(self.items,self,taskFile,settings,settingsSection=settingsSection,use_separate_settings_section=False)

    def onPrerequisitesChanged(self,newValue,sender):
        if sender in self.items and self.viewer is not None: self.viewer.refresh()

    def entries(self):
        if self.__realized and hasattr(self, "viewer"):
            return dict(
                firstEntry=self.viewer,
                prerequisites=self.viewer,
                dependencies=self.viewer,
            )
        return dict()


# ... D'autres classes de pages peuvent être ajoutées ici ...
# La classe EditBook est le conteneur principal à onglets (widgets.Notebook en Tkinter, wx.Notebook en wxPython) qui orchestre l'affichage de toutes les pages d'édition que nous avons converties (Sujet, Dates, Catégories, etc.).
#
# La conversion nécessite de remplacer les appels spécifiques à wxPython (comme self.GetSelection(), self.AddPage, wx.GetTopLevelParent, self.LoadPerspective, self.SavePerspective) par leurs équivalents Tkinter/Ttk.
#
# Puisque nous n'avons pas la définition de widgets.Notebook, je vais me baser sur l'utilisation du widget standard tkinter.ttk.Notebook et adapter les méthodes pour qu'elles correspondent au comportement de l'original.
#
# Voici la conversion de EditBook pour votre fichier editortk.py.
class EditBook(ttk.Notebook):
    """
    Fenêtre principale de l'éditeur dans Task Coach, implémentée avec ttk.Notebook.

    Contient les différentes pages d'édition (sujet, apparence, dates, etc.)
    pour modifier les objets de Task Coach.

    Conteneur principal de l'éditeur dans Task Coach (version Tkinter).
    Équivalent à EditBook de editor.py mais utilisant ttk.Notebook.
    """

    # Attributs de classe qui doivent être définis par les sous-classes (TaskEditBook, NoteEditBook, etc.)
    allPageNames = ["subclass responsibility"]
    domainObject = "subclass responsibility"

    def __init__(self, parent, items, taskFile, settings, items_are_new):
        """Initialise l'éditeur avec les objets à éditer."""
        # Initialisation du Notebook Tkinter
        super().__init__(parent)
        self.items = items
        self.settings = settings
        self.taskFile = taskFile  # Ajout de taskFile pour le rendre accessible
        self.items_are_new = items_are_new
        self.pages = {}

        # self.addPages()
        self.addPages(taskFile, items_are_new)
        self.__load_perspective(items_are_new)
        # Liaison de l'événement de changement d'onglet
        self.bind("<<NotebookTabChanged>>", self.on_page_changed)

        # Rendre le Notebook extensible dans son conteneur parent (si pack/grid est utilisé)
        # Ceci est géré par la classe Editor de niveau supérieur

    def NavigateBook(self, forward):
        """Naviguer entre les différentes pages de l'éditeur."""
        # ttk.Notebook utilise self.index(self.select()) pour l'onglet actif
        curSel = self.index(self.select())
        curSel = curSel + 1 if forward else curSel - 1

        if (
            0 <= curSel < self.winfo_children().__len__()
        ):  # Utilise le nombre de widgets
            self.select(curSel)  # tk.Notebook.select(index)

    def addPages(self,taskFile=None,items_are_new=False):
        allowed=self.__pages_to_create()
        saved=self.settings.getlist(self.settings_section(),'pages')
        order=list(dict.fromkeys([n for n in saved if n in allowed]+allowed))
        for name in order:
            page=self.createPage(name); self.pages[name]=page; self.add(page,text=page.pageTitle)

            # Adaptation de SetMinSize
        # En Tkinter, c'est généralement le conteneur parent qui gère le redimensionnement.
        # On peut calculer la taille minimale mais l'appliquer est moins direct qu'en wxPython.
        # width, height = self.__get_minimum_page_size()
        # self.SetMinSize((width, self.GetHeightForPageHeight(height))) # Non implémenté

    def getPage(self,page_name):
        return self.pages.get(page_name)

    def getPageIndex(self,page_name):
        page=self.getPage(page_name)
        return self.index(page) if page is not None else None

    # Méthodes de calcul de taille (à adapter si nécessaire, simplifiées ici)
    def __get_minimum_page_size(self):
        """Calcule la taille minimale de l'éditeur (simplifié)."""
        # En Tkinter, la taille min est souvent gérée par la configuration du widget
        return 0, 0

    def __pages_to_create(self):
        return [name for name in self.allPageNames if self.should_create_page(name)]

    def should_create_page(self,page_name):
        return len(self.items)==1 or self.page_supports_mass_editing(page_name)

    @staticmethod
    def page_supports_mass_editing(page_name):
        """
        Indique si la page prend en charge l'édition de plusieurs éléments.
        """
        return page_name in (
            "subject",
            "dates",
            "progress",
            "budget",
            "appearance",
        )

    def createPage(self,page_name):
        if page_name=='subject': return self.create_subject_page()
        standard={'dates':DatesPage,'progress':ProgressPage,'budget':BudgetPage,'appearance':TaskAppearancePage}
        embedded={'prerequisites':(PrerequisitesPage,'prerequisite'),'categories':(CategoriesPage,'category'),'effort':(EffortPage,'effort'),'notes':(NotesPage,'note'),'attachments':(AttachmentsPage,'attachment')}
        if page_name in standard: return standard[page_name](self.items,self,self.settings)
        cls,prefix=embedded[page_name]
        return cls(self.items,self,self.taskFile,self.settings, f'{prefix}viewerin{self.domainObject}editor')

    def create_subject_page(self):
        """
        Crée la page sujet pour modifier le titre de l'objet.
        """
        return SubjectPage(self.items, self, self.settings)

    def on_page_changed(self,event=None):
        if self.select(): self.nametowidget(self.select()).selected()

        # if operating_system.isMac(): # Non pertinent pour Tkinter dans ce contexte simple
        #     wx.GetTopLevelParent(self).Raise()

    def setFocus(self,column_name):
        names={'attachments':'attachments','notes':'notes','categories':'categories','prerequisites':'prerequisites','dependencies':'prerequisites','timeSpent':'effort'}
        page=self.pages.get(column_name) or self.pages.get(names.get(column_name))
        if page is None:
            page=next((p for p in self.pages.values() if column_name in p.entries()),None)
        if page is None and self.select(): page=self.nametowidget(self.select())
        if page is not None: self.select(page); page.selected(); page.setFocusOnEntry(column_name)

    def isDisplayingItemOrChildOfItem(self, targetItem):
        """Vérifie si un élément donné est en cours de modification ou si l'un de ses enfants est en cours de modification."""
        ancestors = []
        for item in self.items:
            ancestors.extend(item.ancestors())
        return targetItem in self.items + ancestors

    def perspective(self):
        """Renvoie la configuration de mise en page enregistrée (perspective)."""
        # La gestion de perspective est complexe en Tkinter, nous simplifions en retournant une chaîne basée sur les paramètres.
        return self.settings.gettext(self.settings_section(), "perspective")

    def __load_perspective(self,items_are_new=False):
        name='subject'
        if not items_are_new:
            raw=self.perspective()
            if raw.startswith('active_page='):
                value=raw.split('=',1)[1]
                if value in self.pages: name=value
                elif value.isdigit() and int(value)<len(self.pages): name=list(self.pages)[int(value)]
        if self.pages:
            page=self.pages.get(name) or next(iter(self.pages.values())); self.select(page)

    def __save_perspective(self):
        if self.select():
            page=self.nametowidget(self.select()); section=self.settings_section()
            self.settings.settext(section,'perspective','active_page='+page.pageName)
            self.settings.setlist(section,'pages',[self.nametowidget(i).pageName for i in self.tabs()])

    def settings_section(self):
        """Renvoie le nom de la section des paramètres pour la configuration actuelle de l'éditeur."""
        section = self.__settings_section_name()
        if not self.settings.has_section(section):
            self.__create_settings_section(section)
        return section

    def __settings_section_name(self):
        """Renvoie le nom de la section de ce bloc-notes."""
        page_names = self.__pages_to_create()
        sorted_page_names = "_".join(sorted(page_names))
        return f"{self.domainObject}dialog_with_{sorted_page_names}"

    def __create_settings_section(self, section):
        """Crée une nouvelle section de paramètres si elle n'existe pas."""
        self.settings.add_section(section)
        # Initialisation des options
        initial_settings = dict(
            perspective="",
            pages=str(self.__pages_to_create()),
            size="(-1, -1)",
            position="(-1, -1)",
            maximized="False",
        )
        for option, value in initial_settings.items():
            self.settings.init(section, option, value)

    def close_edit_book(self):
        self.__save_perspective()
        for page in self.pages.values(): page.close()


class TaskEditBook(EditBook):
    """
    Classe d'édition spécifique pour les tâches.
    """

    allPageNames = [
        "subject",
        "dates",
        "prerequisites",
        "progress",
        "categories",
        "budget",
        "effort",
        "notes",
        "attachments",
        "appearance",
    ]
    domainObject = "task"

    def create_subject_page(self):
        """
        Méthode pour créer les pages de l'éditeur.

        Returns :
            Une instance de TaskSubjectPage avec self.items, self, et self.settings.
        """
        return TaskSubjectPage(self.items, self, self.settings)


class CategoryEditBook(EditBook):
    """
    Classe d'édition spécifique pour les catégories.
    """

    allPageNames = ["subject", "notes", "attachments", "appearance"]
    domainObject = "category"

    def create_subject_page(self):
        return CategorySubjectPage(self.items, self, self.settings)


class AttachmentEditBook(EditBook):
    """
    Classe d'édition spécifique pour les pièces jointes.
    """

    allPageNames = ["subject", "notes", "appearance"]
    domainObject = "attachment"

    def create_subject_page(self):
        return AttachmentSubjectPage(self.items, self, self.settings)

    def isDisplayingItemOrChildOfItem(self, targetItem):
        return targetItem in self.items


class NoteEditBook(EditBook):
    """
    Classe d'édition spécifique pour les notes.

    Cette classe hérite de `EditBook` et fournit des pages d'édition spécifiques aux notes, telles que :
        - Sujet
        - Catégories
        - Pièces jointes
        - Apparence
    """

    allPageNames = ["subject", "categories", "attachments", "appearance"]
    domainObject = "note"


# L'EffortEditBook est une classe intéressante car, malgré son nom, elle hérite de Page (et non de EditBook) et agit comme un formulaire d'édition complet pour un effort, sans utiliser d'onglets. C'est un conteneur qui organise de nombreux widgets complexes pour la sélection de tâches et l'édition des heures de début/fin.
#
class EffortEditBook(Page):
    """
    Éditeur spécialisé pour l'édition des entrées d'effort (utilise Page et Grid).
    Hérite de la classe Page de base et ajoute des fonctionnalités spécifiques pour modifier les détails de l'effort.
    """

    domainObject = "effort"
    columns = 3  # Utilisation de 3 colonnes pour la mise en page Tkinter Grid

    def __init__(
        self,
        parent,
        efforts,
        taskFile,
        settings,
        items_are_new,
        *args,
        **kwargs,
    ):  # pylint: disable=W0613
        """Initialise l'éditeur avec les efforts et le fichier de tâches donnés."""
        self._descriptionSync = None
        self._descriptionEntry = None
        self._effortList = taskFile.efforts()

        # Initialisation de la liste des tâches
        task_list = taskFile.tasks()
        self._taskList = task.TaskList(task_list)
        self._taskList.extend(
            [
                effort.task()
                for effort in efforts
                if effort.task() not in task_list
            ]
        )
        self._settings = settings
        self._taskFile = taskFile

        # Initialisation de la classe de base (Page)
        super().__init__(efforts, parent, *args, **kwargs)

        # En Tkinter, l'appel pub.subscribe doit être adapté ou mocké.
        # pub.subscribe(self.__onChoicesConfigChanged, "settings.feature.sdtcspans_effort")

        self.addEntries()  # Appel des entrées après l'initialisation

    def __onChoicesConfigChanged(self,value=''):
        """Les choix relatifs sont à intégrer au contrôle DateTimeEntry."""

    def getPage(self, pageName):  # pylint: disable=W0613
        return None  # Un EffortEditBook n'est pas un notebook/onglets

    def settings_section(self):
        """Renvoie la section des paramètres pour la boîte de dialogue d'effort."""
        return "effortdialog"

    def perspective(self):
        """Renvoie la perspective de la boîte de dialogue d'effort."""
        return "effort dialog perspective"

    def addEntries(self):
        """Ajoute les différentes entrées (tâche, heure de début, heure d'arrêt, description) à l'éditeur."""
        self.__add_task_entry()
        self.__add_start_and_stop_entries()
        self.addDescriptionEntry()

        # Configurer le grid pour que la description s'étende
        self.grid_columnconfigure(self.columns - 1, weight=1)
        self.grid_rowconfigure(self._next_row - 1, weight=1)

    def __add_task_entry(self):
        """Ajoute l'entrée de sélection de tâche et le bouton d'édition."""
        # Utilisation d'un cadre pour contenir l'entrée de tâche et le bouton d'édition
        panel = ttk.Frame(self)

        current_task = self.items[0].task()
        self._taskEntry = entry.TaskEntry(
            panel,
            rootTasks=self._taskList.rootItems(),
            selectedTask=current_task,
        )

        # Synchronisation d'attributs (mockée ou réutilisée)
        self._taskSync = attributesync.AttributeSync(
            "task",
            self._taskEntry,
            current_task,
            self.items,
            command.EditTaskCommand,
            event_name="<<TaskEntryChanged>>",  # Adaptation Tkinter
            domain_event_type=self.items[0].taskChangedEventType(),
        )

        edit_task_button = ttk.Button(
            panel, text=_("Edit task"), command=self.onEditTask
        )

        # Mise en page du panel interne (simulant un BoxSizer Horizontal)
        self._taskEntry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        edit_task_button.pack(side=tk.RIGHT, padx=5)  # padx pour l'espacement
        panel.grid_columnconfigure(
            0, weight=1
        )  # S'assurer que l'entrée s'étend

        # Utilisation de la méthode addEntry de Page (qui utilise Grid)
        self.addEntry(_("Task"), panel, flags=[None, tk.NSEW, tk.NSEW])

    def __add_start_and_stop_entries(self):
        """Ajoute les entrées d'heure de début et d'arrêt, y compris les options de temps relatif."""
        # Arguments pour DateTimeEntry
        date_time_entry_kw_args = dict(showSeconds=True)

        # Entrée Heure de début
        current_start_date_time = self.items[0].getStart()
        self._startDateTimeEntry = entry.DateTimeEntry(
            self,
            self._settings,
            current_start_date_time,
            noneAllowed=False,
            showRelative=True,
            **date_time_entry_kw_args,
        )
        # Pas d'équivalent direct pour HideRelativeButton, on l'ignore ou on le mocke.
        # wx.CallAfter(self._startDateTimeEntry.HideRelativeButton)

        self._startDateTimeSync = attributesync.AttributeSync(
            "getStart",
            self._startDateTimeEntry,
            current_start_date_time,
            self.items,
            command.EditEffortStartDateTimeCommand,
            event_name="<<DateTimeEntryChanged>>",
            domain_event_type=self.items[0].startChangedEventType(),
            callback=self.__onStartDateTimeChanged,
        )
        self._startDateTimeEntry.bind(
            "<<DateTimeEntryChanged>>", self.onDateTimeChanged, add="+")

        start_from_last_effort_button = (
            self.__create_start_from_last_effort_button()
        )
        self.addEntry(
            _("Start"),
            self._startDateTimeEntry,
            start_from_last_effort_button,
            flags=[tk.W, tk.NSEW, tk.W],  # Adaptation des flags
        )

        # Entrée Heure d'arrêt
        current_stop_date_time = self.items[0].getStop()
        self._stopDateTimeEntry = entry.DateTimeEntry(
            self,
            self._settings,
            current_stop_date_time,
            noneAllowed=True,
            showRelative=True,
            units=[
                (_("Minute(s)"), 60),
                (_("Hour(s)"), 3600),
                (_("Day(s)"), 24 * 3600),
                (_("Week(s)"), 7 * 24 * 3600),
            ],
            **date_time_entry_kw_args,
        )

        self._stopDateTimeSync = attributesync.AttributeSync(
            "getStop",
            self._stopDateTimeEntry,
            current_stop_date_time,
            self.items,
            command.EditEffortStopDateTimeCommand,
            event_name="<<DateTimeEntryChanged>>",
            domain_event_type=self.items[0].stopChangedEventType(),
            callback=self.__onStopDateTimeChanged,
        )
        self._stopDateTimeEntry.bind(
            "<<DateTimeEntryChanged>>", self.onStopDateTimeChanged, add="+")

        stop_now_button = self.__create_stop_now_button()
        self._invalidPeriodMessage = self.__create_invalid_period_message()

        self.addEntry(
            _("Stop"),
            self._stopDateTimeEntry,
            stop_now_button,
            flags=[tk.W, tk.NSEW, tk.W],
        )

        # Mise à jour et message d'erreur
        self.__onStartDateTimeChanged(current_start_date_time)

        # MOCK : La liaison EVT_TIME_CHOICES_CHANGE est ignorée car c'est une fonctionnalité wxPython complexe
        # self._stopDateTimeEntry.bind(sdtc.EVT_TIME_CHOICES_CHANGE, self.__onChoicesChanged)

        self.addEntry(
            "", self._invalidPeriodMessage
        )  # Message d'erreur sans label

    def __onStartDateTimeChanged(self, value):
        """Actualise la référence temporelle de l'effort."""
        if hasattr(self, "_stopDateTimeEntry"):
            self._stopDateTimeEntry.SetRelativeChoicesStart(value)
        if hasattr(self, '_invalidPeriodMessage'):
            self.onDateTimeChanged()

    def __create_start_from_last_effort_button(self):
        """Crée un bouton pour démarrer l'effort à partir du dernier effort arrêté."""
        button = ttk.Button(
            self,
            text=_("Start tracking from last stop time"),
            command=self.onStartFromLastEffort,
        )
        if self._effortList.maxDateTime() is None:
            button.configure(state=tk.DISABLED)  # Désactiver le bouton
        return button

    def __create_stop_now_button(self):
        """Crée un bouton pour arrêter l'effort en cours."""
        button = ttk.Button(
            self, text=_("Stop tracking now"), command=self.onStopNow
        )
        return button

    def __create_invalid_period_message(self):
        """Crée un message à afficher si l'heure de début est après l'heure d'arrêt."""
        text = ttk.Label(self, text="", foreground="red")
        # En Tkinter, il est plus simple de changer la couleur que la police pour un statut.
        # font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        # font.SetWeight(wx.FONTWEIGHT_BOLD)
        # text.SetFont(font)
        return text

    def onStartFromLastEffort(self, event=None):
        """Gère l'événement de démarrage de l'effort depuis le dernier effort arrêté."""
        maxDateTime = self._effortList.maxDateTime()
        if self._startDateTimeEntry.GetValue() != maxDateTime:
            self._startDateTimeEntry.SetValue(self._effortList.maxDateTime())
            # Déclenche la synchronisation manuellement après SetValue (l'entrée TK mockée ne le fait pas automatiquement)
            self._startDateTimeSync.onAttributeEdited(event)
        self.onDateTimeChanged(event)

    def onStopNow(self):
        """Gère l'événement d'arrêt de l'effort en cours."""
        command.StopEffortCommand(self._effortList, self.items).do()

    def onStopDateTimeChanged(self, event=None):
        """Gère les modifications apportées à l'heure d'arrêt."""
        self.onDateTimeChanged(event)

    def __onStopDateTimeChanged(self,new_value):
        if hasattr(self,'_invalidPeriodMessage'): self.onDateTimeChanged()

    def onDateTimeChanged(self, event=None):
        """Gère les modifications apportées à l'heure de début ou de fin et met à jour le message de période invalide."""
        # event.Skip() # Non pertinent en Tkinter
        self.__update_invalid_period_message()

    def __update_invalid_period_message(self):
        """Met à jour le message de période invalide en fonction des heures de début et de fin."""
        message = (
            ""
            if self.__is_period_valid()
            else _("Warning: start must be earlier than stop")
        )
        self._invalidPeriodMessage.config(text=message)

    def __is_period_valid(self):
        try:
            start=self._startDateTimeEntry.GetValue(); stop=self._stopDateTimeEntry.GetValue()
            return stop in (None,date.DateTime()) or start<stop
        except (ValueError,tk.TclError): return False

    def onEditTask(self):
        selected=self._taskEntry.GetValue()
        if selected is not None:
            TaskEditor(self.winfo_toplevel(),[selected],self._settings,self._taskFile.tasks(),self._taskFile)

    def addDescriptionEntry(self):
        # pylint: disable=W0201
        """Ajoute l'entrée de description."""

        def combined_description(items):
            distinctDescriptions = set(item.description() for item in items)
            if len(distinctDescriptions) == 1 and distinctDescriptions.pop():
                return items[0].description()
            lines = ["[%s]" % _("Edit to change all descriptions")]
            lines.extend(
                item.description() for item in items if item.description()
            )
            return "\n\n".join(lines)

        current_description = (
            self.items[0].description()
            if len(self.items) == 1
            else combined_description(self.items)
        )
        self._descriptionEntry = widgetstk.textctrltk.MultiLineTextCtrl(
            self, current_description
        )
        # La gestion des polices est complexe en Tkinter et est ignorée pour l'instant.
        # Plus maintenant :
        from taskcoachlib.guitk.dialog.preferencestk import (
            applyDescriptionFont,
        )

        applyDescriptionFont(
            self._descriptionEntry,
            self.settings,
        )

        self._descriptionSync = attributesync.AttributeSync(
            "description",
            self._descriptionEntry,
            current_description,
            self.items,
            command.EditDescriptionCommand,
            event_name="<FocusOut>",  # wx.EVT_KILL_FOCUS équivalent Tkinter
            domain_event_type=self.items[0].descriptionChangedEventType(),
        )
        self.addEntry(_("Description"), self._descriptionEntry, growable=True)

    def setFocus(self, column_name):
        """Définit le focus sur une entrée spécifique."""
        self.setFocusOnEntry(column_name)

    def isDisplayingItemOrChildOfItem(self, item):
        """Détermine si un élément donné est en cours de modification."""
        if hasattr(item, "setTask"):
            return self.items[0] == item  # Effort régulier
        else:
            return item.mayContain(
                self.items[0]
            )  # Effort composite (tâche/catégorie)

    def entries(self):
        """Renvoie les entrées clés de l'éditeur."""
        return dict(
            firstEntry=getattr(self, "_startDateTimeEntry", None),
            task=getattr(self, "_taskEntry", None),
            period=getattr(self, "_stopDateTimeEntry", None),
            description=getattr(self, "_descriptionEntry", None),
            timeSpent=getattr(self, "_stopDateTimeEntry", None),
            revenue=getattr(self, "_taskEntry", None),
        )

    def close_edit_book(self):
        self.close()


#  La classe Editor sert de gestionnaire de fenêtre de niveau supérieur, remplaçant le wx.Dialog de wxPython par un tk.Toplevel de Tkinter. Elle orchestre le cycle de vie de la fenêtre d'édition, gère les événements de fermeture et les raccourcis clavier.
#
# Voici la conversion de la classe Editor en utilisant tk.Toplevel, ainsi que les adaptations nécessaires pour les dépendances wxPython. J'ai inclus les classes d'éditeurs spécialisés (TaskEditor, EffortEditor, etc.) pour maintenir la cohérence structurelle.
# class Editor(tk.Toplevel):
class Editor(tk.Toplevel):
    """Fenêtre d’édition non modale : les commandes sont appliquées immédiatement."""
    plural_title=_('Multiple items'); singular_title=_('%s'); EditBookClass=None
    def __init__(self,parent,items,settings,container,task_file,*args,**kwargs):
        self._items=list(items)
        if not self._items: raise ValueError('Aucun objet à éditer')
        self._settings,self._taskFile,self._container=settings,task_file,container
        self.__items_are_new=kwargs.pop('items_are_new',False)
        column=kwargs.pop('columnName',''); kwargs.pop('bitmap',None); kwargs.pop('call_after',None)
        super().__init__(parent,*args,**kwargs)
        self.parent=parent; self._closed=False; self._subject_topic=None; self._interior=None
        self.title(self.get_title()); self.geometry('760x520')
        try:
            self._interior=self.createInterior(self); self._interior.pack(fill='both',expand=True,padx=8,pady=8)
            self._interior_frame=self._interior
            self.create_buttons()
            self.protocol('WM_DELETE_WINDOW',self.on_close_editor)
            self.bind('<Escape>',self.on_close_editor,add='+')
            patterns.Publisher().registerObserver(self.on_item_removed,eventType=container.removeItemEventType(),eventSource=container)
            if len(self._items)==1:
                self._subject_topic=self._items[0].subjectChangedEventType()
                if self._subject_topic.startswith('pubsub'): pub.subscribe(self._on_subject_pub,self._subject_topic)
                else: patterns.Publisher().registerObserver(self.on_subject_changed,eventType=self._subject_topic,eventSource=self._items[0])
            self.center_on_parent()
            self._focus_job=self.after_idle(lambda: self._interior.setFocus(column or ("firstEntry" if not self.__items_are_new else "subject")))
        except Exception:
            self.destroy(); raise
    def createInterior(self,parent):
        return self.EditBookClass(parent,self._items,self._taskFile,self._settings,self.__items_are_new)
    def create_interior(self):
        return self._interior
    def create_buttons(self):
        frame=ttk.Frame(self); frame.pack(fill='x',padx=10,pady=8)
        ttk.Button(frame,text=_('Close'),command=self.on_close_editor).pack(side='right')
    def get_title(self):
        return self.plural_title if len(self._items)>1 else self.singular_title % self._items[0].subject()
    def SetTitle(self): self.title(self.get_title())
    def center_on_parent(self,parent=None):
        parent=parent or self.master; self.update_idletasks()
        x=parent.winfo_rootx()+(parent.winfo_width()-self.winfo_width())//2
        y=parent.winfo_rooty()+(parent.winfo_height()-self.winfo_height())//2
        self.geometry(f'+{max(0,x)}+{max(0,y)}')
    def _on_subject_pub(self,newValue,sender):
        if sender in self._items: self.on_subject_changed()
    def on_subject_changed(self,event=None):
        if not self._closed: self.SetTitle()
    def on_item_removed(self,event):
        if any(self._interior.isDisplayingItemOrChildOfItem(i) for i in event.values()):
            self.after_idle(self._close_if_deleted)
    def _close_if_deleted(self):
        if not self._closed and any(i.isDeleted() for i in self._items): self.on_close_editor()
    def on_activate(self,event=None): pass
    def on_close_editor(self,event=None):
        if not self._closed:
            focus=self.focus_get()
            if focus is not None and focus.winfo_toplevel() is self:
                focus.event_generate('<FocusOut>')
            self.destroy()
    def on_ok(self,event=None): self.on_close_editor(event)
    def on_cancel(self,event=None): self.on_close_editor(event)
    on_close=on_ok; ok=on_ok; cancel=on_cancel
    def show(self): self.deiconify(); self.lift()
    def destroy(self):
        if self._closed: return
        self._closed=True
        if hasattr(self,"_focus_job"):
            self.after_cancel(self._focus_job)
        try:
            if self._interior is not None: self._interior.close_edit_book()
        finally:
            patterns.Publisher().removeObserver(self.on_item_removed)
            patterns.Publisher().removeObserver(self.on_subject_changed)
            if self._subject_topic and self._subject_topic.startswith('pubsub'):
                pub.unsubscribe(self._on_subject_pub,self._subject_topic)
            super().destroy()


class TaskEditor(Editor):
    """Éditeur pour les tâches."""

    plural_title = _("Multiple tasks")
    singular_title = _("%s (task)")
    # NOTE: TaskEditBook doit être définie dans editortk.py et hériter de EditBook
    # EditBookClass = TaskSubjectPage
    EditBookClass = TaskEditBook


class CategoryEditor(Editor):
    """Éditeur pour les catégories."""

    plural_title = _("Multiple categories")
    singular_title = _("%s (category)")
    # NOTE: CategoryEditBook doit être définie
    # EditBookClass = CategorySubjectPage
    EditBookClass = CategoryEditBook


class NoteEditor(Editor):
    """Éditeur pour les notes."""

    plural_title = _("Multiple notes")
    singular_title = _("%s (note)")
    # NOTE: NoteEditBook doit être définie
    # EditBookClass = NoteSubjectPage
    EditBookClass = NoteEditBook


class AttachmentEditor(Editor):
    """Éditeur pour les pièces jointes."""

    plural_title = _("Multiple attachments")
    singular_title = _("%s (attachment)")
    # NOTE: AttachmentEditBook doit être définie
    # EditBookClass = AttachmentSubjectPage
    EditBookClass = AttachmentEditBook


class EffortEditor(Editor):
    """Éditeur pour les efforts (utilise EffortEditBook qui n'a pas d'onglets)."""

    plural_title = _("Multiple efforts")
    singular_title = _("%s (effort)")
    # NOTE: EffortEditBook doit être définie (nous l'avons convertie précédemment)
    # EditBookClass = EffortSubjectPage
    EditBookClass = EffortEditBook


# Un exemple simple d'objet de domaine pour les tests.
_LOCAL_VIEWER_BASES = {
    'LocalCategoryViewer': ('categorytk','BaseCategoryViewer',_LocalCategoryViewerMixin),
    'LocalAttachmentViewer': ('attachmenttk','Attachmentviewer',_LocalAttachmentViewerMixin),
    'LocalNoteViewer': ('notetk','BaseNoteViewer',_LocalNoteViewerMixin),
    'LocalPrerequisiteViewer': ('tasktk','CheckableTaskViewer',_LocalPrerequisiteViewerMixin),
}

def _local_viewer_class(name):
    """Charge le véritable viewer seulement lorsque l’onglet en a besoin."""
    from importlib import import_module
    if name not in globals():
        module,base,mixin=_LOCAL_VIEWER_BASES[name]
        parent=getattr(import_module('taskcoachlib.guitk.viewer.'+module),base)
        globals()[name]=type(name,(mixin,parent),{'__module__':__name__})
    return globals()[name]

def __getattr__(name):
    if name in _LOCAL_VIEWER_BASES: return _local_viewer_class(name)
    raise AttributeError(name)

class MockDomainItem:
    # def __init__(self, subject):
    def __init__(self, subject, description=""):
        self._subject = subject
        self._description = description

    def subject(self):
        return self._subject

    def description(self):
        return self._description

    def set_subject(self, new_subject):
        print(f"Sujet de {self._subject} mis à jour en {new_subject}")
        self._subject = new_subject

    def set_description(self, new_description):
        self._description = new_description


class MockTask(MockDomainItem):
    def __init__(self, subject, description="", priority=0):
        super().__init__(subject, description)
        self._priority = priority

    def priority(self):
        return self._priority

    def set_priority(self, new_priority):
        self._priority = new_priority


class MockCategory(MockDomainItem):
    def __init__(self, subject, description="", exclusive_subcategories=False):
        super().__init__(subject, description)
        self._exclusive_subcategories = exclusive_subcategories

    def hasExclusiveSubcategories(self):
        return self._exclusive_subcategories


class MockAttachment(MockDomainItem):
    def __init__(self, subject, description="", location=""):
        super().__init__(subject, description)
        self._location = location

    def location(self):
        return self._location

    def set_location(self, new_location):
        self._location = new_location


# Pour exécuter un exemple :
if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()  # Cacher la fenêtre principale

    # Mock settings et taskFile
    class MockSettings:
        def get(self, section, key):
            return ""

    class MockTaskFile:
        pass

    # Créez quelques objets de domaine mock
    # task1 = MockDomainItem("Faire les courses")
    task1 = MockTask("Faire les courses", "Acheter du lait et du pain", 5)
    # task2 = MockDomainItem("Rédiger le rapport")
    task2 = MockTask("Rédiger le rapport", "Rapport mensuel", 8)

    settings = MockSettings()
    task_file = MockTaskFile()

    # Créez un éditeur pour une seule tâche
    # editor_task = TaskEditor(root, [task1])
    editor = TaskEditor(root, [task1], settings, None, task_file)
    # editor_task.mainloop()
    editor.mainloop()

    # Créez un éditeur pour plusieurs tâches
    editor_tasks = TaskEditor(root, [task1, task2])
    editor_tasks.mainloop()
