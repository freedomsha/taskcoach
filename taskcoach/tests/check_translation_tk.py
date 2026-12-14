"""Run directly in a fresh process. No display or wxPython required."""
import ast
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "taskcoachlib"


def package(name, directory):
    module = ModuleType(name)
    module.__path__ = [str(directory)]
    sys.modules[name] = module
    return module


def load_i18n():
    """Isolate only application startup and platform detection."""
    package("taskcoachlib", LIB)
    patterns = package("taskcoachlib.patterns", LIB / "patterns")
    from taskcoachlib.patterns.singleton import Singleton
    patterns.Singleton = Singleton
    sys.modules["taskcoachlib.operating_system"] = SimpleNamespace(isGTK=lambda: True)
    package("taskcoachlib.config", LIB / "config")
    sys.modules["taskcoachlib.config.arguments"] = SimpleNamespace(get_gui=lambda: "tk")
    from taskcoachlib import i18n
    return i18n


class TranslationTest(unittest.TestCase):
    def setUp(self):
        i18n.Translator.deleteInstance()

    def test_preference_after_import(self):
        with patch.object(i18n.locale, "getlocale", return_value=("en_US", "UTF-8")):
            self.assertEqual("&File", i18n._("&File"))
        translator = i18n.Translator()
        translator.configure("fr-FR.UTF-8")
        self.assertEqual("&Fichier", i18n._("&File"))
        translator.configure("en_US")
        self.assertEqual("&File", i18n._("&File"))

    def test_explicit_file(self):
        i18n.Translator(str(ROOT / "i18n.in/fr.po"))
        self.assertEqual("Langue", i18n._("Language"))
        self.assertEqual("Unknown XYZ", i18n._("Unknown XYZ"))

    def test_packaged(self):
        module = SimpleNamespace(dict={"a": "été", "b": b"caf\xe9"}, encoding="latin1")
        with patch.object(Path, "is_file", return_value=False), patch.dict(
            sys.modules, {"taskcoachlib.i18n.fr": module}
        ):
            i18n.Translator("fr_FR")
            self.assertEqual(("été", "café"), (i18n._("a"), i18n._("b")))

    def test_menus(self):
        i18n.Translator("fr_FR")
        tree = ast.parse((LIB / "guitk/menutk.py").read_text(encoding="utf-8"))
        keys = {n.args[0].value for n in ast.walk(tree)
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_"
                and n.args and isinstance(n.args[0], ast.Constant)}
        self.assertTrue(keys)
        self.assertEqual("Barre d’outils principale", i18n._("Main toolbar"))
        messages, _ = i18n.po2dict.parse(str(ROOT / "i18n.in/fr.po"))
        self.assertFalse(keys - messages.keys(), keys - messages.keys())
        print(len(keys), "menu keys,", len(messages), "translations")


if __name__ == "__main__":
    i18n = load_i18n()
    unittest.main()
