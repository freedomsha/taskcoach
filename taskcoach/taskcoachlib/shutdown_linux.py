"""Instantané Linux après la boucle graphique, avant atexit et logging.shutdown."""
import logging
import os
from pathlib import Path
import sys
import threading
import time

PROC = Path("/proc/self")
SUFFIXES = (".tsk", ".lock", ".ini", ".delta", ".bak", ".tsktmpl")


def report(*parts):
    """Toujours écrire l'audit dans les journaux du lanceur, même en mode quiet."""
    message = " ".join(map(str, parts))
    record = logging.LogRecord("audit", logging.INFO, __file__, 0, message, (), None)
    record.area = "AUDIT"
    written = False
    for handler in tuple(logging.getLogger().handlers):
        if isinstance(handler, logging.FileHandler) and getattr(handler, "_taskcoach_owned", False):
            handler.handle(record)
            handler.flush()
            written = True
    if not written or os.getenv("TASKCOACH_CONSOLE") != "quiet":
        stream = sys.stdout if sys.stdout is not None else sys.stderr
        if stream is not None:
            try:
                print("[AUDIT]", message, file=stream, flush=True)
            except (OSError, UnicodeError, ValueError):
                pass


def descriptors():
    result = {}
    for entry in (PROC / "fd").iterdir():
        try:
            result[entry.name] = os.readlink(entry)
        except FileNotFoundError:
            continue  # Le descripteur temporaire de lecture de /proc a disparu.
    return result


def baseline():
    try:
        return descriptors()
    except OSError:
        return None


def inspect_resources(before):
    threads = [t for t in threading.enumerate() if t is not threading.main_thread()]
    report("Threads Python hors thread principal =", len(threads))
    for t in threads:
        report("thread", repr(t.name), "tid =", t.native_id, "daemon =", t.daemon)
    tids = sorted(int(p.name) for p in (PROC / "task").iterdir())
    report("Threads Linux =", len(tids), "| TID =", tids)
    current = descriptors()
    extra = {fd: path for fd, path in current.items() if before.get(fd) != path}
    report("Descripteurs initiaux =", len(before), "| ouverts =", len(current))
    report("Descripteurs nouveaux ou réaffectés =", len(extra))
    targeted = 0
    for fd, path in sorted(extra.items(), key=lambda item: int(item[0])):
        name = path.removesuffix(" (deleted)").lower()
        match = name.endswith(SUFFIXES) or name == "anon_inode:inotify"
        targeted += int(match)
        report("fd", fd, repr(path), "[ciblé]" if match else "")
    report("Descripteurs ciblés encore ouverts =", targeted)
    return bool(threads or targeted or len(tids) > 1)


def finish(before, *, diagnostic=False):
    """Ne pas masquer une exception de l'application par une erreur d'audit."""
    try:
        report("Fermeture Linux avant atexit | PID =", os.getpid())
        if before is None:
            report("Bilan avant atexit = incomplet | état initial de /proc indisponible")
            return 3
        pending = inspect_resources(before)
        if diagnostic and pending:
            time.sleep(2)
            report("Second relevé après deux secondes")
            pending = inspect_resources(before)
        report("Bilan avant atexit =", "à examiner" if pending else "aucune alerte ciblée")
        return 2 if pending else 0
    except Exception as error:
        try:
            report("Bilan avant atexit = incomplet |", repr(error))
        except Exception:
            logging.getLogger(__name__).exception("Audit Linux indisponible")
        return 3
