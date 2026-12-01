"""Main-player reputation via the game's transactions and serialized component."""
import json,pathlib,struct
from catalog import Catalog,localize
from runtime_probe import select_target_image
from persistent_transport import call

def targets(cat=None):
    cat=cat or Catalog();sects={x['id']:x for x in cat.table('tbsect')};towns={x.get('townReputationId'):x for x in cat.table('tbtown')};out=[]
    for kind,table,entities,key,name in [('宗门','tbsectreputation',sects,'sectId','sectName'),('城镇','tbcityreputation',towns,'id','townName')]:
        for row in sorted(cat.table(table),key=lambda x:x.get('displayOrder',x['id'])):
            target=row[key];entity=entities.get(target)
            if not entity:continue
            out.append({'kind':kind,'target_id':entity['id'],'reputation_config_id':row['id'],'name':localize(entity.get(name)) or localize(entity.get('name')) or str(target),
                        'minimum':row['minReputation'],'maximum':row['maxReputation']})
    return out

def validate(parameters):
    if not isinstance(parameters,dict) or set(parameters)!={'kind','target_id','value'}:raise ValueError('声望参数不匹配')
    if type(parameters['target_id']) is not int or type(parameters['value']) is not int:raise ValueError('声望与目标ID必须为整数')
    rows=[x for x in targets() if (x['kind'],x['target_id'])==(parameters['kind'],parameters['target_id'])]
    if len(rows)!=1:raise ValueError('请选择已实装的宗门或城镇')
    row=rows[0]
    if not row['minimum']<=parameters['value']<=row['maximum']:raise ValueError('声望超出游戏配置范围：%s 至 %s'%(row['minimum'],row['maximum']))
    return row

def manager(s):
    r=s.reader;p=s.process
    from ui_locator import game_manager
    try:obj=game_manager(r,'ReputationManager')
    except RuntimeError:
        maps=json.loads((pathlib.Path(__file__).parent/'type_images.json').read_text(encoding='utf8'))
        im=select_target_image(p.inspect_images(),maps,'Game.ReputationManager');cl=p.call('il2cpp_class_from_name',im['address'],'Game','ReputationManager')[0]
        if not cl or r.class_name(cl)!='ReputationManager':raise RuntimeError('声望管理器类型不匹配')
        f=r.fields(cl).get('lazyInstance')
        if not f or not f['static']:raise RuntimeError('声望管理器尚未初始化')
        static=p.pointer(f['declaring_class']+r.static_offset);lazy=p.pointer(static+f['offset']) if static else 0
        obj=r.reference(lazy,'_value','ReputationManager') if lazy else 0
    if not obj or r.object_name(obj)!='ReputationManager':raise RuntimeError('请进入存档后打开一次游戏声望界面')
    return obj

def bound(s):
    r=s.reader;fresh=r._resolve()
    if (fresh['world'],fresh['player'])!=(r.objects['world'],r.objects['player']):raise RuntimeError('存档已切换，请重新连接')
    comp=r.reference(fresh['player'],'reputation','ReputationComponent')
    if not comp or r.reference(comp,'<entity>k__BackingField')!=fresh['player']:raise RuntimeError('声望组件不属于当前主控角色')
    return comp

def method(s,obj,name,codes):
    from npc_details import checked_method
    m=checked_method(s,obj,name,codes,8)
    t=s.process.call('il2cpp_method_get_param',m,0)[0];cl=s.process.call('il2cpp_class_from_il2cpp_type',t)[0]
    expected='TbSectId' if 'Sect' in name else 'TbTownId'
    if s.reader.class_name(cl)!=expected or s.process.call('il2cpp_class_value_size',cl,bytes(4))[0]!=4:raise RuntimeError('声望目标类型发生变化')
    return m

def read(s,parameters):
    validate(parameters);bound(s);obj=manager(s);name='GetSectReputation' if parameters['kind']=='宗门' else 'GetCityReputation'
    return call(s.process,s.user,s.window,method(s,obj,name,[17]),obj,[struct.pack('<i',parameters['target_id'])],True,'<i')['value']

def stored(s,parameters):
    from npc_details import checked_method
    comp=bound(s);field='sectReputations' if parameters['kind']=='宗门' else 'cityReputations';d=s.reader.reference(comp,field,'Dictionary`2')
    key=struct.pack('<i',parameters['target_id'])
    m=checked_method(s,d,'ContainsKey',[17],2)
    if not call(s.process,s.user,s.window,m,d,[key],True,'<?')['value']:return None
    m=checked_method(s,d,'get_Item',[17],8)
    return call(s.process,s.user,s.window,m,d,[key],True,'<i')['value']

def apply(s,parameters):
    row=validate(parameters);before=read(s,parameters);value=parameters['value']
    if value!=before:
        bound(s);obj=manager(s);name='ChangeSectReputation' if row['kind']=='宗门' else 'ChangeCityReputation'
        m=method(s,obj,name,[17,8,14,2]);delta=value-before
        if not -2147483648<=delta<=2147483647:raise ValueError('声望差值超出游戏整数范围')
        call(s.process,s.user,s.window,m,obj,[struct.pack('<i',row['target_id']),struct.pack('<i',delta),None,struct.pack('<?',False)],True,'<i')
    after=read(s,parameters);memory=stored(s,parameters)
    return {'feature':'character.reputation','kind':row['kind'],'target_id':row['target_id'],'name':row['name'],'before':before,'after':after,'serialized_component_value':memory,'verified':after==value and (memory==value or value==before and memory is None)}
