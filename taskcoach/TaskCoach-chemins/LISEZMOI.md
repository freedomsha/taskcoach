# Task Coach Tk — ressources et chemins Linux

Base GitHub freedomsha/taskcoach, master 160215978ee7779cd1b7e5e32cd6321352fe59ce.
Construction testée avec les trois patches sur Debian, Python 3.13.5. Le dépôt distant reste inchangé.

## Application

Depuis la racine Git, après extraction, adapter la première ligne. Conserver une copie du profil et des documents avant les essais avec de vraies données. Vérifier git status en premier. Les patches utilisent les chemins depuis la racine du dépôt.

```bash
audit="$HOME/Téléchargements/TaskCoach-chemins"
git status --short
git apply --check "$audit/chemins.patch" && git apply "$audit/chemins.patch"
git add -N taskcoach/taskcoachlib/userpaths.py
git diff --check
```

La commande git add -N rend userpaths.py visible pour git ls-files avant le commit. Inclure ce nouveau fichier dans le prochain commit. Sans lui le lanceur ne pourra pas importer log_dir.

Pour chaque correctif complémentaire, si le changement est déjà intégré, le conserver. En cas de divergence locale, comparer le diff avant de poursuivre. Ne pas forcer l'application.

- dependances.patch reprend le correctif précédent, utile uniquement si tools/pyproject-tk.toml ne comporte pas encore les options graph, dnd et keyring.
- traduction.patch cible le chargeur du commit indiqué. Il fournit Translator.configure, réinitialise le dictionnaire lors d'un changement de langue et lit directement les .po externes via po2dict.parse. Le chargeur précédent supprimait son module temporaire avant son exécution. Si un correctif i18n local fournit déjà ces fonctions, vérifier le comportement avec le test fourni.

```bash
git apply --check "$audit/dependances.patch" && git apply "$audit/dependances.patch"
git apply --check "$audit/traduction.patch" && git apply "$audit/traduction.patch"
```

## Validation hors dépôt

Dans Bash, depuis la même racine et avec audit défini ci-dessus. Il faut Python 3.13 avec Tk et un accès aux paquets. Le script de test emploie un profil temporaire et vérifie que /usr est non inscriptible. Utiliser un compte sans privilèges.

```bash
(
set -eu
work=$(mktemp -d)
echo "$work"
python3.13 -m venv "$work/build"
"$work/build/bin/python" -m pip install build
"$work/build/bin/python" taskcoach/tools/prepare_tk.py "$work/src"
"$work/build/bin/python" -m build --outdir "$work/dist" "$work/src"
python3.13 -m venv "$work/test"
cd "$work"
test/bin/python -m pip install dist/*.whl
test/bin/python -m pip check
chmod -R a-w "$work/test"
trap 'chmod -R u+w "$work/test"' EXIT
test/bin/python -IB "$audit/verifier_chemins.py"
)
```

## Résultats et décisions

- Le paquet construit par prepare_tk.py porte un module témoin _installed_tk.py. Sous Linux, la version Tk installée utilise le profil XDG même si un ancien INI demande une écriture dans le répertoire du programme. Elle masque la case du mode portable. Le démarrage depuis les sources conserve ce mode. Une copie portable ancienne peut être ouverte avec --ini et un chemin accessible en écriture.
- Les chemins conservent la casse et les espaces historiques. Le fichier est $XDG_CONFIG_HOME/Task Coach/TaskCoach.ini. Les modèles et sauvegardes sont sous $XDG_DATA_HOME/Task Coach/templates et backups. Les bases par défaut sont ~/.config et ~/.local/share. Une valeur XDG relative est ignorée dans le paquet Linux.
- La sortie redirigée et le lanceur utilisent $XDG_STATE_HOME/taskcoach/logs, par défaut ~/.local/state/taskcoach/logs. TASKCOACH_LOG_DIR reste prioritaire. Les anciens journaux restent en place.
- --ini sélectionne un fichier et son verrou. Il ne sépare pas les modèles ni les sauvegardes. Une ancienne migration a été reproduite avec un fichier fictif qui a disparu de templates et s'est retrouvé dans templates-old. Le patch empêche cette migration lors du démarrage avec --ini. Il ne fusionne pas automatiquement les données anciennes. Si templates-old existe, fermer les applications, sauvegarder les deux dossiers et comparer les fichiers avant récupération. Ne pas écraser list.pickle ou un modèle existant.
- Sous Tk Linux, un ancien ~/.TaskCoach/TaskCoach.ini est copié si la destination manque, indépendamment de la présence du répertoire des modèles. Les anciens .tsktmpl sont copiés uniquement à la création du dossier cible. Leur ancien index list.pickle n'est pas importé, leur ordre peut donc changer. Le profil XDG existant reste partagé avec wx si wx utilise les mêmes chemins.
- Les fichiers .tsk et les pièces jointes restent aux emplacements choisis. Le répertoire initial du sélecteur de fichiers peut dépendre du dossier courant. Aucun déplacement de document par le correctif.
- Le constructeur sélectionne les .po et .tsktmpl suivis par Git. Il lit le contenu de la copie de travail, utiliser un clone propre pour une publication. Il exclut les modules test_*.py et apply_category_audit.py. Les 52 catalogues, le module d'icônes, le PNG et le fichier desktop sont intégrés. Aucun modèle .tsktmpl ni Welcome.tsk suivi sur cette révision. getDefaultTemplates() renvoie donc une liste vide. Le menu graphique d'un venv ou de pipx n'est pas automatiquement intégré au bureau.
- Essais effectués avec setuptools.build_meta, sdist puis roue reconstruite depuis le sdist. Le paquet installé dans un venv a été rendu non inscriptible. pip check sans anomalie. Voir tests.txt. Le message xprop provient de la détection d'écran. Aucune fenêtre réelle, aucune validation Arch, aucun test de restauration complète des sauvegardes. Le test vérifie les répertoires, le chargement du catalogue et les ressources sans vérifier le rendu des widgets.
