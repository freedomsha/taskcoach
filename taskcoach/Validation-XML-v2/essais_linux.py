"""Contrôles supplémentaires sur fichiers temporaires."""
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from test_xml_integrity import Integrity as Base
from taskcoachlib.persistence.taskfile import LockTimeout

class Linux(Base):
    def test_verrou_externe(self):
        self.save()
        initial = self.path.read_bytes()
        self.t.setSubject("Révision")
        code = """
import fasteners, sys
with fasteners.InterProcessLock(sys.argv[1]):
    print('prêt',flush=True)
    sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable, "-c", code, str(self.path)+".lock"],
                              text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), "prêt")
                with self.assertRaises(LockTimeout):
                    self.f.save()
                self.assertEqual(initial,self.path.read_bytes())
                self.assertTrue(self.f.needSave())
            finally:
                child.stdin.close()
                child.wait(timeout=5)
        self.f.save()
        self.assertEqual("Révision",ET.parse(self.path).find("task").get("subject"))

    def test_delta_apres_publication(self):
        self.save()
        original = self.path.read_bytes()
        self.t.setSubject("Révision")
        replace = os.replace
        def fail(src,dst):
            if str(dst)==str(self.path)+".delta":
                raise OSError("Échec simulé du delta")
            replace(src,dst)
        with patch.object(os,"replace",fail):
            with self.assertRaisesRegex(OSError,"delta"):
                self.f.save()
        self.assertTrue(self.f.needSave())
        self.assertEqual("Révision",ET.parse(self.path).find("task").get("subject"))
        self.assertEqual(original,self.path.with_name(self.path.name+".bak").read_bytes())

if __name__=="__main__":
    unittest.main(argv=[sys.argv[0],"-v","Linux.test_verrou_externe","Linux.test_delta_apres_publication"])
