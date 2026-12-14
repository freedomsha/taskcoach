#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.

taskcoach.py est le point d'entrée principal. Il :

    Configure le logging (déjà fait ✅),

    Prépare l’environnement (OS, sys.path, etc.),

    Tente d’importer taskcoachlib,

    Gère les arguments de la ligne de commande,

    Lance l’application (Application.start()).
"""

# Programme principal

# importer les bibliothèques permettant l'interface pour le système d'exploitation
import os

# importer la bibliothèque pour enregistrer les événements
# voir https://docs.python.org/fr/3.12/library/logging.html pour son implantation
import logging
import logging.handlers

# et les paramètres et les variables propres au système
import sys

# et pour la gestion de la date et de l'heure dans les noms de fichiers de log
from datetime import datetime

# from taskcoachlib.config.arguments import CURRENT_GUI

# Créer un enregistreur de niveau module
log = logging.getLogger(__name__)


class StepFormatter(logging.Formatter):
    """Horodatage wx à la milliseconde avec source pour les diagnostics."""
    areas = {
        "settings": "SETTINGS", "taskfile": "FILE", "iocontrollertk": "FILE",
        "reader": "XML", "writer": "XML", "scheduler": "SCHEDULER",
        "windowdimensionstrackertk": "GEOMETRY", "mainwindowtk": "WINDOW",
        "idlecontrollertk": "IDLE", "idletk": "IDLE", "fs_poller": "FILE",
        "menutk": "MENU", "factorytk": "VIEW", "tkapplication": "APP",
        "autosaver": "FILE", "autobackup": "BACKUP", "__main__": "APP",
    }

    def format(self, record):
        message = super().format(record)
        if getattr(record, "report", False):
            return message
        area = getattr(record, "area", None) or self.areas.get(
            record.name.rsplit(".", 1)[-1], record.name.rsplit(".", 1)[-1].upper())
        stamp = self.formatTime(record, "%H:%M:%S")
        detail = ""
        if record.levelno != logging.INFO:
            detail = (f"[{record.levelname}] [{record.threadName}] "
                      f"{record.name}:{record.lineno} ")
        return f"[{stamp}.{int(record.msecs):03d}] [{area}] {detail}{message}"


def startup_report(level):
    """Rapport initial, sans arguments, données de tâches ni chemin utilisateur."""
    import locale
    import platform
    from importlib import metadata
    system = platform.system()
    if system == "Linux":
        try:
            system = platform.freedesktop_os_release().get("PRETTY_NAME", system)
        except OSError:
            pass
    packages = []
    for package in ("PyPubSub", "fasteners", "tkinterdnd2"):
        try:
            packages.append(f"{package} {metadata.version(package)}")
        except metadata.PackageNotFoundError:
            packages.append(f"{package} (version inconnue)")
    log.info("=== Task Coach | %s | PID %d ===\n"
             "Systeme : %s | %s | %s\nPython  : %s | %s\n"
             "Locale  : %s | session %s\nModules : %s\nNiveau  : %s",
             datetime.now().isoformat(timespec="seconds"), os.getpid(),
             system, platform.release(), platform.machine(),
             sys.version.split()[0], platform.python_implementation(),
             locale.setlocale(locale.LC_CTYPE), os.getenv("XDG_SESSION_TYPE", "-"),
             ", ".join(packages), logging.getLevelName(level), extra={"report": True})


def configure_logging():
    """Configure les sorties du lanceur sans supprimer les handlers externes."""
    root = logging.getLogger()
    for handler in root.handlers[:]:
        if getattr(handler, "_taskcoach_owned", False):
            root.removeHandler(handler)
            handler.close()
    requested = os.getenv("TASKCOACH_LOG_LEVEL", "INFO").strip().upper()
    levels = {name: logging.getLevelName(name)
              for name in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")}
    level = levels.get(requested, logging.INFO)
    root.setLevel(level)
    for name in ("PIL", "taskcoachlib.domain", "taskcoachlib.widgetstk.autowidthtk"):
        logging.getLogger(name).setLevel(max(level, logging.WARNING))
    modules = os.getenv("TASKCOACH_DEBUG", "")
    for name in map(str.strip, modules.split(",")):
        if name.startswith("taskcoachlib."):
            logging.getLogger(name).setLevel(logging.DEBUG)
    formatter = StepFormatter()

    def attach(handler, threshold):
        handler._taskcoach_owned = True
        handler.setLevel(threshold)
        handler.setFormatter(formatter)
        root.addHandler(handler)

    if sys.stderr is not None:
        attach(logging.StreamHandler(), max(level, logging.WARNING))
    if sys.stdout is not None and os.getenv("TASKCOACH_CONSOLE") != "quiet":
        console = logging.StreamHandler(sys.stdout)
        console.addFilter(lambda record: record.levelno < logging.WARNING)
        attach(console, logging.DEBUG if modules.strip() else level)
    directory = os.getenv("TASKCOACH_LOG_DIR") or "."
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = os.path.join(directory, f"taskcoach_{stamp}_{os.getpid()}.log")
    try:
        os.makedirs(directory, exist_ok=True)
        output = logging.handlers.RotatingFileHandler(
            filename, maxBytes=1048576, backupCount=5, encoding="utf-8",
            errors="backslashreplace",
        )
    except OSError:
        log.warning("Journal inaccessible dans %s, sortie console uniquement", directory,
                    exc_info=True)
    else:
        attach(output, logging.DEBUG if modules.strip() else level)
    if requested not in levels:
        log.warning("TASKCOACH_LOG_LEVEL invalide, niveau INFO utilisé")
    if level <= logging.INFO:
        startup_report(level)


def install_tk_logging(root):
    """Conserve le traitement Tk existant et copie la trace dans le journal."""
    previous = root.report_callback_exception

    def report(kind, value, traceback):
        log.error("Exception dans un rappel Tk", exc_info=(kind, value, traceback))
        previous(kind, value, traceback)

    root.report_callback_exception = report


if __name__ == "__main__":
    configure_logging()

# autour d'un bug dans Ubuntu 10.10
# Fixe une variable d'environnement
os.environ["XLIB_SKIP_ARGB_VISUALS"] = "1"

# Cela prévient un message de la console quand wx.lib.masked
# est importé de taskcoachlib.widget sur Ubuntu 12.04 64bits

# try:
#     from mx import DateTime  # Essayer d'importer la Class DateTime,
# except ImportError:
#     pass  # si erreur ne rien faire
if not hasattr(sys, "frozen"):
    # ces vérifications sont seulement nécessaires dans un environnement non-frozen,
    # i.e. nous passons ces vérifications quand il tourne depuis une application py2exe.fied
    # wxpython: wxversion non intégré sur python3 donc à ignorer :
    # remplacé par wx.__version__ donc ne plus importer wxversion.
    # https://docs.python.org/fr/3/howto/pyporting.html
    log.info("Environnement non frozen détecté (mode développement)")
    # try:
    #     import wxversion  # in python 3 try with wx.__version__
    #     # from wx.core import __version__ as wxversion  # ?
    #
    #     wxversion.select(["2.8-unicode", "3.0"], optionsRequired=True)
    #     # __version__.select(["2.8-unicode", "3.0"], optionsRequired=True)
    # except ImportError:
    #     # There is no wxversion for py3
    #     # Il n'y a aucun wxversion pour py3
    #     pass
    # except AttributeError:
    #    print(
    #        'wxversion.select(["2.8-unicode", "3.0"], optionsRequired=True) AttributeError: '
    #        "str object has no attribute select"
    #    )
    #    pass

    try:
        import taskcoachlib  # pylint: disable=W0611

        # d'apres https://diveintopython3.net/porting-code-to-python-3-with-2to3.html
    except ImportError:
        # On Ubuntu 12.04, taskcoachlib is installed in /usr/share/pyshared,
        # but that folder is not on the python path. Don't understand why.
        # We'll add it manually so the application can find it.
        # https://docs.python.org/fr/3.11/library/sys.html
        sys.path.insert(
            0, "/usr/share/pyshared"
        )  # ajoute à la variable d'environnement PYTHONPATH
        log.warning(
            "taskcoachlib introuvable, ajout manuel de /usr/share/pyshared au PYTHONPATH"
        )
        try:
            import taskcoachlib  # pylint: disable=W0611  # noqa: F401
        except ImportError:
            # si erreur écrire une erreur dans le log et sortir
            log.error(
                "Impossible d'importer 'taskcoachlib' m\u00eame apr\u00e8s avoir modifi\u00e9 sys.path"
            )
            sys.stderr.write(
                """ERROR: cannot import the library 'taskcoachlib'.
                Please see https://answers.launchpad.net/taskcoach/+faq/1063
                for more information and possible resolutions.
                ERREUR: Impossible d'importer la librairie 'taskcoachlib'.
                Voir l'adresse pour plus d'information et de possibles résolution.
                """
            )
            sys.exit(
                1
            )  # quitte le programme suite à une erreur autre que syntaxe
else:
    log.debug("Environnement frozen détecté (exécutable)")


def start():
    """Traîte les options (arguments) de ligne de commande et démarre l'application.

    Cette fonction traite les options de ligne de commande, initialise l'application
    et démarre/lance la boucle principale. Il gère également le profilage si l'option --profile
    est spécifiée.
    """
    # # Correctif pour wxPython 4+ (Phoenix)
    # # L'erreur "assert traits failed" survient car la configuration tente d'accéder
    # # aux chemins système (wx.StandardPaths) avant que l'application wx ne soit créée.
    # try:
    #     import wx
    #
    #     if wx.GetApp() is None:
    #         _dummy_app = wx.App(False)
    # except ImportError:
    #     pass

    # pylint: disable=W0404
    # from taskcoachlib import application
    from taskcoachlib import config

    # from taskcoachlib.config import arguments
    # import des bibliothèques configurations-options et de l'application

    # options, args = config.ApplicationOptionParser().parse_args()
    # méthode de vérification des définitions des variables options et args de config avec optparse :
    # options = config.ApplicationArgumentParser().parser.parse_args()
    # avec argparse :
    # La méthode exécute l'analyseur syntaxique et places les données extraites dans un objet argparse.Namespace
    # args = config.ApplicationArgumentParser().parse_args()
    # pour diviser en 2 parties
    # Parfois, un script n'analyse que quelques-uns des arguments de la ligne de commande
    # avant de passer les arguments non-traités à un autre script ou programme.
    # La méthode parse_known_args() est utile dans ces cas. Elle fonctionne similairement à parse_args(),
    # mais elle ne lève pas d'erreur quand des arguments non-reconnus sont présents.
    # Au lieu, elle renvoie une paire de valeurs : l'objet Namespace rempli et la liste des arguments non-traités.
    # options, args = config.ApplicationArgumentParser().parse_known_args()
    # voir aussi:
    # De nombreuses commandes Unix permettent à l'utilisateur
    # d'entremêler les arguments optionnels et les arguments positionnels.
    # Les méthodes parse_intermixed_args() et parse_known_intermixed_args() permettent ce style d'analyse.
    # Ces analyseurs ne prennent pas en charge toutes les fonctionnalités d'argparse et
    # généreront des exceptions si des fonctionnalités non prises en charge sont utilisées.
    # En particulier, les sous-analyseurs et les groupes mutuellement exclusifs
    # qui incluent à la fois des options et des positions ne sont pas pris en charge.
    # nouvelle méthode à essayer
    # options: argparse.Namespace
    # args: list[str]
    # options, args = config.ApplicationArgumentParser().parser.parse_known_intermixed_args()
    parser = config.ApplicationArgumentParser()
    options, args = parser.parse_args()
    # options, args = (
    #     config.ApplicationArgumentParser().parser.parse_known_args()
    # )
    # en utilisant l'astuce de The Namespace object dans https://docs.python.org/3.11/library/argparse.html
    # options = vars(tcoptions)
    # options = vars(options)
    # print(vars(options), args)
    # print(f"taskcoach.py: options:{vars(options)} args:{args}")
    # Définir le GUI global (pour tous les modules) AVANT tout import d'application
    from taskcoachlib.config.arguments import set_gui

    # set_gui(options.gui_name)
    gui_name = options.gui_name

    # Protection si gui_name est encore une liste (ce qui peut arriver si l'option est utilisée plusieurs fois)
    if isinstance(gui_name, list):
        gui_name = gui_name[0]

    if gui_name not in ("tk", "wx"):
        parser.parser.error(
            f"Interface graphique inconnue : {gui_name!r}"
        )

    set_gui(gui_name)

    # log.info(f"taskcoach.start : GUI sélectionné : {options.gui_name}")
    log.info("taskcoach.start : GUI sélectionné : %s", gui_name)

    app = None

    # NOW import l'application appropriée (et seulement celle-là)
    # if options.gui_name == "wx":
    if gui_name == "wx":
        from taskcoachlib import application
        from taskcoachlib.application.application import Application
        # Lancement de l'initialisation de l'application version wxPython:
        log.debug("start : Lancement de la version wxPython.")
        app = application.application.Application(
            options, args
        )  # définition de la variable app comme application avec options et args
        # app = application.Application(tcargs)
    # elif options.gui_name == "tk":
    elif gui_name == "tk":
        from taskcoachlib import application
        from taskcoachlib.application.tkapplication import TkinterApplication
        # Lancement de l'initialisation de l'application version tkinter:
        log.debug("start : Lancement de la version tkinter.")
        app = application.tkapplication.TkinterApplication(options, args)
        install_tk_logging(app.root)
        # print("taskcoach.py: options.profile:", options.profile)  # is False !
    log.debug("Option --profile active : %s", options.profile)
    # Lancement de l'application :
    # Il est impératif d'appeler explicitement app.init() avant de démarrer l'application,
    # car c'est cette méthode qui charge les préférences utilisateur et prépare l'interface.
    # app.init()  # logique, 2nd appel d'init (le 1er est dans tkapplication.TkinterApplication.__init)
    # if options.gui_name == "wx":
    if gui_name == "wx":
        app.init()
    # elif options.gui_name == "tk":
    elif gui_name == "tk":
        # TkinterApplication.__init__ effectue déjà l'initialisation
        # Ne pas appeler init() une seconde fois si le constructeur l'a déjà fait
        # TODO : Peut-être Créer l'instance init de l'application tkinter ?!
        pass

    if options.profile:
        # if options["profile"]:
        import cProfile

        log.info("Mode profilage activ\u00e9, d\u00e9marrage avec cProfile.")
        # Lance app.start() et imprime les résultats de profil
        # (les statistiques qui décrivent combien de fois et pendant combien de temps
        # les diverses parties du programme sont exécutées.)
        # runctx fournit les cartographies globales et locales pour app.start().
        # Le résultat semble être enregistré dans la fichier taskcoach.profile !
        cProfile.runctx(
            "app.start()", globals(), locals(), filename=".profile"
        )
    else:
        log.info("Lancement de l'application avec Application.start()")
        # Point de lancement pour la boucle principale de Tkinter.
        app.start()


if __name__ == "__main__":
    log.info(
        "Lancement du programme Task Coach via taskcoach.py et les arguments d'ArgumentParser."
    )
    _audit_status = 3
    _audit = None
    if sys.platform.startswith("linux"):
        try:
            from taskcoachlib import shutdown_linux
            _before = shutdown_linux.baseline()
            _audit = shutdown_linux
        except Exception:
            log.exception("Initialisation de l’audit Linux impossible")
    try:
        start()
    except Exception:
        log.exception("Arrêt inattendu de Task Coach")
        raise
    finally:
        if _audit is not None:
            _audit_status = _audit.finish(
                _before, diagnostic=globals().get("_diagnostic_linux", False))
    log.info("Fin de Task Coach")
