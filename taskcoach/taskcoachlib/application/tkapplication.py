"""Cycle de vie de Task Coach sous Tk. Une seule racine et une seule boucle."""
import calendar
from contextlib import ExitStack
import locale
import logging
import os
from pathlib import Path
import queue
import signal
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox

try:
    from tkinterdnd2 import TkinterDnD
    RootWindow = TkinterDnD.Tk
except ImportError:
    RootWindow = tk.Tk

from taskcoachlib import i18n, meta, operating_system, patterns, persistence
from taskcoachlib.application.interface import ApplicationInterface
from taskcoachlib.config.settings import Settings
from taskcoachlib.domain import date
from taskcoachlib.domain.date import snooze

from taskcoachlib.i18n import _

log = logging.getLogger(__name__)


class RedirectedOutput:
    """Journal ouvert à la première écriture, pour les exécutables sans console."""

    def __init__(self):
        self._file = None
        from taskcoachlib.userpaths import log_dir
        self._path = log_dir() / "taskcoachlog.txt"

    def write(self, text):
        if not text or "RuntimeWarning: PyOS_InputHook" in text:
            return len(text)
        try:
            if self._file is None:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._file = self._path.open("a", encoding="utf-8")
                self._file.write(f"============= {time.ctime()}\n")
            return self._file.write(text)
        except OSError:
            return 0

    def flush(self):
        if self._file is not None:
            self._file.flush()

    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = None

    def summary(self):
        if self._file is not None:
            self.close()
            messagebox.showerror(_("Error"), _("See the log file %s") % self._path)


def _cleanup(function, *args):
    """Une erreur de nettoyage ne doit pas bloquer les autres libérations."""
    try:
        function(*args)
    except Exception:
        log.exception("Échec du nettoyage de %r", function)


class TkinterApplication(ApplicationInterface, metaclass=patterns.Singleton):
    """Coordonne le démarrage et délègue la validation des éditeurs à MainWindow."""

    def __init__(self, options=None, args=None, **kwargs):
        self._started_at = time.perf_counter()
        self._options, self._args = options, args
        self._resources = ExitStack()
        self._events = queue.SimpleQueue()
        self._pending = set()
        self._checks = set()
        self._closing = self._closed = self._running = False
        self.initialized = False
        self._load_settings = None
        self._signal_received = False
        self.root = self.settings = self.mainwindow = None
        self.iocontroller = self.taskFile = self.idle_controller = None
        self.reminder_controller = None
        self.sessionMonitor = self.taskBarIcon = self._splash = None
        try:
            self.root = RootWindow()
            self.root.title(meta.name)
            log.info("Task Coach %s | Tcl %s | Tk %s | %s",
                     getattr(meta, "version", "?"), self.root.tk.call("info", "patchlevel"),
                     self.root.tk.call("package", "provide", "Tk"),
                     self.root.tk.call("tk", "windowingsystem"), extra={"area": "DISPLAY"})
            self.root.bind("<Destroy>", self._destroyed, add="+")
            self.init(**kwargs)
        except BaseException:
            self._shutdown()
            if self.root is not None:
                _cleanup(self.root.destroy)
            raise

    def _release(self, function, *args):
        self._resources.callback(_cleanup, function, *args)

    @staticmethod
    def determine_language(options, settings, locale=locale):
        """Privilégie la ligne de commande puis les préférences et la locale."""
        for code in (getattr(options, "pofile", None), getattr(options, "language", None)):
            if code:
                return code
        for key in ("language_set_by_user", "language"):
            code = settings.get("view", key)
            if code:
                return code
        try:
            code = locale.getlocale()[0]
        except (ValueError, TypeError, locale.Error):
            code = None
        return code if code and code not in ("C", "POSIX") else "en_US"

    def init(self, loadSettings=True, loadTaskFile=True):
        """Installe les services avant le chargement du premier fichier."""
        if self.initialized or self._closed:
            return
        settings = self.settings = Settings(loadSettings, getattr(self._options, "inifile", None), "tk")
        self._load_settings = loadSettings
        if loadSettings:
            settings.acquire_ini_lock()
            self._release(settings.release_ini_lock)
        language = self.determine_language(self._options, settings)
        if i18n.Translator.hasInstance():
            i18n.Translator().configure(language)
        else:
            i18n.Translator(language)
        # Keep references held by reminder and preference dialogs valid.
        # from taskcoachlib.domain.date import snooze
        # from taskcoachlib.domain.date.snooze import translated_choices
        date.snoozeChoices[:] = snooze.translated_choices()
        log.info("Langue : %s", os.path.basename(language), extra={"area": "i18n"})
        self._release(calendar.setfirstweekday, calendar.firstweekday())
        calendar.setfirstweekday(calendar.SUNDAY if settings.get("view", "weekstart") == "sunday"
                                 else calendar.MONDAY)
        scheduler = date.Scheduler()
        self._release(scheduler.shutdown)
        scheduler.use_tk(self.root)
        from taskcoachlib.domain import task, attachment
        task.Task.settings = attachment.Attachment.settings = settings
        if loadSettings:
            self._copy_default_templates()
        from taskcoachlib import guitk
        from taskcoachlib.guitk import mainwindowtk
        guitk.init()
        if settings.getboolean("window", "splash"):
            self._splash = guitk.SplashScreen(self.root)
            self._release(self._close_splash)

        self.taskFile = persistence.LockedTaskFile(poll=not settings.getboolean("file", "nopoll"))
        self._release(self.taskFile.stop)
        self.taskFile.setNotificationQueue(self._events)
        self._autosaver = persistence.AutoSaver(settings, self.root)
        self._release(self._autosaver.stop)
        self._backup = persistence.AutoBackup(settings)
        self._release(self._backup.stop)
        self._exchange = persistence.AutoImporterExporter(settings)
        self._release(self._exchange.stop)
        self.iocontroller = guitk.iocontrollertk.IOController(
            self.root, self.taskFile, self.displayMessage, settings, self._splash,
            autosaver=self._autosaver)
        self._release(self.iocontroller.cancel_pending_open)
        self.mainwindow = mainwindowtk.MainWindow(
            self.root, self.iocontroller, self.taskFile, settings,
            quit_application=self._finish_quit)
        # self._release(self.mainwindow.reminderController.shutdown)
        self.reminder_controller = getattr(
            self.mainwindow,
            "reminderController",
            None
        )
        if self.reminder_controller is not None:
            self._release(self.reminder_controller.shutdown)
        self.root._taskcoach_application = self
        # self.idle_controller = guitk.idlecontrollertk.IdleController(
        #     mainWindow=self.root, settings=settings, effortList=self.taskFile.efforts())
        self.idle_controller = getattr(self.mainwindow, "_idleController", None)
        # self._release(self.mainwindow._idleController.stop)
        if self.idle_controller is not None:
            self._release(self.idle_controller.stop)
        # self._release(self._stop_idle)
        log.info("Contrôleur d’inactivité installé", extra={"area": "IDLE"})
        self._close_splash()
        if not settings.getboolean("file", "inifileloaded"):
            messagebox.showerror(meta.name, _("Could not load settings.\n%s") %
                                 settings.get("file", "inifileloaderror"), parent=self.root)
            settings.setboolean("file", "inifileloaded", True)
        if loadTaskFile:
            self.iocontroller.openAfterStart(self._args)
        self._init_session()
        self.initialized = True
        log.info("Interface initialisée en %.1f ms | ouverture demandée=%s",
                 1000 * (time.perf_counter() - self._started_at), loadTaskFile)

    def _copy_default_templates(self):
        """Installe les modèles fournis uniquement dans un répertoire vide."""
        try:
            directory = Path(self.settings.pathToTemplatesDir())
            directory.mkdir(parents=True, exist_ok=True)
            if any(directory.glob("*.tsktmpl")):
                return
            for name, content in persistence.getDefaultTemplates():
                path = directory / (name + ".tsktmpl")
                if isinstance(content, str):
                    content = content.encode("utf-8")
                try:
                    with path.open("xb") as stream:
                        stream.write(content)
                except FileExistsError:
                    continue
        except (OSError, UnicodeError):
            log.exception("Impossible d’installer les modèles")

    def _close_splash(self):
        if self._splash is not None:
            splash, self._splash = self._splash, None
            splash.close_splash()

    def _init_session(self):
        if not (operating_system.isGTK() and os.environ.get("SESSION_MANAGER")
                and self.settings.getboolean("feature", "usesm2")):
            return
        try:
            from taskcoachlib.powermgt.xsmtk import TkSession
            self.sessionMonitor = TkSession(self.root, self)
            self._release(self.sessionMonitor.stop)
        except Exception:
            log.exception("Connexion au gestionnaire de session X11 impossible")

    def _later(self, delay, callback):
        def run():
            self._pending.discard(handle)
            if not self._closed:
                callback()
        handle = self.root.after(delay, run)
        self._pending.add(handle)

    def start(self):
        """Exécute Tk une seule fois et restaure les gestionnaires de signaux."""
        if self._running or self._closed:
            return
        self._running = True
        try:
            if threading.current_thread() is threading.main_thread():
                for sig in (signal.SIGINT, signal.SIGTERM):
                    previous = signal.signal(sig, self._signal)
                    self._release(signal.signal, sig, previous)
            self._later(100, self._poll)
            if self._load_settings:
                self._later(150, self._startup_dialogs)
            while not self._closed:
                self.root.mainloop()
                # Un appel externe à quit() quitte la boucle sans détruire Tk.
                if not self._closed:
                    self.quitApplication()
        finally:
            self._running = False
            if not self._closed:
                self._shutdown()
                _cleanup(self.root.destroy)

    def _signal(self, signum, frame):
        self._signal_received = True

    def _poll(self):
        """Traite les signaux et résultats réseau uniquement sur le thread Tk."""
        try:
            if self._closing:
                return
            if self._signal_received:
                self._signal_received = False
                self.on_end_session()
                return
            try:
                callback, args = self._events.get_nowait()
            except queue.Empty:
                return
            callback(*args)
        finally:
            if not self._closed:
                self._later(100, self._poll)

    def _has_active_grab(self):
        """
        Vérifie si une fenêtre possède actuellement la capture des événements.

        Returns:
            bool: True si une capture existe, False dans le cas contraire.
        """
        try:  # Interroge Tkinter pour connaître le widget ayant la capture.
            return self.root.grab_current() is not None  # Vérifie si un widget est retourné.
        except (KeyError, tk.TclError):  # Gère un widget interne absent ou détruit.
            return False  # Considère qu'aucune capture valide n'est active.

    def _startup_dialogs(self):
        if self.settings.getboolean("version", "notify"):
            self.check_version()
        if self.settings.getboolean("view", "developermessages"):
            self._check("messages")
        if (self.settings.getboolean("window", "tips")
                # and not self.root.grab_current()
                and not self._has_active_grab()
                and self.root.state() not in ("iconic", "withdrawn")):
            from taskcoachlib import help
            help.showTips(self.root, self.settings)

    def check_version(self, verbose=False):
        self._check("version", verbose)

    def _check(self, kind, verbose=False):
        from taskcoachlib.application import tknotifications
        if kind in self._checks:
            if verbose:
                self._verbose = True
            return
        if kind == "version":
            self._verbose = verbose
        self._checks.add(kind)
        events = self._events
        def fetch():
            try:
                result = tknotifications.read(kind)
            except Exception:
                log.debug("Vérification indisponible (%s)", kind, exc_info=True)
                result = None
            events.put((self._show_result, (kind, result)))
        threading.Thread(target=fetch, daemon=True, name="TaskCoach-" + kind).start()

    def _show_result(self, kind, result):
        from taskcoachlib.application import tknotifications
        # if self.root.grab_current() or self.root.state() in ("iconic", "withdrawn"):
        if self._has_active_grab() or self.root.state() in ("iconic", "withdrawn"):
            self._events.put((self._show_result, (kind, result)))
            return
        self._checks.discard(kind)
        tknotifications.show(self.root, self.settings, kind, result,
                             kind == "version" and self._verbose)

    def displayMessage(self, message):
        if self.mainwindow is not None and not self._closed:
            self.mainwindow.displayMessage(message)
        else:
            log.info("%s", message)

    def on_reopen_app(self):
        if self.mainwindow is not None and not self._closed:
            self.mainwindow.restore()

    def on_end_session(self, *args, **kwargs):
        return self.quitApplication()

    def quitApplication(self, force=False):
        """Les appels externes suivent le même parcours que le menu Quitter."""
        if self._closed:
            return True
        if not self.initialized or self._closing:
            return False
        return self.mainwindow.onClose(explicit_quit=True, force=force)

    def _finish_quit(self, force=False):
        """MainWindow reste propriétaire de la destruction de la racine."""
        # Possède déjà une pile de nettoyage qui arrête notamment :
        # le fichier de tâches ;
        # le contrôleur de rappels ;
        # le contrôleur d’inactivité ;
        # l’autosave ;
        # l’import/export automatique ;
        # Bonjour, s’il est enregistré ;
        # le gestionnaire de session.
        #
        # Il ne faut donc pas arrêter ces services deux fois depuis MainWindow.onClose().
        if self._closed:
            return True
        if self._closing or not self.initialized:
            return False
        self._closing = True
        try:
            with self._autosaver.paused():
                log.info("Demande de fermeture | force=%s", force)
                if not self.iocontroller.close(force=force):
                    log.info("Fermeture interrompue, application maintenue")
                    return False
                # Une erreur de disposition ne doit pas empêcher l’écriture
                # du dernier fichier ni des préférences déjà en mémoire.
                failed = False
                try:
                    filename = self.taskFile.lastFilename()
                    if filename:
                        self.settings.set("file", "lastfile", filename)
                except Exception:
                    failed = True
                    log.exception("Dernier fichier indisponible")
                for save in (self.mainwindow.saveSettings, self.settings.save):
                    try:
                        save()
                    except Exception:
                        failed = True
                        log.exception("Erreur de sauvegarde des préférences")
                if failed:
                    _cleanup(messagebox.showerror, meta.name, _("Could not save settings."))
                self._shutdown()
            if isinstance(sys.stdout, RedirectedOutput):
                _cleanup(sys.stdout.summary)
            return True
        finally:
            self._closing = False

    def _stop_idle(self):
        controller, self.idle_controller = self.idle_controller, None
        if controller is not None:
            controller.stop()

    def OnQuit(self):
        """Point de compatibilité pour l’arrêt du suivi d’inactivité."""
        self._stop_idle()

    def _destroyed(self, event):
        if event.widget is self.root:
            self._shutdown()

    def _shutdown(self):
        if self._closed:
            return
        self.initialized = False
        self._closed = True
        for handle in self._pending:
            _cleanup(self.root.after_cancel, handle)
        self._pending.clear()
        self._resources.close()
        remaining = [t.name for t in threading.enumerate()
                     if (t.name or "").startswith("TaskCoach-") and t.is_alive()]
        if remaining:
            log.warning("Threads Task Coach encore actifs : %s", remaining)
        log.info("Fin du nettoyage | durée de session %.2f s",
                 time.perf_counter() - self._started_at)
        if getattr(self.root, "_taskcoach_application", None) is self:
            del self.root._taskcoach_application
