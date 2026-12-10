# Audit de categorytk.py — Task Coach Tkinter

## Installation (depuis une copie de travail Git)

Décompresser l'archive dans un dossier **en dehors** du dépôt, puis se placer à la racine du dépôt. Remplacer `/chemin/category_audit` par le dossier extrait.

```bash
python /chemin/category_audit/apply_category_audit.py . --check
python /chemin/category_audit/apply_category_audit.py . --diff > /tmp/categorytk-audit.diff
# Lire le diff avant de poursuivre.
python /chemin/category_audit/apply_category_audit.py . --apply
git diff
```

Le script accepte également le chemin vers `taskcoachlib`. Il ne crée ni commit ni push. Les fichiers sont analysés et compilés avant écriture. Si le `categorytk.py` local diffère du fichier joint, l'application s'arrête : examiner le diff, puis utiliser explicitement `--allow-category-diff` si le remplacement est souhaité. Les autres transformations ciblent les classes et méthodes identifiées dans la branche master consultée. Elles ne constituent pas une fusion à trois voies ; conserver les modifications locales et examiner le diff.

## Modifications

| Fichier | Modifications proposées |
|---|---|
| `guitk/viewer/categorytk.py` | Viewer complet, alias historique, callbacks, huit colonnes, menus, observateurs, filtre exclusif transactionnel, actions groupées, édition et validation du glisser-déposer. |
| `guitk/uicommand/uicommandtk.py` | `ToggleCategoryFilter`, `CategoryViewerFilterChoice`, `ToolbarChoiceCommandMixin.setChoice`, `ViewColumn`, `ToggleAutoColumnResizing`, `CategoryNew`. |
| `domain/base/object.py` | Clés de tri ID et dates acceptant les arguments de `TreeSorter`. |
| `domain/category/filter.py` | Désabonnement du changement ET/OU à la destruction du filtre. |
| `guitk/dialog/editor.py` | Alias `Show(show=True)` pour les commandes historiques. |
| `guitk/viewer/factorytk.py` | Utilisation du nom canonique `CategoryViewer`. |

Aucune modification de `basetk.py`, `mixintk.py`, `itemctrltk.py` ou `treectrltk.py` : réutilisation de leur API existante. Les associations de catégories dans l'éditeur local restent gérées par son propre `onCheck`, sans utiliser le filtre global. La gestion des icônes de données est limitée par ttk.Treeview : les colonnes pièces jointes/notes affichent le nombre et la colonne d'ordre un caractère de déplacement ; l'image de la colonne d'arbre est réservée au cochage. On ne promet pas une parité pixel à pixel avec wxPython.

### Décisions de comportement à valider

- `checkAllCategories` parcourt la présentation actuelle (donc respecte la recherche), parents avant enfants. Pour une fratrie exclusive, la première catégorie dans l'ordre de présentation est choisie ; les autres sont désactivées. Un descendant d'un radio inactif ne peut pas être activé.
- `uncheckAllCategories` réinitialise tous les filtres du fichier, y compris les catégories masquées par la recherche.
- Les règles d'exclusivité du viewer global et du menu sont calculées sur le domaine complet, pas seulement sur les lignes affichées.
- Le nombre total du statut correspond à la présentation, mais le nombre de filtres actifs tient compte du fichier entier.

## Tests effectués dans l'environnement de préparation

```bash
cd /chemin/category_audit
python -m unittest -v
```

16 tests : 11 tests ciblant le code de categorytk (doubles métier) et 5 vérifiant la syntaxe et l'idempotence des transformations sur des fixtures minimales. Tous passent. Le dépôt complet n'était pas disponible dans l'environnement d'exécution ; il a été consulté fichier par fichier via GitHub. Ces tests ne valident pas les imports réels, la géométrie Tk, les interactions utilisateur ou toutes les variantes du dépôt local. Le script `--check` vérifie les transformations sur la copie locale, mais n'exécute pas Task Coach.

## Recette d'intégration sur Task Coach

1. Ouvrir un fichier avec catégories normales, catégories exclusives et sous-catégories imbriquées ; vérifier le démarrage sans exception.
2. Cocher/décocher dans le viewer puis dans le menu Filtre. Vérifier la concordance des états et du contenu des viewers de tâches et de notes.
3. Basculer le choix toutes/au moins une catégorie, fermer/réouvrir le viewer et vérifier le réglage persisté.
4. Masquer un frère exclusif par une recherche, cocher son frère visible, effacer la recherche et vérifier que le frère masqué est décoché.
5. Créer une catégorie et une sous-catégorie, modifier via double-clic, Entrée et F2, supprimer puis annuler.
6. Activer/masquer les colonnes, trier par sujet, description, dates et ID, changer les largeurs et tester l'ordre manuel et les refus de déplacements invalides.
7. Éditer une tâche puis plusieurs tâches, vérifier les états mixtes des catégories locales et les associations. Vérifier que les filtres globaux ne sont pas modifiés par l'association locale.
8. Ajouter une note et une pièce jointe à une catégorie, vérifier les indicateurs, l'accès aux objets, puis fermer et rouvrir le viewer et contrôler les événements en double et les traces d'erreur.

Les liens source consultés se trouvent sous https://github.com/freedomsha/taskcoach/tree/master/taskcoach/taskcoachlib .
