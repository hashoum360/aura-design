#!/usr/bin/python3
"""Read GitHub main without running incoming code or touching live trees."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request

HOME = Path.home()
BASE = HOME / '.config/aura-watch'
STATE = BASE / 'versions.json'
APPS = {'erp': ('AuraERP', 'auraerp'), 'design': ('Aura Design', 'aura-design')}


def run(*args, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0',
               GIT_SSH_COMMAND='ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=12')
    return subprocess.run(args, env=env, cwd=cwd, timeout=75, check=True,
                          capture_output=True, text=True).stdout.strip()


def version(value):
    if not re.fullmatch(r'[0-9a-zA-Z.+_-]{1,64}', value):
        raise ValueError()
    return value


def remote(repo):
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        run('git', 'clone', '--bare', '--single-branch', '--depth=1', '--branch', 'main',
            f'git@github.com:hashoum360/{repo}.git', tmp)
        return run('git', 'rev-parse', 'HEAD', cwd=tmp), version(run('git', 'show', 'HEAD:VERSION', cwd=tmp))


def inspect(key, status):
    name, repo = APPS[key]
    match = re.search(r'^'+key+r' ([a-f0-9]{40}) .* link OK\nVersion: (.+)$', status, re.M)
    if not match:
        return 'local-error', '⚠️ '+name+' تعذّر فحص النسخة المحلية'
    old, label = match.groups()
    try:
        label = version(label)
        head, latest = remote(repo)
    except Exception:
        return 'check-error', '⚠️ '+name+' تعذّر التحقق من الإصدار عبر GitHub'
    if head == old:
        return 'ok', f'✅ {name} {label} مطابق لـ main'
    return old+'-'+head, f'🔎 {name} تغيّر main\nالمحلي {label} ({old[:10]})\nGitHub {latest} ({head[:10]})\nراجع aura-update check قبل التثبيت'


def send(message):
    cfg = json.loads((BASE/'telegram.json').read_text())
    body = urllib.parse.urlencode(dict(chat_id=cfg['chat'], text=message)).encode()
    with urllib.request.urlopen('https://api.telegram.org/bot'+cfg['token']+'/sendMessage',
                                body, timeout=15) as reply:
        if not json.load(reply)['ok']:
            raise RuntimeError()


def check(notify):
    try:
        status = run(HOME/'.local/bin/aura-update', 'status')
    except Exception:
        status = ''
    previous = json.loads(STATE.read_text()) if notify and STATE.exists() else {}
    current, alerts = {}, []
    for key in APPS:
        code, line = inspect(key, status)
        print(line, flush=True)
        current[key] = code
        if previous.get(key, 'ok') != code:
            alerts.append(line)
    if notify:
        if alerts:
            send('Aura Watch\n'+'\n'.join(alerts))
        with tempfile.NamedTemporaryFile(mode='w', dir=BASE, delete=False) as f:
            json.dump(current, f)
        os.replace(f.name, STATE)
    return int(any(x.endswith('error') for x in current.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--notify', action='store_true')
    try:
        raise SystemExit(check(parser.parse_args().notify))
    except Exception:
        raise SystemExit('Check Aura Watch pairing and local state permissions')
