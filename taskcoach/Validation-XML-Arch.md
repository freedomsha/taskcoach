# Task Coach • Validation XML sous Arch Linux et Python 3.13

13 décembre 2026 · Référence Git 5e261419716d0700579aee97c3ac8a50741b3df9

## 1. Préparer l'essai

Fermer Task Coach. Extraire entièrement l'archive dans un dossier de travail. Utiliser un terminal de la session graphique habituelle et le compte courant. Aucun sudo. Garder les fichiers personnels hors de l'essai. Ne pas lancer deux interfaces en parallèle.

Depuis le dossier contenant valider.sh, adapter le chemin du dépôt si nécessaire. Choisir le Python de l'environnement Task Coach qui contient les dépendances. Dans un environnement virtuel déjà activé, utiliser PYTHON313="$VIRTUAL_ENV/bin/python".

```bash
DEPOT="$HOME/Téléchargements/src/task-coach-git"
export PYTHON313="$(command -v python3.13)"
"$PYTHON313" -c 'import sys,tkinter as tk; print(sys.executable,sys.version,tk.TkVersion)'
git -C "$DEPOT" status --short
git -C "$DEPOT" rev-parse HEAD
bash valider.sh "$DEPOT"
```

Le script exige Python 3.13, Git, Bash, tar et les outils usuels GNU. Il extrait le répertoire taskcoach du dernier commit dans un nouveau dossier privé sous /tmp. Les changements non commités sont exclus. Il applique le patch uniquement dans cette copie, ou reconnaît le patch déjà intégré. Il utilise le templates.py fourni si ce fichier généré manque. Il redirige HOME et les répertoires XDG de configuration et de données. Cette isolation ne protège pas un fichier personnel que tu ouvrirais explicitement.

Si le patch est partiel ou incompatible, consulter application.log. Pour reproduire la référence lorsque ce commit existe localement, exécuter la commande suivante. Ce résultat valide uniquement cette révision corrigée.

```bash
bash valider.sh "$DEPOT" 5e261419716d0700579aee97c3ac8a50741b3df9
```

En cas d'import manquant, vérifier l'interpréteur et les dépendances du projet. Les paquets installés uniquement dans ~/.local peuvent être invisibles avec le profil temporaire. Préférer un environnement virtuel Python 3.13 déjà fonctionnel. Pour le module desktop, le dépôt mentionne desktop3. En cas d'erreur Tk, tester "$PYTHON313" -m tkinter dans la session graphique. Ne pas contourner les erreurs en changeant de version Python ou en installant une simulation.

## 2. Lire le résultat automatique

Attendre deux lignes OK, après 20 puis 2 tests, et le message final de réussite. Vérifier la révision, le chemin du module persistence/taskfile.py et les versions dans rapport.log. Consulter tests.log et linux.log en cas de doute. Les avertissements de doublons et de version future sont attendus dans test_bad_input.

- Les 20 tests couvrent notamment les objets liés, la suppression finale, les deux modèles, les erreurs, les conflits et trois cycles sur TODO.tsk. Le contrôleur s'exécute sans fenêtre. La surveillance de fichiers et la planification Tk sont simulées.
- Le test de verrou prend réellement le verrou dans un second processus puis vérifie la reprise après sa libération.
- Le dernier test simule un refus de remplacement du delta après publication du document. Il doit constater une erreur, le maintien de l'état modifié, un .tsk déjà actualisé et le contenu initial dans le .bak. Ce succès confirme une limite de l'écriture en deux fichiers.

## 3. Vérifier l'interface réelle

Copier le chemin exact affiché par le script à la place du chemin d'exemple. Garder le même LAB pour toute la série. Relancer valider.sh créerait un nouveau dossier.

```bash
LAB=/tmp/taskcoach-xml.XXXXXXXX
cd "$LAB/essais"
bash "$LAB/interface.sh" 2>&1 | tee -a "$LAB/interface.log"
```

Le lanceur utilise taskcoach.py --gui=tk --ini avec un profil dédié. Si une ancienne session personnelle apparaît, arrêter immédiatement. Dans un autre terminal, définir le même LAB et se placer dans "$LAB/essais" pour les commandes de contrôle.

| Essai | Manipulation | Critère de réussite |
|---|---|---|
| A • Ouverture | Désactiver l'enregistrement automatique. Ouvrir Été & tâches.tsk. Retirer les filtres et déplier les branches. | Les vues répondent. La référence XML comprend 14 tâches, 12 efforts, 8 catégories et 5 notes. Le nombre de lignes visibles peut différer. |
| B • Enregistrer sous | Enregistrer sous copie.tsk. Ajouter une tâche « Été & <Lune> », une sous-tâche, une note multiligne, une catégorie, un prérequis, un effort terminé et le lien vers note.txt. Régler une échéance, une récurrence et un rappel futur. Enregistrer et quitter. | Aucun message d'erreur. Le titre ou le chemin actif indique copie.tsk. La commande cmp ci-dessous confirme que le fichier source est intact. |
| C • Redémarrage | Relancer interface.sh. Ouvrir copie.tsk et vérifier chaque élément de B, dates et heures comprises. Modifier la priorité, enregistrer et rouvrir deux fois. | Valeurs, liens et hiérarchie conservés, sans doublons. Contrôler aussi le contenu de la pièce jointe. |
| D • Lecture invalide | Avec copie.tsk enregistré, ouvrir successivement tronque.tsk et futur.tsk. Refuser toute restauration proposée. | Une erreur claire à chaque fois. Le document précédent reste actif, éditable et enregistrable. Aucun gel des vues. |
| E • Annulation | Modifier le sujet puis demander la fermeture et choisir Annuler. Annuler aussi un Enregistrer sous. | Le document reste modifié, le chemin inchangé. Enregistrer ensuite normalement. |
| F • Autosauvegarde | Activer l'option, modifier le sujet en AUTO-313 et laisser la boucle Tk tourner. Contrôler le disque depuis un autre terminal avant de fermer. | Le sujet apparaît sans Ctrl+S ni fermeture. Si absent après 30 s, vérifier l'option et les journaux. Désactiver l'option pour la suite. |
| G • Dernière suppression | Créer un document vierge avec une seule tâche, enregistrer sous unique.tsk, supprimer définitivement la tâche, purger si nécessaire, enregistrer, quitter et rouvrir. | Le document reste vide et lisible. Le .bak précédent contient encore la tâche avant tout nouvel enregistrement. |
| H • Conflit | Ouvrir une nouvelle copie conflit.tsk obtenue avec la commande ci-dessous. Modifier le sujet en mémoire, puis ajouter un espace final au XML depuis le terminal. Demander Enregistrer. | Aucune écriture silencieuse sur la version externe. Conserver les changements locaux sous recuperation.tsk. Vérifier l'empreinte externe. Une alerte préalable de modification est possible. |

Commandes à utiliser au moment indiqué, depuis le dossier essais.

```bash
# B, après fermeture. Aucune sortie et code 0 attendus.
cmp -- "Été & tâches.tsk" "$LAB/reference/original.tsk" && echo "Source intacte"
# F, avant fermeture
grep -Fq 'AUTO-313' copie.tsk && echo "Autosauvegarde visible"
# H, avant ouverture
cp "$LAB/reference/original.tsk" conflit.tsk
# H, après modification dans la fenêtre et avant Enregistrer
printf '\n' >> conflit.tsk
sha256sum conflit.tsk > externe.sha256
# H, après tentative de sauvegarde
sha256sum -c externe.sha256
```

Si le .delta échoue, interrompre les essais. Avant de réessayer, préserver séparément une copie du .tsk, du .tsk.delta et du .tsk.bak disponibles. Une nouvelle sauvegarde peut remplacer le .bak. Garder les modifications en mémoire sous un nom neuf si possible. Ne pas effacer de verrou pour forcer un accès.

## 4. Décider et consigner

Valider uniquement la révision effectivement testée si les 22 tests passent et si A à H sont conformes. Un contrôle omis reste à valider. Toute perte de données, fausse confirmation, erreur inexpliquée ou écrasement externe bloque l'utilisation courante. La fusion automatique concurrente est désactivée par le correctif. Le test de verrou ne garantit pas la synchronisation entre machines.

Avant de passer à tes données, conserver une sauvegarde indépendante. Répéter B et C sur un duplicata représentatif avec son delta et ses pièces jointes copiés. Ne modifier aucune pièce jointe liée par chemin absolu. Les essais sous /tmp ne qualifient pas un dossier réseau ou synchronisé. Conserver les résultats utiles avant redémarrage, car /tmp peut être vidé.

| Fiche à remplir | Résultat |
|---|---|
| Date, commit, version Python, Tk et système de fichiers | |
| Tests de base / 20 et Linux / 2 | |
| A / B / C / D | |
| E / F / G / H | |
| Copie représentative et limites restantes | |
| Décision et premier échec reproductible | |

Pour transmettre un diagnostic, joindre le résultat et l'extrait utile des journaux après suppression des noms, chemins et contenus privés. Les fichiers de tâches personnels ne sont pas nécessaires.

## Contrôle effectué lors de la préparation

Debian 13, Python 3.13.5, Tk 8.6, desktop3 0.5.4, lxml 5.4.0, pyparsing 3.3.3. Les 22 tests ont réussi sur la référence corrigée. L'affichage était indisponible. Les essais graphiques et Arch Linux restent à valider sur ton poste.
