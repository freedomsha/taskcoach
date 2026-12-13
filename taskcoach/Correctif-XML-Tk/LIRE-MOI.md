# Task Coach • Autosauvegarde des polices Tk

Référence 77271084654aef832357f1c9378db9b6103cdb49. Fermer Task Coach. Extraire le kit et lancer depuis son dossier sur le bureau Manjaro.

    DEPOT="$HOME/Téléchargements/src/task-coach-git"
    bash verifier.sh "$DEPOT" 77271084654aef832357f1c9378db9b6103cdb49

Le script utilise venv/bin/python3.14 dans le dépôt. Pour changer d’interpréteur, définir PYTHON_TC avec son chemin absolu. Le script teste une extraction privée du commit, sans les changements locaux. Il applique le correctif dans cette extraction uniquement. Par défaut, il demande un écran et un vrai Tk. Les trois séries attendues comportent 7, 20 puis 2 tests. Les journaux du dossier affiché sont test_xml_tk_fonts.log, test_xml_integrity.log et essais_linux.log.

Après succès, lancer la commande interface.sh indiquée à la fin. Un nouveau profil est utilisé. Le script ne reprend pas les modifications de l'ancien profil. Ouvrir une copie de Welcome.tsk si disponible. Si nécessaire, copier le Welcome.tsk du dossier précédent et son delta éventuel sous un autre nom dans le dossier essais. Sinon, utiliser essais/Exemple.tsk. Ne pas ouvrir de fichier personnel. Vérifier Ctrl+A dans une vue, activer la sauvegarde automatique, choisir une police personnalisée sur une tâche et modifier le sujet en POLICE-314. Vérifier sa présence sur disque avant de quitter. Fermer, relancer le même interface.sh, rouvrir le fichier et contrôler le sujet et la police. Consulter interface.log en cas d'erreur.

Pour intégrer après validation, depuis le dossier extrait et sur une branche de travail compatible avec la référence, avec les modifications locales déjà sauvegardées :

    PATCH="$PWD/xml-tk.patch"
    git -C "$DEPOT" apply --check "$PATCH" && git -C "$DEPOT" apply "$PATCH"
    git -C "$DEPOT" status --short

Inclure les nouveaux fichiers taskcoach/taskcoachlib/persistence/xml/fontcodec.py et taskcoach/tests/test_xml_tk_fonts.py dans le prochain commit. Le kit v2 ne prend pas en compte les modifications non commitées.

La police chargée conserve sa chaîne XML si ses options restent inchangées. Les polices créées ou modifiées sous Tk utilisent une description font et un attribut complémentaire tkFont. Les versions qui ignorent cet attribut peuvent perdre certains styles. La conversion des formats natifs autres que wxGTK est approximative. Compatibilité graphique wx non testée.

Sous Debian, les 29 tests passent avec Python 3.13.5 et 3.14.10 en mode TC_REAL_TK=0. La boucle Tcl et les objets tkinter.font.Font sont utilisés avec une commande Tcl font simulée. La surveillance de fichiers est simulée dans les tests de persistance. Le test wx utilise un double. Le fichier Welcome.tsk de Manjaro n'était pas fourni. Les essais locaux avec écran restent nécessaires.
