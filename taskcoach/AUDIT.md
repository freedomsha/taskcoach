# TaskCoach — audit de guitk/dialog (9 décembre 2026)

## Installation et limites

Correctifs proposés à partir des 12 pièces jointes, pas une version intégralement validée. Les fichiers `guitk/dialog/*.py` sont à comparer avec `taskcoach/taskcoachlib/guitk/dialog/` dans ton dépôt. Conserver `iphone.py`, `xfce4warningtk.py` et `__init__.py` du dépôt : ils ne sont pas inclus dans le remplacement. Aucun commit GitHub effectué. Le patch est relatif à la racine du dépôt, sur la base des pièces jointes ; `editor.py` joint diffère de master (blob 938d563dc152b415cadb2ef1c62f1f4fc8871fa5, contre 726ab0185d12284967f46bbe3c82f88aa3491f7c). Appliquer d'abord `git apply --check dialog_corrections.patch` et comparer les différences locales. Sauvegarder le travail avant remplacement.

## Modifications et limites par fichier

| Fichier | Correctifs proposés | Restant à valider ou compléter |
|---|---|---|
| attributesynctk.py | Protocole typé GetValue/SetValue, commandes, protection contre la réentrance, coexistence des bindings, désabonnement PubSub et Publisher | Notifications réelles de chaque attribut, modification multiple, historique annuler/rétablir et erreurs de commandes |
| entrytk.py | DateTime sentinelle, saisie validée, durée signée, montant, pourcentage, choix typé, récurrence avec compteur et jours, couleur et icône | Dates relatives, fin de journée, suggestions avancées, fidélité des formats de police/couleur au domaine, sélecteur de tâches, navigation clavier et compatibilité des méthodes externes |
| editor.py | Création des pages, synchronisation des champs métier, imports tardifs, éditeur non modal à fermeture simple, nettoyage des observations, mémorisation de l'onglet | Intégration de tous les vrais viewers, commandes locales de collage, état mixte de catégories, cycles de prérequis, édition multiple, PathPage/ScrolledPage, stylePriority, apparence dérivée/effective, statut et durée planifiée, raccourcis undo/redo et géométrie de l'éditeur. Ne pas considérer le contrat exhaustif. |
| backupmanagertk.py | Une liste de fichiers, sélection initiale après création, correspondance entre dates et lignes, résultat seulement après réussite, showModal | Appelants externes et vraies archives, restauration en cas d'erreur |
| developer_messagetk.py | Suppression de la réapparition forcée du parent, conservation du message lu | Appelant et modalité imbriquée |
| exporttk.py | Options mémorisées avant destruction, absence de viewer, résultat exploitable après fermeture | Filtrage réel des viewers, colonnes et exporteurs CSV/HTML/iCalendar/Todo.txt |
| preferencestk.py | Application typée des réglages et fermeture cohérente | Tous les réglages réels, formats persistés des listes, pages spécialisées, validation globale et annulation |
| remindertk.py | Durées réelles de rappel, suppression du mock de durée, nettoyage des abonnements | Raccordement au contrôleur, vrais rappels simultanés, commandes et snooze |
| syncpreferences.py | Appel du vrai setter setSyncMLConfig, cadre de dialogue et configuration de travail | Backend SyncML, champs dépendants et sérialisation des données |
| templatestk.py | Répertoire réel des modèles, arborescence et édition en mémoire, vérification des expressions, validation avant sauvegarde | Tests sur copie du vrai dossier, rollback en cas d'échec de save (non transactionnel) |
| toolbartk.py | Objets Python associés aux lignes, séparateurs, ordre et comparaison des commandes par nom unique, aperçu non exécutable | Glisser-déposer, icônes de l'aperçu, persistance sur vraie ToolBar, tests GUI |
| versiontk.py | Ne masque plus la méthode title, version courante distincte de la version distante | Appelants et fermeture modale |
| iphone.py (GitHub uniquement) | Revue des classes SyncTypeDialog et BonjourDialog, pas de remplacement proposé | Contrat avec les appels de synchronisation, modalité et fermeture |
| xfce4warningtk.py (GitHub uniquement) | Revue du Dialog et de l'écriture showsmwarning via Settings, pas de remplacement proposé | Vérification de la fermeture via la croix et démarrage sous XFCE |
| __init__.py | Vide sur master ; à conserver | Aucun changement nécessaire |

## Interfaces à stabiliser avant les viewers

- `editor.AttachmentEditor(parent, items, settings, container, task_file, bitmap=..., columnName=..., items_are_new=...)` : signature conservée ; la construction des vues locales est différée. Même ordre pour les autres éditeurs.
- `Page.entries()` fournit les widgets pour le focus ; `selected()` est le point d'entrée de la réalisation des onglets à viewer ; `close()` libère les observations et `deleteViewer()` doit détacher la vue.
- Les classes locales sont résolues par `editor.__getattr__` et héritent du vrai viewer à la demande ; éviter `from editor import LocalAttachmentViewer` au niveau module dans attachmenttk, ce qui recréerait la boucle. Préférer un import local dans `itemEditorClass()` côté viewer si nécessaire.
- Les modifications du domaine passent par `command.*Command(...).do()`. Le bouton Fermer ne signifie pas Annuler : les modifications validées sont déjà dans le domaine. Les dialogues de paramètres, en revanche, doivent attendre une validation explicite.

## Correctifs externes (non inclus)

1. `guitk/iocontrollertk.py`, récupération après échec de lecture : attendre `dlg.showModal()` avant de consulter `dlg.restoredFilename()` (sinon résultat encore vide). Exemple :
   ```python
   dlg = BackupManagerDialog(self.__parent_window, self.__settings, filename)
   if dlg.showModal() == 'OK' and dlg.restoredFilename():
       self.__parent_window.after(10, self.open, dlg.restoredFilename())
   ```
2. `guitk/remindercontrollertk.py` : `__showReminderDialog` utilise encore une messagebox. Raccorder le vrai ReminderDialog et vérifier la responsabilité du snooze pour éviter le double traitement.
3. `guitk/viewer/attachmenttk.py` et les autres viewers : vérifier signatures des constructeurs locaux, paramètres settingsSection, provenance de la collection, `refresh`, `detach`, commandes ajouter/supprimer/couper/coller, états cochés, et réouverture des éditeurs sans abonnements résiduels. Ne pas remplacer un viewer réel par une maquette.
4. Comparer les nouvelles fonctions métier du fichier `gui/dialog/editor.py` wx avec le port Tk : PathPage, ScrolledPage, style priority, durée planifiée, apparence effective et dérivée. Ce sont des lacunes réelles, pas des fonctionnalités déclarées implémentées.

## Tests effectués

- Compilation des 12 fichiers proposés : succès.
- 12 tests isolés Tk sous Xvfb : succès. Doubles du domaine, du bus d'événements et de BackupManifest utilisés seulement dans le script de test ; aucun lancement complet de TaskCoach ni vraie écriture de sauvegarde. Ces tests vérifient l'import de l'éditeur sans charger les viewers, pas sa construction complète.

Exécution dans le répertoire extrait :

```sh
python -m compileall -q guitk/dialog
xvfb-run -a python tests/test_dialog_isolated.py
```

Tests complémentaires indispensables sur une copie d'un fichier .tsk : ouvrir chaque éditeur, modifier chaque champ, vérifier le domaine puis undo/redo, ouvrir deux éditeurs simultanés, supprimer un objet édité, changer d'onglet et fermer/réouvrir ; tester tous les dialogues indépendants, sauvegardes et modèles dans un dossier de test. Vérifier les paramètres avec le vrai Settings et le fichier ini. La réussite des tests isolés ne garantit pas la parité avec wxPython.
