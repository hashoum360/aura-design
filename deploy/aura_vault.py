"""Aura Linux Mint backup installer and systemd user jobs. Run as hesham."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import closing

os.umask(0o077)
home = Path.home()
root = home / 'AuraBackups/vault-v1'
cfg = home / '.config/aura-backup'
units = home / '.config/systemd/user'
key = cfg / 'restic-password'
disk = Path('/media/hesham/New Volume1')
repos = {'hdd': str(disk / 'AuraBackups/Restic'), 'cloud': 'rclone:gdrive:AuraBackups/Restic'}
apps = [home / 'Documents/Auraerp', home / 'Documents/aura-design']
dbs = {'erp.db': apps[0]/'aura.db', 'design.db': apps[1]/'aura_design.db'}
h2 = home / 'Metabase/metabase.db.mv.db'
marker = root / 'restart-metabase'
tag = 'aura-vault-v1'
jobs = {'hourly':'*-*-* *:15:00', 'metabase':'01:30', 'hdd':'02:00', 'cloud':'04:00',
        'test-hdd':'Sun 05:30', 'test-cloud':'Sun 06:30', 'review':'*-*-01 08:00:00'}


def run(*args):
    subprocess.run(args, check=True)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def rest(which, *args):
    require(key.is_file() and key.stat().st_size > 1 and not key.stat().st_mode & 0o077,
            'Check restic-password and permissions (600)')
    if which == 'hdd':
        dev = output('findmnt', '-n', '-o', 'SOURCE', '-M', disk)
        require(output('lsblk', '-no', 'UUID', dev) == '04107D16107D0FC2', 'Wrong disk')
    command = ['restic', '--password-file', key, '-r', repos[which]]
    if which != 'cloud':
        return run(*command, *args)
    command.extend(['-o', 'rclone.timeout=5m', *args])
    for delay in (15, 60, None):
        result = subprocess.run(command, stderr=subprocess.PIPE, text=True, errors='replace')
        if result.stderr:
            print(result.stderr, file=sys.stderr, end='', flush=True)
        if result.returncode == 0:
            return
        # Retry only the initial handshake, never a partially completed backup.
        if delay is None or not any(
            'unable to open repository' in line and 'error talking HTTP to rclone' in line
            and 'context deadline exceeded' in line for line in result.stderr.splitlines()
        ):
            result.check_returncode()
        print(f'Cloud connection timed out. Retrying in {delay}s', flush=True)
        time.sleep(delay)


def check(path):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        require(db.execute('pragma integrity_check').fetchall() == [('ok',)], path)
        require(db.execute("select count(*) from sqlite_master where type='table'").fetchone()[0], path)


def snapshot(folder):
    for name, path in dbs.items():
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as src, closing(sqlite3.connect(folder/name)) as dst:
            src.backup(dst)
        check(folder/name)


def hourly():
    base = root/'hourly'
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        pair = Path(tmp)/'pair'
        pair.mkdir()
        snapshot(pair)
        pair.rename(base/dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    for old in sorted(base.glob('????????T????????????Z'))[:-24]:
        if not old.is_symlink() and {x.name for x in old.iterdir()} == set(dbs):
            shutil.rmtree(old)


def restart():
    if marker.exists():
        run('systemctl', '--user', 'start', 'metabase.service')
        marker.unlink(missing_ok=True)


def wait_ready():
    for _ in range(60):
        try:
            with urllib.request.urlopen('http://127.0.0.1:3000/api/health', timeout=3) as r:
                if json.load(r).get('status') == 'ok':
                    return
        except (OSError, ValueError):
            pass
        time.sleep(5)
    raise RuntimeError('Metabase did not become ready. Check journalctl --user -u metabase')


def confirm_stopped(pid):
    for _ in range(30):
        raw = output('systemctl', '--user', 'show', 'metabase.service',
                     '--property=ActiveState,Result,MainPID,ExecMainCode,ExecMainStatus,ExecMainPID')
        state = dict(line.split('=', 1) for line in raw.splitlines())
        if state['ActiveState'] not in ('deactivating', 'stopping'):
            break
        time.sleep(1)
    print('Metabase stop:', state, flush=True)
    normal = state['ActiveState'] == 'inactive' and state['Result'] == 'success'
    # HotSpot can exit with 128 + SIGTERM after an explicit systemctl stop.
    java_term = (state['ActiveState'] == 'failed' and state['Result'] == 'exit-code'
                 and state['ExecMainCode'] == '1' and state['ExecMainStatus'] == '143'
                 and state['ExecMainPID'] == str(pid))
    require((normal or java_term) and state['MainPID'] == '0'
            and not Path(f'/proc/{pid}').exists(), 'Unsafe stop, H2 backup cancelled')
    probe = subprocess.run(['fuser', h2], capture_output=True)
    require(probe.returncode == 1 and not probe.stdout and not probe.stderr,
            'H2 open or fuser check failed')


def metabase():
    restart()
    wait_ready()
    pid = int(output('systemctl','--user','show','metabase','-p','MainPID','--value'))
    require(pid > 1 and h2.stat().st_size and any(
        f.resolve() == h2.resolve() for f in Path(f'/proc/{pid}/fd').iterdir()
    ), 'Metabase service must own the expected H2 file')
    marker.touch()
    try:
        run('systemctl','--user','stop','metabase')
        confirm_stopped(pid)
        tmp = root/'pending.h2'
        shutil.copyfile(h2, tmp)
        require(tmp.stat().st_size and digest(tmp) == digest(h2), 'H2 copy failed')
        confirm_stopped(pid)
        tmp.replace(root/h2.name)
    finally:
        restart()
    wait_ready()


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def manifest(folder):
    return {str(p.relative_to(folder)):digest(p) for p in folder.rglob('*')
            if not p.is_symlink() and p.is_file() and p != folder/'manifest.json'}


def backup(which):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        snapshot(folder)
        saved = root/h2.name
        fresh = saved.is_file() and time.time()-saved.stat().st_mtime < 27*3600
        if fresh:
            shutil.copyfile(saved, folder/h2.name)
        for app in apps:
            for sub in ('uploads','attachments','static/uploads','media'):
                src = app/sub
                if src.is_dir() and not src.is_symlink():
                    shutil.copytree(src, folder/app.name/sub, symlinks=True)
            for src in app.glob('*.py'):
                if not src.is_symlink():
                    (folder/app.name).mkdir(exist_ok=True)
                    shutil.copyfile(src,folder/app.name/src.name)
            js = app/'static/aura-preferences.js'
            if js.is_file():
                shutil.copyfile(js, folder/app.name/js.name)
        for user, names in [(False,['aura-erp.service','aura-design.service']),
                            (True,['metabase.service','aura-refresh.service','aura-refresh.timer',
                                   'auraerp-backup.service','auraerp-backup.timer'])]:
            for name in names:
                with (folder/name).open('w') as f:
                    subprocess.run(['systemctl']+(['--user'] if user else [])+['cat','--no-pager',name],
                                   stdout=f,check=True)
        (folder/'manifest.json').write_text(json.dumps(manifest(folder)))
        os.chdir(folder)
        try:
            rest(which,'backup','--tag',tag,'--host','aura-mint','.')
        finally:
            os.chdir(root)
        require(fresh,'ERP and Design backed up, Metabase missing or stale')


def verify(which):
    rest(which,'check')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        rest(which,'restore','latest','--tag',tag,'--host','aura-mint','--target',tmp)
        files = list(Path(tmp).rglob('manifest.json'))
        folder, = [p.parent for p in files if (p.parent/'erp.db').is_file()]
        require(manifest(folder) == json.loads((folder/'manifest.json').read_text()), 'Checksum mismatch')
        for name in dbs:
            check(folder/name)
        require((folder/h2.name).stat().st_size, 'Missing H2')


def install():
    require(sys.version_info >= (3,11) and os.geteuid()!=0, 'Use Python 3.11+ as normal user')
    for tool in ('restic','rclone','fuser','lsblk','findmnt'):
        require(shutil.which(tool), tool)
    for which in repos:
        rest(which,'snapshots','--latest','1')
    hourly()
    dest = cfg/'aura_vault.py'
    if Path(__file__).resolve()!=dest:
        shutil.copyfile(__file__,dest)
    units.mkdir(parents=True,exist_ok=True)
    timers = []
    for job, calendar in jobs.items():
        name = 'aura-vault-'+job
        cmd = '/usr/bin/python3 %h/.config/aura-backup/aura_vault.py '
        post = 'ExecStopPost='+cmd+'restart' if job=='metabase' else ''
        (units/(name+'.service')).write_text(f"""[Unit]
Description=Aura vault {job}
[Service]
Type=oneshot
UMask=0077
TimeoutStartSec=3h
ExecStart={cmd}{job}
{post}
""")
        timers.append(name+'.timer')
        (units/timers[-1]).write_text(f"""[Unit]
Description=Aura vault schedule {job}
[Timer]
OnCalendar={calendar}
Persistent=true
[Install]
WantedBy=timers.target
""")
    run('systemctl','--user','daemon-reload')
    run('systemctl','--user','enable','--now',*timers)
    run('systemctl','--user','list-timers','--all','--no-pager','aura-vault-*')


def main(job):
    root.mkdir(parents=True,exist_ok=True)
    if job == 'install':
        install()
    elif job in repos:
        backup(job)
    elif job.startswith('test-'):
        verify(job[5:])
    elif job=='review':
        for which in repos:
            rest(which,'forget','--dry-run','--tag',tag,'--host','aura-mint','--group-by','host,tags',
                 '--keep-daily','30','--keep-weekly','8','--keep-monthly','12','--keep-yearly','3')
    else:
        {'hourly':hourly,'metabase':metabase,'restart':restart}[job]()
    print(job,'OK')


if __name__=='__main__':
    main(sys.argv[1])
