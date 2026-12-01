"""Enumerate existing save NPC instances; configuration IDs are not instance IDs."""
import struct,json,pathlib,uuid
from catalog import Catalog,localize

def npc_instances(r,brief=False):
    p=r.process;world=r.objects['world']
    collection=r.reference(world,'<NpcModels>k__BackingField','ConcurrentDictionary`2')
    tables=r.reference(collection,'_tables');buckets=r.reference(tables,'_buckets')
    size=p.pointer(buckets+24)
    if not 0<=size<=100000:raise RuntimeError('NPC bucket bounds mismatch')
    ec=p.pointer(p.pointer(buckets)+r._getter_offset('il2cpp_class_get_element_class'));fs=r.fields(ec)
    expected={'_key':(16,17),'_value':(24,18),'_next':(32,21),'_hashcode':(40,8)}
    if r.class_name(ec)!='Node' or any((fs[k]['offset'],fs[k]['type_code'])!=v for k,v in expected.items()):
        raise RuntimeError('NPC node layout changed')
    counters=r.reference(tables,'_countPerLock');count_size=p.pointer(counters+24)
    if not 0<count_size<=10000:raise RuntimeError('NPC lock-counter bounds mismatch')
    before=p.read(counters+32,count_size*4);expected_count=sum(struct.unpack('<'+'i'*count_size,before))
    if not 0<=expected_count<=20000:raise RuntimeError('NPC count invalid')
    heads=struct.unpack('<'+'Q'*size,p.read(buckets+32,size*8)) if size else []
    cat=Catalog();cfg={x['id']:x for x in cat.table('tbnpcbasecfg')};rows=[];seen=set();eids=set()
    for node in heads:
        while node:
            if node in seen or len(seen)>20000:raise RuntimeError('NPC linked buckets changed or contain a cycle')
            seen.add(node)
            if p.pointer(node)!=ec:raise RuntimeError('Unexpected NPC node class')
            key=p.pointer(node+fs['_key']['offset'])
            if not key or r.object_name(key)!='String':raise RuntimeError('NPC entity key is not a string-backed ID')
            eid=r.string(key)
            if str(uuid.UUID(eid))!=eid:raise RuntimeError('NPC entity ID is not a canonical UUID')
            obj=r.reference(node,'_value','NpcModel')
            if not obj or eid in eids:raise RuntimeError('NPC instance is missing or duplicated')
            ef=r.field(obj,'<eid>k__BackingField')
            if ef['type_code']!=17 or ef['offset']!=16 or r.string(p.pointer(obj+ef['offset']))!=eid:
                raise RuntimeError('NPC dictionary key does not match entity ID')
            eids.add(eid)
            cf=r.field(obj,'<NpcCfgId>k__BackingField')
            if cf['type_code']!=17:raise RuntimeError('NPC config ID type changed')
            config_id=struct.unpack('<i',p.read(obj+cf['offset'],4))[0];config=cfg.get(config_id)
            row={'eid':eid,'config_id':config_id,'name':localize(config['npcName']) if config else None,
                         'title':localize(config['npcTitle']) if config else None,
                         'intimacy':r.integer(obj,'<Intimacy>k__BackingField') if not brief else None,
                         'max_intimacy':r.integer(obj,'<MaxIntimacy>k__BackingField') if not brief else None,
                         'object':hex(obj),'configured_name_available':config is not None}
            if brief:
                from npc_details import realm
                row={'eid':eid,'name':row['name'],**realm(r,obj,config or {},cat)}
            rows.append(row)
            node=r.reference(node,'_next')
    if r.reference(collection,'_tables')!=tables or p.read(counters+32,count_size*4)!=before or len(rows)!=expected_count:
        raise RuntimeError('NPC registry changed during read; refresh')
    if r._resolve()['world']!=world:raise RuntimeError('Loaded save changed during NPC read')
    return sorted(rows,key=lambda x:x['eid'])
