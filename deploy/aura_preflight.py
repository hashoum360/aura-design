"""Offline path audit and disposable rehearsal. No production cutover."""
from pathlib import Path
from contextlib import closing
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time

APPS = [('ERP','Auraerp','aura.db','aura-erp','sales_orders sales_payments production_jobs stock_on_hand raw_items'),
        ('Design','aura-design','aura_design.db','aura-design','materials manufacturing_services price_history service_price_history')]


def query(*args):
    p = subprocess.run(args, capture_output=True, text=True, timeout=12)
    return p.stdout.strip() if p.returncode == 0 else None


def git_info(folder, filename):
    def git(*args):
        return query('git','--no-optional-locks','-C',folder,*args)
    if git('rev-parse','--show-toplevel') != str(folder):
        return 'no standalone checkout'
    head = git('rev-parse','--short','HEAD')
    remote = git('rev-parse','--short','origin/main')
    common = git('merge-base','HEAD','origin/main') if remote else None
    tracked = git('ls-files','--',filename)
    upstream = git('ls-tree','--name-only','origin/main','--',filename)
    ignored = git('check-ignore','--no-index',filename)
    return (f'HEAD={head} cached-main={remote} common={bool(common)} '
            f'db-tracked={bool(tracked)} upstream-db={bool(upstream)} ignored={bool(ignored)}')


def validate(db, required):
    db.execute('PRAGMA trusted_schema=OFF')
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('integrity check failed')
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    if not set(required.split()) <= names:
        raise ValueError('missing expected reporting tables')
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('foreign key violations')
    for table in required.split():
        db.execute(f'SELECT * FROM "{table}" LIMIT 0')


def rehearse(src, tmp, name, required):
    if not src.is_file() or src.is_symlink() or not src.stat().st_size:
        raise ValueError('missing, empty or linked source')
    if shutil.disk_usage(tmp).free < 3*src.stat().st_size + 100*1024**2:
        raise ValueError('insufficient scratch space')
    target = tmp/'AuraData'/name/src.name
    target.parent.mkdir(parents=True)
    alias = tmp/src.parent.name/src.name
    alias.parent.mkdir()
    deadline = time.monotonic()+120
    def progress(*_):
        if time.monotonic()>deadline:
            raise TimeoutError()
    with closing(sqlite3.connect(src.as_uri()+'?mode=ro', uri=True)) as original, closing(sqlite3.connect(target)) as copy:
        original.execute('PRAGMA query_only=ON')
        original.backup(copy,pages=256,progress=progress)
        validate(copy,required)
    alias.symlink_to(target)
    with closing(sqlite3.connect(alias.as_uri()+'?mode=ro',uri=True)) as linked:
        if not Path(linked.execute('PRAGMA database_list').fetchone()[2]).samefile(target):
            raise ValueError('alias mismatch')
        with closing(sqlite3.connect(':memory:')) as second:
            linked.backup(second,pages=256,progress=progress)
            validate(second,required)


def main():
    os.umask(0o077)
    home = Path.home()
    docs = home/'Documents'
    if os.geteuid()==0 or not docs.is_dir():
        raise SystemExit('Run as your regular Mint user')
    problems = 0
    with tempfile.TemporaryDirectory(prefix='.aura-check-',dir=home) as scratch:
        for name, folder, filename, service, tables in APPS:
            app = docs/folder
            path = app/filename
            target = docs/'AuraData'/name/filename
            print(name,git_info(app,filename))
            occupied = any(os.path.lexists(str(target)+ext) for ext in ('','-wal','-shm','-journal'))
            linked = any(p.is_symlink() for p in (docs,app,target.parent,target.parent.parent))
            print(name,'target-occupied=',occupied,'linked-folder=',linked)
            problems += int(occupied or linked)
            try:
                pid = int(query('systemctl','show',service,'-p','MainPID','--value') or '0')
                if pid<=1:
                    raise ValueError('service inactive')
                process = Path(f'/proc/{pid}')
                env = dict(item.split(b'=',1) for item in (process/'environ').read_bytes().split(b'\0') if b'=' in item)
                cwd = (process/'cwd').resolve(strict=True)
                configured = cwd/os.fsdecode(env.get(b'AURA_DB',os.fsencode(path))) if name=='Design' else path
                expected = configured.samefile(path) and cwd.samefile(app)
                print(name,'service-path-match=',expected)
                problems += int(not expected)
            except (ValueError,OSError) as exc:
                print(name,'service-path unknown',type(exc).__name__)
                problems += 1
            try:
                rehearse(path,Path(scratch),name,tables)
                print(name,'SQLite + reporting schema + linked backup OK')
            except (ValueError,sqlite3.Error,OSError) as exc:
                print(name,'CHECK FAILED',str(exc) if type(exc) is ValueError else type(exc).__name__)
                problems += 1
    for file in [docs/'Auraerp/core.py',docs/'aura-design/app.py',home/'Metabase/refresh.py',
                 home/'.config/aura-backup/aura_vault.py',home/'.local/share/auraerp-backup/backup.py',
                 home/'.config/aura-watch/aura_watch.py']:
        try:
            data = file.read_text()
            flags = [x for x in ('aura.db','aura_design.db','AURA_DB','AURA_ERP_DB','AuraData') if x in data]
            print(file.name,','.join(flags) or 'no direct reference')
        except OSError:
            print(file.name,'not found/readable')
            problems += 1
    for job in ('aura-refresh','auraerp-backup','aura-vault-hdd','aura-vault-cloud','aura-watch'):
        print(job,query('systemctl','--user','is-active',job+'.timer') or 'check timer')
    print('Rehearsal issues:',problems,'| Production unchanged')
    return int(bool(problems))


if __name__=='__main__':
    raise SystemExit(main())
