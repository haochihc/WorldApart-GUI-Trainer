"""Edit existing rolled entries on one UID and recalculate equipped attributes."""
import struct,math
from ui_locator import _list_refs

def bind(session,uid):
    obj=session.reader.bag_object(uid)
    if not obj or session.reader.object_name(obj)!='ArtifactBagItem' or session.reader.integer(obj,'Uid')!=uid:
        raise ValueError('Selected UID is not a current artifact instance')
    session.reader.objects['artifact']=obj;session.artifact_uid=uid
    return obj

LIMIT=16 # Editor guard; the game's storage and renderer use dynamic lists.

def attribute_names():
    from catalog import Catalog,localize
    return {x['id']:localize(x.get('name','')) for x in Catalog().table('tbattribute')}

def details(session,uid):
    from catalog import Catalog,localize
    obj=bind(session,uid);r=session.reader;p=session.process;cat=Catalog()
    rows=entries(session,uid);custom=bool(rows)
    item_field=r.field(obj,'ItemId');item_id=struct.unpack('<i',p.read(obj+item_field['offset'],4))[0]
    preset=next((x for x in cat.table('tbpresetequipment') if x['id']==item_id),None)
    if not rows and preset:rows=[{'attribute_id':x['type'],'value':x['value']} for x in preset['base_attributes']]
    names=attribute_names();attrs=[{'attribute_id':x['attribute_id'],'name':names.get(x['attribute_id'],str(x['attribute_id'])),'value':x['value']} for x in rows]
    affixes=[];configs={x['id']:x for x in cat.table('tbalchemyartifactaffixpool')}
    collection=r.reference(obj,'<AlchemyAffixes>k__BackingField')
    for entry in _list_refs(r,collection) if collection else []:
        config_id=affix_id(r,entry)[0];f=r.field(entry,'<Value>k__BackingField')
        if f['type_code']!=12:raise RuntimeError('Passive value type changed')
        value=struct.unpack('<f',p.read(entry+f['offset'],4))[0];cfg=configs.get(config_id,{})
        affixes.append({'slot':r.integer(entry,'<SlotIndex>k__BackingField'),'id':config_id,'value':value,
                       'description':localize(cfg.get('desc','')).replace('{0}',format(value,'.5g'))})
    effects=[];collection=r.reference(obj,'<Effects>k__BackingField')
    for entry in _list_refs(r,collection) if collection else []:
        values=[]
        for prop in ('EffectType','EffectId'):
            f=r.field(entry,'<'+prop+'>k__BackingField')
            if f['type_code'] not in (8,17):raise RuntimeError('Passive effect identifier layout changed')
            values.append(struct.unpack('<i',p.read(entry+f['offset'],4))[0])
        effects.append({'type':values[0],'id':values[1]})
    return {'uid':uid,'item_id':item_id,'name':cat.item(item_id)['name'],'custom':custom,'crafted':bool(r.integer(obj,'<IsAlchemyCrafted>k__BackingField')),
            'tier':r.integer(obj,'<AlchemyTierId>k__BackingField'),'attributes':attrs,'affixes':affixes,'effects':effects,
            'instance_attributes':custom,'editor_limit':LIMIT,'preset_attribute_count':len(preset['base_attributes']) if preset else 0}

def validate_update(parameters):
    from catalog import Catalog
    if not isinstance(parameters,dict) or set(parameters)!={'uid','attributes','affixes'}:raise ValueError('法宝编辑字段不匹配')
    if type(parameters['uid']) is not int or not 1<=parameters['uid']<=9223372036854775807:raise ValueError('无效法宝UID')
    attributes=parameters['attributes'];affixes=parameters['affixes'];names=attribute_names();seen=set()
    if not isinstance(attributes,list) or not 1<=len(attributes)<=LIMIT:raise ValueError('基础属性须为1至16条')
    if not isinstance(affixes,list) or len(affixes)>LIMIT:raise ValueError('被动效果最多16条')
    def number(value):
        if type(value) not in (int,float) or not math.isfinite(value) or abs(value)>1e9:raise ValueError('数值须为有限数字，绝对值不超过十亿')
        return struct.unpack('<f',struct.pack('<f',value))[0]
    for row in attributes:
        if not isinstance(row,dict) or set(row)!={'attribute_id','value'} or type(row['attribute_id']) is not int or row['attribute_id'] not in names or row['attribute_id'] in seen:
            raise ValueError('请选择有效基础属性，不能重复')
        seen.add(row['attribute_id']);value=row['value'];number(value)
        if int(value)!=value:raise ValueError('游戏法宝基础属性为整数，请填写整数值')
        row['value']=int(value)
    configs={x['id']:x for x in Catalog().table('tbalchemyartifactaffixpool')}
    for row in affixes:
        if not isinstance(row,dict) or set(row)!={'id','value'} or type(row['id']) is not int or row['id'] not in configs:raise ValueError('无效被动效果ID')
        if any(x in configs[row['id']].get('remark','') for x in ('待程序支持','待启用')):raise ValueError('所选被动效果尚未启用')
        row['value']=number(row['value'])
    return parameters

def replace(session,parameters):
    from managed_edit import Objects
    from catalog import Catalog
    parameters=validate_update(parameters);uid=parameters['uid'];before=details(session,uid);obj=bind(session,uid);r=session.reader
    # Resolve all game setters before preparing replacement lists.
    for name,codes in [('set_AlchemyAttributes',[21]),('set_AlchemyAffixes',[21]),('set_IsAlchemyCrafted',[2])]:session.method('artifact',name,codes,1)
    session.method('combat','RecalculateArtifactAttrsAndSyncVitals',[],1);session.method('combat','NotifyArtifactAttrsChanged',[],1)
    old_attrs=r.reference(obj,'<AlchemyAttributes>k__BackingField');old_affixes=r.reference(obj,'<AlchemyAffixes>k__BackingField')
    factory=Objects(session)
    committed=False
    try:
        attrs=factory.list(old_attrs,'Game.Model.Components.ArtifactAttributeEntry',parameters['attributes'],[('AttrType',None,'attribute_id'),('Value',None,'value')])
        affixes=factory.list(old_affixes,'Game.Model.Components.ArtifactAffixEntry',[dict(x,slot=i) for i,x in enumerate(parameters['affixes'])],
                            [('SlotIndex',8,'slot'),('ConfigId',None,'id'),('Value',12,'value')])
        factory.handles.extend(session.process.call('il2cpp_gchandle_new',old,1)[0] for old in (old_attrs,old_affixes))
        committed=True
        session.invoke('artifact','set_AlchemyAttributes',[21],[struct.pack('<Q',attrs)])
        session.invoke('artifact','set_AlchemyAffixes',[21],[struct.pack('<Q',affixes)])
        # This is the game's persisted gate for instance overrides in combat.
        session.invoke('artifact','set_IsAlchemyCrafted',[2],[struct.pack('<?',True)])
        session.invoke('combat','RecalculateArtifactAttrsAndSyncVitals',[],[]);session.invoke('combat','NotifyArtifactAttrsChanged',[],[])
        after=details(session,uid)
        verified=after['attributes'] and [(x['attribute_id'],x['value']) for x in after['attributes']]==[(x['attribute_id'],x['value']) for x in parameters['attributes']]
        verified=bool(verified) and [(x['id'],x['value']) for x in after['affixes']]==[(x['id'],x['value']) for x in parameters['affixes']]
        return {'verified':verified,'uid':uid,'before':before,'after':after,'scope':'UID instance override; shared item configurations unchanged'}
    except Exception:
        from persistent_transport import CHANNELS
        broken=any(channel.broken for channel in CHANNELS.values() if channel.p.pid==session.pid)
        if committed and not broken:
            bind(session,uid)
            session.invoke('artifact','set_AlchemyAttributes',[21],[struct.pack('<Q',old_attrs)])
            session.invoke('artifact','set_AlchemyAffixes',[21],[struct.pack('<Q',old_affixes)])
            session.invoke('artifact','set_IsAlchemyCrafted',[2],[struct.pack('<?',before['crafted'])])
            session.invoke('combat','RecalculateArtifactAttrsAndSyncVitals',[],[]);session.invoke('combat','NotifyArtifactAttrsChanged',[],[])
        raise
    finally:factory.close()

def entries(session,uid):
    obj=bind(session,uid);r=session.reader;p=session.process;result=[]
    collection=r.reference(obj,'<AlchemyAttributes>k__BackingField')
    if not collection:return []
    for entry in _list_refs(r,collection):
        if r.object_name(entry)!='ArtifactAttributeEntry':raise RuntimeError('Artifact attribute entry layout changed')
        f=r.field(entry,'<AttrType>k__BackingField');v=r.field(entry,'<Value>k__BackingField')
        if f['type_code'] not in (8,17) or v['type_code'] not in (8,12):raise RuntimeError('Artifact rolled value layout changed')
        result.append({'attribute_id':struct.unpack('<i',p.read(entry+f['offset'],4))[0],
                       'value':struct.unpack('<f' if v['type_code']==12 else '<i',p.read(entry+v['offset'],4))[0],'object':entry})
    return result

def read(session,parameters):
    mapped=session.map_attribute(parameters['attribute_id'])
    rows=[x for x in entries(session,parameters['uid']) if x['attribute_id']==mapped]
    if len(rows)!=1:raise ValueError('Selected attribute must already exist in this artifact rolled attributes')
    return rows[0]['value']

def apply(session,parameters):
    uid=parameters['uid'];mapped=session.map_attribute(parameters['attribute_id'])
    rows=[x for x in entries(session,uid) if x['attribute_id']==mapped]
    if len(rows)!=1:raise ValueError('Only an existing rolled artifact attribute can be edited in this version')
    value=struct.unpack('<f',struct.pack('<f',parameters['value']))[0]
    if not math.isfinite(value):raise ValueError('Artifact attribute must be finite float32')
    row=rows[0];session.reader.objects['artifact_entry']=row['object']
    code=session.reader.field(row['object'],'<Value>k__BackingField')['type_code']
    if code==8:
        if not value.is_integer():raise ValueError('法宝基础属性只接受整数')
        value=int(value)
    session.artifact_attribute_id=mapped
    # Resolve all methods before mutating a equipped artifact.
    session.method('artifact_entry','set_Value',[code],1)
    session.method('combat','RecalculateArtifactAttrsAndSyncVitals',[],1)
    session.method('combat','NotifyArtifactAttrsChanged',[],1)
    session.invoke('artifact_entry','set_Value',[code],[struct.pack('<i' if code==8 else '<f',value)])
    session.invoke('combat','RecalculateArtifactAttrsAndSyncVitals',[],[])
    session.invoke('combat','NotifyArtifactAttrsChanged',[],[])
    after=read(session,parameters)
    return {'feature':'artifact.attribute','uid':uid,'before':row['value'],'after':after,
            'verified':math.isclose(after,value,rel_tol=1e-5,abs_tol=1e-4),'scope':'existing rolled attributes only; equipped stats recalculated'}

def crafted(session,uid):
    obj=bind(session,uid)
    if not session.reader.integer(obj,'<IsAlchemyCrafted>k__BackingField'):
        raise ValueError('此操作只支持炼制生成的法宝，不修改普通配置法宝')
    return obj

def quality(session,parameters):
    from catalog import Catalog
    r=session.reader;obj=crafted(session,parameters['uid'])
    proto=r.integer(obj,'<AlchemyPrototypeItemId>k__BackingField')
    rows=[x for x in Catalog().table('tbalchemyprototype') if x['id']==proto]
    if len(rows)!=1:raise RuntimeError('法宝炼制原型不存在')
    target=parameters['quality_id']
    if target not in {x['tier_id'] for x in rows[0]['score_tiers']}:raise ValueError('当前法宝不支持此品质')
    before=r.integer(obj,'<AlchemyTierId>k__BackingField')
    session.invoke('artifact','set_AlchemyTierId',[8],[struct.pack('<i',target)])
    after=r.integer(obj,'<AlchemyTierId>k__BackingField')
    return {'feature':'artifact.quality','uid':parameters['uid'],'before':before,'after':after,'verified':after==target,
            'scope':'crafted tier metadata only; attributes, affixes, score and crafting rewards are not rerolled'}

def affix_entry(session,uid,slot):
    obj=crafted(session,uid);r=session.reader
    collection=r.reference(obj,'<AlchemyAffixes>k__BackingField')
    if not collection:raise ValueError('当前法宝没有可修改的已生成词条')
    matches=[x for x in _list_refs(r,collection) if r.object_name(x)=='ArtifactAffixEntry' and r.integer(x,'<SlotIndex>k__BackingField')==slot]
    if len(matches)!=1:raise ValueError('请选择法宝已经存在的词条槽位')
    return matches[0]

def affix_id(r,obj):
    field=r.field(obj,'<ConfigId>k__BackingField')
    if field['type_code'] not in (8,17):raise RuntimeError('法宝词条ID字段类型变更')
    return struct.unpack('<i',r.process.read(obj+field['offset'],4))[0],field['type_code']

def affix(session,parameters):
    from catalog import Catalog
    uid=parameters['uid'];slot=parameters['slot'];r=session.reader;obj=affix_entry(session,uid,slot)
    before,code=affix_id(r,obj);rows={x['id']:x for x in Catalog().table('tbalchemyartifactaffixpool')}
    target=rows.get(parameters['affix_id']);previous=rows.get(before)
    if not target or not previous or target['pool_id']!=previous['pool_id']:raise ValueError('只能选择当前法宝相同词条池中的词条')
    if any(x in target.get('remark','') for x in ('待程序支持','待启用')):raise ValueError('该词条在当前EA版本尚未启用')
    vf=r.field(obj,'<Value>k__BackingField')
    if vf['type_code']!=12:raise RuntimeError('词条数值不是浮点类型')
    original_value=struct.unpack('<f',r.process.read(obj+vf['offset'],4))[0]
    value=max(target['min_value'],min(target['max_value'],original_value))
    session.reader.objects['artifact_affix']=obj;session.artifact_slot=slot
    session.method('artifact_affix','set_ConfigId',[code],1);session.method('artifact_affix','set_Value',[12],1)
    session.method('combat','RecalculateArtifactAttrsAndSyncVitals',[],1);session.method('combat','NotifyArtifactAttrsChanged',[],1)
    session.invoke('artifact_affix','set_ConfigId',[code],[struct.pack('<i',target['id'])])
    session.invoke('artifact_affix','set_Value',[12],[struct.pack('<f',value)])
    session.invoke('combat','RecalculateArtifactAttrsAndSyncVitals',[],[]);session.invoke('combat','NotifyArtifactAttrsChanged',[],[])
    after=affix_id(r,affix_entry(session,uid,slot))[0]
    actual=struct.unpack('<f',r.process.read(obj+vf['offset'],4))[0]
    return {'feature':'artifact.affix','uid':uid,'slot':slot,'before':before,'after':after,'value':actual,
            'verified':after==target['id'] and math.isclose(actual,value,rel_tol=1e-5,abs_tol=1e-4),'scope':'existing slot and same realm pool only'}
