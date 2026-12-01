"""Windows x64 process access and IL2CPP inspection. No protection bypasses."""
import ctypes as c
from ctypes import wintypes as w
import struct, pathlib

def exports(path):
    b=pathlib.Path(path).read_bytes(); pe=struct.unpack_from('<I',b,60)[0]
    ns=struct.unpack_from('<H',b,pe+6)[0]; opt=pe+24
    os=struct.unpack_from('<H',b,pe+20)[0]
    if struct.unpack_from('<H',b,opt)[0]!=0x20b: raise ValueError('Requires PE64')
    sections=[struct.unpack_from('<8sIIIIIIHHI',b,opt+os+i*40) for i in range(ns)]
    def off(r):
        return next((s[4]+r-s[2] for s in sections if s[2]<=r<s[2]+max(s[1],s[3])),r)
    er,es=struct.unpack_from('<II',b,opt+112)
    if not er: return {}
    e=struct.unpack_from('<IIHHIIIIIII',b,off(er)); result={}
    for i in range(e[7]):
        r=struct.unpack_from('<I',b,off(e[9])+i*4)[0]; p=off(r)
        name=b[p:b.index(b'\0',p)].decode('ascii')
        ordinal=struct.unpack_from('<H',b,off(e[10])+i*2)[0]
        addr=struct.unpack_from('<I',b,off(e[8])+ordinal*4)[0]
        if not er<=addr<er+es: result[name]=addr
    return result

class Process:
    def __init__(self,pid,invoke=False):
        if c.sizeof(c.c_void_p)!=8: raise RuntimeError('Requires 64-bit Python')
        self.k=c.WinDLL('kernel32',use_last_error=True); self.p=c.WinDLL('psapi',use_last_error=True)
        signatures={
            'OpenProcess':([w.DWORD,w.BOOL,w.DWORD],w.HANDLE),
            'CloseHandle':([w.HANDLE],w.BOOL),
            'ReadProcessMemory':([w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t)],w.BOOL),
            'WriteProcessMemory':([w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t)],w.BOOL),
            'VirtualAllocEx':([w.HANDLE,c.c_void_p,c.c_size_t,w.DWORD,w.DWORD],c.c_void_p),
            'VirtualFreeEx':([w.HANDLE,c.c_void_p,c.c_size_t,w.DWORD],w.BOOL),
            'CreateRemoteThread':([w.HANDLE,c.c_void_p,c.c_size_t,c.c_void_p,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)],w.HANDLE),
            'WaitForSingleObject':([w.HANDLE,w.DWORD],w.DWORD),
            'GetExitCodeThread':([w.HANDLE,c.POINTER(w.DWORD)],w.BOOL),
            'FlushInstructionCache':([w.HANDLE,c.c_void_p,c.c_size_t],w.BOOL),
        }
        for name,(args,result) in signatures.items():
            fn=getattr(self.k,name); fn.argtypes=args; fn.restype=result
        self.p.EnumProcessModulesEx.argtypes=[w.HANDLE,c.POINTER(w.HMODULE),w.DWORD,c.POINTER(w.DWORD),w.DWORD]
        self.p.GetModuleFileNameExW.argtypes=[w.HANDLE,w.HMODULE,w.LPWSTR,w.DWORD]
        self.handle=self.k.OpenProcess(0x43a if invoke else 0x410,False,pid)
        if not self.handle:
            error=c.WinError(c.get_last_error());error.stage='OpenProcess';raise error
        self.pid=pid; self.can_invoke=invoke;stage='EnumProcessModulesEx'
        try:
            self.modules=self._modules()
            game=next((m for m in self.modules if m['path'].lower().endswith('\\gameassembly.dll')),None)
            stage='read_GameAssembly_exports'
            self.api={name:game['base']+rva for name,rva in exports(game['path']).items()} if game else {}
        except Exception as error:
            error.stage=getattr(error,'stage',stage);self.close();raise
    def close(self):
        if self.handle: self.k.CloseHandle(self.handle); self.handle=None
    def allocate(self,size):
        if not self.can_invoke or not 0<size<=65536: raise ValueError('Invalid bridge allocation')
        address=self.k.VirtualAllocEx(self.handle,None,size,0x3000,0x40)
        if not address: raise c.WinError(c.get_last_error())
        return address
    def write_bridge_buffer(self,address,data):
        if not self.can_invoke: raise RuntimeError('Process opened read only')
        done=c.c_size_t()
        if not self.k.WriteProcessMemory(self.handle,address,data,len(data),c.byref(done)) or done.value!=len(data): raise c.WinError(c.get_last_error())
        if not self.k.FlushInstructionCache(self.handle,address,len(data)): raise c.WinError(c.get_last_error())
    def window_api(self,name,*args):
        if name not in ('SetWindowsHookExW','UnhookWindowsHookEx'): raise ValueError('Window bridge API is not allowlisted')
        module=next((x for x in self.modules if pathlib.Path(x['path']).name.lower()=='user32.dll'),None)
        if not module: raise RuntimeError('Game has no User32 module')
        rva=exports(module['path']).get(name)
        if not rva: raise RuntimeError('Missing User32 export '+name)
        key='window.'+name; self.api[key]=module['base']+rva
        return self.call(key,*args)[0]
    def _modules(self):
        buf=(w.HMODULE*4096)(); size=w.DWORD()
        if not self.p.EnumProcessModulesEx(self.handle,buf,c.sizeof(buf),c.byref(size),3): raise c.WinError(c.get_last_error())
        if size.value>c.sizeof(buf): raise RuntimeError('Module list exceeds buffer')
        result=[]
        for mod in list(buf)[:size.value//8]:
            path=c.create_unicode_buffer(32768)
            if not self.p.GetModuleFileNameExW(self.handle,mod,path,len(path)):
                error=c.WinError(c.get_last_error());error.stage='GetModuleFileNameExW';raise error
            result.append({'path':path.value,'base':mod})
        return result
    def read(self,address,size):
        if not address or not 0<=size<=64*1024*1024: raise ValueError('Invalid memory read')
        buf=c.create_string_buffer(size); done=c.c_size_t()
        if not self.k.ReadProcessMemory(self.handle,address,buf,size,c.byref(done)) or done.value!=size: raise c.WinError(c.get_last_error())
        return buf.raw
    def pointer(self,address): return struct.unpack('<Q',self.read(address,8))[0]
    def cstring(self,address,limit=1024):
        result=bytearray()
        for _ in range(limit):
            value=self.read(address+len(result),1)
            if value==b'\0': return result.decode('utf8')
            result.extend(value)
        raise ValueError('Unterminated string')
    def call(self,name,*args):
        """Only allow inspection APIs; calls run on an attached temporary IL2CPP thread."""
        allowed={'il2cpp_domain_get','il2cpp_domain_get_assemblies','il2cpp_assembly_get_image','il2cpp_image_get_name','il2cpp_class_from_name','il2cpp_class_get_method_from_name','il2cpp_class_get_field_from_name','il2cpp_method_get_param_count','il2cpp_method_get_param','il2cpp_method_get_param_name','il2cpp_method_get_return_type','il2cpp_type_get_type','il2cpp_field_get_offset','il2cpp_field_get_flags','il2cpp_class_get_parent','il2cpp_class_get_fields','il2cpp_class_get_name','il2cpp_class_get_namespace','il2cpp_field_get_name','il2cpp_field_get_type','il2cpp_field_static_get_value','il2cpp_object_get_class','il2cpp_class_from_il2cpp_type','il2cpp_class_value_size','il2cpp_class_enum_basetype'}
        allowed.add('il2cpp_class_is_valuetype')
        allowed.add('il2cpp_type_is_byref')
        allowed.add('il2cpp_method_get_flags')
        allowed.add('il2cpp_class_get_nested_types')
        allowed.update(('il2cpp_class_get_methods','il2cpp_method_get_name'))
        allowed.update(('il2cpp_object_new','il2cpp_gchandle_new','il2cpp_gchandle_get_target','il2cpp_gchandle_free'))
        allowed.add('il2cpp_field_set_value')
        allowed.update(('window.SetWindowsHookExW','window.UnhookWindowsHookEx'))
        if name not in allowed: raise ValueError('Inspection API is not allowlisted')
        if not self.can_invoke: raise RuntimeError('Process opened for read only')
        if len(args)>4: raise ValueError('At most four arguments')
        for required in (name,'il2cpp_domain_get','il2cpp_thread_attach','il2cpp_thread_detach'):
            if required not in self.api: raise RuntimeError('Missing runtime API '+required)
        address=self.k.VirtualAllocEx(self.handle,None,8192,0x3000,0x40)
        if not address: raise c.WinError(c.get_last_error())
        thread=None; completed=False
        try:
            payload=bytearray(8192); output=address+2048; cursor=4096; values=[]
            for arg in args:
                if isinstance(arg,(str,bytes)):
                    raw=arg.encode('utf8')+b'\0' if isinstance(arg,str) else arg
                    if cursor+len(raw)>8192: raise ValueError('Argument buffer exceeded')
                    payload[cursor:cursor+len(raw)]=raw; values.append(address+cursor); cursor+=len(raw)
                else: values.append(arg)
            def movrax(v): return b'\x48\xb8'+struct.pack('<Q',v)
            code=bytearray(b'\x48\x83\xec\x38'+movrax(self.api['il2cpp_domain_get'])+b'\xff\xd0\x48\x85\xc0\x0f\x84')
            branches=[len(code)]; code+=b'\0'*4+b'\x48\x89\xc1'
            code+=movrax(self.api['il2cpp_thread_attach'])+b'\xff\xd0\x48\x85\xc0\x0f\x84'
            branches.append(len(code)); code+=b'\0'*4+b'\x48\x89\x44\x24\x28'
            for opcode,value in zip((b'\x48\xb9',b'\x48\xba',b'\x49\xb8',b'\x49\xb9'),values): code+=opcode+struct.pack('<Q',value)
            code+=movrax(self.api[name])+b'\xff\xd0'
            if name=='il2cpp_object_new':
                # Root the allocation before detaching; never return an unrooted
                # managed object across the game/Python scheduling boundary.
                code+=b'\x48\x85\xc0\x0f\x84';branches.append(len(code));code+=b'\0'*4
                code+=b'\x48\x89\xc1\xba\x01\0\0\0'+movrax(self.api['il2cpp_gchandle_new'])+b'\xff\xd0'
            code+=b'\x48\xba'+struct.pack('<Q',output)+b'\x48\x89\x02'
            code+=b'\x48\x8b\x4c\x24\x28'+movrax(self.api['il2cpp_thread_detach'])+b'\xff\xd0\x31\xc0\x48\x83\xc4\x38\xc3'
            failure=len(code); code+=b'\xb8\x01\x00\x00\x00\x48\x83\xc4\x38\xc3'
            for branch in branches: struct.pack_into('<i',code,branch,failure-branch-4)
            payload[:len(code)]=code
            data=bytes(payload); done=c.c_size_t()
            if not self.k.WriteProcessMemory(self.handle,address,data,len(data),c.byref(done)) or done.value!=len(data): raise c.WinError(c.get_last_error())
            if not self.k.FlushInstructionCache(self.handle,address,len(code)): raise c.WinError(c.get_last_error())
            thread=self.k.CreateRemoteThread(self.handle,None,0,address,None,0,None)
            if not thread: raise c.WinError(c.get_last_error())
            wait=self.k.WaitForSingleObject(thread,10000)
            if wait!=0: raise RuntimeError('Inspection thread did not complete; allocation retained to avoid freeing live code')
            completed=True
            exit_code=w.DWORD()
            if not self.k.GetExitCodeThread(thread,c.byref(exit_code)): raise c.WinError(c.get_last_error())
            if exit_code.value: raise RuntimeError(f'Runtime inspection thread failed: 0x{exit_code.value:08x}')
            return self.pointer(output), self.read(address+4096,cursor-4096)
        finally:
            if thread: self.k.CloseHandle(thread)
            if not thread or completed: self.k.VirtualFreeEx(self.handle,address,0,0x8000)
    def inspect_images(self):
        domain,_=self.call('il2cpp_domain_get')
        if not domain: raise RuntimeError('IL2CPP domain unavailable')
        assemblies,countbuf=self.call('il2cpp_domain_get_assemblies',domain,b'\0'*8)
        count=struct.unpack('<Q',countbuf)[0]
        if not 0<count<=1024 or not assemblies: raise ValueError('Invalid assembly list')
        result=[]
        for assembly in struct.unpack('<'+'Q'*count,self.read(assemblies,count*8)):
            image,_=self.call('il2cpp_assembly_get_image',assembly)
            name,_=self.call('il2cpp_image_get_name',image)
            result.append({'name':self.cstring(name),'address':image})
        return result
