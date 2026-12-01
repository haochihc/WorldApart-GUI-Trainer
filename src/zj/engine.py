"""Packaged JSON-lines backend for the native Windows UI."""
import sys,os,json,queue,threading,pathlib,time,uuid,traceback,argparse
from catalog import Catalog,localize
from service import Backend,EXECUTION_STATES
from live_core import SUPPORTED,execute_core,CoreSession
ROOT=pathlib.Path(__file__).parent

def catalog_info():
    cat=Catalog();features=list(Backend().features.values())
    for feature in features:feature['available']=feature['id']=='items.add' or feature['id'] in SUPPORTED and feature['verification'] in EXECUTION_STATES
    return {'features':features,'bags':[{**x,'name':localize(x['typeName'])} for x in cat.bags.values()],
            'types':[{**x,'name':localize(x['typeName'])} for x in cat.types.values()],
            'items':[x for x in cat.search(include_hidden=True) if not x['ea_placeholder']],
            'attributes':[{'id':x['id'],'name':localize(x.get('name',x.get('attributeName',x['id'])))} for x in cat.table('tbattribute')],
            'artifact_passives':[{'id':x['id'],'name':str(x['id'])+' · '+localize(x['desc'])+' · '+x.get('remark',''),'description':localize(x['desc'])} for x in cat.table('tbalchemyartifactaffixpool') if not any(word in x.get('remark','') for word in ('待程序支持','待启用'))],
            'npc_skills':__import__('npc_details').skill_catalog(cat),
            'reputation_targets':__import__('live_reputation').targets(cat),
            'build':json.loads((ROOT/'build.json').read_text(encoding='utf8'))}

def cleanup():
    from feature_locks import close
    from live_time import close_all as restore_time
    from persistent_transport import close_all
    from live_steal import close_all as restore_steal
    from combat_switches import close_all as restore_combat
    from revision_hooks import close_all as restore_npc
    from gain_hooks import close_all as restore_gains
    from exploration_gain import close_all as restore_exploration
    errors=[]
    for action in (close,restore_time,restore_steal,restore_combat,restore_npc,restore_gains,restore_exploration,close_all):
        try:action()
        except Exception as error:errors.append(str(error))
    if errors:raise RuntimeError('关闭恢复异常：'+'；'.join(errors))

def lock_errors():
    from economy_locks import STATES
    from vital_locks import STATE as vitals
    from feature_locks import status
    from automatic_features import STATES as automatic
    from exploration_gain import STATE as exploration
    states={**STATES,**vitals,**automatic,'basic.complete_artifact':status(),
            'basic.infinite_exploration_exp':exploration}
    return {feature:str(state.get('error','持续功能已停止')) for feature,state in states.items() if state.get('status')=='error'}

def validate(value):
    if not isinstance(value,dict):raise ValueError('请求必须为JSON对象')
    identity=value.get('id');uuid.UUID(identity)
    operation=value.get('operation')
    allowed={'info','connect','diagnostics','command','read','inventory','npcs','quit','status','artifact_details','artifact_update','npc_details','npc_attribute_update'}
    if operation not in allowed:raise ValueError('不支持的操作')
    expected={'id','operation'} | ({'feature','parameters'} if operation in ('command','read') else {'parameters'} if operation in ('artifact_details','artifact_update','npc_details','npc_attribute_update') else set())
    if set(value)!=expected:raise ValueError('请求字段不匹配')
    if operation in ('command','read'):
        feature=value['feature'];Backend().prepare(feature,value['parameters'])
        if feature!='items.add' and feature not in SUPPORTED:raise ValueError('这个功能还没有接通')
    if operation=='artifact_details':
        parameters=value['parameters']
        if not isinstance(parameters,dict) or set(parameters)!={'uid'} or type(parameters['uid']) is not int or not 1<=parameters['uid']<=9223372036854775807:
            raise ValueError('法宝必须使用当前背包中唯一UID定位')
    if operation=='artifact_update':
        from live_artifacts import validate_update
        validate_update(value['parameters'])
    if operation=='npc_details':
        from npc_details import validate_eid
        validate_eid(value['parameters'])
    if operation=='npc_attribute_update':
        from npc_attribute_hook import validate as validate_npc_attribute
        validate_npc_attribute(value['parameters'])
    return identity,operation

def serve():
    output=sys.stdout
    if hasattr(output,'reconfigure'):output.reconfigure(encoding='utf8')
    if hasattr(sys.stdin,'reconfigure'):sys.stdin.reconfigure(encoding='utf8')
    if hasattr(sys.stderr,'reconfigure'):sys.stderr.reconfigure(encoding='utf8')
    sys.stdout=sys.stderr # Game diagnostics must not corrupt the JSON stream.
    def emit(value):output.write(json.dumps(value,ensure_ascii=False)+'\n');output.flush()
    requests=queue.Queue()
    def input_loop():
        try:
            for line in sys.stdin:
                if len(line)>8192:requests.put({'id':None,'operation':'invalid'});continue
                try:requests.put(json.loads(line))
                except ValueError:requests.put({'id':None,'operation':'invalid'})
        finally:requests.put(None)
    threading.Thread(target=input_loop,daemon=True).start();pid=None;game=None;reported_errors={}
    emit({'event':'ready'})
    try:
        while True:
            try:request=requests.get(timeout=.1)
            except queue.Empty:
                if pid:
                    from feature_locks import tick
                    tick(pid)
                    errors=lock_errors()
                    for feature,message in errors.items():
                        if reported_errors.get(feature)!=message:
                            emit({'event':'feature_stopped','feature':feature,'message':'持续功能已停止：'+message})
                    reported_errors=errors
                continue
            if request is None:return
            identity=request.get('id') if isinstance(request,dict) else None
            try:
                identity,operation=validate(request)
                if operation=='quit':cleanup();emit({'id':identity,'ok':True,'result':{'stopped':True}});return
                if operation=='info':result=catalog_info()
                elif operation=='diagnostics':
                    from connection_diagnostics import collect
                    result=collect(ROOT)
                elif operation=='connect':
                    cleanup();pid=None
                    from discovery import discover_game
                    from connection import ensure_reports
                    from readonly_runtime import RuntimeReader
                    game=discover_game();candidate=game['pid']
                    from runtime_probe import build_check
                    game['compatibility']=build_check(ROOT,candidate)
                    (ROOT/'connection_attempt.json').write_text(json.dumps(game,ensure_ascii=False,indent=2),encoding='utf8')
                    connection=ensure_reports(candidate,lambda message:emit({'event':'progress','message':'正在读取并校验游戏接口…'}))
                    if not connection['player_and_bag_resolved']:raise RuntimeError('游戏进程可读取，但尚未解析当前存档的主控角色和背包（阶段：'+connection['resolution_stage']+'）。进入存档后重新连接会重新扫描；若已进入存档仍失败，请导出运行日志，需检查对象布局。')
                    reader=RuntimeReader(candidate)
                    try:game['player_name']=reader.string(reader.reference(reader.objects['player'],'playerName'))
                    finally:reader.close()
                    pid=candidate;result=game
                elif operation=='status':result={'connected':bool(pid),'game':game}
                elif not pid:raise RuntimeError('请先启动游戏并进入存档，再连接游戏')
                elif operation=='command':
                    feature=request['feature'];parameters=request['parameters']
                    if feature=='items.add':
                        from live_items import add_item
                        result=add_item(pid,**parameters)
                    else:result=execute_core(pid,feature,parameters)
                    if not result.get('verified'):raise RuntimeError(result.get('error','本次修改没有得到游戏读回确认，请不要重复提交'))
                elif operation=='read':
                    session=CoreSession(pid)
                    try:result=session.read(request['feature'],request['parameters'])
                    finally:session.close()
                elif operation in ('npc_details','npc_attribute_update'):
                    from npc_details import details
                    from npc_attribute_hook import apply
                    session=CoreSession(pid)
                    try:
                        result=details(session,request['parameters']['npc_eid']) if operation=='npc_details' else apply(session,request['parameters'])
                        if operation=='npc_attribute_update' and not result['verified']:raise RuntimeError('NPC属性未通过读回确认')
                    finally:session.close()
                elif operation in ('artifact_details','artifact_update'):
                    from live_artifacts import details,replace
                    session=CoreSession(pid)
                    try:
                        result=details(session,request['parameters']['uid']) if operation=='artifact_details' else replace(session,request['parameters'])
                        if operation=='artifact_update' and not result['verified']:raise RuntimeError('法宝编辑未通过读回确认，请勿重复提交')
                    finally:session.close()
                else:
                    from readonly_runtime import RuntimeReader
                    reader=RuntimeReader(pid)
                    try:
                        if operation=='inventory':result=reader.inventory()
                        elif operation=='npcs':
                            from npc_reader import npc_instances
                            result=npc_instances(reader,brief=True)
                    finally:reader.close()
                emit({'id':identity,'ok':True,'result':result})
            except Exception as exc:
                print(traceback.format_exc(),file=sys.stderr,flush=True)
                if isinstance(request,dict) and request.get('operation')=='connect':
                    try:
                        from connection_diagnostics import collect
                        (ROOT/'connection_diagnostics.json').write_text(json.dumps(collect(ROOT),ensure_ascii=False,indent=2),encoding='utf8')
                    except Exception as diagnostic_error:print('Connection diagnostics failed: '+str(diagnostic_error),file=sys.stderr,flush=True)
                emit({'id':identity,'ok':False,'error':str(exc)})
    finally:cleanup()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--self-check',type=pathlib.Path);args=parser.parse_args()
    if args.self_check:
        info=catalog_info()
        args.self_check.write_text(json.dumps({'frozen':bool(getattr(sys,'frozen',False)),'items':len(info['items']),
                     'available_features':[x['id'] for x in info['features'] if x['available']],
                     'unavailable_features':[x['id'] for x in info['features'] if not x['available']]},ensure_ascii=False,indent=2),encoding='utf8')
    else:serve()

if __name__=='__main__':main()
