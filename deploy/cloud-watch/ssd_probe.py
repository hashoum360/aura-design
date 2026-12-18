"""Root-owned system unit. Export health flags only."""
import json
import subprocess
from pathlib import Path

def assess(data, rc):
    attrs = {a['id']: a['raw']['value'] for a in data['ata_smart_attributes']['table']}
    if rc < 0 or rc & 7 or data['model_name'].strip() != 'CT480BX500SSD1':
        raise ValueError('Unexpected drive or incomplete reading')
    return {'health': data['smart_status']['passed'] is True and not (rc & 56),
            'media': all(attrs[i] == 0 for i in (5, 187, 197, 198)),
            'temperature': 0 <= data['temperature']['current'] < 65}

if __name__ == '__main__':
    disk = subprocess.check_output(['/usr/bin/lsblk','-ndo','PKNAME',
        subprocess.check_output(['/usr/bin/findmnt','-no','SOURCE','/'],text=True).strip()],text=True).strip()
    if not disk.startswith('sd') or not disk.isalpha():
        raise ValueError('Expected direct SATA root partition')
    p = subprocess.run(['/usr/sbin/smartctl','-j','-H','-A','/dev/'+disk],
                       capture_output=True, timeout=25)
    result = assess(json.loads(p.stdout), p.returncode)
    out = Path('/run/aura-ssd/status')
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps(result))
    tmp.chmod(0o644)
    tmp.replace(out)
