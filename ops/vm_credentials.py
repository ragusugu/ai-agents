"""Desktop-only VM credential store: user-bound DPAPI, no password output."""
import argparse
from pathlib import Path
import secrets
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from production.client_store import PrivateState
ORIGIN='https://sugan-desk-c15.eastus.cloudapp.azure.com'


def credentials():
    store=PrivateState(ORIGIN,ROOT/'.local-review/azure/private')
    value=store.load()
    if not value.get('password'):
        value={'username':'sugandeskops','password':secrets.token_urlsafe(36)+'Aa1!','vm':'sugandesk-vm'}
        store.save(value)
    return store,value


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--copy-password',action='store_true');args=parser.parse_args()
    store,value=credentials()
    if args.copy_password:
        if sys.platform!='win32':raise SystemExit('Password retrieval requires the Windows user that protected it.')
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command','Set-Clipboard -Value ([Console]::In.ReadToEnd())'],
            input=value['password'],text=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        print('VM password copied to this Windows user clipboard. Clear the clipboard after use.')
    else:print('Protected credential file: '+str(store.path)+'\nVM user: '+value['username']+'\nPassword is never printed.')
