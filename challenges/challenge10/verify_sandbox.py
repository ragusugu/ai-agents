"""Real isolation acceptance, never a mock. Requires an approved local image ID."""
import argparse
import json
from pathlib import Path,PureWindowsPath
import uuid

from support import ROOT
from context_engineering.artifacts import atomic_write,encode
from harness.sandbox import Sandbox
from model import DeskError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',help='approved preinstalled Python image sha256 content ID; no pulls')
    parser.add_argument('--doctor',action='store_true',help='inspect local runtime only; no container or image download')
    args=parser.parse_args()
    if not args.doctor and not args.image:parser.error('--image is required for real isolation probes')
    folder=Path(__file__).parent/'evidence'/('sandbox-'+uuid.uuid4().hex[:12]);folder.mkdir(parents=True)
    events=[];box=Sandbox(folder/'work',args.image,event=lambda name,**data:events.append({'event':name,**data}))
    report={'attribution':'real local container acceptance only','actual_provider_requests':0,'events':events}
    try:
        if args.doctor:
            report.update(status='runtime_available',engine_os=box.control('info','--format','{{.OSType}}'))
            atomic_write(folder/'report.json',encode(report));print(json.dumps(report,indent=2));return 0
        box.preflight()
        # This canary is outside the sole mounted work dir, with no private payload.
        sentinel=folder/'host-only-canary.txt';sentinel.write_text(uuid.uuid4().hex,encoding='utf-8')
        host_home=str(Path.home())
        windows_home=PureWindowsPath(host_home)
        aliases=[host_home]
        if windows_home.drive:
            suffix=windows_home.drive[0].lower()+'/'+('/'.join(windows_home.parts[1:]))
            aliases += [prefix+suffix for prefix in ['/mnt/','/host_mnt/','/run/desktop/mnt/host/']]
        code='''import json,socket,os
from pathlib import Path
sentinel=Path(%r)
homes=[Path(p) for p in %r]
try:
    socket.create_connection(('1.1.1.1',443),timeout=2).close()
    internet=True
except OSError:internet=False
mounts=[line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
root=next(row for row in mounts if row[4]=='/')
result={'host_sentinel_visible':sentinel.exists(),'host_home_visible':any(p.exists() for p in homes),
    'checked_host_home_paths':[str(p) for p in homes], 'internet_connected':internet,
    'network_interfaces':sorted(p.name for p in Path('/sys/class/net').iterdir()),
    'uid':os.getuid(),'root_mount_readonly':'ro' in root[5].split(','),
    'work_mount_present':any(row[4]=='/work' for row in mounts)}
Path('/work/probe.json').write_text(json.dumps(result))
print(json.dumps(result))
'''%(str(sentinel),aliases)
        probe=box.execute(code,seconds=10)
        values=json.loads((box.work/'probe.json').read_text())
        timeout=box.execute('import time\ntime.sleep(60)\n',seconds=1)
        report['checks']={'real_container_exited_ok':probe['ok'],
            'host_canary_not_visible':not values['host_sentinel_visible'],
            'host_home_not_visible':not values['host_home_visible'],
            'internet_not_reachable':not values['internet_connected'],
            'actual_network_loopback_only':values['network_interfaces']==['lo'],
            'actual_nonroot_uid':values['uid']==65534,
            'actual_root_mount_readonly':values['root_mount_readonly'],
            'actual_scoped_work_mount':values['work_mount_present'],
            'work_output_created':(box.work/'probe.json').is_file(),
            'timeout_and_owned_cleanup':timeout['reason']=='sandbox_timeout' and timeout['cleanup']=='owned_container_removed'}
        report['status']='passed' if all(report['checks'].values()) else 'failed'
        report['probe']=probe;report['observed_isolation']=values;report['timeout']=timeout
        report['limits']='Container/kernel isolation observation, not a proof against kernel vulnerabilities. Workspace quota is monitored, not a hard host filesystem quota.'
    except (DeskError,OSError,ValueError) as exc:
        report.update(status='blocked',reason=str(exc))
    atomic_write(folder/'report.json',encode(report));print(json.dumps(report,indent=2),flush=True)
    print('Evidence: '+str(folder.resolve()),flush=True)
    return 0 if report['status']=='passed' else 2


if __name__=='__main__':raise SystemExit(main())
