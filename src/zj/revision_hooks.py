"""Two build-bound hooks with a checked relocated final RIP byte comparison."""
import pathlib,json,struct
from combat_switches import jump,FrozenThreads,write_code
from live_time import disk_bytes
from persistent_transport import birth
STATES={}

def relocated(original,address):
    tail=jump(address+len(original))
    # Build 26559738 entry prologues no longer end in a RIP-relative byte compare.
    # When no such instruction is present there is nothing to fix up.
    if original[-7:-5]!=b'\x80\x3d' or original[-1]!=0:
        return original+tail
    target=address+len(original)+struct.unpack('<i',original[-5:-1])[0]
    return original[:-7]+b'\x50\x48\xb8'+struct.pack('<Q',target)+b'\x80\x38\x00\x58'+tail

def install(s,kind,factory):
    p=s.process;key=(p.pid,birth(p),kind)
    if key in STATES:return STATES[key]
    from runtime_probe import require_fixed_patch_build
    require_fixed_patch_build(pathlib.Path(__file__).parent,p.pid)
    manifest=json.loads((pathlib.Path(__file__).parent/'npc_hooks.json').read_text(encoding='utf8'))
    if s.reader.fingerprint!=manifest['metadata_sha256']:raise RuntimeError('NPC hook build mismatch')
    route=manifest[kind];module=next(x for x in p.modules if pathlib.Path(x['path']).name.lower()=='gameassembly.dll')
    address=module['base']+route['rva'];original=bytes.fromhex(route['prefix'])
    if p.read(address,len(original))!=original or disk_bytes(p,address,len(original))!=original:raise RuntimeError('游戏接口被其他修改器占用或版本不符')
    allocation=p.allocate(8192);control=allocation+4096;p.write_bridge_buffer(control,bytes(64))
    code,tail=factory(control,relocated(original,address));p.write_bridge_buffer(allocation,code)
    state={'address':address,'original':original,'patch':jump(allocation)+b'\x90'*(len(original)-14),'allocation':allocation,'control':control,'trampoline':allocation+tail,'route':route}
    with FrozenThreads(p) as frozen:
        frozen.relocate(address,len(original),state['trampoline'],route['boundaries'])
        try:write_code(p,address,state['patch'])
        except Exception:write_code(p,address,original);raise
    STATES[key]=state
    return state

def close_all():
    from native import Process
    for key,state in list(STATES.items()):
        p=None
        try:
            p=Process(key[0],invoke=True)
            if birth(p)!=key[1]:continue
            p.write_bridge_buffer(state['control'],bytes(1))
            with FrozenThreads(p):
                current=p.read(state['address'],len(state['original']))
                if current==state['patch']:write_code(p,state['address'],state['original'])
                elif current!=state['original']:raise RuntimeError('NPC hook was changed externally')
        except OSError:
            from discovery import process_candidates
            if key[0] in process_candidates():raise
        finally:
            if p:p.close()
        STATES.pop(key,None)

def gift_stub(control,original):
    from combat_switches import Code
    b=Code();b.add(b'\x9c\x50\x41\x83\xf8\x01');b.branch(b'\x0f\x85','original')
    b.add(b'\x85\xd2');b.branch(b'\x0f\x8e','original')
    b.add(b'\x48\xb8'+struct.pack('<Q',control)+b'\x80\x38\x01');b.branch(b'\x0f\x85','original')
    b.add(b'\xba'+struct.pack('<i',999)+b'\xf0\x48\xff\x40\x10')
    b.label('original');b.add(b'\x58\x9d');tail=len(b.data);b.add(original)
    return b.finish(),tail

def configure_gift(s,enabled):
    if type(enabled) is not bool:raise ValueError('Invalid gift switch')
    key=(s.pid,birth(s.process),'gift');state=STATES.get(key)
    if enabled and state is None:state=install(s,'gift',gift_stub)
    if state:
        s.process.write_bridge_buffer(state['control'],bytes([enabled]))
        if s.process.read(state['control'],1)!=bytes([enabled]):raise RuntimeError('送礼开关读回失败')
    return {'feature':'basic.gift_max_intimacy','enabled':enabled,'verified':True,'scope':'only positive GIFT action delta=999; native caps/events retained'}
