# Task Coach Tk — dépendances Linux

Référence GitHub 160215978ee7779cd1b7e5e32cd6321352fe59ce. Appliquer sur la branche contenant déjà tools/prepare_tk.py. Le patch ne touche ni aux fichiers .tsk, ni à la traduction, ni aux recettes wx. Les options changent les fonctions disponibles par défaut.

## Reproduire sur Arch

Décompresser l'archive, ouvrir Bash à la racine du dépôt et adapter le chemin et le nom de l'interpréteur Python 3.13 avec Tk. L'installation télécharge des paquets. Le dossier temporaire est affiché et conservé.

```bash
(
set -eu
audit="$HOME/Téléchargements/TaskCoach-dependances"
git apply --check "$audit/dependances.patch"
git apply "$audit/dependances.patch"
git diff --check
work=$(mktemp -d)
echo "$work"
python3.13 -c 'import tkinter'
python3.13 -m venv "$work/build"
"$work/build/bin/python" -m pip install build
"$work/build/bin/python" taskcoach/tools/prepare_tk.py "$work/src"
"$work/build/bin/python" -m build --wheel --outdir "$work/dist" "$work/src"
cd "$work"
wheel=$(realpath dist/*.whl)
python3.13 -m venv clean
python3.13 -m venv full
clean/bin/python -m pip install "$wheel"
full/bin/python -m pip install "$wheel[graph,dnd,keyring]"
clean/bin/python -m pip check
full/bin/python -m pip check
clean/bin/python -I "$audit/verifier_tk.py"
full/bin/python -I "$audit/verifier_tk.py" --complet
)
```

Depuis le dossier temporaire, ouvrir ensuite full/bin/taskcoach-tk --gui tk -l fr puis clean/bin/taskcoach-tk --gui tk -l fr dans une session de test distincte avec une copie de fichier. Vérifier création, sauvegarde, réouverture, fermeture, notification de changement de fichier et traduction. En complet, essayer le graphe, un dépôt de fichier externe et le trousseau. Un venv ne sépare pas les préférences utilisateur. Pour annuler le patch depuis la racine, utiliser git apply -R --check puis git apply -R avec le même chemin.

## Décisions

Les 15 distributions directes Linux constituent un socle prudent, pas une preuve de minimalité.

| Groupe | Motif |
|---|---|
| Pypubsub, Pillow, desktop3 | settings.py, guitk/icons.py et render.py |
| fasteners, lockfile, lxml | Verrouillage et lecture XML. Conserver les deux bibliothèques de verrouillage pendant la migration. |
| tkcalendar, tkfontchooser | thirdparty/tkdatetimectrl.py et widgetstk/fontpickertk.py |
| python-dateutil, chardet, pyparsing | CSV, messagerie et thirdparty/deltaTime.py |
| Twisted, watchdog | filesystem/__init__.py importe fs_inotify sous Linux qui importe Twisted. Watchdog est conservé pour maintenir la surveillance même si le code prévoit un repli. |
| pyxdg, six | Chemins XDG dans settings.py et code NTLM embarqué. Pas nécessairement chargés au premier import. |
| graph | igraph active taskinterdepsviewer dans factorytk.viewerTypes(). |
| dnd | tkinterdnd2 pour les dépôts externes. Le repli utilise tkinter.Tk. |
| keyring | keyring et SecretStorage sous Linux. Sans option, passwordtk utilise un cache en mémoire. Un service de trousseau fonctionnel reste nécessaire pour la persistance. |
| gntp | Import Growl limité par notify/__init__.py à Windows et macOS. Plateformes non testées. |
| authlib, oauth2 | Deux imports Authlib inutilisés retirés du modèle. Aucune référence OAuth2 trouvée dans taskcoachlib. |
| future | Suppression de timedelta inutilisé et de l'installation globale des alias Python 2 dans macmailtk. Les modules wx conservent leurs imports. |

## Périmètre des tests

Roue construite par setuptools.build_meta, installée avec résolution des dépendances dans deux venv Python 3.13.5 sous Debian Linux, hors dépôt. Les deux pip check et verifier_tk.py passent. clean.txt et full.txt indiquent les versions observées hors Task Coach, sans imposer de verrouillage. Le test suppose un environnement vierge. Il contrôle les imports, les options, un libellé du catalogue français et les commandes --version et --help. Il ne valide pas les opérations métier. Le lancement graphique de base atteint RootWindow puis échoue faute de DISPLAY. Un message xprop sans écran est possible. Aucune validation Arch ni publication.

imports.csv contient 415 occurrences d'import hors bibliothèque standard et hors espace taskcoachlib après correction, relevées par AST dans le lanceur et les 479 fichiers Python suivis sous taskcoachlib. Inclut wx, code embarqué, anciennes plateformes, exemples et noms locaux. La colonne de niveau supérieur signifie enfant direct du module. Les imports conditionnels, locaux et protégés sont marqués non. Les chargements dynamiques ne sont pas inclus. Ne pas convertir automatiquement cet inventaire en requirements.txt.
