"""Move SQLite data on Linux Mint during a supervised maintenance window."""
import ctypes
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
import http.client
from contextlib import closing

from aura_preflight import APPS, validate
from aura_git_guard import git, check

HOME = Path.home()
DOCS = HOME/'Documents'
DATA = DOCS/'AuraData'
TIMERS = ['aura-refresh','auraerp-backup','aura-watch','aura-vault-hourly',
          'aura-vault-hdd','aura-vault-cloud','aura-vault-test-hdd','aura-vault-test-cloud']
SERVICES = ['aura-erp','aura-design']


def units(user, *args):
    return subprocess.check_output(['systemctl', *(['--user'] if user else []), *args],
                                   text=True).strip()


def status(user, name):
    return units(user,'show',name,'-p','ActiveState','--value')


def system(action, *names):
    subprocess.run(['sudo','systemctl',action,*names],check=True)


def paths():
    for label,folder,filename,service,tables in APPS:
        yield DOCS/folder/filename, DATA/label/filename, tables


def private(path):
    check(path.resolve()==path, 'Unexpected link: '+str(path))
    if path.exists():
        check(path.is_dir() and path.stat().st_uid==os.getuid() and
              path.stat().st_mode & 0o077 == 0, 'Require a private directory: '+str(path))


def preflight():
    check(os.geteuid()!=0,'Run as normal user')
    for repo in (HOME,DOCS/'Auraerp',DOCS/'aura-design'):
        check(git(repo,'rev-parse','--show-toplevel')==str(repo),'Check Git root')
        if repo!=DOCS/'aura-design':
            check(git(repo,'branch','--show-current')=='aura-local-safe','Finish Git guard first')
    check(not git(HOME,'ls-files','--','Documents/Auraerp','Documents/aura-design',
                  'Documents/AuraData'),'Home tracks data or applications')
    git(HOME,'check-ignore','-q','Documents/AuraData/ERP/aura.db')
    private(DATA)
    for src,dst,tables in paths():
        private(dst.parent)
        check(src.resolve()==src and src.is_file() and src.stat().st_nlink==1 and
              src.stat().st_uid==os.getuid() and src.stat().st_size,'Check source '+str(src))
        check(src.stat().st_dev==DOCS.stat().st_dev,'Different filesystems')
        check(not os.path.lexists(dst),'Destination exists: '+str(dst))
        no_sidecars(dst)
        git(src.parent,'check-ignore','-q',src.name)
        with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as db:
            validate(db,tables)
        print(src,'->',dst,flush=True)
    check(shutil.disk_usage(DOCS).free > sum(s.stat().st_size for s,_,_ in paths())*4+200*1024**2,
          'Insufficient space')
    source,_ = json.loads((HOME/'.local/share/auraerp-backup/paths.json').read_text())
    check(Path(source).samefile(DOCS/'Auraerp/aura.db'),'Unexpected ERP backup source')
    for name,folder,filename,service,_ in APPS:
        check(status(False,service+'.service')=='active',service+' not active')
        pid=int(units(False,'show',service+'.service','-p','MainPID','--value'))
        proc=Path('/proc')/str(pid)
        cwd=(proc/'cwd').resolve(strict=True)
        check(cwd==DOCS/folder,'Different service directory')
        if name=='Design':
            env=(proc/'environ').read_bytes().split(b'\0')
            for item in env:
                if item.startswith(b'AURA_DB='):
                    check((cwd/os.fsdecode(item.split(b'=',1)[1])).samefile(cwd/filename),
                          'Unexpected Design source')
    for job in ('hdd','cloud','test-hdd','test-cloud'):
        check(status(True,'aura-vault-'+job+'.service')=='inactive','Verify last result: '+job)
        hours=192 if job.startswith('test') else 36
        result=subprocess.check_output(['journalctl','--user','-u','aura-vault-'+job+'.service',
             '--since',f'{hours} hours ago','--no-pager','-o','cat','-n','1','--grep=^'+job+' OK$'],text=True)
        check(result.strip()==job+' OK','Need recent verified job: '+job)


def no_sidecars(path):
    for ext in ('-wal','-shm','-journal'):
        check(not os.path.lexists(str(path)+ext),'SQLite sidecar remains: '+str(path)+ext)


def idle(src):
    p=subprocess.run(['fuser',src],capture_output=True)
    check(p.returncode==1 and not p.stdout and not p.stderr,'File busy or unable to check: '+str(src))


def swap(a,b):
    # renameat2 RENAME_EXCHANGE swaps the original and link without a missing-file window.
    lib=ctypes.CDLL(None,use_errno=True)
    if lib.renameat2(-100,os.fsencode(a),-100,os.fsencode(b),2):
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err))


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').digest()


def transfer(pairs,archive):
    changed=[]
    try:
        for src,dst,tables in pairs:
            idle(src)
            with closing(sqlite3.connect(src.as_uri()+'?mode=rw',uri=True,timeout=5)) as db:
                check(db.execute('pragma wal_checkpoint(TRUNCATE)').fetchone()[0]==0,'Busy WAL')
                validate(db,tables)
            idle(src)
            no_sidecars(src)
            no_sidecars(dst)
            dst.parent.mkdir(mode=0o700,exist_ok=True)
            private(dst.parent)
            with src.open('rb') as original, dst.open('xb') as out:
                shutil.copyfileobj(original,out)
                out.flush()
                os.fsync(out.fileno())
            check(digest(src)==digest(dst),'Copy mismatch')
            with closing(sqlite3.connect(dst.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                validate(db,tables)
        for src,dst,tables in pairs:
            prior=archive/src.name
            prior.symlink_to(dst)
            idle(src)
            no_sidecars(src)
            check(digest(src)==digest(dst),'Source changed')
            swap(src,prior)
            changed.append((src,prior,dst))
            check(src.samefile(dst) and not prior.is_symlink(),'Unexpected path')
            with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as db:
                validate(db,tables)
                check(Path(db.execute('pragma database_list').fetchone()[2]).samefile(dst),'Wrong file')
        os.sync()
    except BaseException:
        for src,prior,dst in reversed(changed):
            check(src.is_symlink() and src.samefile(dst),'Manual rollback required')
            swap(src,prior)
        raise


def health():
    for port,path in [(8000,'/login'),(5050,'/')]:
        for _ in range(30):
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
            try:
                conn.request('GET',path)
                r=conn.getresponse()
                if r.status in (200,302,303) or (port==5050 and r.status==400 and
                                                  r.read(100)==b'Use the private Tailscale HTTPS address'):
                    break
            except (OSError,http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(1)
        else:
            raise RuntimeError(f'Check HTTP service on {port}. Do not replace live data.')


def migrate():
    subprocess.run(['sudo','-v'],check=True)
    active=[n+'.timer' for n in TIMERS if status(True,n+'.timer')=='active']
    DATA.mkdir(mode=0o700,exist_ok=True)
    private(DATA)
    archive=Path(tempfile.mkdtemp(prefix='before-',dir=DATA))
    print('Original databases after switch:',archive,flush=True)
    (archive/'timers.txt').write_text('\n'.join(active))
    try:
        if active:
            units(True,'stop',*active)
        for name in TIMERS:
            check(status(True,name+'.service') in ('inactive','failed'),'Wait for '+name)
        try:
            system('stop',*SERVICES)
            for name in SERVICES:
                check(status(False,name+'.service')=='inactive',name+' not stopped cleanly')
            transfer(list(paths()),archive)
            print('Switched. After restart, keep the new data authoritative.',flush=True)
        finally:
            system('start',*SERVICES)
        health()
        for src,dst,_ in paths():
            check(src.samefile(dst),'Link changed')
        for task in ['aura-refresh','aura-vault-hourly','auraerp-backup']:
            if task+'.timer' in active:
                units(True,'start',task+'.service')
                print(task,'OK')
    finally:
        if active:
            units(True,'start',*active)
    print('MIGRATION OK. Check both applications before admitting users.')


if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--apply'] and os.geteuid()!=0:
        erp=DOCS/'Auraerp'
        if git(HOME,'rev-parse','HEAD').startswith('5cff839') and git(erp,'rev-parse','HEAD').startswith('dc3e61f'):
            if input('Git guard not applied. Type GUARD to create local-only branches first: ')!='GUARD':
                raise SystemExit('No changes')
            subprocess.run([sys.executable,Path(__file__).with_name('aura_git_guard.py'),'--apply'],check=True)
    preflight()
    health()
    if sys.argv[1:]==['--apply']:
        if input('Close all clients. Enter MOVE to switch databases: ')=='MOVE':
            migrate()
    else:
        print('Checks OK. No cutover requested.')
