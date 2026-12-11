#!/usr/bin/env python3
"""Prépare un patch des quatre dépendances de base_uicommandtk.py.

Usage depuis la racine du dépôt freedomsha/taskcoach :
  python /chemin/prepare_uicommandtk_integration.py . > integration_uicommandtk.patch
  git apply --check integration_uicommandtk.patch
  git apply integration_uicommandtk.patch

Ce script ne modifie aucun fichier. Les SHA Git sont ceux lus sur master lors
de l'audit ; il refuse une version différente plutôt que d'écraser tes changements.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
from pathlib import Path
import sys
import textwrap

PREFIX = 'taskcoach/taskcoachlib/guitk/'


def replace_method(source, cls, method, replacement):
    """Remplace une méthode AST identifiée sans toucher le reste du fichier."""
    tree = ast.parse(source)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls]
    if len(classes) != 1:
        raise ValueError(f'Classe non unique ou absente : {cls}')
    matches = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and n.name == method]
    if len(matches) != 1:
        raise ValueError(f'Méthode non unique ou absente : {cls}.{method}')
    node = matches[0]
    start = min([node.lineno] + [n.lineno for n in node.decorator_list]) - 1
    end = node.end_lineno
    lines = source.splitlines(keepends=True)
    text = textwrap.indent(textwrap.dedent(replacement).strip('\n'), '    ') + '\n'
    return ''.join(lines[:start]) + text + ''.join(lines[end:])


def settings(source):
    source = replace_method(source, 'BooleanSettingsCommand', 'onUpdateUI', '''
        def onUpdateUI(self, event=None):
            """Synchronise l'état visuel depuis le modèle, sans écrire les réglages."""
            super().onUpdateUI(event)
            variable = getattr(self, "_variable", None)
            if not isinstance(variable, tk.Variable):
                return
            if self.kind == "checkbutton":
                checked = bool(self.isSettingChecked())
                if bool(variable.get()) != checked:
                    variable.set(checked)
            elif self.kind == "radiobutton":
                checked = bool(self.isSettingChecked())
                selected = str(variable.get()) == str(self.value)
                if checked and not selected:
                    variable.set(str(self.value))
                elif not checked and selected:
                    variable.set("__taskcoach_no_selection__")
    ''')
    source = replace_method(source, 'BooleanSettingsCommand', 'addToMenu', '''
        def addToMenu(self, menu, window, position=None):
            """Renvoie l'index réel calculé par la classe de base."""
            return super().addToMenu(menu, window, position)
    ''')
    source = replace_method(source, 'UICheckCommand', '__init__', '''
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("kind", "checkbutton")
            super().__init__(*args, **kwargs)
            self._is_checked = bool(self.isSettingChecked())
            variable = getattr(self, "_variable", None)
            if isinstance(variable, tk.Variable):
                variable.set(self._is_checked)
            else:
                master = self.mainWindow() or tk._default_root
                if master is not None:
                    self._variable = tk.BooleanVar(master=master, value=self._is_checked)
            # Pas de trace d'écriture : la commande seule persiste le réglage.
    ''')
    source = replace_method(source, 'UICheckCommand', '_on_variable_changed', '''
        def _on_variable_changed(self, *args):
            """Ancien hook conservé pour compatibilité, non lié à la variable."""
            pass
    ''')
    source = replace_method(source, 'UICheckCommand', 'doCommand', '''
        def doCommand(self, event=None):
            """Persiste la valeur déjà basculée par Tk ou onCommandActivate."""
            self.settings.setboolean(self.section, self.setting, self._isMenuItemChecked(event))
    ''')
    source = replace_method(source, 'UIRadioCommand', '__init__', '''
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("kind", "radiobutton")
            kwargs.setdefault("bitmap", "")
            super().__init__(*args, **kwargs)
            self._is_checked = bool(self.isSettingChecked())
            master = self.mainWindow() or tk._default_root
            if master is not None:
                self._ensure_variable(master)

        def _ensure_variable(self, master):
            """Partage une variable par groupe de réglages et par viewer."""
            from weakref import WeakValueDictionary
            root = master._root()
            groups = getattr(root, "_uicommand_radio_groups", None)
            if groups is None:
                groups = root._uicommand_radio_groups = WeakValueDictionary()
            key = (type(self), id(self.settings), id(getattr(self, "viewer", None)),
                   self.section, self.setting)
            variable = groups.get(key)
            if variable is None:
                variable = tk.StringVar(master=master, value="__taskcoach_no_selection__")
                groups[key] = variable
            self._variable = variable
            if self.isSettingChecked():
                variable.set(str(self.value))
            return variable
    ''')
    source = replace_method(source, 'UIRadioCommand', '_on_variable_changed', '''
        def _on_variable_changed(self, *args):
            """Ancien hook conservé ; le rafraîchissement ne modifie pas le modèle."""
            pass
    ''')
    return replace_method(source, 'UIRadioCommand', 'doCommand', '''
        def doCommand(self, event=None):
            """Persiste la valeur métier de l'option sélectionnée."""
            self.settings.setvalue(self.section, self.setting, self.value)
    ''')


def menus(source):
    source = replace_method(source, 'Menu', '_reindexMenuEntries', '''
        def _reindexMenuEntries(self):
            """Utilise l'identité Tcl pour les UICommand, pas leur libellé."""
            for entry in list(self._menu_entries.values()):
                command = entry["command"]
                indices = getattr(command, "menuIndices", None)
                if callable(indices):
                    live = indices(self)
                    if live:
                        entry["index"] = live[-1]
                    else:
                        self.forgetUICommand(command)
                    continue
                # Conserve le comportement historique pour les entrées structurelles.
                text = command.getMenuText() if hasattr(command, "getMenuText") else getattr(command, "menuText", "")
                label, _ = self._splitMenuText(text)
                end = self.index("end")
                for index in range(int(end) + 1 if end is not None else 0):
                    try:
                        if self.entrycget(index, "label") == label:
                            entry["index"] = index
                            break
                    except tk.TclError:
                        continue
    ''')
    source = replace_method(source, 'Menu', 'DestroyItem', '''
        def DestroyItem(self, menuItem_id):
            """Supprime une entrée et ne laisse pas de raccourci orphelin."""
            self._reindexMenuEntries()
            try:
                index = self.index(menuItem_id)
                if index is None:
                    return
                self.delete(index)
            except tk.TclError:
                log.debug("Entrée déjà supprimée", exc_info=True)
                return
            for entry in list(self._menu_entries.values()):
                command = entry["command"]
                indices = getattr(command, "menuIndices", None)
                if callable(indices):
                    live = indices(self)
                    if live:
                        entry["index"] = live[-1]
                    else:
                        self.forgetUICommand(command)
                elif entry["index"] == index:
                    self.forgetUICommand(command)
                elif entry["index"] > index:
                    entry["index"] -= 1

        def forgetUICommand(self, command):
            """Désinscrit cette commande et ses seuls bindings globaux."""
            self._menu_entries.pop(id(command), None)
            remaining = []
            for binding in self._binding_ids:
                if binding["command"] is not command:
                    remaining.append(binding)
                    continue
                sequence = binding["sequence"]
                try:
                    self._window._unbind(("bind", "all", sequence), binding["binding_id"])
                except (tk.TclError, AttributeError):
                    log.debug("Raccourci déjà supprimé : %s", sequence, exc_info=True)
                self._bound_sequences.discard(sequence)
                accelerator = binding.get("accelerator")
                if accelerator in self._accels:
                    self._accels.remove(accelerator)
            self._binding_ids[:] = remaining
    ''')
    source = replace_method(source, 'Menu', 'updateUICommandEntry', '''
        def updateUICommandEntry(self, uiCommand):
            """Actualise une entrée sans écraser ses mnémoniques ni son identité."""
            entry = self._menu_entries.get(id(uiCommand))
            if entry is None:
                return False
            indices = getattr(uiCommand, "menuIndices", None)
            if callable(indices):
                live = indices(self)
                if not live:
                    self.forgetUICommand(uiCommand)
                    return False
                uiCommand.update_ui_binding()
                entry["index"] = live[-1]
                entry["label"] = self.entrycget(live[-1], "label")
                return True
            # Préserve les autres types de commandes du conteneur.
            try:
                index = entry["index"]
                end = self.index("end")
                if end is None or index > int(end):
                    return False
                text = uiCommand.getMenuText() if hasattr(uiCommand, "getMenuText") else getattr(uiCommand, "menuText", "")
                label, _ = self._splitMenuText(text)
                options = {"label": label}
                if hasattr(uiCommand, "enabled"):
                    options["state"] = tk.NORMAL if uiCommand.enabled() else tk.DISABLED
                self.entryconfigure(index, **options)
                entry["label"] = label
                return True
            except (tk.TclError, TypeError, ValueError):
                log.debug("Entrée non actualisable", exc_info=True)
                return False
    ''')
    old = '        self._menu_entries.clear()\n'
    new = '''        for entry in list(self._menu_entries.values()):
            indices = getattr(entry["command"], "menuIndices", None)
            if callable(indices):
                indices(self)
        registry = getattr(self, "_uicommand_registry", None)
        if registry is not None:
            registry.commands.clear()
''' + old
    if source.count(old) != 1:
        raise ValueError('Point d’intégration de Menu.clearMenu non unique')
    source = source.replace(old, new, 1)
    source = replace_method(source, 'Menu', 'bindAccelerator', '''
        def bindAccelerator(self, uiCommand):
            """Lie les séquences natives déclarées par une UICommand."""
            accelerator = self._commandAccelerator(uiCommand)
            if not accelerator:
                return None
            sequences = getattr(uiCommand, "accelerators", None)
            if callable(sequences):
                sequences = sequences()
            else:
                sequences = [self._convertAcceleratorToTkSequence(accelerator)]
            last_id = None
            for sequence in sequences:
                if not sequence or sequence in self._bound_sequences:
                    continue
                binding_id = self._window.bind_all(
                    sequence,
                    lambda event, command=uiCommand: self._invokeUICommand(command, event),
                    add="+",
                )
                if binding_id:
                    self._binding_ids.append({"sequence": sequence,
                        "binding_id": binding_id, "command": uiCommand,
                        "accelerator": accelerator})
                    self._bound_sequences.add(sequence)
                    self._accels.append(accelerator)
                    last_id = binding_id
            return last_id
    ''')
    return replace_method(source, 'Menu', '_invokeUICommand', '''
        def _invokeUICommand(self, uiCommand, event=None):
            """Transmet l'événement et laisse passer les commandes désactivées."""
            try:
                safe_enabled = getattr(uiCommand, "_safe_enabled", None)
                if callable(safe_enabled):
                    if not safe_enabled(event):
                        return None
                    uiCommand.onCommandActivate(event)
                else:
                    if hasattr(uiCommand, "enabled") and not uiCommand.enabled():
                        return None
                    if hasattr(uiCommand, "onCommandActivate"):
                        uiCommand.onCommandActivate()
                    elif hasattr(uiCommand, "doCommand"):
                        uiCommand.doCommand()
                    elif callable(uiCommand):
                        uiCommand()
                    else:
                        return None
            except Exception:
                log.exception("Échec du raccourci pour %r", uiCommand)
            return "break"
    ''')


def commands(source):
    source = replace_method(source, 'ToggleCategory', 'onUpdateUI', '''
        def onUpdateUI(self, event=None):
            super().onUpdateUI(event)
            if self._safe_enabled(event):
                variable = getattr(self, "_variable", None)
                if variable is not None:
                    checked = bool(self.__all_selected_items_are_in_category())
                    if bool(variable.get()) != checked:
                        variable.set(checked)
    ''')
    source = replace_method(source, 'ToggleCategoryFilter', 'addToMenu', '''
        def addToMenu(self, menu, window, position=None):
            self._is_checked = bool(self.category.isFiltered())
            self._ensure_variable(menu).set(self._is_checked)
            return super().addToMenu(menu, window, position)

        def onUpdateUI(self, event=None):
            super().onUpdateUI(event)
            variable = getattr(self, "_variable", None)
            if variable is not None:
                checked = bool(self.category.isFiltered())
                if bool(variable.get()) != checked:
                    variable.set(checked)
    ''')
    source = replace_method(source, 'EffortStop', 'updateUI', '''
        def updateUI(self):
            """Met à jour l'icône, le texte et l'état sans traiter les tuples comme des widgets."""
            paused = self.anyStoppedEfforts() and not self.anyTrackedEfforts()
            self.updateToolState(not paused)
            bitmapName = self.bitmap if paused else self.bitmap2
            widget = self.toolbar.getToolWidget(self.id) if self.toolbar else None
            if (bitmapName != self.__currentBitmap
                    or widget is not getattr(self, "_currentBitmapWidget", None)):
                self.updateToolBitmap(bitmapName)
                self.__currentBitmap = bitmapName
                self._currentBitmapWidget = widget
            self.updateMenuItems(paused)
    ''')
    return replace_method(source, 'EffortStop', 'updateMenuItems', '''
        def updateMenuItems(self, paused):
            """Délègue la mise à jour des libellés à la classe de base."""
            self.updateMenuText(self.getMenuText(paused))
    ''')


def toolbar(source):
    old = '            self.tools.append(widget)\n'
    new = old + '''            register = getattr(ui_command, "_ensure_toolwidget", None)
            if callable(register) and widget is not None:
                register(self, widget)
'''
    if source.count(old) != 1:
        raise ValueError('Point d’intégration de ToolBar.appendUICommand non unique')
    return source.replace(old, new, 1)


# Les empreintes empêchent de modifier sans contrôle une version différente.
FILES = {
    'uicommand/settings_uicommandtk.py': ('3ffbe0d560d3e9d3ead122c1c8f77a19bf865c5a', settings),
    'menutk.py': ('bd6186fed4fefc9d9c4fd7cd3d8d3d37dfcd3586', menus),
    'uicommand/uicommandtk.py': ('f7876f2031267ec50f5c4bb24239d4f52163fbf8', commands),
    'toolbarttk.py': ('389779f7a5d1268eb514127817ec8bf87ea7358f', toolbar),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository', type=Path, help='Racine du dépôt Git Task Coach')
    args = parser.parse_args()
    patch = []
    for relative, (expected, transform) in FILES.items():
        path = PREFIX + relative
        original = (args.repository / path).read_bytes()
        sha = hashlib.sha1(f'blob {len(original)}\0'.encode() + original).hexdigest()
        if sha != expected:
            parser.error(f'{path} a changé : SHA {sha}, attendu {expected}. '
                         'Aucun patch émis. Revoir les transformations avant application.')
        source = original.decode('utf-8')
        revised = transform(source)
        compile(revised, path, 'exec')
        patch.extend(difflib.unified_diff(source.splitlines(keepends=True), revised.splitlines(keepends=True),
                                         fromfile='a/' + path, tofile='b/' + path))
    for line in patch:
        sys.stdout.write(line)
        if not line.endswith("\n"):
            sys.stdout.write("\n\\ No newline at end of file\n")


if __name__ == '__main__':
    main()
