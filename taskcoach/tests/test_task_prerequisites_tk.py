"""Exerce les méthodes de Task sans exiger les bibliothèques graphiques."""
import ast
import gc
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from weakref import WeakSet


def task_methods(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Task")
    cls.bases, cls.keywords, cls.decorator_list = [], [], []
    names = {"prerequisites", "_has_incomplete_prerequisite", "addPrerequisites",
             "removePrerequisites", "setPrerequisites", "status", "computeStoredStatus"}
    cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    env = dict(WeakSet=WeakSet, pub=Mock(), log=Mock(), date=SimpleNamespace(Now=lambda: 10),
               mod_status=SimpleNamespace(inactive="inactive", late="late"))
    exec(compile(ast.Module([cls], type_ignores=[]), str(path), "exec"), env)
    return env["Task"], env["pub"]


Task, pub = task_methods(Path(__file__).resolve().parents[1]/"taskcoachlib/domain/task/task.py")


class Node(Task):
    maxDateTime = 100

    def __init__(self, parent=None):
        self._Task__prerequisites = WeakSet()
        self.owner = parent
        self.descendants = []
        self.done = False
        if parent:
            parent.descendants.append(self)

    def parent(self):
        return self.owner

    def children(self, recursive=False):
        for child in self.descendants:
            yield child
            if recursive:
                yield from child.children(True)

    def completionDateTime(self):
        return 1 if self.done else self.maxDateTime


class TestLinks(unittest.TestCase):
    def setUp(self):
        self.a = Node()
        self.b = Node(self.a)
        self.c = Node(self.b)
        self.x, self.y = Node(), Node()
        self.a._Task__prerequisites.add(self.x)
        self.c._Task__prerequisites.update([self.x, self.y])

    def test_directions(self):
        self.assertEqual(self.b.prerequisites(False, True), set())
        self.assertEqual(self.b.prerequisites(True, True), {self.x})
        self.assertEqual(self.b.prerequisites(True), {self.x, self.y})
        self.assertEqual(self.a.prerequisites(True), {self.x, self.y})

    def test_independent_result(self):
        self.a.prerequisites().clear()
        self.assertEqual(self.a.prerequisites(), {self.x})

    def test_live_and_reparented(self):
        self.assertTrue(self.b._has_incomplete_prerequisite())
        self.x.done = True
        self.assertFalse(self.b._has_incomplete_prerequisite())
        self.x.done = False
        self.b.owner = None
        self.assertFalse(self.b._has_incomplete_prerequisite())

    def test_no_strong_cache(self):
        self.assertTrue(self.b._has_incomplete_prerequisite())
        del self.x
        gc.collect()
        self.assertFalse(self.b._has_incomplete_prerequisite())

    def test_cycle_and_short_circuit(self):
        self.x._Task__prerequisites.add(self.a)
        self.a.parent = Mock(side_effect=AssertionError("parcours superflu"))
        self.assertTrue(self.a._has_incomplete_prerequisite())

    def test_deep_tree(self):
        leaf = self.a
        for _ in range(1500):
            leaf = Node(leaf)
        self.assertEqual(leaf.prerequisites(True, True), {self.x})
        self.assertTrue(leaf._has_incomplete_prerequisite())

    def test_events(self):
        pub.reset_mock()
        a = self.a
        a.recomputeAppearance = Mock()
        a.setActualStartDateTime = Mock()
        a.prerequisitesChangedEventType = lambda: "links"
        a.addPrerequisites([self.x])
        a.addPrerequisites(iter([self.y]))
        a.removePrerequisites([self.x])
        a.removePrerequisites([self.x])
        self.assertEqual(a.prerequisites(), {self.y})
        self.assertEqual(pub.sendMessage.call_count, 2)
        self.assertEqual(a.recomputeAppearance.call_count, 2)
        pub.reset_mock()

    def test_status_paths(self):
        b = self.b
        b._Task__dueSoonHours = 2
        b.dueDateTime = b.actualStartDateTime = lambda: 100
        b.plannedStartDateTime = lambda: 1
        b.timeLeft = lambda: SimpleNamespace(hours=lambda: 90)
        b.prerequisites = Mock(side_effect=AssertionError("union inutile"))
        self.assertEqual(b.status(), "inactive")
        b._Task__computed_status = None
        b.settings = Mock()
        b._themedSection = lambda key: key
        b.computeStatus = Mock(return_value=(SimpleNamespace(pluralLabel="Inactive tasks"), "link"))
        b.computeStoredStatus()
        self.assertTrue(b.computeStatus.call_args.kwargs["hasIncompletePrerequisites"])
        self.x.done = True
        self.assertEqual(b.status(), "late")


if __name__ == "__main__":
    unittest.main()
