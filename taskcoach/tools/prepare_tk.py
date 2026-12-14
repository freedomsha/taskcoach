"""Prépare un projet PEP 517 séparé, depuis une copie de travail Git."""
import ast
import base64
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def constant(path, name):
    for node in ast.parse(path.read_bytes()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name:
            return node.value
    raise ValueError(name)


def prepare(dest):
    dest.mkdir(parents=True, exist_ok=False)
    lib = dest / "taskcoachlib"
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "taskcoachlib/*.py"], cwd=ROOT
    ).decode().split("\0")
    for name in filter(None, names):
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, path)
    for name in ("taskcoach.py", "COPYRIGHT.txt"):
        shutil.copyfile(ROOT / name, dest / name)
    version = ast.literal_eval(constant(lib / "meta/data.py", "version"))
    config = (ROOT / "tools/pyproject-tk.toml").read_text(encoding="utf8")
    (dest / "pyproject.toml").write_text(config.replace("@VERSION@", version), encoding="utf8")
    parse = runpy.run_path(str(lib / "i18n/po2dict.py"))["parse"]
    for po in sorted((ROOT / "i18n.in").glob("*.po")):
        if not po.stem.isidentifier() or po.stem in {"__init__", "po2dict"}:
            raise ValueError(po)
        messages, encoding = parse(str(po))
        if po.stem == "fr" and messages.get("&File") != "&Fichier":
            raise ValueError("Catalogue français à vérifier")
        target = lib / "i18n" / (po.stem + ".py")
        target.write_text(f"encoding = {encoding!r}\ndict = {messages!r}\n", encoding="utf8")
    templates = [(p.stem, p.read_bytes()) for p in sorted((ROOT / "templates.in").glob("*.tsktmpl"))]
    (lib / "persistence/xml/templates.py").write_text(
        f"def getDefaultTemplates():\n    return {templates!r}\n", encoding="utf8")
    icon = constant(lib / "guitk/icons.py", "taskcoach128x128")
    (dest / "taskcoach-tk.png").write_bytes(base64.b64decode(ast.literal_eval(icon.args[0])))
    shutil.copyfile(ROOT / "tools/taskcoach-tk.desktop", dest / "taskcoach-tk.desktop")
    (dest / "MANIFEST.in").write_text("include taskcoach-tk.png taskcoach-tk.desktop COPYRIGHT.txt\n")
    print(dest, version, len(templates), "modèles")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("prepare_tk.py DOSSIER_INEXISTANT")
    prepare(Path(sys.argv[1]).resolve())
