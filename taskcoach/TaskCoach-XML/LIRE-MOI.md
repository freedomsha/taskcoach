# Vérification XML de Task Coach

Base contrôlée le 13 décembre 2026 sur freedomsha/taskcoach, master, 5e261419716d0700579aee97c3ac8a50741b3df9. Ce correctif est à valider sur une copie de travail. Aucun envoi vers GitHub.

## Application

Depuis la racine du dépôt, sur une branche de test, placer le patch à la racine et exécuter

    git apply --check taskcoach-xml.patch
    git apply taskcoach-xml.patch
    cd taskcoach
    python test_xml_integrity.py -v

Si la vérification échoue, arrêter avant application. Le patch contient les 20 tests. Le dossier sources/ contient les mêmes fichiers complets pour consulter ou comparer les modifications. Ne pas cumuler les deux méthodes. Conserver le fichier généré taskcoach/taskcoachlib/persistence/xml/templates.py. S'il manque, une copie du fichier fourni figure dans sources/ au même emplacement. Il est ignoré par Git. Les tests utilisent les dépendances de Task Coach et son fichier TODO.tsk. Ils créent des fichiers temporaires.

## Diagnostic

- application/tkapplication.py, lignes 85 et 416, construit persistence.taskfile.LockedTaskFile. Le taskfile.py joint correspond exactement à persistencetk/taskfile.py. Cette variante inactive reste inchangée. Sa méthode _read lit deux fois et renvoie six valeurs tandis que mergeDiskChanges en attend deux. Son bloc finally de save signale une réussite même après erreur. Ne pas la substituer au module actif.
- Dans persistence/taskfile.py d'origine, la ligne 2410 appelle une méthode stop absente du moniteur. Échec reproduit au premier enregistrement. La ligne 2229 ferme le flux même en cas d'erreur. Sa fermeture peut publier un fichier incomplet. La ligne 2635 supprime la destination avant la réussite de saveas. Les gardes contre une liste vide empêchent de sauvegarder la dernière suppression.
- Le lecteur acceptait un fichier vide, cherchait la version dans les 256 premiers octets et supposait un flux nommé. Les erreurs delta pouvaient être masquées. Le contrôleur fermait les données courantes avant validation du nouveau document.
- Les modèles historiques fournis échouaient avec pyparsing 3.3.2. La correction est dans thirdparty/deltaTime.py.

## Garanties testées et limites

L'écriture passe par un temporaire local, flush, fsync puis os.replace. L'original existant est copié en .bak avant remplacement. Garder une sauvegarde indépendante, car .bak tourne à chaque nouvelle écriture. Un XML vide, mal formé, de mauvaise racine, trop récent ou contenant des identifiants en double détectés est refusé. Un delta vide ou mal formé peut empêcher l'ouverture. Conserver le couple .tsk et .delta pour diagnostic. Les vues reçoivent taskfile.ioFailed en cas d'échec.

Choix volontaire de prudence pour un usage individuel. Le verrou couvre chaque opération. La comparaison SHA-256 bloque la sauvegarde en cas de modification extérieure. mergeDiskChanges recharge seulement un document sans modification locale. La fusion automatique concurrente est donc désactivée. En cas de conflit, utiliser un nouveau nom libre, puis comparer les deux versions. Ne pas forcer le déverrouillage d'un processus actif.

Le .tsk et son .delta sont remplacés séparément. Si le second remplacement échoue, le .tsk peut déjà être actualisé. Conserver aussi le .bak avant toute nouvelle tentative. Pas de garantie face aux coupures électriques, aux écritures externes sans verrou, aux systèmes réseau ou synchronisés. Les temporaires ont des permissions privées. Le changement de fichier sans fermeture peut laisser une ancienne entrée de suivi dans le delta précédent. Les extensions XML inconnues ne sont pas garanties conservées.

Vérification sur une seconde copie propre après git apply, Python 3.12.16, Linux, lxml 6.1.1. Le module desktop installé étant incompatible avec Python 3, get_desktop a été simulé avec la valeur Linux. Notificateur de système de fichiers simulé, planification Tk simulée, contrôleur testé sans fenêtres. Aucune modification du document TODO.tsk du dépôt. Trois cycles sur copie ont conservé les 39 identifiants, les types, les attributs initiaux et les descriptions vérifiées. Voir resultats.txt. Les avertissements de version et de doublons proviennent de tests négatifs. Les avertissements de dépréciation restent à traiter séparément.

Avant usage courant, tester sur Arch Linux avec Python 3.13 dans un dossier isolé. Copier le .tsk, son .delta éventuel et les pièces jointes. Vérifier les dates, les récurrences, les liens, l'affichage, la fermeture puis la réouverture et l'autosauvegarde. La suite historique wxPython, les sessions concurrentes, les anciennes versions autres que les exemples testés et les données personnelles n'ont pas été validées.
