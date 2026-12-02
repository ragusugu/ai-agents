"""Fixed local Docker execution. No host code fallback or automatic image pull."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

from model import DeskError


class Sandbox:
    OUTPUT_BYTES=65536

    def __init__(self,work,image,*,event=lambda *a,**k:None):
        configured=Path(work)
        if configured.is_symlink() or configured.is_junction():raise DeskError('Sandbox work path cannot be a link.')
        self.work=configured.resolve();self.work.mkdir(parents=True,exist_ok=True)
        self.image=image;self.event=event
        self.endpoint='npipe:////./pipe/docker_engine' if os.name=='nt' else 'unix:///var/run/docker.sock'
        self.executable=shutil.which('docker')

    def base(self):
        if not self.executable:raise DeskError('Real sandbox unavailable: install/start a local Linux Docker engine; no host fallback.')
        return [self.executable,'--host',self.endpoint]

    def environment(self):
        # Never inherit provider credentials, Docker remote/context overrides or proxies.
        return {k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP','COMSPEC') if k in os.environ}

    def control(self,*argv):
        result=subprocess.run(self.base()+list(argv),capture_output=True,text=True,timeout=15,
            env=self.environment(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:raise DeskError('Local Docker preflight/control failed; no fallback.')
        return result.stdout.strip()

    def preflight(self):
        if not isinstance(self.image,str) or not re.fullmatch('sha256:[0-9a-f]{64}',self.image):
            raise DeskError('Sandbox requires an operator-approved locally installed Python image content ID (sha256:...).')
        if self.control('info','--format','{{.OSType}}')!='linux':
            raise DeskError('Sandbox requires a Linux container engine.')
        if self.control('image','inspect',self.image,'--format','{{.Id}}')!=self.image:
            raise DeskError('Approved local image identity mismatch.')

    def command(self,name):
        if not re.fullmatch('desk-c10-[0-9a-f]{32}',name):raise DeskError('Invalid owned container identity.')
        if ',' in str(self.work):raise DeskError('Work path cannot contain Docker mount separators.')
        return self.base()+['run','--interactive','--rm','--pull','never','--name',name,'--network','none',
            '--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--user','65534:65534','--pids-limit','32','--memory','192m','--cpus','1',
            '--tmpfs','/tmp:rw,noexec,nosuid,size=33554432','--mount',
            'type=bind,source='+str(self.work)+',target=/work','--workdir','/work',
            '--env','HOME=/tmp','--entrypoint','python',self.image,'-I','-B','-']

    def remove(self,name):
        if not re.fullmatch('desk-c10-[0-9a-f]{32}',name):raise DeskError('Refusing cleanup of foreign container.')
        self.control('rm','--force',name)

    def reap(self,name):
        if not re.fullmatch('desk-c10-[0-9a-f]{32}',name):raise DeskError('Refusing cleanup of foreign container.')
        found=self.control('ps','--all','--filter','name=^/'+name+'$','--format','{{.Names}}')
        if found:
            if found!=name:raise DeskError('Container cleanup identity mismatch.')
            self.remove(name)
        self.event('sandbox_recovered',container=name,removed=bool(found))

    def execute(self,code,*,seconds=15):
        if not isinstance(code,str) or len(code.encode())>16384 or not 1<=seconds<=30:
            raise DeskError('Sandbox code/time limit rejected.')
        self.preflight()
        for path in [self.work,*self.work.rglob('*')]:
            if path.is_symlink() or path.is_junction():raise DeskError('Work directory contains a link; inspect before execution.')
        name='desk-c10-'+uuid.uuid4().hex
        self.event('sandbox_started',container=name,image=self.image)
        output=self.work.parent/(name+'.stdout');error=self.work.parent/(name+'.stderr')
        code_file=self.work.parent/(name+'.py')
        code_file.write_text(code,encoding='utf-8')
        reason=None;cleanup=None;start=time.monotonic()
        with output.open('xb') as stdout,error.open('xb') as stderr,code_file.open('rb') as source:
            process=subprocess.Popen(self.command(name),stdin=source,stdout=stdout,stderr=stderr,
                env=self.environment(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                while process.poll() is None:
                    if time.monotonic()-start>seconds:reason='sandbox_timeout'
                    if output.stat().st_size+error.stat().st_size>self.OUTPUT_BYTES:reason='sandbox_output_limit'
                    paths=list(self.work.rglob('*'))
                    if len(paths)>1024 or sum(p.lstat().st_size for p in paths if p.is_file() and not p.is_symlink())>10_000_000:
                        reason='sandbox_work_limit'
                    if reason:break
                    time.sleep(0.025)
            finally:
                if process.poll() is None:
                    try:self.remove(name);cleanup='owned_container_removed'
                    except (DeskError,subprocess.SubprocessError):cleanup='cleanup_failed_inspect_container'
                    process.kill();process.wait(timeout=5)
                else:cleanup='docker_run_exited_with_rm'
        combined=output.stat().st_size+error.stat().st_size
        if combined>self.OUTPUT_BYTES:reason='sandbox_output_limit'
        result={'ok':not reason and process.returncode==0,'exit_code':process.returncode,
            'stdout':output.read_bytes()[:self.OUTPUT_BYTES].decode('utf-8',errors='replace'),
            'stderr':error.read_bytes()[:self.OUTPUT_BYTES].decode('utf-8',errors='replace'),
            'reason':reason,'cleanup':cleanup,'container':name,'network':'none','work_mount':'/work',
            'elapsed_s':time.monotonic()-start}
        self.event('sandbox_finished',**result)
        if cleanup=='cleanup_failed_inspect_container':raise DeskError('Sandbox cleanup unconfirmed; inspect owned container before resume.')
        return result
