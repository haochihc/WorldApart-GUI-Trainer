"""Use the game's nullable debug rate override, preserving its previous value."""
import json,pathlib,struct
from ui_locator import game_manager

ORIGINAL=globals().get('ORIGINAL',{})

def manager(r):
    try:return game_manager(r,'StealManager')
    except RuntimeError:pass
    report=json.loads((pathlib.Path(__file__).parent/'runtime_probe.json').read_text(encoding='utf8'))
    if report['pid']!=r.pid or report['metadata_sha256']!=r.fingerprint:raise RuntimeError('Steal metadata is stale')
    row=next(x for x in report['classes'] if x['name']=='Game.StealManager' and x.get('found'))
    cl=int(row['address'],16)
    if r.class_name(cl)!='StealManager':raise RuntimeError('Steal class no longer matches')
    f=r.fields(cl).get('lazyInstance')
    if not f or not f['static']:raise RuntimeError('Steal singleton route is unavailable')
    data=r.process.pointer(f['declaring_class']+r.static_offset)
    lazy=r.process.pointer(data+f['offset']) if data else 0
    if not lazy:raise RuntimeError('Open a theft interaction once to initialize the game stealing manager')
    value=r.reference(lazy,'_value','StealManager')
    if not value:raise RuntimeError('Open a theft interaction once to initialize the game stealing manager')
    return value

def bind(session):
    try:obj=manager(session.reader)
    except RuntimeError as error:
        if 'initialize' not in str(error):raise
        # Use the game's own lazy singleton getter on its attached window thread.
        report=json.loads((pathlib.Path(__file__).parent/'runtime_probe.json').read_text(encoding='utf8'))
        row=next(x for x in report['classes'] if x['name']=='Game.StealManager' and x.get('found'))
        p=session.process;cl=int(row['address'],16)
        method,_=p.call('il2cpp_class_get_method_from_name',cl,'get_Instance',0)
        if not method:raise RuntimeError('Game stealing singleton getter missing')
        flags,_=p.call('il2cpp_method_get_flags',method,b'\0'*4)
        rt,_=p.call('il2cpp_method_get_return_type',method);code,_=p.call('il2cpp_type_get_type',rt)
        if not flags&16 or code not in (18,21):raise RuntimeError('Steal singleton signature changed')
        if session.reader._resolve()['player']!=session.reader.objects['player']:raise RuntimeError('Loaded save changed')
        from live_items import _call
        result=_call(p,session.user,session.window,method,0,[])
        obj=int(result['returned_object'],16)
        if not obj or session.reader.object_name(obj)!='StealManager' or manager(session.reader)!=obj:
            raise RuntimeError('Steal manager initialization was not confirmed')
    session.reader.objects['steal']=obj

def state(session):
    bind(session)
    active=session.number('steal','get_HasDebugSuccessRateOverride',2)
    return {'has_override':active,'rate':session.number('steal','get_DebugSuccessRateOverride',12) if active else None}

def apply(session,enabled):
    from persistent_transport import birth
    before=state(session);key=(session.pid,birth(session.process),session.reader.objects['steal'])
    method=session.method('steal','SetDebugSuccessRateOverride',[21],1)
    p=session.process;tp,_=p.call('il2cpp_method_get_param',method,0);cl,_=p.call('il2cpp_class_from_il2cpp_type',tp)
    size,_=p.call('il2cpp_class_value_size',cl,b'\0'*4);fields=session.reader.fields(cl)
    if size!=8 or any(fields[n]['offset']!=offset or fields[n]['type_code']!=code for n,offset,code in [('hasValue',16,2),('value',20,12)]):
        raise RuntimeError('Nullable float layout changed')
    if enabled:
        ORIGINAL.setdefault(key,before);target={'has_override':True,'rate':1.0}
    else:target=ORIGINAL.get(key,{'has_override':False,'rate':None})
    raw=struct.pack('<?3xf',target['has_override'],target['rate'] or 0.0)
    session.invoke('steal','SetDebugSuccessRateOverride',[21],[raw])
    after=state(session);verified=after==target
    if not enabled and verified:ORIGINAL.pop(key,None)
    report={'feature':'basic.steal_success','enabled':enabled,'before':before,'after':after,'verified':verified,
            'scope':'success rate override; theft eligibility and actual attempt still require gameplay verification'}
    (pathlib.Path(__file__).parent/'last_steal_override.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report

def close_all():
    from live_core import CoreSession
    from persistent_transport import birth
    for key in list(ORIGINAL):
        session=None
        try:
            session=CoreSession(key[0])
            if birth(session.process)==key[1] and manager(session.reader)==key[2]:apply(session,False)
        except (OSError,RuntimeError,ValueError):pass
        finally:
            if session:session.close()
            ORIGINAL.pop(key,None)
