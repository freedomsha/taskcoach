"""Contrôle structurel de la roue Tk. Aucun import de l'application."""
import sys
import ast
import zipfile
from pathlib import Path
from email.parser import BytesParser

with zipfile.ZipFile(sys.argv[1]) as z:
    names = set(z.namelist())
    for name in names:
        if name.endswith(".py"):
            compile(z.read(name), name, "exec")
    for item in ["taskcoach.py", "taskcoachlib/guitk/icons.py",
                 "taskcoachlib/application/tkapplication.py",
                 "taskcoachlib/persistence/xml/templates.py",
                 "taskcoachlib/i18n/fr.py"]:
        assert item in names, item
    assert not any(n.startswith(("buildlib/", "tests/", "sitecustomize.py")) or
                   n.endswith((".pyd", ".pyc", ".zip")) for n in names)
    def read(suffix):
        return z.read(next(n for n in names if n.endswith(suffix)))
    assert b"taskcoach-tk = taskcoach:main" in read(".dist-info/entry_points.txt")
    assert b"Exec=taskcoach-tk %f" in read("/applications/taskcoach-tk.desktop")
    assert read("/apps/taskcoach-tk.png").startswith(b"\x89PNG")
    meta = BytesParser().parsebytes(read(".dist-info/METADATA"))
    deps = meta.get_all("Requires-Dist")
    assert not any(d.lower().startswith("wx") for d in deps)
    assert any(d.lower().startswith("pypubsub") for d in deps)
    fr = ast.literal_eval(ast.parse(read("/i18n/fr.py")).body[-1].value)
    assert fr["&File"] == "&Fichier"
    print(meta["Version"], len(deps), "dépendances,", len(fr), "messages français")
    print(sum(n.endswith(".py") for n in names), "modules Python compilés")
