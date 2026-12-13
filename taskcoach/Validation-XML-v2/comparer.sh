#!/usr/bin/env bash
set -euo pipefail
umask 077
kit=$(cd -- "$(dirname -- "$0")" && pwd -P)
src=$(git -C "${1:-.}" rev-parse --show-toplevel)
rev=$(git -C "$src" rev-parse --verify "${2:-HEAD}^{commit}")
base=$(mktemp -d /tmp/taskcoach-comparaison.XXXXXXXX)
echo "Rapports $base"
declare -A labs
status=0
for v in 3.13 3.14; do
    if bash "$kit/valider.sh" "$src" "$rev" "$v" 2>&1 | tee "$base/$v.log"; then
        labs[$v]=$(awk '/^Dossier de validation / {print $4;exit}' "$base/$v.log")
    else
        echo "Échec sous $v"
        status=1
    fi
done
if ((status)); then echo "Échanges non exécutés"; exit 1; fi
for ordre in "3.13 3.14 3.13" "3.14 3.13 3.14"; do
    dossier="$base/depuis-${ordre%% *}"
    mkdir "$dossier"
    cp "${labs[3.13]}/reference/original.tsk" "$dossier/transfert.tsk"
    chmod 600 "$dossier/transfert.tsk"
    echo "Cycle $ordre"
    for v in $ordre; do
        (
            source "${labs[$v]}/profil.sh"
            cp "$kit/echange.py" .
            "$py" echange.py "$dossier/transfert.tsk"
        ) >> "$dossier/echange.log" 2>&1 || { tail -30 "$dossier/echange.log"; exit 6; }
        tail -1 "$dossier/echange.log"
    done
done
echo "Deux cycles réussis. Vérifications graphiques encore nécessaires."
