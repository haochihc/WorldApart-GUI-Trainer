"""Local bridge-owned toggles. Poll read-only; invoke only after a score change."""
import pathlib,json,time

STATE=globals().get('STATE',{'enabled':False,'pid':None,'reader':None,'session_key':None,'last_score':None,
       'status':'disabled','last_result':None,'updates':0})

def status():
    return {k:v for k,v in STATE.items() if k not in ('reader','session_key')}

def configure(pid,enabled):
    if type(enabled) is not bool:raise ValueError('Enabled must be boolean')
    close_artifact()
    STATE.update({'enabled':enabled,'pid':pid,'status':'waiting_for_score_change' if enabled else 'disabled',
                  'last_result':None,'updates':0})
    return {'feature':'basic.complete_artifact','enabled':enabled,'verified':True,
            'verification_scope':'toggle_state_only','settlement_invoked':False}

def close():
    from automatic_features import close as close_automatic
    close_automatic()
    from economy_locks import close as close_economy
    close_economy()
    from vital_locks import close as close_vitals
    close_vitals()
    from exploration_gain import close_all as close_exploration
    close_exploration()
    close_artifact()

def close_artifact():
    if STATE['reader'] is not None:STATE['reader'].close()
    STATE.update({'reader':None,'enabled':False,'session_key':None,'last_score':None,'status':'disabled'})

def tick(pid):
    from automatic_features import tick as tick_automatic
    tick_automatic(pid)
    from economy_locks import tick as tick_economy
    tick_economy(pid)
    from vital_locks import tick as tick_vitals
    tick_vitals(pid)
    from exploration_gain import tick as tick_exploration
    tick_exploration(pid)
    if not STATE['enabled'] or STATE['pid']!=pid:return
    from readonly_runtime import RuntimeReader
    from live_minigames import alchemy_context,force_artifact_score
    try:
        if STATE['reader'] is None:STATE['reader']=RuntimeReader(pid)
        r=STATE['reader'];r.objects=r._resolve()
        try:ctx=alchemy_context(r)
        except RuntimeError:
            STATE['status']='waiting_for_active_crafting';STATE['session_key']=None;STATE['last_score']=None
            return
        key=(r.objects['player'],ctx['artifact_logic'],ctx['receipt'],ctx['handle_token'])
        if STATE['session_key']!=key:
            STATE['session_key']=key;STATE['last_score']=0
        score=r.integer(ctx['artifact_logic'],'<Score>k__BackingField')
        if r.integer(ctx['artifact_panel'],'_isPlayingFlyInAnimation'):return
        if score==STATE['last_score'] or score==999:
            STATE['last_score']=score;STATE['status']='waiting_for_score_change';return
        # Only change the score; completion and reward delivery remain player actions.
        from live_core import CoreSession
        session=CoreSession(pid)
        try:
            check=alchemy_context(session.reader)
            if (session.reader.objects['player'],check['artifact_logic'],check['receipt'],check['handle_token'])!=key:
                raise RuntimeError('Crafting session changed before score update')
            result=force_artifact_score(session)
        finally:session.close()
        STATE['last_result']=result;STATE['last_score']=result['after'];STATE['updates']+=1
        if not result['verified']:raise RuntimeError('Score update not confirmed')
        STATE['status']='score_999_ready'
        print('Artifact score updated: '+json.dumps(result,ensure_ascii=False),flush=True)
        (pathlib.Path(__file__).parent/'feature_lock_state.json').write_text(json.dumps(status(),ensure_ascii=False,indent=2),encoding='utf8')
    except Exception as exc:
        close_artifact();STATE['status']='error';STATE['error']=str(exc)
        print('Artifact score lock stopped: '+str(exc),flush=True)
        (pathlib.Path(__file__).parent/'feature_lock_state.json').write_text(json.dumps(status(),ensure_ascii=False,indent=2),encoding='utf8')
