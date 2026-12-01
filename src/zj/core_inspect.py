"""Read-only metadata and primitive state for the next fixed core commands."""
import json,pathlib,struct
from readonly_runtime import RuntimeReader
from ui_locator import game_manager

def inspect_core(pid,p):
    r=RuntimeReader(pid)
    def api(name,*args):return p.call(name,*args)[0]
    def describe(tp):
        code=api('il2cpp_type_get_type',tp);cl=api('il2cpp_class_from_il2cpp_type',tp)
        result={'code':code}
        if cl:
            result['name']=p.cstring(api('il2cpp_class_get_name',cl))
            if api('il2cpp_class_is_valuetype',cl):
                result['size']=api('il2cpp_class_value_size',cl,b'\0'*4)
                result['fields']=[{k:f[k] for k in ('name','offset','type_code','static')} for f in r.fields(cl).values()]
        return result
    try:
        report={'read_only':True,'targets':{}}
        runtime=json.loads((pathlib.Path(__file__).parent/'runtime_probe.json').read_text(encoding='utf8'))
        classes={x['name']:int(x['address'],16) for x in runtime['classes'] if x.get('found')}
        images=p.inspect_images()
        type_images=json.loads((pathlib.Path(__file__).parent/'type_images.json').read_text(encoding='utf8'))
        def find_class(name):
            if name in classes:return classes[name]
            image=next(x for x in images if x['name']==type_images[name])
            ns,short=name.rsplit('.',1)
            return api('il2cpp_class_from_name',image['address'],ns,short)
        for target,names in [('alchemy',[('get_Level',0),('set_Level',1),('get_Exp',0),('set_Exp',1),('ApplySettlement',5)]),
                             ('refiningPills',[('get_Level',0),('get_Exp',0),('set_Exp',1),('CalculateLevelFromExp',1),('GainExp',2),('PreviewExpGain',1),('TryApplyExpGain',1),('RollbackExpGain',1),('EnsureState',1)]),
                             ('Game.GameTimeScaleController',[('get_BaseScale',0),('get_EffectiveScale',0),('SetBaseScale',1)]),
                             ('combat',[('get_CultivateExp',0),('set_CultivateExp',1),('get_CultivateReserveExp',0),('set_CultivateReserveExp',1),('SetRoleAttribute',2),('SetBaseAttrSafe',3)]),
                             ('bag',[('AddItem',5),('RemoveExact',2),('Remove',4),('RemoveByUid',2),('GetItemCount',1)]),
                             ('Game.StealManager',[('get_Instance',0),('get_HasDebugSuccessRateOverride',0),('get_DebugSuccessRateOverride',0),('SetDebugSuccessRateOverride',1)]),
                             ('Game.GameTimeManager',[('get_Instance',0),('get_CurrentTime',0),('UpdateCurGameTimeUnit',1),('UpdateCurGameTimeDay',2)]),
                             ('Game.Model.NpcModel',[('get_Intimacy',0),('set_Intimacy',1),('get_MaxIntimacy',0),('set_MaxIntimacy',1),('EnsureCultivationState',0),('LearnGuidedArcaneSkill',1),('GetOwnedSkills',0),('TryBuildCombatModel',1)]),
                             ('Game.Model.Components.ArtifactAttributeEntry',[('get_AttrType',0),('set_AttrType',1),('get_Value',0),('set_Value',1)]),
                             ('Game.UI.UPFLogic.DualCultivate.DualCultivatePanel',[('OnGameCompleted',1),('ShowSuccessSettlement',1)]),
                             ('Game.UI.UPFLogic.RefiningPills.UPFRefiningPillsQtePanel',[('EmitQteResult',1),('FinishQte',0)]),
                             ('Game.UI.UPFLogic.RefiningPills.UPFRefiningPillsCondConfirmPanel',[('BuildResultContext',3)]),
                             ('Game.SpaceHandlers.BaseSpaceHandler',[('ClearHarvestCooldown',2),('SetHarvestCooldownUnits',3)]),
                             ('Game.Logic.Combat.WaveCombatManager',[('get_Instance',0),('GetPlayerActor',0),('GMSkipBattle',0)])]:
            obj=r.objects.get(target,0);cl=p.pointer(obj) if obj else find_class(target)
            rows=[]
            for name,count in names:
                m=api('il2cpp_class_get_method_from_name',cl,name,count)
                if not m:continue
                rows.append({'name':name,'method':hex(m),'entry':hex(p.pointer(m)),
                    'flags':api('il2cpp_method_get_flags',m,b'\0'*4),
                    'parameters':[dict(describe(api('il2cpp_method_get_param',m,i)),name=p.cstring(api('il2cpp_method_get_param_name',m,i))) for i in range(count)],
                    'return':describe(api('il2cpp_method_get_return_type',m)),
                    'code_prefix':p.read(p.pointer(m),256).hex()})
            report['targets'][target]={'class':hex(cl),'methods':rows}
            if obj:report['targets'][target]['state']=r.object_summary(target)
        (pathlib.Path(__file__).parent/'core_routes.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        return {'read_only':True,'report':'core_routes.json'}
    finally:r.close()
