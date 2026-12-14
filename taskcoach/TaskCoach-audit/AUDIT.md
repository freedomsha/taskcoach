# Task Coach Tk sous Linux — audit du 14 décembre 2026

Référence freedomsha/taskcoach, master, 46335f4c77ed7e1830958dbe14cea0e0a5fef77e.
Les chemins ci-dessous sont relatifs au dossier taskcoach/ sauf indication contraire.
Conclusion : construction expérimentale possible. Publication prématurée.

## Appliquer depuis la racine du dépôt

Décompresser les quatre fichiers ensemble, puis adapter le premier chemin.

```bash
audit="$HOME/Téléchargements/TaskCoach-audit"
git apply --check "$audit/distribution.patch" && git apply "$audit/distribution.patch"
# Seulement si l'ancien chargeur est toujours présent
git apply --check "$audit/catalogues.patch" && git apply "$audit/catalogues.patch"
git diff --check
```

Le second patch cible le chargeur original. Si TaskCoach-i18n.patch est déjà intégré,
ne pas le superposer. Vérifier que le chargeur lit taskcoachlib.i18n.fr et les valeurs str,
et que po2dict.parse renvoie le dictionnaire et l'encodage. Si le nouveau chargeur
requiert exclusivement des .po ou .mo, adapter la préparation avant diffusion.
Les nouveaux fichiers tools/ doivent être ajoutés au prochain commit.

## Construire et vérifier sur Arch

Utiliser Python 3.13 avec Tk et le module venv. Depuis la racine Git, dans Bash,
exécuter dans un sous-shell pour arrêter au premier échec. La résolution des
dépendances nécessite un index Python accessible. Le dossier temporaire est conservé.

```bash
(
set -eu
work=$(mktemp -d)
echo "$work"
python3.13 -m venv "$work/build"
"$work/build/bin/python" -m pip install build
python3.13 taskcoach/tools/prepare_tk.py "$work/src"
"$work/build/bin/python" -m build --outdir "$work/dist" "$work/src"
python3.13 "$audit/verifier.py" "$work"/dist/*.whl
python3.13 -m venv "$work/test"
"$work/test/bin/python" -m pip install "$work"/dist/*.whl
"$work/test/bin/python" -m pip check
mkdir "$work/home"
cd "$work"
unset PYTHONPATH PYTHONHOME
export HOME="$work/home" XDG_CONFIG_HOME="$work/home/.config"
export XDG_DATA_HOME="$HOME/.local/share" XDG_STATE_HOME="$HOME/.local/state"
export XDG_CACHE_HOME="$HOME/.cache"
"$work/test/bin/python" -c 'import tkinter, importlib.util as u; assert u.find_spec("wx") is None'
"$work/test/bin/taskcoach-tk" --help
"$work/test/bin/taskcoach-tk" --gui tk
)
```

Pour X11 conserver si nécessaire XAUTHORITY vers le fichier d'origine avant de
changer HOME. Utiliser une session graphique de test et uniquement une copie de .tsk.
Vérifier le français, l'ouverture d'un chemin avec espaces, la sauvegarde, la réouverture,
les rappels, la fermeture sans processus résiduel et la présence des logs sous XDG_STATE_HOME.
Contrôler aussi les préférences et la migration dans un profil séparé. Le nom distinct du
lanceur ne sépare ni les préférences ni les verrous des fichiers de l'édition wx.

## Décisions par fichier

| Fichier ou cible | Diagnostic et changement |
|---|---|
| ../requirements.txt | Mélange les deux interfaces et la construction. Garder pour l'historique. La nouvelle liste retire wxPython, wxhelper, SquareMap et setuptools à l'exécution. Les 23 autres distributions forment une liste prudente à résoudre et réduire après tests. |
| pyproject.toml et setup.py:23,81 | Black seul dans le TOML. Le setup importe meta, puis config et pubsub avant de connaître le nom du paquet. Il inclut buildlib. Le TOML séparé dans tools/ évite d'exécuter setup.py. Ne pas lancer pip install . dans l'ancien dossier. |
| taskcoachlib/meta/data.py:28,29,191 | Version de base 2.0.0, format .tsk 38, ancien minimum Python 2.6. Lecture statique de la première affectation de version, suffixe .dev0 choisi pour les essais. Aucun changement de format. Réconcilier la version affichée et la version publiée avant diffusion. |
| taskcoach.py et config/arguments.py:118 | Tk est déjà choisi par défaut. main() partage la configuration des logs et le traitement des erreurs avec le script. Suppression du secours pyshared. TASKCOACH_LOG_DIR reste prioritaire. Le lanceur source conserve --gui wx, non pris en charge dans la roue sans wx. |
| sitecustomize.py:5 | Importe wx et crée une application si Python le charge. Exclu de la roue. À déplacer dans les tests wx et ne jamais exporter le dossier source dans PYTHONPATH pour les tests installés. |
| Makefile:60,199–239,253 et fixinit.py | prepare dépend des anciens générateurs. L'extraction NTLM cible une archive absente alors que les modules sont suivis sous thirdparty/ntlm. Éviter les modifications de sources pendant la construction. |
| icons.in, guitk/icons.py | L'ancienne cible produit gui/icons.py. Le module Tk est déjà suivi. Le préparateur extrait son PNG 128 par lecture AST sans charger Tk. L'ancien MANIFEST Debian nomme icons.in/taskcoach.png absent. |
| templates.in/make.py et persistence/__init__.py:28 | Import obligatoire de xml.templates absent du clone. La préparation produit getDefaultTemplates() depuis les .tsktmpl locaux. Aucun modèle suivi. Construire depuis un clone propre pour ne pas inclure de modèle personnel. Restaurer les modèles distribuables avant de promettre ceux d'origine. |
| i18n.in/make.py, i18n/po2dict.py et i18n/__init__.py:92,200 | 52 fichiers .po, aucun fr.py suivi. Génération hors sources. Ancien import absolu de fr et décodage de str incorrects. Correctif séparé pour le chargement relatif et les valeurs texte ou octets. L'ordre d'initialisation des préférences reste à tester. |
| taskcoachlib/__init__.py et thirdparty/ | Le dossier tiers passe en tête de sys.path. Conserver provisoirement les modules Python, y compris les anciens modules wx. Migrer ensuite les imports vers des noms qualifiés et retirer les copies inutiles après tests. Vérifier notamment desktop3, tkfontchooser, lockfile, les modules natifs et les licences. |
| pymake.py:26,166 et buildlib/ | Import direct de wx, collecte wxstd.mo, commandes distutils. À réserver au circuit historique. |
| buildlib/bdist_deb.py:150–154,292 et build.in/debian | Anciens défauts Python 2.6 et wx 3, CDBS, AppData taskcoach.py. Refaire avec les outils Debian Python 3 et renommer le binaire dans AppData. |
| build.in/fedora et opensuse | Les deux spec exigent wx et installent taskcoach.py. Repartir de la roue, déclarer Tk et les dépendances natives de chaque distribution. |
| AppImageBuilder.yml.in:11,30,41,51 | Python 2.7 et wxGTK. Écarter cette recette pour l'objectif Python hôte. |
| Makefile, build.in/windows, portableapps, winpenpack | Cibles py2exe, py2app/DMG, portables et anciens PPA hors périmètre Linux. Ne pas les lancer pour Tk. Aucun test de ces plateformes. |
| release.py, buildbot, ../.github/workflows | Ancien script avec FTP et courriel. Aucun envoi effectué. Les workflows présents sont CodeQL et Qodana. Ajouter un travail de construction depuis un clone vierge et un essai graphique avant toute publication automatique. |
| build.in/linux_common/taskcoach.desktop | Ancien Exec=taskcoach.py. Le nouveau fichier parallèle garde %f. La roue dépose l'icône et le lanceur dans le préfixe d'installation. Dans pipx ou un venv ils ne sont pas automatiquement visibles dans le menu. |

## Vérifications et limites

- Échec reproduit de python setup.py --name et erreur de métadonnées pendant make -n prepare.
- Construction locale via setuptools.build_meta 84.2.1 sous Python 3.12.16, archive source décompressée puis roue reconstruite. Installation technique avec pip --target --no-deps --ignore-requires-python sous 3.12 uniquement pour extraire et générer le script. Exécution du script avec Python 3.13 hors dépôt. Échec sur pubsub absent. Ne pas contourner les contraintes sur la machine cible.
- verifier.py a compilé 532 modules sous 3.13. Avertissement de chaîne dans thirdparty/wmi-old.py:856. Métadonnées, lanceur, icône, modèles et dictionnaire français contrôlés. Aucun test complet de résolution, d'interface ou de publication. Les commandes avec python -m build ci-dessus constituent le test cible.
- La préparation requiert Git et copie les fichiers Python suivis depuis la copie de travail. Elle n'inclut ni sitecustomize, ni les anciens .pyd Windows, ni les archives de travail. Le sdist produit contient les modules générés. Pour une diffusion publique joindre également les sources de génération, les catalogues originaux, le texte de licence et les notices des composants tiers après vérification. COPYRIGHT.txt seul ne constitue pas cet inventaire.
- Étape suivante après validation : PKGBUILD avec installation dans un répertoire de paquet, contrôle du menu, des types MIME et de la désinstallation. Un nom différent ne suffit pas pour installer deux paquets système fournissant taskcoachlib au même emplacement. Prévoir un conflit explicite ou un répertoire privé.
