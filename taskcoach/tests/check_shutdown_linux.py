"""Lancer Task Coach sous Linux et inspecter les ressources avant atexit."""
from pathlib import Path
import logging
import os
import runpy
import sys
import threading
import time


def report(*parts, flush=False):
    """Copie les constats vers le terminal et les fichiers du lanceur."""
    message = " ".join(map(str, parts))
    print("[AUDIT]", message, flush=flush)
    record = logging.LogRecord("audit", logging.INFO, __file__, 0, message, (), None)
    record.area = "AUDIT"
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.FileHandler) and getattr(handler, "_taskcoach_owned", False):
            handler.handle(record)


def descriptors():
    result = {}
    for entry in Path("/proc/self/fd").iterdir():
        try:
            result[entry.name] = os.readlink(entry)
        except FileNotFoundError:
            continue
    return result


def audit(before):
    threads = [t for t in threading.enumerate() if t is not threading.current_thread()]
    extra = {fd: target for fd, target in descriptors().items() if before.get(fd) != target}
    report("Threads Python hors thread principal =", len(threads))
    for thread in threads:
        report(thread.name, "daemon =", thread.daemon)
    native = len(list(Path("/proc/self/task").iterdir()))
    report("Threads Linux =", native)
    report("Descripteurs nouveaux ou réaffectés =", len(extra))
    for fd, name in sorted(extra.items()):
        report("fd", fd, name)
    suspicious = [f for f in extra.values() if f.removesuffix(" (deleted)").lower().endswith(
        (".tsk", ".lock", ".ini", ".delta", ".bak")) or "anon_inode:inotify" in f]
    report("Descripteurs ciblés encore ouverts =", len(suspicious))
    if suspicious or threads or native > 1:
        report("À examiner avant la fin de Python")
    return bool(suspicious or threads or native > 1)


def main():
    launcher = Path(__file__).resolve().parents[1] / "taskcoach.py"
    if not Path("/proc/self/fd").is_dir():
        raise SystemExit("Ce diagnostic nécessite /proc sous Linux")
    sys.path.insert(0, str(launcher.parent))
    sys.argv[0] = str(launcher)
    before = descriptors()
    try:
        runpy.run_path(str(launcher), run_name="__main__")
    finally:
        report("Retour du lanceur, avant atexit", flush=True)
        pending = audit(before)
        if pending:
            time.sleep(2)
            report("Deux secondes plus tard")
            pending = audit(before)
        report("Bilan avant atexit =", "à examiner" if pending else "aucune alerte ciblée")
        sys.stdout.flush()
    return 2 if pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
