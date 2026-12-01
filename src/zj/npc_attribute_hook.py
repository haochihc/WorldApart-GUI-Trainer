"""Runtime-only overrides, bound to NPC instance + full UUID, never PlayerModel."""
import struct,math
from persistent_transport import birth
from revision_hooks import STATES,install
from combat_switches import Code
from npc_details import ATTRS,PERCENT,combat,total,table,integer
from live_npcs import bind
from catalog import Catalog

def stub(control,original,world_offset=360):
    b=Code();b.add(b'\x9c\x50\x41\x52\x41\x53')
    b.add(b'\x48\x85\xc9');b.branch(b'\x0f\x84','original')
    b.add(b'\x4c\x8b\x59\x10\x4d\x85\xdb');b.branch(b'\x0f\x84','original')
    b.add(b'\x48\xb8'+struct.pack('<Q',control)+b'\x80\x38\x01');b.branch(b'\x0f\x85','original')
    b.add(b'\x4d\x8b\x13\x4c\x3b\x50\x20');b.branch(b'\x0f\x85','original')
    b.add(b'\x4d\x8b\x93'+struct.pack('<i',world_offset)+b'\x4c\x3b\x50\x18');b.branch(b'\x0f\x85','original')
    b.add(b'\x4c\x8b\x50\x08\x4d\x85\xd2');b.branch(b'\x0f\x84','original')
    b.label('loop');b.add(b'\x49\x83\x3a\x00');b.branch(b'\x0f\x84','original')
    b.add(b'\x4d\x39\x1a');b.branch(b'\x0f\x85','next')
    b.add(b'\x41\x39\x52\x10');b.branch(b'\x0f\x85','next')
    b.add(b'\x49\x8b\x43\x10\x49\x3b\x42\x08');b.branch(b'\x0f\x85','original')
    b.add(b'\x48\x85\xc0');b.branch(b'\x0f\x84','original')
    b.add(b'\x83\x78\x10\x24');b.branch(b'\x0f\x85','original')
    for offset in range(0,72,8):
        b.add(b'\x4c\x8b\x58'+bytes([20+offset])+b'\x4d\x3b\x5a'+bytes([24+offset]));b.branch(b'\x0f\x85','original')
    b.add(b'\xf3\x41\x0f\x10\x42\x14\x48\xb8'+struct.pack('<Q',control)+b'\xf0\x48\xff\x40\x10\x41\x5b\x41\x5a\x58\x9d\xc3')
    b.label('next');b.add(b'\x49\x83\xc2\x60');b.branch(b'\xe9','loop')
    b.label('original');b.add(b'\x41\x5b\x41\x5a\x58\x9d');tail=len(b.data);b.add(original)
    return b.finish(),tail

def overrides(s,eid):
    state=STATES.get((s.pid,birth(s.process),'attribute'))
    return dict(state.get('values',{}).get(eid,{})) if state and state.get('world')==s.reader.objects['world'] else {}

def validate(parameters):
    from npc_details import validate_eid
    if not isinstance(parameters,dict) or set(parameters)!={'npc_eid','attribute_id','value'}:raise ValueError('NPC属性请求字段不符')
    validate_eid({'npc_eid':parameters['npc_eid']})
    a=parameters['attribute_id'];v=parameters['value']
    if type(a) is not int or a not in ATTRS:raise ValueError('不支持该NPC属性')
    if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=999999999):raise ValueError('NPC属性必须为有限非负数')
    if a in (111,113,114) and v is not None and v>100:raise ValueError('该百分比属性上限100%')

def apply(s,parameters):
    validate(parameters);eid=parameters['npc_eid'];row=bind(s,eid);r=s.reader;p=s.process
    cfg=table(Catalog(),'tbnpcbasecfg').get(row['config_id'],{})
    if not cfg.get('combatPropShowRuleId'):raise ValueError('当前角色缺少可修改的战斗属性')
    a=parameters['attribute_id'];v=parameters['value'];v=struct.unpack('<f',struct.pack('<f',v/(100 if a in PERCENT else 1)))[0] if v is not None else None
    with combat(s) as model:
        if not model:raise ValueError('当前角色没有战斗属性')
        before=total(s,model,a)
    world_offset=r.field(r.objects['npc'],'<GameWorld>k__BackingField')['offset']
    state=install(s,'attribute',lambda control,original:stub(control,original,world_offset))
    if state.get('world')!=r.objects['world']:state['values']={};state['records']={};state['world']=r.objects['world']
    vals={k:dict(x) for k,x in state['values'].items()};vals.setdefault(eid,{})
    if v is None:vals[eid].pop(a,None)
    else:vals[eid][a]=v
    obj=r.objects['npc'];eidptr=p.pointer(obj+16);raw=p.read(eidptr+20,72)
    if r.string(eidptr)!=eid or r.reference(obj,'<GameWorld>k__BackingField')!=r.objects['world']:raise RuntimeError('NPC身份或存档归属变更')
    records=dict(state['records']);records[eid]=(obj,eidptr,raw)
    data=bytearray()
    for key,attrs in vals.items():
        owner,guid,guidraw=records[key]
        for attr,value in attrs.items():data+=struct.pack('<QQif',owner,guid,attr,value)+guidraw
    if len(data)>96*256:raise ValueError('NPC属性调整数量超过256条')
    data+=bytes(96);buffer=p.allocate(len(data));p.write_bridge_buffer(buffer,bytes(data))
    # Immutable table snapshots are retained for readers already executing.
    if r._resolve()['world']!=r.objects['world']:raise RuntimeError('存档切换，修改已取消')
    bind(s,eid);p.write_bridge_buffer(state['control'],b'\x00');p.write_bridge_buffer(state['control']+24,struct.pack('<QQ',r.objects['world'],p.pointer(obj)))
    p.write_bridge_buffer(state['control']+8,struct.pack('<Q',buffer));p.write_bridge_buffer(state['control'],b'\x01')
    state['values']=vals;state['records']=records
    with combat(s) as model:after=total(s,model,a)
    return {'npc_eid':eid,'before':before,'after':after,'verified':math.isclose(after,v,abs_tol=1e-5,rel_tol=1e-5) if v is not None else True,'scope':'runtime override; not written to game save'}
