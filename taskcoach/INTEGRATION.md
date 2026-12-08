# Intégration de treectrltk.py

Version de référence : les deux fichiers transmis le 8 décembre 2026 ; interfaces vérifiées sur la branche master de freedomsha/taskcoach. Les liens ci-dessous renvoient à la branche consultée, qui peut évoluer.

## Installation

Remplacer `taskcoach/taskcoachlib/widgetstk/treectrltk.py` par le fichier livré. Conserver la version actuelle de `itemctrltk.py` (blob 53d6d3f0e8f0ebf88ecf0d56cf41d9a9b16b48c4) et de `draganddroptk.py` (blob 0c7bede13b0a493eaff5d2a64f7fba5e0fddd30a). Le patch est calculé sur le fichier **transmis**, non sur un autre état du dépôt.

## Contrat stable du widget

- `selection()` et `GetSelections()` : iid Tcl ; `curselection()` : objets métier ; `select(objects)` : remplace la sélection ; `itemForObject(obj)` : recherche un iid.
- `GetRootItem()` renvoie `''`. Tous les descendants sont chargés, y compris les branches repliées ; mode liste via `show_children` ou `isTreeViewer()`.
- `Column.render()` fournit toutes les valeurs, même masquées. La colonne `#0` est structurelle sauf si elle est explicitement déclarée dans les Column. Tri, masquage, menu contextuel, info-bulle et édition inline sont délégués aux mixins.
- `scheduleRefresh()` regroupe les demandes en idle ; `forceRefresh()` remplace un rafraîchissement différé ; `RefreshAllItems()` est synchrone. `RefreshItems(*objects)` actualise les lignes sans modifier leur parent. Le widget n'appelle pas update()/mainloop() pendant un refresh.
- L'adaptateur doit fournir `getRootItems()` ou équivalent et ses enfants ; préférer `get_domain_children(parent)` lorsque l'adaptateur gère son ordre spécifique. Le chemin historique `domain.children()` + `presentation()` est conservé pour les viewers existants.
- Pour l'expansion, `getItemExpanded(obj)` lit l'état métier ; `setItemExpanded(obj, expanded)` reçoit les changements utilisateur et programmatiques. Le setter est facultatif pour un adaptateur autonome ; les anciens bindings viewer doivent être adaptés.
- `CheckTreeCtrl` utilise `checkCommand(event, final=...)` : `event.GetItem()` retourne un iid, `event.domain_object` retourne l'objet, `event.IsChecked()` retourne l'état du changement. `CheckItem2` est silencieux ; `refreshAllCheckStates()` ne déclenche pas de commande.
- Le DnD métier transmet (objet cible ou None, objets glissés, part, index de colonne logique). La commande de déplacement, et non le widget, modifie le domaine.

## Corrections conseillées hors de treectrltk.py

### basetk.py — TreeViewer.__init__ (vers 1594)

[Source](https://github.com/freedomsha/taskcoach/blob/master/taskcoach/taskcoachlib/guitk/viewer/basetk.py)

Pour un TreeListCtrl (inclut CheckTreeCtrl), ne pas réinstaller les trois liaisons `<<TreeviewOpen>>`, `<<TreeviewClose>>`, `<<TreeviewSelect>>` : le widget les possède déjà. Les bindings des autres widgets doivent être conservés et adaptés selon leur API. Retirer également les appels à `event.Skip()` et `event.GetItem()` des handlers Tk lorsqu'ils sont utilisés avec d'autres Treeviews ; Tkinter ne fournit pas ces méthodes.

Ajouter à TreeViewer :

```python
def setItemExpanded(self, item, expanded):
    """Persiste l'expansion dans le contexte du viewer."""
    item.expand(expanded, context=self.settingsSection(), notify=False)
```

`notify=False` est volontaire : la branche graphique a déjà changé, et un rafraîchissement immédiat pourrait interrompre le glisser-déposer. Les opérations du viewer qui modifient la présentation entière doivent continuer à demander un refresh selon leur logique existante.

### basetk.py — Viewer.select (vers 1030)

La méthode actuelle appelle directement `selection_set(items)` avec des objets métier. Pour TreeListCtrl et CheckTreeCtrl :

```python
def select(self, items):
    items = list(items)
    self.__curselection = items
    if isinstance(self.widget, widgetstk.treectrltk.TreeListCtrl):
        self.widget.select(items)
    else:
        self.widget.selection_set(items)  # chemin existant, à adapter par widget
```

Adapter l'import à celui du module réel. Ne pas appliquer une conversion arbitraire `str(obj)` en iid.

### basetk.py — TreeViewer.get_tree_children (vers 1753)

Le code actuel appelle `parent.get_tree_children()`. La méthode métier historique est `parent.children()` (déjà utilisée dans les autres parties de Task Coach). Proposition :

```python
def get_tree_children(self, parent=None):
    if parent is None:
        return self.getRootItems()
    children = list(parent.children())
    return [child for child in self.presentation() if child in children]
```

Cette correction est nécessaire notamment pour `updateSelection()`, même si le widget livré préserve un chemin compatible pour sa propre construction.

### basetk.py — ViewerWithColumns.visibleColumns (vers 1972)

Le code actuel retourne uniquement une nouvelle Column subject. Il doit retourner le registre visible réel, dans l'ordre logique du widget. Exemple pour un widget doté de `CtrlWithColumnsMixin` :

```python
def visibleColumns(self):
    widget = getattr(self, 'widget', None)
    if widget is not None and hasattr(widget, '_visibleColumns'):
        return widget._visibleColumns()
    return [col for col in getattr(self, '_columns', ()) if col.is_shown()]
```

Vérifier le chemin des viewers qui ne possèdent pas de registre `_columns`. `DragAndDropCommand.onCommandActivate()` attend un indice dans `viewer.visibleColumns()` ; le widget traduit les indices par nom pour éviter un décalage. Cependant, le registre incomplet du viewer empêcherait encore les colonnes ordering/prerequisites/dependencies d'être reconnues.

### tasktk.py — CheckableTaskViewer.createWidget (vers 4671)

[Source](https://github.com/freedomsha/taskcoach/blob/master/taskcoach/taskcoachlib/guitk/viewer/tasktk.py)

Cette méthode appelle CheckTreeCtrl avec l'ancienne signature wx. Modifier `createWidget(self, parent)` puis construire avec des arguments nommés :

```python
widget = widgetstk.treectrltk.CheckTreeCtrl(
    parent, adapter=self, columns=self._columns,
    selectCommand=self.onSelect, checkCommand=self.onCheck,
    editCommand=uicommand.Edit(viewer=self),
    dragAndDropCommand=uicommand.TaskDragAndDrop(
        taskList=self.presentation(), viewer=self),
    itemPopupMenu=itemPopupMenu, columnPopupMenu=columnPopupMenu,
    show_children=self.isTreeViewer,
    **self.widgetCreationKeywordArguments(),
)
```

Conserver le reste de la création du viewer. Vérifier que les kwargs de création ne redéfinissent pas un argument explicite.

### categorytk.py — BaseCategoryViewer.onCheck (vers 538)

[Source](https://github.com/freedomsha/taskcoach/blob/master/taskcoach/taskcoachlib/guitk/viewer/categorytk.py)

```python
def onCheck(self, event, final):
    categoryToFilter = event.domain_object
    categoryToFilter.setFiltered(event.IsChecked())
    if final:
        self.sendViewerStatusEvent()
```

Si ce viewer doit être cochable, remplacer son `TreeListCtrl` par `CheckTreeCtrl` et transmettre `checkCommand=self.onCheck`. Ne pas appeler `event.GetItem().IsChecked()` : l'iid Tkinter est une chaîne. Les états induits doivent également être appliqués au modèle (final=False).

## Limites / choix de conception

- Un Treeview standard ne supporte qu'une image par ligne dans #0, ni widgets indépendants par cellule, ni hauteur variable par ligne. Les cases sont des PhotoImage locales ; l'image de cochage est prioritaire sur l'icône métier pour les lignes cochables. Le hit-test de l'image dépend des noms d'éléments du thème Tk. Les polices/couleurs Tk valides sont appliquées par tags ; les formats wx non traduits sont ignorés (journal debug).
- La sélection et le focus sont préservés par objets métier. La position de défilement est restaurée approximativement par fractions de la vue. Une reconstruction invalide les anciens iid. Les appels métier doivent avoir lieu dans le thread graphique.
- Les cycles/doublons d'identité dans la hiérarchie sont rejetés avant effacement. Une exception du renderer pendant l'insertion peut toutefois laisser une reconstruction partielle ; aucune transaction générale sur Tcl n'est prétendue.
- Le tri/masquage des colonnes et l'éditeur réel appartiennent aux mixins actuels. Pas de monkey patch, pas de réimplémentation du domaine, pas de commit GitHub.
- La source GitHub a été consultée via le connecteur. Le clone local a échoué (DNS). Les 16 tests ont été exécutés sous Python 3.13.5 / Tk 8.6 avec Xvfb et de petits substituts locaux des interfaces itemctrltk et draganddroptk. Le fichier de tests livré n'installe PAS ces substituts : sur le projet, il importe les vrais modules. Le lancement complet de Task Coach, le geste DnD natif via le vrai mixin, les menus/éditeurs et l'intégration TkDnD ne sont pas validés localement. Les liens et décisions ci-dessus indiquent les points à vérifier avant de considérer le fichier comme figé.

## Tests sur le dépôt

Depuis le dossier contenant `taskcoachlib` (généralement `taskcoach/`), après remplacement du module :

```bash
python -m py_compile taskcoachlib/widgetstk/treectrltk.py
python -m unittest discover -s /chemin/vers/le/dossier/de/TreeCtrlTkTest.py -p 'TreeCtrlTkTest.py' -v
```

Sur une machine sans affichage, utiliser `xvfb-run -a python -m unittest ...`.
