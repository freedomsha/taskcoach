"""Intégration XSMP avec la boucle Tk Unix, sans thread ICE supplémentaire."""
import ctypes as ct
import logging
import os
import sys
import tkinter as tk

from . import xsm

log = logging.getLogger(__name__)


class TkSession:
    """Traite les messages de session sur le thread propriétaire de Tk."""

    def __init__(self, root, app):
        self.root, self.app = root, app
        self.fd = self.conn = None
        self._callbacks = xsm.SmcCallbacks(
            xsm.SmcSaveYourselfCallback(xsm.SmcSaveYourselfProc(self._save), None),
            xsm.SmcDieCallback(xsm.SmcDieProc(self._die), None),
            xsm.SmcSaveCompleteCallback(xsm.SmcSaveCompleteProc(self._ignore), None),
            xsm.SmcShutdownCancelledCallback(xsm.SmcShutdownCancelledProc(self._ignore), None))
        get_ice = ct.CFUNCTYPE(xsm.IceConn, xsm.SmcConn)(("SmcGetIceConnection", xsm._libSM))
        client_id = ct.c_char_p()
        mask = (xsm.SmcSaveYourselfProcMask | xsm.SmcDieProcMask |
                xsm.SmcSaveCompleteProcMask | xsm.SmcShutdownCancelledProcMask)
        self.conn = xsm.SmcOpenConnection(os.fsencode(os.environ["SESSION_MANAGER"]),
                                         None, 1, 0, mask, ct.byref(self._callbacks),
                                         None, ct.byref(client_id), 0, None)
        if not self.conn:
            raise OSError("Connexion XSMP refusée")
        try:
            self.ice = get_ice(self.conn)
            fd = xsm.IceConnectionNumber(self.ice)
            root.tk.createfilehandler(fd, tk.READABLE, self._process)
            self.fd = fd
            command = [os.fsencode(arg) for arg in (sys.executable, *sys.argv)]
            self._property(xsm.SmProgram, xsm.SmARRAY8, [command[0]])
            self._property(xsm.SmCurrentDirectory, xsm.SmARRAY8, [os.getcwdb()])
            for key in (xsm.SmCloneCommand, xsm.SmRestartCommand):
                self._property(key, xsm.SmLISTofARRAY8, command)
            self._property(xsm.SmRestartStyleHint, xsm.SmCARD8, [bytes([xsm.SmRestartNever])])
        except BaseException:
            self.stop()
            raise

    def _property(self, key, kind, data):
        values = (xsm.SmPropValue * len(data))()
        for index, value in enumerate(data):
            values[index] = xsm.SmPropValue(len(value), ct.cast(ct.c_char_p(value), ct.c_void_p))
        prop = xsm.SmProp(key.encode(), kind.encode(), len(data), values)
        xsm.SmcSetProperties(self.conn, 1, ct.pointer(ct.pointer(prop)))

    def _process(self, fd, mask):
        if xsm.IceProcessMessages(self.ice, None, None) != 0:
            self.stop()

    def _save(self, conn, data, save_type, shutdown, style, fast):
        # Ne jamais détruire la racine depuis un rappel C. Die confirme la sortie.
        self.app._events.put((self._checkpoint, ()))

    def _checkpoint(self):
        if not self.conn:
            return
        ok = False
        try:
            self.app.mainwindow.saveSettings()
            self.app.settings.save()
            ok = not self.app.taskFile.needSave()
        except Exception:
            log.exception("Échec du point de reprise XSMP")
        xsm.SmcSaveYourselfDone(self.conn, int(ok))

    def _die(self, *args):
        self.app._events.put((self.app.on_end_session, ()))

    def _ignore(self, *args):
        pass

    def stop(self):
        if self.fd is not None:
            self.root.tk.deletefilehandler(self.fd)
            self.fd = None
        if self.conn:
            xsm.SmcCloseConnection(self.conn, 0, None)
            self.conn = None
