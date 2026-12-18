#!/usr/bin/python3
"""Supervised, code-only Aura updates for the isolated Linux Mint installation."""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from contextlib import closing

HOME = Path.home()
ROOT = HOME/'.config/aura-backup/updates'
APPS = {
    'erp': ('Auraerp','ERP','aura.db','auraerp','2c1fc13b21c2eed8dc6b02a00fd698e2913958fb'),
    'design': ('aura-design','Design','aura_design.db','aura-design','d83df983c9b3e77c06df0bcb4fb5b0459959b325')
}
STATE = 'installed.json'


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def local(name):
    folder, label, db, _, _ = APPS[name]
    return HOME/'Documents'/folder, HOME/'Documents/AuraData'/label/db


def git(folder,*args):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
    return subprocess.check_output(['git','-c','core.hooksPath=/dev/null','-c',
        'core.fsmonitor=false','-C',folder,*args],env=env,timeout=240)


def store(path,data,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(data)
        os.fchmod(tmp.fileno(),mode)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name,path)


def save(path,obj):
    store(path,json.dumps(obj).encode())


def state():
    p=ROOT/STATE
    return json.loads(p.read_text()) if p.exists() else {
        'versions':{k:v[-1] for k,v in APPS.items()},'last':None}


def guard(name):
    live,db=local(name)
    link=live/db.name
    require(live.resolve()==live and db.resolve()==db and link.is_symlink()
            and db.is_file() and link.samefile(db) and db.stat().st_size>0,
            f'{name}: unexpected database link')
    require(git(live,'rev-parse','--show-toplevel').decode().strip()==str(live),
            'Unexpected Git root')
    require(not git(live,'ls-files','--',db.name),'Database is tracked')
    expected=APPS[name][-1]
    git(live,'merge-base','--is-ancestor',expected,'HEAD')
    require(git(live,'rev-parse','HEAD' if name=='design' else 'HEAD^').decode().strip()==expected,
            'Git baseline changed outside aura-update')
    if name=='design':
        require(git(live,'hash-object','--no-filters','security.py').strip()==
                b'bb71f173e4ac81982e0a7b28f62dd37d237d3d88','Check local Design security.py')


def managed(path):
    parts=Path(path).parts
    if not parts or '..' in parts or path.startswith('/') or any(p.startswith('.') for p in parts):
        return False
    if len(parts)==1:
        return path=='VERSION' or (path.endswith('.py') and not path.startswith(('migrate','gunicorn.','security.')))
    return (parts[0] in ('static','templates') and 'uploads' not in parts and
            Path(path).suffix.lower() in ('.css','.js','.html','.svg','.png','.jpg','.woff2'))


def filedata(path):
    require(not path.is_symlink(),f'Protected link: {path.name}')
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink==1,'Not an ordinary code file')
    return path.read_bytes()


def checked(live,path):
    require(managed(path),'Protected path: '+path)
    p=live/path
    require(p.parent.resolve()==p.parent and p.parent.is_dir(),'Check parent for '+path)
    return p


def tree(repo,rev):
    result={}
    for item in git(repo,'ls-tree','-r','-z',rev).split(b'\0'):
        if item:
            spec,path=item.split(b'\t',1)
            mode,kind,sha=spec.decode().split()
            result[path.decode()]=(mode,kind,sha)
    return result


def plan(name,base,repo):
    live,_=local(name)
    head=git(repo,'rev-parse','HEAD').decode().strip()
    git(repo,'merge-base','--is-ancestor',base,head)
    old,new=tree(repo,base),tree(repo,head)
    changes={}
    for path in sorted(set(old)|set(new)):
        if old.get(path)==new.get(path):
            continue
        if path.startswith(('docs/','tests/','.github/')) or path.endswith('.md'):
            continue
        if name=='erp' and path in ('aura.db','aura-desktop.log') and path not in new:
            continue
        if path == '.gitignore':
            require(path in new and new[path][:2] == ('100644','blob'),
                    'Review .gitignore deletion or mode change manually')
            require(filedata(live/path) == git(repo,'cat-file','blob',new[path][2]),
                    'Local .gitignore missing or different. Review manually.')
            print(name, '.gitignore matches, preserved')
            continue
        print(name,repr(path))
        p=checked(live,path)
        require(path in new,'Deletion needs manual review')
        for entry in (old.get(path),new[path]):
            if entry:
                require(entry[:2] in [('100644','blob'),('100755','blob')],'Unsafe Git object')
        before=git(repo,'cat-file','blob',old[path][2]) if path in old else None
        after=git(repo,'cat-file','blob',new[path][2])
        actual=filedata(p)
        if actual==after:
            continue
        require(actual==before,'Local change preserved, update blocked: '+path)
        changes[path]=(before,after)
    print(name,base[:10],'->',head[:10],len(changes),'files')
    return head,changes


def snapshot(src,dst):
    with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as db, closing(sqlite3.connect(dst)) as out:
        db.backup(out)
        require(out.execute('pragma integrity_check').fetchall()==[('ok',)],'SQLite integrity check failed')
        return out.execute('SELECT type,name,sql FROM sqlite_master ORDER BY type,name').fetchall()


def smoke(name,changes,work):
    live,db=local(name)
    work.mkdir()
    for p in live.iterdir():
        if p.is_file() and not p.is_symlink() and (p.suffix=='.py' or p.name=='VERSION'):
            shutil.copyfile(p,work/p.name)
    for d in ['templates','static']:
        if (live/d).is_dir() and not (live/d).is_symlink():
            shutil.copytree(live/d,work/d,symlinks=True,ignore=shutil.ignore_patterns('uploads','*.db*'))
            require(not any(p.is_symlink() for p in (work/d).rglob('*')),'Review linked assets')
    if name=='design':
        (work/'deploy').mkdir()
        for f in ('__init__.py','tailscale_aura.py'):
            if f=='__init__.py' and not (live/'deploy'/f).exists():
                continue
            shutil.copyfile(live/'deploy'/f,work/'deploy'/f)
    for path,(_,data) in changes.items():
        p=work/path
        if data is None:
            p.unlink()
        else:
            p.write_bytes(data)
    for p in work.glob('*.py'):
        compile(p.read_bytes(),str(p),'exec')
    schema=snapshot(db,work/db.name)
    test="""from wsgiref.util import setup_testing_defaults
import os
e={}
setup_testing_defaults(e)
e.update(PATH_INFO='/login',HTTP_HOST='127.0.0.1:8000',REMOTE_ADDR='127.0.0.1')
if os.environ['AURA_SERVICE']=='design':
    from deploy.tailscale_aura import application
    app=application()
    e.update(PATH_INFO='/',HTTP_HOST='localhost:5050')
else:
    from sales import create_app
    app=create_app()
status=[]
body=b''.join(app(e,lambda code,headers,*args:status.append(code)))
if not status or status[0][:3] not in ('200','302','303'): raise RuntimeError(status)
"""
    env=dict(HOME=str(work),PATH='/usr/bin:/bin',AURA_DB=str(work/db.name),
             AURA_SERVICE=name,AURA_TAIL_HOST='test.example.ts.net',
             AURA_SECRET_KEY=os.urandom(32).hex(),PYTHONDONTWRITEBYTECODE='1')
    subprocess.run([live/'.venv/bin/python3','-c',test],cwd=work,env=env,check=True,timeout=90)
    with closing(sqlite3.connect(work/db.name)) as conn:
        require(schema==conn.execute('SELECT type,name,sql FROM sqlite_master ORDER BY type,name').fetchall(),
                'Schema changes require a separate migration')
    print(name,'staged login check OK')


def service(action,names):
    subprocess.run(['sudo','systemctl',action,*['aura-'+n+'.service' for n in names]],check=True)


def health(name):
    guard(name)
    port,path=(8000,'/login') if name=='erp' else (5050,'/')
    for _ in range(30):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            c.request('GET',path,headers={'Host':f'localhost:{port}'})
            r=c.getresponse()
            if r.status in (200,302,303):
                return
        except (OSError,http.client.HTTPException):
            pass
        finally:
            c.close()
        time.sleep(1)
    raise RuntimeError(name+' HTTP health failed')


def record(folder,changes):
    rows=[]
    for name,edits in changes.items():
        for path,(before,after) in edits.items():
            p=checked(local(name)[0],path)
            require(filedata(p)==before,'Source changed: '+path)
            mode=p.stat().st_mode & 0o777 if before is not None else 0o600
            idx=str(len(rows))
            if before is not None:
                (folder/idx).write_bytes(before)
            rows.append([name,path,idx,mode,None if after is None else hashlib.sha256(after).hexdigest()])
    save(folder/'files.json',rows)
    return rows


def reverse(folder):
    result={}
    for name,path,idx,mode,sha in json.loads((folder/'files.json').read_text()):
        data=filedata(checked(local(name)[0],path))
        require((None if data is None else hashlib.sha256(data).hexdigest())==sha,
                'Rollback blocked by later edits: '+path)
        result.setdefault(name,{})[path]=(data,filedata(folder/idx))
    return result


def replace(path,data,mode):
    if data is None:
        path.unlink()
    else:
        store(path,data,mode)


def deploy(changes,newversions,previous):
    names=list(changes)
    for name in names:
        health(name)
    subprocess.run(['sudo','-v'],check=True)
    subprocess.run(['systemctl','--user','start','aura-vault-hourly.service'],check=True)
    folder=Path(tempfile.mkdtemp(prefix='release-',dir=ROOT))
    rows=record(folder,changes)
    save(folder/'previous.json',previous)
    print('Private recovery directory:',folder,flush=True)
    changed=[]
    try:
        service('stop',names)
        for name in names:
            guard(name)
            snapshot(local(name)[1],folder/(name+'.db'))
        for name,path,idx,mode,sha in rows:
            p=checked(local(name)[0],path)
            before,after=changes[name][path]
            require(filedata(p)==before,'Concurrent edit')
            replace(p,after,mode)
            changed.append((p,before,mode))
        service('start',names)
        for name in names:
            health(name)
        save(ROOT/STATE,dict(versions=newversions,last=folder.name))
    except BaseException:
        if changed:
            service('stop',names)
            for p,before,mode in reversed(changed):
                replace(p,before,mode)
        service('start',names)
        for name in names:
            health(name)
        print('Previous code running. Database snapshots retained, never auto-restored.')
        raise


def notify(text):
    try:
        conf=json.loads((HOME/'.config/aura-watch/telegram.json').read_text())
        data=urllib.parse.urlencode({'chat_id':conf['chat'],'text':'Aura Update · '+text}).encode()
        with urllib.request.urlopen('https://api.telegram.org/bot'+conf['token']+'/sendMessage',data,timeout=10) as r:
            require(json.load(r)['ok'],'Delivery failed')
    except Exception:
        print('Telegram notification unavailable')


def execute(action,send):
    previous=state()
    versions=previous['versions'].copy()
    changes={}
    if action=='status':
        for n,rev in versions.items():
            guard(n)
            print(n,rev,local(n)[1],'link OK')
            print('Version:',(local(n)[0]/'VERSION').read_text().strip())
        print('Rollback:',previous['last'])
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        if action=='rollback':
            require(previous['last'],'No successful update to undo')
            folder=ROOT/previous['last']
            changes=reverse(folder)
            versions=json.loads((folder/'previous.json').read_text())['versions']
            for n,edits in changes.items():
                print('Rollback',n,list(edits))
        else:
            for n in APPS if action in ('check','all','sync') else [action]:
                guard(n)
                ref=Path(tmp)/n
                url='git@github.com:hashoum360/'+APPS[n][3]+'.git'
                git(tmp,'clone','--no-checkout','--no-tags','--single-branch','--branch','main',url,str(ref))
                versions[n],edits=plan(n,versions[n],ref)
                if edits:
                    changes[n]=edits
        if action=='check':
            return
        if action=='sync':
            require(not changes, 'Runtime edits pending. No revision recorded.')
            if versions != previous['versions']:
                save(ROOT/STATE, dict(previous, versions=versions))
            print('Revisions verified. No application files changed.')
            return
        if not changes:
            print('No application updates')
            return
        if input('Close all clients. Type APPLY for staged tests and maintenance: ')!='APPLY':
            return
        try:
            for n,edits in changes.items():
                guard(n)
                smoke(n,edits,Path(tmp)/('stage-'+n))
            deploy(changes,versions,previous)
        except BaseException:
            if send:
                notify(action+' failed. Check terminal and services.')
            raise
        print('UPDATE OK')
        if send:
            notify(action+' OK')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['status','check','sync','erp','design','all','rollback'])
    parser.add_argument('--notify',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    require(os.geteuid()!=0,'Run as the desktop user')
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(ROOT.resolve()==ROOT and ROOT.stat().st_mode & 0o077==0,'Require private update folder')
    with (ROOT/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        execute(args.action,args.notify)
