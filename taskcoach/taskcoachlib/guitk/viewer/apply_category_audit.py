#!/usr/bin/env python3
"""Prépare les corrections ciblées de categorytk et de ses dépendances.

Sans --apply, aucune écriture. --diff affiche la différence proposée.
Les transformations sont limitées aux classes/méthodes identifiées par AST.
"""
import argparse
import ast
import difflib
import hashlib
from pathlib import Path
import textwrap

HERE = Path(__file__).resolve().parent
ORIGINAL_SHA = '0e9a0fab17e7d768a5c00aa65cd477076403ca02431dad0252f8a1ba76c4bd41'


def class_node(source, name):
    matches = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ClassDef) and n.name == name]
    if len(matches) != 1:
        raise ValueError(f'Classe {name}: {len(matches)} occurrences')
    return matches[0]


def method_node(source, cls, name):
    matches = [n for n in class_node(source, cls).body if isinstance(n, ast.FunctionDef) and n.name == name]
    if len(matches) != 1:
        raise ValueError(f'{cls}.{name}: {len(matches)} occurrences')
    return matches[0]


def has_method(source, cls, name):
    return any(isinstance(n, ast.FunctionDef) and n.name == name for n in class_node(source, cls).body)


def block(code, indent=0):
    return textwrap.indent(textwrap.dedent(code).strip('\n'), ' ' * indent) + '\n'


def replace_node(source, node, code, indent=0):
    lines = source.splitlines(keepends=True)
    start = min([node.lineno] + [n.lineno for n in node.decorator_list]) - 1
    return ''.join(lines[:start]) + block(code, indent) + ''.join(lines[node.end_lineno:])


def replace_method(source, cls, name, code):
    return replace_node(source, method_node(source, cls, name), code, 4)


def insert_method(source, cls, before, name, code):
    if has_method(source, cls, name):
        return source
    node = method_node(source, cls, before)
    start = min([node.lineno] + [n.lineno for n in node.decorator_list]) - 1
    lines = source.splitlines(keepends=True)
    return ''.join(lines[:start]) + block(code, 4) + '\n' + ''.join(lines[start:])


def replace_once(source, old, new):
    if new in source and old not in source:
        return source
    if source.count(old) != 1:
        raise ValueError(f'Ancre non unique ou absente: {old!r}')
    return source.replace(old, new, 1)


def fix_uicommand(source):
    cls = 'ToolbarChoiceCommandMixin'
    node = method_node(source, cls, 'setChoice')
    lines = source.splitlines(keepends=True)
    segment = ''.join(lines[node.lineno-1:node.end_lineno])
    old = 'if isinstance(choice, int):'
    new = 'if isinstance(choice, int) and not isinstance(choice, bool):'
    segment = replace_once(segment, old, new)
    source = ''.join(lines[:node.lineno-1]) + segment + ''.join(lines[node.end_lineno:])
    source = replace_node(source, class_node(source, 'ToggleCategoryFilter'), '''
        class ToggleCategoryFilter(base_uicommandtk.UICommand):
            """Commande de filtre métier, sans préférence booléenne fictive."""

            def __init__(self, category, *args, **kwargs):
                self.category = category
                subject = category.subject()
                super().__init__(menuText="&" + subject.replace("&", "&&"),
                                 helpText=_("Show/hide items belonging to %s") % subject,
                                 kind="checkbutton", is_checked=category.isFiltered(), *args, **kwargs)

            def addToMenu(self, menu, window, position=None):
                self._variable.set(self.category.isFiltered())
                return super().addToMenu(menu, window, position)

            def doCommand(self, event=None):
                from taskcoachlib.guitk.viewer.categorytk import setCategoryFilter
                setCategoryFilter(self.category, self._variable.get())
                self._variable.set(self.category.isFiltered())
    ''')
    source = replace_node(source, class_node(source, 'CategoryViewerFilterChoice'), '''
        class CategoryViewerFilterChoice(ToolbarChoiceCommandMixin, settings_uicommandtk.UICheckCommand):
            """Sélectionne la combinaison ET/OU des filtres de catégories."""

            choiceLabels = [_("Filter on all checked categories"),
                            _("Filter on any checked category")]
            choiceData = [True, False]

            def __init__(self, *args, **kwargs):
                kwargs.setdefault("section", "view")
                kwargs.setdefault("setting", "categoryfiltermatchall")
                kwargs.setdefault("kind", "checkbutton")
                super().__init__(menuText=self.choiceLabels[0],
                                 helpText=_("When checked, filter on all checked categories, otherwise on any checked category"),
                                 *args, **kwargs)

            def getDefaultChoice(self):
                return self.choiceLabels[self.choiceData.index(self.isSettingChecked())]

            def isSettingChecked(self):
                return self.settings.getboolean("view", "categoryfiltermatchall")

            def _on_variable_changed(self, *args):
                """Seules les actions utilisateur écrivent la préférence."""
                pass

            def addToMenu(self, menu, window, position=None):
                self._variable.set(self.isSettingChecked())
                return super().addToMenu(menu, window, position)

            def appendToToolBar(self, *args, **kwargs):
                widget = super().appendToToolBar(*args, **kwargs)
                self.setChoice(self.isSettingChecked())
                pub.subscribe(self.on_setting_changed, "settings.view.categoryfiltermatchall")
                widget.bind("<Destroy>", self._onChoiceDestroy, add="+")
                return widget

            def _onChoiceDestroy(self, event):
                if event.widget is getattr(self, "_widget", None):
                    pub.unsubscribe(self.on_setting_changed, "settings.view.categoryfiltermatchall")
                    self._widget = None

            def doChoice(self, choice):
                self.settings.setboolean("view", "categoryfiltermatchall", bool(choice))

            def doCommand(self, event=None):
                self.doChoice(self._isMenuItemChecked(event))

            def on_setting_changed(self, value):
                self.setChoice(value)
                self._variable.set(bool(value))
    ''')
    for cls in ('ViewColumn', 'ToggleAutoColumnResizing'):
        if cls == 'ViewColumn':
            source = insert_method(source, cls, 'isSettingChecked', '__init__', '''
                def __init__(self, *args, **kwargs):
                    kwargs.setdefault("kind", "checkbutton")
                    super().__init__(*args, **kwargs)
            ''')
        source = insert_method(source, cls, 'isSettingChecked', '_on_variable_changed', '''
            def _on_variable_changed(self, *args):
                """La commande, non la trace Tk, persiste l'état du viewer."""
                pass
        ''')
        source = insert_method(source, cls, 'isSettingChecked', 'addToMenu', '''
            def addToMenu(self, menu, window, position=None):
                self._variable.set(self.isSettingChecked())
                return super().addToMenu(menu, window, position)
        ''')
    node = method_node(source, 'CategoryNew', 'doCommand')
    lines = source.splitlines(keepends=True)
    segment = ''.join(lines[node.lineno-1:node.end_lineno])
    if 'items_are_new=True' not in segment:
        # Conserver le corps actuel et ajouter seulement le paramètre de l'éditeur.
        segment = replace_once(segment, 'bitmap=self.bitmap,', 'bitmap=self.bitmap,\n            items_are_new=True,')
        source = ''.join(lines[:node.lineno-1]) + segment + ''.join(lines[node.end_lineno:])
    return source


def fix_object(source):
    names = ('id', 'creationDateTimeSortFunction', 'modificationDateTimeSortFunction')
    candidates = [n.name for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ClassDef)
                  and set(names) <= {m.name for m in n.body if isinstance(m, ast.FunctionDef)}]
    if len(candidates) != 1:
        raise ValueError('Classe de domaine portant les méthodes de tri non identifiée')
    cls = candidates[0]
    for name in names[1:]:
        node = method_node(source, cls, name)
        if node.args.kwarg is None:
            source = replace_once(source, f'def {name}():', f'def {name}(**kwargs):')
    source = insert_method(source, cls, 'id', 'idSortFunction', '''
        @staticmethod
        def idSortFunction(**kwargs):
            """Retourne une clé de tri stable par identifiant."""
            return lambda item: item.id()
    ''')
    return source


def fix_filter(source):
    node = method_node(source, 'CategoryFilter', 'detach')
    lines = source.splitlines(keepends=True)
    segment = ''.join(lines[node.lineno-1:node.end_lineno])
    if 'pub.unsubscribe(self.onFilterMatchingChanged' not in segment:
        # Ne pas supprimer le nettoyage des observateurs existants.
        target = next((line for line in segment.splitlines(keepends=True) if 'super().detach()' in line), None)
        if target is None:
            raise ValueError('CategoryFilter.detach: appel parent absent')
        indent = target[:len(target)-len(target.lstrip())]
        segment = segment.replace(target, indent + 'pub.unsubscribe(self.onFilterMatchingChanged, "settings.view.categoryfiltermatchall")\n' + target, 1)
        source = ''.join(lines[:node.lineno-1]) + segment + ''.join(lines[node.end_lineno:])
    return source


def fix_editor(source):
    source = insert_method(source, 'Editor', 'destroy', 'Show', '''
        def Show(self, show=True):
            """Compatibilité des UICommands historiques avec l'éditeur Tk."""
            if show:
                self.show()
            else:
                self.withdraw()
    ''')
    return source


def fix_factory(source):
    return replace_once(source, 'categorytk.Categoryviewer,', 'categorytk.CategoryViewer,')


def find_root(root):
    for candidate in (root / 'taskcoach' / 'taskcoachlib', root / 'taskcoachlib', root):
        if (candidate / 'guitk/viewer/categorytk.py').is_file():
            return candidate
    raise ValueError('Indiquer la racine du dépôt ou le répertoire taskcoachlib.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Racine du dépôt Task Coach')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Contrôle sans écriture (défaut)')
    mode.add_argument('--diff', action='store_true', help='Affiche le diff sans écrire')
    mode.add_argument('--apply', action='store_true', help='Applique les modifications')
    parser.add_argument('--allow-category-diff', action='store_true', help='Autorise le remplacement d’une version différente du fichier joint, après examen du diff')
    args = parser.parse_args()
    try:
        root = find_root(args.root.resolve())
        changes = {}
        path = root / 'guitk/viewer/categorytk.py'
        original = path.read_bytes()
        replacement = (HERE / 'categorytk.py').read_text(encoding='utf-8')
        if args.apply and hashlib.sha256(original).hexdigest() != ORIGINAL_SHA and original.decode('utf-8') != replacement and not args.allow_category_diff:
            raise ValueError('categorytk.py diffère du fichier joint. Examiner --diff puis utiliser --allow-category-diff si voulu.')
        changes[path] = (original.decode('utf-8'), replacement)
        for rel, transform in (
            ('guitk/uicommand/uicommandtk.py', fix_uicommand),
            ('domain/base/object.py', fix_object),
            ('domain/category/filter.py', fix_filter),
            ('guitk/dialog/editor.py', fix_editor),
            ('guitk/viewer/factorytk.py', fix_factory),
        ):
            path = root / rel
            old = path.read_text(encoding='utf-8')
            changes[path] = (old, transform(old))
        for path, (_, new) in changes.items():
            compile(new, str(path), 'exec')
    except (OSError, ValueError, SyntaxError) as exc:
        parser.exit(1, f'Arrêt avant écriture : {exc}\n')
    for path, (old, new) in changes.items():
        if old == new:
            continue
        rel = path.relative_to(root)
        if args.diff:
            print(''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                               f'a/taskcoach/taskcoachlib/{rel}', f'b/taskcoach/taskcoachlib/{rel}')), end='')
        elif args.apply:
            path.write_text(new, encoding='utf-8')
            print(f'Modifié : {rel}')
        else:
            print(f'Prêt : {rel}')
    if not args.diff:
        print('Syntaxe contrôlée. ' + ('Modifications appliquées (aucun commit).' if args.apply else 'Aucune écriture.'))


if __name__ == '__main__':
    main()
