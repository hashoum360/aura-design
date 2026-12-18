"""Root-owned system unit. Export health flags only."""
import json
import subprocess
from pathlib import Path

def assess(data, rc):
    if rc < 0 or rc & 7:
        raise ValueError(f'smartctl incomplete reading, exit status {rc}')
    if data.get('model_name','').strip() != 'CT480BX500SSD1':
        raise ValueError('SSD model missing or different from CT480BX500SSD1')
    attrs = {a['id']: a['raw']['value'] for a in data['ata_smart_attributes']['table']}
    temp = data.get('temperature',{}).get('current')
    if temp is None and 194 in attrs:
        temp = attrs[194] & 255
    if temp is None:
        raise ValueError('SSD temperature unavailable')
    return {'health': data['smart_status']['passed'] is True and not (rc & 56),
            'media': all(attrs[i] == 0 for i in (5, 187, 197, 198)),
            'temperature': 0 <= temp < 65}

def probe():
    disk = subprocess.check_output(['/usr/bin/lsblk','-ndo','PKNAME',
        subprocess.check_output(['/usr/bin/findmnt','-no','SOURCE','/'],text=True).strip()],text=True).strip()
    if not disk.startswith('sd') or not disk.isalpha():
        raise ValueError('Expected direct SATA root partition')
    p = subprocess.run(['/usr/sbin/smartctl','-j','-i','-H','-A','/dev/'+disk],
                       capture_output=True, timeout=25)
    return assess(json.loads(p.stdout), p.returncode)

if __name__ == '__main__':
    result = probe()
    out = Path('/run/aura-ssd/status')
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps(result))
    tmp.chmod(0o644)
    tmp.replace(out)
