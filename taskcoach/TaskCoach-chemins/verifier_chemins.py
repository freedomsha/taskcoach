"""Tester le paquet installé dans un venv Linux jetable, hors dépôt."""
from pathlib import Path
import tempfile
import subprocess
import sys
import os

def test(root):
    prefix = Path(sys.prefix)
    launcher = prefix / 'bin/taskcoach-tk'
    sys.argv[0] = str(launcher)
    for k in ('TASKCOACH_LOG_DIR', 'PYTHONPATH', 'APPDATA', 'XDG_DOCUMENTS_DIR'):
        os.environ.pop(k, None)
    for key, name in [('HOME','profil'), ('XDG_CONFIG_HOME','configuration'),
                      ('XDG_DATA_HOME','mes données'), ('XDG_STATE_HOME','état'),
                      ('XDG_CACHE_HOME','cache')]:
        os.environ[key] = str(root/name)
        (root/name).mkdir()
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    os.chdir('/usr')
    assert not os.access('.', os.W_OK), 'Tester sans privilèges'
    ini = root/'configuration/Task Coach/TaskCoach.ini'
    data = root/'mes données/Task Coach'
    tpl = data/'templates'
    logs = root/'état/taskcoach/logs'
    for arg in ['--version','--help']:
        subprocess.run([launcher,arg],check=True,capture_output=True,timeout=30)
    assert list(logs.glob('taskcoach_*.log'))
    assert 'Exec=taskcoach-tk %f' in (prefix/'share/applications/taskcoach-tk.desktop').read_text()
    assert (prefix/'share/icons/hicolor/128x128/apps/taskcoach-tk.png').read_bytes().startswith(b'\x89PNG')
    print('OK lanceur, journaux, raccourci et PNG')
    from taskcoachlib.application import tkapplication as app
    from taskcoachlib import userpaths, persistence, i18n
    from taskcoachlib.guitk import icons
    assert Path(icons.__file__).is_relative_to(prefix)
    assert 'taskcoach128x128' in icons.catalog
    assert isinstance(persistence.getDefaultTemplates(), list)
    redirect = app.RedirectedOutput()
    redirect.write('essai')
    redirect.close()
    assert 'essai' in (logs/'taskcoachlog.txt').read_text()
    os.environ['TASKCOACH_LOG_DIR'] = str(root/'autre')
    assert userpaths.log_dir() == root/'autre'
    del os.environ['TASKCOACH_LOG_DIR']
    print('OK ressources Tk, modèles, sortie redirigée')
    legacy = root/'profil/.TaskCoach/TaskCoach.ini'
    legacy.parent.mkdir()
    legacy.write_text('[view]\nlanguage = fr\n[file]\nsaveinifileinprogramdir = True\n')
    tpl.mkdir(parents=True)
    sentinel = tpl/'Personnel.tsktmpl'
    sentinel.write_bytes(b'prive')
    s = app.Settings(True, None, 'tk')
    assert Path(s.filename()) == ini and ini.read_bytes() == legacy.read_bytes()
    assert Path(s.pathToTemplatesDir()) == tpl
    assert Path(s.pathToBackupsDir()) == data/'backups'
    s.set('view','language','de')
    s.save()
    assert 'language = de' in ini.read_text()
    assert app.Settings(True,None,'tk').get('view','language') == 'de'
    assert 'language = fr' in legacy.read_text()
    print('OK migration, sauvegarde et relecture XDG malgré le mode portable')
    before = ini.read_bytes()
    override = root/'profil alternatif/test.ini'
    custom = app.Settings(True,str(override),'tk')
    custom.acquire_ini_lock()
    try:
        assert Path(str(override)+'.lock').exists()
        custom.save()
    finally:
        custom.release_ini_lock()
    assert override.exists() and ini.read_bytes() == before
    assert sentinel.read_bytes() == b'prive' and not (data/'templates-old').exists()
    assert Path(custom.pathToBackupsDir()) == data/'backups'
    print('OK --ini, verrou et modèles préservés')
    os.environ.update(XDG_CONFIG_HOME='relatif', XDG_DATA_HOME='relatif', XDG_STATE_HOME='relatif')
    alt = app.Settings(False,None,'tk')
    assert Path(alt.filename()) == root/'profil/.config/Task Coach/TaskCoach.ini'
    assert Path(alt.pathToDataDir()) == root/'profil/.local/share/Task Coach'
    assert userpaths.log_dir() == root/'profil/.local/state/taskcoach/logs'
    print('OK repli des chemins XDG relatifs')
    old = legacy.parent/'taskcoach-templates'
    old.mkdir()
    (old/'ancien.tsktmpl').write_bytes(b'exemple')
    migrated = app.Settings(True,None,'tk')
    copied = Path(migrated.pathToTemplatesDir())/'ancien.tsktmpl'
    assert copied.read_bytes() == (old/'ancien.tsktmpl').read_bytes()
    copied.write_bytes(b'modifie')
    app.Settings(True,None,'tk')
    assert copied.read_bytes() == b'modifie'
    print('OK migration des modèles sans écrasement')
    tr = i18n.Translator
    tr.configure('fr_FR.UTF-8')
    assert i18n._('&File') == '&Fichier'
    po = root/'perso.po'
    po.write_text('msgid "&File"\nmsgstr "Fichier personnel"\n')
    tr.configure(str(po))
    assert i18n._('&File') == 'Fichier personnel'
    tr.configure('en')
    assert i18n._('&File') == '&File'
    print('OK français, catalogue externe, retour anglais')

if __name__ == '__main__':
    if not __debug__ or sys.prefix == sys.base_prefix:
        raise SystemExit('Utiliser le Python du venv sans -O')
    with tempfile.TemporaryDirectory() as work:
        test(Path(work))
