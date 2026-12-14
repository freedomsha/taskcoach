"""Contrôle du catalogue français et des appels Tkinter, sans serveur X."""
import ast
import re
import runpy
import unittest
from check_translation_tk import LIB, ROOT, load_i18n


def sources():
    for folder in ("guitk", "widgetstk"):
        for path in sorted((LIB / folder).rglob("*.py")):
            if not re.search(r'demos/|test_|bak|_v1|_new_|-base|_audite|apply_category', path.as_posix().split("taskcoachlib/")[-1]):
                yield path
    for filename in ("help/__init__.py", "help/uicommand.py", "help/tipstk.py",
                     "help/balloontipstk.py", "domain/date/snooze.py", "render.py"):
        yield LIB / filename


def tokens(value):
    return sorted(re.findall(r'%(?:\([^)]+\))?[.\d]*[sdif]', value))


class FrenchInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.messages, _ = i18n.po2dict.parse(str(ROOT / "i18n.in/fr.po"))
        cls.trees = {p: ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
                     for p in sources()}

    def setUp(self):
        i18n.Translator.deleteInstance()
        i18n.Translator("fr_FR")

    def test_catalogue(self):
        absent = []
        for path, tree in self.trees.items():
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_" and node.args):
                    continue
                arg = node.args[0]
                where = f"{path.name}:{node.lineno}"
                self.assertNotIsInstance(arg, ast.JoinedStr, where)
                if not isinstance(arg, ast.Constant):
                    continue
                key = arg.value
                if key not in self.messages:
                    if key not in FRENCH_ORIGINALS:
                        absent.append((where, key))
                    continue
                value = i18n._(key)
                self.assertEqual(value, self.messages[key], where)
                self.assertEqual(tokens(key), tokens(value), (where, key))
                self.assertEqual(key.split("\t")[1:], value.split("\t")[1:], where)
        self.assertFalse(absent, absent)

    def test_libelles_dynamiques(self):
        for key in ("Subject", "Planned start Date", "Completion Date", "Due Date",
                    "Reminder", "Separator", "Spacer"):
            self.assertIn(key, self.messages)
        self.assertEqual(i18n._("Open %s") % "été 100%.tsk", "Ouvrir été 100%.tsk")
        error = i18n._("Failed to open URL: %(url)s\n%(error)s") % {
            "url": "https://example.org", "error": "échec"}
        self.assertIn("https://example.org\néchec", error)

    def test_rappels(self):
        translator = i18n.Translator()
        translator.configure("en_US")
        module = runpy.run_path(str(LIB / "domain/date/snooze.py"))
        before = module["snoozeChoices"]
        translator.configure("fr_FR")
        after = module["translated_choices"]()
        self.assertEqual(list(dict(before)), list(dict(after)))
        self.assertEqual(dict(after)[90], "1 h 30")
        self.assertEqual(dict(after)[60], "1 heure")

    def test_widgets(self):
        for file, labels in {
            "searchctrltk.py": ["Match case", "Include sub-items", "Search description",
                                "Regular expression", "Clear search history", "Recent searches"],
            "dirchoosertk.py": ["None"], "checklistboxtk.py": ["Items"],
            "cvsimporttk.py": ["Preview"], "iocontrollertk.py": ["SyncML Password", "File Open Error"],
        }.items():
            tree = next(t for p, t in self.trees.items() if p.name == file)
            marked = {n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call)
                      and getattr(n.func, "id", "") == "_" and n.args and isinstance(n.args[0], ast.Constant)}
            self.assertFalse(set(labels) - marked, file)


# Chaînes déjà rédigées en français dans les sources historiques.
FRENCH_ORIGINALS = ['%(name)s est à jour',
 '%(name)s est à jour à la version %(version)s.',
 "Actualiser depuis l'appareil",
 'Actualiser depuis le bureau',
 'Annuler',
 'Configuration du calendrier',
 'De plus, si vous avez un pare-feu, vérifiez que les ports 4096-4100 sont ouverts.',
 'Erreur',
 'Impossible de savoir quelle est la dernière version de %(name)s.',
 'Impossible de trouver la dernière version',
 'La dernière version publiée de %(name)s est la version %(version)s.',
 'La version %(version)s de %(name)s est disponible sur',
 'Le support de Bonjour pour Linux est généralement fourni par\nAvahi.',
 'Notez que sur certains systèmes (Fedora), vous devrez peut-être\n'
 "installer le paquet avahi-compat-libdns_sd ainsi qu'Avahi pour que\n"
 'cela fonctionne.',
 'Nouvelle version de %(name)s disponible',
 'Un appareil iPhone ou iPod Touch essaie\n'
 'de se synchroniser avec ce fichier de tâches pour\n'
 'la première fois. Quel type de synchronisation\n'
 'souhaitez-vous utiliser ?',
 'Une nouvelle version de %(name)s, version %(version)s, est disponible.',
 'Version de pré-lancement',
 'Veuillez télécharger et installer Bonjour pour Windows depuis\n',
 'Vous avez activé la fonctionnalité de synchronisation iPhone, qui\n'
 'nécessite Bonjour. Bonjour ne semble pas être installé sur\n'
 'votre système.',
 'Vous pouvez trouver des détails pour votre distribution ici',
 'Vous utilisez %(name)s version %(currentVersion)s.',
 'Vous utilisez une version de pré-lancement de %(name)s version %(currentVersion)s.',
 "le site web d'Apple"]


if __name__ == "__main__":
    i18n = load_i18n()
    unittest.main()
