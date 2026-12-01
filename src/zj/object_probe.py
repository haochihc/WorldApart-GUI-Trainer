"""Query fields and existing static references; never call gameplay methods."""
import pathlib, json, struct, datetime
from native import Process
from runtime_probe import TYPE_NAMES

TARGETS=['Game.Model.GameStoreManager','Game.A1Main','Game.Model.GameWorldModel','Game.Model.PlayerModel',
         'Game.Model.Components.BagModel','Game.Model.Player.Components.CombatModel',
         'Game.Model.Player.Components.AlchemyModel','Game.Model.Player.Components.RefiningPillsModel',
         'Game.Model.Player.Components.TalentPathModel','Game.Model.NpcModel']

def inspect_objects(pid,on_progress=None):
    from runtime_probe import validate_build
    root=pathlib.Path(__file__).parent
    fingerprint=validate_build(root,pid)
    report={'pid':pid,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'metadata_sha256':fingerprint,'mode':'field_metadata_and_existing_static_references',
            'gameplay_methods_invoked':0,'classes':[],'objects':{},'resolution_stage':'metadata'}
    p=Process(pid,invoke=True)
    def api(name,*args): return p.call(name,*args)[0]
    def class_name(klass):
        ns=api('il2cpp_class_get_namespace',klass); nm=api('il2cpp_class_get_name',klass)
        return (p.cstring(ns)+'.' if ns and p.cstring(ns) else '')+p.cstring(nm)
    def field_list(klass):
        entries=[]; iterator=b'\0'*8
        for _ in range(2048):
            field,iterator=p.call('il2cpp_class_get_fields',klass,iterator)
            if not field: return entries
            nameptr=api('il2cpp_field_get_name',field); tp=api('il2cpp_field_get_type',field)
            code=api('il2cpp_type_get_type',tp); flags=api('il2cpp_field_get_flags',field)
            offset=api('il2cpp_field_get_offset',field)&0xffffffff
            if offset>=0x80000000: offset-=0x100000000
            row={'name':p.cstring(nameptr),'field_info':hex(field),'type_code':code,
                 'type_kind':TYPE_NAMES.get(code,'other'),'flags':flags,'offset':offset,
                 'static':bool(flags&16),'literal':bool(flags&64)}
            if code in (17,18,21):
                typeclass=api('il2cpp_class_from_il2cpp_type',tp)
                if typeclass:
                    row['type_name']=class_name(typeclass)
                    row['is_value_type']=bool(api('il2cpp_class_is_valuetype',typeclass))
                    if row['is_value_type']:
                        size,align=p.call('il2cpp_class_value_size',typeclass,b'\0'*4)
                        row['value_size']=size
            if row['static'] and not row['literal'] and not row.get('is_value_type',False) and code in (14,18,21,28,29,20):
                _,buffer=p.call('il2cpp_field_static_get_value',field,b'\0'*8)
                ptr=struct.unpack('<Q',buffer)[0]; row['reference']=hex(ptr)
                if ptr:
                    objclass=api('il2cpp_object_get_class',ptr)
                    row['reference_class']=class_name(objclass) if objclass else None
            entries.append(row)
        raise RuntimeError('Field enumeration exceeded limit')
    def hierarchy(klass):
        levels=[]
        for _ in range(16):
            if not klass: return levels
            levels.append({'name':class_name(klass),'class':hex(klass),'fields':field_list(klass)})
            klass=api('il2cpp_class_get_parent',klass)
        raise RuntimeError('Class hierarchy exceeded limit')
    try:
        images=p.inspect_images(); game=next((x['address'] for x in images if x['name']=='Game.dll'),None)
        if not game: raise RuntimeError('Game.dll not loaded')
        for i,full in enumerate(TARGETS,1):
            if on_progress: on_progress(f'Inspecting object layout {i}/{len(TARGETS)}: {full}')
            ns,nm=full.rsplit('.',1); klass=api('il2cpp_class_from_name',game,ns,nm)
            report['classes'].append({'name':full,'found':bool(klass),'hierarchy':hierarchy(klass) if klass else []})
        manager=report['classes'][0]
        # Select only a pre-existing reference whose actual object class is the store manager.
        refs=[f for level in manager['hierarchy'] for f in level['fields'] if f.get('reference_class')==TARGETS[0]]
        report['resolution_stage']='store_singleton'
        if not refs:
            lazyrefs=[f for level in manager['hierarchy'] for f in level['fields']
                      if f['name']=='lazyInstance' and f.get('reference_class','').startswith('System.Lazy`1')]
            for lazyfield in lazyrefs:
                lazy=int(lazyfield['reference'],16)
                lazyklass=api('il2cpp_object_get_class',lazy)
                valuefield=next((f for level in hierarchy(lazyklass) for f in level['fields']
                                 if f['name'] in ('_value','m_value','value','<Value>k__BackingField') and not f['static'] and not f.get('is_value_type',False) and f['type_code'] in (18,21)),None)
                if valuefield:
                    existing=p.pointer(lazy+valuefield['offset'])
                    if existing and class_name(api('il2cpp_object_get_class',existing))==TARGETS[0]:
                        refs.append({'reference':hex(existing)})
                        report['singleton_resolution']='existing Lazy<T>.'+valuefield['name']
        refs=list({f['reference']:f for f in refs}.values())
        report['singleton_candidates']=len(refs)
        if len(refs)==1:
            address=int(refs[0]['reference'],16); report['objects']['store_manager']=hex(address)
            report['resolution_stage']='store'
            fields={f['name']:f for level in manager['hierarchy'] for f in level['fields'] if not f['static']}
            storefield=fields.get('_gameStore')
            if storefield and storefield['offset']>=16:
                store=p.pointer(address+storefield['offset']); report['objects']['store']=hex(store)
                if store:
                    report['resolution_stage']='world'
                    klass=api('il2cpp_object_get_class',store); storelevels=hierarchy(klass)
                    report['store_hierarchy']=storelevels
                    worldfield=next((f for level in storelevels for f in level['fields'] if f['name']=='_gameWorld' and not f['static']),None)
                    if worldfield and worldfield['offset']>=16:
                        world=p.pointer(store+worldfield['offset']); report['objects']['world']=hex(world)
                        if world:
                            report['resolution_stage']='player'
                            worldrow=next(x for x in report['classes'] if x['name']=='Game.Model.GameWorldModel')
                            playerfield=next((f for level in worldrow['hierarchy'] for f in level['fields'] if f['name']=='<PlayerModel>k__BackingField'),None)
                            if playerfield:
                                player=p.pointer(world+playerfield['offset']); report['objects']['player']=hex(player)
                                if player:
                                    report['resolution_stage']='bag'
                                    playerrow=next(x for x in report['classes'] if x['name']=='Game.Model.PlayerModel')
                                    for level in playerrow['hierarchy']:
                                        for f in level['fields']:
                                            if f['name'] in ('bag','combat','alchemy','refiningPills','talentPath') and f['offset']>=16 and not f['static']:
                                                report['objects'][f['name']]=hex(p.pointer(player+f['offset']))
        report['player_and_bag_resolved']=bool(int(report['objects'].get('player','0x0'),16) and int(report['objects'].get('bag','0x0'),16))
        if report['player_and_bag_resolved']:report['resolution_stage']='ready'
        return report
    finally:
        p.close()
        (root/'object_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
