"""Read-only Windows permission probes. No privilege changes or remote calls."""
import ctypes as c,os
from ctypes import wintypes as w

def collect_access(pid=None):
    pid=os.getpid() if pid is None else pid
    k=c.WinDLL('kernel32',use_last_error=True);a=c.WinDLL('advapi32',use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)];k.QueryFullProcessImageNameW.restype=w.BOOL
    k.ProcessIdToSessionId.argtypes=[w.DWORD,c.POINTER(w.DWORD)];k.ProcessIdToSessionId.restype=w.BOOL
    a.OpenProcessToken.argtypes=[w.HANDLE,w.DWORD,c.POINTER(w.HANDLE)];a.OpenProcessToken.restype=w.BOOL
    a.GetTokenInformation.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)];a.GetTokenInformation.restype=w.BOOL
    a.GetSidSubAuthorityCount.argtypes=[c.c_void_p];a.GetSidSubAuthorityCount.restype=c.POINTER(c.c_ubyte)
    a.GetSidSubAuthority.argtypes=[c.c_void_p,w.DWORD];a.GetSidSubAuthority.restype=c.POINTER(w.DWORD)
    report={'pid':pid,'access':{}};session=w.DWORD()
    if k.ProcessIdToSessionId(pid,c.byref(session)):report['session_id']=session.value
    for label,rights in [('query_limited',0x1000),('read',0x410),('invoke',0x43a)]:
        handle=k.OpenProcess(rights,False,pid)
        report['access'][label]={'allowed':bool(handle),'winerror':0 if handle else c.get_last_error()}
        if not handle:continue
        try:
            if label!='query_limited':continue
            path=c.create_unicode_buffer(32768);length=w.DWORD(len(path))
            if k.QueryFullProcessImageNameW(handle,0,path,c.byref(length)):report['executable']=path.value
            token=w.HANDLE()
            if not a.OpenProcessToken(handle,8,c.byref(token)):
                report['token_error']=c.get_last_error();continue
            try:
                returned=w.DWORD();elevation=w.DWORD()
                if a.GetTokenInformation(token,20,c.byref(elevation),4,c.byref(returned)):report['elevated']=bool(elevation.value)
                a.GetTokenInformation(token,25,None,0,c.byref(returned))
                if 0<returned.value<=65536:
                    buf=c.create_string_buffer(returned.value)
                    if a.GetTokenInformation(token,25,buf,len(buf),c.byref(returned)):
                        sid=c.c_void_p.from_buffer(buf).value;count=a.GetSidSubAuthorityCount(sid)[0]
                        if count:
                            rid=a.GetSidSubAuthority(sid,count-1)[0];report['integrity_rid']=rid
                            report['integrity']='system' if rid>=16384 else 'high' if rid>=12288 else 'medium' if rid>=8192 else 'low'
            finally:k.CloseHandle(token)
        finally:k.CloseHandle(handle)
    return report
