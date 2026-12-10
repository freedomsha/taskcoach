#!/usr/bin/env python3
"""Consolidation ciblée Task Coach Tkinter, audit du 10/12/2026.

Exécution depuis la racine du dépôt (ou son dossier taskcoach):
    python consolider_tasktk.py --root . --patch tasktk_audit.patch
    git apply --check tasktk_audit.patch  # depuis la racine du dépôt
    git apply tasktk_audit.patch

Sans --apply, ne touche à aucun fichier source. Les modifications sont
calculées sur les sources locales, par AST, en conservant les méthodes non
visées. Le hash Git du fichier principal est contrôlé par défaut.
"""
import argparse
import ast
import difflib
import hashlib
from pathlib import Path
import textwrap

EXPECTED = '011c11d128c644611bb77b5453a3466b1e0a4606'


def blob_sha(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


class Source:
    """Édition structurée, sans reformater le reste du module."""
    def __init__(self, value):
        self.value = value

    def cls(self, name):
        matches = [n for n in ast.walk(ast.parse(self.value))
                   if isinstance(n, ast.ClassDef) and n.name == name]
        if len(matches) != 1:
            raise ValueError(f'Classe {name}: {len(matches)} occurrences')
        return matches[0]

    def method(self, cls, name):
        nodes = [n for n in self.cls(cls).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        if not nodes:
            raise ValueError(f'Méthode absente: {cls}.{name}')
        return nodes[-1]

    def segment(self, node):
        return ''.join(self.value.splitlines(keepends=True)[node.lineno-1:node.end_lineno])

    def replace_node(self, node, source):
        lines = self.value.splitlines(keepends=True)
        start = min([node.lineno] + [n.lineno for n in getattr(node, 'decorator_list', [])])
        replacement = textwrap.indent(textwrap.dedent(source).strip('\n'), ' ' * node.col_offset)
        lines[start-1:node.end_lineno] = [replacement + '\n'] if replacement else []
        self.value = ''.join(lines)

    def set(self, cls, name, source):
        self.replace_node(self.method(cls, name), source)

    def drop(self, cls, *names):
        for name in names:
            while any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name
                      for n in self.cls(cls).body):
                self.replace_node(self.method(cls, name), '')

    def add(self, cls, source):
        node = self.cls(cls)
        lines = self.value.splitlines(keepends=True)
        lines.insert(node.end_lineno, '\n' + textwrap.indent(textwrap.dedent(source).strip('\n'), ' ' * (node.col_offset+4)) + '\n')
        self.value = ''.join(lines)

    def sub(self, old, new, *, count=1):
        found = self.value.count(old)
        if found < count or (count == 1 and found != 1):
            raise ValueError(f'Ancre ambiguë ou absente ({found}): {old[:120]!r}')
        self.value = self.value.replace(old, new, count)

    def checked(self):
        compile(self.value, '<source générée>', 'exec')
        return self.value


def tasks(text):
    s = Source(text)
    s.sub('from taskcoachlib.guitk import artprovidertk, mainwindowtk', 'from taskcoachlib.guitk import artprovidertk')
    s.sub('import logging\n', 'import ast\nimport logging\n')
    # La base gère déjà le cycle de vie, les observateurs et la présentation.
    s.set('BaseTaskViewer', '__init__', '''
        def __init__(self, *args, **kwargs):
            """Construit la présentation, puis inscrit les observateurs d'apparence."""
            self._task_balloon_after = None
            super().__init__(*args, **kwargs)
            self.__registerForAppearanceChanges()
            self._task_balloon_after = self.after_idle(self.__DisplayBalloon)
    ''')
    s.set('BaseTaskViewer', '__DisplayBalloon', '''
        def __DisplayBalloon(self):
            """Affiche l'aide sur les filtres tant que le viewer est vivant."""
            self._task_balloon_after = None
            if not self._detached:
                self._show_balloon('filtershiftclick', self.toolbar, _('Filters'),
                    _('Shift-click on a filter tool to see only tasks belonging to the corresponding status'))
    ''')
    s.set('BaseTaskViewer', 'to_tk_color', '''
        @staticmethod
        def to_tk_color(rgb):
            """Convertit un triplet ou quadruplet RGB(A) en couleur Tcl."""
            if rgb is None or isinstance(rgb, str):
                return rgb
            r, g, b = rgb[:3]
            return '#%02x%02x%02x' % (r, g, b)
    ''')
    s.set('BaseTaskViewer', 'detach', '''
        def detach(self):
            """Annule l'aide différée, puis libère les abonnements de la base."""
            token = getattr(self, '_task_balloon_after', None)
            if token is not None:
                try:
                    self.after_cancel(token)
                except tk.TclError:
                    pass
                self._task_balloon_after = None
            super().detach()
    ''')
    s.set('BaseTaskViewer', 'onAppearanceSettingChange', '''
        def onAppearanceSettingChange(self, value):
            """Actualise l'apparence sans recharger inutilement la barre d'outils."""
            if not self._detached:
                self.refresh()
    ''')
    s.add('BaseTaskViewer', '''
        def statusMessages(self):
            """Calcule le statut à partir de la présentation courante."""
            return TaskViewerStatusMessages(self)()
    ''')
    s.set('BaseTaskTreeViewer', '__init__', '''
        def __init__(self, *args, **kwargs):
            """Construit les rafraîchisseurs après l'initialisation du contrôle."""
            do_refresh = kwargs.pop('doRefresh', True)
            self.secondRefresher = self.minuteRefresher = None
            super().__init__(*args, **kwargs)
            if do_refresh:
                self.secondRefresher = refreshertk.SecondRefresher(
                    self, task.Task.trackingChangedEventType())
                self.minuteRefresher = refreshertk.MinuteRefresher(self)
    ''')
    s.set('BaseTaskTreeViewer', 'detach', '''
        def detach(self):
            """Arrête les horloges avant la libération de la présentation."""
            try:
                second = getattr(self, 'secondRefresher', None)
                minute = getattr(self, 'minuteRefresher', None)
                self.secondRefresher = self.minuteRefresher = None
                try:
                    if second is not None:
                        second.removeInstance()
                finally:
                    if minute is not None:
                        minute.stopClock()
            finally:
                super().detach()
    ''')
    s.set('BaseTaskTreeViewer', 'createTaskPopupMenu', '''
        def createTaskPopupMenu(self):
            """Construit le menu métier, sans supposer la présence de TkinterDnD."""
            return menutk.TaskPopupMenu(
                parent=self, settings=self.settings, tasks=self.presentation(),
                efforts=self.taskFile.efforts(), categories=self.taskFile.categories(),
                taskViewer=self, parent_window=self.winfo_toplevel())
    ''')
    s.add('BaseTaskTreeViewer', '''
        def getSupportedPasteTypes(self):
            """Une vue de tâches accepte uniquement des tâches au collage."""
            return (task.Task,)

        def onEdit(self, item):
            """Édite l'objet métier activé, même si la notification de sélection est différée."""
            if item is not None:
                return self.editItemDialog([item], bitmap='edit')
    ''')
    s.set('BaseTaskTreeViewer', 'editItemDialog', '''
        def editItemDialog(self, items, bitmap, columnName='', items_are_new=False):
            """Route les tâches et les efforts vers leurs éditeurs respectifs."""
            items = list(items)
            if not items:
                return None
            if all(isinstance(item, task.Task) for item in items):
                return super().editItemDialog(items, bitmap, columnName=columnName,
                                              items_are_new=items_are_new)
            from taskcoachlib.guitk.dialog.editor import EffortEditor
            if all(isinstance(item, domain.effort.Effort) for item in items):
                return EffortEditor(self.winfo_toplevel(), items, self.settings,
                    self.taskFile.efforts(), self.taskFile, bitmap=bitmap,
                    items_are_new=items_are_new)
            raise TypeError('Sélection hétérogène de tâches et efforts')
    ''')
    # Contrôle principal : un seul adaptateur et aucun iid stocké dans le viewer.
    s.set('Taskviewer', '__init__', '''
        def __init__(self, parent, task_file, settings, *args, **kwargs):
            """Initialise le viewer coopératif et raccorde ses menus après ses colonnes."""
            kwargs.setdefault('settingsSection', 'taskviewer')
            super().__init__(parent, task_file, settings, *args, **kwargs)
            self._subscribe(self.onTreeListModeChanged,
                            f'settings.{self.settingsSection()}.treemode')
            self._createPopupMenus()
            if self.minuteRefresher is not None:
                self._updateMinuteRefresher()
    ''')
    s.set('Taskviewer', 'createWidget', '''
        def createWidget(self, parent):
            """Construit le contrôle métier unique ; la base gère son placement."""
            return self._createTaskControl(parent, treectrltk.TreeListCtrl)
    ''')
    s.add('Taskviewer', '''
        def _createTaskControl(self, parent, control_class, **extra):
            """Construit le contrôle standard ou à cases avec le même contrat."""
            images = self.createImageList()
            self._columns = self._createColumns()
            options = self.widgetCreationKeywordArguments()
            options.update(extra)
            widget = control_class(parent, adapter=self, columns=self._columns,
                selectCommand=self.onSelect, editCommand=uicommand.Edit(viewer=self),
                dragAndDropCommand=uicommand.TaskDragAndDrop(
                    taskList=self.presentation(), viewer=self),
                validateDrag=self.validateDrag, show_children=self.isTreeViewer,
                resizeableColumn=0, **options)
            widget.AssignImageList(images)
            return widget

        def _updateMinuteRefresher(self):
            """Active l'horloge seulement si une colonne dépend du temps courant."""
            refresher = getattr(self, 'minuteRefresher', None)
            if refresher is not None:
                if self.isVisibleColumnByName('timeLeft'):
                    refresher.startClock()
                else:
                    refresher.stopClock()
    ''')
    s.set('Taskviewer', '_createPopupMenus', '''
        def _createPopupMenus(self):
            """Raccorde les deux menus au dispatch unique de TreeListCtrl."""
            self.item_popup_menu = self.createTaskPopupMenu()
            self.column_popup_menu = self.createColumnPopupMenu()
            self._popupMenus.extend([self.item_popup_menu, self.column_popup_menu])
            self.widget.itemPopupMenu = self.item_popup_menu
            self.widget.columnPopupMenu = self.column_popup_menu
            self.widget._bind_popup_dispatch()
    ''')
    s.set('Taskviewer', 'createColumnPopupMenu', '''
        def createColumnPopupMenu(self):
            """Le parent Tk est le contrôle, le propriétaire métier est le viewer."""
            return menutk.ColumnPopupMenu(parent=self.widget,
                parent_mainwindow=self.winfo_toplevel(), viewer=self)
    ''')
    s.set('Taskviewer', 'isTreeViewer', '''
        def isTreeViewer(self):
            """Lit la configuration avant la construction, puis le mode du trieur."""
            mode = getattr(self.presentation(), 'isTreeMode', None)
            if callable(mode):
                return bool(mode())
            return self.settings.getboolean(self.settingsSection(), 'treemode')
    ''')
    s.set('Taskviewer', 'onTreeListModeChanged', '''
        def onTreeListModeChanged(self, value):
            """Synchronise filtre/trieur et affichage, y compris si aucun tri ne change."""
            if self._detached:
                return
            if isinstance(value, str):
                value = value.strip().lower() in ('true', '1', 'yes', 'on')
            self.presentation().setTreeMode(bool(value))
            self.refresh()
    ''')
    s.set('Taskviewer', 'showColumn', '''
        def showColumn(self, column, show=True, *args, **kwargs):
            """Délègue la visibilité et synchronise l'horloge après la modification."""
            result = super().showColumn(column, show, *args, **kwargs)
            self._updateMinuteRefresher()
            return result
    ''')
    s.set('Taskviewer', 'curselection', '''
        def curselection(self, forceUpdate=False):
            """Lit des objets métier, jamais les valeurs textuelles des colonnes."""
            if not self._widget_is_available(self.widget):
                return []
            if forceUpdate:
                self.updateSelection(sendViewerStatusEvent=False)
            return list(self.widget.curselection())
    ''')
    s.set('Taskviewer', 'curselectionIsInstanceOf', '''
        def curselectionIsInstanceOf(self, class_):
            """Teste effectivement les objets sélectionnés."""
            return super().curselectionIsInstanceOf(class_)
    ''')
    s.set('Taskviewer', 'activate', '''
        def activate(self):
            """Active le viewer et conserve l'aide sur le tri manuel."""
            super().activate()
            self._show_balloon('manualordering', self.widget, _('Manual ordering'),
                _('Show the manual ordering column and drag items from that column to reorder them.'))
    ''')
    # Retirer les démonstrations et les redéfinitions qui court-circuitent la base.
    s.drop('Taskviewer', 'refresh', 'refreshItems', 'title', 'bitmap',
           'isShowingAttachments', 'isShowingCategories', 'isShowingEffort', 'isShowingNotes',
           'isShowingTasks', 'isViewerContainer', 'domainObjectsToView',
           '_add_task_to_tree', '_insert_tasks', '_refresh_task_details',
           '_get_task_status', '_get_task_priority', '_get_task_due_date', '_get_task_effort',
           '_on_tree_click', 'on_drag_start', 'on_drag_motion', 'on_drop',
           'on_select', 'onEverySecond', 'currentViewer', 'onViewerSelected',
           'addViewer', 'removeViewer', 'selectViewer', 'selectViewerAndShow', 'viewers', 'findViewer')
    # Compatibilité pour des appels anciens sans réintroduire un deuxième modèle.
    for name in ('_refresh_tasks', '_populate_tree'):
        s.set('Taskviewer', name, f'''\n            def {name}(self):
                """Alias historique ; le rafraîchissement est géré par la base."""
                return self.refresh()
        ''')
    s.set('Taskviewer', 'update_task_view', '''
        def update_task_view(self, task):
            """Actualise une ligne métier, sans reconstruire l'arbre."""
            self.refreshItems(task)
    ''')
    s.set('Taskviewer', 'onAdd', '''
        def onAdd(self, event=None):
            """Crée une tâche au moyen de la commande et de l'éditeur existants."""
            return uicommand.TaskNew(taskList=self.presentation(),
                settings=self.settings).doCommand(event)
    ''')
    s.set('Taskviewer', 'onDelete', '''
        def onDelete(self, event=None):
            """Supprime les objets métier via la commande annulable."""
            if self.curselection(forceUpdate=True):
                self.deleteItemCommand().do()
    ''')
    s.set('Taskviewer', 'show_context_menu', '''
        def show_context_menu(self, event):
            """Délègue au dispatcher du contrôle, y compris les en-têtes."""
            return self.widget.show_context_menu(event)
    ''')
    s.set('Taskviewer', '_on_column_click', '''
        def _on_column_click(self, column_name):
            """Trie la présentation selon le nom logique de la colonne."""
            self.sortBy(column_name)
    ''')
    s.set('Taskviewer', 'onBeginEdit', '''
        def onBeginEdit(self, event):
            """Le contrôle de colonne utilise déjà la valeur brute de l'objet."""
            return None
    ''')
    s.set('Taskviewer', 'onEndEdit', '''
        def onEndEdit(self, event):
            """Rafraîchit l'objet édité, sans lire les cellules comme des tâches."""
            iid = self.widget.focus()
            item = self.widget.GetItemPyData(iid) if iid else None
            if item is not None:
                self.refreshItems(item)
    ''')
    s.set('Taskviewer', 'createColumns', '''
        def createColumns(self):
            """Retourne les véritables Column du viewer et non des UICommand fictives."""
            return list(self.columns()) if self._columns else self._createColumns()
    ''')
    s.set('Taskviewer', 'getSortOrderImage', '''
        def getSortOrderImage(self):
            """Retourne le nom d'image du tri avec ou sans priorité du statut."""
            image = super().getSortOrderImage()
            return image.removesuffix('_icon') + '_with_status_icon' if self.isSortByTaskStatusFirst() else image
    ''')
    s.set('Taskviewer', 'is_visible', '''
        def is_visible(self):
            """Indique si le viewer Tk est actuellement affiché."""
            return bool(self.winfo_exists() and self.winfo_ismapped())
    ''')
    # La création des colonnes doit échouer clairement plutôt que renvoyer une liste tronquée.
    node = s.method('Taskviewer', '_createColumns')
    tr = next(n for n in node.body if isinstance(n, ast.Try))
    old = s.segment(tr)
    ls = s.value.splitlines(keepends=True)
    body = ''.join(ls[tr.body[0].lineno-1:tr.body[-1].end_lineno])
    body = ''.join(line[4:] if line.startswith('    ') else line for line in body.splitlines(keepends=True))
    s.sub(old, body)
    # Événements de dates qui manquaient dans _createAdditionalColumns.
    node = s.method('Taskviewer', '_createAdditionalColumns')
    old = s.segment(node)
    new = old.replace('                    *eventTypes,',
                      '                    *eventTypes,', 1)
    # Le premier bloc for concerne uniquement les quatre dates.
    marker = '                    *eventTypes,'
    if marker not in new:
        raise ValueError('Bloc événements des dates introuvable')
    new = new.replace(marker, '                    getattr(task.Task, name + "ChangedEventType")(),\n' + marker, 1)
    # Python accepte *args après les arguments nommés, mais pas un argument positionnel ordinaire.
    new = new.replace('                    getattr(task.Task, name + "ChangedEventType")(),\n                    *eventTypes,',
                      '                    *[getattr(task.Task, name + "ChangedEventType")(), *eventTypes],', 1)
    s.sub(old, new)
    s.set('CheckableTaskViewer', 'createWidget', '''
        def createWidget(self, parent):
            """Utilise le même contrôle métier avec le callback de cochage spécialisé."""
            return self._createTaskControl(parent, treectrltk.CheckTreeCtrl,
                                           checkCommand=self.onCheck)
    ''')
    s.set('CheckableTaskViewer', 'onCheck', '''
        def onCheck(self, event, final=True):
            """Point d'extension métier, implémenté par le viewer des prérequis."""
            return None
    ''')
    # Racines et modèle des vues graphiques.
    s.set('RootNode', 'get_tree_children', '''
        def get_tree_children(self, recursive=False):
            """Retourne une liste indépendante de la présentation et de ses racines."""
            return list(self.tasks) if recursive else list(self.tasks.rootItems())
    ''')
    s.set('SquareMapRootNode', '__getattr__', '''
        def __getattr__(self, attr):
            """Agrège une grandeur connue, avec un zéro local correctement typé."""
            if attr not in ('budget', 'budgetLeft', 'timeSpent', 'fixedFee', 'revenue', 'priority'):
                raise AttributeError(attr)
            zero = date.TimeDelta() if attr in ('budget', 'budgetLeft', 'timeSpent') else 0
            def getTaskAttribute(recursive=True):
                if not recursive:
                    return zero
                return max(sum((getattr(item, attr)(recursive=True)
                                for item in self.get_tree_children()), zero), zero)
            return getTaskAttribute
    ''')
    s.set('SquareTaskViewer', 'createWidget', '''
        def createWidget(self, parent):
            """Crée le SquareMap avec le viewer comme adaptateur métier."""
            popup = self.createTaskPopupMenu()
            self._popupMenus.append(popup)
            return SquareMap(parent, SquareMapRootNode(self.presentation()),
                             self.onSelect, self._editSquareSelection, popup, adapter=self)
    ''')
    s.add('SquareTaskViewer', '''
        def _editSquareSelection(self, event=None):
            """Édite le nœud sélectionné plutôt que l'événement Tcl."""
            items = self.curselection(forceUpdate=True)
            if items:
                return self.onEdit(items[0])
    ''')
    s.set('SquareTaskViewer', 'curselection', '''
        def curselection(self, forceUpdate=False):
            """Conserve le contrat de sélection de la base."""
            if not self._widget_is_available(self.widget):
                return []
            if forceUpdate:
                self.updateSelection(sendViewerStatusEvent=False)
            return list(self.widget.curselection())
    ''')
    s.set('SquareTaskViewer', 'curselectionIsInstanceOf', '''
        def curselectionIsInstanceOf(self, class_):
            """Teste les objets réellement sélectionnés."""
            return super().curselectionIsInstanceOf(class_)
    ''')
    s.set('SquareTaskViewer', 'getItemText', '''
        def getItemText(self, task_):
            """Affiche le sujet et la grandeur choisie."""
            text = super().getItemText(task_)
            value = self.render(getattr(task_, self.__orderBy)(recursive=False))
            return f'{text} ({value})' if value else text
    ''')
    s.set('SquareTaskViewer', 'background_color', '''
        def background_color(self, task_, depth):
            """Convertit une couleur métier en chaîne utilisable par Canvas."""
            fallback = (255-(depth*3)%100, 255-(depth*2)%100, 255-(depth*3)%100)
            return self.to_tk_color(task_.backgroundColor(recursive=True) or fallback)
    ''')
    # Le choix initial doit fixer aussi le zéro de type TimeDelta.
    s.sub('sortKeys = eval(self.settings.get(self.settingsSection(), "sortby"))',
          'sortKeys = ast.literal_eval(self.settings.get(self.settingsSection(), "sortby"))')
    s.set('SquareTaskViewer', 'on_order_by_changed', '''
        def on_order_by_changed(self, value):
            """Normalise le choix émis par les réglages (liste sérialisée ou nom)."""
            if isinstance(value, str) and value.startswith(('[', '(')):
                value = ast.literal_eval(value)
            if isinstance(value, (tuple, list)):
                value = value[0] if value else 'budget'
            if value in self.renderer:
                self.orderBy(value)
    ''')
    # Deux définitions de curselection dans TimelineViewer, dont une renvoie toujours [].
    s.drop('TimelineViewer', 'curselection', 'bitmap', 'visibleColumns')
    s.set('TimelineViewer', 'createWidget', '''
        def createWidget(self, parent):
            """Construit directement le Canvas, dans le parent fourni par basetk."""
            self.rootNode = TimelineRootNode(self.presentation())
            popup = self.createTaskPopupMenu()
            self._popupMenus.append(popup)
            return TimelineTk(parent, self.rootNode, self.onSelect,
                              self.onEdit, popup, adapter=self)
    ''')
    s.set('TimelineViewer', 'onEdit', '''
        def onEdit(self, item):
            """Édite directement la tâche ou l'effort activé."""
            return super().onEdit(item)
    ''')
    s.set('TimelineViewer', 'parallel_children', '''
        def parallel_children(self, item, recursive=False):
            """Retourne les tâches datées et filtrées dans l'ordre chronologique."""
            if isinstance(item, RootNode):
                children = item.get_tree_children(recursive)
            elif isinstance(item, task.Task):
                children = item.children(recursive=recursive)
            else:
                return []
            return sorted((child for child in children if child in self.presentation()
                           and self.bounds(child)), key=lambda child: child.plannedStartDateTime())
    ''')
    # bounds et parallel_children ne doivent pas se rappeler indirectement sans fin.
    s.set('TimelineViewer', 'bounds', '''
        def bounds(self, item):
            """Calcule l'intervalle de l'objet et de ses descendants datés."""
            times = [self._raw_start(item), self._raw_stop(item)]
            if isinstance(item, RootNode):
                children = item.get_tree_children()
            elif isinstance(item, task.Task):
                children = [child for child in item.children() if child in self.presentation()]
                children += list(item.efforts())
            else:
                children = []
            for child in children:
                times.extend(self.bounds(child))
            times = [value for value in times if value is not None]
            return (min(times), max(times)) if times else ()
    ''')
    s.set('TimelineViewer', 'start', '''
        def start(self, item, recursive=False):
            """Retourne le début disponible, ou celui des descendants."""
            bounds = self.bounds(item)
            return bounds[0] if bounds else None
    ''')
    s.set('TimelineViewer', 'stop', '''
        def stop(self, item, recursive=False):
            """Retourne la fin disponible, au minimum après le début."""
            bounds = self.bounds(item)
            return max(bounds[1], bounds[0] + 1/1440) if bounds else None
    ''')
    s.add('TimelineViewer', '''
        @staticmethod
        def _ordinal(value):
            """Conserve l'heure dans la coordonnée temporelle exprimée en jours."""
            if value is None or value == date.DateTime():
                return None
            return value.toordinal() + (value.hour*3600 + value.minute*60 + value.second)/86400

        def _raw_start(self, item):
            getter = getattr(item, 'plannedStartDateTime', None)
            return self._ordinal(getter() if callable(getter) else item.getStart())

        def _raw_stop(self, item):
            getter = getattr(item, 'dueDateTime', None)
            if callable(getter):
                value = item.completionDateTime() if item.completed() else getter()
            else:
                value = item.getStop() or date.Now()
            return self._ordinal(value)

        def label(self, item):
            """Libellé compatible avec les tâches et les efforts de la chronologie."""
            if isinstance(item, task.Task):
                return item.subject()
            if isinstance(item, RootNode):
                return item.subject()
            return render.dateTimePeriod(item.getStart(), item.getStop(), humanReadable=True)
    ''')
    s.set('TimelineViewer', 'now', '''
        def now(self):
            """Position du moment présent dans la même unité que les tâches."""
            return self._ordinal(date.Now())
    ''')
    s.set('TimelineViewer', 'sequential_children', '''
        def sequential_children(self, item):
            """Retourne les efforts dont l'intervalle peut être représenté."""
            return [effort for effort in item.efforts() if self.bounds(effort)] if isinstance(item, task.Task) else []
    ''')
    # Les calendriers recevaient le viewer et le parent alors que le constructeur
    # n'en attend qu'un. Le widget reçoit désormais son adapter séparément.
    s.set('CalendarViewer', 'onWeekStartChanged', '''
        def onWeekStartChanged(self, value):
            """Applique le jour de début, en acceptant le réglage historique booléen."""
            if not self._widget_is_available(self.widget):
                return
            monday = value if isinstance(value, bool) else str(value).lower() in ('monday', 'true', '1')
            if monday:
                self.widget.SetWeekStartMonday()
            else:
                self.widget.SetWeekStartSunday()
    ''')
    s.set('CalendarViewer', 'onWorkingHourChanged', '''
        def onWorkingHourChanged(self, value=None):
            """Synchronise les heures ouvrées avec le scheduler Tk."""
            if self._widget_is_available(self.widget):
                self.widget.SetWorkHours(self.settings.getint('view', 'efforthourstart'),
                                         self.settings.getint('view', 'efforthourend'))
    ''')
    s.set('CalendarViewer', 'reconfig', '''
        def reconfig(self):
            """Applique les options prises en charge par le scheduler Tk."""
            if not self._widget_is_available(self.widget):
                return
            section = self.settingsSection()
            widget = self.widget
            widget.SetPeriodCount(self.settings.getint(section, 'periodcount'))
            widget.SetViewType(self.settings.getint(section, 'viewtype'))
            widget.SetShowNoStartDate(self.settings.getboolean(section, 'shownostart'))
            widget.SetShowNoDueDate(self.settings.getboolean(section, 'shownodue'))
            widget.SetShowUnplanned(self.settings.getboolean(section, 'showunplanned'))
            widget.SetShowNow(self.settings.getboolean(section, 'shownow'))
            self.refresh()
    ''')
    s.set('CalendarViewer', 'SetViewType', '''
        def SetViewType(self, type_):
            """Navigue dans le calendrier et persiste la date de la vue."""
            self.widget.SetViewType(type_)
            current = self.widget.GetDate()
            today = date.Now()
            self.settings.set(self.settingsSection(), 'viewdate',
                              '' if current.date() == today.date() else current.isoformat())
    ''')
    s.set('CalendarViewer', 'configure', '''
        def configure(self, *args, **kwargs):
            """Ouvre le dialogue métier, sans casser la configuration native de Tk."""
            if args or kwargs:
                return super().configure(*args, **kwargs)
            window = CalendarConfigDialog(self.settings, self.settingsSection(), parent=self)
            window.wait_window()
            if window.result:
                self.reconfig()
    ''')
    s.set('HierarchicalCalendarViewer', 'configure', '''
        def configure(self, *args, **kwargs):
            """Respecte l'ordre des arguments du dialogue Tk."""
            if args or kwargs:
                return super().configure(*args, **kwargs)
            window = HierarchicalCalendarConfigDialog(self, self.settings, self.settingsSection())
            window.wait_window()
            if getattr(window, 'result', False):
                self.reconfig()
    ''')
    s.set('CalendarViewer', 'createWidget', '''
        def createWidget(self, parent):
            """Construit le calendrier dans le cadre prévu par la classe de base."""
            popup = self.createTaskPopupMenu()
            self._popupMenus.append(popup)
            return calendarwidgettk.Calendar(parent, self.presentation(), self.iconName,
                self.onSelect, self.onEdit, self.onCreate, self.onChangeConfig,
                popup, adapter=self, **self.widgetCreationKeywordArguments())
    ''')
    s.set('HierarchicalCalendarViewer', 'createWidget', '''
        def createWidget(self, parent):
            """Construit le vrai calendrier hiérarchique, sans widget de substitution."""
            from taskcoachlib.widgetstk import hcalendartk
            popup = self.createTaskPopupMenu()
            self._popupMenus.append(popup)
            return hcalendartk.HierarchicalCalendar(parent, self.presentation(),
                self.onSelect, self.onEdit, self.onCreate, popup,
                adapter=self, **self.widgetCreationKeywordArguments())
    ''')
    for name in ('CalendarViewer', 'HierarchicalCalendarViewer'):
        s.set(name, 'onEdit', '''
            def onEdit(self, item):
                """Édite la tâche réellement activée dans le calendrier."""
                return super().onEdit(item)
        ''')
    # Abonnements appartenant au viewer : nettoyage centralisé à la destruction.
    s.value = s.value.replace('pub.subscribe(', 'self._subscribe(').replace('pub.unsubscribe(', 'self._unsubscribe(')
    # Les statistiques sont une vraie vue Canvas, indépendante des modules wx.
    s.replace_node(s.cls('TaskStatsViewer'), STATS)
    # Conserve le nom historique sans modifier le nom de classe utilisé par factorytk.
    node = s.cls('CheckableTaskViewer')
    lines = s.value.splitlines(keepends=True)
    lines.insert(node.end_lineno, '\n\nTaskViewer = Taskviewer  # API historique wx, même classe et mêmes réglages\n')
    s.value = ''.join(lines)
    return s.checked()


STATS = '''
class TaskStatsViewer(BaseTaskViewer):
    """Statistiques de la présentation filtrée, affichées sur un Canvas Tk."""

    defaultTitle = _('Task statistics')
    defaultBitmap = 'charts_icon'

    def __init__(self, parent, task_file, settings, **kwargs):
        kwargs.setdefault('settingsSection', 'taskstatsviewer')
        super().__init__(parent, task_file, settings, **kwargs)
        self._subscribe(self.onPieChartAngleChanged,
                        f'settings.{self.settingsSection()}.piechartangle')
        self._subscribe(self.onAttributeChanged, task.Task.statusChangedEventType())

    def createWidget(self, parent):
        """Retourne un contrôle qui satisfait le contrat RefreshAllItems/RefreshItems."""
        viewer = self
        class Chart(tk.Canvas):
            def RefreshAllItems(self, count=0):
                viewer.refreshParts()
            def RefreshItems(self, *items):
                viewer.refreshParts()
            def curselection(self):
                return []
        widget = Chart(parent, highlightthickness=0, width=360, height=300)
        widget.bind('<Configure>', lambda event: self.refresh(), add='+')
        return widget

    def createClipboardToolBarUICommands(self):
        return ()

    def createEditToolBarUICommands(self):
        return ()

    def createCreationToolBarUICommands(self):
        return (uicommand.TaskNew(taskList=self.presentation(), settings=self.settings),
                uicommand.TaskNewFromTemplateButton(taskList=self.presentation(),
                    settings=self.settings, bitmap='newtmpl'))

    def createActionToolBarUICommands(self):
        return tuple(uicommand.ViewerHideTasks(taskStatus=status,
            settings=self.settings, viewer=self) for status in task.Task.possibleStatuses()) + (
            uicommand.ViewerPieChartAngle(viewer=self, settings=self.settings),)

    def createModeToolBarUICommands(self):
        """Aucune commande d'expansion pour le graphique."""
        return ()

    def initLegend(self, widget):
        """La légende est dessinée avec les secteurs du graphique."""
        self.refreshParts()

    def refreshParts(self):
        """Redessine le diagramme et sa légende depuis le modèle courant."""
        if self._detached or not self._widget_is_available(self.widget):
            return
        canvas = self.widget
        canvas.delete('all')
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        statuses = list(task.Task.possibleStatuses())
        counts = self.presentation().nrOfTasksPerStatus()
        values = [counts.get(status, 0) for status in statuses]
        total = sum(values)
        legend_height = 22 * len(statuses)
        diameter = max(20, min(width - 24, height - legend_height - 24))
        x = (width - diameter) / 2
        y = 8
        angle = self.settings.getint(self.settingsSection(), 'piechartangle')
        if total:
            for status, value in zip(statuses, values):
                if not value:
                    continue
                sweep = 360 * value / total
                color = self.getFgColor(status)
                if value == total:
                    canvas.create_oval(x, y, x+diameter, y+diameter, fill=color, outline='')
                else:
                    canvas.create_arc(x, y, x+diameter, y+diameter,
                                      start=angle, extent=sweep, fill=color, outline='')
                angle += sweep
        else:
            canvas.create_oval(x, y, x+diameter, y+diameter, outline='#808080')
            canvas.create_text(width/2, y+diameter/2, text=_('No tasks'))
        for index, (status, value) in enumerate(zip(statuses, values)):
            top = y+diameter+8+22*index
            canvas.create_rectangle(10, top+3, 24, top+17,
                                    fill=self.getFgColor(status), outline='')
            percentage = int(100 * value / total) if total else 0
            canvas.create_text(31, top+10, anchor='w',
                               text=status.countLabel % (value, percentage))

    def getFgColor(self, status):
        """Lit la couleur configurée et conserve une couleur de secours valide."""
        section = 'fgcolor_dark' if self.settings.get('window', 'theme') == 'dark' else 'fgcolor'
        try:
            rgb = ast.literal_eval(self.settings.get(section, f'{status}tasks'))
            color = self.to_tk_color(rgb)
            if status == task.status.active and color == '#000000':
                return '#3366cc'
            self.winfo_rgb(color)
            return color
        except (ValueError, SyntaxError, TypeError, tk.TclError):
            return '#808080'

    def select(self, items):
        """Un diagramme agrégé ne sélectionne aucun objet individuel."""
        return None

    def isTreeViewer(self):
        return False

    def onPieChartAngleChanged(self, value):
        self.refresh()
'''


GRAPH = '''
class TaskInterdepsViewer(BaseTaskViewer):
    """Graphe des prérequis, calculé par igraph et dessiné par Tkinter."""
    defaultTitle = _('Tasks Interdependencies')
    defaultBitmap = 'graph_icon'

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('settingsSection', 'taskinterdepsviewer')
        super().__init__(*args, **kwargs)
        for topic in (task.Task.dependenciesChangedEventType(),
                      task.Task.prerequisitesChangedEventType(),
                      task.Task.subjectChangedEventType(),
                      task.Task.budgetChangedEventType(),
                      task.Task.priorityChangedEventType()):
            if topic.startswith('pubsub'):
                self._subscribe(self.onAttributeChanged, topic)
            else:
                self.registerObserver(self.onAttributeChanged_Deprecated, eventType=topic)

    def createWidget(self, parent):
        """Construit un Canvas unique, sans image temporaire partagée."""
        viewer = self
        class GraphCanvas(tk.Canvas):
            def RefreshAllItems(self, count=0):
                viewer._refresh()
            def RefreshItems(self, *items):
                viewer._refresh()
            def curselection(self):
                return []
        widget = GraphCanvas(parent, highlightthickness=0, width=500, height=350)
        widget.bind('<Configure>', lambda event: self.refresh(), add='+')
        return widget

    def createClipboardToolBarUICommands(self):
        return ()
    def createEditToolBarUICommands(self):
        return ()
    def createCreationToolBarUICommands(self):
        return ()
    def createModeToolBarUICommands(self):
        return ()
    def createActionToolBarUICommands(self):
        return tuple(uicommand.ViewerHideTasks(taskStatus=status,
            settings=self.settings, viewer=self) for status in task.Task.possibleStatuses())

    def isTreeViewer(self):
        return False

    def select(self, items):
        """La vue du graphe est informative et ne modifie pas les dépendances."""
        return None

    @staticmethod
    def determine_vertex_weight(budget, priority):
        """Borne la taille des sommets, même pour une priorité négative."""
        return max(8, min(30, 10 + math.sqrt(max(0, budget.total_seconds()/3600)) + priority))

    @staticmethod
    def convert_rgba_to_rgb(rgba):
        """Convertit les couleurs sans l'ancien bytes.decode('hex') de Python 2."""
        return BaseTaskViewer.to_tk_color(rgba) or '#64748b'

    def form_depend_graph(self):
        """Construit les arêtes orientées prérequis -> tâche, sans dupliquer les sommets."""
        vertices, edges = [], set()
        index = {}
        def add(item):
            key = item.id()
            if key not in index:
                index[key] = len(vertices)
                vertices.append(item)
            return index[key]
        for item in self.presentation():
            for prerequisite in item.prerequisites():
                edges.add((add(prerequisite), add(item)))
        graph = igraph.Graph(n=len(vertices), edges=sorted(edges), directed=True)
        graph.vs['label'] = [item.subject() for item in vertices]
        visual_style = dict(vertex_color=[self.convert_rgba_to_rgb(item.foregroundColor(recursive=True))
                                          for item in vertices],
                            vertex_size=[self.determine_vertex_weight(item.budget(), item.priority())
                                         for item in vertices])
        return graph, visual_style

    def _refresh(self):
        """Dessine les relations dans le thread Tk, sans Cairo/Pillow ni fichier temporaire."""
        if self._detached or not self._widget_is_available(self.widget):
            return
        canvas = self.widget
        canvas.delete('all')
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        graph, style = self.form_depend_graph()
        if not graph.vcount():
            canvas.create_text(width/2, height/2, text=_('No task dependencies'))
            return
        # Layout déterministe, y compris si un ancien fichier contient un cycle.
        layout = graph.layout_circle()
        points = list(layout)
        xs, ys = zip(*points)
        x_span, y_span = max(xs)-min(xs), max(ys)-min(ys)
        pad = min(60, width/4, height/4)
        points = [(pad+(x-min(xs))/x_span*(width-2*pad) if x_span else width/2,
                   pad+(y-min(ys))/y_span*(height-2*pad) if y_span else height/2)
                  for x, y in points]
        for a, b in graph.get_edgelist():
            x1, y1 = points[a]
            x2, y2 = points[b]
            length = math.hypot(x2-x1, y2-y1)
            if length:
                ra, rb = style['vertex_size'][a], style['vertex_size'][b]
                ux, uy = (x2-x1)/length, (y2-y1)/length
                canvas.create_line(x1+ux*ra, y1+uy*ra, x2-ux*rb, y2-uy*rb,
                                   arrow='last', fill='#64748b', width=2)
        for i, (x, y) in enumerate(points):
            radius = style['vertex_size'][i]
            canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                               fill=style['vertex_color'][i], outline='')
            canvas.create_text(x, y+radius+2, anchor='n', width=120,
                               text=graph.vs[i]['label'])
'''


def extra_tasks(text):
    """Termine les ajouts sans altérer la logique métier des dates/commandes."""
    s = Source(text)
    # Fixe l'en-tête (deux chaînes adjacentes étaient concaténées).
    import re
    node = s.method('Taskviewer', '_createColumns')
    old = s.segment(node)
    new, n = re.subn(r'"ordering"\s*\n\s*"",', '"ordering", "",', old, count=1)
    if n != 1:
        raise ValueError('Signature historique ordering introuvable')
    new = new.replace('renderCallback=lambda task_: "",', 'renderCallback=lambda task_: "≡",', 1)
    s.sub(old, new)
    s.add('Taskviewer', '''
        def statusImageIndices(self, item):
            """Conserve les métadonnées historiques de l'icône de statut."""
            return {0: self.imageIndex.get(item.statusIconName(), -1)}
    ''')
    node = s.method('Taskviewer', '_createAdditionalColumns')
    old = s.segment(node)
    new = old.replace('renderCallback=lambda task_: "",',
                      'renderCallback=lambda task_: str(len(task_.attachments())) if task_.attachments() else "",', 1)
    new = new.replace('renderCallback=lambda task_: "",',
                      'renderCallback=lambda task_: str(len(task_.notes())) if task_.notes() else "",', 1)
    extra = '''
        # ttk.Treeview ne sait pas dessiner d'icône dans une cellule ordinaire.
        # Texte de statut lisible en remplacement, et métadonnées pour l'export.
        for name, header in [('status', _('Status')), ('statusIcon', _('Status icon')),
                             ('statusIconText', _('Status combo'))]:
            additional_columns.append(itemctrltk.Column(name, header,
                task.Task.statusChangedEventType(), width=self.getColumnWidth(name),
                renderCallback=lambda item: item.statusText(),
                imageIndicesCallback=self.statusImageIndices if name != 'status' else None,
                sortCallback=uicommand.ViewerSortByCommand(viewer=self, value='status'), **kwargs))
        additional_columns.append(itemctrltk.Column('id', _('ID'),
            width=self.getColumnWidth('id'), renderCallback=lambda item: item.id(),
            sortCallback=uicommand.ViewerSortByCommand(viewer=self, value='id'), **kwargs))
'''
    new = new.replace('        return additional_columns', extra+'        return additional_columns')
    s.sub(old, new)
    node = s.method('Taskviewer', 'createColumnUICommands')
    old = s.segment(node)
    new = old.replace('        return commands', '''        commands.extend(uicommand.ViewColumn(menuText=label,
            helpText=label, setting=name, viewer=self)
            for name, label in [('status', _('Status')), ('statusIcon', _('Status icon')),
                                ('statusIconText', _('Status combo')), ('id', _('ID'))])
        return commands''')
    s.sub(old, new)
    s.set('BaseTaskTreeViewer', 'onEdit', '''
        def onEdit(self, item):
            """Édite l'objet métier activé, même si la sélection est différée."""
            if item is not None:
                editor = self.editItemDialog([item], bitmap='edit')
                if editor is not None:
                    editor.show()
                return editor
    ''')
    s.add('SquareTaskViewer', '''
        def get_tree_children(self, parent=None):
            """Résout la racine synthétique avant de déléguer au vrai modèle."""
            if isinstance(parent, RootNode):
                return parent.get_tree_children()
            return super().get_tree_children(parent)
    ''')
    # Une vraie sélection d'effort ne possède pas forcément parent() ni subject().
    s.add('TimelineViewer', '''
        def updateSelection(self, sendViewerStatusEvent=True):
            """Utilise le cache général plutôt que l'index de fratrie d'un Treeview."""
            basetk.Viewer.updateSelection(self, sendViewerStatusEvent=sendViewerStatusEvent)

        def select(self, items):
            """Sélectionne les tâches ou efforts directement dans le Canvas."""
            basetk.Viewer.select(self, items)

        def curselection(self, forceUpdate=False):
            """Retourne les objets réels du Canvas, y compris les efforts."""
            if not self._widget_is_available(self.widget):
                return []
            if forceUpdate:
                self.updateSelection(sendViewerStatusEvent=False)
            return list(self.widget.curselection())

        minimum_span = 1/24  # une heure en coordonnées exprimées en jours
    ''')
    s.set('TimelineViewer', 'isTreeViewer', '''
        def isTreeViewer(self):
            """Conserve les ancêtres et le filtrage hiérarchique des tâches."""
            return True
    ''')
    s.replace_node(s.cls('TaskInterdepsViewer'), GRAPH)
    # Évite les imports inutiles, y compris l'import optionnel de TkinterDnD.
    tree = ast.parse(s.value)
    for node in reversed(tree.body):
        if isinstance(node, ast.Try) and any(isinstance(n, ast.Import) and
            any(a.name == 'tkinterdnd2' for a in n.names) for n in node.body):
            s.replace_node(node, '')
    for old in ('import struct\n', 'import tempfile\n',
                
                'from twisted.internet.threads import deferToThread\n',
                'from twisted.internet.defer import inlineCallbacks\n',
                'from taskcoachlib.guitk.uicommand.base_uicommandtk import UICommand\n'):
        # Les ancres sont des instructions d'import, pas leurs versions commentées.
        s.value = ''.join(line for line in s.value.splitlines(keepends=True) if line != old)
    # Enlève la démo autonome, jamais utilisée dans le produit.
    for node in ast.parse(s.value).body:
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            s.replace_node(node, '')
            break
    return s.checked()


def menus(text):
    s = Source(text)
    node = s.method('ColumnPopupMenu', '__init__')
    old = s.segment(node)
    new = old.replace('def __init__(self, parent, parent_mainwindow):',
                      'def __init__(self, parent, parent_mainwindow, viewer=None):')
    new = new.replace('self._viewer = parent', '''adapter = getattr(parent, 'getAdapter', None)
        self._viewer = viewer if viewer is not None else (adapter() if callable(adapter) else parent)''')
    if old == new:
        raise ValueError('Constructeur ColumnPopupMenu non reconnu')
    s.sub(old, new)
    s.set('ColumnPopupMenuMixin', '__getColumn', '''
        def __getColumn(self):
            """Aucun en-tête n'a encore été sélectionné à la construction."""
            return getattr(self, '_ColumnPopupMenuMixin__columnIndex', None)
    ''')
    return s.checked()


def itemctrl(text):
    s = Source(text)
    s.set('_CtrlWithColumnPopupMenuMixin', 'onColumnPopupMenu', '''
        def onColumnPopupMenu(self, event):
            """Mémorise le nom logique et l'indice dans les colonnes visibles du viewer."""
            if self.identify_region(event.x, event.y) not in ('heading', 'separator'):
                return None
            self._popup_column = self.columnNameAt(event.x)
            menu = self.columnPopupMenu
            if self._popup_column is None or menu is None:
                return None
            viewer = getattr(menu, '_viewer', None)
            visible = getattr(viewer, 'visibleColumns', None)
            if callable(visible):
                menu.columnIndex = next((i for i, col in enumerate(visible())
                    if (col.name() if callable(getattr(col, 'name', None)) else col)
                    == self._popup_column), None)
            return self.show_popup_menu(event, menu)
    ''')
    return s.checked()


def commands(text):
    s = Source(text)
    s.set('HideCurrentColumn', '_column_index', '''
        def _column_index(self, event):
            """Résout la colonne mémorisée, sans confondre indice Tcl et indice métier."""
            for target in (self._column_menu, event):
                for name in ('columnIndex', 'column_index'):
                    index = getattr(target, name, None)
                    if isinstance(index, int) and not isinstance(index, bool) and index >= 0:
                        return index
            widget = self.viewer.getWidget()
            popup = getattr(widget, 'popupColumn', None)
            name = popup() if callable(popup) else None
            if name is None and self._column_menu is None:
                lookup = getattr(widget, 'columnNameAt', None)
                if callable(lookup):
                    try:
                        name = lookup(widget.winfo_pointerx()-widget.winfo_rootx())
                    except tk.TclError:
                        return None
            return next((i for i, col in enumerate(self.viewer.visibleColumns())
                         if (col.name() if callable(getattr(col, 'name', None)) else col) == name), None)
    ''')
    node = s.method('TaskNew', 'doCommand')
    old = s.segment(node)
    new = old
    # Les dates explicitement fournies par un calendrier priment sur les réglages.
    import re
    for name in ('plannedStartDateTime', 'dueDateTime', 'actualStartDateTime', 'completionDateTime', 'reminder'):
        pattern = rf'kwargs\["{name}"\]\s*=\s*(\(\s*task\.Task\.\w+\(\)\s*\)|task\.Task\.\w+\(\))'
        new, n = re.subn(pattern, lambda m: f'kwargs.setdefault("{name}", {m.group(1)})', new, count=1)
        if n != 1:
            raise ValueError(f'Valeur par défaut TaskNew introuvable: {name}')
    new = new.replace('        newTaskDialog.show()', '        if show:\n            newTaskDialog.show()\n        else:\n            newTaskDialog.withdraw()')
    s.sub(old, new)
    return s.checked()


def squaremap(text):
    s = Source(text)
    s.set('SquareMap', '__init__', '''
        def __init__(self, parent, rootNode, onSelect, onEdit, popupMenu, *, adapter=None):
            """Sépare le parent graphique du viewer et cible le Canvas pour les tooltips."""
            self.__selection = []
            owner = parent if adapter is None else adapter
            self.getItemTooltipData = owner.getItemTooltipData
            squaremap.SquareMap.__init__(self, parent, model=rootNode, adapter=owner, highlight=False)
            tooltip.ToolTipMixin.__init__(self, tooltipWidget=self.canvas)
            self.__tip = tooltip.SimpleToolTip(self)
            self.selectCommand, self.editCommand, self.popupMenu = onSelect, onEdit, popupMenu
            self.bind('<<SquareSelected>>', self.onSelect, add='+')
            self.bind('<<SquareActivated>>', self.onEdit, add='+')
            self.canvas.bind('<Button-3>', self.onPopup, add='+')
    ''')
    s.set('SquareMap', 'select', '''
        def select(self, items):
            """Sélection programmée d'un objet affiché, ou effacement."""
            items = list(items)
            self.set_selected(items[0] if items else None)
            self.__selection = [self.selectedNode] if self.selectedNode is not None and self.selectedNode is not self.model else []
    ''')
    s.set('SquareMap', 'onSelect', '''
        def onSelect(self, event=None):
            """Synchronise la sélection avant d'avertir le viewer."""
            node = self.selectedNode
            self.__selection = [node] if node is not None and node is not self.model else []
            if self.selectCommand:
                self.selectCommand()
    ''')
    s.set('SquareMap', 'onPopup', '''
        def onPopup(self, event):
            """Sélectionne la cible du menu dans les coordonnées du Canvas."""
            self.on_click(event)
            self.onSelect()
            self.canvas.focus_set()
            if self.__selection and self.popupMenu is not None:
                try:
                    self.popupMenu.tk_popup(event.x_root, event.y_root)
                finally:
                    self.popupMenu.grab_release()
    ''')
    s.set('SquareMap', 'GetItemCount', '''
        def GetItemCount(self):
            """Nombre d'objets dans la présentation du modèle."""
            return len(self.model.tasks)
    ''')
    s.set('SquareMap', 'RefreshAllItems', '''
        def RefreshAllItems(self, count=0):
            """Efface une sélection devenue invisible et redessine la carte."""
            if self.selectedNode is not None and self.selectedNode not in self.model.tasks:
                self.selectedNode = None
                self.onSelect()
            self.redraw()
    ''')
    s.set('SquareMap', 'RefreshItems', '''
        def RefreshItems(self, *items):
            """Une variation de poids peut modifier toute la géométrie."""
            self.RefreshAllItems()
    ''')
    return s.checked()


def squaremap_engine(text):
    s = Source(text)
    node = s.method('SquareMap', '__init__')
    old = s.segment(node)
    new = ''.join(line for line in old.splitlines(keepends=True)
                  if 'self.pack(fill="both", expand=True)' not in line)
    s.sub(old, new)
    node = s.method('SquareMap', 'draw_box')
    old = s.segment(node)
    new = old.replace('children = self.adapter.children(node)', '''get_children = getattr(self.adapter, 'get_tree_children', None)
        children = get_children(node) if callable(get_children) else self.adapter.children(node)
        children = [child for child in children if self.adapter.value(child, node) > 0]''')
    # La racine synthétique et les tâches sans poids ne créent pas de rectangles nuls.
    s.sub(old, new)
    return s.checked()


def timeline(text):
    s = Source(text)
    s.set('TimelineTk', '__init__', '''
        def __init__(self, parent, rootNode, onSelect, onEdit, popupMenu, *, adapter=None):
            """Construit le Canvas et injecte l'adaptateur métier si fourni."""
            self.rootNode = rootNode
            self.selectCommand, self.editCommand, self.popupMenu = onSelect, onEdit, popupMenu
            self.__selection = []
            children = getattr(rootNode, 'parallel_children', None)
            nodes = list(children() if callable(children) else children or [])
            TimeLineCanvas.__init__(self, parent, nodes=nodes, on_select=self.on_select,
                                  on_activate=self.on_edit, width=800, height=400)
            if adapter is not None:
                self.adapter = adapter
                self.getItemTooltipData = adapter.getItemTooltipData
            else:
                self.getItemTooltipData = lambda item: [(None, [str(item)])]
            tooltip.ToolTipMixin.__init__(self, tooltipWidget=self)
            self.__tip = tooltip.SimpleToolTip(self)
            self.bind('<Button-3>', self.on_popup, add='+')
            self.bind('<Button-2>', self.on_popup, add='+')
    ''')
    s.set('TimelineTk', 'on_select', '''
        def on_select(self, node):
            """Ne renvoie jamais None ou la racine synthétique dans la sélection."""
            self.__selection = [node] if node is not None and node is not self.rootNode else []
            if self.selectCommand:
                self.selectCommand(node)
    ''')
    s.set('TimelineTk', 'on_edit', '''
        def on_edit(self, node):
            """Transmet le nœud activé, sans masquer les TypeError métier."""
            if node is not None and node is not self.rootNode and self.editCommand:
                self.editCommand(node)
    ''')
    s.set('TimelineTk', 'on_popup', '''
        def on_popup(self, event):
            """Met à jour la sélection avant d'afficher le menu."""
            node = self.find_node_at(event.x, event.y)
            self.set_selected(node)
            self.on_select(node)
            if node is not None and node is not self.rootNode and self.popupMenu is not None:
                try:
                    self.popupMenu.tk_popup(event.x_root, event.y_root)
                finally:
                    self.popupMenu.grab_release()
    ''')
    s.set('TimelineTk', 'GetItemCount', '''
        def GetItemCount(self):
            """Nombre de nœuds de premier niveau réellement affichés."""
            return len(self.nodes)
    ''')
    s.set('TimelineTk', 'RefreshAllItems', '''
        def RefreshAllItems(self, count=0):
            """Réévalue les racines filtrées et les dates avant chaque dessin."""
            getter = getattr(self.rootNode, 'parallel_children', None)
            nodes = list(getter() if callable(getter) else getter or [])
            self.nodes = [node for node in nodes if self.adapter.bounds(node)]
            self.Refresh()
    ''')
    s.set('TimelineTk', 'RefreshItems', '''
        def RefreshItems(self, *items):
            """Une date modifiée peut changer l'échelle de tout le graphique."""
            self.RefreshAllItems()
    ''')
    s.set('TimelineTk', 'OnBeforeShowToolTip', '''
        def OnBeforeShowToolTip(self, x, y):
            """Utilise les coordonnées locales et le hit-test réel de TimeLineCanvas."""
            item = self.find_node_at(x, y)
            if item is None or item is self.rootNode:
                return None
            data = self.getItemTooltipData(item)
            if any(lines for _, lines in data):
                self.__tip.SetData(data)
                return self.__tip
            return None
    ''')
    return s.checked()


def timeline_engine(text):
    s = Source(text)
    node = s.method('TimeLineCanvas', 'draw_timeline')
    old = s.segment(node)
    new = old.replace('if self.max_stop - self.min_start < 100:\n            self.max_stop += 100',
                      '''minimum_span = getattr(self.adapter, 'minimum_span', 100)
        if self.max_stop - self.min_start < minimum_span:
            self.max_stop = self.min_start + minimum_span''')
    if new == old:
        raise ValueError('Échelle temporelle introuvable')
    s.sub(old, new)
    return s.checked()


def calendar(text):
    s = Source(text)
    node = s.method('Calendar', '__init__')
    old = s.segment(node)
    new = old.replace('self.getItemTooltipData = parent.getItemTooltipData',
                      '''adapter = kwargs.pop('adapter', parent)
        self.getItemTooltipData = adapter.getItemTooltipData''')
    s.sub(old, new)
    return s.checked()


def hcalendar(text):
    s = Source(text)
    node = s.method('HierarchicalCalendar', '__init__')
    old = s.segment(node)
    new = old.replace('self.__adapter = parent', "self.__adapter = kwargs.pop('adapter', parent)")
    new = new.replace('self.getItemTooltipData = parent.getItemTooltipData',
                      'self.getItemTooltipData = self.__adapter.getItemTooltipData')
    s.sub(old, new)
    s.set('HierarchicalCalendar', 'GetChildren', '''
        def GetChildren(self, task):
            """Retourne les enfants filtrés, pas le dictionnaire children de Tk."""
            return self.__adapter.get_tree_children(task)
    ''')
    for name, method, fallback in [('GetBackgroundColor','backgroundColor','white'),
                                   ('GetForegroundColor','foregroundColor','black')]:
        s.set('HierarchicalCalendar', name, f'''
            def {name}(self, task):
                """Retourne une couleur Tk valide."""
                color = task.{method}(recursive=True)
                return self.__adapter.to_tk_color(color) or '{fallback}'
        ''')
    return s.checked()


def hcalendar_config(text):
    """Ne sauvegarde pas les préférences dans un fichier relatif arbitraire."""
    s = Source(text)
    node = s.method('HierarchicalCalendarConfigDialog', 'ok')
    old = s.segment(node)
    new = old.replace("            with open('config.ini', 'w') as configfile:\n                self._settings.write(configfile)",
                      "            self.result = True")
    if new == old:
        raise ValueError('Sauvegarde du dialogue hiérarchique non reconnue')
    new = new.replace('        try:\n', '        self.result = False\n        try:\n', 1)
    s.sub(old, new)
    return s.checked()


# Paths are relative to the Python package, found automatically.
CORE = {
    'guitk/viewer/tasktk.py': lambda text: extra_tasks(tasks(text)),
    'guitk/menutk.py': menus,
    'widgetstk/itemctrltk.py': itemctrl,
    'guitk/uicommand/uicommandtk.py': commands,
    'widgetstk/squaremaptk.py': squaremap,
    'thirdparty/tk3rdparty/squaremaptk.py': squaremap_engine,
    'widgetstk/timelinetk.py': timeline,
    'thirdparty/timeline/tktimeline.py': timeline_engine,
    'widgetstk/calendarwidgettk.py': calendar,
    'widgetstk/hcalendartk.py': hcalendar,
    'widgetstk/hcalendarconfigtk.py': hcalendar_config,
}


def locate(root):
    for package in (root/'taskcoach'/'taskcoachlib', root/'taskcoachlib', root):
        if (package/'guitk/viewer/tasktk.py').is_file():
            return package
    raise SystemExit('Dossier taskcoachlib introuvable ; utiliser --root.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--patch', type=Path, default=Path('tasktk_audit.patch'))
    parser.add_argument('--apply', action='store_true', help='écrit les fichiers après validation complète')
    parser.add_argument('--allow-other-revision', action='store_true',
                        help='autorise une autre révision ; les ancres restent contrôlées')
    args = parser.parse_args()
    root = args.root.resolve()
    package = locate(root)
    data = (package/'guitk/viewer/tasktk.py').read_bytes()
    sha = blob_sha(data)
    if sha != EXPECTED and not args.allow_other_revision:
        raise SystemExit(f'Révision tasktk.py différente: {sha}\nAttendu: {EXPECTED}\n'
                         'Ne pas forcer sans examiner les différences. Option: --allow-other-revision.')
    # Calcul de toutes les corrections avant toute écriture dans le projet.
    changes = []
    for relative, edit in CORE.items():
        path = package/relative
        old_bytes = path.read_bytes()
        original = old_bytes.decode('utf-8')
        try:
            updated = edit(original)
            compile(updated, str(path), 'exec')
        except Exception as exc:
            raise SystemExit(f'Arrêt sans modification des sources : {relative}: {exc}') from exc
        if original != updated:
            changes.append((path, original, updated))
    patch = []
    for path, old, new in changes:
        rel = path.relative_to(root).as_posix()
        patch.extend(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                          fromfile='a/'+rel, tofile='b/'+rel))
        print(f'{rel}: compilation syntaxique OK, {len(old.splitlines())} -> {len(new.splitlines())} lignes')
    args.patch.write_text(''.join(patch), encoding='utf-8')
    print(f'Patch généré: {args.patch.resolve()} ({len(changes)} fichiers)')
    if args.apply:
        # Vérification de concurrence avant la première écriture.
        for path, old, _ in changes:
            if path.read_bytes() != old.encode('utf-8'):
                raise SystemExit(f'Fichier modifié pendant le calcul: {path}')
        for path, _, new in changes:
            path.write_bytes(new.encode('utf-8'))
        print('Corrections écrites. Examiner git diff et lancer les tests.')
    else:
        print('Aucun fichier source modifié.')


if __name__ == '__main__':
    main()
