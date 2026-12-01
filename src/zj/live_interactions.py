"""Reset existing usage counters without clearing mood or special NPC state."""
import struct
from npc_reader import npc_instances
from ui_locator import dictionary_refs

def records(r,npc):
    state=r.reference(npc,'<NpcInteractionRuntime>k__BackingField')
    if not state:return []
    collection=r.reference(state,'<ActionUsageRecords>k__BackingField')
    if not collection or not r.integer(collection,'_count'):return []
    rows=dictionary_refs(r,collection)
    if any(row['class']!='NpcInteractionActionUsageRecord' for row in rows):raise RuntimeError('NPC互动使用记录类型变更')
    return rows

def reset(session):
    r=session.reader;changed=0
    for row in npc_instances(r):
        npc=int(row['object'],16)
        for record in records(r,npc):
            obj=record['object'];before=r.integer(obj,'<UsedCount>k__BackingField')
            if before<=0:continue
            r.objects['npc']=npc;r.objects['npc_usage_record']=obj
            session.npc_eid=row['eid'];session.npc_usage_key=record['key']
            session.invoke('npc_usage_record','set_UsedCount',[8],[struct.pack('<i',0)])
            if r.integer(obj,'<UsedCount>k__BackingField')!=0:raise RuntimeError('NPC互动次数清除未确认')
            changed+=1
    spar=r.reference(r.objects['player'],'spar_monthly_count')
    if spar and r.integer(spar,'_count'):
        r.objects['spar_usage']=spar;session.invoke('spar_usage','Clear',[],[]);changed+=1
    return {'changed_records':changed,'verified':True,'scope':'usage counters and monthly spar count only; entry requirements remain enforced'}
