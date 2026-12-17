"""Prepare isolated reference checkouts. No edits to running installs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

REVS = {'auraerp':'2c1fc13b21c2eed8dc6b02a00fd698e2913958fb',
        'aura-design':'d83df983c9b3e77c06df0bcb4fb5b0459959b325'}
SKIP = {'.git','.venv','venv','.aura-desktop-venv','__pycache__','node_modules',
        '.pytest_cache','backups','uploads','attachments','media'}
EXT = {'.py','.js','.html','.css','.sh','.sql','.j2','.toml'}


def git(path,*args,optional=False):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env['GIT_OPTIONAL_LOCKS']='0'
    p = subprocess.run(['git','-C',str(path),*args],env=env,text=True,stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    if p.returncode:
        if optional:
            return ''
        raise RuntimeError('Git step failed: '+args[0]+' (check SSH, repository access and pinned revision)')
    return p.stdout.strip()


def inspect(path):
    root = git(path,'rev-parse','--show-toplevel',optional=True)
    if not root:
        return 'no Git root'
    scope = 'standalone' if Path(root).resolve()==path.resolve() else 'PARENT repository'
    head = git(path,'rev-parse','--short','HEAD',optional=True)
    return f'{scope} root={root} HEAD={head or "unborn"}'


def source_files(folder):
    files = {}
    for base,dirs,names in os.walk(folder, onerror=lambda e: (_ for _ in ()).throw(e)):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith('.')]
        for name in names:
            p = Path(base)/name
            if p.suffix not in EXT and name not in ('VERSION','requirements.txt','requirements-server.txt'):
                continue
            if p.is_symlink() or not p.is_file():
                continue
            with p.open('rb') as f:
                files[str(p.relative_to(folder))] = hashlib.file_digest(f,'sha256').hexdigest()
    return files


def compare(live,ref):
    local,remote = source_files(live),source_files(ref)
    return {'changed':sorted(p for p in local.keys() & remote.keys() if local[p]!=remote[p]),
            'local-only':sorted(local.keys()-remote.keys()),
            'upstream-only':sorted(remote.keys()-local.keys())}


def stage(folder,source,revision):
    git(folder.parent,'clone','--no-checkout','--single-branch','--branch','main',
        '--no-tags','--depth=1',source,str(folder))
    git(folder,'remote','set-url','--push','origin','disabled://reference-only')
    if git(folder,'rev-parse','HEAD')!=revision:
        raise RuntimeError('Upstream main changed. Review the newer revision first.')
    git(folder,'sparse-checkout','set','--no-cone','/*','!*.db','!*.db-*','!*.sqlite*','!*.log','!*.env')
    git(folder,'checkout','--detach',revision)
    for p in ('aura.db','aura-desktop.log','aura_design.db'):
        if os.path.lexists(folder/p):
            raise RuntimeError('Runtime file in reference checkout')


def workspace(home, parent=Path('/tmp')):
    parent = parent.resolve()
    if parent.is_relative_to(home.resolve()) or git(parent,'rev-parse','--show-toplevel',optional=True):
        raise SystemExit('Unsafe temporary directory. No checkouts created.')
    return Path(tempfile.mkdtemp(prefix='AuraStage-', dir=parent))


def home_index(home):
    if not git(home,'rev-parse','--show-toplevel',optional=True):
        return
    print('Home Git remotes configured:',bool(git(home,'remote')))
    paths = ('Documents/aura-design','Documents/Auraerp','Documents/AuraData',
             'AuraBackups','AuraERP-Backups','Metabase','.config/aura-backup',
             '.config/aura-watch','.config/rclone','.ssh')
    for item in paths:
        tracked = git(home,'ls-files','-z','--',item).split(chr(0))
        tracked = [x for x in tracked if x]
        sensitive = sum(x.endswith(('.db','.db-wal','.sqlite','.sqlite3','.mv.db','.env',
                                    'telegram.json','restic-password','rclone.conf')) for x in tracked)
        if tracked:
            print('Home index:',item,'tracked:',len(tracked),'sensitive patterns:',sensitive)
    print('Home index audit complete (current index only, not remote history).')


def main():
    os.umask(0o077)
    home = Path.home()
    if os.geteuid()==0:
        raise SystemExit('Use your normal account')
    docs = home/'Documents'
    apps = {'auraerp':docs/'Auraerp','aura-design':docs/'aura-design'}
    for repo,path in apps.items():
        print(repo,inspect(path),flush=True)
    cfg = home/'.local/share/auraerp-backup/paths.json'
    try:
        src,dst = json.loads(cfg.read_text())
        print('Scheduled ERP source matches:',Path(src).samefile(apps['auraerp']/'aura.db'))
        print('Backup outside ERP:',not Path(dst).resolve().is_relative_to(apps['auraerp'].resolve()))
    except (OSError,ValueError,TypeError):
        print('Check scheduled ERP paths.json')
    home_index(home)
    root = workspace(home)
    print('Private comparison directory:',root,flush=True)
    report = {}
    for repo,live in apps.items():
        ref = root/repo
        stage(ref,'git@github.com:hashoum360/'+repo+'.git',REVS[repo])
        result = compare(live,ref)
        report[repo]=result
        print(repo,'reference OK', {k:len(v) for k,v in result.items()})
        print('Changed upstream source files:',json.dumps(result['changed'][:30]))
    (root/'comparison.json').write_text(json.dumps(report,indent=2))
    print('Comparison only. No live files or services changed.')


if __name__=='__main__':
    main()
