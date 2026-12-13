#!/usr/bin/env bash
set -euo pipefail
umask 077
kit=$(cd -- "$(dirname -- "$0")" && pwd -P)
src=$(git -C "${1:-.}" rev-parse --show-toplevel)
rev=$(git -C "$src" rev-parse --verify "${2:-HEAD}^{commit}")
py=${PYTHON_TC:-"$src/venv/bin/python3.14"}
[[ -x $py && $py = /* ]] || { echo "Indiquer PYTHON_TC avec le chemin absolu de Python"; exit 1; }
lab=$(mktemp -d /tmp/taskcoach-polices.XXXXXXXX)
echo "Dossier de validation $lab"
mkdir "$lab"/{code,profil,essais}
git -C "$src" archive "$rev" taskcoach | tar -xf - -C "$lab/code"
cd "$lab/code"
unset GIT_DIR GIT_INDEX_FILE GIT_WORK_TREE
export GIT_CEILING_DIRECTORIES="$lab"
echo "Commit $rev"
if [[ $rev == 77271084654aef832357f1c9378db9b6103cdb49 ]]; then
    git apply --check "$kit/xml-tk.patch"
    git apply "$kit/xml-tk.patch"
elif [[ ! -f taskcoach/tests/test_xml_tk_fonts.py ]]; then
    echo "Révision différente sans les nouveaux tests. Choisir la référence indiquée dans la notice."
    exit 2
fi
cd taskcoach
[[ -f taskcoachlib/persistence/xml/templates.py ]] || cp "$kit/templates.py" taskcoachlib/persistence/xml/
cp tests/{test_xml_integrity.py,test_xml_tk_fonts.py} "$kit/essais_linux.py" .
cp TODO.tsk "$lab/essais/Exemple.tsk"
printf 'py=%q\nlab=%q\n' "$py" "$lab" >"$lab/profil.sh"
cat >>"$lab/profil.sh" <<'ENV'
unset PYTHONHOME PYTHONPATH
if [[ -z ${XAUTHORITY:-} && -f "$HOME/.Xauthority" ]]; then export XAUTHORITY="$HOME/.Xauthority"; fi
export HOME="$lab/profil" XDG_CONFIG_HOME="$lab/profil/config" XDG_DATA_HOME="$lab/profil/data"
export XDG_CACHE_HOME="$lab/profil/cache" XDG_STATE_HOME="$lab/profil/state"
cd "$lab/code/taskcoach"
ENV
source "$lab/profil.sh"
export TC_REAL_TK=${TC_REAL_TK:-1}
"$py" -c 'import sys,tkinter as tk;print(sys.version,tk.TkVersion)'
echo "TC_REAL_TK=$TC_REAL_TK"
cat > "$lab/interface.sh" <<'GUI'
#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/profil.sh"
"$py" taskcoach.py --gui=tk --ini "$HOME/validation.ini" 2>&1 | tee -a "$lab/interface.log"
GUI
for test in test_xml_tk_fonts test_xml_integrity essais_linux; do
    log="$lab/$test.log"
    if [[ $test == essais_linux ]]; then args=(essais_linux.py); else args=(-m unittest -v "$test"); fi
    "$py" "${args[@]}" > "$log" 2>&1 || { tail -45 "$log"; exit 3; }
    grep -E '^Ran |^OK$' "$log"
    if grep -E 'Exception in Tkinter callback|ResourceWarning: unclosed file' "$log"; then exit 4; fi
done
echo "Pour lancer l’interface isolée"
echo "bash $lab/interface.sh"
