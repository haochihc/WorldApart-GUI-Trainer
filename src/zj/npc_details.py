"""On-demand NPC data; query temporary models while rooted on the game thread."""
import struct,uuid,contextlib,re,math
from catalog import Catalog,localize
from live_npcs import bind,guided_list
from persistent_transport import call

ATTRS={4:'生命上限',22:'灵力上限',2:'攻击',3:'防御',21:'速度',111:'暴击率',112:'暴击伤害',113:'抗暴',114:'暴伤减免'}
PERCENT={111,112,113,114}
def clean(value):return re.sub(r'<[^>]+>','',localize(value))

def growth_enumerator_name(name):
    # Compiler numbering is unstable; method signatures and item layout are
    # still checked by growth_artifacts before reading the bounded iterator.
    return bool(re.fullmatch(r'<EnumerateGrowthUnionIds>d__\d+`1',name))
def table(cat,name):return {x['id']:x for x in cat.table(name)}
def integer(r,obj,name,default=None):
    f=r.fields(r.process.pointer(obj)).get(name)
    if not f:return default
    if f['type_code'] not in (8,17):raise RuntimeError('NPC integer layout changed: '+name)
    return struct.unpack('<i',r.process.read(obj+f['offset'],4))[0]
def realm(r,obj,cfg,cat):
    layer=integer(r,obj,'<_dynamicPropRealm>k__BackingField',-1)
    if layer<0:
        state=r.reference(obj,'<CultivationState>k__BackingField')
        layer=integer(r,state,'<CurrentLayerId>k__BackingField',0) if state else cfg.get('propLayerId',0)
    data=table(cat,'tbcultivatelayer').get(layer,{})
    phase=table(cat,'tbcultivatephase').get(data.get('phase'),{})
    rid=phase.get('realm',0)
    name=localize(table(cat,'tbcultivaterealm').get(rid,{}).get('realm_name')) or '凡人'
    return {'layer_id':layer,'realm_id':rid,'realm':name,'realm_detail':(localize(phase.get('phase_name'))+' '+str(data.get('layer',0))+'层') if rid else '凡人'}

def checked_method(s,obj,name,codes,result_code,byref=()):
    p=s.process;m=p.call('il2cpp_class_get_method_from_name',p.pointer(obj),name,len(codes))[0]
    if not m or p.call('il2cpp_method_get_param_count',m)[0]!=len(codes):raise RuntimeError('NPC query signature changed')
    if p.call('il2cpp_method_get_flags',m,bytes(4))[0]&16:raise RuntimeError('Expected instance NPC query')
    for i,code in enumerate(codes):
        t=p.call('il2cpp_method_get_param',m,i)[0]
        if p.call('il2cpp_type_get_type',t)[0]!=code or bool(p.call('il2cpp_type_is_byref',t)[0])!=(i in byref):raise RuntimeError('NPC query parameter layout changed')
        if code==21:
            cl=p.call('il2cpp_class_from_il2cpp_type',t)[0]
            fields=s.reader.fields(cl)
            if p.call('il2cpp_class_value_size',cl,bytes(4))[0]!=8 or {(x['offset'],x['type_code']) for x in fields.values() if not x['static']}!={(16,2),(20,17)}:raise RuntimeError('NPC nullable layer layout changed')
    if p.call('il2cpp_type_get_type',p.call('il2cpp_method_get_return_type',m)[0])[0]!=result_code:raise RuntimeError('NPC query return changed')
    return m

@contextlib.contextmanager
def combat(s):
    r=s.reader;p=s.process;obj=r.objects['npc']
    m=checked_method(s,obj,'TryBuildCombatModel',[21,18],2,(1,))
    result=call(p,s.user,s.window,m,obj,[bytes(8),bytes(8)],True,'<?',root=True,root_argument=1)
    h=result['root_handle']
    try:
        model=p.call('il2cpp_gchandle_get_target',h)[0] if h else 0
        if result['value'] and not model:raise RuntimeError('NPC combat query produced no rooted model')
        if model and (r.object_name(model)!='CombatModel' or r.reference(model,'<entity>k__BackingField')!=obj):raise RuntimeError('NPC combat owner mismatch')
        yield model
    finally:
        if h:p.call('il2cpp_gchandle_free',h)

def total(s,model,attr):
    m=checked_method(s,model,'GetTotalAttr',[17],12)
    return call(s.process,s.user,s.window,m,model,[struct.pack('<i',attr)],True,'<f')['value']

@contextlib.contextmanager
def reference_query(s,obj,name,code):
    result=call(s.process,s.user,s.window,checked_method(s,obj,name,[],code),obj,[],root=True);h=result['root_handle']
    try:
        if not h and int(result['returned_object'],16):raise RuntimeError('NPC引用查询没有取得GC句柄')
        yield s.process.call('il2cpp_gchandle_get_target',h)[0] if h else 0
    finally:
        if h:s.process.call('il2cpp_gchandle_free',h)

def owned(s):
    p=s.process;r=s.reader;obj=r.objects['npc'];m=checked_method(s,obj,'GetOwnedSkills',[],21)
    result=call(p,s.user,s.window,m,obj,[],root=True);h=result['root_handle']
    if not h:raise RuntimeError('NPC owned skill query was not rooted')
    try:
        lis=p.call('il2cpp_gchandle_get_target',h)[0]
        if r.object_name(lis)!='List`1':raise RuntimeError('NPC skills collection changed')
        size=r.integer(lis,'_size');a=r.reference(lis,'_items')
        if not 0<=size<=4096 or size>p.pointer(a+24):raise RuntimeError('NPC skills bounds invalid')
        ec=p.pointer(p.pointer(a)+r._getter_offset('il2cpp_class_get_element_class'));fs=r.fields(ec)
        if r.class_name(ec)!='NpcOwnedSkillInfo' or any((fs[k]['offset'],fs[k]['type_code'])!=pair for k,pair in {'<SkillId>k__BackingField':(16,8),'<Kind>k__BackingField':(20,17)}.items()):raise RuntimeError('NPC owned skill record layout changed')
        raw=p.read(a+32,size*8);rows=[]
        for i in range(size):
            sid,kind=struct.unpack_from('<ii',raw,i*8)
            if kind not in (0,1):raise RuntimeError('NPC skill kind changed')
            rows.append((sid,'心法' if kind==0 else '功法'))
        return rows
    finally:p.call('il2cpp_gchandle_free',h)

def growth_artifacts(s):
    p=s.process;r=s.reader;obj=r.objects['npc'];handles=[]
    def rooted(method,target):
        result=call(p,s.user,s.window,method,target,[],root=True);h=result['root_handle']
        if not h:raise RuntimeError('NPC artifact query produced no rooted enumerable')
        handles.append(h);return p.call('il2cpp_gchandle_get_target',h)[0]
    def method(target,suffix,return_code):
        k=p.pointer(target);it=bytes(8);found=[]
        for _ in range(100):
            m,it=p.call('il2cpp_class_get_methods',k,it)
            if not m:break
            name=p.cstring(p.call('il2cpp_method_get_name',m)[0])
            if name==suffix or name.endswith('.'+suffix):
                if p.call('il2cpp_method_get_param_count',m)[0]:continue
                rt=p.call('il2cpp_method_get_return_type',m)[0]
                if p.call('il2cpp_type_get_type',rt)[0]!=return_code:continue
                if return_code==17:
                    cl=p.call('il2cpp_class_from_il2cpp_type',rt)[0]
                    if r.class_name(cl)!='TbItemId' or p.call('il2cpp_class_value_size',cl,bytes(4))[0]!=4:raise RuntimeError('NPC artifact item ID layout changed')
                found.append(m)
        if len(found)!=1:raise RuntimeError('NPC artifact iterator signature changed: '+suffix)
        return found[0]
    try:
        enum=rooted(checked_method(s,obj,'EnumerateGrowthArtifactItemIds',[],21),obj)
        if not growth_enumerator_name(r.object_name(enum)):raise RuntimeError('NPC artifact enumeration class changed: '+r.object_name(enum))
        iterator=rooted(method(enum,'GetEnumerator',21),enum)
        move=method(iterator,'MoveNext',2);current=method(iterator,'get_Current',17);ids=[]
        for _ in range(256):
            if not call(p,s.user,s.window,move,iterator,[],True,'<?')['value']:return ids
            ids.append(call(p,s.user,s.window,current,iterator,[],True,'<i')['value'])
        raise RuntimeError('NPC artifact enumeration exceeded bounds')
    finally:
        for h in reversed(handles):p.call('il2cpp_gchandle_free',h)

def protected(s,cfg=None,cat=None):
    cat=cat or Catalog();r=s.reader;cfg=cfg or table(cat,'tbnpcbasecfg').get(integer(r,r.objects['npc'],'<NpcCfgId>k__BackingField'),{})
    result={'心法':set(),'功法':set()}
    # Protect every growth interval, including future grants and overlaps.
    growth=table(cat,'tbnpcgrowrule').get(cfg.get('npcGrowRuleId'),{})
    for interval in growth.get('intervalList',[]):
        result['心法'].update(interval.get('skillList',[]));result['功法'].update(interval.get('arcaneList',[]))
    for key,kind in (('skillList','心法'),('arcaneList','功法')):result[kind].update(cfg.get(key,[]))
    guided={}
    for kind in result:
        prop='GuidedCorePassiveIds' if kind=='心法' else 'GuidedArcaneSkillIds'
        ptr=r.reference(r.objects['npc'],'<'+prop+'>k__BackingField')
        guided[kind]=set(guided_list(s,kind)[1]) if ptr else set()
    for sid,kind in owned(s):
        if sid not in guided[kind]:result[kind].add(sid)
    return result,guided

def skill_catalog(cat=None):
    cat=cat or Catalog();rows=[]
    for kind,tb in (('心法','tbpassiveskill'),('功法','tbskill')):
        for x in cat.table(tb):
            # Only book-backed arts that exist as implemented inventory content.
            item=cat.items.get(x.get('item_id'))
            if not item or cat.item(item['id'])['ea_placeholder']:continue
            rows.append({'id':x['id'],'kind':kind,'name':clean(x['name']),'description':clean(x.get('des',item.get('itemDesc')))})
    return rows

def details(s,eid):
    row=bind(s,eid);r=s.reader;p=s.process;obj=r.objects['npc'];cat=Catalog();cfg=table(cat,'tbnpcbasecfg').get(row['config_id'],{})
    result={'eid':eid,'name':row['name'],'title':row['title'],'intimacy':integer(r,obj,'<Intimacy>k__BackingField'),**realm(r,obj,cfg,cat)}
    result['age']=s.number('npc','get_ActualAge')
    result['gender']={1:'男',2:'女'}.get(cfg.get('gender'),'未知')
    race=integer(r,obj,'<_dynamicPropRace>k__BackingField',-1);race=cfg.get('propRace') if race<0 else race
    result['race']=localize(table(cat,'tbnpcrace').get(race,{}).get('raceName'))
    sect=cfg.get('propSect',0);f=r.fields(p.pointer(obj)).get('<_dynamicPropSect>k__BackingField')
    if f:
        raw=p.read(obj+f['offset'],8)
        if raw[0]:sect=struct.unpack_from('<i',raw,4)[0]
    result['sect']=localize(table(cat,'tbsect').get(sect,{}).get('sectName')) or '散修'
    personality=integer(r,obj,'<_dynamicPropPersonality>k__BackingField',-1)
    result['personality']=localize(table(cat,'tbnpcpersonality').get(personality,{}).get('personalityName')) if personality>=0 else cfg.get('PersonalityDesc','')
    result['evil']=integer(r,obj,'<_dynamicPropEvil>k__BackingField',-1)
    if result['evil']<0:result['evil']=cfg.get('propEvil')
    ids=[]
    with reference_query(s,obj,'get_PropInterestItemTypeList',21) as interest:
        if interest:
            n=r.integer(interest,'_size');a=r.reference(interest,'_items');version=r.integer(interest,'_version')
            if not 0<=n<=256 or n>p.pointer(a+24):raise RuntimeError('NPC兴趣列表边界不符')
            ec=p.pointer(p.pointer(a)+r._getter_offset('il2cpp_class_get_element_class'))
            if {(x['offset'],x['type_code']) for x in r.fields(ec).values() if not x['static']}!={(16,8)}:raise RuntimeError('NPC兴趣ID结构改变')
            ids=list(struct.unpack('<'+'i'*n,p.read(a+32,n*4))) if n else []
            if r.integer(interest,'_version')!=version:raise RuntimeError('NPC兴趣在读取时发生改变')
    result['interests']='、'.join(localize(cat.types.get(i,{}).get('typeName')) for i in ids)
    bio=r.reference(obj,'<_dynamicPropPlot>k__BackingField');result['biography']=clean(r.string(bio) if bio else cfg.get('propPlot'))
    result['attributes']=[];result['attributes_message']='当前角色缺少可显示的战斗属性'
    if cfg.get('combatPropShowRuleId'):
        with combat(s) as model:
            if model:
                from npc_attribute_hook import overrides
                edited=overrides(s,eid)
                result['attributes']=[{'id':a,'name':name,'value':total(s,model,a)*(100 if a in PERCENT else 1),'percent':a in PERCENT,'modified':a in edited} for a,name in ATTRS.items()]
                result['attributes_message']='NPC属性调整在修改器运行期间生效；关闭修改器恢复游戏计算值。'
    locked,guided=protected(s,cfg,cat);rows=[]
    catalogs={'心法':table(cat,'tbpassiveskill'),'功法':table(cat,'tbskill')}
    for sid,kind in owned(s):
        data=catalogs[kind].get(sid,{})
        lock=sid in locked[kind];rows.append({'id':sid,'kind':kind,'name':clean(data.get('name')) or str(sid),'description':clean(data.get('des')),'source':'天生 / 成长' if lock else '指导','locked':lock})
    result['skills']=rows
    bag=r.reference(obj,'<Bag>k__BackingField');result['artifacts']=[{**x,'source':'背包'} for x in r.inventory(bag) if x.get('runtime_class')=='ArtifactBagItem'] if bag else []
    for item_id in growth_artifacts(s):
        if item_id not in {x['item_id'] for x in result['artifacts']}:
            info=cat.item(item_id);result['artifacts'].append({'item_id':item_id,'name':info['name'],'description':info['description'],'uid':None,'is_equipped':None,'source':'成长装备'})
    if r._resolve()['world']!=r.objects['world']:raise RuntimeError('读取期间存档已切换，请重新读取')
    bind(s,eid)
    return result

def validate_eid(parameters):
    if not isinstance(parameters,dict) or set(parameters)!={'npc_eid'} or not isinstance(parameters['npc_eid'],str) or str(uuid.UUID(parameters['npc_eid']))!=parameters['npc_eid']:raise ValueError('NPC必须通过当前存档唯一UUID定位')
