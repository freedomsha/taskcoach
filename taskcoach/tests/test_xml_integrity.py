"""Depuis taskcoach/ lancer python -m unittest discover -s tests -p 'test_xml_*.py' -v."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from xml.etree import ElementTree as ET

from taskcoachlib import persistence as p, config
from taskcoachlib.domain import task, category, note, effort, date, attachment


class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        task.Task.settings = config.Settings(load=False)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "été.tsk"
        self.other = self.path.with_name("autre.tsk")
        self.enterContext(patch.object(p.taskfile, "TaskCoachFilesystemPollerNotifier"))
        self.f = p.LockedTaskFile(poll=True)
        self.t = task.Task(subject="Été & <Lune> 🌙", description="  a\nb  ")
        self.f.tasks().append(self.t)

    def save(self):
        self.f.saveas(str(self.path))
        self.assertFalse(self.f.needSave())

    def test_roundtrip(self):
        child = task.Task(subject="Enfant", priority=7)
        self.t.addChild(child)
        self.t.addNote(note.Note(subject="Note liée"))
        self.f.notes().append(note.Note(subject="Indépendante"))
        cat = category.Category(subject="Catégorie")
        self.f.categories().append(cat)
        self.t.addCategory(cat)
        cat.addCategorizable(self.t)
        self.t.addAttachment(attachment.FileAttachment("test.pdf"))
        e = effort.Effort(self.t, start=date.DateTime(2026,1,1,10), stop=date.DateTime(2026,1,1,11))
        self.t.addEffort(e)
        guid = self.f.guid()
        self.save()
        for i in range(2):
            self.f.close()
            self.f.load(str(self.path))
            self.assertFalse(self.f.needSave())
            self.assertEqual(guid, self.f.guid())
            root, = self.f.tasks().rootItems()
            self.assertEqual(self.t.id(), root.id())
            self.assertEqual(self.t.subject(), root.subject())
            self.assertEqual(self.t.description(), root.description())
            self.assertEqual(7, root.children()[0].priority())
            self.assertEqual(["Note liée"], [n.subject() for n in root.notes()])
            self.assertEqual(["Indépendante"], [n.subject() for n in self.f.notes()])
            self.assertEqual([cat.id()], [c.id() for c in root.categories()])
            self.assertEqual(["test.pdf"], [a.location() for a in root.attachments()])
            self.assertEqual([e.getStart()], [x.getStart() for x in root.efforts()])
            self.f.save()

    def test_last_deleted(self):
        self.save()
        self.f.tasks().remove(self.t)
        self.assertTrue(self.f.needSave())
        self.f.save()
        self.assertIsNone(ET.parse(self.path).find("task"))
        self.assertIsNotNone(ET.parse(str(self.path)+".bak").find("task"))

    def test_update(self):
        self.save()
        self.t.setSubject("Révisé")
        self.assertTrue(self.f.needSave())
        self.f.save()
        self.assertEqual("Révisé", ET.parse(self.path).find("task").get("subject"))

    def test_failure(self):
        self.save()
        original = self.path.read_bytes()
        self.t.setSubject("Non sauvegardé")
        for target in [p.XMLWriter, p.ChangesXMLWriter]:
            with patch.object(target,"write",side_effect=OSError("disque plein")), patch.object(p.taskfile.pub,"sendMessage") as pub:
                with self.assertRaises(OSError):
                    self.f.save()
                self.assertNotIn("taskfile.justSaved", [c.args[0] for c in pub.call_args_list])
            self.assertTrue(self.f.needSave())
            self.assertFalse(self.f.is_locked_by_me())
            self.assertEqual(original, self.path.read_bytes())
        self.f.save()
        self.assertFalse(self.f.needSave())

    def test_saveas_failure(self):
        self.save()
        self.other.write_bytes(b"original")
        for func in ["fsync","replace"]:
            with patch.object(os,func,side_effect=OSError("erreur")):
                with self.assertRaises(OSError):
                    self.f.saveas(str(self.other))
            self.assertEqual(b"original", self.other.read_bytes())
            self.assertEqual(str(self.path), self.f.filename())

    def test_abort(self):
        self.path.write_bytes(b"original")
        with self.assertRaises(RuntimeError):
            with p.taskfile.SafeWriteFile(self.path) as stream:
                stream.write(b"<tasks>")
                raise RuntimeError
        self.assertEqual(b"original", self.path.read_bytes())
        self.assertEqual([self.path], list(self.path.parent.iterdir()))

    def test_conflict(self):
        self.save()
        self.path.write_bytes(b"externe")
        with self.assertRaises(OSError):
            self.f.save()
        self.assertEqual(b"externe", self.path.read_bytes())

    def test_bad_input(self):
        self.save()
        self.t.setSubject("modifié")
        for data in [b"", b"<tasks>", b"<other/>", b" "*320+b'<?taskcoach tskversion="999"?><tasks/>',
                     b'<?taskcoach tskversion="38"?><tasks><task id="X"/><task id="X"/></tasks>']:
            with self.subTest(data=data):
                self.other.write_bytes(data)
                with self.assertRaises((SyntaxError, ValueError, p.xml.reader.XMLReaderTooNewException)):
                    self.f.load(str(self.other))
                self.assertEqual(str(self.path), self.f.filename())
                self.assertTrue(self.f.needSave())
                self.assertIn(self.t,self.f.tasks())

    def test_delta(self):
        self.save()
        delta = Path(str(self.path)+".delta")
        delta.write_bytes(b"<changes>")
        with self.assertRaises(SyntaxError):
            self.f.save()
        self.assertEqual(b"<changes>",delta.read_bytes())

    def test_streams(self):
        for stream in (io.StringIO(), io.BytesIO()):
            p.XMLWriter(stream).write(self.f.tasks(),self.f.categories(),self.f.notes(),None,self.f.guid())
            self.assertEqual(self.t.subject(),p.XMLReader(stream).read()[0][0].subject())

    def test_templates(self):
        for name,data in p.getDefaultTemplates():
            with self.subTest(name=name):
                self.assertTrue(p.TemplateXMLReader(io.BytesIO(data)).read().subject())

    def test_todo(self):
        source = Path(__file__).resolve().parents[1] / "TODO.tsk"
        self.path.write_bytes(source.read_bytes())
        def snapshot():
            return {x.get("id"): (x.tag, dict(x.attrib), x.findtext("description"))
                    for x in ET.parse(self.path).iter() if x.get("id")}
        initial = snapshot()
        self.assertTrue(initial)
        for _ in range(3):
            self.f.load(str(self.path))
            self.f.save()
            after = snapshot()
            self.assertEqual(initial.keys(), after.keys())
            for key, (kind, attrs, description) in initial.items():
                self.assertEqual(kind, after[key][0])
                self.assertTrue(attrs.items() <= after[key][1].items())
                self.assertEqual(description, after[key][2])

    def test_autosave(self):
        self.save()
        root, settings = Mock(), Mock()
        settings.getboolean.return_value = True
        autosave = p.AutoSaver(settings, root)
        self.t.setSubject("Automatique")
        root.after_idle.assert_called_once_with(autosave.on_idle)
        autosave.on_idle()
        self.assertEqual("Automatique", ET.parse(self.path).find("task").get("subject"))

    def test_prerequisite(self):
        other = task.Task(subject="Suite")
        self.f.tasks().append(other)
        other.addPrerequisites([self.t])
        self.save()
        self.f.load(str(self.path))
        obj = next(t for t in self.f.tasks() if t.subject()=="Suite")
        self.assertEqual([self.t.id()], [t.id() for t in obj.prerequisites()])

    def test_invalid_character(self):
        self.save()
        original = self.path.read_bytes()
        self.t.setSubject("X\x01Y")
        with self.assertRaises((ValueError,SyntaxError)):
            self.f.save()
        self.assertTrue(self.f.needSave())
        self.assertEqual(original, self.path.read_bytes())

    def test_template_output(self):
        stream = io.BytesIO()
        p.TemplateXMLWriter(stream).write(self.t)
        self.assertEqual(self.t.subject(),p.TemplateXMLReader(stream).read().subject())

    def test_replace_main_failure(self):
        self.save()
        original = self.path.read_bytes()
        self.t.setSubject("X")
        replace = os.replace
        def fail(src, dest):
            if Path(dest) == self.path:
                raise OSError("remplacement refusé")
            replace(src,dest)
        with patch.object(os,"replace",fail):
            with self.assertRaises(OSError):
                self.f.save()
        self.assertTrue(self.f.needSave())
        self.assertEqual(original, self.path.read_bytes())

    def test_failed_install(self):
        self.save()
        self.other.write_bytes(self.path.read_bytes())
        self.t.setSubject("modification")
        with patch.object(self.f.notes(), "extend", side_effect=[RuntimeError("test"),None]):
            with self.assertRaises(RuntimeError):
                self.f.load(str(self.other))
        self.assertEqual(str(self.path), self.f.filename())
        self.assertIn(self.t,self.f.tasks())
        self.assertTrue(self.f.needSave())

    def test_controller(self):
        from taskcoachlib.guitk.iocontrollertk import IOController
        controller = IOController.__new__(IOController)
        for name in ("updateDefaultPath","showGenericErrorMessage","addRecentFile","showSaveMessage","messageCallback"):
            setattr(controller,"_IOController__"+name,Mock())
        controller._IOController__taskFile = self.f
        controller._IOController__splash = None
        error = Mock()
        self.assertTrue(controller.saveas(filename=str(self.path),showerror=error))
        self.other.write_bytes(b"<tasks>")
        controller.open(str(self.other),showerror=error)
        controller._IOController__showGenericErrorMessage.assert_called_once()
        self.assertIn(self.t,self.f.tasks())
        with patch.object(p.XMLWriter,"write",side_effect=OSError("test")):
            self.assertFalse(controller.save(showerror=error))
        error.assert_called_once()

    def test_io_balance(self):
        self.save()
        self.other.write_bytes(b"<tasks>")
        events = []
        def begin(taskFile):
            events.append("begin")
        def failed(taskFile):
            events.append("failed")
        for listener, topic in [(begin,"taskfile.aboutToRead"),(begin,"taskfile.aboutToSave"),(failed,"taskfile.ioFailed")]:
            p.taskfile.pub.subscribe(listener,topic)
            self.addCleanup(p.taskfile.pub.unsubscribe,listener,topic)
        with self.assertRaises(SyntaxError):
            self.f.load(str(self.other))
        with patch.object(p.XMLWriter,"write",side_effect=OSError("test")):
            with self.assertRaises(OSError):
                self.f.save()
        self.assertEqual(["begin","failed"]*2,events)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Verrou interprocessus Linux")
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
                with self.assertRaises(p.taskfile.LockTimeout):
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

if __name__ == "__main__":
    unittest.main()
