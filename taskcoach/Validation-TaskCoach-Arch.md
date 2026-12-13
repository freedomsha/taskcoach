# Task Coach • Validation fonctionnelle Tkinter v2

**Cible** — Arch Linux, Python 3.13, branche master avec le correctif tkapplication-v2.patch.  
**Exécution** — Date ______  Commit ______  Bureau ______  X11 ou Wayland ______  Testeur ______

Cocher uniquement après observation du résultat. Annoter chaque échec avec son identifiant, le journal et les étapes. Inscrire N/A et la raison pour une fonction indisponible. Un essai non effectué reste en attente. Les blocs utilisent le même terminal Bash depuis la racine du dépôt. Arrêter en cas d’échec inattendu avant de poursuivre.

## 1 • Préparer un profil jetable

Utiliser un terminal ouvert depuis la session graphique, sans sudo. Si nécessaire, activer d’abord l’environnement virtuel 3.13 du projet. Si son exécutable s’appelle seulement python, remplacer la première commande par PY=$(command -v python). Utiliser un chemin absolu. Le nouvel environnement HOME est limité au sous-processus de lancement. Les journaux du lanceur peuvent aussi être créés dans le dépôt. Pour une isolation stricte, utiliser un compte de test séparé.

```bash
PY=$(command -v python3.13)
"$PY" -c 'import sys; print(sys.executable,sys.version); assert sys.version_info[:2]==(3,13)'
test -f taskcoach/taskcoach.py && test -f taskcoach/tests/test_tkapplication.py
git status --short
git rev-parse HEAD
pacman -Q python tk tcl
printf 'Bureau=%s Session=%s DISPLAY=%s Wayland=%s XSMP=%s\n' \
 "$XDG_CURRENT_DESKTOP" "$XDG_SESSION_TYPE" "$DISPLAY" "$WAYLAND_DISPLAY" "${SESSION_MANAGER:+présent}"
"$PY" -m tkinter
"$PY" -c 'import tkinter as t; r=t.Tk(); print(r.tk.call("info","patchlevel"),r.tk.call("tk","windowingsystem")); r.destroy()'
"$PY" -c 'from importlib.util import find_spec; print({x: bool(find_spec(x)) for x in ("pubsub","fasteners","tkinterdnd2","wx")})'
```

- [ ] E01 Le Python sélectionné est bien 3.13.x. La version du paquet système peut être différente. Si Tk échoue, vérifier que ce Python fournit _tkinter et que la session dispose d’un affichage. Fermer la fenêtre de démonstration.
- [ ] E02 Les dépendances du projet sont présentes dans cet interpréteur. Identifier séparément fasteners pour le verrou INI, tkinterdnd2 pour le dépôt externe et wx pour la comparaison facultative.
- [ ] E03 Noter le moteur Tk affiché. Tester aussi sous XWayland si utilisé. Ne pas déduire le moteur Tk de la seule variable XDG_SESSION_TYPE.

```bash
LAB=$(mktemp -d "$HOME/validation-taskcoach.XXXXXXXX")
printf 'Répertoire à conserver pendant les essais = %s\n' "$LAB"
mkdir -p "$LAB"/{home,config,data,cache,state,documents,logs}
INI="$LAB/config/essai.ini"
A="$LAB/documents/Été projet A.tsk"
B="$LAB/documents/Projet B.tsk"
TC=(env HOME="$LAB/home" XDG_CONFIG_HOME="$LAB/config" XDG_DATA_HOME="$LAB/data"
    XDG_CACHE_HOME="$LAB/cache" XDG_STATE_HOME="$LAB/state" PYTHONNOUSERSITE=1)
if [[ -n ${XAUTHORITY:-} ]]; then
    TC+=("XAUTHORITY=$XAUTHORITY")
elif [[ -f "$HOME/.Xauthority" ]]; then
    TC+=("XAUTHORITY=$HOME/.Xauthority")
fi
PROFIL=("${TC[@]}")
"${PROFIL[@]}" "$PY" -c 'import tkinter, pubsub, importlib.util; print("Verrou INI disponible", bool(importlib.util.find_spec("fasteners")))'
TC+=("$PY" -X faulthandler -u taskcoach/taskcoach.py --gui=tk "--ini=$INI")
essaiprojet() {
    local nom=$1 rc
    shift
    "${TC[@]}" "$@" >"$LAB/logs/$nom.log" 2>&1
    rc=$?
    printf '%s — code %s\n' "$nom" "$rc"
    tail -n 12 "$LAB/logs/$nom.log"
    return "$rc"
}
printf '%s\n' "$A" "$B"
```

- [ ] E04 Vérifier que LAB existe et appartient au compte de test. Utiliser uniquement des tâches fictives. Si des dépendances installées dans le profil personnel deviennent invisibles, utiliser un environnement virtuel correctement équipé. Ne jamais copier le fichier INI habituel, qui peut référencer des données réelles.

## 2 • Vérifier la révision et les tests

Si le patch est disponible, contrôler son état depuis la racine. Ces commandes ne modifient aucun fichier.

```bash
PATCH="$HOME/Téléchargements/tkapplication-v2.patch"
sha256sum "$PATCH"
git apply --reverse --check "$PATCH"
```

- [ ] T01 Empreinte attendue 668d21f15251959beda6327c95e35de5b5709cf09e1c2d0ef3931f59c5030d14. Le contrôle inverse réussit sur la v2 exacte. S’il échoue, vérifier les différences locales. Si seule la base d’origine est présente, git apply --check "$PATCH" doit réussir avant intégration. Ne pas superposer v1 et v2.

```bash
set -o pipefail
"$PY" -m compileall -q taskcoach/taskcoachlib/{application,config,domain/date,guitk,persistence,powermgt}
"$PY" taskcoach/tests/test_tkapplication.py -v 2>&1 | tee "$LAB/logs/application.log"
MW=taskcoach/tests/test_mainwindowtk.py
[[ -f "$MW" ]] || MW="$HOME/Téléchargements/TaskCoach-Tk-v2/verification/test_mainwindowtk.py"
"$PY" "$MW" -v 2>&1 | tee "$LAB/logs/fenetre.log"
```

- [ ] T02 Compilation sans erreur. Vérifier tout avertissement nouveau.
- [ ] T03 36 tests application et 19 tests fenêtre, deux bilans OK sans échec ni test ignoré. Adapter MW au dossier d’extraction si besoin. La v2 fournit les 19 tests séparément. Ces tests isolés ne lancent pas l’interface complète.

## 3 • Premier démarrage et préférences

```bash
essaiprojet premier
```

Effectuer D01 à D04 avant de quitter. Chaque commande essaiprojet attend la fermeture. Pour consulter un journal en direct, utiliser un second terminal avec le chemin LAB affiché.

- [ ] D01 Une seule fenêtre principale utilisable, sans fenêtre vide supplémentaire. L’écran de démarrage disparaît, la barre d’état répond et les menus sont accessibles.
- [ ] D02 Vérifier les chemins de sauvegarde et des modèles avant la première écriture. Si un dossier personnel extérieur à LAB est ciblé, interrompre l’essai et utiliser un compte jetable.
- [ ] D03 Désactiver l’enregistrement automatique et les échanges Todo.txt. Créer une tâche « Alpha été », une sous-tâche, une note multiligne, une catégorie et un effort terminé. Enregistrer sous le chemin A affiché, puis vérifier le titre et la disparition de l’indicateur de modification.
- [ ] D04 Redimensionner la fenêtre, déplacer une vue, modifier un séparateur et la position de la barre d’outils. Quitter par le menu. Le processus revient au terminal avec le code 0.

```bash
test -s "$INI" && test -s "$A" && sha256sum "$A" | tee "$LAB/initial.sha256"
grep -Ei '^(lastfile|weekstart|splash|tips|hidewhenclosed|autosave|usesm2)[[:space:]]*=' "$INI"
find "$LAB" -type f -name '*.tsktmpl'
essaiprojet reprise
essaiprojet francais --language=fr_FR "$A"
```

- [ ] D05 Sans argument, A se rouvre avec les données, accents, dimensions et vues attendus. Le chemin lastfile correspond à A. Contrôler aussi les préférences après un second lancement.
- [ ] D06 Tester successivement écran d’accueil activé et désactivé, astuces, démarrage réduit et restauration. Aucun dialogue caché, doublé ou bloquant. Vérifier le premier jour du calendrier dimanche puis lundi.
- [ ] D07 Vérifier la priorité de la langue forcée si la traduction est installée. Les modèles fournis apparaissent dans un dossier vide. Un modèle personnalisé reste intact après redémarrage.
- [ ] D08 Si un dialogue de préférences est ouvert, le fermer par Annuler puis par validation. Seuls les choix validés doivent persister.

## 4 • Ouverture, enregistrement et erreurs

```bash
cp -- "$A" "$B"
printf '%s\n' '<taskcoach><task' > "$LAB/documents/invalide.tsk"
essaiprojet explicite "$B"
essaiprojet priorite "$A"
essaiprojet absent "$LAB/documents/absent.tsk"
essaiprojet illisible "$LAB/documents/invalide.tsk"
essaiprojet multiple "$A" "$B"
```

- [ ] F01 Dans B, ajouter « B uniquement », enregistrer et quitter. L’argument A l’emporte sur le dernier fichier B. Le marqueur de B est absent de A. Contrôler accents et espaces dans le chemin.
- [ ] F02 Fichier absent ou XML tronqué, erreur compréhensible ou création explicitement proposée. Refuser toute création. L’interface reste utilisable, le fichier invalide demeure intact et l’ouverture de A fonctionne ensuite.
- [ ] F03 Deux chemins provoquent une erreur claire. Aucune ouverture silencieuse du mauvais document.
- [ ] F04 Depuis A modifié, demander Ouvrir B puis Annuler à la question d’enregistrement. A reste actif et modifié. Refaire en enregistrant, puis vérifier A et B séparément.
- [ ] F05 Enregistrer sous un troisième nom, annuler une première fois, puis valider. Vérifier titre, fichier récent, chemin de reprise et indépendance de l’original.
- [ ] F06 Ouvrir puis fermer immédiatement plusieurs fois. Aucun rappel tardif ni seconde ouverture. Vérifier le dernier chemin après une fermeture avant chargement.
- [ ] F07 Avec une copie jetable et la surveillance disque activée, modifier le fichier depuis l’extérieur. Vérifier le traitement du changement avec puis sans modifications locales. Aucune perte silencieuse. Répéter surveillance désactivée.

**Échec d’écriture contrôlé**, sur un compte ordinaire. Essayer Enregistrer sous dans le dossier suivant avec un nom neuf, puis enregistrer dans documents.

```bash
mkdir -p "$LAB/interdit"
chmod 500 "$LAB/interdit"
essaiprojet refus "$A"
chmod 700 "$LAB/interdit"
```

- [ ] F08 L’échec est signalé, la tâche reste modifiée et la nouvelle tentative réussit. Vérifier le contenu après réouverture.

## 5 • Fermeture, éditeurs et annulation

Relancer avec `essaiprojet fermeture "$A"` puis utiliser des noms de journaux distincts pour chaque répétition. Désactiver l’enregistrement automatique. Réaliser les trois choix sur des modifications distinctes.

- [ ] Q01 Champ invalide dans un éditeur, puis Quitter. La validation bloque la fermeture et permet de corriger la saisie.
- [ ] Q02 Ajouter « Annuler », Ctrl+Q puis Annuler. La fenêtre reste active, le texte est présent, l’effort continue et un rappel fonctionne. Aucune deuxième demande spontanée.
- [ ] Q03 Ajouter « Ignorer », quitter sans enregistrer et rouvrir. Ce marqueur est absent, les données déjà enregistrées sont présentes.
- [ ] Q04 Ajouter « Conserver », quitter en enregistrant et rouvrir. Le marqueur apparaît exactement une fois.
- [ ] Q05 Nouveau document sans nom, quitter puis demander l’enregistrement et annuler le sélecteur. Le document reste accessible. Vérifier ensuite une sauvegarde réussie.
- [ ] Q06 Tester la croix avec hidewhenclosed actif puis inactif. Dans le premier cas restaurer depuis le bureau. Quitter explicitement doit toujours permettre la sortie.
- [ ] Q07 Répéter rapidement la commande Quitter. Une seule confirmation, une seule destruction de racine, aucun processus bloqué. Relancer immédiatement avec le même INI.

## 6 • Services de persistance

```bash
essaiprojet automatique "$B"
find "$LAB" -type f -name '*.bak' -print
```

- [ ] P01 Activer l’autosauvegarde pour B déjà nommé. Ajouter « Auto 1 », laisser Tk revenir au repos, attendre deux secondes, puis ajouter « Auto 2 ». Avant toute fermeture, vérifier depuis un autre terminal que B a été écrit. Rouvrir et vérifier les deux modifications.
- [ ] P02 Désactiver l’autosauvegarde. Modifier B, attendre, puis quitter sans enregistrer. Vérifier l’absence du marqueur. Tester séparément un document sans nom pour exclure une boîte Enregistrer sous intempestive.
- [ ] P03 Effectuer deux sauvegardes espacées de plus d’une seconde sur un fichier existant. Vérifier la présence d’archives horodatées et leur lecture avec la commande suivante. Deux sauvegardes pendant la même seconde peuvent partager une archive.

```bash
"$PY" - "$LAB" <<'PY'
import bz2, pathlib, sys
root = pathlib.Path(sys.argv[1])
files = sorted(root.rglob("*.bak"), key=lambda f: f.stat().st_mtime)
assert files, "Aucune archive dans le profil de test"
for f in files:
    data = bz2.decompress(f.read_bytes())
    assert data, f
    print(f, len(data))
with (root/"documents"/"restauration.tsk").open("xb") as out:
    out.write(data)
PY
essaiprojet restauration "$LAB/documents/restauration.tsk"
```

- [ ] P04 Vérifier la version antérieure réellement contenue dans la dernière archive. L’original ne doit pas être remplacé. Pour répéter, choisir un autre nom de restauration.
- [ ] P05 Sur B uniquement, activer l’export Todo.txt. Enregistrer une tâche distinctive et contrôler Projet B.txt en UTF-8. Désactiver l’export, activer l’import et ajouter une ligne de test au fichier texte avant réouverture. Contrôler les doublons après deux enregistrements.
- [ ] P06 Désactiver les deux options. Contrôler que le fichier texte ne change plus et qu’une nouvelle ligne externe ne crée aucune tâche.

## 7 • Rappels, efforts, notifications et interface

- [ ] S01 Programmer un rappel à deux minutes. Le reporter une fois puis le fermer. Une seule alerte à chaque échéance, sans blocage pendant une modification de tâche.
- [ ] S02 Démarrer un effort, attendre le seuil d’inactivité configuré et reprendre la souris. Vérifier une seule proposition de traitement et la durée obtenue. Répéter après annulation d’une fermeture.
- [ ] S03 Quitter avant un rappel, puis relancer. Aucun rappel de l’ancienne boucle ne s’exécute après destruction. Vérifier le traitement normal des échéances dépassées.
- [ ] S04 Tester les actions par menu, barre d’outils et raccourci. Contrôler l’état Enregistrer après modification et après sauvegarde. Tester le détachement et le retour d’une vue, puis la restauration au prochain lancement.
- [ ] S05 Demander la vérification des versions deux fois, puis pendant un dialogue modal. L’interface reste réactive et le résultat attend la fin du dialogue. Répéter hors ligne si possible, puis quitter pendant la requête.
- [ ] S06 Les versions peuvent provenir du dépôt amont et ne reflètent pas les commits du fork. Une URL développeurs invalide est ignorée. Consigner ce cas comme non testé pour la réception réelle.
- [ ] S07 Si tkinterdnd2 est installé, vérifier le dépôt externe d’une copie dans une zone compatible. Dans un environnement sans ce module, le démarrage Tk simple doit rester possible. Aucune icône native ni correction orthographique n’est exigée par cette v2.

## 8 • Verrous et signaux Linux

Fermer les autres essais. Le PID doit être celui de la commande directe, sans pipeline. Attendre la fenêtre avant chaque signal. Ne jamais réutiliser un PID après la fin du processus.

```bash
"${TC[@]}" "$A" >"$LAB/logs/principal.log" 2>&1 &
PID=$!
ps -p "$PID" -o pid,stat,etime,args
if "${PROFIL[@]}" "$PY" -c 'import fasteners'; then essaiprojet seconde; fi
```

- [ ] L01 Avec fasteners installé dans le profil effectif, la seconde instance utilisant le même INI doit être refusée. Fermer le message, vérifier le code 1 et contrôler que la première reste intacte. Sans fasteners, sauter le lancement concurrent avec le même INI.
- [ ] L02 Dans la première fenêtre, désactiver l’autosauvegarde et modifier une tâche. Envoyer SIGTERM, puis choisir Annuler dans l’interface.

```bash
kill -TERM "$PID"
```

- [ ] L03 Après annulation, vérifier le PID et modifier encore une tâche. Envoyer SIGINT, choisir Enregistrer puis attendre la fin effective.

```bash
ps -p "$PID" -o pid,stat,args
kill -INT "$PID"
wait "$PID"; printf 'Sortie = %s\n' "$?"
essaiprojet apres_signaux
```

- [ ] L04 Sortie normale, données conservées et verrou libéré. Un fichier .lock résiduel seul ne prouve pas qu’un verrou est actif. Le redémarrage avec le même INI doit réussir.
- [ ] L05 Si SESSION_MANAGER est défini et usesm2 activé, tester XSMP dans une session graphique jetable. Vérifier une demande de sauvegarde avec document propre puis modifié. Aucun succès de sauvegarde fictif si des données restent à enregistrer. Ne pas fermer sa session de travail pour cet essai.
- [ ] L06 Sans gestionnaire de session, démarrage et fermeture ordinaires fonctionnent. Si wx est utilisé, ouvrir une copie distincte avec un INI dédié et vérifier les rappels, sauvegardes, vues et la relecture Tk après fermeture de wx.

```bash
cp -- "$A" "$LAB/documents/wx.tsk"
"${PROFIL[@]}" "$PY" taskcoach/taskcoach.py --gui=wx --ini="$LAB/config/wx.ini" "$LAB/documents/wx.tsk"
essaiprojet retour_tk "$LAB/documents/wx.tsk"
```

Le bloc wx est facultatif. Il réutilise le profil temporaire. Ne pas lancer deux interfaces sur le même document.

## 9 • Bilan et preuves

```bash
grep -nEi 'Traceback|Exception in Tkinter callback|TclError|invalid command name|main thread is not in main loop|cannot join current thread|RecursionError|ERROR|CRITICAL' "$LAB"/logs/*.log
grep -hE '^Ran |^OK|^FAILED' "$LAB/logs/application.log" "$LAB/logs/fenetre.log"
git status --short
printf 'Dossier des preuves = %s\n' "$LAB"
```

- [ ] V01 Comparer les journaux avec les erreurs volontairement provoquées. Un grep sans correspondance retourne 1. Examiner aussi les journaux propres à Task Coach et les exceptions à la fermeture.
- [ ] V02 Répéter trois fois le cycle ouverture, modification, sauvegarde, fermeture et réouverture. Vérifier aucune multiplication des rappels, des alertes ou des processus.
- [ ] V03 Conserver le commit, les versions, les deux bilans de tests et les journaux utiles. Masquer les chemins personnels et données sensibles avant partage.

**Décision** — Bloquer l’intégration en cas de perte de données, écrasement imprévu, annulation ignorée, échec de démarrage, blocage à la sortie, verrou persistant ou régression reproductible des tests. Déclarer la validation partielle si un scénario utilisé au quotidien reste à tester. Documenter séparément les options absentes.

| ID | Résultat observé | Attendu | Journal ou capture | Gravité | Retest |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |
| | | | | | |

**Verdict** ☐ Validé  ☐ Partiel  ☐ Bloqué — Réserves __________________________________
