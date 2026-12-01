"""Local file mailbox for the user's outside-sandbox inspection process."""
import pathlib, json, time, os, uuid, datetime, traceback

ROOT=pathlib.Path(__file__).parent
MAILBOX=ROOT/'bridge'

def refresh_runtime_modules():
    """Development-only reload of fixed local modules, never request-supplied code."""
    import importlib
    for name in ('native','runtime_probe','object_probe','readonly_runtime','ui_locator','service',
                 'main_thread_probe','live_items','learning','live_minigames','core_inspect','live_core'):
        importlib.reload(importlib.import_module(name))

def atomic_json(path,value):
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    os.replace(temporary,path)

def validate_request(value):
    if not isinstance(value,dict): raise ValueError('Invalid mailbox request')
    expected=({'id','operation','parameters'} if value.get('operation')=='item_add' else
              {'id','operation','feature','parameters'} if value.get('operation')=='core' else {'id','operation'})
    if set(value)!=expected: raise ValueError('Invalid mailbox request')
    identity=value['id']
    if not isinstance(identity,str) or str(uuid.UUID(identity))!=identity: raise ValueError('Invalid request ID')
    if value['operation'] not in ('objects','inspect','window_thread','state','item_add','core','core_test','stop'): raise ValueError('Unsupported bridge operation')
    if value['operation']=='core':
        import importlib,live_core,service
        importlib.reload(service);importlib.reload(live_core)
        from live_core import SUPPORTED
        from service import Backend
        if value['feature'] not in SUPPORTED:raise ValueError('Unsupported core feature')
        if not isinstance(value['parameters'],dict):raise ValueError('Invalid core parameters')
        Backend().prepare(value['feature'],value['parameters'])
    if value['operation']=='item_add':
        params=value['parameters']
        if not isinstance(params,dict) or set(params)!={'item_id','count'}: raise ValueError('Invalid item parameters')
        from live_items import validate_add
        validate_add(params['item_id'],params['count'])
    return identity,value['operation']

def enqueue(operation,parameters=None,feature=None):
    request={'id':str(uuid.uuid4()),'operation':operation}
    if parameters is not None: request['parameters']=parameters
    if feature is not None: request['feature']=feature
    validate_request(request)
    MAILBOX.mkdir(exist_ok=True)
    atomic_json(MAILBOX/(request['id']+'.request.json'),request)
    return request['id']

def serve(pid):
    import importlib
    from native import Process
    from runtime_probe import inspect,validate_build
    from object_probe import inspect_objects
    from main_thread_probe import inspect_main_thread
    from readonly_runtime import RuntimeReader
    MAILBOX.mkdir(exist_ok=True); validate_build(ROOT,pid)
    process=Process(pid,invoke=True)
    if not process.api: process.close(); raise RuntimeError('Selected process is not the Unity game process')
    process.close()
    from connection import ensure_reports
    connection=ensure_reports(pid,lambda message:print(message,flush=True))
    status={'pid':pid,'worker_pid':os.getpid(),'bridge_version':6,'connection':connection,'state':'ready','allowed_operations':['objects','inspect','window_thread','state','item_add','core','core_test','stop'],
            'gameplay_writes_enabled':True,'enabled_mutations':['item_add','allowlisted_core_commands'],'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    atomic_json(MAILBOX/'status.json',status)
    print('Local inspection bridge ready. Keep this terminal open; Ctrl+C stops it.',flush=True)
    try:
        while True:
            status['heartbeat_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
            atomic_json(MAILBOX/'status.json',status)
            for path in sorted(MAILBOX.glob('*.request.json')):
                try:
                    if path.stat().st_size>4096: raise ValueError('Mailbox request too large')
                    request=json.loads(path.read_text(encoding='utf8')); identity,operation=validate_request(request)
                    if path.name!=identity+'.request.json': raise ValueError('Request filename mismatch')
                except Exception as error:
                    rejected=path.with_name(path.name.replace('.request.json','.rejected.json'))
                    os.replace(path,rejected)
                    name_id=path.name.removesuffix('.request.json')
                    try:valid_name=str(uuid.UUID(name_id))==name_id
                    except ValueError:valid_name=False
                    if valid_name:atomic_json(MAILBOX/(name_id+'.response.json'),{'id':name_id,'ok':False,'error':str(error),'mutation_attempted':False})
                    print('Rejected request: '+str(error),flush=True)
                    continue
                claimed=path.with_name(identity+'.running.json'); os.replace(path,claimed)
                status['state']='busy'; status['request']=identity; status['operation']=operation
                atomic_json(MAILBOX/'status.json',status)
                print('Request: '+operation,flush=True)
                try:
                    if operation=='stop':
                        atomic_json(MAILBOX/(identity+'.response.json'),{'id':identity,'ok':True,'stopped':True}); return
                    progress=lambda message:print(message,flush=True)
                    refresh_runtime_modules()
                    if operation=='objects':
                        from object_probe import inspect_objects
                        report=inspect_objects(pid,progress)
                        summary={'player_and_bag_resolved':report.get('player_and_bag_resolved',False),'objects':report.get('objects',{})}
                    elif operation=='inspect':
                        from runtime_probe import inspect
                        report=inspect(pid,progress)
                        summary={'runtime_metadata_verified':report.get('runtime_metadata_verified',False)}
                    elif operation=='window_thread':
                        import main_thread_probe
                        report=importlib.reload(main_thread_probe).inspect_main_thread(pid); summary=report
                    elif operation=='item_add':
                        import main_thread_probe, live_items
                        importlib.reload(main_thread_probe)
                        module=importlib.reload(live_items)
                        report=module.add_item(pid,**request['parameters']); summary=report
                    elif operation in ('core','core_test'):
                        import main_thread_probe,live_items,live_core
                        importlib.reload(main_thread_probe);importlib.reload(live_items)
                        module=importlib.reload(live_core)
                        report=(module.self_test(pid) if operation=='core_test' else module.execute_core(pid,request['feature'],request['parameters']))
                        summary=report
                    else:
                        from readonly_runtime import RuntimeReader
                        reader=RuntimeReader(pid)
                        try: report=reader.snapshot()
                        finally: reader.close()
                        atomic_json(ROOT/'runtime_state.json',report)
                        summary={'player_name':report['player_name'],'objects':report['objects'],'inventory_slots':len(report['inventory'])}
                    atomic_json(MAILBOX/(identity+'.response.json'),{'id':identity,'ok':True,'operation':operation,'summary':summary})
                    print(json.dumps(summary,ensure_ascii=False),flush=True)
                except Exception as error:
                    atomic_json(MAILBOX/(identity+'.response.json'),{'id':identity,'ok':False,'operation':operation,'error':str(error),'traceback':traceback.format_exc()})
                    print('Inspection failed: '+str(error),flush=True)
                finally:
                    status['state']='ready'; status.pop('request',None); status.pop('operation',None)
                    atomic_json(MAILBOX/'status.json',status)
            from feature_locks import tick
            tick(pid)
            time.sleep(0.1)
    except KeyboardInterrupt: print('Inspection bridge stopped.',flush=True)
    finally:
        from feature_locks import close
        close()
        from persistent_transport import close_all
        close_all()
        status['state']='stopped'; atomic_json(MAILBOX/'status.json',status)
