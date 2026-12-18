from pathlib import Path
import sys
sys.path.insert(0,str(Path.home()/'.config/aura-backup'))
import aura_vault as vault

if __name__ == '__main__':
    vault.rest('cloud','check')
    vault.rest('cloud','forget','--dry-run','--tag',vault.tag,'--host','aura-mint',
               '--group-by','host,tags','--keep-daily','30','--keep-weekly','8',
               '--keep-monthly','12','--keep-yearly','3')
    print('review-cloud OK')
