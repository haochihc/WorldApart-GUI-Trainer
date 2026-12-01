"""Bridge-owned resource maintenance, with metadata checked game calls."""
import time,json,pathlib
STATES={name:{'enabled':False,'status':'disabled'} for name in ['basic.infinite_spirit_stones','basic.harvest_no_cooldown','basic.interaction_uses']}
NEXT=0
SESSION=None

def configure(pid,feature,enabled):
    if feature not in STATES or type(enabled) is not bool:raise ValueError('Invalid maintenance lock')
    STATES[feature]={'enabled':enabled,'pid':pid,'status':'watching' if enabled else 'disabled'}
    return {'feature':feature,'enabled':enabled,'verified':True,'scope':'lock configuration; effect separately read back by polling'}

def tick(pid):
    global NEXT,SESSION
    active=[(feature,state) for feature,state in STATES.items() if state['enabled'] and state['pid']==pid]
    if not active or time.monotonic()<NEXT:return
    NEXT=time.monotonic()+.8
    from live_core import CoreSession
    try:
        if SESSION is not None and (SESSION.pid!=pid or SESSION.reader._resolve()['player']!=SESSION.reader.objects['player']):
            SESSION.close();SESSION=None
        if SESSION is None:SESSION=CoreSession(pid)
        for feature,state in active:
            if feature=='basic.infinite_spirit_stones':
                from live_money import count,set_count
                actual=count(SESSION)
                state['last_result']=set_count(SESSION,999999999) if actual<999999999 else {'count':actual,'verified':True}
            elif feature=='basic.harvest_no_cooldown':
                from live_harvest import clear
                state['last_result']=clear(SESSION)
            else:
                from live_interactions import reset
                state['last_result']=reset(SESSION)
            if not state['last_result']['verified']:raise RuntimeError('Maintenance readback failed')
        (pathlib.Path(__file__).parent/'economy_lock_state.json').write_text(json.dumps(STATES,ensure_ascii=False,indent=2),encoding='utf8')
    except Exception as exc:
        for _,state in active:state.update({'enabled':False,'status':'error','error':str(exc)})
        if SESSION:SESSION.close();SESSION=None
        print('Maintenance locks stopped: '+str(exc),flush=True)

def close():
    global SESSION
    if SESSION:SESSION.close();SESSION=None
    for state in STATES.values():state.update({'enabled':False,'status':'disabled'})
