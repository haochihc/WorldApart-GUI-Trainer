"""Switches consume each minigame session/book-state at most once."""
import time,struct
FEATURES={'basic.complete_dual':'dual_panel','basic.complete_pill':'pill_panel','basic.learn_inventory':'learn'}
STATES={key:{'enabled':False,'status':'disabled','seen':set()} for key in FEATURES}
NEXT=0
def configure(pid,feature,enabled):
    if feature not in FEATURES or type(enabled) is not bool:raise ValueError('Invalid automatic switch')
    STATES[feature]={'enabled':enabled,'status':'watching' if enabled else 'disabled','pid':pid,'seen':set()}
    return {'feature':feature,'enabled':enabled,'verified':True,'scope':'automatic switch configuration; game results checked for each active session'}
def tick(pid):
    global NEXT
    active=[(key,state) for key,state in STATES.items() if state['enabled'] and state['pid']==pid]
    if not active or time.monotonic()<NEXT:return
    NEXT=time.monotonic()+.6
    from live_core import CoreSession
    from live_minigames import quick_context,complete_quick
    session=None
    try:
        session=CoreSession(pid);r=session.reader
        for feature,state in active:
            try:
                kind=FEATURES[feature]
                if kind=='learn':
                    from learning import learn_inventory,learned_state
                    # Do not interfere with a manual learning session.
                    from live_minigames import active_panel
                    try:active_panel(r,'LearnGongfaPanel');continue
                    except RuntimeError:pass
                    books=[(x['uid'],x['count']) for x in r.inventory() if x.get('runtime_class')=='GongfaBagItem']
                    if not books:continue
                    learned=learned_state(r)
                    field=r.field(r.objects['combat'],'<CurrentLayerId>k__BackingField')
                    if field['type_code'] not in (8,17):raise RuntimeError('境界字段类型不匹配')
                    realm=struct.unpack('<i',r.process.read(r.objects['combat']+field['offset'],4))[0]
                    key=(r.objects['player'],tuple(books),repr(learned),realm)
                else:
                    try:panel,token=quick_context(r,kind)
                    except RuntimeError:continue # No ready session or already settled.
                    key=(r.objects['player'],panel,token)
                if key in state['seen']:continue
                state['seen'].add(key) # Never retry a submitted session after an unknown result.
                if len(state['seen'])>2000:raise RuntimeError('自动会话记录已满，请关闭后重新开启')
                result=learn_inventory(session) if kind=='learn' else complete_quick(session,kind)
                if not result.get('verified'):raise RuntimeError(result.get('error','自动结算读回未确认'))
                state['last_result']=result
            except Exception as error:state.update({'enabled':False,'status':'error','error':str(error)})
    except Exception as error:
        for _,state in active:state.update({'enabled':False,'status':'error','error':str(error)})
    finally:
        if session:session.close()
def close():
    for state in STATES.values():state.update({'enabled':False,'status':'disabled','seen':set()})
