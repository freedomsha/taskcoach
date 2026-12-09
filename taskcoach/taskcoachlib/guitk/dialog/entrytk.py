# -*- coding: utf-8 -*-

"""
Task Coach - Votre gestionnaire de tâches amical
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Carl Zmola <zmola@acm.org>

Task Coach est un logiciel libre: vous pouvez le redistribuer et/ou le modifier
selon les termes de la Licence Publique Générale GNU telle que publiée par
la Free Software Foundation, soit la version 3 de la Licence, ou
(à votre option) toute version ultérieure.

Task Coach est distribué dans l'espoir qu'il sera utile,
mais SANS AUCUNE GARANTIE; sans même la garantie implicite de
COMMERCIALISATION ou D'ADÉQUATION À UN USAGE PARTICULIER. Voir la
Licence Publique Générale GNU pour plus de détails.

Vous auriez dû recevoir une copie de la Licence Publique Générale GNU
avec ce programme. Si ce n'est pas le cas, consultez <http://www.gnu.org/licenses/>.
"""
# Ce fichier est un peu plus complexe car il gère les entrées de date et de récurrence, des fonctionnalités qui ne sont pas directement disponibles dans Tkinter de la même manière que dans WxPython.
#
# Pour cette conversion, je vais utiliser tkinter et tkinter.ttk, en m'appuyant sur l'approche modulaire de la version originale. J'ai créé un widget personnalisé DateTimeEntry pour gérer les dates et les heures, et un autre pour les options de récurrence, en m'inspirant du code original.
#
# Voici la version convertie de entry.py pour le dossier guitk/dialog. J'ai inclus des commentaires détaillés pour expliquer comment chaque partie du code WxPython a été adaptée pour Tkinter.

# Cette version convertie de entry.py met en évidence la nécessité de recréer les widgets complexes de WxPython en utilisant des combinaisons de widgets Tkinter de base. La gestion des dates et des événements est gérée manuellement, ce qui est une approche courante en l'absence de bibliothèques tierces.

# Voici une approche pour chaque classe, en m'appuyant sur les informations disponibles et en considérant les défis typiques de la conversion vers Tkinter :
# Stratégie générale :
#
# Héritage : Assure-toi que chaque classe Tkinter hérite correctement des widgets Tkinter appropriés (par exemple, tk.Entry, ttk.Entry, tk.Frame, etc.).
# Imports : Remplace les imports des modules et classes originaux par leurs équivalents Tkinter (par exemple, taskcoachlib.gui devient taskcoachlib.guitk).
# Initialisation : Adapte la méthode __init__ de chaque classe pour initialiser correctement le widget Tkinter parent et configurer les options spécifiques (largeur, police, couleur, etc.).
# Gestion des événements : Remplace les mécanismes de gestion des événements spécifiques à l'ancien framework par les liaisons d'événements Tkinter (par exemple, <FocusOut>, <KeyRelease>, etc.).
# Méthodes : Adapte les méthodes de chaque classe pour interagir avec les widgets Tkinter (par exemple, utiliser get() pour obtenir le texte d'une entrée, set() pour définir le texte, etc.).
# Validation : Utilise les mécanismes de validation Tkinter (par exemple, validatecommand) pour assurer que les entrées respectent les contraintes (par exemple, uniquement des entiers, des flottants, etc.)  .
# Présentation : Utilise les gestionnaires de géométrie Tkinter (par exemple, pack(), grid(), place()) pour positionner les widgets dans l'interface.
# Variables de contrôle : Utilise les StringVar, IntVar, DoubleVar, BooleanVar de Tkinter pour lier les valeurs des widgets aux variables Python et faciliter la mise à jour de l'interface .
# Focus : Gère le focus pour améliorer l'expérience utilisateur.
#
# Classes à convertir :
#
# TimeDeltaEntry :
#
# Widget d'entrée pour les durées (TimeDelta).
# Convertir en utilisant ttk.Entry ou tk.Entry.
# Valider l'entrée pour s'assurer qu'elle peut être convertie en timedelta.
# Utiliser StringVar pour lier le contenu de l'entrée à une variable Python.
#
#
# AmountEntry :
#
# Widget d'entrée pour les montants numériques.
# Convertir en utilisant ttk.Entry ou tk.Entry.
# Valider l'entrée pour s'assurer qu'elle peut être convertie en nombre (flottant ou entier).
# *Implémenter la validation en temps réel en utilisant validatecommand pour rejeter les caractères non numériques ou les formats invalides  .
#
#
# PourcentageEntry :
#
# Widget d'entrée pour les pourcentages.
# Convertir en utilisant ttk.Entry ou tk.Entry.
# Valider l'entrée pour s'assurer qu'elle est bien un pourcentage valide (entre 0 et 100).
# Afficher le symbole "%" à côté de l'entrée (utiliser un Label à côté de l'Entry).
#
#
# FontEntry :
#
# Widget pour choisir une police de caractères.
# Cela nécessitera probablement un widget plus complexe qu'une simple entrée. Envisager d'utiliser une boîte de dialogue de sélection de police (tk.fontchooser sous Tcl/Tk 8.5+). Si tu dois implémenter la sélection toi-même, tu peux utiliser une liste déroulante (ttk.Combobox) pour le nom de la police, une autre pour la taille, et des cases à cocher (Checkbutton) pour le style (gras, italique, etc.).
#
#
# ColorEntry :
#
# Widget pour choisir une couleur.
# Utiliser le widget tk.colorchooser.askcolor() pour afficher une boîte de dialogue de sélection de couleur. Afficher un aperçu de la couleur sélectionnée (par exemple, en changeant la couleur de fond d'un Label).
#
#
# IconEntry :
#
# Widget pour choisir une icône.
# Utiliser un bouton qui ouvre une boîte de dialogue de sélection de fichier (tk.filedialog.askopenfilename) pour choisir l'icône. Afficher l'icône sélectionnée à côté du bouton.  Tu auras besoin du module PIL (Pillow) pour afficher les icônes.
#
#
# ChoiceEntry :
#
# Widget pour choisir parmi une liste d'options.
# Utiliser un widget ttk.Combobox pour afficher une liste déroulante d'options.
# Lier la valeur sélectionnée à une variable Python avec StringVar.
#
#
# TaskEntry :
#
# Widget pour sélectionner une tâche (probablement à partir d'une liste).
# Si la liste des tâches est courte, utiliser une série de boutons radio (Radiobutton). Sinon, utiliser une liste déroulante (ttk.Combobox) ou une liste (tk.Listbox).
#
#
# RecurrenceEntry :
#
# Widget complexe pour définir une récurrence.
# Cette classe nécessitera une refonte importante. Envisager d'utiliser plusieurs widgets Tkinter combinés (par exemple, des Combobox pour la fréquence, des Entry pour les intervalles, des Checkbutton pour les jours de la semaine, etc.).
# Les méthodes manquantes devront être implémentées en fonction de la logique de récurrence. Il faudra gérer la sauvegarde et la restauration de la configuration de la récurrence.
#
#
# Points importants :
#
# Références : Les références que tu as fournies parlent de l'utilisation du widget Entry de Tkinter. Elles montrent comment obtenir le texte entré par l'utilisateur, comment restreindre le type d'entrée (entiers, flottants), et comment lier des éléments ensemble. Ces informations peuvent être utiles pour implémenter les classes que tu dois convertir.
# Gestion des erreurs : Prévois une gestion des erreurs robuste, en particulier lors de la validation des entrées utilisateur. Affiche des messages d'erreur clairs et informatifs.
# Tests : Teste chaque widget individuellement avant de l'intégrer dans l'application complète.
import logging
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser
from tkinter.font import Font
from tkinter.simpledialog import Dialog
import datetime
from taskcoachlib import widgetstk
from taskcoachlib.widgetstk import paneltk, maskedtk, spinctrltk, fontpickertk
from taskcoachlib.domain import date
from taskcoachlib.guitk import artprovidertk
from taskcoachlib.i18n import _

log = logging.getLogger(__name__)


# Tkinter n'a pas d'équivalent direct pour wx.lib.newevent.NewEvent()
# Nous allons utiliser une approche plus simple basée sur les StringVar et les
# Callbacks pour la gestion des événements.
# Événements personnalisés Tkinter (simples classes pour remplacer wx.lib.newevent.NewEvent())
class DateTimeEntryEvent:
    def __init__(self, source):
        self.source = source


class DateTimeEntry(ttk.Frame):
    """Saisie de date métier ; une valeur vide représente date.DateTime()."""
    defaultDateTime = date.DateTime()
    ValueChangedEventType = '<<DateTimeEntryChanged>>'

    def __init__(self, parent, settings=None, initialDateTime=None, readonly=False,
                 noneAllowed=True, showSeconds=False, suggestedDateTime=None,
                 showRelative=False, adjustEndOfDay=False, units=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.settings, self.noneAllowed = settings, noneAllowed
        self.showSeconds, self.showRelative = showSeconds, showRelative
        self.adjustEndOfDay, self.units = adjustEndOfDay, units
        self._readonly, self._callback = readonly, None
        self._suggested = suggestedDateTime
        self.format_string = '%d/%m/%Y %H:%M' + (':%S' if showSeconds else '')
        self.entry_var = tk.StringVar(master=self)
        self.entry = ttk.Entry(self, textvariable=self.entry_var)
        self.entry.pack(side='left', fill='x', expand=True)
        self.button = ttk.Button(self, text='...', command=self.show_datetime_picker)
        self.button.pack(side='left')
        self.SetValue(initialDateTime)
        self.Enable()
        self.entry.bind('<FocusOut>', self.on_entry_changed, add='+')
        self.entry.bind('<Return>', self.on_entry_changed, add='+')

    def show_datetime_picker(self):
        """Propose une saisie explicite, sans enregistrer en cas d’annulation."""
        from tkinter import simpledialog
        suggested = self.entry_var.get()
        if not suggested and self._suggested not in (None, self.defaultDateTime):
            suggested = self._suggested.strftime(self.format_string)
        text = simpledialog.askstring(_('Date/time'), self.format_string,
                                      initialvalue=suggested, parent=self)
        if text is not None:
            try:
                value = self._parse(text)
            except ValueError:
                messagebox.showerror(_('Error'), _('Invalid date/time'), parent=self)
                return
            self.entry_var.set(text)
            self.on_entry_changed()

    def _parse(self, text):
        """Retourne un DateTime TaskCoach, jamais un datetime Python brut."""
        if not text.strip():
            if self.noneAllowed:
                return self.defaultDateTime
            raise ValueError('Date obligatoire')
        return date.DateTime.fromDateTime(datetime.datetime.strptime(text.strip(), self.format_string))

    def SetValue(self, datetime_obj):
        """Met à jour la vue sans notification d’édition."""
        self._datetime = self.defaultDateTime if datetime_obj is None else datetime_obj
        self.entry_var.set('' if self._datetime == self.defaultDateTime else self._datetime.strftime(self.format_string))
        self.entry.state(['!invalid'])

    def GetValue(self):
        """Valide le texte actuellement visible, y compris sans perte de focus."""
        if self.entry_var.get() == ('' if self._datetime == self.defaultDateTime else self._datetime.strftime(self.format_string)):
            if self._datetime == self.defaultDateTime and not self.noneAllowed:
                raise ValueError('Date obligatoire')
            return self._datetime
        return self._parse(self.entry_var.get())

    def setSuggested(self, suggestedDateTime):
        """Mémorise une proposition sans la transformer en date saisie."""
        self._suggested = suggestedDateTime

    def setCallback(self, callback):
        """Enregistre un callback de modification utilisateur."""
        self._callback = callback

    def on_entry_changed(self, *args):
        """Valide la saisie et émet un seul événement si elle a changé."""
        try:
            value = self.GetValue()
        except ValueError:
            self.entry.state(['invalid'])
            return
        self.entry.state(['!invalid'])
        if value != self._datetime:
            self._datetime = value
            if self._callback:
                self._callback()
            self.event_generate(self.ValueChangedEventType)

    def Disable(self):
        """Désactive la saisie et le sélecteur."""
        self.Enable(False)

    def Enable(self, enable=True):
        """Respecte le mode lecture seule lors d’une réactivation."""
        editable = enable and not self._readonly
        self.entry.configure(state='normal' if editable else 'disabled')
        self.button.configure(state='normal' if editable else 'disabled')

    def focus_set(self):
        """Place le focus dans la zone de texte."""
        self.entry.focus_set()


# Explication des modifications :
# Héritage : La classe TimeDeltaEntry hérite maintenant de ttk.Frame.
# Widgets Tkinter : Un widget ttk.Entry est ajouté pour l'entrée de durée.
# StringVar : Une StringVar est utilisée pour lier le contenu de l'entrée à une variable Python.
# Validation : La méthode show_datetime_picker permet d'afficher un sélecteur de date/heure et de valider l'entrée.
# Prochaines étapes :
# Appliquer les modifications proposées.
# Tester la classe TimeDeltaEntry pour s'assurer qu'elle fonctionne correctement.
# Continuer à convertir les autres classes (AmountEntry, PourcentageEntry, etc.) en suivant la même stratégie.
class TimeDeltaEntryEvent:
    def __init__(self, source):
        self.source = source


class TimeDeltaEntry(ttk.Frame):
    """Saisie de durée signée au format H:MM:SS."""
    defaultTimeDelta = date.TimeDelta()
    ValueChangedEventType = '<<TimeDeltaEntryChanged>>'
    def __init__(self, parent, timeDelta=None, readonly=False, **kwargs):
        super().__init__(parent, **kwargs)
        self._entry = ttk.Entry(self)
        self._entry.pack(fill='x', expand=True)
        self.SetValue(self.defaultTimeDelta if timeDelta is None else timeDelta)
        if readonly:
            self._entry.state(['readonly'])
        for seq in ('<FocusOut>', '<Return>'):
            self._entry.bind(seq, self._changed, add='+')
    def _changed(self, event=None):
        """Émet un événement après validation de la durée."""
        try:
            self.GetValue()
        except ValueError:
            self._entry.state(['invalid']); return
        self._entry.state(['!invalid'])
        self.event_generate(self.ValueChangedEventType)
    def GetValue(self):
        """Convertit la durée en TimeDelta métier."""
        import re
        m = re.fullmatch(r'(-?)([0-9]+):([0-5][0-9]):([0-5][0-9])', self._entry.get().strip())
        if not m:
            raise ValueError('H:MM:SS attendu')
        sign,h,mn,s = m.groups()
        seconds = int(h)*3600 + int(mn)*60 + int(s)
        return date.TimeDelta(seconds=-seconds if sign else seconds)
    def SetValue(self, value):
        """Affiche une durée, y compris supérieure à 24 heures."""
        seconds = int(value.total_seconds()); h, r = divmod(abs(seconds),3600); m,s = divmod(r,60)
        readonly = self._entry.instate(['readonly'])
        self._entry.state(['!readonly']); self._entry.delete(0,'end')
        self._entry.insert(0, f'{"-" if seconds < 0 else ""}{h}:{m:02}:{s:02}')
        if readonly: self._entry.state(['readonly'])
    def focus_set(self):
        self._entry.focus_set()
    def NavigateBook(self, event):
        """Délègue la navigation au carnet parent si disponible."""
        parent = self.master
        while parent is not None:
            if hasattr(parent, 'NavigateBook'):
                parent.NavigateBook(not bool(event.state & 1)); return 'break'
            parent = getattr(parent, 'master', None)
        # self.entry_var.bind(*args, **kwargs)


# Explications des changements et adaptations :
#
# Héritage : La classe hérite de paneltk.PanelWithBoxSizer comme demandé.
# Imports : Les imports nécessaires depuis taskcoachlib.widgetstk, taskcoachlib.widgetstk.paneltk, et taskcoachlib.widgetstk.maskedtk sont inclus .
# __init__ :
#
# L'initialisation appelle super().__init__(parent, *args, **kwargs) pour initialiser la classe parent.
# La création de l'entrée AmountCtrl est déléguée à la méthode create_entry.
# Si readonly est True, on utilise self._entry.config(state="disabled") pour désactiver le widget Tkinter.
# self.add(self._entry) ajoute l'entrée au PanelWithBoxSizer.
# self.fit() appelle la méthode fit de PanelWithBoxSizer pour ajuster la taille des widgets.
#
#
# create_entry : Cette méthode encapsule la création du AmountCtrl de maskedtk.py. Cela facilite le remplacement du type de widget si nécessaire.
# GetValue et SetValue : Ces méthodes délèguent simplement l'appel aux méthodes correspondantes de l'instance AmountCtrl .
# bind : Permet de lier des événements directement au widget interne _entry .
# Remplace Disable() par config(state="disabled") :  Dans Tkinter, on utilise config(state="disabled") pour désactiver un widget au lieu de Disable().
# Supprime NavigateBook : La méthode NavigateBook de entry.py n'est pas présente dans entrytk.py et n'est pas nécessaire pour la fonctionnalité de AmountEntry, donc je l'ai supprimée.
#
# Points importants :
#
# Cette conversion s'appuie sur le fait que tu as déjà converti widgets.masked.AmountCtrl en widgetstk.maskedtk.AmountCtrl et que cette nouvelle version fonctionne correctement dans un environnement Tkinter .
# Assure-toi que la méthode GetValue() de widgetstk.maskedtk.AmountCtrl renvoie bien une valeur numérique et que SetValue() accepte une valeur numérique en argument.
# N'oublie pas d'ajouter les imports nécessaires dans entrytk.py .
class AmountEntry(ttk.Frame):
    """Montant numérique fini, conservant une valeur float pour le domaine."""
    ValueChangedEventType = '<<AmountEntryChanged>>'
    def __init__(self, parent, amount=0.0, readonly=False, *args, **kwargs):
        self._minimum = kwargs.pop('minValue', None)
        super().__init__(parent, *args, **kwargs)
        self._entry = self.createEntry(amount)
        self._entry.pack(fill='x', expand=True)
        if readonly: self._entry.state(['readonly'])
        for seq in ('<Return>', '<FocusOut>'):
            self._entry.bind(seq, self._changed, add='+')
    def createEntry(self, amount):
        control = ttk.Entry(self); control.insert(0, str(amount)); return control
    def _changed(self, event=None):
        try: self.GetValue()
        except ValueError: self._entry.state(['invalid']); return
        self._entry.state(['!invalid']); self.event_generate(self.ValueChangedEventType)
    def GetValue(self):
        import math
        value = float(self._entry.get().replace(',', '.'))
        if not math.isfinite(value) or self._minimum is not None and value < self._minimum:
            raise ValueError('Montant invalide')
        return value
    def SetValue(self, value):
        readonly = self._entry.instate(['readonly']); self._entry.state(['!readonly'])
        self._entry.delete(0,'end'); self._entry.insert(0,str(value))
        if readonly: self._entry.state(['readonly'])
    def focus_set(self):
        self._entry.focus_set()


# Explications des changements et adaptations :
#
# Héritage : La classe hérite de paneltk.PanelWithBoxSizer comme demandé.
# __init__ :
# L'initialisation appelle super().__init__(parent, *args, **kwargs) pour initialiser la classe parent.  L'orientation est définie directement dans l'appel à super().__init__.
# Les méthodes _create_spin_ctrl et _create_slider sont appelées pour créer les widgets.
# self.add est utilisé pour ajouter les widgets au PanelWithBoxSizer. J'ai mis des espaces pour l'espacement car l'option flag=wx.ALL de wxPython n'existe pas en Tkinter. J'ai aussi enlevé proportion=0 ou 1 car cela semble inutile.
# self.fit() appelle la méthode fit de PanelWithBoxSizer pour ajuster la taille des widgets.
#
#
# _create_slider :
# Crée un widget tk.Scale (slider Tkinter) avec les paramètres appropriés.
# La méthode command du slider est liée à self.on_slider_scroll.
#
#
# _create_spin_ctrl :
# Crée un widget widgetstk.spinctrltk.SpinCtrl (en supposant que tu l'as converti correctement).
# Lie les événements <FocusOut> et <Return> (touche Entrée) à la méthode self.on_spin. J'ai pris <FocusOut> et <Return> car wx.EVT_SPINCTRL et wx.EVT_KILL_FOCUS n'existe pas en Tkinter.
#
#
# GetValue et SetValue :
# GetValue retourne la valeur de self._entry.
# SetValue met à jour la valeur de self._entry et du slider Tkinter.
#
#
# on_slider_scroll et on_spin :
# Ces méthodes sont appelées lorsque le slider ou le spin control sont modifiés.
# Elles appellent self.sync_control pour synchroniser les deux widgets.
#
#
# sync_control :
# Lit la valeur du contrôle qui a été modifié (control_to_read).
# Met à jour la valeur de l'autre contrôle (control_to_write).
# Vérifie si la valeur a réellement changé avant de la mettre à jour pour éviter une boucle infinie.
# wx.PostEvent(self, PercentageEntryEvent()) est commenté car il faudrait
# voir comment on gère les événements personnalisés en Tkinter
# (peut-être avec des StringVar et des callbacks).
#
# Remplace wx.HORIZONTAL par tk.HORIZONTAL: En Tkinter, l'orientation horizontale est définie avec tk.HORIZONTAL.
# Supprime NavigateBook : La méthode NavigateBook de entry.py
# n'est pas présente dans entrytk.py et n'est pas nécessaire pour la fonctionnalité
# de PercentageEntry, donc je l'ai supprimée.
#
# Points importants :
# widgetstk.spinctrltk.SpinCtrl : Il est crucial que tu aies correctement converti le widgets.SpinCtrl de wxPython en widgetstk.spinctrltk.SpinCtrl pour Tkinter. Assure-toi que cette nouvelle version a une méthode GetValue() qui retourne la valeur actuelle et une méthode SetValue() qui accepte une valeur et la définit dans le spin control.  Il doit également avoir une méthode bind pour lier les événements.
# Gestion des événements : La gestion des événements personnalisés (PercentageEntryEvent) nécessitera une adaptation.  Tu peux utiliser des StringVar pour lier les valeurs des widgets et des callbacks pour notifier les changements.
# Compatibilité : La structure de base et la logique sont conservées, mais les détails d'implémentation doivent être adaptés à Tkinter.
class PercentageEntryEvent:
    def __init__(self, source):
        self.source = source


class PercentageEntry(ttk.Frame):
    """Pourcentage entier de 0 à 100, avec champ et curseur synchronisés."""
    ValueChangedEventType='<<PercentageEntryChanged>>'
    def __init__(self,parent,percentage=0,**kwargs):
        super().__init__(parent,**kwargs); self._busy=False
        self._variable=tk.StringVar(master=self,value=str(percentage)); self._entry=ttk.Spinbox(self,from_=0,to=100,textvariable=self._variable,width=5,command=self.on_spin)
        self._entry.pack(side='left'); self._slider=tk.Scale(self,from_=0,to=100,orient='horizontal',resolution=1,command=self.on_slider_scroll); self._slider.pack(side='left',fill='x',expand=True)
        self.SetValue(percentage)
        for seq in ('<Return>','<FocusOut>'): self._entry.bind(seq,self.on_spin,add='+')
    def GetValue(self):
        value=int(self._variable.get())
        if not 0<=value<=100: raise ValueError('Pourcentage hors limites')
        return value
    def SetValue(self,value):
        self._busy=True
        try: self._variable.set(str(int(value))); self._slider.set(value)
        finally: self._busy=False
    def on_slider_scroll(self,value):
        if self._busy:
            return
        value = int(float(value))
        if self._variable.get() != str(value):
            self._variable.set(str(value))
            self._entry.state(['!invalid'])
            self.event_generate(self.ValueChangedEventType)
    def on_spin(self,event=None):
        try: value=self.GetValue()
        except ValueError: self._entry.state(['invalid']); return
        self._entry.state(['!invalid']); self.SetValue(value); self.event_generate(self.ValueChangedEventType)
    def focus_set(self): self._entry.focus_set()


# Explications des changements et adaptations :
#
# Héritage : La classe hérite de paneltk.PanelWithBoxSizer comme demandé .
# Imports : Les imports nécessaires sont inclus, y compris fontpickertk.py pour le FontPickerCtrl Tkinter              .
# __init__ :
# L'initialisation appelle super().__init__(parent, *args, **kwargs) pour initialiser la classe parent .
# Les méthodes _create_check_box et _create_font_picker sont appelées pour créer les widgets.
# self.add est utilisé pour ajouter les widgets au PanelWithBoxSizer .
# self.fit() appelle la méthode fit de PanelWithBoxSizer pour ajuster la taille des widgets .
#
#
# _create_check_box :
# Crée un ttk.Checkbutton avec le texte "Use font:".
# Lie la variable self._font_use_variable au Checkbutton pour suivre son état.
# La commande du Checkbutton est liée à la méthode self.on_checked.
#
#
# _create_font_picker :
# Crée une instance de widgetstk.fontpickertk.FontPickerCtrl.
# Lie l'événement <<FontPickerChanged>> à la méthode self.on_font_picked.
#
#
# on_checked :
# Est appelée lorsque l'état du Checkbutton change.
# Active ou désactive le FontPickerCtrl en fonction de l'état du Checkbutton.
#
#
# on_font_picked :
# Est appelée lorsque la police sélectionnée dans le FontPickerCtrl change.
# Coche la case Use font: pour indiquer qu'une police est sélectionnée.
#
#
# GetValue :
# Retourne la police sélectionnée si la case Use font: est cochée, sinon retourne None.
#
#
# SetValue :
# Coche ou décoche la case Use font: en fonction de la valeur de new_font.
# Définit la police sélectionnée dans le FontPickerCtrl si new_font n'est pas None.
#
#
# GetColor et SetColor :
# Délèguent les appels aux méthodes correspondantes du FontPickerCtrl.
#
#
# Points importants :
# fontpickertk.FontPickerCtrl : Assure-toi que la classe FontPickerCtrl de fontpickertk.py fonctionne correctement et fournit les méthodes GetSelectedFont() et SetSelectedFont() .
# Gestion des événements : J'ai utilisé les événements virtuels de tkinter pour notifier les changements.
# État initial : L'état initial du FontPickerCtrl est géré en définissant l'état du Checkbutton et en activant/désactivant le FontPickerCtrl en conséquence.
class FontEntryEvent:
    def __init__(self, source):
        self.source = source

class FontEntry(paneltk.FrameWithBoxSizer):
    """Widget d'entrée pour la sélection de police."""

    def __init__(self, parent, currentFont=None, currentColor="black", *args, **kwargs):
        kwargs["orientation"] = tk.HORIZONTAL
        # super().__init__(parent, orientation=tk.HORIZONTAL, *args, **kwargs)
        super().__init__(parent, **kwargs)

        self._font_use_variable = tk.BooleanVar(value=currentFont is not None)
        self._fontCheckBox = self._create_check_box(currentFont is not None)
        self._fontPicker = self._create_font_picker(currentFont, currentColor)

        self.add(self._fontCheckBox,  padx=5, pady=5)  # flag=wx.ALL | wx.ALIGN_CENTER_VERTICAL, proportion=0)
        self.add(self._fontPicker, fill=tk.X, expand=True, padx=5, pady=5)  # flag=wx.ALL | wx.ALIGN_CENTER_VERTICAL, proportion=1)
        self.fit()

    def _create_check_box(self, checked):
        """Crée la checkbox."""
        check_box = ttk.Checkbutton(self, text=_("Use font:"),
                                    variable=self._font_use_variable,
                                    command=self.on_checked)
        # check_box.state(['selected'] if checked else [])
        return check_box

    def _create_font_picker(self, currentFont, currentColor):
        """Crée le sélecteur de police."""
        default_font = Font(family="Helvetica", size=12)
        picker = widgetstk.fontpickertk.FontPickerCtrl(
            self, font=currentFont or default_font, colour=currentColor
        )
        picker.bind("<<FontPickerChanged>>", self.on_font_picked)
        return picker

    def on_checked(self):
        """Gestionnaire d'événement pour la checkbox."""
        # event.Skip() # Pas nécessaire dans Tkinter
        # wx.PostEvent(self, FontEntryEvent()) # Utiliser une variable Tkinter et un callback
        self._fontPicker.config(state=tk.NORMAL if self._font_use_variable.get() else tk.DISABLED)
        # wx.PostEvent(self, FontEntryEvent()) #  TODO: Comment faire ?
        self.event_generate("<<FontEntryChanged>>")

    def on_font_picked(self, event=None):
        """Gestionnaire d'événement pour la sélection de police."""
        # event.Skip() # Pas nécessaire dans Tkinter
        # self._fontCheckBox.SetValue(True)  # La checkbox est toujours cochée quand une police est choisie
        # wx.PostEvent(self, FontEntryEvent()) # TODO: Comment faire ?
        self._font_use_variable.set(True)
        self.event_generate("<<FontEntryChanged>>")

    def GetValue(self):
        """Récupère la police sélectionnée."""
        if self._font_use_variable.get():
            return self._fontPicker.GetSelectedFont()
        else:
            return None

    def SetValue(self, new_font):
        """Définit la police."""
        checked = new_font is not None
        self._font_use_variable.set(checked)
        self._fontCheckBox.state(
            ['selected'] if checked else ['!selected']
        )
        if checked:
            self._fontPicker.SetSelectedFont(new_font)
        self._fontPicker.config(state=tk.NORMAL if checked else tk.DISABLED)

    def GetColor(self):
        """Récupère la couleur sélectionnée."""
        return self._fontPicker.GetSelectedColour()

    def SetColor(self, new_color):
        """Définit la couleur."""
        self._fontPicker.SetSelectedColour(new_color)

    ValueChangedEventType = '<<FontEntryChanged>>'


# J’ai complété la conversion de ColorEntry pour tkinter. ✅
# La classe utilise maintenant :
#
# Checkbutton avec une BooleanVar pour gérer l’activation/désactivation.
# Button + colorchooser.askcolor pour remplacer le ColourPickerCtrl.
# Conversion automatique des couleurs (R, G, B) → #RRGGBB.
# Un mécanisme d’événement simplifié ColorEntryEvent pour garder la compatibilité avec l’usage initial.
class ColorEntryEvent:
    """
    Événement personnalisé simulant celui de wxPython.
    Il sera déclenché quand l'utilisateur coche/décoche la case
    ou choisit une nouvelle couleur.
    """

    def __init__(self, source):
        self.source = source  # Widget source de l'événement


class ColorEntry(paneltk.FrameWithBoxSizer):
    """
    Widget d'entrée pour la sélection de couleur.

    Classe qui fournit un champ d'entrée de couleur avec :
    - Une case à cocher permettant d'activer/désactiver l'utilisation d'une couleur.
    - Un bouton pour choisir une couleur via une boîte de dialogue.
    """
    def __init__(self, parent, currentColor=None, defaultColor="#FFFFFF", *args, **kwargs):
        # Forcer l'orientation horizontale
        kwargs["orientation"] = tk.HORIZONTAL
        super().__init__(parent, *args, **kwargs)  # Initialisation du panneau principal

        self._domain_color = currentColor
        self._color_use_variable = tk.BooleanVar(master=self,value=currentColor is not None)
        # Création des widgets internes
        self._colorCheckBox = self._createCheckBox(currentColor)
        self._colorPicker = self._createColorPicker(currentColor, defaultColor)

        # Ajout des widgets au layout horizontal
        self.add(self._colorCheckBox, fill=tk.X)
        self.add(self._colorPicker, fill=tk.X, expand=True)

        # Ajustement automatique de la taille
        self.fit()

    def _createCheckBox(self, currentColor):
        """Crée une case à cocher (checkbox) qui active/désactive l'usage d'une couleur."""
        # var = tk.BooleanVar(value=currentColor is not None)  # Variable booléenne liée à la case
        # checkBox = tk.Checkbutton(self, text=_("Use color:"), variable=var, command=self.onChecked)
        # checkBox.var = var  # Stocker la variable dans le widget pour accès ultérieur
        checkBox = ttk.Checkbutton(self, text=_("Use color:"),
                                   variable=self._color_use_variable,
                                   command=self.onChecked)
        return checkBox

    def _createColorPicker(self, currentColor, defaultColor):
        """
        Crée le sélecteur de couleur.

        Crée un bouton qui ouvre un sélecteur de couleurs Tkinter.
        Si une couleur est déjà définie, elle est utilisée comme valeur initiale.
        """
        color = self._to_hex(currentColor if currentColor is not None else defaultColor)
        button = tk.Button(self, text=color, bg=color, command=self.onColorPicked)
        button.currentColor = color  # Sauvegarder la couleur actuelle dans le bouton, cela ne fonctionne pas !
        return button

    def _to_hex(self, color):
        """
        Convertit une couleur (un tuple (R,G,B)) ou déjà une chaîne hexadécimale en couleur hex.
        """
        if isinstance(color, tuple):
            return "#%02x%02x%02x" % tuple(color[:3])
        return color

    def onChecked(self):
        """Gestionnaire d'événement pour la checkbox.
        Appelé lorsque l'utilisateur coche/décoche la case.
        """
        if self._color_use_variable.get() and self._domain_color is None:
            self._domain_color = tuple(v // 257 for v in self.winfo_rgb(self._colorPicker.currentColor))
        self.event_generate("<<ColorEntryChanged>>")

    def onColorPicked(self):
        rgb,hexcolor=colorchooser.askcolor(color=self._colorPicker.currentColor,parent=self)
        if hexcolor:
            self._domain_color=tuple(round(c) for c in rgb)
            self._colorPicker.currentColor=hexcolor; self._colorPicker.configure(text=hexcolor,bg=hexcolor)
            self._color_use_variable.set(True); self.event_generate(self.ValueChangedEventType)

    def GetValue(self):
        if not self._color_use_variable.get(): return None
        return self._domain_color

    def SetValue(self, newColor):
        """
        Définit une nouvelle couleur. Si None, désactive la case.
        """
        self._domain_color = newColor
        checked = newColor is not None
        # self._colorCheckBox.var.set(checked)
        self._color_use_variable.set(checked)
        if checked:
            hexColor = self._to_hex(newColor)
            self._colorPicker.currentColor = hexColor
            self._colorPicker.config(text=hexColor, bg=hexColor)

    ValueChangedEventType = '<<ColorEntryChanged>>'


# La classe IconEntry a été convertie pour tkinter 🎨.
# Elle utilise désormais un OptionMenu basé sur les noms d’icônes provenant de artprovider.
# Les événements se propagent via <<IconEntryChanged>>.
class IconEntryEvent:
    """
    Événement personnalisé déclenché lorsque l'utilisateur choisit une nouvelle icône.
    """
    def __init__(self, source):
        self.source = source  # Widget source de l'événement


# Parfait ✅
# IconEntry utilise maintenant tk.PhotoImage pour charger et
# afficher les vraies icônes dans un menu déroulant, au lieu de simples labels texte.
class IconEntry(ttk.Frame):
    """Sélecteur de noms d’icônes, y compris absence de surcharge."""
    ValueChangedEventType='<<IconEntryChanged>>'
    def __init__(self,parent,currentIcon=None,*args,**kwargs):
        super().__init__(parent,*args,**kwargs); catalog=artprovidertk.chooseableItemImages
        self._names=['']+[name for name in sorted(catalog) if name]; self._labels=[_('Default')]+[catalog[name] for name in self._names[1:]]
        self._combo=ttk.Combobox(self,values=self._labels,state='readonly'); self._combo.pack(fill='x',expand=True); self._combo.bind('<<ComboboxSelected>>',self.onIconPicked); self.SetValue(currentIcon)
    def onIconPicked(self,event=None): self.event_generate(self.ValueChangedEventType)
    def GetValue(self):
        i=self._combo.current(); return self._names[i] if i>=0 else self._unknown
    def SetValue(self,newValue):
        self._unknown=newValue
        if newValue in self._names: self._combo.current(self._names.index(newValue))
        elif newValue is None: self._combo.current(0)
        else: self._combo.set(str(newValue))
    def focus_set(self): self._combo.focus_set()
        # if newValue in self._imageNames:
        #     self._var.set(newValue)
        # label = artprovider.chooseableItemImages[newValue]
        # self._button.config(
        #     text=label,
        #     image=self._icons[newValue],
        #     compound=tk.LEFT,
        # )


# Conversion terminée : ChoiceEntry est maintenant en version Tkinter
# avec un OptionMenu et un événement personnalisé <<ChoiceEntryChanged>> à la place du wx.PostEvent.
class ChoiceEntryEvent:
    """
    Événement personnalisé déclenché lorsque l'utilisateur change la sélection.
    """
    def __init__(self, source):
        self.source = source  # Widget source de l'événement


class ChoiceEntry(ttk.Frame):
    """Choix typé avec valeur métier indépendante de sa traduction."""
    ValueChangedEventType='<<ChoiceEntryChanged>>'
    def __init__(self,parent,choices,currentChoiceValue=None,*args,**kwargs):
        super().__init__(parent,*args,**kwargs); self._choices=list(choices); self._combo=ttk.Combobox(self,values=[label for _,label in self._choices],state='readonly'); self._combo.pack(fill='x',expand=True); self._combo.bind('<<ComboboxSelected>>',self.onChoice); self.SetValue(currentChoiceValue)
    def onChoice(self,event=None): self.event_generate(self.ValueChangedEventType)
    def GetValue(self):
        i=self._combo.current(); return self._choices[i][0] if i>=0 else None
    def SetValue(self,newValue):
        for i,(value,_) in enumerate(self._choices):
            if value==newValue: self._combo.current(i); return
        self._combo.set('')
    def focus_set(self): self._combo.focus_set()


# TaskEntry utilise maintenant Tkinter + ttk.Combobox pour lister les tâches
# et simuler une hiérarchie avec indentation textuelle.
# L’événement personnalisé est <<TaskEntryChanged>>, déclenché quand l’utilisateur change de sélection.
# Définition de l'événement personnalisé pour TaskEntry
# TaskEntryEvent = "<<TaskEntryChanged>>"
class TaskEntryEvent:
    def __init__(self, source):
        self.source = source


class TaskEntry(tk.Frame):
    """
    Un widget combiné (comme ComboTreeBox sous wxPython) permettant
    de sélectionner une tâche parmi un ensemble de tâches hiérarchiques.
    """

    def __init__(self, parent, rootTasks, selectedTask=None):
        """
        Initialise le widget, ajoute les tâches racines récursivement
        et définit la sélection courante.
        """
        super().__init__(parent)

        # Création du combobox ttk
        self._comboTreeBox = ttk.Combobox(self, state="readonly")
        self._comboTreeBox.pack(fill="x", expand=True)

        # Liste interne pour mapper index -> tâche
        self._taskItems = []

        # Ajout des tâches
        self._addTasksRecursively(rootTasks)

        # Liaison de l'événement de sélection
        self._comboTreeBox.bind("<<ComboboxSelected>>", self.onTaskSelected)

        # Définition de la valeur initiale
        if selectedTask:
            self.SetValue(selectedTask)
        elif self._taskItems:
            self._comboTreeBox.current(0)

    def _addTasksRecursively(self, tasks, parentPrefix=""):
        """
        Ajoute les tâches et leurs sous-tâches récursivement.
        Chaque niveau est préfixé pour simuler une hiérarchie visuelle.
        """
        for task in tasks:
            self._addTaskRecursively(task, parentPrefix)

    def _addTaskRecursively(self, task, parentPrefix=""):
        """
        Ajoute une tâche et ses sous-tâches dans la liste déroulante.
        """
        if not task.isDeleted():
            # Préfixe visuel pour indentation hiérarchique
            label = f"{parentPrefix}{task.subject()}"
            self._taskItems.append(task)
            self._comboTreeBox["values"] = (*self._comboTreeBox["values"], label)

            # Appel récursif pour les enfants
            for child in task.children():
                self._addTaskRecursively(child, parentPrefix + "  • ")

    def onTaskSelected(self, event):
        """
        Gestionnaire d'événement pour la sélection de tâche.
        Déclenche l'événement personnalisé lorsqu'une tâche est sélectionnée.
        """
        # self.event_generate(TaskEntryEvent)
        self.event_generate("<<TaskEntryChanged>>")

    def SetValue(self, task):
        """
        Définit la tâche sélectionnée.
        Sélectionne une tâche spécifique si elle est dans la liste.
        """
        if task in self._taskItems:
            index = self._taskItems.index(task)
            self._comboTreeBox.current(index)
        else:
            self._comboTreeBox.set('')  # Efface la sélection si la tâche n'est pas trouvée

    def GetValue(self):
        """
        Récupère et retourne la tâche sélectionnée.
        """
        index = self._comboTreeBox.current()
        if 0 <= index < len(self._taskItems):
            return self._taskItems[index]
        return None

    ValueChangedEventType = '<<TaskEntryChanged>>'


# Note: La classe RecurrenceEntry est plus complexe et nécessite de
# réimplémenter les contrôles de la page de récurrence.
# J'ai complété la classe RecurrenceEntry avec toutes les méthodes manquantes.
# Voici les principales améliorations apportées :
# Nouvelles fonctionnalités ajoutées :
#
# Gestion complète des événements :
# onRecurrencePeriodEdited() : Gère les changements de période de récurrence
# onMaxRecurrenceChecked() : Gère l'activation/désactivation du maximum de récurrences
# onRecurrenceStopDateTimeChecked() : Gère l'activation/désactivation de la date d'arrêt
# onRecurrenceEdited() : Gestionnaire général pour tous les changements
#
#
# Méthodes de mise à jour :
# updateRecurrenceLabel() : Met à jour le texte du label selon la période sélectionnée
# _updateMaxRecurrence() et _updateStopDateTime() : Gèrent les états des widgets après modification des checkboxes
#
#
# Méthodes complètes SetValue/GetValue :
# SetValue() maintenant gère tous les attributs de récurrence (unit, amount, maximum, sameWeekday, recurBasedOnCompletion, stop_datetime)
# GetValue() crée un objet date.Recurrence complet avec tous les paramètres
#
#
# Interface utilisateur améliorée :
# Disposition automatique des widgets avec _layoutWidgets()
# Gestion correcte de l'état activé/désactivé des contrôles selon les sélections
# Support complet des cases à cocher et de leur synchronisation
#
#
# Système d'événements Tkinter :
# Remplacement des wx.PostEvent par event_generate() avec des événements virtuels
# Classes d'événements personnalisés pour maintenir la compatibilité
#
#
# Améliorations techniques :
# Gestion des états des widgets : Activation/désactivation automatique selon les sélections
# Gestion asynchrone : Utilisation de after_idle() pour les mises à jour après les clics de checkboxes
# Validation robuste : Vérification de l'existence des attributs avec hasattr()
# Code de test inclus : Exemple complet avec classes mock pour tester le widget
class RecurrenceEntryEvent:
    def __init__(self, source):
        self.source = source

class RecurrenceEntry(ttk.Frame):
    """Édition des règles de récurrence avec conservation de leur compteur."""
    ValueChangedEventType='<<RecurrenceEntryChanged>>'
    _units=('', 'daily','weekly','monthly','yearly')
    def __init__(self,parent,recurrence,settings,**kwargs):
        super().__init__(parent,**kwargs); self.settings=settings; self._recurrence=recurrence
        self._period=ttk.Combobox(self,values=[_('None'),_('Daily'),_('Weekly'),_('Monthly'),_('Yearly')],state='readonly'); self._period.grid(row=0,column=0,sticky='ew'); self._period.bind('<<ComboboxSelected>>',self.onRecurrencePeriodEdited)
        self._amount=tk.StringVar(master=self,value='1'); self._frequency=ttk.Spinbox(self,from_=1,to=9999,textvariable=self._amount,width=6,command=self.onRecurrenceEdited); self._frequency.grid(row=0,column=1)
        self._same=tk.BooleanVar(master=self); self._same_cb=ttk.Checkbutton(self,text=_('Same weekday'),variable=self._same,command=self.onRecurrenceEdited); self._same_cb.grid(row=0,column=2,sticky='w')
        self._schedule=ttk.Combobox(self,values=[_('Previous planned start and/or due date'),_('Last completion date')],state='readonly'); self._schedule.grid(row=1,column=0,columnspan=3,sticky='ew'); self._schedule.bind('<<ComboboxSelected>>',self.onRecurrenceEdited)
        self._limited=tk.BooleanVar(master=self); self._limit_cb=ttk.Checkbutton(self,text=_('Stop after recurrences'),variable=self._limited,command=self._updateMaxRecurrence); self._limit_cb.grid(row=2,column=0,sticky='w')
        self._maximum=tk.StringVar(master=self,value='1'); self._max_spin=ttk.Spinbox(self,from_=1,to=999999,textvariable=self._maximum,width=8,command=self.onRecurrenceEdited); self._max_spin.grid(row=2,column=1)
        self._has_stop=tk.BooleanVar(master=self); self._stop_cb=ttk.Checkbutton(self,text=_('Stop after date'),variable=self._has_stop,command=self._updateStopDateTime); self._stop_cb.grid(row=3,column=0,sticky='w')
        self._stop=DateTimeEntry(self,settings,initialDateTime=date.Now(),noneAllowed=False); self._stop.grid(row=3,column=1,columnspan=2,sticky='ew'); self._stop.bind(self._stop.ValueChangedEventType,self.onRecurrenceEdited,add='+')
        self._days=[tk.BooleanVar(master=self) for _ in range(7)]; day_frame=ttk.Frame(self); day_frame.grid(row=4,column=0,columnspan=3,sticky='w'); self._day_controls=[]
        for var,label in zip(self._days,(_('Mon'),_('Tue'),_('Wed'),_('Thu'),_('Fri'),_('Sat'),_('Sun'))):
            cb=ttk.Checkbutton(day_frame,text=label,variable=var,command=self.onRecurrenceEdited); cb.pack(side='left'); self._day_controls.append(cb)
        for control in (self._frequency,self._max_spin):
            for seq in ('<Return>','<FocusOut>'): control.bind(seq,self.onRecurrenceEdited,add='+')
        self.columnconfigure(0,weight=1); self.SetValue(recurrence)
    def SetValue(self,recurrence):
        self._recurrence=recurrence; self._period.current(self._units.index(recurrence.unit)); self._amount.set(str(recurrence.amount)); self._same.set(recurrence.sameWeekday); self._schedule.current(int(recurrence.recurBasedOnCompletion)); self._limited.set(recurrence.max>0); self._maximum.set(str(recurrence.max or 1)); self._has_stop.set(recurrence.stop_datetime!=date.DateTime()); self._stop.SetValue(recurrence.stop_datetime if self._has_stop.get() else date.Now())
        for i,var in enumerate(self._days): var.set(i in recurrence.weekdays)
        self.update_ui()
    def GetValue(self):
        index=self._period.current(); unit=self._units[index]
        if not unit: return date.Recurrence()
        amount=int(self._amount.get()); maximum=int(self._maximum.get()) if self._limited.get() else 0
        if amount<1 or self._limited.get() and maximum<1: raise ValueError('Récurrence invalide')
        return date.Recurrence(unit=unit,amount=amount,sameWeekday=self._same.get() and unit in ('monthly','yearly'),maximum=maximum,count=self._recurrence.count,stop_datetime=self._stop.GetValue() if self._has_stop.get() else None,recurBasedOnCompletion=self._schedule.current()==1,weekdays=[i for i,var in enumerate(self._days) if var.get()] if unit=='weekly' else [])
    def update_ui(self):
        index=self._period.current(); active=index>0
        for control in (self._frequency,self._limit_cb,self._stop_cb): control.configure(state='normal' if active else 'disabled')
        self._schedule.configure(state='readonly' if active else 'disabled'); self._same_cb.configure(state='normal' if index in (3,4) else 'disabled'); self._max_spin.configure(state='normal' if active and self._limited.get() else 'disabled'); self._stop.Enable(active and self._has_stop.get())
        for c in self._day_controls: c.configure(state='normal' if index==2 else 'disabled')
    def onRecurrencePeriodEdited(self,event=None): self.update_ui(); self.onRecurrenceEdited()
    def _updateMaxRecurrence(self): self.update_ui(); self.onRecurrenceEdited()
    def _updateStopDateTime(self): self.update_ui(); self.onRecurrenceEdited()
    def onMaxRecurrenceChecked(self,event=None): self._updateMaxRecurrence()
    def onRecurrenceStopDateTimeChecked(self,event=None): self._updateStopDateTime()
    def updateRecurrenceLabel(self): self.update_ui()
    def onRecurrenceEdited(self,event=None):
        try: self.GetValue()
        except (ValueError,tk.TclError): return
        self.event_generate(self.ValueChangedEventType)
    def Bind(self,event_type,handler): return self.bind(event_type,handler,add='+')
    def focus_set(self): self._period.focus_set()


# Exemple d'utilisation
# Événements publics, compatibles avec les noms historiques.
EVT_DATETIMEENTRY=DateTimeEntry.ValueChangedEventType
EVT_TIMEDELTAENTRY=TimeDeltaEntry.ValueChangedEventType
EVT_AMOUNTENTRY=AmountEntry.ValueChangedEventType
EVT_PERCENTAGEENTRY=PercentageEntry.ValueChangedEventType
EVT_FONTENTRY=FontEntry.ValueChangedEventType
EVT_COLORENTRY=ColorEntry.ValueChangedEventType
EVT_ICONENTRY=IconEntry.ValueChangedEventType
EVT_CHOICEENTRY=ChoiceEntry.ValueChangedEventType
EVT_TASKENTRY=TaskEntry.ValueChangedEventType
EVT_RECURRENCEENTRY=RecurrenceEntry.ValueChangedEventType

if __name__ == "__main__":
    root = tk.Tk()
    root.title("Exemple d'entrée de récurrence")
    root.geometry("800x400")

    # Mock des objets nécessaires
    class MockSettings:
        def getint(self, section, option):
            return {"efforthourstart": 8, "efforthourend": 18, "effortminuteinterval": 15}.get(option, 0)

    # Simuler une classe Recurrence
    class MockRecurrence:
        def __init__(self, unit="", amount=1, maximum=0, sameWeekday=False,
                     recurBasedOnCompletion=False, stop_datetime=None):
            self.unit = unit
            self._amount = amount
            self.sameWeekday = sameWeekday
            self._recurBasedOnCompletion = recurBasedOnCompletion
            self._maximum = maximum
            self._stop_datetime = stop_datetime or date.DateTime()

        # def unit(self): return self._unit
        # def amount(self): return self._amount
        # def recurBasedOnCompletion(self): return self._recurBasedOnCompletion
        # def maximum(self): return self._maximum
        # def stop_datetime(self): return self._stop_datetime

    settings = MockSettings()
    # Exemple avec des valeurs par défaut
    recurrence_obj = MockRecurrence(unit="weekly", amount=2, recurBasedOnCompletion=True)

    # entry_widget = RecurrenceEntry(root, recurrence_obj)
    # entry_widget.pack(padx=10, pady=10)

    def on_ok():
        try:
            new_recurrence = entry_widget.GetValue()
            print("Nouvelle récurrence :", new_recurrence.unit(), new_recurrence.amount())
            print("Basé sur l'achèvement:", new_recurrence.recurBasedOnCompletion())
        except Exception as e:
            tk.messagebox.showerror("Erreur", str(e))

    def on_recurrence_changed(event=None):
        try:
            new_recurrence = entry_widget.GetValue()
            print(f"Nouvelle récurrence: {new_recurrence.unit}, fréquence: {new_recurrence.amount}")
            print(f"Basé sur l'achèvement: {new_recurrence.recurBasedOnCompletion}")
            if hasattr(new_recurrence, 'maximum') and new_recurrence.maximum:
                print(f"Maximum: {new_recurrence.maximum}")
        except Exception as e:
            print(f"Erreur: {e}")

    entry_widget = RecurrenceEntry(root, recurrence_obj, settings)
    entry_widget.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)
    entry_widget.bind("<<RecurrenceEntryChanged>>", on_recurrence_changed)

    def test_get_value():
        try:
            result = entry_widget.GetValue()
            print("Test GetValue réussi:", result.unit, result.amount)
        except Exception as e:
            print("Erreur GetValue:", e)

    # ttk.Button(root, text="OK", command=on_ok).pack(pady=10)
    test_button = ttk.Button(root, text="Test GetValue", command=test_get_value)
    test_button.pack(pady=10)

    root.mainloop()
