"""Lecture réseau hors de Tk et présentation des résultats dans la boucle Tk."""
import json
import logging
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from taskcoachlib import meta

log = logging.getLogger(__name__)


def _version(text):
    if not re.fullmatch(r"[vV]?\d+(?:\.\d+){1,3}", text):
        raise ValueError("Version non reconnue")
    return tuple(map(int, text.lstrip("vV").split(".")))


def read(kind):
    """Lit uniquement des données. Aucun accès aux widgets ni aux préférences."""
    data = meta.data
    if kind == "version":
        url = data.version_url
        releases = url == data.url + "version.txt" and data.url.startswith("https://github.com/")
        if releases:
            url = "https://api.github.com/repos/" + data.url.split("github.com/", 1)[1] + "/releases/latest"
    else:
        url = data.message_url
        if url == data.url + "messages.txt" and data.url.startswith("https://github.com/"):
            log.debug("Aucune adresse de messages développeurs configurée")
            return None
    with urlopen(url, timeout=8) as response:
        payload = response.read(262145)
    if len(payload) > 262144:
        raise ValueError("Réponse trop longue")
    text = payload.decode("utf-8-sig")
    if kind == "version":
        value = json.loads(text)["tag_name"] if releases else text.splitlines()[0].strip()
        _version(value)
        return value.lstrip("vV")
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            message, _, link = line.partition("|")
            target = urlsplit(link.strip())
            if message.strip() and target.scheme in ("https", "http") and target.hostname:
                return message.strip(), link.strip()
            break
    return None


def show(root, settings, kind, result, verbose=False):
    """Les boîtes de dialogue utilisent toujours la racine existante."""
    if kind == "messages":
        if result and result[0] != settings.gettext("view", "lastdevelopermessage"):
            from taskcoachlib.guitk.dialog.developer_messagetk import MessageDialog
            MessageDialog(root, result[0], result[1], settings)
        return
    from taskcoachlib.guitk.dialog import versiontk
    if not result:
        if verbose:
            versiontk.NoVersionDialog(root, settings, "", "")
        return
    latest, current = _version(result), _version(meta.data.version)
    try:
        notified = _version(settings.get("version", "notified"))
    except (ValueError, TypeError):
        notified = ()
    if latest > current and (verbose or latest > notified):
        settings.set("version", "notified", result)
        versiontk.NewVersionDialog(root, settings, "", result)
    elif verbose:
        dialog = (versiontk.VersionUpToDateDialog if latest == current
                  else versiontk.PrereleaseVersionDialog)
        dialog(root, settings, "", result)
