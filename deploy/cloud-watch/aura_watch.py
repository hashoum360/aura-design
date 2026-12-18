"""Read-only Aura checks. Telegram is opt-in via private pairing."""
import datetime as dt
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

base = Path.home()/'.config/aura-watch'
secret = base/'telegram.json'
state = base/'state.json'
disk = '/media/hesham/New Volume1'
jobs = {'hourly': 2, 'metabase': 27, 'cloud': 28,
        'test-cloud': 192, 'review-cloud': 800}


def write(path, data):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def cmd(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, text=True, timeout=6).strip()


def safe(fn, default=False):
    try:
        return fn()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, http.client.HTTPException):
        return default


def active(name, user=True):
    return cmd('systemctl', *(['--user'] if user else []), 'is-active', name) == 'active'


def app(unit, port, path):
    if not active(unit, unit == 'metabase'):
        return False
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
    try:
        conn.request('GET', path)
        r = conn.getresponse()
        if port == 3000:
            return r.status == 200 and json.loads(r.read(4096)).get('status') == 'ok'
        if port == 5050 and r.status == 400:
            return r.read(100) == b'Use the private Tailscale HTTPS address'
        return r.status in (200, 302, 303)
    finally:
        conn.close()


def job_ok(name):
    unit = 'aura-vault-' + name
    if not active(unit+'.timer'):
        return False
    status = cmd('systemctl','--user','show',unit+'.service','-p','ActiveState','--value')
    if status in ('failed','activating','deactivating'):
        return None if status != 'failed' else False
    msg = cmd('journalctl','--user','-u',unit+'.service','--since',
              f'{jobs[name]} hours ago','--no-pager','-o','cat','-n','1','--grep=^'+name+' OK$')
    return msg == name+' OK'


def cpu():
    vals = list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return [sum(vals),vals[3]+vals[4]]


retired = {'الهارد الثاني', 'مساحة HDD', 'نسخ وفحص hdd', 'نسخ وفحص test-hdd', 'نسخ وفحص review'}
smart_labels = {'health':'SMART SSD', 'media':'سلامة قطاعات SSD', 'temperature':'حرارة SSD أقل من 65°'}

def ssd_checks(path=Path('/run/aura-ssd/status')):
    checks = dict.fromkeys(smart_labels.values())
    try:
        if not 0 <= time.time()-path.stat().st_mtime < 2400:
            raise ValueError()
        data = json.loads(path.read_text())
        if not isinstance(data,dict) or not all(type(data.get(k)) is bool for k in smart_labels):
            raise ValueError()
        checks.update({label:data[key] for key,label in smart_labels.items()})
        checks['قراءة SMART'] = True
    except (OSError, ValueError):
        checks['قراءة SMART'] = False
    return checks

def collect(old):
    checks = {'AuraERP':safe(lambda:app('aura-erp',8000,'/login')),
              'Aura Design':safe(lambda:app('aura-design',5050,'/')),
              'Tailscale':safe(lambda:json.loads(cmd('tailscale','status','--json'))['BackendState']=='Running')}
    checks['Metabase'] = (None if safe(lambda:cmd('systemctl','--user','show',
        'aura-vault-metabase.service','-p','ActiveState','--value')) == 'activating'
        else safe(lambda:app('metabase',3000,'/api/health')))
    for name in jobs:
        checks['نسخ وفحص '+name] = safe(lambda:job_ok(name))
    checks.update(ssd_checks())
    mem = dict((line.split(':')[0],int(line.split()[1])) for line in Path('/proc/meminfo').read_text().splitlines())
    ram = 100*(1-mem['MemAvailable']/mem['MemTotal'])
    current = cpu()
    prev = old.get('cpu')
    if not prev or current[0] <= prev[0]:
        time.sleep(1)
        prev,current = current,cpu()
    load = 100*(1-(current[1]-prev[1])/max(1,current[0]-prev[0]))
    checks.update({'CPU':load<90,'RAM':ram<90})
    metrics = [f'CPU {load:.0f}%  RAM {ram:.0f}%']
    usage = safe(lambda:shutil.disk_usage('/'))
    checks['مساحة SSD'] = bool(usage and usage.free > usage.total*.1)
    if usage:
        metrics.append(f'SSD {100*(1-usage.free/usage.total):.0f}%')
    metrics.append('HDD خارج الخدمة مؤقتًا')
    return checks,current,'  '.join(metrics)


def evaluate(checks, old, now):
    alarms = set(old.get('alarms',[])) - retired
    counts = {}
    for label, ok in checks.items():
        if ok is None:
            continue
        if ok:
            alarms.discard(label)
        else:
            counts[label] = old.get('counts',{}).get(label,0)+1
            limit = 3 if label in ('CPU','RAM') else 1 if label.startswith('نسخ') or label in smart_labels.values() else 2
            if counts[label] >= limit:
                alarms.add(label)
    return dict(counts=counts,alarms=sorted(alarms),day=old.get('day',''),time=now.timestamp())


def telegram(token, method, **params):
    try:
        url = 'https://api.telegram.org/bot'+token+'/'+method
        with urllib.request.urlopen(url, urllib.parse.urlencode(params).encode(), timeout=12) as r:
            data = json.load(r)
        if data['ok']:
            return data['result']
    except Exception:
        pass
    raise RuntimeError('Telegram unavailable. Check network, token and private chat.') from None


def pair():
    if not sys.stdin.isatty():
        raise SystemExit('Use a private terminal')
    token = getpass.getpass('BotFather token: ').strip()
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+',token):
        raise SystemExit('Invalid token')
    bot = telegram(token,'getMe')['username']
    code = secrets.token_hex(6)
    input(f'Send {code} privately to @{bot}, then press Enter: ')
    for update in reversed(telegram(token,'getUpdates',limit=100)):
        m = update.get('message',{})
        if m.get('text') == code and m['chat']['type']=='private':
            chat = m['chat']['id']
            telegram(token,'sendMessage',chat_id=chat,text='✅ Aura · تم ربط التنبيهات')
            write(secret,json.dumps(dict(token=token,chat=chat)))
            print('Telegram connected')
            return
    raise SystemExit('Pairing code not found. Use a dedicated bot and run pair again.')


def monitor(report=False):
    now = dt.datetime.now()
    old = json.loads(state.read_text()) if state.exists() else {}
    if now.timestamp()-old.get('time',0)>300:
        old.pop('cpu',None)
        old.pop('counts',None)
    checks,sample,metrics = collect(old)
    new = evaluate(checks,old,now)
    new['cpu'] = sample
    summary = 'Aura · '+now.strftime('%Y-%m-%d %H:%M')+'\n'+metrics+'\n'+'\n'.join(
        {True:'✅ ',False:'⚠️ ',None:'⏳ '}[val]+key for key,val in checks.items())
    print(summary,flush=True)
    if report:
        return
    previous = set(old.get('sent',[])) - retired
    current = set(new['alarms'])
    lines = ['⚠️ تعذّر التحقق أو فشل · '+x for x in sorted(current-previous)]
    lines += ['✅ عاد للعمل · '+x for x in sorted(previous-current)]
    today = now.date().isoformat()
    if secret.exists():
        if now.hour>=9 and new['day']!=today:
            lines.append(summary)
        if lines:
            new['sent']=sorted(previous)
            write(state,json.dumps(new))
            conf = json.loads(secret.read_text())
            telegram(conf['token'],'sendMessage',chat_id=conf['chat'],text='Aura\n'+'\n'.join(lines))
            if now.hour>=9:
                new['day']=today
        new['sent']=sorted(current)
    write(state,json.dumps(new))


def install():
    units = Path.home()/'.config/systemd/user'
    units.mkdir(parents=True,exist_ok=True)
    write(base/'aura_watch.py',Path(__file__).read_text())
    write(units/'aura-watch.service','''[Unit]
Description=Aura monitoring
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/.config/aura-watch/aura_watch.py run
NoNewPrivileges=yes
UMask=0077
TimeoutStartSec=110
''')
    write(units/'aura-watch.timer','''[Unit]
Description=Check Aura every two minutes
[Timer]
OnStartupSec=30s
OnUnitActiveSec=2min
AccuracySec=5s
[Install]
WantedBy=timers.target
''')
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    subprocess.run(['systemctl','--user','enable','--now','aura-watch.timer'],check=True)
    monitor(True)


if __name__=='__main__':
    os.umask(0o077)
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    actions = {'install':install,'pair':pair,'report':lambda:monitor(True),'run':monitor,
               'unpair':lambda:secret.unlink(missing_ok=True)}
    if os.geteuid()==0 or len(sys.argv)!=2 or sys.argv[1] not in actions:
        raise SystemExit('Run without sudo: install | report | pair | unpair | run')
    actions[sys.argv[1]]()
