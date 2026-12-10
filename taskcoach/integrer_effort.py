#!/usr/bin/env python3
"""Correctifs ciblés de la branche master auditée ; aperçu par défaut.

Usage : python integrer_effort.py /chemin/vers/taskcoach --apply
Le chemin doit contenir taskcoachlib/ (ou taskcoach/taskcoachlib/).
Sans --apply, affiche les diffs sans modifier les fichiers.
"""
import argparse
import ast
import difflib
from pathlib import Path
from textwrap import dedent, indent


def replace_once(source, old, new):
    """Échoue explicitement si la version locale ne correspond pas."""
    if source.count(old) != 1:
        raise ValueError(f"Motif absent ou ambigu : {old[:120]!r}")
    return source.replace(old, new, 1)


def edit_class(source, name, transform):
    """Limite les modifications à la classe désignée."""
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == name)
    lines = source.splitlines(keepends=True)
    old = ''.join(lines[node.lineno-1:node.end_lineno])
    lines[node.lineno-1:node.end_lineno] = [transform(old)]
    return ''.join(lines)


def method(source, name, replacement):
    """Remplace un seul membre, décorateurs compris."""
    cls = ast.parse(source).body[0]
    n = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    start = min([n.lineno] + [d.lineno for d in n.decorator_list])
    lines = source.splitlines(keepends=True)
    lines[start-1:n.end_lineno] = [indent(dedent(replacement).strip(), '    ')+'\n']
    return ''.join(lines)


def base_viewer(source):
    """Laisse le mixin gérer le tri et distingue visibilité et préférence."""
    source = replace_once(source, '''        sort_listener = getattr(self, 'onSortOrderChanged', None)
        sort_topic = getattr(old, 'sortEventType', None)
        if callable(sort_listener) and callable(sort_topic):
            pub.unsubscribe(sort_listener, sort_topic())
''', '')
    source = replace_once(source, '    def showColumn(self, column, show=True, refresh=True):',
                          '    def showColumn(self, column, show=True, refresh=True, *, persist=True):')
    source = replace_once(source, "        self.settings.set(self.settingsSection(), 'columns', str([c.name() for c in self.__visibleColumns]))",
                          "        if persist:\n            self.settings.set(self.settingsSection(), 'columns', str([c.name() for c in self.__visibleColumns]))")
    return source


def menus(source):
    """Supprime les faux contrôles et met à jour le menu avant affichage."""
    def effort_menu(cls):
        return '''class EffortPopupMenu(Menu):
    """Menu contextuel des efforts : seules des commandes métier réelles."""

    def __init__(self, parent, tasks, efforts, settings, effortViewer):
        super().__init__(parent, parent_mainwindow=parent.winfo_toplevel(), tearoff=0)
        self.tasks, self.efforts, self.settings = tasks, efforts, settings
        self.effortViewer = effortViewer
        self.appendUICommands(
            uicommand.EditCut(viewer=effortViewer),
            uicommand.EditCopy(viewer=effortViewer),
            uicommand.EditPaste(viewer=effortViewer),
            None,
            uicommand.Edit(viewer=effortViewer),
            uicommand.Delete(viewer=effortViewer),
            None,
            uicommand.EffortNew(viewer=effortViewer, effortList=efforts,
                                taskList=tasks, settings=settings),
            uicommand.EffortStartForEffort(viewer=effortViewer, taskList=tasks),
            uicommand.EffortStop(viewer=effortViewer, effortList=efforts, taskList=tasks),
        )
'''
    source = edit_class(source, 'EffortPopupMenu', effort_menu)
    source = edit_class(source, 'EffortViewerColumnPopupMenu', lambda cls: '''class EffortViewerColumnPopupMenu(
    ColumnPopupMenuMixin, DynamicMenuThatGetsUICommandsFromViewer
):
    """Le menu des colonnes se reconstruit avant chaque ouverture Tk."""

    def registerForMenuUpdate(self):
        super().registerForMenuUpdate()

    def onChangeAggregation(self):
        """Compatibilité avec les anciens appels explicites."""
        self.onUpdateMenu()
''')
    return source


def commands(source):
    """Répare l'arrondi, la création et le collage ciblé."""
    def rounding(cls):
        return replace_once(cls, '''    choiceLabels = [_("No rounding"), _("1 minute")] + [
        _("{} minutes".format(minutes for minutes in roundingChoices[2:]))
    ]''', '''    choiceLabels = [_("No rounding"), _("1 minute")] + [
        _("%d minutes") % minutes for minutes in roundingChoices[2:]
    ]''')
    source = edit_class(source, 'RoundingPrecision', rounding)
    def new_effort(cls):
        cls = method(cls, 'doCommand', '''
        def doCommand(self, event=None, show=True):
            viewer = self.viewer
            if viewer is not None and viewer.isShowingEffort() and hasattr(viewer, 'defaultEffortTasks'):
                tasks = viewer.defaultEffortTasks()
                if not tasks:
                    return None
                editor = viewer.newItemDialog(selectedTasks=tasks, bitmap=self.bitmap)
            else:
                tasks = list(viewer.curselection()) if viewer is not None and viewer.isShowingTasks() else []
                if not tasks:
                    task = self.firstTask(self.taskList)
                    tasks = [task] if task is not None else []
                if not tasks:
                    return None
                main = self.mainWindow()
                if main is None:
                    return None
                new_command = command.NewEffortCommand(self.effortList, tasks)
                new_command.do()
                editor = dialog.editor.EffortEditor(main, new_command.items, self.settings,
                    self.effortList, main.taskFile, bitmap=self.bitmap, items_are_new=True)
            if show and editor is not None:
                editor.Show()
            return editor
        ''')
        cls = method(cls, 'firstTask', '''
        @staticmethod
        def firstTask(tasks):
            """Compare les sujets, jamais les objets Task en cas d'égalité."""
            return min(tasks, key=lambda task: task.subject(recursive=True), default=None)
        ''')
        return cls + '''
    def enabled(self, event=None):
        viewer = self.viewer
        if viewer is not None and viewer.isShowingEffort() and hasattr(viewer, 'defaultEffortTasks'):
            return bool(viewer.defaultEffortTasks())
        return super().enabled(event)
'''
    source = edit_class(source, 'EffortNew', new_effort)
    def paste(cls):
        cls = replace_once(cls, '        super().__init__(\n            menuText=_("&Paste', '        self.viewer = kwargs.pop("viewer", None)\n        super().__init__(\n            menuText=_("&Paste')
        cls = method(cls, 'doCommand', '''
        def doCommand(self, event=None):
            focus = self._safe_focus_get(self.mainWindow())
            if self.viewer is None and self.windowIsTextCtrl(focus):
                focus.event_generate("<<Paste>>")
                return
            viewer = self._pasteViewer(focus)
            if viewer is not None:
                if not self._clipboardAccepted(viewer):
                    return
                paste_command = viewer.pasteItemCommand()
            else:
                if focus is None:
                    return
                paste_command = command.PasteCommand()
            if paste_command is not None and paste_command.canDo():
                paste_command.do()
        ''')
        cls = method(cls, 'enabled', '''
        def enabled(self, event=None):
            focus = self._safe_focus_get(self.mainWindow())
            if self.viewer is None and self.windowIsTextCtrl(focus):
                try:
                    return bool(focus.clipboard_get())
                except tk.TclError:
                    return False
            return self._clipboardAccepted(self._pasteViewer(focus))
        ''')
        return cls + '''
    def _pasteViewer(self, focus):
        """Le viewer explicite prime ; sinon remonte depuis le contrôle ciblé."""
        if self.viewer is not None:
            return self.viewer
        while focus is not None:
            if callable(getattr(focus, 'pasteItemCommand', None)):
                return focus
            focus = getattr(focus, 'master', None)
        return None

    @staticmethod
    def _clipboardAccepted(viewer):
        items = command.Clipboard().peek()
        if not items:
            return False
        supported = viewer.getSupportedPasteTypes() if viewer is not None else None
        return supported is None or all(isinstance(item, supported) for item in items)
'''
    source = edit_class(source, 'EditPaste', paste)
    # The viewer already synchronizes aggregation; avoid a second orphaned listener.
    def aggregation(cls):
        return replace_once(cls, '''        pub.subscribe(
            self.on_setting_changed,
            "settings.%s.aggregation" % self.viewer.settingsSection(),
        )
''', '')
    source = edit_class(source, 'EffortViewerAggregationChoice', aggregation)
    def always_round(cls):
        # La trace d'une mise à jour programmatique ne doit pas réécrire les réglages.
        return cls + "\n    def _on_variable_changed(self, *args):\n        pass\n"
    source = edit_class(source, 'AlwaysRoundUp', always_round)
    def consolidate(cls):
        cls = replace_once(cls, '        self._consolidate_var = None\n        super().__init__(',
            '        self._consolidate_var = None\n        kwargs.setdefault("kind", "checkbutton")\n        kwargs.setdefault("setting", "consolidateeffortspertask")\n        if kwargs.get("viewer") is not None:\n            kwargs.setdefault("section", kwargs["viewer"].settingsSection())\n        super().__init__(')
        cls = replace_once(cls, "        self._consolidate_var = tk.BooleanVar(\n            master=toolbar,\n            value=self.isSettingChecked(),\n        )", "        self._consolidate_var = self._variable")
        cls = method(cls, 'onCheck', """
        def onCheck(self, event=None):
            value = bool(self._variable.get())
            if value != self.isSettingChecked():
                self.setSetting(value)
        """)
        cls = method(cls, 'setValue', """
        def setValue(self, value):
            self._variable.set(bool(value))
        """)
        return cls + "\n    def _on_variable_changed(self, *args):\n        pass\n"
    source = edit_class(source, 'ConsolidateEffortsPerTask', consolidate)
    def view_columns(cls):
        # Le réglage est une liste de noms de colonnes, pas une option booléenne.
        return cls + """
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('kind', 'checkbutton')
        super().__init__(*args, **kwargs)

    def _on_variable_changed(self, *args):
        pass

    def addToMenu(self, menu, window, position=None):
        self._variable.set(self.isSettingChecked())
        return super().addToMenu(menu, window, position)
"""
    source = edit_class(source, 'ViewColumns', view_columns)
    return source


def reducer(source):
    """Libère aussi les abonnements créés directement auprès de Publisher."""
    return edit_class(source, 'EffortAggregator', lambda cls: replace_once(cls, '    def detach(self):\n', '''    def removeInstance(self):
        """Désabonne uniquement cet agrégateur, sans détacher sa source."""
        for callback in (self.onChildAddedToTask, self.onChildRemovedFromTask, self.onTaskRemoved):
            patterns.Publisher().removeObserver(callback)
        super().removeInstance()

    def detach(self):
'''))


def composite(source):
    """Un effort commençant à minuit appartient à un seul jour."""
    old = 'if startOfDay <= effort.getStart() <= endOfDay'
    if source.count(old) != 2:
        raise ValueError('durationDay a changé : vérifier les deux branches')
    return source.replace(old, 'if startOfDay <= effort.getStart() < endOfDay')


def add_effort(source):
    """L'annulation d'un collage ne doit pas ajouter la copie à la tâche source."""
    def change(cls):
        cls = replace_once(cls, '        self.__old_task_refs = [eff.task() for eff in self.__efforts]', '''        self.__old_task_refs = [eff.task() for eff in self.__efforts]
        self.__old_memberships = [
            old is not None and any(existing is eff for existing in old.efforts())
            for eff, old in zip(self.__efforts, self.__old_task_refs)
        ]''')
        cls = method(cls, 'do_command', '''
        def do_command(self):
            super().do_command()
            if not self.__tasks:
                return
            target = self.__tasks[0]
            for eff in self.__efforts:
                eff.setTask(target)
                if not any(existing is eff for existing in target.efforts()):
                    target.addEffort(eff)
        ''')
        cls = method(cls, 'undo_command', '''
        def undo_command(self):
            super().undo_command()
            if not self.__tasks:
                return
            target = self.__tasks[0]
            for eff, old, was_member in zip(self.__efforts, self.__old_task_refs, self.__old_memberships):
                if was_member and old is target:
                    continue
                if any(existing is eff for existing in target.efforts()):
                    target.removeEffort(eff)
                if was_member and old is not None:
                    eff.setTask(old)
                    if not any(existing is eff for existing in old.efforts()):
                        old.addEffort(eff)
        ''')
        return cls
    return edit_class(source, 'AddEffortCommand', change)


TRANSFORMS = {
    'guitk/viewer/basetk.py': base_viewer,
    'guitk/menutk.py': menus,
    'guitk/uicommand/uicommandtk.py': commands,
    'domain/effort/reducer.py': reducer,
    'domain/effort/composite.py': composite,
    'command/effortCommands.py': add_effort,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository', type=Path)
    parser.add_argument('--apply', action='store_true', help='Applique après validation de tous les fichiers')
    args = parser.parse_args()
    root = args.repository
    if not (root/'taskcoachlib').is_dir():
        root = root/'taskcoach'
    root = root/'taskcoachlib'
    changes = []
    # Validation de chaque modification avant la première écriture.
    for relative, transform in TRANSFORMS.items():
        path = root/relative
        old = path.read_text(encoding='utf-8')
        try:
            new = transform(old)
            compile(new, str(path), 'exec')
        except Exception as error:
            raise SystemExit(f'{relative} : {error}\nAucun fichier modifié.') from error
        changes.append((path, old, new))
    for name in ('efforttk.py', 'refreshertk.py'):
        path = root/'guitk/viewer'/name
        old = path.read_text(encoding='utf-8')
        new = (Path(__file__).parent/name).read_text(encoding='utf-8')
        compile(new, str(path), 'exec')
        changes.append((path, old, new))
    for path, old, new in changes:
        relative = path.relative_to(root.parent)
        print(''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                  fromfile='a/'+str(relative), tofile='b/'+str(relative))), end='')
    if args.apply:
        for path, _, new in changes:
            path.write_text(new, encoding='utf-8')
        print(f'\n{len(changes)} fichiers mis à jour. Vérifier git diff et lancer les tests.')
    else:
        print('\nAperçu uniquement ; relancer avec --apply pour modifier les fichiers.')


if __name__ == '__main__':
    main()
