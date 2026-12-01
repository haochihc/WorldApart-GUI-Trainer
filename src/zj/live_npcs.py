"""Bind a specific live NPC entity, never a shared NPC configuration row."""
import struct
from npc_reader import npc_instances

def bind(session,eid):
    rows=[x for x in npc_instances(session.reader) if x['eid']==eid]
    if len(rows)!=1:raise ValueError('NPC entity is absent from the loaded save')
    session.reader.objects['npc']=int(rows[0]['object'],16)
    session.npc_eid=eid
    return rows[0]

def read(session,feature,parameters):
    bind(session,parameters['npc_eid'])
    prop={'npc.intimacy':'Intimacy','npc.max_intimacy':'MaxIntimacy'}[feature]
    return session.number('npc','get_'+prop)

def apply(session,feature,parameters):
    if feature in ('npc.add_skill','npc.remove_skill'):return modify_skill(session,feature,parameters)
    value=parameters['value']
    if type(value) is not int or not 0<=value<=2147483647:raise ValueError('NPC intimacy must be a nonnegative Int32 integer')
    before=read(session,feature,parameters)
    prop={'npc.intimacy':'Intimacy','npc.max_intimacy':'MaxIntimacy'}[feature]
    session.invoke('npc','set_'+prop,[8],[struct.pack('<i',value)])
    after=session.number('npc','get_'+prop)
    return {'feature':feature,'npc_eid':session.npc_eid,'before':before,'after':after,'verified':after==value,
            'scope':'live saved field; dialogue and quest thresholds not automatically triggered'}

def guided_list(session,kind):
    from catalog import Catalog
    if kind not in ('心法','功法'):raise ValueError('Skill kind must be 心法 or 功法')
    prop='GuidedCorePassiveIds' if kind=='心法' else 'GuidedArcaneSkillIds'
    obj=session.reader.reference(session.reader.objects['npc'],'<'+prop+'>k__BackingField')
    if not obj:raise RuntimeError('NPC guided skill collection is not initialized')
    r=session.reader;p=session.process;size=r.integer(obj,'_size');version=r.integer(obj,'_version')
    array=r.reference(obj,'_items')
    if not 0<=size<=10000 or size>p.pointer(array+24):raise RuntimeError('NPC guided skill bounds invalid')
    ec=p.pointer(p.pointer(array)+r._getter_offset('il2cpp_class_get_element_class'))
    fields=[x for x in r.fields(ec).values() if not x['static']]
    if len(fields)!=1 or fields[0]['offset']!=16 or fields[0]['type_code']!=8:
        raise RuntimeError('NPC skill identifier layout changed')
    values=list(struct.unpack('<'+'i'*size,p.read(array+32,size*4))) if size else []
    if r.integer(obj,'_version')!=version:raise RuntimeError('NPC skill list changed while reading')
    return obj,values

def modify_skill(session,feature,parameters):
    from catalog import Catalog
    bind(session,parameters['npc_eid']);kind=parameters['kind'];value=parameters['skill_id']
    table='tbpassiveskill' if kind=='心法' else 'tbskill'
    if value not in {x['id'] for x in Catalog().table(table)}:raise ValueError('Skill ID does not exist for this kind')
    from npc_details import protected,skill_catalog
    locked,_=protected(session)
    if value in locked[kind]:raise ValueError('天生 / 成长功法已锁定，禁止增加覆盖或删除')
    if feature=='npc.add_skill' and (kind,value) not in {(x['kind'],x['id']) for x in skill_catalog()}:raise ValueError('只支持已实装且有书籍的指导功法')
    session.invoke('npc','EnsureGuidedSkillState',[],[])
    obj,before=guided_list(session,kind)
    if feature=='npc.add_skill':
        name='LearnGuidedCorePassive' if kind=='心法' else 'LearnGuidedArcaneSkill'
        if value not in before:session.invoke('npc',name,[17],[struct.pack('<i',value)],2)
    elif value in before:
        session.reader.objects['npc_skills']=obj;session.npc_skill_kind=kind
        session.invoke('npc_skills','Remove',[17],[struct.pack('<i',value)],2)
    _,after=guided_list(session,kind)
    return {'feature':feature,'npc_eid':session.npc_eid,'before':before,'after':after,
            'verified':(value in after) if feature=='npc.add_skill' else (value not in after),
            'scope':'NPC guided skills; removal does not remove baseline or growth-granted skills'}
