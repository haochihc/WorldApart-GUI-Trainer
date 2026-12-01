"""Probe the game's window thread without invoking gameplay methods or patching game code."""
import ctypes as c
from ctypes import wintypes as w
import struct, pathlib, json, time
from native import Process,exports
from runtime_probe import validate_build

def game_window(pid):
    user=c.WinDLL('user32',use_last_error=True)
    callbacktype=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    user.EnumWindows.argtypes=[callbacktype,w.LPARAM]
    user.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]; user.GetWindowThreadProcessId.restype=w.DWORD
    user.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
    user.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]; user.PostMessageW.restype=w.BOOL
    windows=[]
    @callbacktype
    def collect(hwnd,param):
        owner=w.DWORD(); tid=user.GetWindowThreadProcessId(hwnd,c.byref(owner))
        if owner.value==pid:
            name=c.create_unicode_buffer(256); user.GetClassNameW(hwnd,name,len(name))
            windows.append({'handle':hwnd,'thread_id':tid,'class':name.value})
        return True
    user.EnumWindows(collect,0)
    candidates=[x for x in windows if x['class']=='UnityWndClass']
    if len(candidates)!=1: raise RuntimeError('Expected one Unity game window: '+str(windows))
    return user,candidates[0]

def callback_code(scratch,thread_current,call_next,query=None):
    def movrax(value): return b'\x48\xb8'+struct.pack('<Q',value)
    # Preserve original callback arguments and Windows x64 stack alignment.
    code=bytearray(b'\x48\x83\xec\x48\x89\x4c\x24\x20\x48\x89\x54\x24\x28\x4c\x89\x44\x24\x30')
    dynamic=bool(query and query.get('dynamic'))
    if dynamic:code+=b'\x48\xc7\x44\x24\x38\x00\x00\x00\x00'
    code+=b'\x85\xc9\x0f\x8c'; negative=len(code); code+=b'\0'*4
    code+=movrax(scratch)+b'\x48\x83\x78\x08\x00\x0f\x85'; already=len(code); code+=b'\0'*4
    if dynamic:code+=b'\x48\x8b\x50\x68\x48\x89\x54\x24\x38'
    code+=b'\x65\x8b\x0c\x25\x48\x00\x00\x00\x89\x08' # DWORD thread ID from Windows TEB.
    code+=b'\x48\xc7\x40\x08\x01\x00\x00\x00'
    code+=movrax(thread_current)+b'\xff\xd0\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x89\x42\x10'
    query_branches=[]
    if query:
        # A single read-only bag query on an already attached, expected window thread.
        code+=b'\x48\x85\xc0\x0f\x84'; query_branches.append(len(code)); code+=b'\0'*4
        code+=b'\x81\x3a'+struct.pack('<I',query['thread_id'])+b'\x0f\x85'
        query_branches.append(len(code)); code+=b'\0'*4
        if dynamic:
            code+=movrax(scratch)+b'\x48\x8b\x48\x40\x48\x8b\x50\x48\x4c\x8b\x40\x50'
            code+=b'\x49\xb9'+struct.pack('<Q',scratch+40)
        else:
            for opcode,value in ((b'\x48\xb9',query['method']),(b'\x48\xba',query['object']),
                                 (b'\x49\xb8',query['arguments']),(b'\x49\xb9',scratch+40)):
                code+=opcode+struct.pack('<Q',value)
        code+=movrax(query['invoke'])+b'\xff\xd0\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x89\x42\x18'
        code+=b'\x48\x85\xc0\x0f\x84'; query_branches.append(len(code)); code+=b'\0'*4
        code+=b'\x48\x83\x7a\x28\x00\x0f\x85'; query_branches.append(len(code)); code+=b'\0'*4
        if dynamic:
            # Root a returned reference or one checked byref output before leaving
            # the attached game thread. The caller owns and frees the GC handle.
            code+=movrax(scratch)+b'\x48\xc7\x40\xc0\0\0\0\0\x48\x8b\x40\x70\x48\x85\xc0\x0f\x84'
            no_root=len(code);code+=b'\0'*4
            code+=b'\x48\xb9'+struct.pack('<Q',scratch)+b'\x48\x8b\x51\x78\x48\x8b\x49\x18\x48\x85\xd2\x0f\x84'
            direct=len(code);code+=b'\0'*4
            code+=b'\x48\x8b\x0a'
            struct.pack_into('<i',code,direct,len(code)-direct-4)
            code+=b'\x48\x85\xc9\x0f\x84';null_root=len(code);code+=b'\0'*4
            code+=b'\xba\x01\0\0\0\xff\xd0\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x89\x42\xc0'
            for branch in (no_root,null_root):struct.pack_into('<i',code,branch,len(code)-branch-4)
            code+=movrax(scratch)+b'\x48\x8b\x40\x58\x48\x85\xc0\x0f\x84'
            query_branches.append(len(code));code+=b'\0'*4
            code+=b'\x48\xb9'+struct.pack('<Q',scratch)+b'\x48\x8b\x49\x18\xff\xd0'
            code+=b'\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x89\x42\x20'
            # Boxed primitives may become unrooted after this callback returns.
            # Copy their padded eight-byte payload while still on the game thread.
            code+=b'\x48\x8b\x08\x48\x89\x4a\x38'
        elif query.get('unbox'):
            code+=b'\x48\x89\xc1'+movrax(query['unbox'])+b'\xff\xd0\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x89\x42\x20'
        complete=len(code)
        code+=movrax(scratch)+b'\x48\xc7\x40\x30\x01\x00\x00\x00'
        for branch in query_branches: struct.pack_into('<i',code,branch,complete-branch-4)
    next_offset=len(code)
    code+=b'\x31\xc9\x8b\x54\x24\x20\x4c\x8b\x44\x24\x28\x4c\x8b\x4c\x24\x30'
    code+=movrax(call_next)+b'\xff\xd0'
    if dynamic:
        # Publish quiescence only for this job, after downstream hooks return.
        # Preserve CallNextHookEx's RAX return value.
        code+=b'\x48\xba'+struct.pack('<Q',scratch)+b'\x48\x8b\x4c\x24\x38\x48\x85\xc9\x0f\x84'
        idle=len(code);code+=b'\0'*4
        code+=b'\x48\x3b\x4a\x68\x0f\x85'
        changed=len(code);code+=b'\0'*4
        code+=b'\x48\xc7\x42\x60\x01\x00\x00\x00'
        for branch in (idle,changed):struct.pack_into('<i',code,branch,len(code)-branch-4)
    code+=b'\x48\x83\xc4\x48\xc3'
    for branch in (negative,already): struct.pack_into('<i',code,branch,next_offset-branch-4)
    return bytes(code)

def worker_code(control,callback,tid,install,remove,sleep,last_error):
    """Keep the installing thread alive; install and remove on this same thread."""
    code=bytearray(b'\x48\x83\xec\x38'); labels={}; branches=[]
    def rax(value): code.extend(b'\x48\xb8'+struct.pack('<Q',value))
    def call(address): rax(address); code.extend(b'\xff\xd0')
    def control_rcx(): code.extend(b'\x48\xb9'+struct.pack('<Q',control))
    def jump(op,label):
        code.extend(op); branches.append((len(code),label)); code.extend(b'\0'*4)
    code.extend(b'\xb9\x03\x00\x00\x00\x48\xba'+struct.pack('<Q',callback))
    code.extend(b'\x45\x31\xc0\x41\xb9'+struct.pack('<I',tid))
    call(install); control_rcx(); code.extend(b'\x48\x89\x01\x48\x85\xc0')
    jump(b'\x0f\x85','installed')
    call(last_error); control_rcx(); code.extend(b'\x89\x41\x08')
    labels['installed']=len(code)
    control_rcx(); code.extend(b'\x48\xc7\x41\x10\x01\x00\x00\x00\x48\x83\x39\x00')
    jump(b'\x0f\x84','done')
    labels['loop']=len(code)
    control_rcx(); code.extend(b'\x48\x83\x79\x18\x00')
    jump(b'\x0f\x85','remove')
    code.extend(b'\xb9\x0a\x00\x00\x00'); call(sleep); jump(b'\xe9','loop')
    labels['remove']=len(code)
    control_rcx(); code.extend(b'\x48\x8b\x09'); call(remove)
    control_rcx(); code.extend(b'\x89\x41\x20\x85\xc0'); jump(b'\x0f\x85','done')
    call(last_error); control_rcx(); code.extend(b'\x89\x41\x28')
    labels['done']=len(code)
    control_rcx(); code.extend(b'\x48\xc7\x41\x30\x01\x00\x00\x00\x31\xc0\x48\x83\xc4\x38\xc3')
    for position,label in branches: struct.pack_into('<i',code,position,labels[label]-position-4)
    return bytes(code)

def item_add_signature(p,bagclass):
    def api(name,*args): return p.call(name,*args)[0]
    method=api('il2cpp_class_get_method_from_name',bagclass,'AddItem',5)
    if not method: raise RuntimeError('Missing AddItem overload')
    def describe(tp):
        code=api('il2cpp_type_get_type',tp); row={'code':code}
        if code in (17,18,21):
            klass=api('il2cpp_class_from_il2cpp_type',tp)
            name=api('il2cpp_class_get_name',klass); ns=api('il2cpp_class_get_namespace',klass)
            row['type_name']=(p.cstring(ns)+'.' if ns and p.cstring(ns) else '')+p.cstring(name)
            row['is_value_type']=bool(api('il2cpp_class_is_valuetype',klass))
            if row['is_value_type']:
                size,_=p.call('il2cpp_class_value_size',klass,b'\0'*4); row['size']=size
                fields=[]; iterator=b'\0'*8
                for _ in range(100):
                    field,iterator=p.call('il2cpp_class_get_fields',klass,iterator)
                    if not field: break
                    flags=api('il2cpp_field_get_flags',field)
                    fieldrow={'name':p.cstring(api('il2cpp_field_get_name',field)),
                              'offset':api('il2cpp_field_get_offset',field),'flags':flags}
                    if flags&64 and flags&16:
                        _,raw=p.call('il2cpp_field_static_get_value',field,b'\0'*8)
                        fieldrow['literal_value']=struct.unpack('<i',raw[:4])[0]
                    fields.append(fieldrow)
                row['fields']=fields
        return row
    parameters=[]
    for index in range(5):
        row=describe(api('il2cpp_method_get_param',method,index))
        row['name']=p.cstring(api('il2cpp_method_get_param_name',method,index)); parameters.append(row)
    return {'method_info':hex(method),'parameters':parameters,'return_type':describe(api('il2cpp_method_get_return_type',method))}

def inspect_main_thread(pid):
    # Development bridge diagnostics refresh the local metadata accessor module.
    import importlib,native
    Process=importlib.reload(native).Process
    root=pathlib.Path(__file__).parent; fingerprint=validate_build(root,pid)
    user,window=game_window(pid); p=Process(pid,invoke=True); allocation=0; worker=None; control=0
    report={'pid':pid,'metadata_sha256':fingerprint,'window':{**window,'handle':hex(window['handle'])},
            'probe_version':3,'gameplay_methods_invoked':0,'gameplay_mutations_invoked':0,
            'hook_installed':False,'hook_removed':False,'window_thread_verified':False}
    try:
        module=next(x for x in p.modules if pathlib.Path(x['path']).name.lower()=='user32.dll')
        user_exports=exports(module['path'])
        kernel=next(x for x in p.modules if pathlib.Path(x['path']).name.lower()=='kernelbase.dll')
        kernel_exports=exports(kernel['path'])
        def user_api(name): return module['base']+user_exports[name]
        def kernel_api(name): return kernel['base']+kernel_exports[name]
        allocation=p.allocate(8192); control=allocation+4096; scratch=control+128
        from readonly_runtime import RuntimeReader
        reader=RuntimeReader(pid)
        try:
            before=reader.inventory(); bag=reader.objects['bag']; bagclass=reader.process.pointer(bag)
            expected=sum(x['count'] for x in before if x.get('item_id')==50000)
        finally: reader.close()
        report['item_add_signature']=item_add_signature(p,bagclass)
        from learning import inspect_learning
        report['learning_inspection']=inspect_learning(pid,p)
        import core_inspect
        report['core_inspection']=importlib.reload(core_inspect).inspect_core(pid,p)
        # Refresh fixed command capability definitions after a diagnostic reload.
        import importlib, live_core, learning
        importlib.reload(learning);importlib.reload(live_core)
        method,_=p.call('il2cpp_class_get_method_from_name',bagclass,'GetItemCount',1)
        if not method: raise RuntimeError('Missing current bag query method')
        return_type,_=p.call('il2cpp_method_get_return_type',method)
        return_code,_=p.call('il2cpp_type_get_type',return_type)
        if return_code!=10: raise RuntimeError('Bag query does not return Int64')
        param,_=p.call('il2cpp_method_get_param',method,0)
        paramclass,_=p.call('il2cpp_class_from_il2cpp_type',param)
        size,_=p.call('il2cpp_class_value_size',paramclass,b'\0'*4)
        if size!=4: raise RuntimeError('ItemId value type is not four bytes')
        argument=control+288; arguments=control+256
        query={'thread_id':window['thread_id'],'method':method,'object':bag,'arguments':arguments,
               'invoke':p.api['il2cpp_runtime_invoke'],'unbox':p.api['il2cpp_object_unbox']}
        code=callback_code(scratch,p.api['il2cpp_thread_current'],user_api('CallNextHookEx'),query)
        installer=worker_code(control,allocation,window['thread_id'],user_api('SetWindowsHookExW'),
                              user_api('UnhookWindowsHookEx'),kernel_api('Sleep'),kernel_api('GetLastError'))
        payload=bytearray(8192); payload[:len(code)]=code; payload[1024:1024+len(installer)]=installer
        struct.pack_into('<Q',payload,4352,argument); struct.pack_into('<i',payload,4384,50000)
        p.write_bridge_buffer(allocation,bytes(payload))
        worker=p.k.CreateRemoteThread(p.handle,None,0,allocation+1024,None,0,None)
        if not worker: raise c.WinError(c.get_last_error())
        report['probe_control']=hex(control)
        deadline=time.monotonic()+5
        while not p.pointer(control+16) and time.monotonic()<deadline: time.sleep(0.05)
        hook,install_error,ready=struct.unpack('<QQQ',p.read(control,24))
        report['hook_handle']=hex(hook); report['install_error']=install_error
        if not ready or not hook: raise RuntimeError('Window probe installation failed: '+str(install_error))
        report['hook_installed']=True
        if not user.PostMessageW(window['handle'],0,0,0): raise c.WinError(c.get_last_error())
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            tid,hits,thread=struct.unpack('<QQQ',p.read(scratch,24))
            report.update({'callback_thread_id':tid,'callback_hits':hits,'il2cpp_thread':hex(thread)})
            if hits and thread and p.pointer(scratch+48):
                report.update({'callback_thread_id':tid,'il2cpp_thread':hex(thread),
                               'window_thread_verified':tid==window['thread_id']})
                break
            time.sleep(0.05)
        if not report['window_thread_verified']: report['error']='No matching attached IL2CPP window-thread callback observed'
        elif p.pointer(scratch+40):
            report['gameplay_methods_invoked']=1
            report['query_verified']=False; report['query_error']='Managed exception in GetItemCount'
        else:
            unboxed=p.pointer(scratch+32)
            actual=struct.unpack('<q',p.read(unboxed,8))[0] if unboxed else None
            report['read_only_query']={'method':'BagModel.GetItemCount','item_id':50000,'returned_count':actual,
                                       'memory_read_count':expected,'verified':actual==expected}
            report['query_verified']=actual==expected
            report['gameplay_methods_invoked']=1
            report['read_only_gameplay_queries_invoked']=1
        return report
    except Exception as error:
        report['error']=str(error)
        return report
    finally:
        if worker:
            try:
                p.write_bridge_buffer(control+24,struct.pack('<Q',1))
                finished=p.k.WaitForSingleObject(worker,10000)==0
                report['installer_thread_completed']=finished
                report['hook_removed']=bool(struct.unpack('<I',p.read(control+32,4))[0])
                report['remove_error']=struct.unpack('<I',p.read(control+40,4))[0]
                if not finished or (report['hook_installed'] and not report['hook_removed']):
                    report['window_thread_verified']=False
                    report['cleanup_error']='Probe cleanup did not complete successfully'
            except Exception as error:
                report['cleanup_error']=str(error); report['window_thread_verified']=False
            finally: p.k.CloseHandle(worker)
        # A callback can still be in flight when UnhookWindowsHookEx returns.
        # Keep its small inert buffer until game exit instead of freeing live code.
        if allocation: report['retained_probe_buffer_bytes']=8192
        p.close()
        (root/'main_thread_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
