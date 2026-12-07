"""Endpoint-bound private terminal state; Windows tokens use user-bound DPAPI."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import urlsplit
from model import DeskError


def endpoint(value):
    u=urlsplit(value)
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in {'','/'} or (
        u.scheme!='https' and not(u.scheme=='http' and u.hostname in {'localhost','127.0.0.1','::1'})):
        raise DeskError('Use the HTTPS Desk service origin, or an explicit loopback development endpoint.')
    return value.rstrip('/')


def dpapi(raw,entropy,*,decrypt=False):
    class Blob(ctypes.Structure):_fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    buffer=ctypes.create_string_buffer(raw);extra=ctypes.create_string_buffer(entropy)
    source=Blob(len(raw),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)))
    scope=Blob(len(entropy),ctypes.cast(extra,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True)
    function=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    function.restype=wintypes.BOOL
    if not function(ctypes.byref(source),None,ctypes.byref(scope),None,None,1,ctypes.byref(target)):
        raise DeskError('Private sign-in state could not be unlocked for this Windows user/endpoint.')
    try:return ctypes.string_at(target.data,target.size)
    finally:
        kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.LocalFree.argtypes=[ctypes.c_void_p]
        kernel.LocalFree.restype=ctypes.c_void_p;kernel.LocalFree(target.data)


class PrivateState:
    def __init__(self,origin,directory=None):
        self.endpoint=endpoint(origin)
        self.directory=Path(directory or Path(__file__).resolve().parents[2]/'.desk/client').absolute()
        self.path=self.directory/(hashlib.sha256(self.endpoint.encode()).hexdigest()+'.private')
    def safe(self):
        if any(p.is_symlink() or p.is_junction() for p in (self.directory,self.path)):
            raise DeskError('Client state cannot use a linked path.')
    def load(self):
        self.safe()
        if not self.path.exists():return {'version':1,'endpoint':self.endpoint}
        try:
            raw=self.path.read_bytes()
            if len(raw)>2_000_000:raise ValueError()
            if os.name=='nt':
                if not raw.startswith(b'DESKDPAPI1\0'):raise ValueError()
                raw=dpapi(raw[11:],self.endpoint.encode(),decrypt=True)
            else:
                if self.path.stat().st_mode&0o077:raise DeskError('Client sign-in state must be readable only by its owner.')
            value=json.loads(raw)
            if value.get('version')!=1 or value.get('endpoint')!=self.endpoint:raise ValueError()
            return value
        except (ValueError,UnicodeError,OSError) as exc:raise DeskError('Private client state is invalid; explicitly run desk service logout, then sign in again.') from exc
    def save(self,value):
        self.safe();self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        value={**value,'version':1,'endpoint':self.endpoint}
        raw=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
        if len(raw)>1_500_000:raise DeskError('Client state byte limit exceeded.')
        if os.name=='nt':raw=b'DESKDPAPI1\0'+dpapi(raw,self.endpoint.encode())
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory,prefix='.private-',delete=False) as stream:
                temporary=Path(stream.name)
                if os.name!='nt':os.chmod(temporary,0o600)
                stream.write(raw);stream.flush();os.fsync(stream.fileno())
            # Windows scanners can briefly hold a just-read destination. Retry
            # only publishing these already-encrypted bytes, never auth, model
            # requests, admission or an effect. Failed publication preserves
            # the previous file and the caller's pending request identity.
            for attempt in range(5):
                try:os.replace(temporary,self.path);break
                except PermissionError as exc:
                    if getattr(exc,'winerror',None) not in (5,32,33) or attempt==4:raise
                    time.sleep(.025*(2**attempt))
        except OSError as exc:raise DeskError('Could not persist private client state; previous state preserved.') from exc
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)
    def logout(self):
        self.safe();self.path.unlink(missing_ok=True)
