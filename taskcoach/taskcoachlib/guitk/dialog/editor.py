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

import logging
import tkinter as tk
from tkinter import ttk, messagebox
from importlib import import_module
from pubsub import pub
from taskcoachlib.i18n import _
from taskcoachlib import patterns, command, render
from taskcoachlib.guitk.dialog import entrytk as entry, attributesynctk as attributesync
from taskcoachlib.domain import task, date, note, attachment
from taskcoachlib.widgetstk.notebooktk import ScrolledBookPage

log = logging.getLogger(__name__)


class _PriorityEntry(ttk.Spinbox):
    """Spinbox à valeur entière strictement comprise dans les bornes."""

    def GetValue(self):
        """Retourne la priorité ou signale une saisie hors limites."""
        value = int(self.get())
        if not int(float(self.cget('from'))) <= value <= int(float(self.cget('to'))):
            raise ValueError('Priority outside configured limits')
        return value

    def SetValue(self, value):
        """Actualise silencieusement le contrôle."""
        self.set(value)


class _EditorAttributeSync(attributesync.AttributeSync):
    """Ajoute une validation explicite des valeurs mixtes au synchroniseur existant.

    La base ne crée une commande que lorsque la représentation change. Le bouton
    d'application permet également de retenir la valeur de résumé inchangée.
    Les champs protégés utilisés ici appartiennent au contrat interne de la
    version d'attributesynctk.py auditée avec cet éditeur.
    """

    def apply_to_all(self):
        """Applique une valeur affichée, même si elle est identique au résumé."""
        if self._closed or self._busy or len(self._items) < 2:
            return
        value = self.getValue()
        if value != self._displayValue:
            self.onAttributeEdited()
            return
        if all(getattr(item, self._getter)() == value for item in self._items):
            return
        self._busy = True
        try:
            edit = self._commandClass(None, self._items, **self.commandKwArgs(value))
            if edit.canDo():
                edit.do()
                self._accept_value(value, update_control=False)
        finally:
            self._busy = False


# class Page(ttk.Frame):
class Page(patterns.Observer, ttk.Frame):
    """Page d’édition, propriétaire des synchronisations et abonnements."""

    pageName = "base"
    pageTitle = "Base Page"
    pageIcon = None
    columns = 2  # Par défaut, deux colonnes pour l'édition

    def __init__(self, items, parent, settings=None, *args, **kwargs):
        """Initialise le cadre et les ressources avant la construction des champs."""
        self.items = list(items)
        if not self.items:
            raise ValueError('Aucun objet à éditer')
        super().__init__(parent, *args, **kwargs)
        self.settings = settings
        self.entries_dict = {}
        self._next_row = 0
        self._closed = False
        self._subscriptions = []
        self._syncs = []
        self.columnconfigure(1 if self.columns > 1 else 0, weight=1)

    def selected(self):
        """Point d’extension pour les pages chargées à la demande."""

    def addEntry(self, label, widget, *extra, row=None, flags=None, growable=False):
        """Place une ligne ; flags est accepté pour les anciens appelants."""
        if row is None:
            row = self._next_row
        self._next_row = max(self._next_row, row + 1)
        if label:
            ttk.Label(self, text=label).grid(row=row, column=0, sticky='w', padx=5, pady=2)
        col = 1 if label else 0
        span = self.columns - col - len(extra)
        if span < 1:
            raise ValueError('Nombre de contrôles supérieur aux colonnes de la page')
        widget.grid(row=row, column=col, columnspan=span, sticky='nsew' if growable else 'ew', padx=5, pady=2)
        for i, control in enumerate(extra):
            control.grid(row=row, column=self.columns-len(extra)+i, sticky='ew', padx=5)
        if growable:
            self.rowconfigure(row, weight=1)
        if label:
            self.entries_dict.setdefault(label.lower().replace(' ', '_'), widget)

    def addLine(self):
        """Insère un séparateur horizontal sur toute la page."""
        self.addEntry(None, ttk.Separator(self, orient='horizontal'))

    def addEntries(self):
        """Construit les champs dans les sous-classes."""

    def entries(self):
        """Retourne les contrôles accessibles par leur nom de colonne."""
        return self.entries_dict

    def setFocusOnEntry(self, entry_name):
        """Cible un champ ou le premier champ de la page."""
        controls = self.entries()
        control = controls.get(entry_name)
        if control is None:
            control = controls.get('firstEntry')
        if control is not None:
            control.focus_set()

    def focusTextControl(self):
        """Place le focus sur le premier contrôle éditable."""
        self.setFocusOnEntry('firstEntry')

    def _sync(self, key, widget, value, commandClass, event=None, topic=None, **kwargs):
        """Installe la synchronisation typée et la conserve pour la fermeture."""
        sync = _EditorAttributeSync(key, widget, value, self.items, commandClass,
            event or widget.ValueChangedEventType,
            topic or getattr(self.items[0], key+'ChangedEventType')(), **kwargs)
        self._syncs.append(sync)
        setattr(self, '_'+key+'Sync', sync)
        self.entries_dict[key] = widget
        self.entries_dict.setdefault('firstEntry', widget)
        return sync

    def _observe(self, callback, topic, source=None):
        """Abonne au bus approprié ; le callback doit respecter sa signature."""
        if topic.startswith('pubsub') or topic.startswith('settings.'):
            if (callback, topic) not in self._subscriptions:
                pub.subscribe(callback, topic)
                self._subscriptions.append((callback, topic))
        else:
            self.registerObserver(callback, eventType=topic, eventSource=source)

    def _value(self, key, fallback):
        """Conserve une valeur commune en édition multiple, sinon le résumé neutre."""
        values = [getattr(item, key)() for item in self.items]
        return values[0] if all(v == values[0] for v in values) else fallback

    def _add_mixed_apply(self, key, sync, label):
        """Permet de choisir explicitement une valeur déjà affichée en mode mixte."""
        if len(self.items) < 2:
            return
        values = [getattr(item, key)() for item in self.items]
        if all(v == values[0] for v in values):
            return
        def apply():
            try:
                sync.apply_to_all()
            except (ValueError, tk.TclError, OverflowError):
                messagebox.showwarning(_('Invalid value'), label, parent=self)
        button = ttk.Button(self, text=_('Mixed values: apply to all') + ' — ' + label, command=apply)
        self.addEntry(None, button)

    def commit(self):
        """Valide les saisies avant la destruction, sans appliquer les résumés inchangés."""
        syncs = list(self._syncs)
        for value in tuple(vars(self).values()):
            if isinstance(value, attributesync.AttributeSync) and value not in syncs:
                syncs.append(value)
        for sync in syncs:
            try:
                sync.getValue()
            except (ValueError, tk.TclError, OverflowError):
                messagebox.showwarning(_('Invalid value'), _('Correct the invalid field before closing.'), parent=self)
                sync._entry.focus_set()
                return False
        for sync in syncs:
            sync.onAttributeEdited()
        return True

    def close(self):
        """Libère toutes les synchronisations et observations de la page une seule fois."""
        if self._closed:
            return
        self._closed = True
        syncs = list(self._syncs)
        for value in tuple(vars(self).values()):
            if isinstance(value, attributesync.AttributeSync) and value not in syncs:
                syncs.append(value)
        for sync in syncs:
            try:
                sync.close()
            except Exception:
                log.exception('Fermeture de synchronisation impossible')
        for callback, topic in self._subscriptions:
            try:
                pub.unsubscribe(callback, topic)
            except Exception:
                log.exception('Désabonnement impossible : %s', topic)
        self._subscriptions.clear()
        self.removeInstance()

    def destroy(self):
        """Libère la page même lors d’une destruction directe du parent."""
        try:
            self.close()
        finally:
            super().destroy()


class SubjectPage(Page):
    """
    Gère l'édition du sujet d'un objet.

    Page d'édition pour modifier le sujet d'un objet dans Task Coach.
    """
    pageName = 'subject'
    pageTitle = _('Description')
    pageIcon = 'pencil_icon'

    def __init__(self, items, parent, settings, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        self._settings = settings
        super().__init__(items, parent, settings, *args, **kwargs)
        self._modificationTextEntry = None
        self._descriptionSync = None
        self._subjectSync = None
        self.subject_entry = None
        self._descriptionEntry = None
        self._settings = settings
        self.addEntries()

    def addEntries(self):
        """
        Ajoute les champs d'entrée spécifiques pour l'édition du sujet.
        """
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addSubjectEntry(self):
        """Édite le sujet avec une commande, y compris pour plusieurs objets."""
        current = self._value('subject', '')
        self.subject_entry = ttk.Entry(self)
        self.subject_entry.insert(0, current)
        self.addEntry(_('Subject'), self.subject_entry)
        self._subjectSync = self._sync('subject', self.subject_entry, current, command.EditSubjectCommand, ('<FocusOut>', '<Return>'))
        self._add_mixed_apply('subject', self._subjectSync, _('Subject'))

    def __modification_text(self):
        """Calculer la modification du texte pour la page.

        Cette méthode privée calcule le texte à afficher pour la date de modification,
        en tenant compte des dates minimale et maximale.
        """
        modification_datetimes = [item.modificationDateTime() for item in self.items]
        min_modification_datetime = min(modification_datetimes)
        max_modification_datetime = max(modification_datetimes)
        modification_text = render.dateTime(min_modification_datetime, humanReadable=True)
        if max_modification_datetime - min_modification_datetime > date.ONE_MINUTE:
            modification_text += ' - %s' % render.dateTime(max_modification_datetime, humanReadable=True)
        return modification_text

    def addDescriptionEntry(self):
        """Synchronise réellement le texte multiligne."""
        from taskcoachlib.guitk.dialog.preferencestk import applyDescriptionFont
        current = self._value('description', '')
        self._descriptionEntry = tk.Text(self, height=6, wrap='word', undo=True)
        applyDescriptionFont(self._descriptionEntry, self.settings)
        self._descriptionEntry.insert('1.0', current)
        self.addEntry(_('Description'), self._descriptionEntry, growable=True)
        self._descriptionSync = self._sync('description', self._descriptionEntry, current, command.EditDescriptionCommand, '<FocusOut>')
        self._add_mixed_apply('description', self._descriptionSync, _('Description'))

    def addDateTimeEntries(self, label, attribute_name):
        """Affiche une plage de dates sans tenter de créer un range de DateTime."""
        values = [getattr(i, attribute_name)() for i in self.items]
        text = render.dateTime(min(values), humanReadable=True)
        if max(values) - min(values) > date.ONE_MINUTE:
            text += ' - ' + render.dateTime(max(values), humanReadable=True)
        control = ttk.Label(self, text=text)
        self.addEntry(label, control)
        self.entries_dict[attribute_name] = control
        return control

    def addCreationDateTimeEntry(self):
        """Affiche la date de création."""
        self._creationTextEntry = self.addDateTimeEntries(_('Creation date'), 'creationDateTime')

    def addModificationDateTimeEntry(self):
        """Affiche la date de modification et observe le domaine."""
        self._modificationTextEntry = self.addDateTimeEntries(_('Modification date'), 'modificationDateTime')
        for topic in self.items[0].modificationEventTypes():
            if topic.startswith('pubsub'):
                self._observe(self.onAttributeChanged, topic, self.items[0])
            else:
                for item in self.items:
                    self._observe(self.on_subject_changed, topic, item)

    def on_subject_changed(self, event=None):
        """Actualise la date de modification affichée."""
        if not self._closed and self._modificationTextEntry is not None:
            self._modificationTextEntry.configure(text=self.__modification_text())

    def update_item_value(self):
        """Valide la saisie du sujet."""
        self._subjectSync.onAttributeEdited()

    def close(self):
        """Libère les ressources détenues par cette classe."""
        super().close()

    def entries(self):
        """Retourne les contrôles accessibles pour la navigation."""
        return self.entries_dict

    def onAttributeChanged(self, newValue, sender):
        """Filtre les notifications selon les objets édités."""
        if sender in self.items:
            self.on_subject_changed()


class TaskSubjectPage(SubjectPage):
    """
    Page d'édition pour le sujet et la priorité d'une tâche.
    """

    def addEntries(self):
        """
        Ajoute les champs d'entrée pour le sujet et la priorité de la tâche.
        """
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addPriorityEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addPriorityEntry(self):
        """Édite la priorité entière dans les limites historiques de 0 à 10."""
        current = self._value('priority', 0)
        self._priorityEntry = _PriorityEntry(self, from_=0, to=10, width=10)
        self._priorityEntry.set(current)
        self.addEntry(_('Priority'), self._priorityEntry)
        sync = self._sync('priority', self._priorityEntry, current, command.EditPriorityCommand, ('<Return>', '<FocusOut>'))
        self._priorityEntry.configure(command=sync.onAttributeEdited)
        self._add_mixed_apply('priority', sync, _('Priority'))

    def entries(self):
        """Retourne un dictionnaire contenant les références aux contrôles.

        This method overrides the entries method from the parent class.
        It calls the parent's entries method to get a dictionary containing references to existing controls.
        It adds a new key-value pair to the dictionary, where the key is "priority" and the value is the reference to the spin control (self._priorityEntry).
        It returns the updated dictionary containing references to all controls on the page.
        """
        entries = super().entries()
        entries['priority'] = self.entries_dict['priority']
        return entries


class CategorySubjectPage(SubjectPage):
    """
    Page d'édition pour le sujet des catégories.
    """

    def addEntries(self):
        """
        Ajoute les entrées de l'interface, y compris les sous-catégories exclusives.
        """
        self.addSubjectEntry()
        self.addDescriptionEntry()
        self.addExclusiveSubcategoriesEntry()
        self.addStylePriorityEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addExclusiveSubcategoriesEntry(self):
        current = self._value('hasExclusiveSubcategories', False)
        control = entry.ChoiceEntry(self, [(False, _('No')), (True, _('Yes'))], current)
        self.addEntry(_('Mutually exclusive subcategories'), control)
        sync = self._sync('hasExclusiveSubcategories', control, current, command.EditExclusiveSubcategoriesCommand, topic=self.items[0].exclusiveSubcategoriesChangedEventType())
        self._add_mixed_apply('hasExclusiveSubcategories', sync, _('Mutually exclusive subcategories'))


    def addStylePriorityEntry(self):
        """Édite la priorité de style, distincte de la priorité des tâches."""
        current = self._value('stylePriority', 0)
        self._stylePriorityEntry = _PriorityEntry(self, from_=-999, to=999, width=10)
        self._stylePriorityEntry.set(current)
        self.addEntry(_('Style priority'), self._stylePriorityEntry)
        sync = self._sync('stylePriority', self._stylePriorityEntry, current,
                          command.EditStylePriorityCommand, ('<Return>', '<FocusOut>'))
        self._stylePriorityEntry.configure(command=sync.onAttributeEdited)
        self._add_mixed_apply('stylePriority', sync, _('Style priority'))


class AttachmentSubjectPage(SubjectPage):
    """
    Page d'édition pour les pièces jointes.
    """

    def addEntries(self):
        """
        Ajoute les champs d'édition spécifiques aux pièces jointes.
        """
        self.addSubjectEntry()
        self.addTypeEntry()
        self.addLocationEntry()
        self.addDescriptionEntry()
        self.addCreationDateTimeEntry()
        self.addModificationDateTimeEntry()

    def addTypeEntry(self):
        """Affiche le type de pièce jointe sans permettre de modifier sa classe."""
        types = {item.type_ for item in self.items}
        labels = {'file': _('File'), 'uri': _('URL'), 'mail': _('Mail')}
        value = labels.get(next(iter(types)), next(iter(types))) if len(types) == 1 else _('Mixed')
        self._typeEntry = ttk.Label(self, text=value)
        self.addEntry(_('Type'), self._typeEntry)
        self.entries_dict['type'] = self._typeEntry

    def addLocationEntry(self):
        """Édite l'emplacement ; le sélecteur n'est proposé que pour des fichiers."""
        current = self._value('location', '')
        frame = ttk.Frame(self)
        self._locationEntry = ttk.Entry(frame)
        self._locationEntry.insert(0, current)
        self._locationEntry.pack(side='left', fill='x', expand=True)
        if all((i.type_ == 'file' for i in self.items)):
            ttk.Button(frame, text=_('Browse'), command=self.on_browse_location).pack(side='right')
        self.addEntry(_('Location'), frame)
        self._locationSync = self._sync('location', self._locationEntry, current, command.EditAttachmentLocationCommand, ('<FocusOut>', '<Return>'))
        self._add_mixed_apply('location', self._locationSync, _('Location'))

    def on_browse_location(self):
        """Choisit un fichier et applique la commande de changement de chemin."""
        from tkinter import filedialog
        filename = filedialog.askopenfilename(parent=self)
        if filename:
            self._locationSync.setValue(filename)
            self._locationSync.onAttributeEdited()


    def onSelectLocation(self, event=None):
        """Alias historique du sélecteur de fichier."""
        self.on_browse_location()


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
    pageName = 'appearance'
    pageTitle = _('Appearance')
    pageIcon = 'eye_icon'
    columns = 5

    def __init__(self, items, parent, settings, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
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
        """Construit les valeurs dérivées, les surcharges et les valeurs effectives."""
        self._appearanceSummary = []
        self._addAppearanceSummary(_('Derived values'), [
            (_('Foreground color'), 'derivedFgColor', 'derivedFgColorSource'),
            (_('Background color'), 'derivedBgColor', 'derivedBgColorSource'),
            (_('Font'), 'derivedFont', 'derivedFontSource'), (_('Icon'), 'derivedIcon', 'derivedIconSource')])
        self.addEntry(None, ttk.Label(self, text=_('Override values')))
        self.addColorEntries()
        self.addFontEntry()
        self.addIconEntry()
        self._addAppearanceSummary(_('Effective values'), [
            (_('Foreground color'), 'effectiveFgColor', 'effectiveFgColorSource'), (_('Background color'), 'effectiveBgColor', 'effectiveBgColorSource'),
            (_('Font'), 'effectiveFont', 'effectiveFontSource'), (_('Icon'), 'effectiveIcon', 'effectiveIconSource')])
        if len(self.items) == 1:
            self._refreshAppearanceSummary()
            topic = self.items[0].appearanceChangedEventType()
            self._observe(self._appearancePub if topic.startswith('pubsub') else self._refreshAppearanceSummary, topic, self.items[0])
            # Le domaine publie les événements effectifs via patterns.Event,
            # malgré le préfixe 'pubsub.effective'.
            for attr in ('effectiveFgColor', 'effectiveBgColor', 'effectiveFont', 'effectiveIcon'):
                getter = getattr(self.items[0], attr + 'ChangedEventType', None)
                if callable(getter):
                    self.registerObserver(self._refreshAppearanceSummary, eventType=getter(), eventSource=self.items[0])

    def addColorEntries(self):
        """Crée les deux sélecteurs de couleur."""
        self.addColorEntry(_('Foreground color'), 'foreground', '#000000')
        self.addColorEntry(_('Background color'), 'background', '#FFFFFF')

    def addColorEntry(self, labelText, colorType, defaultColor):
        """Relie la couleur explicite, sans écraser une couleur héritée."""
        key = colorType + 'Color'
        current = self._value(key, None)
        control = entry.ColorEntry(self, current, defaultColor)
        setattr(self, '_' + key + 'Entry', control)
        commandClass = getattr(command, 'Edit' + colorType.capitalize() + 'ColorCommand')
        sync = self._sync(key, control, current, commandClass, topic=self.items[0].appearanceChangedEventType())
        self.addEntry(labelText, control)
        self._add_mixed_apply(key, sync, labelText)

    def addFontEntry(self):
        """Crée le sélecteur de police."""
        current = self._value('font', None)
        self._fontEntry = entry.FontEntry(self, current)
        self._fontSync = self._sync('font', self._fontEntry, current, command.EditFontCommand, topic=self.items[0].appearanceChangedEventType())
        self.addEntry(_('Font'), self._fontEntry)
        self._add_mixed_apply('font', self._fontSync, _('Font'))

    def addIconEntry(self):
        """Crée le sélecteur d’icône."""
        current = self._value('icon', '')
        self._iconEntry = entry.IconEntry(self, current)
        self._iconSync = self._sync('icon', self._iconEntry, current, command.EditIconCommand, topic=self.items[0].appearanceChangedEventType())
        self.addEntry(_('Icon'), self._iconEntry)
        self._add_mixed_apply('icon', self._iconSync, _('Icon'))

    def entries(self):
        """Retourne aussi l’alias historique iconName utilisé par les viewers."""
        return dict(super().entries(), iconName=self._iconEntry)

    def _addAppearanceSummary(self, title, getters):
        """Affiche les valeurs calculées par le domaine en lecture seule."""
        if len(self.items) != 1:
            return
        self.addLine()
        self.addEntry(None, ttk.Label(self, text=title))
        for label, getter, source_getter in getters:
            if callable(getattr(self.items[0], getter, None)):
                control = ttk.Label(self, wraplength=520)
                self.addEntry(label, control)
                self._appearanceSummary.append((control, getter, source_getter))

    def _refreshAppearanceSummary(self, event=None):
        """Relit les valeurs d’apparence sans modifier les contrôles d’édition."""
        if self._closed:
            return
        item = self.items[0]
        for control, getter, source in self._appearanceSummary:
            value = getattr(item, getter)()
            origin = getattr(item, source, lambda: '')() if source else ''
            control.configure(text=f'{value or "—"}' + (f' ({origin})' if origin else ''))

    def _appearancePub(self, newValue, sender):
        """Adapte la notification PubSub de l’apparence."""
        if sender in self.items:
            self._refreshAppearanceSummary()


class DatesPage(Page):
    """Édition des dates, du statut, de la durée planifiée et de la récurrence."""
    pageName, pageTitle, pageIcon = 'dates', _('Dates'), 'calendar_icon'

    def __init__(self, items, parent, settings, items_are_new=False, *args, **kwargs):
        """Construit les entrées en conservant le contrat historique."""
        self.items_are_new = items_are_new
        super().__init__(items, parent, settings, *args, **kwargs)
        self.addEntries()

    def addEntries(self):
        """Ajoute les dates et les valeurs métier associées."""
        if len(self.items) == 1:
            self._statusLabel = ttk.Label(self, wraplength=500)
            self.addEntry(_('Status'), self._statusLabel)
            self._updateStatusDisplay()
            item = self.items[0]
            self._observe(self._onStatusMayHaveChanged, item.statusChangedEventType(), item)
        self.addDateEntries()
        self.addPlannedDurationEntries()
        self.addReminderEntry()
        self.addRecurrenceEntry()

    def _updateStatusDisplay(self):
        """Affiche le statut calculé par le domaine et son explication."""
        if hasattr(self, '_statusLabel'):
            item = self.items[0]
            status, source = item.computedStatus(explain=True)
            self._statusLabel.configure(text=f'{item.statusText()} — {source or ""}')

    def _onStatusMayHaveChanged(self, newValue, sender):
        """Actualise uniquement le statut de la tâche éditée."""
        if sender in self.items and not self._closed:
            self._updateStatusDisplay()

    def addDateEntries(self):
        """Installe les quatre dates et les choix relatifs à la date de début."""
        for key, label in [('plannedStartDateTime', _('Planned start date')), ('dueDateTime', _('Due date')), ('actualStartDateTime', _('Actual start date')), ('completionDateTime', _('Completion date'))]:
            self.addDateEntry(label, key)
        self._onPlannedStartChanged(self._plannedStartDateTimeEntry.GetValue())
        self._onChoicesConfigChanged(self.settings.get('feature', 'sdtcspans'))
        self._observe(self._onChoicesConfigChanged, 'settings.feature.sdtcspans')

    def _onChoicesConfigChanged(self, value=''):
        """Recharge les durées relatives configurées."""
        if not self._closed:
            self._dueDateTimeEntry.LoadChoices(value)

    def _onPlannedStartChanged(self, value):
        """Change la référence des dates relatives sans créer de commande."""
        if hasattr(self, '_dueDateTimeEntry'):
            self._dueDateTimeEntry.SetRelativeChoicesStart(None if value == date.DateTime() else value)

    def addDateEntry(self, label, key):
        """Édite une date métier et respecte la préférence de dates liées."""
        item = self.items[0]
        current = self._value(key, date.DateTime())
        cap = key[0].upper() + key[1:]
        suggested = getattr(item, 'suggested'+cap, None)
        control = entry.DateTimeEntry(self, self.settings, current,
            suggestedDateTime=suggested() if callable(suggested) else None,
            showRelative=key == 'dueDateTime', adjustEndOfDay=key == 'dueDateTime')
        cmd = getattr(command, 'Edit'+cap+'Command') if key != 'reminder' else command.EditReminderDateTimeCommand
        options = {}
        if key in ('plannedStartDateTime', 'dueDateTime'):
            tied = self.settings.get('view', 'datestied')
            options['keep_delta'] = (tied == 'startdue' and key == 'plannedStartDateTime') or (tied == 'duestart' and key == 'dueDateTime')
        if key == 'plannedStartDateTime':
            options['callback'] = self._onPlannedStartChanged
        sync = self._sync(key, control, current, cmd, **options)
        setattr(self, '_'+key+'Entry', control)
        self.addEntry(label, control)
        self._add_mixed_apply(key, sync, label)

    def addReminderEntry(self):
        """Ajoute le rappel et conserve le nom de colonne historique."""
        self.addDateEntry(_('Reminder'), 'reminder')
        self._reminderDateTimeEntry = self._reminderEntry
        self._reminderDateTimeSync = self._reminderSync

    def addPlannedDurationEntries(self):
        """Expose les commandes de durée et de mode du domaine actuel."""
        current = self._value('plannedDurationMode', 'implicit')
        control = entry.ChoiceEntry(self, [('implicit', _('Implicit')), ('adjdue', _('Adjust due date')), ('adjstart', _('Adjust start date'))], current)
        sync = self._sync('plannedDurationMode', control, current, command.EditPlannedDurationModeCommand)
        self._plannedDurationModeEntry = control
        self.addEntry(_('Planned duration mode'), control)
        self._add_mixed_apply('plannedDurationMode', sync, _('Planned duration mode'))
        current = self._value('plannedDuration', date.TimeDelta())
        control = entry.TimeDeltaEntry(self, current)
        sync = self._sync('plannedDuration', control, current, command.EditPlannedDurationCommand)
        self._plannedDurationEntry = control
        self.addEntry(_('Planned duration'), control)
        self._add_mixed_apply('plannedDuration', sync, _('Planned duration'))

    def addRecurrenceEntry(self):
        """Édite la récurrence avec le contrôle spécialisé."""
        current = self._value('recurrence', date.Recurrence())
        self._recurrenceEntry = entry.RecurrenceEntry(self, current, self.settings)
        sync = self._sync('recurrence', self._recurrenceEntry, current, command.EditRecurrenceCommand)
        self.addEntry(_('Recurrence'), self._recurrenceEntry)
        self._add_mixed_apply('recurrence', sync, _('Recurrence'))

    def entries(self):
        """Conserve les noms des colonnes de date utilisés par les viewers."""
        return dict(super().entries(), reminderDateTime=self._reminderEntry)


class ProgressPage(Page):
    """Édition du pourcentage et du comportement d’achèvement des tâches."""
    pageName, pageTitle, pageIcon = ('progress', _('Progress'), 'progress_icon')

    def __init__(self, items, parent, settings, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        super().__init__(items, parent, settings, *args, **kwargs)
        self.addEntries()

    @staticmethod
    def averagePercentageComplete(items):
        """Calcule le pourcentage moyen des objets édités."""
        return round(sum((i.percentageComplete() for i in items)) / len(items))

    def addEntries(self):
        """Construit les champs de la page."""
        self.addProgressEntry()
        self.addBehaviorEntry()

    def addProgressEntry(self):
        """Crée le champ de pourcentage."""
        current = self.averagePercentageComplete(self.items)
        self._percentageCompleteEntry = entry.PercentageEntry(self, current)
        sync = self._sync('percentageComplete', self._percentageCompleteEntry, current, command.EditPercentageCompleteCommand)
        self.addEntry(_('Progress (%)'), self._percentageCompleteEntry)
        self._add_mixed_apply('percentageComplete', sync, _('Progress (%)'))

    def addBehaviorEntry(self):
        """Configure le comportement de fin automatique."""
        key = 'shouldMarkCompletedWhenAllChildrenCompleted'
        current = self._value(key, None)
        self._shouldMarkCompletedEntry = entry.ChoiceEntry(self, [(None, _('Use application-wide setting')), (False, _('No')), (True, _('Yes'))], current)
        sync = self._sync(key, self._shouldMarkCompletedEntry, current, command.EditShouldMarkCompletedCommand)
        self.addEntry(_('Mark task completed when all children are completed?'), self._shouldMarkCompletedEntry)
        self._add_mixed_apply(key, sync, _('Completion behavior'))


class BudgetPage(Page):
    """Budget temporel et tarifs, avec totaux en lecture seule."""
    pageName, pageTitle, pageIcon = ('budget', _('Budget'), 'money_icon')

    def __init__(self, items, parent, settings, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        super().__init__(items, parent, settings, *args, **kwargs)
        self.addEntries()
        self._refresh_id = self.after(1000, self._refresh_totals)

    def addEntries(self):
        """Construit les champs de la page."""
        for key, label, cls, cmd, default in [('budget', _('Budget'), entry.TimeDeltaEntry, command.EditBudgetCommand, date.TimeDelta()), ('hourlyFee', _('Hourly fee'), entry.AmountEntry, command.EditHourlyFeeCommand, 0.0), ('fixedFee', _('Fixed fee'), entry.AmountEntry, command.EditFixedFeeCommand, 0.0)]:
            current = self._value(key, default)
            control = cls(self, current)
            sync = self._sync(key, control, current, cmd)
            self.addEntry(label, control)
            self._add_mixed_apply(key, sync, label)
        for key, label, cls, zero in [('timeSpent', _('Time spent'), entry.TimeDeltaEntry, date.TimeDelta()), ('budgetLeft', _('Budget left'), entry.TimeDeltaEntry, date.TimeDelta()), ('revenue', _('Revenue'), entry.AmountEntry, 0.0)]:
            control = cls(self, sum((getattr(i, key)() for i in self.items), zero), readonly=True)
            self.entries_dict[key] = control
            self.addEntry(label, control)

    def _refresh_totals(self):
        """Actualise les totaux de budget et de temps."""
        if self._closed:
            return
        for key, zero in [('timeSpent', date.TimeDelta()), ('budgetLeft', date.TimeDelta()), ('revenue', 0.0)]:
            self.entries_dict[key].SetValue(sum((getattr(i, key)() for i in self.items), zero))
        self._refresh_id = self.after(1000, self._refresh_totals)

    def close(self):
        """Annule le rafraîchissement périodique avant la fermeture."""
        token = getattr(self, '_refresh_id', None)
        if token is not None:
            self.after_cancel(token)
            self._refresh_id = None
        super().close()


class PageWithViewer(Page):
    """
    Classe de base pour les pages d'édition qui contiennent un Viewer (Treeview)
    pour afficher et gérer une collection d'éléments (Catégories, Efforts, Notes, etc.).
    """
    columns = 1

    def __init__(self, items, parent, taskFile, settings, settingsSection, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        self.__taskFile = taskFile
        self.__settings = settings
        self.__settingsSection = settingsSection
        self.viewer = None
        super().__init__(items, parent, settings, *args, **kwargs)
        self.addEntries()

    def addEntries(self):
        """Crée le viewer au premier affichage ; un échec reste réessayable."""
        if self.viewer is None and not self._closed:
            before = set(self.winfo_children())
            try:
                self.viewer = self.createViewer(self.__taskFile, self.__settings, self.__settingsSection)
                self.addEntry(None, self.viewer, growable=True)
            except Exception:
                self.viewer = None
                for child in set(self.winfo_children()) - before:
                    try:
                        child.destroy()
                    except Exception:
                        log.exception('Nettoyage du viewer incomplet')
                raise

    def entries(self):
        """Retourne le Viewer comme première entrée pour le focus."""
        return {'firstEntry': self.viewer}

    def createViewer(self, taskFile, settings, settingsSection):
        """
        Méthode abstraite. Doit être implémentée par les classes enfants
        pour créer le Viewer spécifique (ex: LocalCategoryViewer).
        """
        raise NotImplementedError('La classe enfant doit implémenter createViewer()')

    def close(self):
        """Détache le viewer et libère la page même si un nettoyage échoue."""
        if self._closed:
            return
        try:
            self.deleteViewer()
        finally:
            super().close()

    def deleteViewer(self):
        """Détache puis détruit le viewer une seule fois."""
        viewer, self.viewer = self.viewer, None
        if viewer is not None:
            try:
                viewer.detach()
            finally:
                viewer.destroy()


class CategoriesPage(PageWithViewer):
    """
    Page d'édition des catégories d'un objet.

    Permet d'assigner des catégories à un objet comme une tâche ou une note.
    Elle hérite de PageWithViewer qui gère l'affichage d'un visualiseur de contenu.
    """
    pageName = 'categories'
    pageTitle = _('Categories')
    pageIcon = 'folder_blue_arrow_icon'

    def __init__(self, *args, **kwargs):
        """Initialise la page d'édition des catégories."""
        self.__realized = False
        super().__init__(*args, **kwargs)

    def addEntries(self):
        """
        Neutralise l'appel automatique de addEntries par PageWithViewer ou la classe de base Page.
        Le contenu est ajouté uniquement dans selected().
        """
        pass

    def selected(self):
        """Réalise la page seulement après une création réussie."""
        if not self.__realized:
            PageWithViewer.addEntries(self)
            self.__realized = self.viewer is not None
            if self.__realized:
                actions = ttk.Frame(self)
                ttk.Button(actions, text=_('Check all'), command=self.viewer.checkAllCategories).pack(side='left', padx=4)
                ttk.Button(actions, text=_('Uncheck all'), command=self.viewer.uncheckAllCategories).pack(side='left', padx=4)
                self.addEntry(None, actions)

    def createViewer(self, taskFile, settings, settingsSection):
        """Affiche les catégories locales, y compris pour plusieurs objets."""
        for item in self.items:
            for topic in (item.categoryAddedEventType(), item.categoryRemovedEventType()):
                if topic.startswith('pubsub'):
                    self._observe(self._onCategoryPub, topic, item)
                else:
                    self._observe(self.onCategoryChanged, topic, item)
        return _local_viewer_class('LocalCategoryViewer')(self.items, self, taskFile, settings,
            settingsSection=settingsSection, use_separate_settings_section=False)

    def onCategoryChanged(self, event):
        """Rafraîchit les cases locales après changement du domaine."""
        if self.viewer is not None and not self._closed:
            self.viewer.widget.refreshAllCheckStates()

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page, y compris le visualiseur de catégories (si affiché)."""
        if self.__realized and hasattr(self, 'viewer'):
            return dict(firstEntry=self.viewer, categories=self.viewer)
        return dict()

    def _onCategoryPub(self, newValue, sender):
        """Adapte la notification PubSub à la mise à jour des cases."""
        if sender in self.items:
            self.onCategoryChanged(None)


class EffortPage(PageWithViewer):
    """
    Page d'édition de l'effort d'une tâche.

    Permet de gérer l'effort alloué à une tâche, souvent utilisé pour le suivi du temps.

    Méthodes :
        addEntries (self) : Ajoute les champs d'entrée pour l'édition de l'effort.
                            Lancé dans PageWithViewer.
    """
    pageName = 'effort'
    pageTitle = _('Effort')
    pageIcon = 'clock_icon'

    def __init__(self, items, parent, taskFile, settings, settingsSection, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        super().__init__(items, parent, taskFile, settings, settingsSection, *args, **kwargs)

    def createViewer(self, taskFile, settings, settingsSection):
        """Instancie le viewer correspondant au contenu de la page."""
        from taskcoachlib.guitk.viewer.efforttk import Effortviewer
        return Effortviewer(self, taskFile, settings, settingsSection=settingsSection, use_separate_settings_section=False, tasksToShowEffortFor=task.TaskList(self.items))

    def entries(self):
        """Retourne les contrôles accessibles pour la navigation."""
        if hasattr(self, 'viewer'):
            return dict(firstEntry=self.viewer, timeSpent=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        """Prépare la page sélectionnée."""
        PageWithViewer.addEntries(self)


class _LocalCategoryViewerMixin:
    """
    Viewer pour l'édition locale des catégories d'une tâche.
    Affiche toutes les catégories et permet de cocher celles qui sont associées
    aux tâches en cours d'édition (self.__items).
    """

    def __init__(self, items, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        self.__items = list(items)
        super().__init__(*args, **kwargs)


    def getIsItemChecked(self, category):
        """Retourne l’état métier de la case."""
        count = sum((category in i.categories() for i in self.__items))
        return False if count == 0 else True if count == len(self.__items) else None



    def _do_toggle_command(self, category):
        """Exécute la commande de bascule de catégorie."""
        command.ToggleCategoryCommand(None, self.__items, category=category).do()

    def createCategoryPopupMenu(self, localOnly=True):
        """Appelle la version de la classe de base en forçant localOnly à True."""
        return super().createCategoryPopupMenu(True)

    def onCheck(self, event, final=True):
        """Traite le dernier événement de la transaction de cochage."""
        if final:
            category = event.domain_object
            desired = event.IsChecked()
            targets = [item for item in self.__items if (category in item.categories()) != desired]
            if targets:
                command.ToggleCategoryCommand(None, targets, category=category).do()
            self.widget.refreshAllCheckStates()

    def checkAllCategories(self):
        """Assigne les catégories manquantes via des commandes annulables."""
        for cat in list(self.presentation()):
            missing = [item for item in self.__items if cat not in item.categories()]
            if missing:
                command.ToggleCategoryCommand(None, missing, category=cat).do()
        self.widget.refreshAllCheckStates()

    def uncheckAllCategories(self):
        """Retire uniquement les catégories actuellement affectées."""
        for cat in list(self.presentation()):
            assigned = [item for item in self.__items if cat in item.categories()]
            if assigned:
                command.ToggleCategoryCommand(None, assigned, category=cat).do()
        self.widget.refreshAllCheckStates()


class _LocalAttachmentViewerMixin:
    """
    Viewer pour l'édition locale des pièces jointes d'une tâche.
    """

    def __init__(self, parent, taskFile, settings, *args, owner, **kwargs):
        """Conserve une collection locale et respecte Attachmentviewer(parent, collection, taskFile, settings)."""
        self.attachmentOwner = owner
        self._localAttachments = attachment.AttachmentList(owner.attachments())
        super().__init__(parent, self._localAttachments, taskFile, settings, *args, **kwargs)

    def newItemCommand(self, *args, **kwargs):
        """Crée une commande pour ajouter une nouvelle pièce jointe à l'objet propriétaire."""
        return command.AddAttachmentCommand(None, [self.attachmentOwner], *args, **kwargs)

    def deleteItemCommand(self):
        """Crée une commande pour supprimer les pièces jointes sélectionnées."""
        return command.RemoveAttachmentCommand(None, [self.attachmentOwner], attachments=self.curselection())

    def cutItemCommand(self):
        """Crée une commande pour couper les pièces jointes sélectionnées."""
        return command.CutAttachmentCommand(None, [self.attachmentOwner], attachments=self.curselection())

    def pasteItemCommand(self):
        """Colle les copies sur le propriétaire, pas sur la collection locale."""
        if not self.canPasteAttachments():
            return None
        copies = [item.copy() for item in command.Clipboard().peek()]
        return self.newItemCommand(attachments=copies)


class AttachmentsPage(PageWithViewer):
    """
    Page d'édition des pièces jointes d'un objet.
    """
    pageName = 'attachments'
    pageTitle = _('Attachments')
    pageIcon = 'paperclip_icon'

    def __init__(self, items, parent, taskFile, settings, settingsSection, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        super().__init__(items, parent, taskFile, settings, settingsSection, *args, **kwargs)

    def createViewer(self, taskFile, settings, settingsSection):
        """Crée un visualiseur d'attachements local pour l'objet."""
        assert len(self.items) == 1
        item = self.items[0]
        topic = item.attachmentsChangedEventType()
        self._observe(self._onOwnerPub if topic.startswith('pubsub') else self.onAttachmentsChanged, topic, item)
        return _local_viewer_class('LocalAttachmentViewer')(self, taskFile=taskFile, settings=settings, settingsSection=settingsSection, use_separate_settings_section=False, owner=item)

    def onAttachmentsChanged(self, event=None):
        """Met à jour la collection locale sans modifier la présentation triée ni le propriétaire."""
        if self.viewer is not None and not self._closed:
            collection = self.viewer._localAttachments
            desired = list(self.items[0].attachments())
            for item in list(collection):
                if item not in desired:
                    collection.remove(item)
            for item in desired:
                if item not in collection:
                    collection.append(item)
            self.viewer.refresh()

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page,
        y compris le visualiseur d'attachements."""
        if hasattr(self, 'viewer'):
            return dict(firstEntry=self.viewer, attachments=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        """Prépare la page sélectionnée."""
        PageWithViewer.addEntries(self)

    def _onOwnerPub(self, newValue, sender):
        """Adapte l’événement du propriétaire au rafraîchissement local."""
        if sender in self.items:
            self.onAttachmentsChanged()


class _LocalNoteViewerMixin:
    """
    Viewer pour l'édition locale des notes d'une tâche ou d'un objet.
    Gère la hiérarchie des notes.
    """

    def __init__(self, *args, **kwargs):
        """Conserve le conteneur local de notes et son propriétaire."""
        self.__note_owner = kwargs.pop('owner')
        self._localNotes = note.NoteContainer(self.__note_owner.notes())
        super().__init__(*args, notesToShow=self._localNotes, **kwargs)

    def newItemCommand(self, *args, **kwargs):
        """Crée une commande pour ajouter une nouvelle note (au niveau racine) à l'objet propriétaire."""
        return command.AddNoteCommand(None, [self.__note_owner])

    def newSubItemCommand(self):
        """Crée une commande pour ajouter une note enfant à la note sélectionnée."""
        selected_notes = self.curselection()
        if selected_notes:
            return command.AddSubNoteCommand(None, selected_notes, owner=self.__note_owner)
        return None

    def deleteItemCommand(self):
        """Crée une commande pour supprimer les notes sélectionnées."""
        return command.RemoveNoteCommand(None, [self.__note_owner], notes=self.curselection())

    def pasteItemCommand(self):
        """Colle des copies de notes en tant que notes racines du propriétaire."""
        from taskcoachlib.command.clipboard import Clipboard
        items = Clipboard().peek()
        if not items or not all(isinstance(item, note.Note) for item in items):
            return None
        copies = [item.copy() for item in items]
        for item in copies:
            item.setParent(None)
        return command.AddNoteCommand(None, [self.__note_owner] * len(copies), notes=copies)

    def pasteAsSubItemCommand(self):
        """Colle des copies sous la note sélectionnée."""
        from taskcoachlib.command.clipboard import Clipboard
        selected = self.curselection()
        if not selected:
            return None
        items = Clipboard().peek()
        if not items or not all(isinstance(item, note.Note) for item in items):
            return None
        copies = [item.copy() for item in items]
        for item in copies:
            item.setParent(None)
        return command.AddSubNoteCommand(None, [selected[0]] * len(copies), owner=self.__note_owner, notes=copies)


class NotesPage(PageWithViewer):
    """
    Page d'édition des notes d'un objet.
    Permet d'ajouter ou modifier des notes attachées à un objet.
    """
    pageName = 'notes'
    pageTitle = _('Notes')
    pageIcon = 'note_icon'

    def __init__(self, items, parent, taskFile, settings, settingsSection, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        super().__init__(items, parent, taskFile, settings, settingsSection, *args, **kwargs)

    def createViewer(self, taskFile, settings, settingsSection):
        """Crée un visualiseur de notes local pour l'objet."""
        assert len(self.items) == 1
        item = self.items[0]
        topic = item.notesChangedEventType()
        self._observe(self._onOwnerPub if topic.startswith('pubsub') else self.onNotesChanged, topic, item)
        return _local_viewer_class('LocalNoteViewer')(self, taskFile, settings, settingsSection=settingsSection, use_separate_settings_section=False, owner=item)

    def onNotesChanged(self, event=None):
        """Met à jour la collection locale sans modifier la présentation triée ni le propriétaire."""
        if self.viewer is not None and not self._closed:
            collection = self.viewer._localNotes
            desired = list(self.items[0].notes())
            for item in list(collection):
                if item not in desired:
                    collection.remove(item)
            for item in desired:
                if item not in collection:
                    collection.append(item)
            self.viewer.refresh()

    def entries(self):
        """Renvoie un dictionnaire contenant les éléments d'entrée de la page, y compris le visualiseur de notes."""
        if hasattr(self, 'viewer'):
            return dict(firstEntry=self.viewer, notes=self.viewer)
        return dict()

    def addEntries(self):
        """La création du viewer est différée jusqu’à la sélection de l’onglet."""

    def selected(self):
        """Prépare la page sélectionnée."""
        PageWithViewer.addEntries(self)

    def _onOwnerPub(self, newValue, sender):
        """Adapte l’événement du propriétaire au rafraîchissement local."""
        if sender in self.items:
            self.onNotesChanged()


class _LocalPrerequisiteViewerMixin:
    """
    Viewer pour l'édition locale des prérequis d'une tâche.
    """

    def __init__(self, items, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        self.__items = items
        super().__init__(*args, **kwargs)

    def getIsItemChecked(self, item):
        """Détermine si une tâche donnée est sélectionnée comme prérequis."""
        return item in self.__items[0].prerequisites()

    def getIsItemCheckable(self, item):
        """Détermine si une tâche donnée peut être sélectionnée comme prérequis.

        Interdit l’autoréférence et les cycles de dépendances.
        """
        if item in self.__items:
            return False
        seen = set()
        stack = [item]
        while stack:
            candidate = stack.pop()
            if candidate in self.__items:
                return False
            if id(candidate) in seen:
                continue
            seen.add(id(candidate))
            stack.extend(candidate.prerequisites())
        return True

    def onCheck(self, event, final=True):
        """Applique une modification à partir du contrat TreeCheckEvent."""
        if not final:
            return
        item = event.domain_object
        # is_checked = event.IsChecked()
        # checked, unchecked = ([item], []) if is_checked else ([], [item])
        checked = event.IsChecked()
        if self.getIsItemCheckable(item) and checked != self.getIsItemChecked(item):
            command.TogglePrerequisiteCommand(
                None,
                self.__items,  # Les tâches en cours d'édition
                checkedPrerequisites=[item] if checked else [],
                uncheckedPrerequisites=[] if checked else [item]).do()
        self.widget.refreshAllCheckStates()


class PrerequisitesPage(PageWithViewer):
    """
    Page d'édition des prérequis d'une tâche.
    """
    pageName = 'prerequisites'
    pageTitle = _('Prerequisites')
    pageIcon = 'trafficlight_icon'

    def __init__(self, *args, **kwargs):
        """Initialise les ressources et les contrôles de cette classe."""
        self.__realized = False
        super().__init__(*args, **kwargs)

    def addEntries(self):
        """
        Attend la sélection de l'onglet avant de créer sa vue.

        Appel explicite de la méthode de base PageWithViewer.addEntries.
        """
        pass

    def selected(self):
        """Réalise la page seulement après une création réussie."""
        if not self.__realized:
            PageWithViewer.addEntries(self)
            self.__realized = self.viewer is not None

    def createViewer(self, taskFile, settings, settingsSection):
        """Instancie le viewer correspondant au contenu de la page."""
        assert len(self.items) == 1
        item = self.items[0]
        self._observe(self.onPrerequisitesChanged, item.prerequisitesChangedEventType(), item)
        return _local_viewer_class('LocalPrerequisiteViewer')(
            self.items,
            self,
            taskFile,
            settings,
            settingsSection=settingsSection,
            use_separate_settings_section=False
        )

    def onPrerequisitesChanged(self, newValue, sender):
        """Actualise les prérequis affichés après une notification."""
        if sender in self.items and self.viewer is not None:
            self.viewer.refresh()

    def close(self):
        if self.viewer is not None:
            pub.unsubscribe(
                self.onPrerequisitesChanged,
                self.items[0].prerequisitesChangedEventType(),
            )
        super().close()

    def entries(self):
        """Retourne les contrôles accessibles pour la navigation."""
        if self.__realized and hasattr(self, 'viewer'):
            return dict(firstEntry=self.viewer, prerequisites=self.viewer, dependencies=self.viewer)
        return dict()


class PathPage(Page):
    """Présente le chemin hiérarchique, les catégories et les dépendances."""
    pageName, pageTitle, pageIcon, columns = 'path', _('Path'), 'folder_icon', 1

    def __init__(self, items, parent, taskFile, settings=None, *args, **kwargs):
        """Conserve le fichier de tâches pour rechercher les propriétaires."""
        self._taskFile = taskFile
        super().__init__(items, parent, settings, *args, **kwargs)
        self._pathTree = None

    def selected(self):
        """Construit et rafraîchit la page au moment de sa sélection."""
        if self._pathTree is None:
            frame = ttk.Frame(self)
            frame.columnconfigure(0, weight=1)
            frame.rowconfigure(0, weight=1)
            self._pathTree = ttk.Treeview(frame, show='tree', selectmode='browse')
            scroll = ttk.Scrollbar(frame, orient='vertical', command=self._pathTree.yview)
            self._pathTree.configure(yscrollcommand=scroll.set)
            self._pathTree.grid(row=0, column=0, sticky='nsew')
            ttk.Button(frame, text=_('Refresh'), command=self._rebuildPathDisplay).grid(row=1, column=0, sticky='w')
            scroll.grid(row=0, column=1, sticky='ns')
            self.addEntry(None, frame, growable=True)
            self.entries_dict.update(firstEntry=self._pathTree, path=self._pathTree)
        self._rebuildPathDisplay()

    def _findOwner(self, item):
        """Recherche le propriétaire d'une note ou d'une pièce jointe dans le fichier."""
        seen = set()
        stack = []
        for name in ('tasks', 'categories', 'notes'):
            collection = getattr(self._taskFile, name, None)
            if callable(collection):
                stack.extend(collection())
        while stack:
            obj = stack.pop()
            if id(obj) in seen:
                continue
            seen.add(id(obj))
            for name in ('notes', 'attachments', 'children'):
                getter = getattr(obj, name, None)
                if not callable(getter):
                    continue
                children = list(getter())
                if name != 'children' and any(child is item for child in children):
                    return obj
                stack.extend(children)
        return None

    def _buildPathObjects(self, item, seen=None):
        """Retourne les objets du chemin du plus haut propriétaire à l'objet."""
        seen = set() if seen is None else seen
        if id(item) in seen:
            return []
        seen.add(id(item))
        ancestors = list(getattr(item, 'ancestors', lambda: [])())
        top = ancestors[0] if ancestors else item
        owner = self._findOwner(top)
        return (self._buildPathObjects(owner, seen) if owner is not None else []) + ancestors + [item]

    def _rebuildPathDisplay(self):
        """Rend les relations actuelles, sans toucher au modèle métier."""
        tree = self._pathTree
        tree.delete(*tree.get_children())
        item = self.items[0]
        root = tree.insert('', 'end', text=_('Path'), open=True)
        for obj in self._buildPathObjects(item):
            root = tree.insert(root, 'end', text=obj.subject(), open=True)
        for getter, label in [('categories', _('Categories')), ('prerequisites', _('Prerequisites')), ('dependencies', _('Dependants'))]:
            fn = getattr(item, getter, None)
            if callable(fn):
                node = tree.insert('', 'end', text=label, open=True)
                values = list(fn())
                for obj in sorted(values, key=lambda x: x.subject().casefold()):
                    text = ' > '.join(x.subject() for x in self._buildPathObjects(obj))
                    tree.insert(node, 'end', text=text)
                if not values:
                    tree.insert(node, 'end', text=_('None'))


# class ScrolledPage(ttk.Frame):
class ScrolledPage(ScrolledBookPage):
    """Héberge une page de formulaire dans un onglet à défilement vertical.

    La page garde ses contrôles enfants et ses synchronisations ; le canvas
    ne gère que le viewport. Les onglets contenant un viewer restent directs.
    """

    # def __init__(self, parent):
    def __init__(self, parent, columns, growableColumn=None, *args, **kwargs):
        """Installe le canvas et sa barre de défilement."""
        super().__init__(parent, columns, growableColumn=growableColumn, *args, **kwargs)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.scrollbar.grid(row=0, column=1, sticky='ns')
        self.page = None
        self._window = None
        self.canvas.bind('<Configure>', self._resize, add='+')

    def attach(self, page):
        """Place le formulaire dans le canvas et rend les champs focusables visibles."""
        self.page = page
        self._window = self.canvas.create_window(0, 0, anchor='nw', window=page)
        page.bind('<Configure>', self._resize, add='+')
        stack = list(page.winfo_children())
        while stack:
            child = stack.pop()
            child.bind('<FocusIn>', self._reveal, add='+')
            stack.extend(child.winfo_children())
        self._resize()

    def _resize(self, event=None):
        """Élargit le formulaire au viewport et conserve sa hauteur naturelle."""
        if self._window is None or self.page is None:
            return
        width = max(1, self.canvas.winfo_width())
        height = max(self.canvas.winfo_height(), self.page.winfo_reqheight())
        if (int(float(self.canvas.itemcget(self._window, 'width'))) != width
                or int(float(self.canvas.itemcget(self._window, 'height'))) != height):
            self.canvas.itemconfigure(self._window, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height))

    def _reveal(self, event):
        """Défile vers le contrôle recevant le focus, y compris au clavier."""
        widget = event.widget
        y = widget.winfo_rooty() - self.page.winfo_rooty()
        height = max(1, self.page.winfo_height())
        top = self.canvas.canvasy(0)
        viewport = self.canvas.winfo_height()
        if y < top:
            self.canvas.yview_moveto(max(0, y / height))
        elif y + widget.winfo_height() > top + viewport:
            self.canvas.yview_moveto(max(0, (y + widget.winfo_height() - viewport) / height))


class EditBook(ttk.Notebook):
    """
    Fenêtre principale de l'éditeur dans Task Coach, implémentée avec ttk.Notebook.

    Contient les différentes pages d'édition (sujet, apparence, dates, etc.)
    pour modifier les objets de Task Coach.

    Conteneur principal de l'éditeur dans Task Coach (version Tkinter).
    Équivalent à EditBook de editor.py mais utilisant ttk.Notebook.
    """
    allPageNames = ['subclass responsibility']
    domainObject = 'subclass responsibility'

    def __init__(self, parent, items, taskFile, settings, items_are_new):
        """Initialise l'éditeur avec les objets à éditer."""
        super().__init__(parent)
        self.items = list(items)
        self._closed = False
        self.settings = settings
        self.taskFile = taskFile
        self.items_are_new = items_are_new
        self.pages = {}
        self._tab_widgets = {}
        self._page_parent = self
        self.addPages(taskFile, items_are_new)
        self.__load_perspective(items_are_new)
        self.bind('<<NotebookTabChanged>>', self.on_page_changed, add='+')
        self.enable_traversal()

    def NavigateBook(self, forward):
        """Naviguer entre les différentes pages de l'éditeur."""
        if not self.select():
            return
        curSel = self.index(self.select())
        curSel = curSel + 1 if forward else curSel - 1
        if 0 <= curSel < len(self.tabs()):
            self.select(curSel)

    def addPages(self, taskFile=None, items_are_new=False):
        """Construit les pages autorisées dans l’ordre mémorisé."""
        allowed = self.__pages_to_create()
        saved = self.settings.getlist(self.settings_section(), 'pages')
        order = list(dict.fromkeys([n for n in saved if n in allowed] + allowed))
        for name in order:
            if name in self.pages:
                continue
            # wrapper = ScrolledPage(self) if name in ('subject', 'dates', 'progress', 'budget', 'appearance') else None
            wrapper = ScrolledPage(self, 3, growableColumn=1) if name in ('subject', 'dates', 'progress', 'budget', 'appearance') else None
            self._page_parent = wrapper.canvas if wrapper is not None else self
            try:
                page = self.createPage(name)
                if wrapper is not None:
                    wrapper.attach(page)
                self.pages[name] = page
                tab = wrapper if wrapper is not None else page
                self._tab_widgets[name] = tab
                self.add(tab, text=page.pageTitle)
            finally:
                self._page_parent = self

    def getPage(self, page_name):
        """Retourne la page demandée, si elle existe."""
        return self.pages.get(page_name)

    def getPageIndex(self, page_name):
        """Retourne l’indice de la page demandée."""
        tab = self._tab_widgets.get(page_name)
        return self.index(tab) if tab is not None else None

    def _tab_for(self, tab_id):
        """Traduit une vraie page vers son onglet, si elle est enveloppée."""
        if isinstance(tab_id, Page) and tab_id.pageName in self._tab_widgets:
            return self._tab_widgets[tab_id.pageName]
        return tab_id

    def select(self, tab_id=None):
        """Accepte une page métier ou un identifiant ttk.Notebook."""
        return super().select(self._tab_for(tab_id))

    def index(self, tab_id):
        """Retourne l'indice de la page ou de l'onglet Tk."""
        return super().index(self._tab_for(tab_id))

    def _selected_page(self):
        """Retourne la page métier correspondant à l'onglet actif."""
        selected = self.select()
        return next((self.pages[name] for name, tab in self._tab_widgets.items()
                     if str(tab) == selected), None)

    def __get_minimum_page_size(self):
        """Calcule la taille minimale de l'éditeur (simplifié)."""
        return (0, 0)

    def __pages_to_create(self):
        """Retourne les noms des pages disponibles."""
        return [name for name in self.allPageNames if self.should_create_page(name)]

    def should_create_page(self, page_name):
        """Détermine si la page est disponible pour cette sélection."""
        return len(self.items) == 1 or self.page_supports_mass_editing(page_name)

    @staticmethod
    def page_supports_mass_editing(page_name):
        """
        Indique si la page prend en charge l'édition de plusieurs éléments.
        """
        return page_name in ('subject', 'dates', 'progress', 'budget', 'appearance', 'categories')

    def createPage(self, page_name):
        """Construit la page adaptée au nom demandé."""
        if page_name == 'subject':
            return self.create_subject_page()
        standard = {'dates': DatesPage, 'progress': ProgressPage, 'budget': BudgetPage, 'appearance': TaskAppearancePage}
        embedded = {'prerequisites': (PrerequisitesPage, 'prerequisite'), 'categories': (CategoriesPage, 'category'), 'effort': (EffortPage, 'effort'), 'notes': (NotesPage, 'note'), 'attachments': (AttachmentsPage, 'attachment')}
        if page_name == 'path':
            return PathPage(self.items, self, self.taskFile, self.settings)
        if page_name == 'dates':
            return DatesPage(self.items, self._page_parent, self.settings, self.items_are_new)
        if page_name in standard:
            return standard[page_name](self.items, self._page_parent, self.settings)
        cls, prefix = embedded[page_name]
        return cls(self.items, self, self.taskFile, self.settings, f'{prefix}viewerin{self.domainObject}editor')

    def create_subject_page(self):
        """
        Crée la page sujet pour modifier le titre de l'objet.
        """
        return SubjectPage(self.items, self._page_parent, self.settings)

    def on_page_changed(self, event=None):
        """Réalise la page sélectionnée."""
        page = self._selected_page()
        if page is not None and not self._closed:
            page.selected()

    def setFocus(self, column_name):
        """Sélectionne la page cible sans réaliser toutes les pages différées."""
        names = {'path':'path','attachments':'attachments','notes':'notes','categories':'categories',
            'prerequisites':'prerequisites','dependencies':'prerequisites','timeSpent':'effort',
            'totalTimeSpent':'effort','totalBudget':'budget','totalBudgetLeft':'budget',
            'totalRevenue':'budget','totalFixedFee':'budget','totalHourlyFee':'budget',
            'iconName':'appearance','plannedDuration':'dates','plannedDurationMode':'dates'}
        aliases = {'totalBudget':'budget','totalBudgetLeft':'budgetLeft','totalRevenue':'revenue',
                   'totalFixedFee':'fixedFee','totalHourlyFee':'hourlyFee','totalTimeSpent':'timeSpent'}
        page = self.pages.get(column_name) or self.pages.get(names.get(column_name))
        if page is None and column_name not in ('', 'firstEntry'):
            page = next((p for p in self.pages.values() if column_name in p.entries()), None)
        if page is None:
            page = self._selected_page()
        if page is not None:
            self.select(page)
            page.selected()
            page.setFocusOnEntry(aliases.get(column_name, column_name))

    def isDisplayingItemOrChildOfItem(self, targetItem):
        """Vérifie les objets édités et leurs ancêtres éventuels."""
        return any(targetItem == item or targetItem in getattr(item, 'ancestors', lambda: [])() for item in self.items)

    def perspective(self):
        """Renvoie la configuration de mise en page enregistrée (perspective)."""
        return self.settings.gettext(self.settings_section(), 'perspective')

    def __load_perspective(self, items_are_new=False):
        """Restaure l’onglet actif enregistré."""
        name = 'subject'
        if not items_are_new:
            raw = self.perspective()
            if raw.startswith('active_page='):
                value = raw.split('=', 1)[1]
                if value in self.pages:
                    name = value
                elif value.isdigit() and int(value) < len(self.pages):
                    name = list(self.pages)[int(value)]
        if self.pages:
            page = self.pages.get(name) or next(iter(self.pages.values()))
            self.select(page)

    def __save_perspective(self):
        """Enregistre l’onglet actif et l’ordre des pages."""
        page = self._selected_page()
        if page is not None:
            section = self.settings_section()
            self.settings.settext(section, 'perspective', 'active_page=' + page.pageName)
            names_by_tab = {str(tab): name for name, tab in self._tab_widgets.items()}
            self.settings.setlist(section, 'pages', [names_by_tab[i] for i in self.tabs()])

    def settings_section(self):
        """Renvoie le nom de la section des paramètres pour la configuration actuelle de l'éditeur."""
        section = self.__settings_section_name()
        if not self.settings.has_section(section):
            self.__create_settings_section(section)
        return section

    def __settings_section_name(self):
        """Renvoie le nom de la section de ce bloc-notes."""
        page_names = self.__pages_to_create()
        sorted_page_names = '_'.join(sorted(page_names))
        return f'{self.domainObject}dialog_with_{sorted_page_names}'

    def __create_settings_section(self, section):
        """Crée une nouvelle section de paramètres si elle n'existe pas."""
        self.settings.add_section(section)
        initial_settings = dict(perspective='', pages=str(self.__pages_to_create()), size='(-1, -1)', position='(-1, -1)', maximized='False')
        for option, value in initial_settings.items():
            self.settings.init(section, option, value)

    def close_edit_book(self):
        """Sauvegarde la perspective et ferme toutes les pages, même en cas d’erreur."""
        if self._closed:
            return
        self._closed = True
        try:
            self.__save_perspective()
        finally:
            for page in self.pages.values():
                try:
                    page.close()
                except Exception:
                    log.exception('Fermeture de la page %s impossible', page.pageName)

    def commit(self):
        """Valide chaque page construite ; sélectionne celle qui contient une erreur."""
        for page in self.pages.values():
            if not page.commit():
                self.select(page)
                return False
        return True

    def destroy(self):
        """Nettoie les pages avant de détruire le notebook."""
        try:
            self.close_edit_book()
        finally:
            super().destroy()


class TaskEditBook(EditBook):
    """
    Classe d'édition spécifique pour les tâches.
    """
    allPageNames = ['subject', 'dates', 'prerequisites', 'progress', 'categories', 'budget', 'effort', 'notes', 'attachments', 'appearance', 'path']
    domainObject = 'task'

    def create_subject_page(self):
        """
        Méthode pour créer les pages de l'éditeur.

        Returns :
            Une instance de TaskSubjectPage avec self.items, self, et self.settings.
        """
        return TaskSubjectPage(self.items, self._page_parent, self.settings)


class CategoryEditBook(EditBook):
    """
    Classe d'édition spécifique pour les catégories.
    """
    allPageNames = ['subject', 'notes', 'attachments', 'appearance', 'path']
    domainObject = 'category'

    def create_subject_page(self):
        return CategorySubjectPage(self.items, self._page_parent, self.settings)


class AttachmentEditBook(EditBook):
    """
    Classe d'édition spécifique pour les pièces jointes.
    """
    allPageNames = ['subject', 'notes', 'appearance', 'path']
    domainObject = 'attachment'

    def create_subject_page(self):
        return AttachmentSubjectPage(self.items, self._page_parent, self.settings)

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
    allPageNames = ['subject', 'categories', 'attachments', 'appearance', 'path']
    domainObject = 'note'


class EffortEditBook(Page):
    """
    Éditeur spécialisé pour l'édition des entrées d'effort (utilise Page et Grid).
    Hérite de la classe Page de base et ajoute des fonctionnalités spécifiques pour modifier les détails de l'effort.
    """
    domainObject = 'effort'
    columns = 3

    def __init__(self, parent, efforts, taskFile, settings, items_are_new, *args, **kwargs):
        """Initialise l'éditeur avec les efforts et le fichier de tâches donnés."""
        self._descriptionSync = None
        self._descriptionEntry = None
        self._effortList = taskFile.efforts()
        task_list = taskFile.tasks()
        self._taskList = task.TaskList(task_list)
        self._taskList.extend([effort.task() for effort in efforts if effort.task() not in task_list])
        self._settings = settings
        self._taskFile = taskFile
        super().__init__(efforts, parent, settings, *args, **kwargs)
        self.addEntries()
        self.__onChoicesConfigChanged(settings.get('feature', 'sdtcspans_effort'))
        self._observe(self.__onChoicesConfigChanged, 'settings.feature.sdtcspans_effort')

    def __onChoicesConfigChanged(self, value=''):
        """Charge les choix relatifs propres aux efforts."""
        self._stopDateTimeEntry.LoadChoices(value)

    def getPage(self, pageName):
        """Retourne la page demandée, si elle existe."""
        return None

    def settings_section(self):
        """Renvoie la section des paramètres pour la boîte de dialogue d'effort."""
        section = 'effortdialog'
        if not self.settings.has_section(section):
            self.settings.add_section(section)
            for option, value in {'size':'(-1, -1)', 'position':'(-1, -1)', 'maximized':'False'}.items():
                self.settings.init(section, option, value)
        return section

    def perspective(self):
        """Renvoie la perspective de la boîte de dialogue d'effort."""
        return 'effort dialog perspective'

    def addEntries(self):
        """Ajoute les différentes entrées (tâche, heure de début, heure d'arrêt, description) à l'éditeur."""
        self.__add_task_entry()
        self.__add_start_and_stop_entries()
        self.addDescriptionEntry()
        self.grid_columnconfigure(self.columns - 1, weight=1)
        self.grid_rowconfigure(self._next_row - 1, weight=1)

    def __add_task_entry(self):
        """Ajoute l'entrée de sélection de tâche et le bouton d'édition."""
        panel = ttk.Frame(self)
        current_task = self._value('task', self.items[0].task())
        self._taskEntry = entry.TaskEntry(panel, rootTasks=self._taskList.rootItems(), selectedTask=current_task)
        self._taskSync = self._sync('task', self._taskEntry, current_task, command.EditTaskCommand)
        edit_task_button = ttk.Button(panel, text=_('Edit task'), command=self.onEditTask)
        self._taskEntry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        edit_task_button.pack(side=tk.RIGHT, padx=5)
        panel.grid_columnconfigure(0, weight=1)
        self.addEntry(_('Task'), panel, flags=[None, tk.NSEW, tk.NSEW])
        self._add_mixed_apply('task', self._taskSync, _('Task'))

    def __add_start_and_stop_entries(self):
        """Ajoute les entrées d'heure de début et d'arrêt, y compris les options de temps relatif."""
        date_time_entry_kw_args = dict(showSeconds=True)
        current_start_date_time = self._value('getStart', self.items[0].getStart())
        self._startDateTimeEntry = entry.DateTimeEntry(self, self._settings, current_start_date_time, noneAllowed=False, showRelative=True, **date_time_entry_kw_args)
        self._startDateTimeSync = self._sync('getStart', self._startDateTimeEntry, current_start_date_time, command.EditEffortStartDateTimeCommand, topic=self.items[0].startChangedEventType(), callback=self.__onStartDateTimeChanged)
        self._startDateTimeEntry.bind('<<DateTimeEntryChanged>>', self.onDateTimeChanged, add='+')
        start_from_last_effort_button = self.__create_start_from_last_effort_button()
        self.addEntry(_('Start'), self._startDateTimeEntry, start_from_last_effort_button, flags=[tk.W, tk.NSEW, tk.W])
        self._add_mixed_apply('getStart', self._startDateTimeSync, _('Start'))
        current_stop_date_time = self._value('getStop', self.items[0].getStop())
        self._stopDateTimeEntry = entry.DateTimeEntry(self, self._settings, current_stop_date_time, noneAllowed=True, showRelative=True, units=[(_('Minute(s)'), 60), (_('Hour(s)'), 3600), (_('Day(s)'), 24 * 3600), (_('Week(s)'), 7 * 24 * 3600)], **date_time_entry_kw_args)
        self._stopDateTimeSync = self._sync('getStop', self._stopDateTimeEntry, current_stop_date_time, command.EditEffortStopDateTimeCommand, topic=self.items[0].stopChangedEventType(), callback=self.__onStopDateTimeChanged)
        self._stopDateTimeEntry.bind('<<DateTimeEntryChanged>>', self.onStopDateTimeChanged, add='+')
        stop_now_button = self.__create_stop_now_button()
        self._invalidPeriodMessage = self.__create_invalid_period_message()
        self.addEntry(_('Stop'), self._stopDateTimeEntry, stop_now_button, flags=[tk.W, tk.NSEW, tk.W])
        self._add_mixed_apply('getStop', self._stopDateTimeSync, _('Stop'))
        self.__onStartDateTimeChanged(current_start_date_time)
        self.addEntry('', self._invalidPeriodMessage)

    def __onStartDateTimeChanged(self, value):
        """Actualise la référence temporelle de l'effort."""
        if hasattr(self, '_stopDateTimeEntry'):
            self._stopDateTimeEntry.SetRelativeChoicesStart(value)
        if hasattr(self, '_invalidPeriodMessage'):
            self.onDateTimeChanged()

    def __create_start_from_last_effort_button(self):
        """Crée un bouton pour démarrer l'effort à partir du dernier effort arrêté."""
        button = ttk.Button(self, text=_('Start tracking from last stop time'), command=self.onStartFromLastEffort)
        if self._effortList.maxDateTime() in (None, date.DateTime()):
            button.configure(state=tk.DISABLED)
        return button

    def __create_stop_now_button(self):
        """Crée un bouton pour arrêter l'effort en cours."""
        button = ttk.Button(self, text=_('Stop tracking now'), command=self.onStopNow)
        return button

    def __create_invalid_period_message(self):
        """Crée un message à afficher si l'heure de début est après l'heure d'arrêt."""
        text = ttk.Label(self, text='', foreground='red')
        return text

    def onStartFromLastEffort(self, event=None):
        """Utilise le dernier arrêt connu, s’il est compatible avec la période."""
        value = self._effortList.maxDateTime()
        if value not in (None, date.DateTime()) and value != self._startDateTimeEntry.GetValue():
            self._startDateTimeSync.setValue(value)
            self._startDateTimeSync.onAttributeEdited(event)
        self.onDateTimeChanged(event)

    def onStopNow(self):
        """Fixe l’arrêt à maintenant via la commande d’édition d’un effort."""
        self._stopDateTimeSync.setValue(date.Now())
        self._stopDateTimeSync.onAttributeEdited()
        self.onDateTimeChanged()

    def onStopDateTimeChanged(self, event=None):
        """Gère les modifications apportées à l'heure d'arrêt."""
        self.onDateTimeChanged(event)

    def __onStopDateTimeChanged(self, new_value):
        if hasattr(self, '_invalidPeriodMessage'):
            self.onDateTimeChanged()

    def onDateTimeChanged(self, event=None):
        """Gère les modifications apportées à l'heure de début ou de fin et met à jour le message de période invalide."""
        self.__update_invalid_period_message()

    def __update_invalid_period_message(self):
        """Met à jour le message de période invalide en fonction des heures de début et de fin."""
        message = '' if self.__is_period_valid() else _('Warning: start must be earlier than stop')
        self._invalidPeriodMessage.config(text=message)

    def __is_period_valid(self):
        try:
            start = self._startDateTimeEntry.GetValue()
            stop = self._stopDateTimeEntry.GetValue()
            return stop in (None, date.DateTime()) or start < stop
        except (ValueError, tk.TclError):
            return False

    def onEditTask(self):
        selected = self._taskEntry.GetValue()
        if selected is not None:
            TaskEditor(self.winfo_toplevel(), [selected], self._settings, self._taskFile.tasks(), self._taskFile)

    def addDescriptionEntry(self):
        """Édite la description sans perdre le dernier texte saisi à la fermeture."""
        from taskcoachlib.guitk.dialog.preferencestk import applyDescriptionFont
        current = self._value('description', '')
        self._descriptionEntry = tk.Text(self, height=6, wrap='word', undo=True)
        applyDescriptionFont(self._descriptionEntry, self.settings)
        self._descriptionEntry.insert('1.0', current)
        sync = self._sync('description', self._descriptionEntry, current, command.EditDescriptionCommand, '<FocusOut>')
        self.addEntry(_('Description'), self._descriptionEntry, growable=True)
        self._add_mixed_apply('description', sync, _('Description'))

    def setFocus(self, column_name):
        """Définit le focus sur une entrée spécifique."""
        self.setFocusOnEntry(column_name)

    def isDisplayingItemOrChildOfItem(self, item):
        """Reconnaît chaque effort édité et sa tâche propriétaire."""
        for effort in self.items:
            if item == effort or item == effort.task():
                return True
            if item in getattr(effort.task(), 'ancestors', lambda: [])():
                return True
            may_contain = getattr(item, 'mayContain', None)
            if callable(may_contain) and may_contain(effort):
                return True
        return False

    def entries(self):
        """Renvoie les entrées clés de l'éditeur."""
        return dict(firstEntry=getattr(self, '_startDateTimeEntry', None), task=getattr(self, '_taskEntry', None), period=getattr(self, '_stopDateTimeEntry', None), description=getattr(self, '_descriptionEntry', None), timeSpent=getattr(self, '_stopDateTimeEntry', None), revenue=getattr(self, '_taskEntry', None))

    def close_edit_book(self):
        self.close()

    def commit(self):
        """Refuse une période incohérente avant de quitter l’éditeur."""
        if not self.__is_period_valid():
            self.__update_invalid_period_message()
            self._startDateTimeEntry.focus_set()
            return False
        return super().commit()


class Editor(tk.Toplevel):
    """Fenêtre non modale : les commandes métier sont appliquées immédiatement."""
    plural_title, singular_title, EditBookClass = _('Multiple items'), _('%s'), None

    def __init__(self, parent, items, settings, container, task_file, *args, **kwargs):
        """Préserve la signature utilisée par Viewer.editItemDialog."""
        self._items = list(items)
        if not self._items:
            raise ValueError('Aucun objet à éditer')
        self._settings, self._taskFile, self._container = settings, task_file, container
        self.__items_are_new = kwargs.pop('items_are_new', False)
        column = kwargs.pop('columnName', '')
        kwargs.pop('bitmap', None)
        kwargs.pop('call_after', None)
        super().__init__(parent, *args, **kwargs)
        self.parent = parent
        self._closed = False
        self._subject_topic = None
        self._interior = None
        self._focus_job = self._delete_job = None
        self._removed_items = []
        self.title(self.get_title())
        self.geometry('760x520')
        try:
            self._interior = self.createInterior(self)
            self._interior_frame = self._interior
            self._interior.pack(fill='both', expand=True, padx=8, pady=8)
            self.create_buttons()
            self.protocol('WM_DELETE_WINDOW', self.on_close_editor)
            self.bind('<Escape>', self.on_close_editor, add='+')
            if container is not None:
                patterns.Publisher().registerObserver(self.on_item_removed,
                    eventType=container.removeItemEventType(), eventSource=container)
            if len(self._items) == 1:
                self._subject_topic = self._items[0].subjectChangedEventType()
                if self._subject_topic.startswith('pubsub'):
                    pub.subscribe(self._on_subject_pub, self._subject_topic)
                else:
                    patterns.Publisher().registerObserver(self.on_subject_changed,
                        eventType=self._subject_topic, eventSource=self._items[0])
            self._restore_geometry()
            self._focus_job = self.after_idle(lambda: self._focus_editor(column))
        except Exception:
            self.destroy()
            raise

    def _restore_geometry(self):
        """Restaure la taille et la position enregistrées par ce type d'éditeur."""
        section = self._interior.settings_section()
        if self._settings.has_section(section):
            try:
                width, height = self._settings.gettuple(section, 'size')
                if width > 0 and height > 0:
                    self.geometry(f'{min(width, self.winfo_screenwidth())}x{min(height, self.winfo_screenheight())}')
                x, y = self._settings.gettuple(section, 'position')
                if 0 <= x < self.winfo_screenwidth() and 0 <= y < self.winfo_screenheight():
                    self.geometry(f'+{x}+{y}')
                    return
            except (ValueError, TypeError, KeyError, tk.TclError):
                log.debug('Ancienne géométrie inutilisable', exc_info=True)
        self.center_on_parent()

    def _save_geometry(self):
        """Conserve la taille et la position sans écrire après destruction."""
        if self._interior is None:
            return
        section = self._interior.settings_section()
        if self._settings.has_section(section):
            self._settings.settuple(section, 'size', (self.winfo_width(), self.winfo_height()))
            self._settings.settuple(section, 'position', (self.winfo_x(), self.winfo_y()))

    def _focus_editor(self, column):
        """Applique le focus seulement après l’affichage du dialogue."""
        self._focus_job = None
        if not self._closed:
            self._interior.setFocus(column or ('subject' if self.__items_are_new else 'firstEntry'))

    def createInterior(self, parent):
        """Construit le carnet adapté au type d’objet."""
        return self.EditBookClass(parent, self._items, self._taskFile, self._settings, self.__items_are_new)

    def create_interior(self):
        """Retourne le carnet déjà construit."""
        return self._interior

    def create_buttons(self):
        """Installe le bouton de fermeture ; aucune fausse annulation."""
        frame = ttk.Frame(self)
        frame.pack(fill='x', padx=10, pady=8)
        ttk.Button(frame, text=_('Close'), command=self.on_close_editor).pack(side='right')

    def get_title(self):
        """Formate le titre d’un objet ou d’une sélection multiple."""
        return self.plural_title if len(self._items) > 1 else self.singular_title % self._items[0].subject()

    def SetTitle(self):
        """Actualise le titre depuis le domaine."""
        self.title(self.get_title())

    def center_on_parent(self, parent=None):
        """Centre sur la fenêtre propriétaire sans forcer une modalité."""
        parent = parent or self.master
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width()-self.winfo_width())//2
        y = parent.winfo_rooty() + (parent.winfo_height()-self.winfo_height())//2
        self.geometry(f'+{max(0,x)}+{max(0,y)}')

    def _on_subject_pub(self, newValue, sender):
        """Filtre les modifications de sujet du domaine."""
        if sender in self._items:
            self.on_subject_changed()

    def on_subject_changed(self, event=None):
        """Actualise le titre sans réouvrir la fenêtre."""
        if not self._closed:
            self.SetTitle()

    def on_item_removed(self, event):
        """Reporte le contrôle de suppression après la transaction métier."""
        if self._closed:
            return
        self._removed_items.extend(item for item in event.values()
                                   if self._interior.isDisplayingItemOrChildOfItem(item))
        if self._removed_items and self._delete_job is None:
            self._delete_job = self.after_idle(self._close_if_deleted)

    def _close_if_deleted(self):
        """Ne valide jamais un champ sur un objet supprimé."""
        self._delete_job = None
        removed, self._removed_items = self._removed_items, []
        if self._closed:
            return
        for item in removed + self._items:
            if item.isDeleted():
                self.destroy()
                return
        # La présentation peut perdre un objet simplement parce qu'il est filtré.
        if hasattr(self._taskFile, '__contains__'):
            if any(item not in self._taskFile for item in removed):
                self.destroy()

    def on_activate(self, event=None):
        """Point d’extension conservé pour les appelants historiques."""

    def on_close_editor(self, event=None):
        """Valide les champs restants avant fermeture normale."""
        if not self._closed and self._delete_job is not None:
            self.after_cancel(self._delete_job)
            self._close_if_deleted()
        if not self._closed and self._interior.commit():
            try:
                self._save_geometry()
            finally:
                self.destroy()
        return 'break' if event is not None else None

    def on_ok(self, event=None):
        """Alias historique de fermeture."""
        return self.on_close_editor(event)

    def on_cancel(self, event=None):
        """Ferme sans annuler les commandes déjà exécutées (Ctrl+Z reste disponible)."""
        return self.on_close_editor(event)

    on_close = on_ok
    ok = on_ok
    cancel = on_cancel

    def show(self):
        """Affiche et relève la fenêtre, sans grab_set ni boucle imbriquée."""
        self.deiconify()
        self.lift()

    def Show(self, show=True):
        """Compatibilité des UICommands historiques avec l'éditeur Tk."""
        if show:
            self.show()
        else:
            self.withdraw()

    def destroy(self):
        """Libère les callbacks et observations même en cas d’échec de construction."""
        if self._closed:
            return
        self._closed = True
        for name in ('_focus_job', '_delete_job'):
            token = getattr(self, name, None)
            if token is not None:
                self.after_cancel(token)
                setattr(self, name, None)
        try:
            if self._interior is not None:
                self._interior.close_edit_book()
        finally:
            try:
                patterns.Publisher().removeObserver(self.on_item_removed)
                patterns.Publisher().removeObserver(self.on_subject_changed)
                if self._subject_topic and self._subject_topic.startswith('pubsub'):
                    pub.unsubscribe(self._on_subject_pub, self._subject_topic)
            finally:
                super().destroy()


class TaskEditor(Editor):
    """Éditeur pour les tâches."""
    plural_title = _('Multiple tasks')
    singular_title = _('%s (task)')
    EditBookClass = TaskEditBook


class CategoryEditor(Editor):
    """Éditeur pour les catégories."""
    plural_title = _('Multiple categories')
    singular_title = _('%s (category)')
    EditBookClass = CategoryEditBook


class NoteEditor(Editor):
    """Éditeur pour les notes."""
    plural_title = _('Multiple notes')
    singular_title = _('%s (note)')
    EditBookClass = NoteEditBook


class AttachmentEditor(Editor):
    """Éditeur pour les pièces jointes."""
    plural_title = _('Multiple attachments')
    singular_title = _('%s (attachment)')
    EditBookClass = AttachmentEditBook


class EffortEditor(Editor):
    """Éditeur pour les efforts (utilise EffortEditBook qui n'a pas d'onglets)."""
    plural_title = _('Multiple efforts')
    singular_title = _('%s (effort)')
    EditBookClass = EffortEditBook

_LOCAL_VIEWER_BASES = {
    'LocalCategoryViewer': ('categorytk', 'BaseCategoryViewer', _LocalCategoryViewerMixin),
    'LocalAttachmentViewer': ('attachmenttk', 'Attachmentviewer', _LocalAttachmentViewerMixin),
    'LocalNoteViewer': ('notetk', 'BaseNoteViewer', _LocalNoteViewerMixin),
    'LocalPrerequisiteViewer': ('tasktk', 'CheckableTaskViewer', _LocalPrerequisiteViewerMixin),
}


def _local_viewer_class(name):
    """Charge le véritable viewer à la demande pour éviter les imports circulaires."""
    if name not in globals():
        module, base, mixin = _LOCAL_VIEWER_BASES[name]
        parent = getattr(import_module('taskcoachlib.guitk.viewer.' + module), base)
        globals()[name] = type(name, (mixin, parent), {'__module__': __name__, '__doc__': mixin.__doc__})
    return globals()[name]


def __getattr__(name):
    """Expose les classes locales historiques sans dépendance d’import prématurée."""
    if name in _LOCAL_VIEWER_BASES:
        return _local_viewer_class(name)
    raise AttributeError(name)


def __dir__():
    """Inclut les classes de viewers différées pour l’introspection."""
    return sorted(set(globals()) | set(_LOCAL_VIEWER_BASES))
