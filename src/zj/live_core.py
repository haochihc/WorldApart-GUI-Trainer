"""Fixed basic/character commands; no external method names, pointers or code."""
import pathlib,json,struct,math
from native import Process
from readonly_runtime import RuntimeReader
from main_thread_probe import game_window
from live_items import _call
from service import Backend

ROOT=pathlib.Path(__file__).parent
POINTS={
 'basic.path_points':('talentPath','PathPoints','NotifyChanged'),
 'basic.spirit_points':('talentPath','SpiritPointRemain','NotifyChanged'),
 'basic.alchemy_talent_points':('alchemy','TalentPoints',None),
}
STATIC_TARGETS={'time_scale':'Game.GameTimeScaleController'}
STATIC_MODEL_METHODS={('refiningPills','CalculateLevelFromExp')}
EXPERIENCE={'basic.alchemy_exp':'alchemy','basic.pill_exp':'refiningPills'}
VITAL_LOCKS={'basic.infinite_health','basic.infinite_mana','basic.infinite_stamina'}
NPC_VALUES={'npc.intimacy','npc.max_intimacy'}
NPC_SKILLS={'npc.add_skill','npc.remove_skill'}
ECONOMY_LOCKS={'basic.harvest_no_cooldown','basic.interaction_uses'}
QUICK_GAMES={'basic.complete_dual':'dual_panel','basic.complete_pill':'pill_panel'}
SUPPORTED=set(POINTS)|set(EXPERIENCE)|set(QUICK_GAMES)|VITAL_LOCKS|ECONOMY_LOCKS|NPC_VALUES|NPC_SKILLS|{'artifact.quality','artifact.affix','basic.harvest_reset','artifact.attribute','basic.freeze_world_time','character.spirit_stones','basic.cultivate_exp','character.attribute','character.vitals','basic.lifespan','character.alignment','basic.learn_inventory','basic.speed','basic.complete_artifact','basic.steal_success'}
SUPPORTED.update(('basic.invincible','basic.one_hit_kill'))
SUPPORTED.update(('basic.gift_max_intimacy','npc.attribute'))
SUPPORTED.add('character.reputation')
SUPPORTED.update(('basic.harvest_multiplier','basic.experience_multiplier'))
SUPPORTED.add('basic.infinite_exploration_exp')

def inspect_attribute_layout(session):
    p=session.process;r=session.reader;obj=r.objects['combat'];klass=p.pointer(obj)
    def api(name,*args):return p.call(name,*args)[0]
    def describe(tp):
        code=api('il2cpp_type_get_type',tp);result={'code':code}
        if code in (17,18,21):
            cl=api('il2cpp_class_from_il2cpp_type',tp)
            result['name']=p.cstring(api('il2cpp_class_get_name',cl))
            result['namespace']=p.cstring(api('il2cpp_class_get_namespace',cl))
            result['value_type']=bool(api('il2cpp_class_is_valuetype',cl))
            if result['value_type']:
                size,_=p.call('il2cpp_class_value_size',cl,b'\0'*4);result['size']=size
                fields=[];iterator=b'\0'*8
                for _ in range(100):
                    field,iterator=p.call('il2cpp_class_get_fields',cl,iterator)
                    if not field:break
                    flags=api('il2cpp_field_get_flags',field)
                    if flags&64 and flags&16:
                        _,raw=p.call('il2cpp_field_static_get_value',field,b'\0'*8)
                        fields.append({'name':p.cstring(api('il2cpp_field_get_name',field)),'value':struct.unpack('<i',raw[:4])[0]})
                if fields:result['enum_values']=fields
        return result
    methods=[]
    for name,count in [('GetRoleAttribute',1),('SetRoleAttribute',2),('GetBaseAttributeTotal',1),('MapAttributeIdToCombatAttrId',1),
                       ('SetBaseAttr',2),('SetBaseAttrSafe',3),('GetTotalAttr',1)]:
        method=api('il2cpp_class_get_method_from_name',klass,name,count)
        if not method:continue
        methods.append({'name':name,'parameters':[dict(describe(api('il2cpp_method_get_param',method,i)),
                       parameter_name=p.cstring(api('il2cpp_method_get_param_name',method,i))) for i in range(count)],
                        'return':describe(api('il2cpp_method_get_return_type',method))})
    dictionary=r.reference(obj,'<BaseAttrs>k__BackingField','Dictionary`2');dc=p.pointer(dictionary)
    for name,count in [('get_Item',1),('set_Item',2),('ContainsKey',1)]:
        method=api('il2cpp_class_get_method_from_name',dc,name,count)
        if method:methods.append({'name':'BaseAttrs.'+name,'parameters':[describe(api('il2cpp_method_get_param',method,i)) for i in range(count)],
                                 'return':describe(api('il2cpp_method_get_return_type',method))})
    mappings=[]
    for attr_id in (1,2,3,4,5,6,7,8,22,25,200,201):
        mappings.append({'attribute_id':attr_id,'combat_attr_id':session.map_attribute(attr_id)})
    queries={name:session.number('combat',name,12,[struct.pack('<i',2)],[17]) for name in ('GetBaseAttributeTotal','GetTotalAttr')}
    return {'read_only':True,'methods':methods,'mappings':mappings,'attack_queries':queries}

class CoreSession:
    def __init__(self,pid):
        self.reader=RuntimeReader(pid); self.process=None
        try:
            self.user,self.window=game_window(pid); self.process=Process(pid,invoke=True)
            self.pid=pid; self.methods={};self.static_methods=set();self.reference_parameters={}
            if self.reader.reference(self.reader.objects['combat'],'<entity>k__BackingField')!=self.reader.objects['player']:raise RuntimeError('主控角色属性组件所属角色不符')
            self.reader.objects['base_attrs']=self.reader.reference(self.reader.objects['combat'],'<BaseAttrs>k__BackingField','Dictionary`2')
        except Exception:
            self.close(); raise
    def close(self):
        if self.process: self.process.close()
        self.reader.close()
    def method(self,target,name,codes,result_code):
        key=(target,name,tuple(codes),result_code)
        if key in self.methods:return self.methods[key]
        p=self.process
        if target in STATIC_TARGETS:
            report=json.loads((ROOT/'runtime_probe.json').read_text(encoding='utf8'))
            if report['pid']!=self.pid or report['metadata_sha256']!=self.reader.fingerprint:
                raise RuntimeError('Static metadata report is stale')
            expected=STATIC_TARGETS[target]
            rows=[x for x in report['classes'] if x['name']==expected and x.get('found')]
            if len(rows)!=1:raise RuntimeError('Missing static command class')
            klass=int(rows[0]['address'],16)
            if self.reader.class_name(klass)!=expected.rsplit('.',1)[1]:raise RuntimeError('Static class no longer matches')
        else:
            obj=self.reader.objects[target];klass=p.pointer(obj)
        method,_=p.call('il2cpp_class_get_method_from_name',klass,name,len(codes))
        if not method:raise RuntimeError('Missing supported method '+name)
        flags,_=p.call('il2cpp_method_get_flags',method,b'\0'*4)
        expected_static=target in STATIC_TARGETS or (target,name) in STATIC_MODEL_METHODS
        if bool(flags&16)!=expected_static:raise RuntimeError('Static/instance method signature changed: '+name)
        if flags&16:self.static_methods.add(method)
        references=[]
        for index,expected in enumerate(codes):
            tp,_=p.call('il2cpp_method_get_param',method,index)
            code,_=p.call('il2cpp_type_get_type',tp)
            if code!=expected:raise RuntimeError('Parameter signature changed: '+name)
            if code in (14,18,28):references.append(index)
            elif code==21:
                cl,_=p.call('il2cpp_class_from_il2cpp_type',tp)
                if not p.call('il2cpp_class_is_valuetype',cl)[0]:references.append(index)
            if code==17:
                cl,_=p.call('il2cpp_class_from_il2cpp_type',tp)
                size,_=p.call('il2cpp_class_value_size',cl,b'\0'*4)
                if target=='dual_panel' and name=='OnGameCompleted':
                    fields=self.reader.fields(cl)
                    expected={'<IsWin>k__BackingField':(16,2),'<NpcId>k__BackingField':(20,8),'<DualCultivateId>k__BackingField':(24,8),'<Resonance>k__BackingField':(28,12)}
                    if size!=16 or any((fields[k]['offset'],fields[k]['type_code'])!=pair for k,pair in expected.items()):raise RuntimeError('Dual settlement value type changed')
                elif size!=4:raise RuntimeError('Attribute ID value type is not four bytes')
        rt,_=p.call('il2cpp_method_get_return_type',method)
        code,_=p.call('il2cpp_type_get_type',rt)
        if code!=result_code:raise RuntimeError('Return signature changed: '+name)
        self.reference_parameters[method]=references
        self.methods[key]=method;return method
    def invoke(self,target,name,codes,buffers,result_code=1):
        fresh=self.reader._resolve()
        if target=='edit_object':
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed during artifact allocation')
            obj=self.reader.objects[target]
            rooted=[self.process.call('il2cpp_gchandle_get_target',handle)[0] for handle in self.edit_handles]
            if obj not in rooted:raise RuntimeError('Artifact edit object is not rooted')
            fresh[target]=obj
        if target=='spar_usage':
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed during interaction reset')
            fresh['spar_usage']=self.reader.reference(fresh['player'],'spar_monthly_count')
        if target=='npc_usage_record':
            from live_interactions import records
            if fresh['world']!=self.reader.objects['world']:raise RuntimeError('Loaded save changed during interaction reset')
            rows=[x for x in records(self.reader,self.reader.objects['npc']) if x['key']==self.npc_usage_key]
            if len(rows)!=1:raise RuntimeError('NPC互动使用记录已变更')
            fresh['npc_usage_record']=rows[0]['object']
        if target=='artifact':
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed during artifact editing')
            fresh['artifact']=self.reader.bag_object(self.artifact_uid)
            if self.reader.integer(fresh['artifact'],'Uid')!=self.artifact_uid:raise RuntimeError('Artifact UID changed')
        if target=='artifact_affix':
            from live_artifacts import affix_entry
            fresh['artifact_affix']=affix_entry(self,self.artifact_uid,self.artifact_slot)
        if target in ('dual_panel','pill_panel'):
            from live_minigames import quick_context
            panel,token=quick_context(self.reader,target)
            if (target,panel,token)!=self.quick_session or fresh['player']!=self.reader.objects['player']:
                raise RuntimeError('小游戏会话已变更，已取消本次结算')
            fresh[target]=panel
        if target=='space_handler':
            from live_harvest import context
            if fresh['world']!=self.reader.objects['world']:raise RuntimeError('Loaded save changed during harvesting command')
            fresh['space_handler']=context(self.reader)[0]
        if target=='artifact_entry':
            from live_artifacts import entries
            rows=[x for x in entries(self,self.artifact_uid) if x['attribute_id']==self.artifact_attribute_id]
            if len(rows)!=1:raise RuntimeError('Artifact instance changed')
            fresh['artifact_entry']=rows[0]['object']
        if target in ('npc','npc_skills'):
            if fresh['world']!=self.reader.objects['world']:raise RuntimeError('Loaded save changed during NPC command')
            obj=self.reader.objects['npc']
            if self.reader.object_name(obj)!='NpcModel':raise RuntimeError('NPC instance disappeared')
            field=self.reader.field(obj,'<eid>k__BackingField')
            if self.reader.string(self.process.pointer(obj+field['offset']))!=self.npc_eid:raise RuntimeError('NPC entity changed')
            fresh['npc']=obj
            if target=='npc_skills':
                from live_npcs import guided_list
                fresh['npc_skills']=guided_list(self,self.npc_skill_kind)[0]
        if target=='steal':
            from live_steal import manager
            fresh['steal']=manager(self.reader)
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed during stealing command')
        if target in ('artifact_panel','artifact_logic'):
            from live_minigames import alchemy_context
            ctx=alchemy_context(self.reader)
            if ctx!=self.alchemy_session:raise RuntimeError('Crafting session changed; do not invoke on stale state')
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed during crafting')
            fresh[target]=ctx[target]
        if target in STATIC_TARGETS:
            if fresh['player']!=self.reader.objects['player']:raise RuntimeError('Loaded save changed; reconnect before calling')
            fresh[target]=0; self.reader.objects[target]=0
        if target=='base_attrs':fresh['base_attrs']=self.reader.reference(fresh['combat'],'<BaseAttrs>k__BackingField','Dictionary`2')
        if fresh[target]!=self.reader.objects[target]:raise RuntimeError('Loaded save changed; reconnect before calling')
        method=self.method(target,name,codes,result_code)
        from persistent_transport import ManagedReference
        buffers=list(buffers)
        for index in self.reference_parameters.get(method,[]):
            if buffers[index] is None:continue
            if not isinstance(buffers[index],bytes) or len(buffers[index])!=8:raise ValueError('Managed reference argument must contain one pointer')
            buffers[index]=ManagedReference(struct.unpack('<Q',buffers[index])[0])
        fmt={8:'<i',10:'<q',12:'<f',2:'<?'}
        result=_call(self.process,self.user,self.window,method,0 if method in self.static_methods else fresh[target],buffers,
                     result_code in fmt,fmt.get(result_code,'<q'))
        return result.get('value') if result_code in fmt else result
    def number(self,target,getter,code=8,buffers=None,codes=None):
        return self.invoke(target,getter,codes or [],buffers or [],code)
    def map_attribute(self,attribute_id):
        method=self.method('combat','MapAttributeIdToCombatAttrId',[17],21)
        result=_call(self.process,self.user,self.window,method,0 if method in self.static_methods else self.reader.objects['combat'],
                     [struct.pack('<i',attribute_id)],True,'<i',allow_null=True)
        returned=int(result['returned_object'],16)
        if returned and self.reader.object_name(returned)!='CombatAttrId':raise RuntimeError('Unexpected boxed attribute mapping result')
        return result['value']
    def vitals(self):
        return {name:{'current':self.number('combat','GetCurrent'+name,12),
                      'max':self.number('combat','GetMax'+name,12)} for name in ('Health','Mana','Stamina')}
    def read(self,feature,parameters):
        if feature=='basic.infinite_exploration_exp':
            from exploration_gain import read
            return read(self)
        if feature in ('basic.harvest_multiplier','basic.experience_multiplier'):
            from gain_hooks import read
            return read(self,feature)['value']
        if feature=='character.reputation':
            from live_reputation import read
            return read(self,parameters)
        if feature=='npc.attribute':
            from npc_details import combat,total
            from live_npcs import bind
            bind(self,parameters['npc_eid'])
            with combat(self) as model:
                if not model:raise ValueError('当前NPC缺少战斗属性')
                return total(self,model,parameters['attribute_id'])
        if feature=='basic.gift_max_intimacy':
            from revision_hooks import STATES
            from persistent_transport import birth
            state=STATES.get((self.pid,birth(self.process),'gift'))
            return {'enabled':bool(state and self.process.read(state['control'],1)==b'\x01')}
        if feature=='artifact.quality':
            from live_artifacts import crafted
            return self.reader.integer(crafted(self,parameters['uid']),'<AlchemyTierId>k__BackingField')
        if feature=='artifact.affix':
            from live_artifacts import affix_entry,affix_id
            return affix_id(self.reader,affix_entry(self,parameters['uid'],parameters['slot']))[0]
        if feature in QUICK_GAMES:
            from live_minigames import quick_context
            try:panel,token=quick_context(self.reader,QUICK_GAMES[feature]);return {'active':True,'session_token':token}
            except RuntimeError:return {'active':False}
        if feature in ECONOMY_LOCKS:
            from economy_locks import STATES
            return dict(STATES[feature])
        if feature=='basic.harvest_reset':
            from live_harvest import context,keys
            return keys(self.reader,context(self.reader)[1])
        if feature=='artifact.attribute':
            from live_artifacts import read
            return read(self,parameters)
        if feature=='basic.freeze_world_time':
            from live_time import PATCHES
            from persistent_transport import birth
            return {'enabled':any(k[:2]==(self.pid,birth(self.process)) for k in PATCHES)}
        if feature in NPC_SKILLS:
            from live_npcs import bind,guided_list
            bind(self,parameters['npc_eid'])
            return guided_list(self,parameters['kind'])[1]
        if feature in NPC_VALUES:
            from live_npcs import read
            return read(self,feature,parameters)
        if feature=='character.spirit_stones':
            from live_money import count
            return count(self)
        if feature=='basic.cultivate_exp':return self.number('combat','get_CultivateExp')
        if feature in VITAL_LOCKS:
            from vital_locks import STATE
            return dict(STATE[feature])
        if feature=='basic.steal_success':
            from live_steal import state
            return state(self)
        if feature=='basic.complete_artifact':
            from feature_locks import status
            return status()
        if feature=='basic.learn_inventory':
            from learning import learned_state
            return learned_state(self.reader)
        if feature=='basic.speed':return self.number('time_scale','get_BaseScale',12)
        if feature in EXPERIENCE:return self.number(EXPERIENCE[feature],'get_Exp')
        if feature in POINTS:
            target,prop,_=POINTS[feature];return self.number(target,'get_'+prop)
        if feature=='character.attribute':
            mapped=self.map_attribute(parameters['attribute_id'])
            if mapped is None:raise ValueError('Attribute is not supported by the role attribute interface')
            arg=struct.pack('<i',mapped)
            if not self.number('base_attrs','ContainsKey',2,[arg],[17]):raise ValueError('Attribute is not present in the current character base attributes')
            return self.number('base_attrs','get_Item',12,[arg],[17])
        if feature=='basic.lifespan':return self.number('player','get_MaxLifespan')
        if feature=='character.vitals':return self.vitals()
        if feature=='character.alignment':
            from live_alignment import read
            return read(self,parameters)
        raise ValueError('Unsupported core command')
    def apply(self,feature,parameters):
        if feature=='basic.infinite_exploration_exp':
            from exploration_gain import configure
            return configure(self,parameters['enabled'])
        if feature in ('basic.harvest_multiplier','basic.experience_multiplier'):
            from gain_hooks import configure
            Backend().prepare(feature,parameters)
            return configure(self,feature,parameters['value'])
        if feature=='character.alignment':
            from live_alignment import apply
            Backend().prepare(feature,parameters)
            return apply(self,parameters)
        if feature=='character.reputation':
            from live_reputation import apply
            Backend().prepare(feature,parameters)
            return apply(self,parameters)
        if feature=='basic.gift_max_intimacy':
            from revision_hooks import configure_gift
            return configure_gift(self,parameters['enabled'])
        if feature=='npc.attribute':
            from npc_attribute_hook import apply
            return apply(self,parameters)
        if feature not in SUPPORTED:raise ValueError('Core feature not implemented')
        Backend().prepare(feature,parameters)
        if feature in ('basic.invincible','basic.one_hit_kill'):
            from combat_switches import configure
            return configure(self,feature,parameters['enabled'])
        if feature=='artifact.quality':
            from live_artifacts import quality
            return quality(self,parameters)
        if feature=='artifact.affix':
            from live_artifacts import affix
            return affix(self,parameters)
        if feature in QUICK_GAMES:
            from automatic_features import configure
            return configure(self.pid,feature,parameters['enabled'])
        if feature in ECONOMY_LOCKS:
            import importlib,feature_locks
            importlib.reload(feature_locks)
            from economy_locks import configure
            return configure(self.pid,feature,parameters['enabled'])
        if feature=='basic.harvest_reset':
            from live_harvest import clear
            return clear(self)
        if feature=='artifact.attribute':
            from live_artifacts import apply
            return apply(self,parameters)
        if feature=='basic.freeze_world_time':
            from live_time import configure
            return configure(self,parameters['enabled'])
        if feature in NPC_VALUES|NPC_SKILLS:
            from live_npcs import apply
            return apply(self,feature,parameters)
        if feature=='character.spirit_stones':
            from live_money import set_count
            return set_count(self,parameters['value'])
        if feature in VITAL_LOCKS:
            # Keep the existing bridge polling function updated during development.
            import importlib,feature_locks
            importlib.reload(feature_locks)
            from vital_locks import configure
            return configure(self.pid,feature,parameters['enabled'])
        if feature=='basic.steal_success':
            import importlib,live_steal
            importlib.reload(live_steal)
            from live_steal import apply
            return apply(self,parameters['enabled'])
        if feature=='basic.complete_artifact':
            from feature_locks import configure
            return configure(self.pid,parameters['enabled'])
        if feature=='basic.learn_inventory':
            from automatic_features import configure
            return configure(self.pid,feature,parameters['enabled'])
        before=self.read(feature,parameters); value=parameters.get('value')
        if feature=='basic.cultivate_exp':
            self.invoke('combat','set_CultivateExp',[8],[struct.pack('<i',value)])
        elif feature in POINTS:
            target,prop,notify=POINTS[feature]
            self.invoke(target,'set_'+prop,[8],[struct.pack('<i',value)])
            if notify:self.invoke(target,notify,[],[])
        elif feature=='character.attribute':
            try:value=struct.unpack('<f',struct.pack('<f',value))[0]
            except OverflowError:raise ValueError('Attribute must fit a finite float32')
            if not math.isfinite(value):raise ValueError('Attribute must fit a finite float32')
            mapped=self.map_attribute(parameters['attribute_id'])
            if mapped is None:raise ValueError('Unsupported role attribute ID')
            arg=struct.pack('<i',mapped)
            self.invoke('combat','SetBaseAttrSafe',[17,12,2],[arg,struct.pack('<f',value),
                         struct.pack('<?',parameters['attribute_id'] in (4,22,201))])
        elif feature=='basic.lifespan':
            if value<self.number('player','get_CurrentAge'):raise ValueError('Lifespan target is below the character current age')
            delta=value-before
            if not -2147483648<=delta<=2147483647:raise ValueError('Lifespan delta overflows Int32')
            if struct.unpack('<f',struct.pack('<f',delta))[0]!=delta:raise ValueError('Lifespan adjustment cannot be represented exactly by the game float32 parameter')
            self.invoke('player','ModifyMaxLifespan',[12],[struct.pack('<f',delta)],12)
        elif feature=='character.vitals':self.invoke('combat','RestoreAllCurrentAttributesToMax',[],[])
        elif feature=='basic.speed':
            value=struct.unpack('<f',struct.pack('<f',value))[0]
            self.invoke('time_scale','SetBaseScale',[12],[struct.pack('<f',value)])
        elif feature in EXPERIENCE:
            target=EXPERIENCE[feature];original_level=self.number(target,'get_Level')
            final_level=(self.number(target,'CalculateLevelFromExp',8,[struct.pack('<i',value)],[8])
                         if target=='refiningPills' else original_level)
            # Resolve every setter before the first mutation in this transaction.
            self.method(target,'set_Exp',[8],1)
            if target=='refiningPills':self.method(target,'set_Level',[8],1)
            self.invoke(target,'set_Exp',[8],[struct.pack('<i',value)])
            if target=='refiningPills':self.invoke(target,'set_Level',[8],[struct.pack('<i',final_level)])
        after=self.read(feature,parameters)
        effective=(self.number('combat','GetTotalAttr',12,[arg],[17]) if feature=='character.attribute' else None)
        if feature=='character.vitals':verified=all(math.isclose(x['current'],x['max'],rel_tol=1e-5,abs_tol=1e-4) for x in after.values())
        elif isinstance(value,float):verified=math.isclose(after,value,rel_tol=1e-5,abs_tol=1e-4)
        else:verified=after==value
        report={'feature':feature,'parameters':parameters,'before':before,'after':after,'verified':verified}
        if feature=='basic.speed':
            report['effective_scale']=self.number('time_scale','get_EffectiveScale',12)
            report['notes']='Temporary game overrides such as pause may change effective speed'
        if feature in EXPERIENCE:
            report.update({'before_level':original_level,'after_level':self.number(target,'get_Level'),
                           'experience_scope':'total' if target=='refiningPills' else 'current_level',
                           'level_rewards_granted':False})
            report['verified']=report['verified'] and report['after_level']==final_level
        if feature=='character.attribute':report.update({'value_scope':'base_attribute','effective_value':effective})
        return report

def execute_core(pid,feature,parameters):
    session=CoreSession(pid)
    try:
        result=session.apply(feature,parameters)
        from persistent_transport import CHANNELS
        channels=[x for x in CHANNELS.values() if x.p.pid==pid]
        result['transport']=[{'buffer':hex(x.allocation),'calls':x.calls,'retained_bytes':8192,'broken':x.broken} for x in channels]
        return result
    finally:session.close()

def self_test(pid):
    """Change points/attack by one then restore; stop on failure and record recovery."""
    session=CoreSession(pid);report={'pid':pid,'tests':[],'all_verified':False}
    try:
        if not (ROOT/'attribute_routes.json').exists():
            report['attribute_inspection']=inspect_attribute_layout(session)
            return report
        targets=[(name,{}) for name in POINTS]+[('character.attribute',{'attribute_id':2}),('basic.speed',{})]+[(name,{}) for name in EXPERIENCE]
        targets += [('basic.cultivate_exp',{}),('character.spirit_stones',{})]
        from npc_reader import npc_instances
        npcs=npc_instances(session.reader)
        if npcs:
            targets += [(feature,{'npc_eid':npcs[0]['eid']}) for feature in ('npc.intimacy','npc.max_intimacy')]
        for feature,parameters in targets:
            before=session.read(feature,parameters);entry={'feature':feature,'original':before};report['tests'].append(entry)
            if feature in EXPERIENCE:
                entry['original_level']=session.number(EXPERIENCE[feature],'get_Level')
                if feature=='basic.pill_exp' and session.number('refiningPills','CalculateLevelFromExp',8,[struct.pack('<i',before)],[8])!=entry['original_level']:
                    raise RuntimeError('Existing pill level does not match total experience; skip reversible test')
            if before>=2147483646:raise RuntimeError('Skip automatic increment at numeric limit')
            try:
                entry['change']=session.apply(feature,{**parameters,'value':before+1})
                if not entry['change']['verified']:raise RuntimeError('Changed value did not match readback')
            finally:
                if 'change' in entry:
                    entry['restore']=session.apply(feature,{**parameters,'value':before})
                    if not entry['restore']['verified']:raise RuntimeError('Original value restoration failed')
                else:
                    entry['recovery_required']=True
                    entry['restore_skipped']='Call outcome was not confirmed; stop further mutations and retain original value for recovery'
        report['all_verified']=all(x['change']['verified'] and x['restore']['verified'] for x in report['tests'])
        return report
    except Exception as error:report['error']=str(error);return report
    finally:
        session.close()
        (ROOT/'core_self_test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
