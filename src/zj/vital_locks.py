"""Periodic native resource restoration; distinct from damage immunity."""
import json,math,pathlib,time

RESOURCES={'basic.infinite_health':'Health','basic.infinite_mana':'Mana','basic.infinite_stamina':'Stamina'}
STATE={name:{'enabled':False,'status':'disabled','restores':0} for name in RESOURCES}
SESSION=None
NEXT=0

def save():
    (pathlib.Path(__file__).parent/'vital_lock_state.json').write_text(json.dumps(STATE,ensure_ascii=False,indent=2),encoding='utf8')

def session_for(pid):
    global SESSION
    from live_core import CoreSession
    if SESSION is not None:
        fresh=SESSION.reader._resolve()
        if SESSION.pid!=pid or fresh['combat']!=SESSION.reader.objects['combat']:
            SESSION.close();SESSION=None
    if SESSION is None:SESSION=CoreSession(pid)
    return SESSION

def restore_if_needed(session,resource,state):
    current=session.number('combat','GetCurrent'+resource,12)
    maximum=session.number('combat','GetMax'+resource,12)
    if not all(math.isfinite(x) for x in (current,maximum)) or maximum<=0:
        raise RuntimeError('Invalid effective resource values')
    restored=False
    if current<maximum-1e-4:
        # Resolve/validate before invoking. Uses equipped/buffed effective max.
        session.method('combat','Restore'+resource+'ToMax',[],1)
        session.invoke('combat','Restore'+resource+'ToMax',[],[])
        restored=True
    after=session.number('combat','GetCurrent'+resource,12) if restored else current
    verified=math.isclose(after,maximum,rel_tol=1e-5,abs_tol=1e-4) if restored else after>=maximum-1e-4
    if not verified:raise RuntimeError('Resource restoration not confirmed; lock stopped')
    result={'before':current,'after':after,'effective_max':maximum,'restored':restored,'verified':verified}
    state.update({'last_result':result,'status':'watching','restores':state['restores']+int(restored)})
    return result

def configure(pid,feature,enabled):
    global NEXT
    if feature not in RESOURCES or type(enabled) is not bool:raise ValueError('Invalid resource lock')
    state=STATE[feature];state.update({'enabled':False,'status':'disabled','pid':pid});state.pop('error',None)
    result=None
    if enabled:
        try:result=restore_if_needed(session_for(pid),RESOURCES[feature],state)
        except Exception as exc:
            state.update({'status':'error','error':str(exc)});save();raise
        state['enabled']=True
    NEXT=0;save()
    return {'feature':feature,'enabled':enabled,'verified':True,'initial_check':result,
            'scope':'periodic native restoration; does not prevent fatal damage'}

def tick(pid):
    global NEXT
    active=[(feature,state) for feature,state in STATE.items() if state['enabled'] and state['pid']==pid]
    if not active or time.monotonic()<NEXT:return
    NEXT=time.monotonic()+.35
    try:
        session=session_for(pid)
        for feature,state in active:restore_if_needed(session,RESOURCES[feature],state)
        save()
    except Exception as exc:
        for _,state in active:state.update({'enabled':False,'status':'error','error':str(exc)})
        close_session();save();print('Resource locks stopped: '+str(exc),flush=True)

def close_session():
    global SESSION
    if SESSION is not None:SESSION.close();SESSION=None

def close():
    close_session()
    for state in STATE.values():state.update({'enabled':False,'status':'disabled'})

