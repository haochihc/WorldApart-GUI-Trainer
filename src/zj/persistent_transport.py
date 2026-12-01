"""One serialized, reusable game-thread channel owned by the local bridge.

The fixed callback stays installed until shutdown. Data is rearmed only after
the previous callback has returned from downstream hooks. Unknown outcomes
poison the channel: mutations are never retried or sent through a fallback.
"""
import atexit,ctypes as c,pathlib,struct,threading,time,json
from ctypes import wintypes as w
from native import Process,exports
from main_thread_probe import callback_code,worker_code

LOCK=threading.RLock()
CHANNELS={}

def birth(p):
    p.k.GetProcessTimes.argtypes=[w.HANDLE]+[c.POINTER(w.FILETIME)]*4
    p.k.GetProcessTimes.restype=w.BOOL
    values=[w.FILETIME() for _ in range(4)]
    if not p.k.GetProcessTimes(p.handle,*[c.byref(x) for x in values]):raise c.WinError(c.get_last_error())
    return values[0].dwLowDateTime+(values[0].dwHighDateTime<<32)

class ManagedReference:
    """Internal, validated managed reference passed directly to runtime_invoke."""
    def __init__(self,address):
        if type(address) is not int or not 0<=address<=0xffffffffffffffff:raise ValueError('Invalid managed reference')
        self.address=address

def pack_job(allocation,method,obj,parameters,unbox,nonce,root_api=0,root_argument=None):
    if len(parameters)>16:raise ValueError('Too many game arguments')
    # Only data; never rewrite executable code while the callback is installed.
    data=bytearray(4096);scratch=128;arguments=allocation+4096+256;cursor=512
    struct.pack_into('<Q',data,scratch+8,1) # Disarmed during preparation.
    struct.pack_into('<6Q',data,scratch+64,method,obj,arguments,unbox,0,nonce)
    struct.pack_into('<2Q',data,scratch+112,root_api,0)
    for index,value in enumerate(parameters):
        pointer=0
        if isinstance(value,ManagedReference):pointer=value.address
        elif value is not None:
            if not isinstance(value,bytes):raise ValueError('Arguments must be packed bytes or null')
            end=cursor+len(value)
            if end>4096:raise ValueError('Parameter buffer overflow')
            pointer=allocation+4096+cursor;data[cursor:end]=value
            cursor=(end+7)//8*8
        struct.pack_into('<Q',data,256+index*8,pointer)
        if root_api and root_argument==index:
            if isinstance(value,ManagedReference) or not isinstance(value,bytes) or len(value)!=8:raise ValueError('Root output must be a byref pointer buffer')
            struct.pack_into('<Q',data,scratch+120,pointer)
    return bytes(data[128:])

class Channel:
    def __init__(self,p,window):
        self.p=Process(p.pid,invoke=True);self.window=dict(window)
        self.broken=False;self.worker=None;self.nonce=0;self.calls=0;self.allocation=0
        try:
            if birth(self.p)!=birth(p):raise RuntimeError('Game restarted during channel creation')
            modules={pathlib.Path(x['path']).name.lower():x for x in self.p.modules}
            tables={name:exports(modules[name]['path']) for name in ('user32.dll','kernelbase.dll')}
            def address(dll,name):return modules[dll]['base']+tables[dll][name]
            self.allocation=self.p.allocate(8192);self.control=self.allocation+4096;self.scratch=self.control+128
            query={'dynamic':True,'thread_id':window['thread_id'],'invoke':p.api['il2cpp_runtime_invoke']}
            code=callback_code(self.scratch,p.api['il2cpp_thread_current'],address('user32.dll','CallNextHookEx'),query)
            worker=worker_code(self.control,self.allocation,window['thread_id'],address('user32.dll','SetWindowsHookExW'),
                               address('user32.dll','UnhookWindowsHookEx'),address('kernelbase.dll','Sleep'),address('kernelbase.dll','GetLastError'))
            if len(code)>1024 or len(worker)>1024:raise ValueError('Code buffer overflow')
            payload=bytearray(8192);payload[:len(code)]=code;payload[1024:1024+len(worker)]=worker
            struct.pack_into('<Q',payload,4096+128+8,1)
            self.p.write_bridge_buffer(self.allocation,bytes(payload))
            self.worker=self.p.k.CreateRemoteThread(self.p.handle,None,0,self.allocation+1024,None,0,None)
            if not self.worker:raise c.WinError(c.get_last_error())
            deadline=time.monotonic()+5
            while not self.p.pointer(self.control+16) and time.monotonic()<deadline:time.sleep(.01)
            if not self.p.pointer(self.control+16) or not self.p.pointer(self.control):
                raise RuntimeError('Persistent hook installation failed: '+str(self.p.pointer(self.control+8)))
        except Exception:
            self.close();raise

    def invoke(self,user,method,obj,parameters,unbox,result_format,allow_null,root=False,root_argument=None):
        if self.broken:raise RuntimeError('Previous call outcome unknown; restart the bridge before further calls')
        data=pack_job(self.allocation,method,obj,parameters,self.p.api['il2cpp_object_unbox'] if unbox else 0,self.nonce+1,self.p.api['il2cpp_gchandle_new'] if root else 0,root_argument)
        self.nonce+=1
        try:
            self.p.write_bridge_buffer(self.control+64,bytes(8))
            self.p.write_bridge_buffer(self.scratch,data)
            self.p.write_bridge_buffer(self.scratch+8,struct.pack('<Q',0)) # Arm last.
            if not user.PostMessageW(self.window['handle'],0,0,0):raise c.WinError(c.get_last_error())
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                if self.p.pointer(self.scratch+48) and self.p.pointer(self.scratch+96):break
                time.sleep(.01)
            tid,hits,attached,returned,boxed,exception,done=struct.unpack('<7Q',self.p.read(self.scratch,56))
            if not done or not self.p.pointer(self.scratch+96) or tid!=self.window['thread_id'] or not attached:
                raise RuntimeError('Game-thread outcome unknown; do not retry the mutation')
            self.calls+=1
        except Exception:
            self.broken=True;raise
        result={'completed':True,'thread_id':tid,'thread_matches':True,'attached_thread':True,
                'exception':hex(exception),'returned_object':hex(returned),'persistent_transport':True,
                'hook_persistent':True,'hook_removed':False,'retained_buffer_bytes':8192,
                'channel_calls':self.calls,'channel_buffer':hex(self.allocation)}
        (pathlib.Path(__file__).parent/'transport_state.json').write_text(json.dumps({'pid':self.p.pid,**result}),encoding='utf8')
        if exception:raise RuntimeError('Managed game exception: '+hex(exception))
        if root:result['root_handle']=self.p.pointer(self.control+64)
        if unbox:
            if not boxed and not (allow_null and not returned):raise RuntimeError('Query returned no boxed value')
            result['value']=struct.unpack(result_format,self.p.read(self.scratch+56,struct.calcsize(result_format)))[0] if boxed else None
            if result_format=='<q':result['int64']=result['value']
        return result

    def close(self):
        self.broken=True
        if self.worker:
            try:
                self.p.write_bridge_buffer(self.control+24,struct.pack('<Q',1))
                ended=self.p.k.WaitForSingleObject(self.worker,5000)==0
                if not ended or (self.p.pointer(self.control) and not self.p.pointer(self.control+32)):
                    print('Game-thread channel cleanup incomplete; restart game before reconnecting',flush=True)
            except OSError:pass # Game may already have exited.
            finally:self.p.k.CloseHandle(self.worker);self.worker=None
        # Keep one inert 8 KiB buffer until game exit: unhook does not guarantee
        # that an in-flight callback has returned from its final instructions.
        self.p.close()

def call(p,user,window,method,obj,parameters,unbox=False,result_format='<q',allow_null=False,root=False,root_argument=None):
    if result_format not in ('<q','<i','<f','<?'):raise ValueError('Unsupported boxed return layout')
    key=(p.pid,birth(p),p.api['il2cpp_runtime_invoke'],window['handle'],window['thread_id'])
    with LOCK:
        for old in list(CHANNELS):
            if old!=key:CHANNELS.pop(old).close()
        if key not in CHANNELS:CHANNELS[key]=Channel(p,window)
        return CHANNELS[key].invoke(user,method,obj,parameters,unbox,result_format,allow_null,root,root_argument)

def close_all():
    with LOCK:
        for key in list(CHANNELS):CHANNELS.pop(key).close()

atexit.register(close_all)
