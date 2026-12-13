#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/profil.sh"
"$py" taskcoach.py --gui=tk --ini "$HOME/validation.ini" 2>&1 | tee -a "$lab/interface.log"
