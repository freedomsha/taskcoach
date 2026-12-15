"""Tester une installation vierge, hors du dossier des sources, sans écran."""
import argparse
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from importlib.metadata import distribution

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

full = argparse.ArgumentParser()
full.add_argument("--complet", action="store_true")
options = full.parse_args()
dist = distribution("taskcoach-tk")
launcher = Path(sys.executable).parent / "taskcoach-tk"
with tempfile.TemporaryDirectory() as work:
    import os
    env = dict(os.environ, HOME=work, TASKCOACH_LOG_DIR=work)
    env.pop("PYTHONPATH", None)
    for opt in ("--version", "--help"):
        subprocess.run([launcher, opt], cwd=work, env=env, check=True,
                       stdout=subprocess.PIPE, timeout=30)
        print(opt, "OK")
for module in ("wx", "authlib", "oauth2", "future"):
    check(importlib.util.find_spec(module) is None, "Environnement non vierge : " + module)
from taskcoachlib.application import tkapplication
from taskcoachlib.guitk import mainwindowtk
from taskcoachlib.guitk.viewer import factorytk, tasktk
from taskcoachlib.widgetstk import passwordtk
from taskcoachlib import notify, mailer
from taskcoachlib.persistence.xml import reader, writer
from taskcoachlib.domain.task import Task
from taskcoachlib.i18n import fr
from tkinter import Tk
check(Path(tkapplication.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), "Module hors venv")
check(fr.dict.get("&File") == "&Fichier", "Catalogue français")
check(("taskinterdepsviewer" in factorytk.viewerTypes()) == options.complet, "graphe")
check((tkapplication.RootWindow is not Tk) == options.complet, "glisser-déposer")
check((passwordtk.keyring is not None) == options.complet, "trousseau")
check("wx" not in sys.modules, "wx chargé")
print(dist.version, "complet" if options.complet else "base", "OK")
