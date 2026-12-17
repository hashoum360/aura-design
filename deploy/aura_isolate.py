"""Inspect Home without updating its index. Optionally add only Design Git metadata."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

URL = 'git@github.com:hashoum360/aura-design.git'
REV = 'd83df983c9b3e77c06df0bcb4fb5b0459959b325'
ERP_DB = 'd1999940fa14c3ff81283ccd61d6d00b045b0a69'
DUAL = 'bb71f173e4ac81982e0a7b28f62dd37d237d3d88'


def git(folder,*args,optional=False):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0',GIT_NO_LAZY_FETCH='1',
               GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=12')
    p = subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false',
                        '-C',folder,*args],capture_output=True,env=env,timeout=150)
    if p.returncode:
        if optional:
            return ''
        raise RuntimeError('Git failed at '+args[0])
    return p.stdout.decode(errors='replace').rstrip('\n')


def remote_heads(home):
    heads=set()
    skipped=0
    for remote in git(home,'remote').splitlines():
        url=git(home,'remote','get-url',remote)
        if not re.fullmatch(r'(?:git@github.com:|https://github.com/)hashoum360/[A-Za-z0-9_.-]+',url,re.I):
            skipped+=1
            continue
        name=url.split('/')[-1]
        refs=git(home,'ls-remote','--heads','git@github.com:hashoum360/'+name,optional=True)
        if not refs:
            skipped+=1
        for line in refs.splitlines():
            sha=line.split()[0]
            if re.fullmatch('[0-9a-f]{40}',sha) and git(home,'rev-parse','--verify',sha+'^{commit}',optional=True):
                heads.add(sha)
            else:
                skipped+=1
    print('Home remote heads available locally:',len(heads),'unchecked refs/remotes:',skipped)
    return heads


def audit(home,heads):
    entries=git(home,'ls-files','--stage','-z','--','Documents/Auraerp').split(chr(0))
    for entry in entries:
        if not entry:
            continue
        meta,path=entry.split('\t',1)
        if not path.lower().endswith(('.db','.db-wal','.sqlite','.sqlite3','.mv.db','.env','telegram.json','restic-password','rclone.conf')):
            continue
        obj=meta.split()[1]
        key='ERP/aura.db' if path=='Documents/Auraerp/aura.db' else 'other sensitive pattern'
        print(key,'GitHub ERP baseline match:',obj==ERP_DB)
        print('In Home HEAD:',bool(git(home,'ls-tree','HEAD','--',path)))
        if heads:
            print('Path at checked remote tips:',any(git(home,'ls-tree',tip,'--',path) for tip in heads))
            print('Indexed version at checked tips:',any(git(home,'rev-parse','--verify',tip+':'+path,optional=True)==obj for tip in heads))
    print('Tip checks only. History, other accounts and unverified refs remain unknown.')


def attach(home,folder,url=URL,rev=REV):
    if folder.resolve()!=folder or not (folder/'app.py').is_file() or not (folder/'security.py').is_file():
        raise RuntimeError('Unexpected Design layout')
    if os.path.lexists(folder/'.git'):
        raise RuntimeError('Existing Design metadata preserved')
    if git(home,'ls-files','-z','--','Documents/aura-design'):
        raise RuntimeError('Parent tracks Design: stop')
    if Path(git(folder,'rev-parse','--show-toplevel'))!=home:
        raise RuntimeError('Unexpected parent')
    # Only create metadata. Never check out upstream files over the live tree.
    with tempfile.TemporaryDirectory(prefix='aura-meta-',dir='/tmp') as tmp:
        ref=Path(tmp)/'ref'
        git(tmp,'clone','--no-checkout','--single-branch','--branch','main','--no-tags',url,str(ref))
        if git(ref,'rev-parse','HEAD')!=rev:
            raise RuntimeError('New main revision: review first')
        git(ref,'read-tree','HEAD')
        git(ref,'remote','set-url','--push','origin','disabled://local-install')
        git(ref,'config','push.default','nothing')
        with (ref/'.git/info/exclude').open('a') as f:
            f.write('\n*.db*\n*.sqlite*\n*.log\n.env*\n*.pem\n*.key\n.venv/\nuploads/\nattachments/\n')
        if git(ref,'ls-files','--','*.db','*.sqlite*','.env'):
            raise RuntimeError('Tracked data in upstream Design')
        if (ref/'.git').stat().st_dev!=folder.stat().st_dev:
            raise RuntimeError('Different filesystems. No changes made.')
        if os.path.lexists(folder/'.git'):
            raise RuntimeError('Metadata already exists')
        (ref/'.git').rename(folder/'.git')
    print('Design standalone:',git(folder,'rev-parse','--show-toplevel')==str(folder))
    print('Design DB ignored:',bool(git(folder,'check-ignore','aura_design.db',optional=True)))


def main():
    os.umask(0o077)
    home=Path.home()
    folder=home/'Documents/aura-design'
    if os.geteuid()==0 or git(home,'rev-parse','--show-toplevel')!=str(home):
        raise SystemExit('Unexpected account or Home Git root')
    audit(home,remote_heads(home))
    print('security.py matches dual-access:',git(folder,'hash-object','--no-filters','security.py')==DUAL)
    for name in ('deploy/install_dual.py','deploy/tailscale_aura.py','deploy/local_design_link.js','deploy/test_tailscale_aura.py'):
        if (folder/name).is_file():
            print('Deployment file present:',name)
    if sys.argv[1:]==['--attach-design']:
        attach(home,folder)
    else:
        print('Audit only')


if __name__=='__main__':
    main()
