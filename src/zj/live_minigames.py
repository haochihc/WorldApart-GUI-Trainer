"""Fixed settlement commands for an existing, active minigame session."""
import struct,time,json,pathlib
from ui_locator import game_manager,dictionary_refs
from catalog import Catalog
import math

def active_panel(r,name):
    ui=game_manager(r,'UIManager');registry=r.reference(ui,'_panelRegistry','PanelRegistry')
    rows=dictionary_refs(r,r.reference(registry,'_instances'))
    panels=[x['object'] for x in rows if x['class']==name and r.integer(x['object'],'isShowing')]
    if len(panels)!=1:raise RuntimeError('请先进入对应小游戏，再执行一键成功结算')
    return panels[0]

def quick_context(r,kind):
    name='DualCultivatePanel' if kind=='dual_panel' else 'UPFRefiningPillsQtePanel'
    panel=active_panel(r,name)
    if kind=='dual_panel':
        if r.integer(panel,'m_SettlementStarted') or r.integer(panel,'m_ResultCallbackInvoked'):
            raise RuntimeError('双修已经开始结算，不能重复提交')
        if not r.reference(panel,'m_Game'):raise RuntimeError('双修会话尚未准备好')
    else:
        if r.integer(panel,'_qteResultEmitted') or r.integer(panel,'_successTransitionActive'):
            raise RuntimeError('炼丹已经开始结算，不能重复提交')
        if not r.reference(panel,'_context') or not r.reference(panel,'OnQteFinished'):
            raise RuntimeError('炼丹结算上下文尚未准备好')
    return panel,r.integer(panel,'<HandleToken>k__BackingField')

def scalar_float(session,obj,name,value):
    r=session.reader;field=r.field(obj,name)
    if field['type_code']!=12 or not math.isfinite(value):raise RuntimeError('小游戏得分字段类型不匹配')
    session.process.call('il2cpp_field_set_value',obj,field['field_info'],struct.pack('<f',value))
    actual=struct.unpack('<f',session.process.read(obj+field['offset'],4))[0]
    if not math.isclose(actual,value,rel_tol=1e-5,abs_tol=1e-4):raise RuntimeError('小游戏得分写入未确认')

def complete_quick(session,kind):
    r=session.reader;panel,token=quick_context(r,kind);session.quick_session=(kind,panel,token)
    r.objects[kind]=panel
    if kind=='dual_panel':
        npc_id=r.integer(panel,'m_NpcId');game_id=r.integer(panel,'m_DualCultivateId')
        configs=[x for x in Catalog().table('tbminigamedualcultivate') if x['id']==game_id]
        if len(configs)!=1:raise RuntimeError('双修配置不存在')
        resonance=float(configs[0]['required_resonance'])
        result=struct.pack('<?3xiif',True,npc_id,game_id,resonance)
        session.invoke(kind,'OnGameCompleted',[17],[result])
        accepted=r.integer(panel,'m_SettlementStarted') or r.integer(panel,'m_ResultCallbackInvoked') or not r.integer(panel,'isShowing')
        return {'feature':'basic.complete_dual','session_token':token,'verified':bool(accepted),
                'scope':'native success settlement accepted; reward quantities await gameplay verification'}
    session.method(kind,'EmitQteResult',[8],1)
    threshold_field=r.field(panel,'_shenThreshold')
    threshold=struct.unpack('<f',session.process.read(panel+threshold_field['offset'],4))[0]
    if not math.isfinite(threshold) or not 0<=threshold<=100000:raise RuntimeError('炼丹最高品质分数阈值异常')
    scalar_float(session,panel,'_score',max(100.,threshold+1.))
    scalar_float(session,panel,'_progressPct',100.)
    scalar_float(session,panel,'_danDu',0.)
    # PillGrade.Divine = 3 in the fingerprinted metadata (Failed/Common/Immortal/Divine).
    session.invoke(kind,'EmitQteResult',[8],[struct.pack('<i',3)])
    return {'feature':'basic.complete_pill','session_token':token,'verified':bool(r.integer(panel,'_qteResultEmitted')),
            'scope':'native success callback accepted; result panel and inventory reward await gameplay verification'}

def alchemy_context(r):
    ui=game_manager(r,'UIManager');registry=r.reference(ui,'_panelRegistry','PanelRegistry')
    rows=dictionary_refs(r,r.reference(registry,'_instances'))
    panels=[x['object'] for x in rows if x['class']=='UPFAlchemyPanel' and r.integer(x['object'],'isShowing')]
    if len(panels)!=1:raise RuntimeError('Enter one active artifact-crafting session first')
    panel=panels[0]
    if r.integer(panel,'_alchemySessionTerminated') or r.integer(panel,'m_AlchemySettlementStarted'):
        raise RuntimeError('Crafting session already ended or is settling; do not repeat')
    if not r.integer(panel,'_sessionInteractionEnabled'):raise RuntimeError('Crafting session is not ready')
    receipt=r.reference(panel,'_sessionCostReceipt','AlchemyLaunchCostReceipt')
    if not receipt or not r.integer(receipt,'_launchCommitted') or r.integer(receipt,'_sessionCompleted'):
        raise RuntimeError('Crafting launch receipt is not an unfinished committed transaction')
    return {'artifact_panel':panel,'artifact_logic':r.reference(panel,'_logic','AlchemyGameLogic'),
            'receipt':receipt,'handle_token':r.integer(panel,'<HandleToken>k__BackingField'),
            'prototype_id':r.integer(panel,'_selectedProtoItemId'),'reforge_uid':r.integer(panel,'_reforgeTargetUid')}

def artifact_readback(r):
    return {'artifacts':[x for x in r.inventory() if x.get('runtime_class')=='ArtifactBagItem'],
            'alchemy':r.object_summary('alchemy')}

def force_artifact_score(session):
    r=session.reader;ctx=alchemy_context(r);session.alchemy_session=ctx
    r.objects.update({k:ctx[k] for k in ('artifact_panel','artifact_logic')})
    for target,name,codes,result in [('artifact_logic','set_Score',[8],1),
        ('artifact_panel','RenderScore',[],1),('artifact_panel','UpdateButtons',[],1),
        ('artifact_panel','CanCompleteCurrentAlchemy',[],2)]:session.method(target,name,codes,result)
    before=r.integer(ctx['artifact_logic'],'<Score>k__BackingField')
    session.invoke('artifact_logic','set_Score',[8],[struct.pack('<i',999)])
    session.invoke('artifact_panel','RenderScore',[],[])
    session.invoke('artifact_panel','UpdateButtons',[],[])
    after=r.integer(ctx['artifact_logic'],'<Score>k__BackingField')
    ready=session.number('artifact_panel','CanCompleteCurrentAlchemy',2)
    result={'before':before,'after':after,'completion_ready':ready,'session_token':ctx['handle_token'],
            'prototype_id':ctx['prototype_id'],'settlement_invoked':False,'verified':after==999}
    (pathlib.Path(__file__).parent/'last_artifact_score.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result
