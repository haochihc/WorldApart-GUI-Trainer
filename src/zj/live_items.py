"""Allowlisted live item addition with fresh object resolution and inventory readback."""
import ctypes as c
import json, pathlib, struct, time
from catalog import Catalog
from native import Process, exports
from readonly_runtime import RuntimeReader
from main_thread_probe import game_window, callback_code, worker_code, item_add_signature
from runtime_probe import validate_build

ROOT=pathlib.Path(__file__).parent

def validate_add(item_id,count):
    if type(item_id) is not int or type(count) is not int: raise ValueError('Item ID and count must be integers')
    if not 1<=count<=100000: raise ValueError('Count must be between 1 and 100000')
    item=Catalog().item(item_id)
    if item.get('ea_placeholder'): raise ValueError('Item description explicitly marks unfinished EA content')
    return item

def _call(p,user,window,method,obj,parameters,unbox=False,result_format='<q',allow_null=False):
    from persistent_transport import call
    return call(p,user,window,method,obj,parameters,unbox,result_format,allow_null)

def _call_single(p,user,window,method,obj,parameters,unbox=False,result_format='<q',allow_null=False):
    """Private transport; callers resolve one of the fixed BagModel methods below."""
    modules={pathlib.Path(x['path']).name.lower():x for x in p.modules}
    if result_format not in ('<q','<i','<f','<?'): raise ValueError('Unsupported boxed return layout')
    def address(dll,name):
        module=modules[dll]; return module['base']+exports(module['path'])[name]
    allocation=p.allocate(8192); control=allocation+4096; scratch=control+128
    arguments=control+256; cursor=control+512; payload=bytearray(8192)
    for index,value in enumerate(parameters):
        pointer=0
        if value is not None:
            pointer=cursor; payload[cursor-allocation:cursor-allocation+len(value)]=value
            cursor+=(len(value)+7)//8*8
        struct.pack_into('<Q',payload,arguments-allocation+index*8,pointer)
    if cursor>allocation+8192: raise ValueError('Parameter buffer overflow')
    job={'thread_id':window['thread_id'],'method':method,'object':obj,'arguments':arguments,
         'invoke':p.api['il2cpp_runtime_invoke'],'unbox':p.api['il2cpp_object_unbox'] if unbox else None}
    code=callback_code(scratch,p.api['il2cpp_thread_current'],address('user32.dll','CallNextHookEx'),job)
    worker=worker_code(control,allocation,window['thread_id'],address('user32.dll','SetWindowsHookExW'),
                       address('user32.dll','UnhookWindowsHookEx'),address('kernelbase.dll','Sleep'),address('kernelbase.dll','GetLastError'))
    if len(code)>1024 or len(worker)>1024: raise ValueError('Code buffer overflow')
    payload[:len(code)]=code; payload[1024:1024+len(worker)]=worker
    p.write_bridge_buffer(allocation,bytes(payload)); thread=None
    result={'completed':False,'hook_removed':False,'retained_buffer_bytes':8192}
    try:
        thread=p.k.CreateRemoteThread(p.handle,None,0,allocation+1024,None,0,None)
        if not thread: raise c.WinError(c.get_last_error())
        deadline=time.monotonic()+5
        while not p.pointer(control+16) and time.monotonic()<deadline: time.sleep(0.02)
        if not p.pointer(control+16) or not p.pointer(control):
            raise RuntimeError('Hook installation failed; Windows error '+str(p.pointer(control+8)))
        if not user.PostMessageW(window['handle'],0,0,0): raise c.WinError(c.get_last_error())
        deadline=time.monotonic()+10
        while not p.pointer(scratch+48) and time.monotonic()<deadline: time.sleep(0.02)
        tid,hits,attached,returned,unboxed,exception,done=struct.unpack('<7Q',p.read(scratch,56))
        result.update({'completed':bool(done),'thread_id':tid,'thread_matches':tid==window['thread_id'],
                       'attached_thread':bool(attached),'exception':hex(exception),'returned_object':hex(returned)})
        if not done or tid!=window['thread_id'] or not attached:
            raise RuntimeError('Game-thread call not completed; do not retry a mutation automatically')
        if exception:
            detail=''
            inspector=None
            try:
                inspector=RuntimeReader(p.pid)
                message=inspector.string(inspector.reference(exception,'_message'))
                detail=inspector.object_name(exception)+': '+message
            except Exception:pass
            finally:
                if inspector:inspector.close()
            raise RuntimeError('Managed game exception: '+hex(exception)+(' ('+detail+')' if detail else ''))
        if unbox:
            if not unboxed and not (allow_null and not returned): raise RuntimeError('Query returned no boxed value')
            result['value']=struct.unpack(result_format,p.read(unboxed,struct.calcsize(result_format)))[0] if unboxed else None
            if result_format=='<q': result['int64']=result['value']
        return result
    finally:
        if thread:
            try:
                p.write_bridge_buffer(control+24,struct.pack('<Q',1))
                result['installer_completed']=p.k.WaitForSingleObject(thread,10000)==0
                result['hook_removed']=bool(struct.unpack('<I',p.read(control+32,4))[0])
                result['remove_error']=struct.unpack('<I',p.read(control+40,4))[0]
                if not result['installer_completed'] or (p.pointer(control) and not result['hook_removed']):
                    raise RuntimeError('Game-thread hook cleanup failed; stop further calls')
            finally: p.k.CloseHandle(thread)
        # Retain callback memory because an unhooked callback may still be unwinding.

def add_item(pid,item_id,count):
    info=validate_add(item_id,count); fingerprint=validate_build(ROOT,pid)
    user,window=game_window(pid); reader=RuntimeReader(pid); p=None
    report={'pid':pid,'metadata_sha256':fingerprint,'item_id':item_id,'name':info['name'],
            'requested_count':count,'verified':False,'mutation_attempted':False}
    try:
        p=Process(pid,invoke=True); bag=reader.objects['bag']; klass=reader.process.pointer(bag)
        signature=item_add_signature(p,klass); params=signature['parameters']
        if [x['name'] for x in params]!=['itemId','addCount','sourceType','context','onCommitted']:
            raise RuntimeError('Unrecognized AddItem signature')
        if params[0].get('size')!=4 or params[1]['code']!=8 or params[2].get('size')!=4:
            raise RuntimeError('Unverified primitive AddItem parameter layout')
        context=params[3]
        if context.get('type_name')!='System.Nullable`1' or not context.get('is_value_type') or not 1<=context.get('size',0)<=256:
            raise RuntimeError('Unverified nullable item context')
        if not any(x['name']=='hasValue' and x['offset']==16 for x in context.get('fields',[])):
            raise RuntimeError('Nullable context layout mismatch')
        if params[4].get('type_name')!='System.Action' or params[4].get('is_value_type'):
            raise RuntimeError('Unverified completion delegate')
        sources=[x['literal_value'] for x in params[2]['fields'] if x['name']=='GMCommand']
        if len(sources)!=1: raise RuntimeError('No verified GM item source')
        query,_=p.call('il2cpp_class_get_method_from_name',klass,'GetItemCount',1)
        rt,_=p.call('il2cpp_method_get_return_type',query); kind,_=p.call('il2cpp_type_get_type',rt)
        if kind!=10: raise RuntimeError('Item query return type mismatch')
        value=struct.pack('<i',item_id)
        before=_call(p,user,window,query,bag,[value],True)['int64']
        memory_before=sum(x['count'] for x in reader.inventory() if x.get('item_id')==item_id)
        if before!=memory_before: raise RuntimeError('Pre-add count does not match inventory')
        if reader._resolve()['bag']!=bag: raise RuntimeError('Loaded save changed before addition')
        report['before_count']=before; report['mutation_attempted']=True
        report['call']=_call(p,user,window,int(signature['method_info'],16),bag,
                             [value,struct.pack('<i',count),struct.pack('<i',sources[0]),bytes(context['size']),None])
        after=_call(p,user,window,query,bag,[value],True)['int64']
        inventory=reader.inventory(); memory_after=sum(x['count'] for x in inventory if x.get('item_id')==item_id)
        report.update({'after_count':after,'memory_after_count':memory_after,
                       'verified':after==memory_after==before+count,
                       'matching_slots':[x for x in inventory if x.get('item_id')==item_id]})
        return report
    except Exception as error:
        report['error']=str(error)
        return report
    finally:
        if p: p.close()
        reader.close()
        (ROOT/'last_item_add.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
