"""Fingerprint-bound incoming-damage and enemy-effect hooks.

No player/NPC saved attributes are changed. Entry prologues contain no relative
instructions; suspended instruction pointers are moved to equivalent originals.
Stub allocations are retained after unhooking to protect in-flight executions.
"""
import struct,pathlib,json,ctypes as c
from ctypes import wintypes as w
from persistent_transport import birth
from live_time import disk_bytes
STATES={}

def jump(address):return b'\xff\x25\0\0\0\0'+struct.pack('<Q',address)

class Code:
    def __init__(self):self.data=bytearray();self.labels={};self.branches=[]
    def add(self,data):self.data+=data
    def label(self,name):self.labels[name]=len(self.data)
    def branch(self,opcode,label):self.add(opcode);self.branches.append((len(self.data),label));self.add(b'\0'*4)
    def finish(self):
        for pos,label in self.branches:struct.pack_into('<i',self.data,pos,self.labels[label]-pos-4)
        return bytes(self.data)

def stub(kind,control,original,address,team_offset):
    b=Code();b.add(b'\x9c\x50') # flags and rax
    # TeamId offset is a runtime class-layout fact; it moves between game builds.
    team_rax=b'\x83\xb8'+struct.pack('<I',team_offset)+b'\x01'
    team_rcx=b'\x83\xb9'+struct.pack('<I',team_offset)+b'\x01'
    if kind=='damage':
        b.add(b'\x81\xfa'+struct.pack('<I',1001));b.branch(b'\x0f\x85','original')
        b.add(b'\x48\x85\xc9');b.branch(b'\x0f\x84','original')
        b.add(b'\x48\x8b\x41\x18\x48\x85\xc0');b.branch(b'\x0f\x84','original')
        b.add(team_rax);b.branch(b'\x0f\x85','outgoing')
        b.add(b'\x48\xb8'+struct.pack('<Q',control)+b'\x80\x38\x01');b.branch(b'\x0f\x85','original')
        b.add(b'\x0f\x57\xdb\x48\xff\x40\x10');b.branch(b'\xe9','original') # xmm3=0
        b.label('outgoing');b.add(b'\x48\x8b\x41\x10\x48\x85\xc0');b.branch(b'\x0f\x84','original')
        b.add(team_rax);b.branch(b'\x0f\x85','original')
        b.add(b'\x48\xb8'+struct.pack('<Q',control)+b'\x80\x78\x01\x01');b.branch(b'\x0f\x85','original')
        b.add(b'\x48\xff\x40\x18\xb8'+struct.pack('<f',9999999.)+b'\x66\x0f\x6e\xd8')
    elif kind=='debuff':
        b.add(b'\x48\x85\xc9');b.branch(b'\x0f\x84','original')
        b.add(team_rcx);b.branch(b'\x0f\x85','original')
        b.add(b'\x48\xb8'+struct.pack('<Q',control)+b'\x80\x38\x01');b.branch(b'\x0f\x85','original')
        b.add(b'\x48\x85\xd2');b.branch(b'\x0f\x84','original')
        b.add(b'\x48\x8b\x42\x20\x48\x85\xc0');b.branch(b'\x0f\x84','original') # spec.Source
        b.add(team_rax);b.branch(b'\x0f\x84','original')
        b.add(b'\x4d\x85\xc0');b.branch(b'\x0f\x84','original')
        b.add(b'\x41\xc7\x00\0\0\0\0\x58\x9d\xb8\x01\0\0\0\xc3')
    else:raise ValueError('Unsupported combat hook')
    b.label('original');b.add(b'\x58\x9d');tail=len(b.data);b.add(original);b.add(jump(address+len(original)))
    return b.finish(),tail

class FrozenThreads:
    def __init__(self,p):self.p=p;self.handles=[]
    def __enter__(self):
        class Entry(c.Structure):_fields_=[('size',w.DWORD),('usage',w.DWORD),('tid',w.DWORD),('pid',w.DWORD),('base',w.LONG),('delta',w.LONG),('flags',w.DWORD)]
        k=self.p.k
        for name,args,ret in [('CreateToolhelp32Snapshot',[w.DWORD,w.DWORD],w.HANDLE),('Thread32First',[w.HANDLE,c.POINTER(Entry)],w.BOOL),('Thread32Next',[w.HANDLE,c.POINTER(Entry)],w.BOOL),('OpenThread',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE),('SuspendThread',[w.HANDLE],w.DWORD),('ResumeThread',[w.HANDLE],w.DWORD),('GetThreadContext',[w.HANDLE,c.c_void_p],w.BOOL),('SetThreadContext',[w.HANDLE,c.c_void_p],w.BOOL)]:
            fn=getattr(k,name);fn.argtypes=args;fn.restype=ret
        snapshot=k.CreateToolhelp32Snapshot(4,0)
        if snapshot==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            entry=Entry();entry.size=c.sizeof(entry);more=k.Thread32First(snapshot,c.byref(entry))
            while more:
                if entry.pid==self.p.pid:
                    handle=k.OpenThread(0x5a,False,entry.tid)
                    if not handle:
                        error=c.get_last_error()
                        # A thread may exit between the snapshot and OpenThread.
                        # 87=ERROR_INVALID_PARAMETER, 5=ACCESS_DENIED, 6=INVALID_HANDLE.
                        if error in (5,6,87):continue
                        raise c.WinError(error)
                    if k.SuspendThread(handle)==0xffffffff:
                        error=c.get_last_error();k.CloseHandle(handle)
                        if error in (5,6,87):continue
                        raise c.WinError(error)
                    self.handles.append(handle)
                more=k.Thread32Next(snapshot,c.byref(entry))
            if not self.handles:raise RuntimeError('No game threads available for safe patching')
        except Exception:self.__exit__(None,None,None);raise
        finally:k.CloseHandle(snapshot)
        return self
    def relocate(self,address,size,destination,boundaries):
        k=self.p.k
        for handle in self.handles:
            buffer=c.create_string_buffer(1248);aligned=(c.addressof(buffer)+15)&~15
            c.c_uint32.from_address(aligned+48).value=0x100001 # AMD64 CONTEXT_CONTROL
            if not k.GetThreadContext(handle,aligned):raise c.WinError(c.get_last_error())
            ip=c.c_uint64.from_address(aligned+248)
            if address<=ip.value<address+size:
                offset=ip.value-address
                if offset not in boundaries:raise RuntimeError('Thread stopped at unsupported patch boundary')
                ip.value=destination+offset
                if not k.SetThreadContext(handle,aligned):raise c.WinError(c.get_last_error())
    def __exit__(self,*args):
        for handle in reversed(self.handles):self.p.k.ResumeThread(handle);self.p.k.CloseHandle(handle)
        self.handles=[]

def write_code(p,address,data):
    k=p.k;k.VirtualProtectEx.argtypes=[w.HANDLE,c.c_void_p,c.c_size_t,w.DWORD,c.POINTER(w.DWORD)];k.VirtualProtectEx.restype=w.BOOL
    old=w.DWORD()
    if not k.VirtualProtectEx(p.handle,address,len(data),0x40,c.byref(old)):raise c.WinError(c.get_last_error())
    try:p.write_bridge_buffer(address,data)
    finally:
        ignored=w.DWORD()
        if not k.VirtualProtectEx(p.handle,address,len(data),old.value,c.byref(ignored)):raise c.WinError(c.get_last_error())
    if p.read(address,len(data))!=data:raise RuntimeError('Combat code readback mismatch')

def configure(session,feature,enabled):
    if feature not in ('basic.invincible','basic.one_hit_kill') or type(enabled) is not bool:raise ValueError('Invalid combat switch')
    p=session.process;key=(p.pid,birth(p));state=STATES.get(key)
    if state is None and enabled:
        from runtime_probe import require_fixed_patch_build
        require_fixed_patch_build(pathlib.Path(__file__).parent,p.pid)
        manifest=json.loads((pathlib.Path(__file__).parent/'combat_hooks.json').read_text(encoding='utf8'))
        if manifest['metadata_sha256']!=session.reader.fingerprint:raise RuntimeError('Combat manifest does not match game')
        module=next(x for x in p.modules if pathlib.Path(x['path']).name.lower()=='gameassembly.dll')
        allocation=p.allocate(4096);control=allocation+2048;routes=[]
        p.write_bridge_buffer(control,bytes(64))
        for index,route in enumerate(manifest['routes']):
            address=module['base']+route['rva'];original=bytes.fromhex(route['prefix']);current=p.read(address,len(original))
            if current!=original or disk_bytes(p,address,len(original))!=original:raise RuntimeError('Combat entry differs from verified build or another trainer is active')
            code,tail=stub(route['kind'],control,original,address,manifest['team_field_offset']);destination=allocation+index*768
            p.write_bridge_buffer(destination,code);patch=jump(destination)+b'\x90'*(len(original)-14)
            routes.append(dict(route,address=address,original=original,patch=patch,trampoline=destination+tail))
        state={'control':control,'allocation':allocation,'routes':routes,'flags':[False,False]};STATES[key]=state
        changed=[]
        try:
            with FrozenThreads(p) as frozen:
                for route in routes:
                    frozen.relocate(route['address'],len(route['original']),route['trampoline'],route['boundaries'])
                    write_code(p,route['address'],route['patch']);changed.append(route)
        except Exception:
            # Keep inert buffers. Attempt known-original restoration under suspension.
            with FrozenThreads(p):
                for route in reversed(changed):write_code(p,route['address'],route['original'])
            STATES.pop(key,None);raise
    if state:
        index=0 if feature=='basic.invincible' else 1
        p.write_bridge_buffer(state['control']+index,bytes([enabled]));state['flags'][index]=enabled
        if p.read(state['control']+index,1)!=bytes([enabled]):raise RuntimeError('Combat switch was not confirmed')
    return {'feature':feature,'enabled':enabled,'verified':True,'scope':'hook installation/flag readback; combat outcome verification pending'}

def close_all():
    from native import Process
    for key,state in list(STATES.items()):
        p=None
        try:
            p=Process(key[0],invoke=True)
            if birth(p)!=key[1]:continue
            p.write_bridge_buffer(state['control'],bytes(2))
            with FrozenThreads(p):
                for route in state['routes']:
                    if p.read(route['address'],len(route['patch']))!=route['patch']:raise RuntimeError('Combat code changed externally; refusing to overwrite it')
                    write_code(p,route['address'],route['original'])
        except OSError:pass
        finally:
            if p:p.close()
            STATES.pop(key,None)

import atexit
atexit.register(close_all)
