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

Ce fichier gère le modèle de données central :
les tâches, efforts, catégories, notes, etc.
Il est également responsable de la gestion des événements, de la persistence,
de la synchronisation, et de la sécurité des écritures.

Donc c'est un fichier critique à bien logger :
tout plantage ici impacte la sauvegarde, le chargement, les notifs, etc.

taskfile.py est le pivot central de l'application :
il fait le lien entre les objets métier (domain), la persistance (XML), et l'interface utilisateur (via les notifications).

1. La Hiérarchie des Responsabilités

Le TaskFile n'est pas qu'un simple gestionnaire de fichiers, il remplit quatre rôles distincts :

    Conteneur de données : Il possède les listes racines (tasks(), efforts(), categories(), etc.).

    Gestionnaire de cycle de vie : Il gère le load(), save(), et close().

    Observateur de changements : Via le Monitor, il sait exactement quel objet a été modifié pour ne sauvegarder que le nécessaire.

    Gestionnaire de conflits : Via mergeDiskChanges, il gère le cas où deux instances ouvrent le même fichier.

2. Le flux de données (Data Flow)

Comprendre comment une modification arrive sur le disque est crucial :

    Modification : Un objet (ex: Effort) est modifié via un setter.

    Notification : L'objet envoie un message PubSub (ex: "pubsub.effort.start").

    Capture : TaskFile intercepte ce message via setNeedSave ou son Monitor.

    Marquage : Le Monitor local (self.__changes) enregistre l'ID de l'objet et l'attribut modifié.

    Persistance : Lors du save(), TaskFile parcourt ces changements pour mettre à jour le XML.
"""

from taskcoachlib.config.gui import GUI_NAME

# 3. Points clés à surveiller lors de la lecture
#
# Pendant que tu parcours le fichier, prête une attention particulière à ces zones :
#
#     La gestion des Verrous (Locking) : Cherche où les fichiers .lock sont créés. C'est là que fasteners ou lockfile interviennent.
#
#     L'instanciation du Synchroniseur : Regarde comment ChangeSynchronizer est appelé. C'est là que ton dictionnaire local self.__changes doit être passé.
#
#     Le mécanisme de "Dirty bit" : Comment needSave() combine-t-il le flag booléen et l'état du moniteur ?

# TODO : Séparer le fait d'utiliser le fichier en local seul ou partagé avec d'autres !

# Dans ton fichier, plusieurs handlers font uniquement du logging.
# Ils doivent TOUS appeler self.setNeedSave().
# Par exemple, on voit que onTaskChanged_Deprecated fait du logging mais ne marque pas le fichier comme sale.
# Il y a aussi onTaskChanged, onEffortCHanged, onEffortTaskChanged, onCategoryChanged, onNoteChanged, onAttachmentChanged, onDomainObjectChanged.

try:
    import fasteners
except (
    Exception
):  # pragma: no cover - fallback if dependency not installed in test env
    fasteners = None
    # logging not yet configured; we'll still define log below. Avoid raising to keep tests runnable.
import lockfile
import logging
import os
import shutil
import hashlib
from contextlib import ExitStack, suppress
import tempfile
from io import TextIOWrapper
import uuid

# import wx
from pubsub import pub

# from lockfile import SoftReadWriteLock

from . import xml
from taskcoachlib import patterns, operating_system
from taskcoachlib.domain import base, task, category, note, effort, attachment
from taskcoachlib.syncml.config import createDefaultSyncConfig
from taskcoachlib.thirdparty.guid import generate

# from taskcoachlib.thirdparty import lockfile
from taskcoachlib.changes import ChangeMonitor, ChangeSynchronizer
from taskcoachlib.filesystem import (
    FilesystemNotifier,
    FilesystemPollerNotifier,
)

log = logging.getLogger(__name__)


def _isCloud(path):
    """
    Vérifiez si un chemin donné se trouve dans un répertoire synchronisé avec le cloud.

    Args :
        path (str) : Le chemin du fichier à vérifier.

    Returns :
        (bool) : Vrai si le chemin se trouve dans un répertoire synchronisé avec le cloud, sinon False.
    """
    path = os.path.abspath(path)
    log.debug(
        f"_isCloud : Vérification du chemin '{path}' pour les indicateurs de synchronisation cloud."
    )
    while True:
        for name in [".dropbox.cache", ".csync_journal.db"]:
            if os.path.exists(os.path.join(path, name)):
                log.debug(
                    f"_isCloud : Indicateur de synchronisation cloud trouvé : '{name}' dans '{path}'."
                )
                return True
        path, name = os.path.split(path)
        log.debug(
            f"_isCloud : Chemin actuel '{path}', nom de fichier vérifié '{name}'."
        )
        if name == "":
            log.info(
                "_isCloud : Aucun indicateur de synchronisation cloud trouvé dans les chemins parents."
            )
            return False
        log.debug(
            f"_isCloud : Aucun indicateur trouvé dans '{path}', remontant au parent..."
        )
        return False


class TaskCoachFilesystemNotifier(FilesystemNotifier):
    """
    Une classe de notification pour gérer les modifications de fichiers pour Task Coach.

    Basé sur FilesystemNotifier qui charge le notificateur selon le système
    (linux->inotify, win->win32, mac->notifeur) ou FileSystemPollerNotifier.
    """

    def __init__(self, taskFile):
        """
        Initialiser le notificateur avec une instance de TaskFile.

        Initialise un notificateur de changement de fichier spécifique à Task Coach,
        en liant un objet TaskFile à surveiller pour détecter les modifications sur le disque.

        Args :
            taskFile (TaskFile) : L'instance de TaskFile à notifier.

        Récupère les méthodes de FilesystemNotifier et surcharge la méthode onFileChanged.
        """
        # Définit l'objet taskFile comme attribut __taskFile de la classe
        self.__taskFile = taskFile
        # super(TaskCoachFilesystemNotifier, self).__init__()
        super().__init__()

    def onFileChanged(self):
        """
        Gérez les modifications de fichiers en notifiant l’instance TaskFile associée.
        """
        self.__taskFile.onFileChanged()
        log.info(
            # print(
            "TaskCoachFileSystemNotifier.onFileChanged : Modification détectée sur le fichier '%s'",
            self.__taskFile,
        )


class TaskCoachFilesystemPollerNotifier(FilesystemPollerNotifier):
    """
    Une classe de notification d'interrogation pour gérer les modifications de fichiers pour Task Coach.
    """

    def __init__(self, taskFile):
        """
        Initialiser le notificateur d'interrogation avec une instance de TaskFile.

        Initialise un notificateur de changement de fichier spécifique à Task Coach,
        en liant un objet TaskFile à surveiller pour détecter les modifications sur disque.

        Args :
            taskFile (TaskFile) : L'instance de TaskFile à notifier.
        """
        self.__taskFile = taskFile
        # super(TaskCoachFilesystemPollerNotifier, self).__init__()
        super().__init__()

    def onFileChanged(self):
        """
        Gérez les modifications de fichiers en notifiant l’instance TaskFile associée.
        """
        self.__taskFile.onFileChanged()
        log.info(
            "TaskCoachFileSystemPollerNotifier.onFileChanged : Modification détectée sur le fichier '%s'",
            self.__taskFile,
        )


class SafeWriteFile:
    """Publier uniquement un fichier complet, sur le même système de fichiers.

    Une classe pour écrire des fichiers en toute sécurité,
    en utilisant des fichiers temporaires pour éviter la perte de données.

    Methods :
        __init__ : Initialise le SafeWrite avec un nom de fichier,
                   son mode de lecture/écriture et son type d'encodage.
        write(bf) : Écrire les données bf dans le fichier __fd.
        prepare :
        abort :
        close : Fermer le fichier __fd et renommez le fichier temporaire en toute sécurité si nécessaire.
        __exit :
    """

    def __init__(self, filename):
        """
        Initialisez le SafeWriteFile avec un nom de fichier.

        Args :
            filename (str) : Le nom de fichier dans lequel écrire.
            mode (str) : Le mode d'ouverture du fichier (par défaut 'w' pour écriture en texte).
            encoding (str) : Le type d'encodage du fichier (par défaut 'utf-8').

        Attributes :
            name (str) : Le nom du fichier cible.
            mode (str) : Le mode d'ouverture du fichier (par défaut 'w' pour écriture en texte).
            _file (file object) : Le descripteur de fichier ouvert pour l'écriture.
             Le nom du fichier temporaire utilisé pour l'écriture sécurisée.
        """
        # Si le fichier est destiné à contenir du XML (qui est un format textuel),
        # il est généralement préférable de l'écrire en mode texte avec
        # un encodage spécifique comme UTF-8.
        # Si vous ouvrez le fichier en mode binaire pour l'écriture ('wb'),
        # vous devrez encoder explicitement la chaîne XML en bytes
        # avant de l'écrire (par exemple, tree.write(self.__fd, encoding="utf-8")
        # suivi d'un appel à .encode('utf-8') si tree.write attend un flux binaire).
        # Il faut que le fichier temporaire soit créé dans le même répertoire
        # que le fichier cible pour garantir que le renommage soit atomique et possible.
        self.name = os.path.realpath(filename)
        self.mode = "wb"
        self._file = tempfile.NamedTemporaryFile(
            dir=os.path.dirname(self.name), mode="wb", delete=False
        )

    def write(self, data):
        """
        Écrire les données dans le fichier.

        Args :
            data (str) : Les données à écrire.
        """
        return self._file.write(data)

    def __enter__(self):
        return self

    def prepare(self):
        """ """
        if not self._file.closed:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()

    def abort(self):
        """ Annulation et fermeture du fichier."""
        try:
            self._file.close()
        finally:
            with suppress(FileNotFoundError):
                os.unlink(self._file.name)

    def close(self):
        """
        Fermez le fichier et renommez le fichier temporaire en toute sécurité si nécessaire.
        """
        try:
            self.prepare()
            os.replace(self._file.name, self.name)
        except BaseException:
            self.abort()
            raise

    def __exit__(self, kind, value, traceback):
        if kind is None:
            self.close()
        else:
            self.abort()


def _digest(path):
    try:
        with open(path, "rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest()
    except FileNotFoundError:
        return None


class TaskFile(patterns.Observer):
    """
    Une classe pour gérer le fichier de tâches, y compris le chargement,
    l'enregistrement et la surveillance des modifications dont les fusions de fichiers.

    Structure du modèle dans TaskFile

    La classe TaskFile initialise plusieurs conteneurs de données dans son __init__ :
        - self.__tasks : Une instance de task.TaskList() qui contient la liste principale des tâches.
        - self.__categories : Une instance de category.CategoryList() pour les catégories.
        - self.__efforts : Une instance de effort.EffortList liée aux tâches.

    Ces conteneurs sont les points d'entrée principaux
    pour accéder aux données métier de l'application.

    Attributes :
        - __filename (str) : Le nom du fichier de tâches.
        - __lastFilename (str) : Le dernier nom de fichier utilisé pour le chargement ou la sauvegarde.
        - __needSave (bool) : Signale que la tâche a été modifiée et nécessite une sauvegarde.
        - __loading (bool) : Indique si le fichier est en cours de chargement, évitant des opérations concurrentes.
        - __tasks (task.TaskList) : La liste principale des tâches. *
        - __categories (category.CategoryList) : La liste des catégories. *
        - __notes (note.NoteContainer) : La liste des notes. *
        - __effort (effort.EffortList(self.tasks())) : La liste des efforts liés aux tâches. *
        - __guid (str) : Un identifiant unique pour cette instance de TaskFile.
        - __syncMLConfig (SyncMLConfigNode) : La configuration de synchronisation SyncML pour cette instance.
        - __monitor (ChangeMonitor) : Un moniteur de changements pour suivre les modifications des objets de domaine.
        - __changedOnDisk (bool) : Indique si le fichier a été modifié sur le disque.
        - __notifier (TaskCoachFilesystemNotifier ou TaskCoachFilesystemPollerNotifier) : Un notificateur pour surveiller les changements de fichiers sur le disque.
        - __saving (bool) : Indique si une opération de sauvegarde est en cours, évite les conflits de modification.

    Methods :
        - __init__ : Initialise les conteneurs de données et les mécanismes de surveillance.
        - __str__ : Retourne une représentation sous forme de chaîne du fichier de tâches (le nom du fichier).
        - __contains__ : Vérifie si un élément (tâche, note, catégorie ou effort) appartient à ce fichier de tâches.
        - monitor : Retourne l'instance ChangeMonitor.
        - categories : Obtenez l'instance CategoryList.
        - notes : Obtenez l'instance de NoteContainer.
        - tasks : Obtenez l'instance TaskList (Liste de tâches).
        - efforts : Obtenez l'instance EffortList (Liste des efforts).
        - syncMLConfig : Obtenez la configuration de synchronisation SyncMLConfigNode.
        - guid : Obtenez le GUID du fichier de tâches.
        - changes (dict) : Obtenez le dictionnaire de suivi des changements.
        - setSyncMLConfig : Définissez la configuration de synchronisation SyncMLConfigNode.
        - isEmpty (bool) : Vérifiez si le fichier de tâche est vide (aucune tâche, catégorie, note ou effort).
        - onDomainObjectAddedOrRemoved : Un gestionnaire d'événements pour les objets de domaine ajoutés ou supprimés, qui marque le fichier comme nécessitant une sauvegarde.
        - onTaskChanged : Un gestionnaire d'événements pour les modifications de tâches, qui marque le fichier comme nécessitant une sauvegarde.
        - onTaskChanged_Deprecated : Un gestionnaire d'événements obsolète pour les modifications de tâches, qui marque le fichier comme nécessitant une sauvegarde.
        - onEffortChanged_Deprecated : Un gestionnaire d'événements pour les modifications d'efforts, qui marque le fichier comme nécessitant une sauvegarde.
        - onCategoryChanged_Deprecated : Un gestionnaire d'événements obsolète pour les modifications de catégories, qui marque le fichier comme nécessitant une sauvegarde.
        - onCategoryChanged : Un gestionnaire d'événements pour les modifications de catégories, qui marque le fichier comme nécessitant une sauvegarde.
        - onNoteChanged_Deprecated : Un gestionnaire d'événements obsolète pour les modifications de notes, qui marque le fichier comme nécessitant une sauvegarde.
        - onNoteChanged : Un gestionnaire d'événements pour les modifications de notes, qui marque le fichier comme nécessitant une sauvegarde.
        - onAttachmentChanged : Un gestionnaire d'événements pour les modifications d'attachements, qui marque le fichier comme nécessitant une sauvegarde.
        - onAttachmentChanged_Deprecated : Gestionnaire obsolète pour les événements de modification des pièces jointes.
        - setFilename(filename) : Définissez le nom de fichier du fichier de tâche __filename avec filename.
        - filename() (str): Obtenez le nom de fichier du fichier de tâche __filename.
        - lastFilename() : Obtenez le dernier nom de fichier du fichier de tâche __lastFilename.
        - isDirty() : Retourner __needSave, si le fichier de tâche doit être enregistré.
        - needSave() : Vérifiez et retourner si le fichier de tâche doit être enregistré.
        - setNeedSave(*args, **kwargs) : Méthode de rappel pour marquer le fichier comme devant être sauvegardé.
        - markDirty(force) : Marquer le fichier de tâche comme sale (doit être enregistré).
        - markClean() : Marquez le fichier de tâches comme propre (n'ayant pas besoin d'être enregistré).
        - onFileChanged() : Gérer les modifications de fichiers.
        - changedOnDisk() : Retourner si le fichier de tâche a changé sur le disque.
        - clear(regenerate, event) : Effacer les données du fichier de tâches, en régénérant éventuellement la configuration GUID et SyncML.
        - close() : Fermez le fichier de tâches, en enregistrant toutes les modifications et en effaçant le contenu.
        - stop() : Arrêter le notificateur du système de fichiers.
        - _read(fd) : Lire le fichier de tâches à partir d'un descripteur de fichier fd.
        - _log_duplicate_ids(ids) : Journaliser les ID en double trouvés lors du chargement du fichier de tâches.
        - exists() : Vérifiez si le fichier de tâche existe.
        - _openForWrite(suffix) : Ouvrir le fichier de tâche en écriture et retourne un descripteur de fichier (l'instance SafeWriteFile).
        - _openForRead() : Ouvrez le fichier de tâche pour la lecture binaire et retourne un descripteur de fichier.
        - load(filename) : Chargez le fichier de tâche à partir du disque. Cette méthode lit un fichier XML contenant les tâches, catégories, notes, configurations SyncML et changements précédents. Elle initialise toutes les structures internes de l'objet TaskFile avec ces données. Si le fichier n'existe pas, elle initialise un fichier vide avec une configuration par défaut.
        - _save() : Enregistrez le fichier de tâches sur le disque dans le fichier .tsk.
        - save() : Sauvegarde le fichier TaskCoach sur le disque en ajoutant une protection pour empêcher l'écrasement accidentel d'un fichier contenant des données si le modèle courant est vide.
        - mergeDiskChanges() : Fusionner les modifications du disque avec le fichier de tâches actuel.
        - saveas(filename) : Enregistrer le fichier de tâche sous un nouveau nom de fichier filename.
        - merge(filename) : Fusionner un autre fichier de tâches filename avec celui-ci.
        - objectsToOverwrite(originalObjects, objectsToMerge) (list) : Récupère la liste des objets à écraser lors d'une fusion.
        - rememberCategoryLinks(categoryMap, categorizables) : Enregistrer la liste des categories des objets catégorisables categorizables dans la carte des catégories categoryMap.
        - restoreCategoryLinks(categoryMap) : Restaurer les liens de catégorie à partir de la carte de catégorie mémorisée.
        - beginSync() : Commencez une opération de synchronisation.
        - endSync() : Terminez une opération de synchronisation.
    """

    def __init__(self, *args, **kwargs):
        """
        Initialisez le fichier TaskFile contenant la liste de tâches.


        Chaque instance de TaskFile possède son propre registre de modifications
        (self.__changes), garantissant l'isolation des données,
        notamment lors des tests unitaires concurrents.

        Args :
            *args : arguments supplémentaires.
            **kwargs : arguments de mots clés supplémentaires.

        Attributes : (* les conteneurs de données)
            __filename (str) : Le nom de fichier de tâches.
            __lastFilename (str) : Le dernier nom de fichier utilisé pour le chargement ou la sauvegarde.
            __needSave (bool) : Signale que la tâche a été modifiée et nécessite une sauvegarde.
            __loading (bool) : Indique si le fichier est en cours de chargement, évitant des opérations concurrentes.
            __tasks (task.TaskList) : La liste principale des tâches. *
            __categories (category.CategoryList) : La liste des catégories. *
            __notes (note.NoteContainer) : La liste des notes. *
            __effort (effort.EffortList(self.tasks())) : Les listes des efforts des tâches. *
            __guid (str) : Un identifiant unique pour cette instance de TaskFile.
            __syncMLConfig (SyncMLConfigNode) : La configuration de synchronisation SyncML pour cette instance.
            __monitor (ChangeMonitor) : Un moniteur de changements pour suivre les modifications des objets de domaine.
            __changes (dict) : Le dictionnaire de suivi des changements.
            __changedOnDisk (bool) : Indique si le fichier a été modifié sur le disque.
            __notifier (TaskCoachFilesystemNotifier ou TaskCoachFilesystemPollerNotifier) : Un notificateur pour surveiller les changements de fichiers sur le disque.
            __saving (bool) : Indique si une opération de sauvegarde est en cours.
        """
        log.info(
            "Initialisation de TaskFile avec des arguments : %s, %s",
            args,
            kwargs,
        )
        poll = kwargs.pop("poll", False)
        super().__init__(*args, **kwargs)

        # Initialisez les variables d'instance avec des valeurs par défaut
        self._disk_digest = None
        self.__filename = self.__lastFilename = ""
        # log.info("TaskFile : self.__filename = self.__lastFilename = ''")
        self.__needSave = False
        self.__loading: bool = (
            False  # Indique si le fichier est en cours de chargement, évitant des opérations concurrentes.
        )
        # log.info("TaskFile : self.__needSave = self.__loading = False")
        self.__tasks = task.TaskList()  # La liste de tâches.
        # log.info(f"TaskFile : self.__tasks = {self.__tasks}")
        self.__categories = category.CategoryList()  # La liste des catégories.
        # log.info(f"TaskFile : self.__categories = {self.__categories}")
        self.__notes = note.NoteContainer()  # La liste des notes.
        # log.info(f"TaskFile : self.__notes = {self.__notes}")
        self.__efforts = effort.EffortList(
            self.tasks()
        )  # Les listes des efforts des tâches.
        # log.info(f"TaskFile : self.__efforts = {self.__efforts}")

        # log.info(f"TaskFile : self.__monitor = {self.__monitor}")
        # Identifiant du TaskFile (hérité de ObservableObject)
        # On s'assure d'avoir un GUID unique pour cette instance
        # self.__guid = generate()
        self.__guid = str(uuid.uuid4())
        # log.info(f"TaskFile : self.__guid = {self.__guid}")
        self.__syncMLConfig = createDefaultSyncConfig(self.__guid)
        # self.__syncMLConfig = (
        #     None  # SyncML removed - kept for file format compatibility
        # )
        # self.__monitor est une instance locale du ChangeMonitor
        # self.__monitor.guid() est l'identifiant du moniteur qui suit les changements.
        # self.__guid = self.__monitor.guid()
        # log.info(f"TaskFile : self.__syncMLConfig = {self.__syncMLConfig}")
        # self.__monitor = ChangeMonitor()
        # On initialise le moniteur avec ce GUID
        self.__monitor = ChangeMonitor(id_=self.__guid)
        # Le dictionnaire global changes : Il utilise ces GUID comme clés pour stocker les états de modification.
        # On utilise le dictionnaire local pour les besoins internes
        # de suivi des changements, mais il est important que le GUID
        # du moniteur soit enregistré dans ce dictionnaire global
        # pour que les changements soient correctement suivis
        # et que les notifications fonctionnent.
        self.__changes = (
            dict()
        )  # dictionnaire global qui stocke les changements par device/monitor
        # # CRUCIAL : On enregistre le moniteur dans le registre GLOBAL
        # # C'est ce registre que close() essaie de nettoyer.
        # self.__changes[self.__monitor.guid()] = self.__monitor
        # On enregistre le moniteur DANS le dictionnaire local
        self.__changes[self.__guid] = self.__monitor
        # changes[self.__guid] = self.__monitor
        # log.info(f"TaskFile : self.__changes = {self.__changes}")
        # self.__changes et self.__monitor sont maintenant liés par le GUID, ce qui permet de suivre les changements spécifiques à cette instance de TaskFile.
        # Ils sont SYNCHRONISÉS lors de la sauvegarde via mergeDiskChanges()
        self.__changedOnDisk = False
        # if kwargs.pop("poll", True):
        self.__stopped = False
        self.__notification_queue = None
        self.__file_epoch = 0
        self.__saving = False

        for collection in [self.__tasks, self.__categories, self.__notes]:
            self.__monitor.monitorCollection(collection)
        for domainClass in [
            task.Task,
            category.Category,
            note.Note,
            effort.Effort,
            attachment.FileAttachment,
            attachment.URIAttachment,
            attachment.MailAttachment,
        ]:
            self.__monitor.monitorClass(domainClass)

        # Register for tasks, categories, efforts and notes being changed so we
        # can monitor when the task file needs saving (i.e. is 'dirty'):
        for container in self.tasks(), self.categories(), self.notes():
            for eventType in container.modificationEventTypes():
                self.registerObserver(
                    self.onDomainObjectAddedOrRemoved,
                    eventType,
                    eventSource=container,
                )

        for eventType in (
            base.Object.markDeletedEventType(),
            base.Object.markNotDeletedEventType(),
        ):
            self.registerObserver(self.onDomainObjectAddedOrRemoved, eventType)

        for eventType in task.Task.modificationEventTypes():
            if not eventType.startswith("pubsub"):
                self.registerObserver(self.onTaskChanged_Deprecated, eventType)
        pub.subscribe(self.onTaskChanged, "pubsub.task")
        # Il y a 3 handlers différents pour les efforts, les notes et les catégories, car ils sont traités différemment dans le code de sauvegarde (efforts liés aux tâches, notes liées aux tâches, catégories liées à des objets catégorisables).
        # On s'abonne aussi explicitement aux types d'événements définis par la classe Task pour être robuste face à des versions différentes de pubsub ou des conventions de nommage.
        # Ecouter tous les événements de modification d'Effort (couleur, description, start, stop, etc.)

        # ✅ registerObserver avec le handler renommé
        for eventType in effort.Effort.modificationEventTypes():
            self.registerObserver(self.onEffortChanged_Deprecated, eventType)
        # Pour écouter les événements pubsub des efforts (start, stop, etc.)
        # pub.subscribe(self.onEffortChanged_Deprecated, "pubsub.effort")
        # ✅ pub.subscribe avec le nouveau handler
        pub.subscribe(self.onEffortChanged, "pubsub.effort")
        pub.subscribe(
            self.onEffortTaskChanged, effort.Effort.taskChangedEventType()
        )
        for eventType in note.Note.modificationEventTypes():
            if not eventType.startswith("pubsub"):
                self.registerObserver(self.onNoteChanged_Deprecated, eventType)
        pub.subscribe(self.onNoteChanged, "pubsub.note")
        for eventType in category.Category.modificationEventTypes():
            if not eventType.startswith("pubsub"):
                self.registerObserver(
                    self.onCategoryChanged_Deprecated, eventType
                )
        pub.subscribe(self.onCategoryChanged, "pubsub.category")
        for eventType in (
            attachment.FileAttachment.modificationEventTypes()
            + attachment.URIAttachment.modificationEventTypes()
            + attachment.MailAttachment.modificationEventTypes()
        ):
            if not eventType.startswith("pubsub"):
                self.registerObserver(
                    self.onAttachmentChanged_Deprecated, eventType
                )
        pub.subscribe(self.onAttachmentChanged, "pubsub.attachment")
        # Branchement obligatoire pour que needSave() fonctionne correctement, même si les événements de modification de pièce jointe ne sont pas utilisés pour marquer le fichier comme sale.
        # On écoute quand une note est ajoutée à une tâche
        pub.subscribe(self.setNeedSave, "task.notes.added")
        # On écoute aussi les autres changements importants
        pub.subscribe(self.setNeedSave, "task.notes.removed")
        pub.subscribe(self.setNeedSave, "task.notes.modified")
        pub.subscribe(self.setNeedSave, "note.added")
        pub.subscribe(self.setNeedSave, "note.modified")
        # Pour être complet, on peut ajouter les tâches et catégories
        pub.subscribe(self.setNeedSave, "task.added")
        pub.subscribe(self.setNeedSave, "task.modified")
        # AJOUTE CECI pour les efforts :
        pub.subscribe(self.setNeedSave, "effort.start.changed")
        pub.subscribe(self.setNeedSave, "effort.stop.changed")
        pub.subscribe(self.setNeedSave, "effort.duration.changed")
        pub.subscribe(self.setNeedSave, "task.efforts.added")
        pub.subscribe(self.setNeedSave, "task.efforts.removed")
        pub.subscribe(self.setNeedSave, "task.efforts.modified")
        # Pour les dates de l'effort
        pub.subscribe(self.setNeedSave, "pubsub.effort.start")
        # ou
        # pub.subscribe(self.setNeedSave, effort.Effort.startChangedEventType())
        pub.subscribe(self.setNeedSave, "pubsub.effort.stop")
        # pub.subscribe(self.setNeedSave, effort.Effort.stopChangedEventType())
        # Pour le changement de tâche parente de l'effort
        pub.subscribe(self.setNeedSave, "pubsub.effort.task")
        # On s'abonne aussi explicitement aux types d'événements définis
        # par les classes Effort/Task pour être robuste face à des versions
        # différentes de pubsub ou des conventions de nommage.
        # jouter 9 lignes pour écouter les événements d'ajout/suppression d'attachments :
        pub.subscribe(self.setNeedSave, "task.attachments.added")
        pub.subscribe(self.setNeedSave, "task.attachments.removed")
        pub.subscribe(self.setNeedSave, "task.attachments.modified")
        pub.subscribe(self.setNeedSave, "note.attachments.added")
        pub.subscribe(self.setNeedSave, "note.attachments.removed")
        pub.subscribe(self.setNeedSave, "note.attachments.modified")
        pub.subscribe(self.setNeedSave, "category.attachments.added")
        pub.subscribe(self.setNeedSave, "category.attachments.removed")
        pub.subscribe(self.setNeedSave, "category.attachments.modified")
        try:
            pub.subscribe(
                self.setNeedSave, effort.Effort.taskChangedEventType()
            )
        except Exception:
            # ignore if effort not available or event type not defined
            pass
        try:
            pub.subscribe(
                self.setNeedSave, task.Task.effortsChangedEventType()
            )
        except Exception:
            pass

        log.info(
            f"TaskFile.__init__ : TaskFile initialisé avec filename='{self.__filename}', guid='{self.__guid}' et syncMLConfig='{self.__syncMLConfig}'."
        )
        log.info("TaskFile.__init__ : Tâche de base initialisée : %s", self)
        # log.info("TaskFile : Tâches initiales : %s", self.tasks())
        log.info("TaskFile.__init__ : Tâches initiales : %s", self.__tasks)
        log.info(
            "TaskFile.__init__ : Catégories initiales : %s", self.__categories
        )
        # log.info("TaskFile : Notes initiales : %s", self.notes())
        log.info("TaskFile.__init__ : Notes initiales : %s", self.__notes)
        log.info("TaskFile.__init__ : Efforts initiaux : %s", self.__efforts)
        log.info("TaskFile initialisé !")

        # Démarrer seulement après l’initialisation des observateurs.
        if poll:
            self.__notifier = TaskCoachFilesystemPollerNotifier(self)
        else:
            self.__notifier = TaskCoachFilesystemNotifier(self)

    def __str__(self):
        """Retourne une représentation sous forme de chaîne du fichier de tâches (le nom du fichier)."""
        # return self.filename()
        return str(self.filename())

    def __contains__(self, item):
        """
        Vérifie si un objet appartient au TaskFile.

        Vérifie si un élément (tâche, note, catégorie ou effort) appartient à ce fichier de tâches.

        Args :
            item : L’objet à rechercher dans le fichier de tâches.

        Returns :
            (bool) : True si l’objet appartient à l’une des collections du fichier de tâches, sinon False.
        """

        # return (
        #     item in self.tasks()
        #     or item in self.notes()
        #     or item in self.categories()
        #     or item in self.efforts()
        # )
        if item in self.__tasks:
            return True

        if item in self.__categories:
            return True

        if item in self.__notes:
            return True

        try:
            if item in self.__efforts:
                return True
        except Exception:
            pass

        return False

    # SURTOUT ne jamais supprimer le monitor lui-même :
    # self.__monitor = None
    # sinon les callbacks PubSub continuent d'exister
    # mais pointent vers un objet cassé.
    #
    # Il faut seulement RESET le monitor.
    def monitor(self):
        """
        Obtenez l'instance ChangeMonitor.

        Returns :
            ChangeMonitor : L'instance ChangeMonitor.
        """
        return self.__monitor

    def categories(self):
        """
        Obtenez l'instance CategoryList.

        Returns :
            CategoryList : l'instance CategoryList.
        """
        return self.__categories

    def notes(self):
        """
        Obtenez l'instance de NoteContainer.

        Returns :
            NoteContainer : l'instance de NoteContainer.
        """
        return self.__notes

    def tasks(self):
        """
        Obtenez l'instance TaskList (Liste de tâches).

        Returns :
            TaskList : L'instance TaskList. La liste de tâches.
        """
        return self.__tasks

    def efforts(self):
        """
        Obtenez l'instance EffortList. (Liste des efforts)

        Returns :
            EffortList : L'instance EffortList. La liste des efforts.
        """
        return self.__efforts

    def syncMLConfig(self):
        """
        Obtenez la configuration SyncML.

        Returns :
            SyncMLConfig : la configuration SyncML.
        """
        return self.__syncMLConfig

    def guid(self):
        """
        Obtenez le GUID du fichier de tâches.

        Returns :
            str : Le GUID du fichier de tâches.
        """
        return self.__guid

    def changes(self):
        """
        Récupère le dictionnaire des modifications.

        Returns :
            (dict) : Le dictionnaire des modifications.
        """
        return self.__changes

    def setSyncMLConfig(self, config):
        """
        Définissez la configuration SyncML et marquez le fichier de tâches comme sale.

        Args :
            config (SyncMLConfig) : La configuration SyncML.
        """
        self.__syncMLConfig = config
        self.markDirty()

    def isEmpty(self):
        """
        Vérifiez si le fichier de tâche est vide.

        Returns :
            bool : True si le fichier de tâche est vide, False sinon.
        """
        return (
            0
            == len(self.categories())
            == len(self.tasks())
            == len(self.notes())
        )

    # # Ils doivent TOUS appeler self.setNeedSave().
    # Il y a onTaskChanged, onEffortChanged, onEffortTaskChanged,
    # onCategoryChanged, onNoteChanged, onAttachmentChanged, onDomainObjectChanged.
    def onDomainObjectAddedOrRemoved(self, event):  # pylint: disable=W0613
        """
        Gérer les événements ajoutés ou supprimés des objets de domaine.

        Args :
            event (Event) : L'événement.
        """
        # TODO : à revoir !
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        self.markDirty()
        self.setNeedSave()

    def onTaskChanged(self, newValue, sender):
        """
        Gestionnaire des modifications de tâche.

        Listener pour Gérer les événements modifiés par la tâche.

        Utilisé avec pubsub pour recevoir les messages.

        Args :
            newValue : La nouvelle valeur.
            sender (task) : La tâche qui a changé (l'expéditeur).
        """
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        if sender in self.tasks():
            self.markDirty()
        self.setNeedSave()

    def onTaskChanged_Deprecated(self, event):
        """
        Gérer les événements de modification de tâche obsolète.

        Args :
            event (Event) : L'événement.
        """
        if self.__loading:
            self.setNeedSave()
            return
        changedTasks = [
            changedTask
            for changedTask in event.sources()
            if changedTask in self.tasks()
        ]
        if changedTasks:
            self.markDirty()
            for changedTask in changedTasks:
                changedTask.markDirty()
        self.setNeedSave()

    # Pour les événements de modification d'effort, nous devons être plus prudents car un effort peut être lié à une tâche qui n'est pas dans ce fichier de tâches, ou il peut être lié à une tâche qui est dans ce fichier de tâches. Nous devons vérifier les deux cas.
    # Pour registerObserver(ancien), nous devons nous assurer que nous écoutons les événements de modification d'effort pour tous les efforts, pas seulement ceux qui sont actuellement liés à des tâches dans ce fichier de tâches, car un effort peut être créé ou modifié avant d'être lié à une tâche.
    def onEffortChanged_Deprecated(self, event):
        """
        Gérer les événements modifiés par l'effort.

        Args :
            event (Event) : L'événement.
        """
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: event=%s" % event
        )  # Debug print
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: event.values()=%s"
            % list(event.values())
        )  # Debug print
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: event.sourcesAndValuesByType()=%s"
            % list(event.sourcesAndValuesByType().items())
        )  # Debug print
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: event.sources()=%s"
            % list(event.sources())
        )  # Debug print
        # Avoid indexing into a set returned by event.sources()
        first_source = next(iter(event.sources()), None)
        log.debug(
            # "ChangeMonitor.onChildRemoved: event.values(source=event.sources()[0])=%s"
            # % list(event.values(source=event.sources()[0]))
            "ChangeMonitor.onEffortChanged_Deprecated: event.values(source=first_source)=%s"
            % list(event.values(source=first_source))
        )  # Debug print
        log.info(
            "ChangeMonitor.onEffortChanged_Deprecated: repr(self.__changes)=%s"
            % repr(self.__changes)
        )  # Debug print
        if self.__loading or self.__saving:
            log.debug(
                "ChangeMonitor.onEffortChanged_Deprecated: Ignoring event because loading or saving is in progress."
            )  # Debug print
            self.setNeedSave()
            return
        changedEfforts = [
            changedEffort
            for changedEffort in event.sources()
            if changedEffort.task() in self.tasks()
        ]
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: changedEfforts=%s"
            % changedEfforts
        )  # Debug print
        if changedEfforts:
            self.markDirty()
            for changedEffort in changedEfforts:
                changedEffort.markDirty()
        self.setNeedSave()
        log.debug(
            "ChangeMonitor.onEffortChanged_Deprecated: Finished processing event !"
        )  # Debug print

    # Pour pub.subscribe(nouveau), nous devons nous assurer que nous écoutons les événements de modification d'effort pour tous les efforts, pas seulement ceux qui sont actuellement liés à des tâches dans ce fichier de tâches, car un effort peut être créé ou modifié avant d'être lié à une tâche. Cependant, pour éviter de marquer le fichier comme sale pour des efforts qui ne sont pas liés à des tâches dans ce fichier de tâches, nous devons vérifier si l'effort modifié est lié à une tâche dans ce fichier de tâches avant de marquer le fichier comme sale.
    # def onEffortChanged(self, newValue, sender):
    def onEffortChanged(self, **kwargs):
        """
        Gère le changement de tâche d'un effort via PyPubSub.

        Cette méthode est appelée lorsque l'effort change de tâche
        associée.

        Args:
            newValue: Nouvelle tâche associée à l'effort.
            sender: Instance Effort ayant changé.
        """
        # Ignore les notifications pendant chargement/sauvegarde
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        sender = kwargs.get("sender")  # Peut être None !
        if sender:
            if sender.task() in self.tasks():
                # Marque le fichier comme modifié
                self.markDirty()
        else:
            # taskChangedEventType() ne passe pas de sender
            self.markDirty()
        self.setNeedSave()

    def onEffortTaskChanged(self, *args, **kwargs):
        """
        Gestionnaire du changement de tâche d'un effort.

        Réagit au changement de tâche d'un effort.

        Args:
            kwargs : Arguments envoyés par PubSub.
        """
        # Ignore les notifications pendant chargement/sauvegarde
        if self.__loading or self.__saving:
            self.setNeedSave()
            return

        # Marque le fichier comme modifié
        self.markDirty()
        self.setNeedSave()

    def onCategoryChanged_Deprecated(self, event):
        """
        Gérer les événements de modification de catégorie obsolète.

        Args :
            event (Event) : L'événement.
        """
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        changedCategories = [
            changedCategory
            for changedCategory in event.sources()
            if changedCategory in self.categories()
        ]
        if changedCategories:
            self.markDirty()
            # Marquer comme sales tous les éléments catégorisables appartenant à la catégorie modifiée ;
            # ceci est nécessaire car dans le monde SyncML/vcard, les catégories ne sont pas
            # des objets de première classe. Au lieu de cela, chaque tâche/contact/etc a une propriété
            # catégories qui est une liste de noms de catégorie
            # séparés par des virgules. Ainsi, lorsqu'un nom de catégorie change, chaque
            # catégorisable associé change.
            for changedCategory in changedCategories:
                for categorizable in changedCategory.categorizables():
                    categorizable.markDirty()
        self.setNeedSave()

    def onCategoryChanged(self, newValue, sender):
        """
        Gérer les événements de modification de catégorie.

        Args :
            newValue : la nouvelle valeur.
            sender (Category) : la catégorie qui a changé.
        """
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        changedCategories = [
            changedCategory
            for changedCategory in [sender]
            if changedCategory in self.categories()
        ]
        if changedCategories:
            self.markDirty()
            # Marquer comme sales tous les éléments catégorisables appartenant à la catégorie modifiée ;
            # ceci est nécessaire car dans le monde SyncML/vcard, les catégories ne sont pas
            # des objets de première classe. Au lieu de cela, chaque tâche/contact/etc a une propriété
            # catégories qui est une liste de noms de catégorie
            # séparés par des virgules. Ainsi, lorsqu'un nom de catégorie change, chaque
            # catégorisable associé change.
            for changedCategory in changedCategories:
                for categorizable in changedCategory.categorizables():
                    categorizable.markDirty()
        self.setNeedSave()

    def onNoteChanged_Deprecated(self, event):
        """
        Gérer les événements de modification de note obsolètes.

        Args :
            event (Event) : L'événement.
        """
        if self.__loading:
            self.setNeedSave()
            return
        # A note may be in self.notes() or it may be a note of another
        # domain object.
        self.markDirty()
        for changedNote in event.sources():
            changedNote.markDirty()
        self.setNeedSave()

    def onNoteChanged(self, newValue, sender):
        """
        Gérer les événements de modification de note.

        Args :
            newValue : la nouvelle valeur.
            sender (Note) : la note qui a changé.
        """
        if self.__loading:
            self.setNeedSave()
            return
        # A note may be in self.notes() or it may be a note of another
        # domain object.
        self.markDirty()
        sender.markDirty()
        self.setNeedSave()

    def onAttachmentChanged(self, newValue, sender):
        """
        Gérer les événements de modification de la pièce jointe.

        Args :
            newValue : la nouvelle valeur.
            sender (Attachment) : la pièce jointe qui a changé.
        """
        if self.__loading or self.__saving:
            self.setNeedSave()
            return
        # Les pièces jointes ne connaissent pas leur propriétaire, nous ne pouvons donc pas vérifier si la pièce jointe
        # se trouve réellement dans le fichier de tâches. Nous supposons que ce soit le cas.
        self.markDirty()
        self.setNeedSave()

    def onAttachmentChanged_Deprecated(self, event):
        """
        Gérer les événements de modification des pièces jointes obsolètes.

        Args :
            event (Event) : L'événement.
        """
        if self.__loading:
            self.setNeedSave()
            return
        # Les pièces jointes ne connaissent pas leur propriétaire, nous ne pouvons donc pas vérifier si la pièce jointe
        # se trouve réellement dans le fichier de tâches. Supposons que ce soit le cas.
        self.markDirty()
        for changedAttachment in event.sources():
            changedAttachment.markDirty()
        self.setNeedSave()

    #
    def setFilename(self, filename):
        """
        Définissez le nom de fichier du fichier de tâche.

        Args :
            filename (str) : Le nom de fichier à définir.
        """
        if filename == self.__filename:
            # if filename == self.filename():
            return

        # self.__lastFilename = filename or self.__filename
        # # self.__lastFilename = filename or self.filename()
        if filename != "":
            self.__lastFilename = filename
        elif self.__filename != "":
            self.__lastFilename = self.__filename
        self.__filename = filename
        self.__notifier.setFilename(filename)
        self.__file_epoch += 1
        pub.sendMessage("taskfile.filenameChanged", filename=filename)
        log.info(
            # print(
            f"TaskFile.setFilename : Nom de fichier défini sur : {filename}, lastFilename={self.__lastFilename} !"
        )

    def filename(self):
        """
        Obtenez le nom de fichier du fichier de tâche.

        Returns :
            (str) : Le nom de fichier du fichier de tâche.
        """
        # log.debug("TaskFile.filename : Retourne le nom de fichier courant : %s appelé par %s", self.__filename, self)  # Crée une boucle infini !!! Ne pas utiliser !!!
        return self.__filename

    def lastFilename(self):
        """
        Obtenez le dernier nom de fichier du fichier de tâche.

        Returns :
            (str) : Le dernier nom de fichier du fichier de tâche.
        """
        return self.__lastFilename

    # TODO : A nettoyer, risques de doublons entre isDirty() et needSave() !
    def isDirty(self):
        """
        Retourner __needSave, si le fichier de tâche doit être enregistré.

        Returns :
            (bool) : True si le fichier de tâche doit être enregistré, False sinon.
        """
        log.debug("Vérification de l'état 'dirty' : %s", self.__needSave)

        return self.__needSave

    # Diagnostic logique :
    #   TaskFile.needSave() combine deux choses :
    #       le flag booléen __needSave (mis à True par certains listeners),
    #       ET l'existence de changements enregistrés par le ChangeMonitor local : code initialement faisait monitor_has_changes = any(self.__monitor.allChanges().values()).
    #   Donc pour que needSave() soit True il faut soit __needSave == True, soit que self.__monitor.allChanges() contienne au moins un ensemble non vide.
    #   Lors de l'ajout d'un enfant, le moniteur doit normalement :
    #       recevoir l'événement d'ajout (registered pour addChildEventType()),
    #       dans onChildAdded appeler _objectsAdded(event) puis ajouter "parent" dans l'ensemble de changement pour les enfants concernés.
    #   Si monitor_has_changes reste False, cela signifie que, dans ton run, le monitor n'a pas enregistré de changement ou que le changement est dans une structure différente (par ex. dans le dictionnaire global TaskFile.__changes mais pas dans le ChangeMonitor._changes local).

    # J'ai proposé et appliqué un correctif conservatif dans TaskFile.needSave() (fichier modifié : taskfile.py) : en plus de vérifier self.__monitor.allChanges(), la méthode examine maintenant aussi (en fallback) le dictionnaire self.__changes (le registre global qui peut contenir des mappings provenant d'autres moniteurs ou du disque) pour détecter si quelque chose de non vide y est enregistré. Le but est d'éviter l'échec du test si les changements sont présents ailleurs que dans le moniteur local.
    # Le patch est prudent : il essaie de détecter plusieurs formats possibles (valeurs dict, objets ayant allChanges(), ou autres truthy). Il ignore les erreurs d'introspection et continue.
    def needSave(self):
        """
        Indique si le fichier doit être sauvegardé.

        Vérifier et retourner si le fichier de tâche doit être enregistré.

        Returns :
            bool : True si le fichier de tâche doit être enregistré, si des changements existent. False sinon.
        """
        # print(
        #     f"TaskFile.needSave : Retourne __loading={self.__loading} et __needSave={self.__needSave}."
        # )
        # On vérifie le drapeau manuel ET le moniteur local pour déterminer si une sauvegarde est nécessaire.
        # Si le flag direct indique une modification
        if self.__needSave:
            return True
        # Vérifie aussi le ChangeMonitor
        # ChangeMonitor.getChanges(obj) nécessite un argument obj. Ce qui intéresse
        # ici, c'est simplement de savoir si le moniteur contient des changements
        # non vides. Utilisons allChanges() et testons s'il existe au moins un
        # ensemble de changements truthy.
        # # # monitor_has_changes = any(self.__monitor.allChanges().values())  # souci ici : allChanges() retourne un dict de type {id: changeset}, et on veut savoir si au moins un changeset est non vide. Donc on doit faire any(changeset for changeset in self.__monitor.allChanges().values()) ou any(self.__monitor.allChanges().values()) si les changesets sont eux-mêmes des structures qui évaluent à False quand elles sont vides.
        # # monitor_has_changes = any(
        # #     changeset for changeset in self.__monitor.allChanges().values()
        # # )
        # monitor_has_changes = any(
        #     self.__monitor.allChanges()
        # )  # Fonctionne TODO : vérifier que les changesets vides sont bien évalués à False, sinon faire any(changeset for changeset in self.__monitor.allChanges().values()).
        # Vérifie aussi le ChangeMonitor
        try:
            changes = self.__monitor.allChanges()

            # allChanges() retourne généralement un dict
            if changes:
                return any(bool(value) for value in changes.values())

        except Exception as e:
            log.error(
                "TaskFile.needSave : erreur lors de la lecture du monitor : %s",
                e,
                exc_info=True,
            )

        # # print(
        # #     f"TaskFile.needSave : monitor_has_changes={monitor_has_changes} (self.__monitor.allChanges()={self.__monitor.allChanges()})"
        # # )  # Debug print
        # # Ajout d'un log détaillé pour aider à comprendre pourquoi needSave() retourne ce qu'elle retourne, en particulier dans les cas où les changements sont détectés ou pas.
        # log.debug(
        #     f"TaskFile.needSave : Détection des changements: "
        #     f"__needSave={self.__needSave}, "
        #     f"monitor_has_changes={monitor_has_changes}, "
        #     f"allChanges={list(self.__monitor.allChanges().keys())}"
        # )

        # # Ajout d'un fallback qui inspecte aussi le dictionnaire global
        # # self.__changes si le moniteur local ne rapporte rien.
        # # (objectif : mieux détecter des cas où les changements
        # # sont enregistrés ailleurs)
        # # Fallback: the global __changes dict may contain change-registries
        # # coming from other monitors (or from disk). Be robust and also
        # # consider those when deciding whether we need to save. This handles
        # # cases where the local monitor didn't record changes (for example
        # # due to an edge-case in event propagation) but the global changes
        # # structure does contain non-empty change sets.
        # # Si monitor_has_changes est déjà True, pas besoin de faire le fallback. Sinon, on inspecte self.__changes.
        # if not monitor_has_changes and hasattr(self, "_TaskFile__changes"):
        #     for val in list(self.__changes.values()):
        #         # On essaie d'introspecter la valeur pour voir
        #         # si elle contient des changements non vides.
        #         # On considère plusieurs formats possibles :
        #         #   un dict de changements,
        #         #   un objet ayant une méthode allChanges(),
        #         #   ou toute autre valeur truthy.
        #         # Si on trouve quelque chose qui indique des changements,
        #         # on marque monitor_has_changes comme True et on arrête.
        #         try:
        #             # dict-like mapping of id -> changeset
        #             if isinstance(val, dict):
        #                 if any(val.values()):
        #                     monitor_has_changes = True
        #                     break
        #             # ChangeMonitor-like object
        #             elif hasattr(val, "allChanges"):
        #                 try:
        #                     if any(val.allChanges().values()):
        #                         monitor_has_changes = True
        #                         break
        #                 except Exception:
        #                     pass
        #             # other truthy value
        #             else:
        #                 if val:
        #                     monitor_has_changes = True
        #                     break
        #         except Exception:
        #             # Be conservative: if introspection fails, ignore and
        #             # continue checking other entries.
        #             continue
        # # print(
        # #     f"TaskFile.needSave : Retourne not __loading={self.__loading} ou __saving={self.__saving} et __needSave={self.__needSave} ou monitor_has_changes={monitor_has_changes}."
        # # )
        # # # return (
        # # #         not(self.__loading or self.__saving) and self.__needSave
        # # # ) or monitor_has_changes
        # # return (not self.__loading or not self.__saving) and (
        # #     self.__needSave or monitor_has_changes
        # # )
        # result = (not self.__loading or not self.__saving) and (
        #     self.__needSave or monitor_has_changes
        # )
        # log.debug(
        #     f"TaskFile.needSave : Retourne {result} "
        #     f"(__loading={self.__loading}, __saving={self.__saving}, "
        #     f"__needSave={self.__needSave}, monitor_has_changes={monitor_has_changes})"
        # )
        # return result
        return False
        # # Au lieu de chercher dans le "changes" global :
        # # On regarde si notre moniteur local a enregistré des modifications
        # # return self.__monitor.hasChanges() or self.__needSave

    def setNeedSave(self, *args, **kwargs):
        """Méthode de rappel pour marquer le fichier comme devant être sauvegardé.

        Callback utilisé par les événements de domaine.
        """
        # Ajout d'un log explicite pour faciliter le débogage des tests qui
        # vérifient si les changements d'effort (par ex. changement de tâche)
        # sont bien détectés et marquent le TaskFile comme devant être sauvegardé.
        log.debug(
            f"TaskFile.setNeedSave : appelé avec args={args} kwargs={kwargs} | __loading={self.__loading} __needSave={self.__needSave}"
        )
        # if (
        #     not self.__loading
        # ):  # On ne veut pas passer à True pendant le chargement
        if self.__loading:
            return
        # self.__needSave = True
        self.markDirty()
        log.debug(
            f"TaskFile.setNeedSave : Valeurs en Sortie : __loading={self.__loading} et __needSave={self.__needSave}."
        )

    def markDirty(self, force=False):
        """
        Marquer le fichier de tâche comme sale (doit être enregistré).

        Args :
            force (bool) : (optional) S'il faut forcer le marquage comme sale. La valeur par défaut est False.
        """

        if force or not self.__needSave:
            self.__needSave = True
            pub.sendMessage("taskfile.dirty", taskFile=self)
            log.debug("Modification détectée, état 'dirty' mis à jour à True")
            log.debug(f"Le fichier {self} est marqué comme modifié")

    def markClean(self):
        """
        Marquez le fichier de tâches comme propre (n'ayant pas besoin d'être enregistré).
        """
        # if self.__needSave:
        log.info(
            "TaskFile.markClean : Marque le fichier de tâches comme propre (n'ayant pas besoin d'être enregistré)."
        )
        self.__needSave = False
        pub.sendMessage("taskfile.clean", taskFile=self)

    def clearChangeMonitor(self):
        """
        Vider le ChangeMonitor après une sauvegarde réussie.

        Cette méthode synchronise le drapeau __needSave avec l'état réel du ChangeMonitor.
        Elle doit être appelée à la fin de _save() pour éviter une boucle infinie de
        sauvegarde où needSave() retournerait toujours True en détectant les anciens
        changements dans le moniteur.

        Cette méthode synchronise l'état du ChangeMonitor avec __needSave.
        Après une sauvegarde réussie, le moniteur doit être réinitialisé
        pour que needSave() retourne False correctement.

        Le problème :
        - _save() met __needSave à False ✅
        - Mais ne vide jamais le ChangeMonitor 🔴
        - Donc needSave() voit toujours des changements et retourne True 🔁
        - Boucle infinie !

        La solution :
        - Après sauvegarde réussie, vider aussi le ChangeMonitor
        - needSave() retournera False correctement
        - Cycle de sauvegarde normal
        """
        if not self.__needSave:  # Seulement si sauvegarde réussie
            log.debug(
                "TaskFile.clearChangeMonitor : Vide le ChangeMonitor après sauvegarde"
            )

            try:
                # Après une sauvegarde réussie, ne pas complètement réinitialiser
                # le moniteur (reset()), car cela supprime toutes les entrées
                # et fait que getChanges(obj) renvoie None. Les tests attendent
                # que, après une sauvegarde, les objets connus restent présents
                # dans le registre avec un ensemble vide de changements.
                # Donc, utiliser resetAllChanges() qui met les ensembles de
                # changements existants à set() tout en conservant les clés
                # (sauf pour les objets marqués __del__ qui sont supprimés).
                if hasattr(self.__monitor, "resetAllChanges"):
                    self.__monitor.resetAllChanges()
                    log.debug(
                        "TaskFile.clearChangeMonitor : resetAllChanges() appelé"
                    )
                else:
                    # # Fallback raisonnable si l'implémentation du moniteur
                    # # ne fournit pas resetAllChanges(). Dans ce cas, on
                    # # appelle reset() comme auparavant.
                    # self.__monitor.reset()
                    self.__monitor.empty()
                    log.debug("TaskFile.clearChangeMonitor : reset() appelé")
            except Exception as e:
                log.error(
                    f"TaskFile.clearChangeMonitor : Erreur lors du vidage du moniteur: {e}",
                    exc_info=True,
                )
        # Pourquoi pas nettoyer self.__changes ?
        # Parce que :
        #   Persiste entre les sessions - Contient l'historique
        #   Fusionné au chargement - Via mergeDiskChanges()
        #   Multi-device - Peut contenir des changements d'autres devices
        #   Sûr - Si on le nettoie par erreur, les données sur disque sont toujours là
        #   Non-problématique - Il n'affecte pas needSave() directement

    def setNotificationQueue(self, events):
        """Utilise la file déjà consommée par TkinterApplication._poll."""
        self.__notification_queue = events

    def onFileChanged(self):
        """Aucun appel Tk depuis le thread de surveillance."""
        if self.__saving or self.__loading or self.__stopped:
            return
        epoch = self.__file_epoch
        events = self.__notification_queue
        if events is not None:
            events.put((self._publish_disk_change, (epoch,)))
        elif GUI_NAME == "wx":
            import wx
            wx.CallAfter(self._publish_disk_change, epoch)
        elif GUI_NAME == "tk":
            self._publish_disk_change(epoch)

    def _publish_disk_change(self, epoch):
        if not self.__stopped and epoch == self.__file_epoch and not self.__saving:
            self.__changedOnDisk = True
            pub.sendMessage("taskfile.changed", taskFile=self)

    def changedOnDisk(self):
        """
        Retourner si le fichier de tâche a changé sur le disque.

        Returns :
            bool : True si le fichier de tâche a changé sur le disque, False sinon.
        """
        return self.__changedOnDisk

    @patterns.eventSource
    def clear(self, regenerate=True, event=None):
        """
        Effacez le fichier de tâches, en régénérant éventuellement la configuration GUID et SyncML.

        Args :
            regenerate (bool, optional) : s'il faut régénérer la configuration GUID et SyncML. La valeur par défaut est True.
            event (Event, optional) : L'événement. La valeur par défaut est Aucun.
        """
        log.info(
            f"taskFile.clear : Appelé : Effacement du contenu du fichier de tâches {self}(clear)"
        )
        # Le problème vient du fait que TaskFile.load() appelle self.clear(). TaskFile.load() envoie un message taskfile.aboutToRead qui fige ("freeze") l'interface (le Viewer) pour éviter les mises à jour pendant le chargement. Cependant, self.clear() envoie ensuite taskfile.aboutToClear (qui fige à nouveau, compteur=2) puis taskfile.justCleared (qui dégèle, compteur=1).
        # Si le Viewer rate le message aboutToClear (ou s'il n'y est pas abonné correctement), mais reçoit justCleared, il va décrémenter son compteur de gel. Si le compteur tombe à 0 alors que le chargement n'est pas fini, le Viewer se rafraîchit et affiche des données incomplètes, ce qui ralentit tout et provoque cet effet "d'interception".
        # Pour corriger cela, nous devons empêcher clear() d'envoyer ses messages de notification si nous sommes déjà en train de charger un fichier (self.__loading est True). Le chargement gère déjà son propre cycle de gel/dégel.
        if not self.__loading:
            # Lors d'un chargement (load) : self.__loading est Vrai. clear() nettoie les listes mais n'envoie pas les messages aboutToClear et justCleared. Le Viewer reste gelé par le aboutToRead envoyé au début du load, et ne se réveillera qu'à la fin du load (sur justRead).
            # 2.
            # Lors d'une fermeture (close) : self.__loading est Faux. clear() envoie les messages normalement, permettant au Viewer de se mettre à jour (se vider) correctement.
            pub.sendMessage("taskfile.aboutToClear", taskFile=self)
        try:
            self.tasks().clear(event=event)
            self.categories().clear(event=event)
            self.notes().clear(event=event)
            if regenerate:
                # self.__guid = generate()
                self.__guid = str(uuid.uuid4())
                # self.__syncMLConfig = createDefaultSyncConfig(self.__guid)
                self.__syncMLConfig = None
        finally:
            if not self.__loading:
                pub.sendMessage("taskfile.justCleared", taskFile=self)

    def close(self):
        """
        Fermez le fichier de tâches, en enregistrant toutes les modifications
        et en effaçant le contenu.

        Ferme le fichier de tâches et nettoie complètement l'état.
        """
        log.info(
            # print(
            "TaskFile.close Ferme le fichier de tâches, en enregistrant toutes les modifications et en effaçant le contenu."
        )
        # 1. On récupère l'identifiant unique du moniteur
        # (C'est lui qui sert de clé dans les registres de changements)
        monitor_id = self.__monitor.guid()
        if os.path.exists(self.filename()):
            # changes = xml.ChangesXMLReader(self.filename() + ".delta").read()
            try:
                log.debug(
                    # print(
                    f"TaskFile.close : Essaie de lire le fichier {self.filename()}.delta en mode r et d'enregistrer les changements précédents."
                )
                # with open(self.filename() + ".delta", "r") as f:
                with open(self.filename() + ".delta", "rb") as f:
                    changes = xml.ChangesXMLReader(f).read()
                    log.debug(f"TaskFile.close : lit changes = {changes}")
                    # print(f"TaskFile.close : lit changes = {changes}")
            except FileNotFoundError as e:
                # log.exception(
                log.error(
                    f"TaskFile.close : Le fichier {self.filename()}.delta n'existe pas : {e}."
                )
                changes = {}
            # Ensure we don't KeyError if the guid isn't present in the delta changes
            changes.pop(self.__monitor.guid(), None)
            log.debug(
                # print(
                f"TaskFile.close : Essaie d'écrire les changements {changes} dans le fichier {self.filename()}.delta en mode wb."
            )
            # xml.ChangesXMLWriter(open(self.filename() + ".delta", "wb")).write(
            #     changes
            # )
            # xml.ChangesXMLWriter(open(self.filename() + ".delta", "w")).write(
            #     changes
            # )
            # # with open(self.filename() + ".delta", "wb") as f:
            # with open(self.filename() + ".delta", "w+b") as f:
            with SafeWriteFile(self.filename() + ".delta") as f:
                writer = xml.ChangesXMLWriter(f)
                writer.write(changes)
        # garder __lastFilename en mémoire
        lastFilename_to_end = self.__lastFilename
        # self.__lastFilename = self.filename()
        # Il ne faut pas vider filename pour pouvoir le relancer !
        log.info("TaskFile.close règle filename sur ''")
        # print("TaskFile.close règle filename sur ''")
        self.setFilename("")
        self._disk_digest = None
        # # self.__guid = generate()
        # # self.__guid = str(uuid.uuid4())
        # guid = self.__monitor.guid()
        # if guid in changes:
        #     del changes[guid]

        # # 2. Nettoyage du registre GLOBAL (celui qui causait le KeyError)
        # # On vérifie l'existence avant de supprimer
        # if monitor_id in changes:
        #     del changes[monitor_id]
        # elif hasattr(self, "__guid") and self.__guid in changes:
        #     # Sécurité si enregistré sous le GUID du TaskFile au lieu du moniteur
        #     del changes[self.__guid]
        # Nettoyage du dictionnaire local
        try:
            if self.__guid in self.__changes:
                del self.__changes[self.__guid]
        except Exception:
            log.exception("Erreur nettoyage __changes")
            # print("Erreur nettoyage __changes")
        # On nettoie uniquement ce qui appartient à cette instance
        if hasattr(self, "_TaskFile__changes"):
            self.__changes.clear()
            log.debug(
                f"TaskFile.close : Registre local {self.__guid} nettoyé."
            )
        # self.clear()

        # reset monitor
        # On peut aussi arrêter le moniteur pour qu'il ne reçoive plus de notifs
        if hasattr(self, "_TaskFile__monitor"):
            # self.__monitor.reset()  # Si ton monitor a une méthode stop
            self.__monitor.empty()

        self.markClean()
        self.__changedOnDisk = False
        # Vide les collections
        self.__loading = True
        try:
            self.clear()
            self.__monitor.empty()
        finally:
            self.__loading = False

        self.__lastFilename = (
            lastFilename_to_end  # Récupération du nom du dernier fichier
        )
        self.__needSave = False
        self.__loading = False
        log.debug("TaskFile.close terminé avec succès !")
        # print("TaskFile.close terminé avec succès.")

    def stop(self):
        """Arrêt définitif. close() seul laisse le document réutilisable."""
        if self.__stopped:
            return
        self.__stopped = True
        self.__notification_queue = None
        with ExitStack() as cleanup:
            cleanup.callback(self.removeInstance)
            cleanup.callback(self.__monitor.removeInstance)
            cleanup.callback(self.__efforts.removeInstance)
            cleanup.callback(self.__notifier.stop)

    def _read(self, fd):
        """
        Lire le fichier de tâches à partir d'un descripteur de fichier.

        Args :
            fd : (file) Le descripteur de fichier à partir duquel lire.

        Returns :
            (tuple) : Les données lues (tâches, catégories, notes, syncMLConfig, modifications, guid).
        """
        # Assurez-vous que la variable fd passée au constructeur de XMLReader
        # est bien un objet fichier valide et ouvert en mode binaire ('rb')
        # pour la lecture. Si ce n'est pas le cas, cela pourrait expliquer
        # pourquoi self.__fd.read() renvoie une chaîne.
        reader = xml.XMLReader(fd)
        result = reader.read()
        duplicates = reader.get_duplicate_ids()
        if duplicates:
            self._log_duplicate_ids(duplicates, getattr(fd, "name", None))
            raise ValueError("Identifiants XML en double")
        return result, duplicates

    def _log_duplicate_ids(self, duplicate_ids, filename=None):
        """Log duplicate IDs found in the task file.
        Journaliser les ID en double trouvés lors du chargement du fichier de tâches.

        Duplicate IDs can cause issues with sync and data integrity.
        To fix: Either manually edit the .tsk XML file to assign unique IDs,
        or delete and recreate the affected items in Task Coach.
        """
        logger = logging.getLogger(__name__)
        logger.warning("=" * 70)
        logger.warning(
            "WARNING: Duplicate IDs found in task file: %s", filename or self.__filename
        )
        logger.warning(
            "This may cause sync issues or data integrity problems."
        )
        logger.warning("")
        logger.warning("To fix: Either manually edit the .tsk XML file to")
        logger.warning(
            "assign unique IDs, or delete and recreate the affected"
        )
        logger.warning("items in Task Coach.")
        logger.warning("")
        logger.warning("Duplicate IDs and their locations:")
        for obj_id, locations in duplicate_ids.items():
            logger.warning("")
            logger.warning("  ID: %s", obj_id)
            for obj_type, path in locations:
                logger.warning("    - %s", path)
        logger.warning("=" * 70)

    def exists(self):
        """
        Vérifier si le fichier de tâche existe.

        Returns :
            (bool) : True si le fichier de tâche existe, False sinon.
        """
        log.debug("TaskFile.exists vérifie si le fichier de tâche existe.")
        taskfile_exist = os.path.isfile(self.__filename)
        log.debug(
            f"TaskFile.exists : Le fichier de tâche existe = {taskfile_exist}."
        )
        return taskfile_exist

    def _openForWrite(self, suffix=""):
        """
        Ouvrir le fichier de tâche en écriture et retourne un descripteur de fichier.

        Args :
            suffix (str) : (facultatif) Le suffixe du fichier. La valeur par défaut est "".

        Returns :
            SafeWriteFile : l'instance SafeWriteFile.
        """
        log.info(
            f"TaskFile._openForWrite : Essaie d'ouvrir le fichier de tâche {self.__filename + suffix} en écriture."
        )
        return SafeWriteFile(self.__filename + suffix)

    def _openForRead(self):
        """
        Ouvrez le fichier de tâche pour la lecture.

        Returns :
            Le descripteur de fichier à lire.
        """
        # return file(self.__filename, 'r')
        log.info(
            f"TaskFile._openForRead : Ouvre {self.__filename} en mode lecture binaire (rb) !"
        )
        # return open(self.__filename, "r", encoding="utf-8")
        return open(
            self.__filename, "rb"
        )  # XMLReader expects a binary file object
        # Attention : ouvrir en mode texte avec un encodage spécifique
        # (comme UTF-8) est généralement préférable pour les fichiers XML,
        # mais cela dépend de la manière dont XMLReader lit le fichier.
        # Si XMLReader attend un flux binaire,
        # alors ouvrir en mode binaire est correct.
        # Assurez-vous que XMLReader est compatible avec le mode d'ouverture choisi.
        # Nécessite de changer les lignes avec search dans xml.reader.read et has_broken_lines
        # pour rechercher des lignes de bytes plutôt que des chaînes str.
        #

    def load(self, filename=None):
        """Analyser avant de remplacer les collections affichées.

        Chargez le fichier de tâche à partir du disque.

        Cette méthode lit un fichier XML contenant les tâches, catégories, notes,
        configurations SyncML et changements précédents. Elle initialise toutes les
        structures internes de l'objet TaskFile avec ces données.

        Si le fichier n'existe pas, elle initialise un fichier vide avec une
        configuration par défaut.

        Args :
            filename (str | None) : (optional) Le nom du fichier à partir duquel
            charger. La valeur par défaut est None. Le nom du fichier à charger.
            Si None, on utilise le nom déjà défini via `setFilename()`.

        Raises :
            IOError : Si le fichier ne peut pas être ouvert.
            Exception : Si une erreur de parsing XML ou de lecture survient.
        """
        path = os.fspath(filename or self.filename())
        self.__loading = True
        previous = None
        try:
            pub.sendMessage("taskfile.aboutToRead", taskFile=self)
            digest = _digest(path)
            if digest is not None:
                with open(path, "rb") as fd:
                    (tasks, categories, notes, config, changes, guid), _ = self._read(fd)
                if _digest(path) != digest:
                    raise OSError("Fichier modifié pendant la lecture")
            else:
                tasks, categories, notes, changes = [], [], [], {}
                guid = str(uuid.uuid4())
                config = createDefaultSyncConfig(guid)
            previous = (
                self.filename(), self.__lastFilename, self.__guid, self.__syncMLConfig,
                self._disk_digest, self.__changes, self.__needSave,
                list(self.tasks().rootItems()), list(self.categories().rootItems()),
                list(self.notes().rootItems()), dict(self.__monitor.allChanges())
            )
            self.clear()
            self.__monitor.empty()
            self.__changes = changes
            changes[self.__monitor.guid()] = self.__monitor
            self.categories().extend([c for c in categories if c.parent() is None])
            self.tasks().extend(tasks)
            self.notes().extend(notes)
            def registerOtherObjects(objects):
                # def registerOtherObjects(objects, task_module, note_module=note, attachment_module=attachment, effort_module=effort):
                """Enregistrer les autres objets (sous-tâches, notes, pièces jointes, efforts) dans le moniteur."""
                from taskcoachlib.domain import (
                    task,
                )  # Import local pour éviter les problèmes de dépendances circulaires

                for obj in objects:
                    if isinstance(obj, base.CompositeObject):
                        registerOtherObjects(obj.children())
                    if isinstance(obj, note.NoteOwner):
                        registerOtherObjects(
                            obj.notes()
                        )  # Unresolved attribute reference 'notes' for class 'NoteOwner'
                    if isinstance(obj, attachment.AttachmentOwner):
                        registerOtherObjects(
                            obj.attachments()
                        )  # Unresolved attribute reference 'attachments' for class 'AttachmentOwner'
                    if isinstance(obj, task.Task):
                        # if isinstance(obj, task_module.Task):
                        registerOtherObjects(obj.efforts())
                    if (
                        isinstance(obj, note.Note)
                        or isinstance(obj, attachment.Attachment)
                        or isinstance(obj, effort.Effort)
                    ):
                        self.__monitor.setChanges(obj.id(), set())

            registerOtherObjects(self.categories().rootItems())
            registerOtherObjects(self.tasks().rootItems())
            registerOtherObjects(self.notes().rootItems())
            self.__monitor.resetAllChanges()
            # Explicitly clear changes for categories after resetAllChanges()
            for cat in self.categories():
                self.__monitor.setChanges(cat.id(), set())
            if digest is not None:
                with SafeWriteFile(path + ".delta") as out:
                    xml.ChangesXMLWriter(out).write(changes)
            self.__guid = guid
            self.__syncMLConfig = config
            self._disk_digest = digest
            self.setFilename(path)
        except Exception:
            try:
                if previous is not None:
                    (old, last, self.__guid, self.__syncMLConfig, self._disk_digest,
                     self.__changes, dirty, tasks, categories, notes, changes) = previous
                    self.clear(False)
                    self.categories().extend(categories)
                    self.tasks().extend(tasks)
                    self.notes().extend(notes)
                    self.__monitor.empty()
                    for key, value in changes.items():
                        self.__monitor.setChanges(key, value)
                    self.setFilename(old)
                    self.__lastFilename = last
                    self.__needSave = dirty
            finally:
                pub.sendMessage("taskfile.ioFailed", taskFile=self)
            raise
        finally:
            self.__loading = False
        self.__file_epoch += 1
        self.__changedOnDisk = False
        try:
            self.markClean()
        finally:
            pub.sendMessage("taskfile.justRead", taskFile=self)

    # Après chaque sauvegarde : appeler markClean(),
    # pas seulement self._needSave = False
    # sinon les changements restent dans le monitor.
    def save(self, **kwargs):
        return self._save(**kwargs)

    def saveas(self, filename):
        """Conserver le chemin courant tant que la nouvelle copie n’est pas écrite."""
        path = os.fspath(filename)
        if not path:
            raise ValueError("Nom de fichier vide")
        if self.filename() and os.path.realpath(path) == os.path.realpath(self.filename()):
            return self.save()
        return self._save(destination=path)

    def _save(self, destination=None, **kwargs):
        path = destination or self.filename()
        if not path or self.__loading or self.__saving:
            raise RuntimeError("Enregistrement impossible dans cet état")
        self.__saving = True
        try:
            pub.sendMessage("taskfile.aboutToSave", taskFile=self)
            current = _digest(path)
            if destination is None and current != self._disk_digest:
                raise OSError("Fichier modifié sur disque. Enregistrer sous un autre nom.")
            changes = {}
            if destination is None and os.path.exists(path + ".delta"):
                with open(path + ".delta", "rb") as stream:
                    changes = xml.ChangesXMLReader(stream).read()
                for key, monitor in changes.items():
                    if key != self.__monitor.guid():
                        monitor.merge(self.__monitor)
            key = self.__monitor.guid()
            changes[key] = ChangeMonitor(key)
            for identity, fields in self.__monitor.allChanges().items():
                if fields is not None and "__del__" not in fields:
                    changes[key].setChanges(identity, set())
            # Préparer les deux flux avant de publier le document principal.
            with SafeWriteFile(path + ".delta") as delta:
                xml.ChangesXMLWriter(delta).write(changes)
                delta.prepare()
                with SafeWriteFile(path) as output:
                    xml.XMLWriter(output).write(
                        self.tasks(), self.categories(), self.notes(),
                        self.syncMLConfig(), self.guid()
                    )
                    output.prepare()
                    digest = _digest(output._file.name)
                    if current is not None:
                        with open(path, "rb") as src, SafeWriteFile(path + ".bak") as backup:
                            shutil.copyfileobj(src, backup)
                    if current != _digest(path):
                        raise OSError("Fichier modifié pendant l’écriture")
                if destination is None:
                    self._disk_digest = digest
            self._disk_digest = digest
            self.setFilename(path)
            self.__changes = changes
            changes[key] = self.__monitor
            self.__monitor.resetAllChanges()
            self.__file_epoch += 1
            self.__changedOnDisk = False
        except BaseException:
            self.__needSave = True
            pub.sendMessage("taskfile.ioFailed", taskFile=self)
            raise
        finally:
            self.__saving = False
        try:
            self.markClean()
            self.__notifier.saved()
        finally:
            pub.sendMessage("taskfile.justSaved", taskFile=self)

    def mergeDiskChanges(self):
        """Recharger uniquement si aucune modification locale ne risque d’être perdue."""
        if self.needSave():
            raise OSError("Modifications locales à conserver avant le rechargement")
        if not self.exists():
            raise FileNotFoundError(self.filename())
        return self.load(self.filename())

    def merge(self, filename):
        """
        Fusionnez un autre fichier de tâches avec celui-ci.

        Args :
            filename (str) : Le nom de fichier du fichier de tâches à fusionner.
        """
        # Il faut enregistrer les liens de catégorie pour les tâches et notes
        # du mergeFile avant de les fusionner dans self.tasks() et self.notes().
        mergeFile = self.__class__()
        try:
            mergeFile.load(filename)
            self.__loading = True
            categoryMap = dict()
            # self.tasks().removeItems(
            #     self.objectsToOverwrite(self.tasks(), mergeFile.tasks())
            # )
            # Enregistre les liens avant la fusion.
            # Enregistrer les liens de catégorie pour les tâches et notes existantes
            self.rememberCategoryLinks(categoryMap, self.tasks())
            # self.tasks().extend(mergeFile.tasks().rootItems())
            # self.notes().removeItems(
            #     self.objectsToOverwrite(self.notes(), mergeFile.notes())
            # )
            self.rememberCategoryLinks(categoryMap, self.notes())

            # Enregistrer les liens de catégorie pour les tâches et notes du mergeFile
            log.debug(
                f"TaskFile.merge : Enregistrement des liens de catégorie pour les tâches et notes du mergeFile id {id(mergeFile)}."
            )
            log.debug(
                f"TaskFile.merge : mergeFile.tasks()={mergeFile.tasks()}, mergeFile.notes()={mergeFile.notes()}."
            )
            self.rememberCategoryLinks(categoryMap, mergeFile.tasks())
            self.rememberCategoryLinks(categoryMap, mergeFile.notes())

            # Fusion des tâches
            self.tasks().removeItems(
                self.objectsToOverwrite(self.tasks(), mergeFile.tasks())
            )
            log.debug(
                f"TaskFile.merge : Fusion des tâches du mergeFile id {id(mergeFile)} dans self.tasks() id {id(self.tasks())}."
            )
            self.tasks().extend(mergeFile.tasks().rootItems())

            # Fusion des notes
            self.notes().removeItems(
                self.objectsToOverwrite(self.notes(), mergeFile.notes())
            )
            log.debug(
                f"TaskFile.merge : Fusion des notes du mergeFile id {id(mergeFile)} dans self.notes() id {id(self.notes())}."
            )
            self.notes().extend(mergeFile.notes().rootItems())

            # Fusion des catégories
            self.categories().removeItems(
                self.objectsToOverwrite(
                    self.categories(), mergeFile.categories()
                )
            )
            log.debug(
                f"TaskFile.merge : Fusion des catégories du mergeFile id {id(mergeFile)} dans self.categories() id {id(self.categories())}."
            )
            self.categories().extend(mergeFile.categories().rootItems())
            # Restaurer les liens après la fusion.
            self.restoreCategoryLinks(categoryMap)
            log.debug(
                f"TaskFile.merge : Restauration des liens de catégorie après la fusion du mergeFile id {id(mergeFile)}."
            )
            mergeFile.close()
            self.markDirty(force=True)
        finally:
            self.__loading = False
            mergeFile.stop()

    def objectsToOverwrite(self, originalObjects, objectsToMerge):
        """
        Récupère les objets à écraser lors d'une fusion.

        Args :
            originalObjects (list) : Les objets d'origine.
            objectsToMerge (list) : Les objets à fusionner.

        Returns :
            list : Les objets à écraser.
        """
        objectsToOverwrite = []
        for domainObject in objectsToMerge:
            try:
                # Unresolved attribute reference 'getObjectById' for class 'list'
                # Vient de domain.base.collection.Collection !
                # get_object_by_Id = base.collection.Collection.getObjectById(domainObject.id())
                # @staticmethod
                # def getObjectById(the_Id):
                #     get_object_by_id = base.collection.Collection.getObjectById(the_Id)
                # from taskcoachlib.domain.base.collection import Collection
                objectsToOverwrite.append(
                    originalObjects.getObjectById(
                        domainObject.id()
                    )  # getObjectById vient de domain.base.collection.Collection ! Un ensemble d'objets composites observables.
                )
            except IndexError:
                pass
        return objectsToOverwrite

    def rememberCategoryLinks(self, categoryMap, categorizables):
        """
        N'oubliez pas les liens de catégorie pour une restauration ultérieure.

        Souvenir des liens de catégorie.
        Enregistrer la liste des categories des objets catégorisables dans la carte des catégories.

        Args :
            categorisMap (dict) : La carte des catégories.
            categorizables (list) : Les objets catégorisables.
        """
        # Problème potentiel : Si categorizable.categories()
        # retourne une liste vide ou si categoryToLinkLater.id() retourne None,
        # cela pourrait causer des problèmes plus tard.
        for categorizable in categorizables:
            # Force la vérification des catégories associées
            categories = categorizable.categories()
            # for categoryToLinkLater in categorizable.categories():
            for categoryToLinkLater in categories:
                # Éviter d'ajouter des entrées avec des clés None dans
                # categoryMap, ce qui pourrait causer des problèmes
                # lors de la restauration des liens.
                # if categoryToLinkLater.id() is not None:  # Éviter les None
                if (
                    categoryToLinkLater is not None
                    and categoryToLinkLater.id() is not None
                ):  # Éviter les None
                    categoryMap.setdefault(
                        categoryToLinkLater.id(), []
                    ).append(categorizable)
                else:
                    log.warning(
                        # print(
                        f"TaskFile.rememberCategoryLinks : ⚠️ Catégorie introuvable pour l'objet {categorizable} (ID: {categorizable.id()})"
                    )
                    log.debug(
                        f"TaskFile.rememberCategoryLinks : Ignorer un lien de catégorie avec une catégorie None ou une catégorie sans ID pour l'objet catégorisable {categorizable} !"
                    )

    def restoreCategoryLinks(self, categoryMap):
        """
        Restaurez les liens de catégorie à partir de la carte de catégorie mémorisée.

        Args :
            categoryMap (dict) : La carte de catégorie.
        """
        # Problème potentiel :
        # Si categoryId est None (parce que categoryToLinkLater.id()
        # a retourné None dans rememberCategoryLinks),
        # alors categories.getObjectById(None) pourrait échouer
        # ou ne pas trouver la catégorie.
        # Si categorizables contient des objets qui ne sont pas correctement
        # fusionnés, les liens ne seront pas rétablis.
        categories = self.categories()
        for categoryId, categorizables in categoryMap.items():
            if categoryId is None:
                log.debug(
                    f"TaskFile.restoreCategoryLinks: ⚠️ categoryId est None dans categoryMap pour les objets : {categorizables}"
                )
                continue  # Éviter les None
            try:
                categoryToLink = categories.getObjectById(categoryId)
            # except IndexError:
            #     continue  # Subcategory was removed by the merge
            except (IndexError, AttributeError):
                log.error(
                    f"TaskFile.restoreCategoryLinks: ⚠️ Catégorie avec ID {categoryId} introuvable dans self.categories()"
                )
                continue  # La catégorie n'existe pas
                # La sous-catégorie a été supprimée par la fusion
            for categorizable in categorizables:
                if categorizable is None:
                    log.debug(
                        f"TaskFile.restoreCategoryLinks: ⚠️ Objet catégorisable est None dans categoryMap pour la catégorie {categoryId}"
                    )
                    continue
                try:
                    categorizable.addCategory(categoryToLink)
                    categoryToLink.addCategorizable(categorizable)
                    log.debug(
                        f"TaskFile.restoreCategoryLinks: ✅ Lien restauré entre {categorizable} et {categoryToLink}"
                    )
                except Exception as e:
                    log.exception(
                        f"TaskFile.restoreCategoryLinks: ⚠️ Échec de la restauration du lien pour {categorizable} : {e}"
                    )

    def beginSync(self):
        """
        Commencez une opération de synchronisation.
        """
        # Indiquer que le fichier est en cours de chargement.
        self.__loading = True

    def endSync(self):
        """
        Terminez une opération de synchronisation.
        """
        # Indiquer que le fichier n'est plus en cours de chargement.
        self.__loading = False
        # Marquer le fichier de tâche comme sâle.
        self.markDirty()


class LockTimeout(Exception):
    """Raised when file lock cannot be acquired (another process has it)."""

    pass


class LockFailed(Exception):
    """Raised when file locking fails for other reasons."""

    pass


class DummyLockFile(object):
    """
    Une classe de fichier de verrouillage factice
    à utiliser dans les répertoires synchronisés avec le cloud.
    """

    def acquire(self, timeout=None):
        # def acquire(self, blocking=None, timeout=None):
        """Méthode factice pour acquérir un verrou. Ne fait rien."""
        pass

    def release(self):
        """Méthode factice pour relâcher un verrou. Ne fait rien."""
        pass

    def is_locked(self):
        """Retourne toujours True : simule qu’un verrou est en place."""
        return True

    def i_am_locking(self):
        """Retourne toujours True : simule que le processus courant détient le verrou."""
        return True

    def break_lock(self):
        """Méthode factice pour briser un verrou. Ne fait rien."""
        pass


class LockedTaskFile(TaskFile):
    """LockedTaskFile ajoute un verrouillage coopératif à TaskFile.

        Une classe TaskFile avec un verrouillage coopératif pour empêcher les accès simultanés.
        Appelé par Application.init.

        Methods :
            __isFuse(path) (bool) : Vérifier et retourner si le chemin donné est un système de fichiers FUSE.
            __isCloud(filename) (bool) : Vérifier et retourner si un fichier se trouve dans un répertoire synchronisé avec le cloud.
            __createLockFile(filename) : Créez un fichier de verrouillage pour le nom de fichier donné.
            __getLockPath(filename) : Récupérez le chemin du fichier de verrouillage pour le nom de fichier donné.
            is_locked() : Vérifie si le fichier de tâches est verrouillé.
            is_locked_by_me() : Vérifie si le fichier de tâches est verrouillé par le processus en cours.
            release_lock() : Libère le verrou sur le fichier de tâches actuel.
            acquire_lock(filename) : Acquérir un verrou pour le fichier de tâche.
            break_lock(filename) : Briser le verrou sur le fichier de tâches donné.
            close() : Fermer le fichier de tâches en libérant le verrou.
            load(filename=None, lock=True, breakLock=False) : Charger le fichier de tâches à partir du disque, en acquérant un verrou si nécessaire.
            save() : Enregistrer le fichier de tâche sur le disque, en acquérant un verrou si nécessaire.
            mergeDiskChanges() : Fusionner les modifications du disque avec le fichier de tâches actuel, en acquérant un verrou si nécessaire.

        La classe « LockedTaskFile » est conçue pour ajouter un verrouillage coopératif à la classe « TaskFile », empêchant ainsi l’accès simultané au fichier de tâche. Passons en revue les composants clés et la logique liés au verrouillage :

    ### Composants clés de 'LockedTaskFile'

    1. **Création de verrou** :
    - La méthode '__createLockFile' détermine le type de verrou à utiliser en fonction du système d’exploitation et si le fichier se trouve dans un répertoire synchronisé dans le cloud ou dans un système de fichiers FUSE.
    - Il utilise 'lockfile'. FileLock' pour les cas généraux, 'DummyLockFile' pour les répertoires cloud sous Windows, et 'lockfile. MkdirFileLock » pour les systèmes de fichiers FUSE.

    2. **Acquisition de verrou** :
    - La méthode « acquire_lock » tente d’obtenir un verrou sur le fichier en utilisant un court délai d’attente pour éviter le blocage.
    - Si le verrou ne peut pas être acquis, cela crée une exception « LockTimeout ».

    3. **Libération de la serrure** :
    - La méthode « release_lock » libère la serrure si elle est actuellement retenue par le processus.

    4. **Statut du verrou** :
    - Les méthodes 'is_locked' et 'is_locked_by_me' vérifient respectivement si le fichier est verrouillé et si le processus en cours contient le verrou.

    5. **Opérations de fichier** :
    - Les méthodes « charger », « sauvegarder » et « mergeDiskChanges » sont surpassées pour inclure la logique d’acquisition et de libération de verrous.
    - La méthode « charger » acquiert un verrou avant de charger le fichier, et la méthode « sauvegarder » acquiert un verrou avant d’enregistrer le fichier.

    ### Problèmes et considérations

    - **Libération de verrouillage dans 'finally'** :
        Le bloc 'finally' dans la méthode 'save' libère le verrou après la sauvegarde,
        ce qui peut ne pas être approprié si l’intention est de garder le fichier verrouillé pendant toute la session.
        Envisagez de retirer le verrouillage du bloc « finally » si le verrou doit être maintenu.

    - **Temps d’attente du verrou** :
        La méthode « acquire_lock » utilise un court délai d’attente (0,1 seconde)
        pour acquérir le verrou. Si c’est trop court pour votre usage,
        envisagez d’augmenter le délai d’attente.

    - **Chemin du fichier verrouillé** :
        Assurez-vous que le chemin du fichier verrouillé est correctement déterminé
        et que le fichier verrouillage est créé et supprimé comme prévu.

    - **Gestion des erreurs** :
        Assurez-vous que les exceptions liées à l’acquisition et à la libération
        du verrou sont correctement gérées afin d’éviter que le fichier reste
        dans un état incohérent.

    ### Étapes de débogage

    1. **Journalisation** :
        Ajoutez des registres plus détaillés autour de l’acquisition
        et de la libération des serrures pour suivre quand les verrous sont acquis et libérés.

    2. **Nettoyage des fichiers de verrouillage** :
        Assurez-vous que les fichiers de verrouillage sont bien rangés
        dans la méthode « tearDown » de vos tests afin
        d’éviter que les fichiers de verrouillage restants ne causent des problèmes.

    3. **Mécanisme de réessayage** :
        Envisagez de mettre en place un mécanisme de réévaluation
        pour l’acquisition de verrous si 'LockTimeout' est relancé.

    4. **Noms uniques de fichiers de verrouillage** :
        Utilisez des noms uniques de fichiers de verrouillage pour chaque test
        afin d’éviter les conflits entre les tests.

    En traitant ces problèmes et considérations, vous devriez pouvoir résoudre
    les problèmes « FileExistsError » et « LockTimeout » liés à la classe « LockedTaskFile ».

    """

    def __init__(self, *args, **kwargs):  # parent n'est pris en compte
        """
        Initialiser le LockedTaskFile.

        Args :
            *args : arguments supplémentaires.
            **kwargs : arguments de mots clés supplémentaires.

        Attributes :
            __lock (FileLock or DummyLockFile or None) : L'instance de fichier de verrouillage. Indique si le fichier est verrouillé, empêchant certaines opérations simultanées.
            __lock_acquired (bool) : Indique si le verrou a été acquis avec succès.
        """
        super().__init__(*args, **kwargs)
        self.__lock = None
        self.__lock_acquired = False

    def __isFuse(self, path):
        """
        Vérifiez si un chemin donné est un système de fichiers FUSE.

        Args :
            path (str) : Le chemin à vérifier.

        Returns :
            (bool) : True si le chemin est un système de fichiers FUSE, False sinon.
        """
        if operating_system.isGTK() and os.path.exists("/proc/mounts"):
            # for line in open("/proc/mounts", "r", encoding="utf-8"):
            #     try:
            #         location, mountPoint, fsType, options, a, b = (
            #             line.strip().split()
            #         )
            #     except Exception:
            #         pass
            #     if os.path.abspath(path).startswith(
            #         mountPoint
            #     ) and fsType.startswith("fuse."):
            #         return True
            # essayer de remplacer par :
            try:
                # with garantit que le fichier proc/mounts sera fermé correctement, même en cas d'erreur.
                with open(
                    "/proc/mounts", "r", encoding="utf-8"
                ) as mounts_file:
                    for line in mounts_file:
                        try:
                            location, mount_point, fs_type, options, a, b = (
                                line.strip().split()
                            )
                            # if os.path.abspath(path).startswith(mount_point) and fs_type.startswith("fuse."):
                            #     return True
                        except ValueError:
                            # Ignorer les lignes mal formées dans /proc/mounts
                            continue
                        if os.path.abspath(path).startswith(
                            mount_point
                        ) and fs_type.startswith("fuse."):
                            log.debug(
                                f"LockedTaskFile.__isFuse : Le chemin {path} est sur un système de fichiers FUSE monté sur {mount_point} avec le type {fs_type}."
                            )
                            return True
            except (FileNotFoundError, PermissionError) as e:
                # Gérer les erreurs de lecture du fichier /proc/mounts
                log.error(
                    f"LockedTaskFile.__isFuse: Erreur lors de la lecture de /proc/mounts: {e}"
                )
        return False

    def __isCloud(self, filename):
        """
        Vérifier si un fichier se trouve dans un répertoire synchronisé avec le cloud.

        Args :
            filename (str) : Le nom du fichier à vérifier.

        Returns :
            (bool) : True si le fichier se trouve dans un répertoire synchronisé avec le cloud, sinon False.
        """
        return _isCloud(os.path.dirname(filename))

    def __createLockFile(self, filename):
        """
        Créez un fichier de verrouillage de nom de fichier donné.

        The __createLockFile method determines the type of lock to use
        based on the operating system and whether the file is in a cloud-synced
        directory or a FUSE filesystem.

        It uses lockfile.FileLock for general cases, DummyLockFile for cloud
        directories on Windows, and lockfile.MkdirFileLock for FUSE filesystems.

        Args :
            filename (str) : Le nom du fichier de verrouillage.

        Returns :
            (FileLock or DummyLockFile) : L'instance de fichier de verrouillage.
        """
        if operating_system.isWindows() and self.__isCloud(filename):
            log.debug(
                f"LockedTaskFile.__createLockFile : {filename} est dans un répertoire synchronisé avec le cloud sur Windows, utilisation de DummyLockFile."
            )
            return DummyLockFile()
        if self.__isFuse(filename):
            log.debug(
                f"LockedTaskFile.__createLockFile : {filename} est dans un système de fichiers FUSE, utilisation de lockfile.MkdirFileLock."
            )
            return lockfile.MkdirFileLock(filename)
        # Création et retourne un objet FileLock pour le nom de fichier donné.
        log.debug(
            f"LockedTaskFile.__createLockFile : {filename} est dans un système de fichiers standard, utilisation de lockfile.FileLock."
        )
        # return lockfile.FileLock(filename)
        lockfile_to_return = lockfile.FileLock(
            filename
        )  # Lock access to a file using atomic property of link(2).
        # log.debug(
        log.debug(
            f"LockedTaskFile.__createLockFile : a Créé un lockfile pour {filename} : {lockfile_to_return} !"
        )
        return lockfile_to_return

    def __getLockPath(self, filename):
        """Get the path to the lock file.

        Retourner le chemin du fichier de verrouillage pour le nom de fichier donné.
        """
        # print(
        #     f"LockedTaskFile.__getLockPath : Récupère le chemin du fichier de verrouillage pour {filename}."
        # )
        # return filename + ".lock"
        path_of_lockfile = filename + ".lock"
        log.debug(
            # print(
            f"LockedTaskFile.__getLockPath : Le chemin du fichier de verrouillage pour {filename} est {path_of_lockfile}"
        )
        return path_of_lockfile

    # The is_locked and is_locked_by_me methods check if the file is locked
    # and if the current process holds the lock, respectively.
    def is_locked(self):
        """
        Vérifiez si le fichier de tâche est verrouillé.

        Returns :
            (bool) : True si le fichier de tâche est verrouillé, False sinon.
        """
        # return self.__lock and self.__lock.is_locked()
        log.debug(
            # print(
            f"LockedTaskFile.is_locked : Vérifie si le fichier de tâches est verrouillé avec self.__lock={self.__lock} et self.__lock_acquired={self.__lock_acquired}"
        )
        return self.__lock is not None and self.__lock_acquired

    def is_locked_by_me(self):
        """
        Vérifiez si le fichier de tâches est verrouillé par le processus en cours.

        Returns :
            (bool) : True si le fichier de tâches est verrouillé par le processus en cours, False sinon.
        """
        log.debug(
            f"LockedTaskFile.is_locked_by_me : Vérifie si le fichier de tâches est verrouillé par ce processus avec self.__lock={self.__lock} et self.__lock_acquired={self.__lock_acquired}"
        )
        # return self.is_locked() and self.__lock.i_am_locking()  # i_am_locking ne fonctionne pas avec fastener.
        return self.is_locked()

    def release_lock(self):
        """
        Libérez le verrou sur le fichier de tâches actuel.

        The release_lock method releases the lock if it is currently held
        by the process. It checks if the lock is not None and
        if it was acquired before attempting to release it.
        If an exception occurs during release, it is caught and ignored
        to ensure that the method does not raise an error if the lock cannot
        be released (best effort release). After releasing,
        it sets the lock to None and updates the lock_acquired flag.
        """
        log.debug(
            f"LockedTaskFile.release_lock : Tentative de libération du verrou pour {self.filename()} avec self.__lock={self.__lock} et self.__lock_acquired={self.__lock_acquired}."
        )
        # if self.is_locked_by_me():
        #     self.__lock.release()
        if self.__lock is not None and self.__lock_acquired:
            try:
                log.debug(
                    f"LockedTaskFile.release_lock : Libération du verrou pour {self.filename()} avec self.__lock={self.__lock}."
                )
                self.__lock.release()
            except Exception as e:
                log.exception(
                    f"LockedTaskFile.release_lock : Erreur lors de la libération du verrou pour {self.filename()} : {e}. Ignorée."
                )
                pass  # Best effort release
            log.debug(
                f"LockedTaskFile.release_lock : Redéfinition de self.__lock à None et self.__lock_acquired à False pour {self.filename()}."
            )
            self.__lock_acquired = False
        self.__lock = None

    def acquire_lock(self, filename):
        """
        Acquérir un verrou pour le fichier de tâche.

        The acquire_lock method attempts to acquire a lock on the file
        using a short timeout to avoid blocking.
        If the lock cannot be acquired, it raises a LockTimeout exception.

        Attributes :
            __lock :
            __lock_acquired :

        Args :
            filename (str) : Le nom du fichier à verrouiller.
        """
        log.debug(
            f"LockedTaskFile.acquire_lock : Tentative d'acquisition du verrou pour {filename}."
        )
        # Vérifier si le fichier actuel est déjà verrouillé par le processus en cours.
        # if not self.is_locked_by_me():
        #     self.__lock = self.__createLockFile(filename)
        #     self.__lock.acquire(5)
        if self.is_locked_by_me():
            log.debug(
                f"LockedTaskFile.acquire_lock : Le fichier de tâches est déjà verrouillé par ce processus, pas besoin d'acquérir à nouveau le verrou pour {filename}."
            )
            return  # Already holding the lock

        # Création d'un objet FileLock pour le nom de fichier donné.
        # Création du nom du fichier de verrouillage.
        lock_path = self.__getLockPath(filename)
        log.debug(
            f"LockedTaskFile.acquire_lock : Tentative d'acquisition du verrou pour {filename} avec lock_path={lock_path}."
        )
        # Create the lock file only once, and reuse it for subsequent acquisitions.
        # try:
        self.__lock = fasteners.InterProcessLock(lock_path)
        # self.__lock = self.__createLockFile(lock_path)
        log.debug(
            f"LockedTaskFile.acquire_lock : Créé le verrou pour {filename} : {self.__lock}"
        )
        try:
            # Try to acquire with short timeout (non-blocking for document apps)
            # Note : Dans taskcoach, lockfile.FileLock ne supporte pas le paramètre blocking, mais supporte le paramètre timeout, et timeout=0.1 est équivalent à un non-blocking.
            # acquired = self.__lock.acquire(blocking=True, timeout=0.1)  # timeout en secondes, pas en millisecondes. blocking n'est pas supporté par lockfile.FileLock, mais timeout l'est, et timeout=0.1 est équivalent à un non-blocking.
            acquired = self.__lock.acquire(
                timeout=0.5
            )  # timeout en secondes, pas en millisecondes. timeout=0.1 est équivalent à un non-blocking.
            log.debug(
                f"LockedTaskFile.acquire_lock : Tentative d'acquisition du verrou pour {filename} a retourné {acquired}."
            )
            if not acquired:
                log.debug(
                    f"LockedTaskFile.acquire_lock : Échec de l'acquisition du verrou pour {filename}, le fichier est verrouillé par un autre processus."
                )
                # fasteners 0.20 conserve le flux ouvert après expiration.
                handle = getattr(self.__lock, "lockfile", None)
                if handle is not None and not handle.closed:
                    handle.close()
                self.__lock = None
                raise LockTimeout(f"File is locked: {filename}")
            log.debug(
                f"LockedTaskFile.acquire_lock : Verrou acquis pour {filename} avec self.__lock={self.__lock}."
            )
            self.__lock_acquired = True
        except LockTimeout:
            log.debug(
                f"LockedTaskFile.acquire_lock : LockTimeout : Le fichier {filename} est verrouillé par un autre processus, verrou non acquis."
            )
            self.__lock_acquired = False
            raise
        except (PermissionError, OSError) as e:
            log.error(
                f"LockedTaskFile.acquire_lock : LockFailed : Impossible d'acquérir le verrou pour {filename} en raison de l'erreur : {e}"
            )
            self.__lock = None
            raise LockFailed(str(e)) from e

    def break_lock(self, filename):
        """
        Briser le verrou sur le fichier de tâches donné.

        Args :
            filename (str) : Le nom de fichier sur lequel briser le verrou.
        """
        log.info(
            f"LockedTaskFile.break_lock : Tentative de briser le verrou pour {filename}."
        )
        # self.__lock = self.__createLockFile(filename)
        # self.__lock.break_lock()
        lock_path = self.__getLockPath(filename)
        log.info(
            f"LockedTaskFile.break_lock : Le chemin du fichier de verrouillage pour {filename} est {lock_path}."
        )
        try:
            if os.path.exists(lock_path):
                log.debug(
                    f"LockedTaskFile.break_lock : Le fichier de verrouillage {lock_path} existe, tentative de suppression."
                )
                os.remove(lock_path)
        except OSError:
            log.error(
                f"LockedTaskFile.break_lock : Erreur lors de la suppression du fichier de verrouillage {lock_path}, il peut être nécessaire de le supprimer manuellement !"
            )
            pass  # If we can't remove it, acquire will fail anyway

    def close(self):
        """
        Fermez le fichier de tâches en libérant le verrou.
        """
        try:
            if self.filename() and os.path.exists(self.filename()):
                self.acquire_lock(self.filename())

            log.info(
                f"LockedTaskFile.close : Fermeture du fichier de tâches {self.filename()} avec verrouillage."
            )
            super().close()
        finally:
            log.info(
                f"LockedTaskFile.close : Relâchement du verrou pour {self.filename()} après la fermeture."
            )
            if self.__lock_acquired:  # Vérifier avant relâche
                self.release_lock()

    def load(self, filename=None, lock=True, breakLock=False):
        path = os.fspath(filename or self.filename())
        if not path or not lock:
            return super().load(path)
        # Un verrou système est libéré à la fin du processus. Ne pas supprimer son inode.
        self.acquire_lock(path)
        try:
            return super().load(path)
        finally:
            self.release_lock()

    def _save(self, destination=None, **kwargs):
        path = destination or self.filename()
        if path:
            self.acquire_lock(path)
        try:
            return super()._save(destination=destination, **kwargs)
        finally:
            self.release_lock()
