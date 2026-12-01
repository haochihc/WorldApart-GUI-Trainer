"""Reversible one-byte returns on the two logical world-time advance routes.

Addresses are resolved anew from IL2CPP. Original code must match the installed
fingerprinted binary. Rendering time and Unity time scale are unaffected.
"""
import ctypes as c,struct,pathlib
from ctypes import wintypes as w
from persistent_transport import birth

PATCHES={}

def disk_bytes(p,address,size):
    module=next(x for x in p.modules if pathlib.Path(x['path']).name.lower()=='gameassembly.dll')
    data=pathlib.Path(module['path']).read_bytes();rva=address-module['base']
    pe=struct.unpack_from('<I',data,60)[0];ns=struct.unpack_from('<H',data,pe+6)[0]
    sections=pe+24+struct.unpack_from('<H',data,pe+20)[0]
    for index in range(ns):
        _,virtual_size,virtual_address,raw_size,raw_address,*_=struct.unpack_from('<8sIIIIIIHHI',data,sections+index*40)
        if virtual_address<=rva and rva+size<=virtual_address+raw_size:
            return data[raw_address+rva-virtual_address:raw_address+rva-virtual_address+size]
    raise RuntimeError('Time method is outside the game binary')

def write_byte(p,address,data):
    if len(data)!=1:raise ValueError('Time patch must be one byte')
    k=p.k;k.VirtualProtectEx.argtypes=[w.HANDLE,c.c_void_p,c.c_size_t,w.DWORD,c.POINTER(w.DWORD)]
    k.VirtualProtectEx.restype=w.BOOL;old=w.DWORD()
    if not k.VirtualProtectEx(p.handle,address,1,0x40,c.byref(old)):raise c.WinError(c.get_last_error())
    try:p.write_bridge_buffer(address,data)
    finally:
        previous=w.DWORD()
        if not k.VirtualProtectEx(p.handle,address,1,old.value,c.byref(previous)):raise c.WinError(c.get_last_error())
    if p.read(address,1)!=data:raise RuntimeError('Time patch readback failed')

def configure(session,enabled):
    import json
    p=session.process;r=session.reader;identity=(p.pid,birth(p))
    report=json.loads((pathlib.Path(__file__).parent/'runtime_probe.json').read_text(encoding='utf8'))
    if report['pid']!=p.pid or report['metadata_sha256']!=r.fingerprint:raise RuntimeError('Time metadata is stale')
    klass=int(next(x for x in report['classes'] if x['name']=='Game.GameTimeManager' and x['found'])['address'],16)
    routes=[]
    for name,count in [('UpdateCurGameTimeUnit',1),('UpdateCurGameTimeDay',2)]:
        method,_=p.call('il2cpp_class_get_method_from_name',klass,name,count)
        if not method:raise RuntimeError('World-time route is missing')
        rt,_=p.call('il2cpp_method_get_return_type',method);code,_=p.call('il2cpp_type_get_type',rt)
        if code!=1:raise RuntimeError('Time method no longer returns void')
        address=p.pointer(method);key=identity+(address,);saved=PATCHES.get(key)
        expected=saved['original'] if saved else disk_bytes(p,address,32)
        current=p.read(address,32)
        if current!=expected and (not saved or current!=b'\xc3'+expected[1:]):
            raise RuntimeError('Time code differs from the supported game; another modification may be active')
        routes.append((key,address,expected))
    changed=[]
    try:
        for key,address,original in routes:
            prior=p.read(address,1);write_byte(p,address,b'\xc3' if enabled else original[:1])
            changed.append((address,prior))
            if enabled:PATCHES[key]={'original':original}
            else:PATCHES.pop(key,None)
    except Exception:
        for address,prior in reversed(changed):write_byte(p,address,prior)
        raise
    return {'feature':'basic.freeze_world_time','enabled':enabled,'verified':True,
            'scope':'two logical time advance entrypoints; rendering speed remains controlled separately'}

def close_all():
    from native import Process
    for key in list(PATCHES):
        pid,created,address=key;p=None
        try:
            p=Process(pid,invoke=True)
            if birth(p)==created and p.read(address,32)==b'\xc3'+PATCHES[key]['original'][1:]:
                write_byte(p,address,PATCHES[key]['original'][:1])
        except OSError:pass
        finally:
            if p:p.close()
            PATCHES.pop(key,None)

import atexit
atexit.register(close_all)
