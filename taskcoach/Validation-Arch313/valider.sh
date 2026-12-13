#!/usr/bin/env bash
set -euo pipefail
umask 077
kit=$(cd -- "$(dirname -- "$0")" && pwd -P)
src=$(git -C "${1:-.}" rev-parse --show-toplevel)
rev=$(git -C "$src" rev-parse --verify "${2:-HEAD}^{commit}")
py=$(command -v "${PYTHON313:-python3.13}") || { echo "Indiquer PYTHON313 avec le chemin absolu de Python 3.13"; exit 2; }
[[ $py = /* ]] || { echo "Chemin absolu requis"; exit 2; }
env -u PYTHONPATH -u PYTHONHOME "$py" -I -c 'import sys; print(sys.version); sys.exit(0 if sys.version_info[:2]==(3,13) else "Python 3.13 requis")'
lab=$(mktemp -d /tmp/taskcoach-xml.XXXXXXXX)
echo "Dossier de validation $lab"
exec > >(tee "$lab/rapport.log") 2>&1
trap 'echo "Échec ligne $LINENO. Vérifier rapport.log dans $lab" >&2' ERR
echo "Commit testé $rev"
echo "Modifications locales et fichiers non suivis exclus."
grep '^PRETTY_NAME=' /etc/os-release || true
mkdir -p "$lab"/{code,profil,essais,reference}
git -C "$src" archive "$rev" taskcoach | tar -xf - -C "$lab/code"
cd "$lab/code"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
export GIT_CEILING_DIRECTORIES="$lab"
if git apply --check "$kit/taskcoach-xml.patch" 2> "$lab/application.log"; then
    git apply "$kit/taskcoach-xml.patch"
    echo "Patch appliqué dans la copie."
elif git apply --reverse --check "$kit/taskcoach-xml.patch" 2>> "$lab/application.log"; then
    echo "Patch déjà intégré."
else
    echo "Patch incompatible ou partiel. Voir application.log. Aucun test exécuté."
    exit 3
fi
cd taskcoach
tpl=taskcoachlib/persistence/xml/templates.py
if [[ ! -e $tpl ]]; then cp "$kit/templates.py" "$tpl"; echo "Modèles fournis utilisés."; fi
cp TODO.tsk "$lab/reference/original.tsk"
cp TODO.tsk "$lab/essais/Été & tâches.tsk"
chmod 400 "$lab/reference/original.tsk"
printf '<tasks><task' > "$lab/essais/tronque.tsk"
printf '<?taskcoach tskversion="999"?><tasks/>' > "$lab/essais/futur.tsk"
printf 'Pièce jointe de validation\n' > "$lab/essais/note.txt"
printf 'py=%q\nlab=%q\n' "$py" "$lab" > "$lab/profil.sh"
cat >> "$lab/profil.sh" <<'ENV'
unset PYTHONPATH PYTHONHOME
if [[ -z ${XAUTHORITY:-} && -f "$HOME/.Xauthority" ]]; then export XAUTHORITY="$HOME/.Xauthority"; fi
export HOME="$lab/profil" XDG_CONFIG_HOME="$lab/profil/config" XDG_DATA_HOME="$lab/profil/data"
export XDG_CACHE_HOME="$lab/profil/cache" XDG_STATE_HOME="$lab/profil/state"
cd "$lab/code/taskcoach"
ENV
source "$lab/profil.sh"
echo "Interpréteur $py"
"$py" - <<'PY'
import sys,tkinter as tk,importlib.metadata as md
print('Tk', tk.TkVersion)
for pkg in ('desktop3','lxml','pypubsub','fasteners','pyparsing','twisted','lockfile'):
    try: print(pkg,md.version(pkg))
    except md.PackageNotFoundError: print(pkg,'version inconnue')
from taskcoachlib.persistence import taskfile
from pathlib import Path
assert Path(taskfile.__file__).resolve()==Path('taskcoachlib/persistence/taskfile.py').resolve()
print('Module chargé',taskfile.__file__)
PY
"$py" test_xml_integrity.py -v >"$lab/tests.log" 2>&1 || { tail -50 "$lab/tests.log"; exit 4; }
grep -E '^Ran 20 tests? in ' "$lab/tests.log"
grep -x 'OK' "$lab/tests.log"
cp "$kit/essais_linux.py" .
"$py" essais_linux.py >"$lab/linux.log" 2>&1 || { tail -50 "$lab/linux.log"; exit 5; }
grep -E "^Ran 2 tests in " "$lab/linux.log"
grep -x OK "$lab/linux.log"
cmp TODO.tsk "$lab/reference/original.tsk"
cat > "$lab/interface.sh" <<'GUI'
#!/usr/bin/env bash
set -eu
source "$(dirname "$0")/profil.sh"
"$py" -c 'import tkinter as t; r=t.Tk(); print("Tk",r.tk.call("info","patchlevel")); r.destroy()'
exec "$py" taskcoach.py --gui=tk --ini "$HOME/validation.ini"
GUI
echo "Tests automatiques réussis. Validation graphique encore à effectuer."
echo "bash $lab/interface.sh"
