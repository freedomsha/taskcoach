"""Réenregistrer une copie temporaire de TODO.tsk et contrôler les objets."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from taskcoachlib import persistence, config
from taskcoachlib.domain import task

def objets(path):
    result = {}
    def visit(node, parent):
        key = node.get("id")
        if key:
            if key in result:
                raise ValueError(f"Doublon {key}")
            result[key] = (node.tag, parent, node.findtext("description"), node.attrib)
            parent = key
        for child in node:
            visit(child, parent)
    visit(ET.parse(path).getroot(), None)
    return result

path = Path(sys.argv[1]).resolve()
if path.name != "transfert.tsk" or not path.is_file():
    raise ValueError("Copie de transfert requise")
initial = objets("TODO.tsk")
task.Task.settings = config.Settings(load=False)
with patch.object(persistence.taskfile, "TaskCoachFilesystemPollerNotifier"):
    doc = persistence.LockedTaskFile(poll=True)
    doc.load(str(path))
    doc.save()
    doc.close()
final = objets(path)
if not initial or initial.keys() != final.keys():
    raise ValueError("Identifiants modifiés")
for key, expected in initial.items():
    actual = final[key]
    if expected[:3] != actual[:3] or not expected[3].items() <= actual[3].items():
        raise ValueError(f"Modification de {key}")
print(sys.version.split()[0], len(final), "objets vérifiés")
