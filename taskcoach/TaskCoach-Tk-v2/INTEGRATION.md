# Task Coach sous Tkinter

Le correctif vise freedomsha/taskcoach sur master, avec le correctif MainWindow déjà intégré. Le fichier tkapplication.py joint a pour identifiant Git 5d2cfe4fa539f4bf44d8a7f72791afc612a816d7. Les dix fichiers existants sont identifiés par leurs empreintes dans le patch. Deux modules et un fichier de tests sont ajoutés.

## Installation

Depuis la racine du dépôt, après avoir enregistré tes changements locaux, remplace le chemin du patch si nécessaire.

```bash
git apply --check ~/Téléchargements/tkapplication-v2.patch &&
git apply ~/Téléchargements/tkapplication-v2.patch
python taskcoach/tests/test_tkapplication.py
python taskcoach/tests/test_mainwindowtk.py
git status --short
```

Le second fichier de tests provient du correctif précédent. Les fichiers complets du dossier taskcoach sont fournis pour comparaison. Le patch suffit. Pense à inclure les nouveaux fichiers application/tknotifications.py, powermgt/xsmtk.py et tests/test_tkapplication.py lors du commit. Pour retirer ce correctif avant toute autre modification, utilise git apply --reverse --check puis git apply --reverse avec le même chemin de patch.

## Essai sous Arch Linux

Utilise une copie d’un fichier .tsk, dans un répertoire temporaire, avec une configuration distincte. Un fichier INI distinct ne sépare pas forcément les répertoires de sauvegardes et de modèles. Les préférences Todo.txt peuvent entraîner des écritures si elles sont activées.

1. Lance Task Coach avec --gui=tk et --ini=/chemin/essai.ini. Vérifie le chargement du fichier indiqué puis la réouverture au prochain lancement.
2. Vérifie le démarrage avec et sans écran d’accueil, la réduction initiale et le retour depuis la barre des tâches.
3. Désactive temporairement la sauvegarde automatique sur la copie. Modifie une tâche, utilise Ctrl+Q puis Annuler. Vérifie que le suivi des efforts reste actif. Réessaie et enregistre. Vérifie le fichier, les vues et la taille après redémarrage.
4. Réactive la sauvegarde automatique. Modifie une tâche et contrôle la sauvegarde compressée et la réouverture des modifications. Les anciennes archives sont conservées sur place. Deux enregistrements dans la même seconde conservent la première archive de cette seconde.
5. Contrôle les rappels, le menu de vérification des versions et la fermeture par SIGTERM. Si fasteners est disponible, un second lancement utilisant le même INI doit être refusé.
6. Si tu utilises aussi wxPython, vérifie la lecture du même fichier de test et la planification. Les modules de persistance et le planificateur sont partagés.

## Portée de la validation

36 tests isolés et 19 tests antérieurs réussis avec Python 3.12. Exécution de minuteries avec Tcl sans serveur graphique. Le réseau, les contrôleurs graphiques et plusieurs dépendances sont simulés. Le patch et son inverse ont été contrôlés sur une copie des sources GitHub. Les essais ne couvrent pas la session X11 réelle, les interactions graphiques, wxPython ni un appel réseau réel.

Le planificateur emploie after sous Tk et conserve Twisted pour les autres interfaces. L’intégration XSMP est conditionnée par usesm2 et SESSION_MANAGER. Elle ne confirme pas une sauvegarde si des modifications restent en attente. L’adresse de messages développeurs fournie par meta.data est mal formée. La vérification ignore cette valeur tant qu’une source valide n’est pas configurée. Pour les versions, le code utilise le dernier release public du dépôt amont taskcoach/taskcoach lorsque version_url est mal construite. Cette source ne suit pas les commits du fork. Il n’y a pas d’icône de notification native ni de nouveau moteur orthographique.

Cette version remplace le patch précédent et part du même état de master. Ne pas cumuler les deux. Elle conserve le chemin précédent si aucun fichier n’a été chargé, tente encore l’écriture du fichier INI après une erreur de disposition et réinitialise initialized à l’arrêt. Les 19 tests de fenêtre sont fournis séparément dans verification, à lancer depuis la racine du dépôt si le fichier de tests précédent est absent.
