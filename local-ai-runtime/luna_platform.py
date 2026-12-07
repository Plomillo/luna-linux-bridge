#!/usr/bin/env python3
"""Portable Qwen4 lifecycle adapter: systemd, Windows service, or owned process."""
from __future__ import annotations
import json, os, re, shlex, shutil, signal, subprocess, tempfile, time
from pathlib import Path

NativePath=type(Path())

class ModelLifecycle:
    def __init__(self, state: Path, service_name='luna-model-qwen4.service'):
        self.state=NativePath(state); self.service_name=service_name
        self.pid_file=self.state/'qwen4.pid'; self.log_file=self.state/'qwen4-server.log'; self._process=None
        if os.name=='nt':
            if os.environ.get('LUNA_QWEN4_WINDOWS_SERVICE') and shutil.which('sc.exe'):
                self.mode='windows-service'; self.service_name=os.environ['LUNA_QWEN4_WINDOWS_SERVICE']
            else:
                self.mode='unconfigured'
        elif shutil.which('systemctl') and os.environ.get('XDG_RUNTIME_DIR'):
            self.mode='systemd-user'
        elif os.environ.get('LUNA_QWEN4_COMMAND'):
            self.mode='process'
        else:
            self.mode='unconfigured'

    def _systemd(self,*args,timeout=330):
        return subprocess.run(['systemctl','--user',*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,env=os.environ.copy())

    def _pid(self):
        try:
            if self.pid_file.is_symlink(): return None
            value=json.loads(self.pid_file.read_text(encoding='utf-8'))
            pid=int(value['pid']); argv=value.get('argv')
            if pid<=1 or not isinstance(argv,list) or not argv or not all(isinstance(x,str) for x in argv): return None
            os.kill(pid,0)
            proc=Path(f'/proc/{pid}')
            if proc.is_dir():
                stat=proc.joinpath('stat').read_text(encoding='ascii')
                match=re.match(r'^\d+ \(.*\) (\S)',stat)
                if not match or match.group(1)=='Z': return None
                actual=[x.decode('utf-8','replace') for x in proc.joinpath('cmdline').read_bytes().split(b'\0') if x]
                if not actual or os.path.basename(actual[0]) != os.path.basename(argv[0]) or actual[1:] != argv[1:]:
                    return None
            elif os.name!='nt':
                return None
            return pid
        except (OSError,ValueError,KeyError,TypeError,json.JSONDecodeError): return None

    def is_active(self):
        if self.mode=='systemd-user': return self._systemd('is-active','--quiet',self.service_name,timeout=5).returncode==0
        if self.mode=='windows-service':
            p=subprocess.run(['sc.exe','query',self.service_name],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=5)
            return p.returncode==0 and 'RUNNING' in p.stdout
        if self.mode=='process': return self._pid() is not None
        return False

    def start(self):
        if self.mode=='systemd-user':
            p=self._systemd('start',self.service_name)
            return p.returncode,p.stdout
        if self.mode=='windows-service':
            p=subprocess.run(['sc.exe','start',self.service_name],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
            return p.returncode,p.stdout
        if self.mode=='process':
            if self.is_active(): return 0,'Qwen4 process already active'
            command=os.environ.get('LUNA_QWEN4_COMMAND','').strip()
            if not command: return 78,'LUNA_QWEN4_COMMAND is required for standalone process mode'
            argv=shlex.split(command,posix=os.name!='nt')
            if not argv: return 64,'empty LUNA_QWEN4_COMMAND'
            self.state.mkdir(parents=True,exist_ok=True,mode=0o700)
            log=self.log_file.open('ab',buffering=0)
            kwargs={'stdin':subprocess.DEVNULL,'stdout':log,'stderr':subprocess.STDOUT,'cwd':str(Path.home())}
            if os.name=='nt': kwargs['creationflags']=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'DETACHED_PROCESS',0)
            else: kwargs['start_new_session']=True
            try:
                proc=subprocess.Popen(argv,**kwargs)
                self._process=proc
            finally:
                log.close()
            payload=json.dumps({'pid':proc.pid,'argv':argv,'command_sha256':__import__('hashlib').sha256(command.encode()).hexdigest()},sort_keys=True).encode()
            fd,tmp=tempfile.mkstemp(prefix='.qwen4-pid-',dir=self.state)
            try:
                os.fchmod(fd,0o600)
                with os.fdopen(fd,'wb') as stream:
                    stream.write(payload); stream.flush(); os.fsync(stream.fileno())
                os.replace(tmp,self.pid_file)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
            return 0,f'Qwen4 process started pid={proc.pid}'
        return 78,'No Qwen4 lifecycle backend. Configure LUNA_QWEN4_COMMAND or a native service manager.'

    def stop(self):
        if self.mode=='systemd-user':
            p=self._systemd('stop',self.service_name,timeout=40); return p.returncode,p.stdout
        if self.mode=='windows-service':
            p=subprocess.run(['sc.exe','stop',self.service_name],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=40)
            return p.returncode,p.stdout
        if self.mode=='process':
            pid=self._pid()
            if pid is None: return 0,'Qwen4 process already stopped'
            os.kill(pid,signal.SIGTERM)
            if self._process is not None and self._process.pid==pid:
                try: self._process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    if self._pid()==pid:
                        try: os.kill(pid,signal.SIGKILL)
                        except OSError: pass
                    self._process.wait(timeout=5)
                self._process=None
            else:
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    if self._pid() is None: break
                    time.sleep(.2)
                else:
                    if self._pid()==pid:
                        try: os.kill(pid,signal.SIGKILL)
                        except OSError: pass
            try:
                if self.pid_file.is_file() and not self.pid_file.is_symlink():
                    stored=json.loads(self.pid_file.read_text(encoding='utf-8'))
                    if int(stored.get('pid',-1))==pid: self.pid_file.unlink()
            except (OSError,ValueError,TypeError,json.JSONDecodeError): pass
            return 0,f'Qwen4 process stopped pid={pid}'
        return 78,'No Qwen4 lifecycle backend configured'

[executed on device: LOUKSNA (b883ca18-5e51-4e0b-bc7b-ef8847c76dee)]