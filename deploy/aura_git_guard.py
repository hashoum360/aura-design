"""Build local-only branches without checking out files or updating remote refs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ERP = '2c1fc13b21c2eed8dc6b02a00fd698e2913958fb'
BRANCH = 'refs/heads/aura-local-safe'
PREFIX = 'Documents/Auraerp/'
EXCLUDES = {
    'home': ['/Documents/Auraerp/', '/Documents/aura-design/', '/Documents/AuraData/',
             '/AuraBackups/', '/AuraERP-Backups/', '/Metabase/', '/.config/aura-backup/',
             '/.config/aura-watch/', '/.config/rclone/', '/.ssh/'],
    'erp': ['*.db','*.db-*','*.sqlite*','*.log','.venv/','.aura-desktop-venv/',
            '__pycache__/','*.pyc','.env','.env.*','*.pem','*.key','backups/','uploads/','attachments/']
}


def git(repo,*args,index=None,data=None,allow=False):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0',GIT_AUTHOR_NAME='Aura Local',GIT_COMMITTER_NAME='Aura Local',
               GIT_AUTHOR_EMAIL='local@localhost',GIT_COMMITTER_EMAIL='local@localhost')
    if index:
        env['GIT_INDEX_FILE']=str(index)
    p=subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false',
                      '-c','core.splitIndex=false','-C',repo,*args],
                     env=env,input=data,capture_output=True)
    if p.returncode and not allow:
        raise RuntimeError(f'{repo.name}: git {args[0]} failed')
    return p.stdout.decode().rstrip('\n')


def check(ok,message):
    if not ok:
        raise RuntimeError(message)


def prepare(repo,kind,expected,base=None):
    meta=repo/'.git'
    check(repo.resolve()==repo and meta.is_dir() and not meta.is_symlink()
          and git(repo,'rev-parse','--absolute-git-dir')==str(meta),'Not a standard Git folder')
    for file in ('index.lock','MERGE_HEAD','REBASE_HEAD','rebase-merge','rebase-apply',
                 'CHERRY_PICK_HEAD','REVERT_HEAD','sequencer','BISECT_START','commondir'):
        check(not (meta/file).exists(),'Git busy or linked checkout')
    check(git(repo,'config','--bool','core.sparseCheckout',allow=True)!='true','Sparse Git index')
    old=git(repo,'rev-parse','HEAD')
    ref=git(repo,'symbolic-ref','HEAD')
    check(old.startswith(expected) and ref.startswith('refs/heads/'),'HEAD changed')
    check(not git(repo,'rev-parse','--verify',BRANCH,allow=True),'Local branch already exists')
    check(not git(repo,'config','--local','--get-regexp','^branch[.]aura-local-safe[.]',allow=True),'Existing branch configuration')
    git(repo,'diff-index','--cached','--quiet',old,'--')
    check(not git(repo,'ls-files','-u'),'Unmerged changes')
    parent=base or old
    if kind=='erp':
        check(git(repo,'rev-parse','refs/remotes/origin/main')==base,'Check origin/main first')
        check((repo/'aura.db').is_file(),'Missing ERP data')
        for name in ['sales.py','core.py','static/aura-preferences.js']:
            check(git(repo,'hash-object','--no-filters',name)==git(repo,'rev-parse',base+':'+name),
                  'Unexpected local version: '+name)
    else:
        check(not git(repo,'ls-files','--','Documents/aura-design'),'Unexpected Design tracking')
    with tempfile.TemporaryDirectory(dir=meta) as tmp:
        idx=Path(tmp)/'index'
        git(repo,'read-tree',parent,index=idx)
        paths=[PREFIX] if kind=='home' else ['aura.db','aura-desktop.log']
        names=git(repo,'ls-files','-z','--',*paths,index=idx)
        if kind=='home':
            check(PREFIX+'aura.db' in names.split(chr(0)),'Unexpected Home index')
        else:
            check('aura.db' in names.split(chr(0)),'Unexpected upstream')
        git(repo,'update-index','--force-remove','-z','--stdin',data=names.encode(),index=idx)
        tree=git(repo,'write-tree',index=idx)
        commit=git(repo,'commit-tree',tree,'-p',parent,'-m','Keep live Aura data outside the local Git index')
    exclude=meta/'info/exclude'
    check(not exclude.is_symlink() and exclude.parent.resolve()==exclude.parent,'Linked exclude file')
    prior=exclude.read_bytes() if exclude.exists() else b''
    return repo,kind,ref,old,commit,prior


def apply(plans):
    touched=[]
    try:
        for repo,kind,ref,old,commit,prior in plans:
            check(git(repo,'rev-parse','HEAD')==old and git(repo,'symbolic-ref','HEAD')==ref,
                  'Branch changed during preparation')
            git(repo,'diff-index','--cached','--quiet',old,'--')
            meta=repo/'.git'
            exclude=meta/'info/exclude'
            exclude.parent.mkdir(exist_ok=True)
            check((exclude.read_bytes() if exclude.exists() else b'')==prior,'Excludes changed')
            git(repo,'update-ref',BRANCH,commit,'0'*40)
            touched.append((repo,kind,ref,old,commit,prior))
            with exclude.open('ab') as f:
                f.write(('\n# Aura local runtime\n'+'\n'.join(EXCLUDES[kind])+'\n').encode())
            git(repo,'config','--local','branch.aura-local-safe.pushRemote','disabled://local-only')
            git(repo,'symbolic-ref','HEAD',BRANCH)
            git(repo,'read-tree',commit)
            git(repo,'diff-index','--quiet','--cached',commit,'--')
            check(not git(repo,'ls-files','--',PREFIX if kind=='home' else 'aura.db'),'Still tracked')
            git(repo,'check-ignore','-q','Documents/Auraerp' if kind=='home' else 'aura.db')
            print(kind,'OK. Previous branch:',ref,'Previous HEAD:',old[:12])
    except BaseException:
        for repo,kind,ref,old,commit,prior in reversed(touched):
            git(repo,'symbolic-ref','HEAD',ref)
            git(repo,'read-tree',old)
            (repo/'.git/info/exclude').write_bytes(prior)
            git(repo,'config','--local','--unset','branch.aura-local-safe.pushRemote',allow=True)
            git(repo,'update-ref','-d',BRANCH,commit)
        raise


def main():
    os.umask(0o077)
    home=Path.home()
    erp=home/'Documents/Auraerp'
    design=home/'Documents/aura-design'
    check(os.geteuid()!=0 and git(design,'rev-parse','--show-toplevel')==str(design),'Check account and Design')
    plans=[prepare(home,'home','5cff839'),prepare(erp,'erp','dc3e61f',ERP)]
    if sys.argv[1:]==['--apply']:
        for repo,kind,ref,old,commit,prior in plans:
            meta=repo/'.git'
            saved=Path(tempfile.mkdtemp(prefix='aura-before-',dir=meta))
            (saved/'exclude').write_bytes(prior)
            (saved/'head').write_text(ref+' '+old)
            for name in ('index','config'):
                (saved/name).write_bytes((meta/name).read_bytes())
            print('Private Git backup:',saved)
        apply(plans)
        print('Local branches ready. No checkout, push or service changes.')
    else:
        print('Checks passed. No branch switch.')


if __name__=='__main__':
    main()
