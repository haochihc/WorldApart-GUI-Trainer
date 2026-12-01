"""Find the Unity game process and its actual installation on any Windows PC."""
import ctypes as c
from ctypes import wintypes as w
import pathlib
from native import Process

def process_identity(pid):
    p=Process(pid)
    try:
        k=p.k;k.GetProcessTimes.argtypes=[w.HANDLE]+[c.POINTER(w.FILETIME)]*4;k.GetProcessTimes.restype=w.BOOL
        values=[w.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(p.handle,*[c.byref(x) for x in values]):raise c.WinError(c.get_last_error())
        assembly=next(x for x in p.modules if pathlib.Path(x['path']).name.casefold()=='gameassembly.dll')
        return {'pid':pid,'created_filetime':values[0].dwLowDateTime+(values[0].dwHighDateTime<<32),
                'gameassembly_base':hex(assembly['base'])}
    finally:p.close()

def game_location(pid):
    p=Process(pid)
    try:
        modules={pathlib.Path(x['path']).name.casefold():x for x in p.modules}
        required=('worldapart.exe','gameassembly.dll','unityplayer.dll')
        if not p.api or any(x not in modules for x in required):
            raise RuntimeError('Selected process is not the running Unity game')
        directory=pathlib.Path(modules['worldapart.exe']['path']).parent
        if pathlib.Path(modules['gameassembly.dll']['path']).parent!=directory:
            raise RuntimeError('Game assembly is outside the game installation')
        return {'pid':pid,'game_path':str(directory/'WorldApart.exe'),'game_directory':str(directory)}
    finally:p.close()

def process_candidates(all_names=False):
    class Entry(c.Structure):
        _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),
                  ('th32DefaultHeapID',c.c_size_t),('th32ModuleID',w.DWORD),('cntThreads',w.DWORD),
                  ('th32ParentProcessID',w.DWORD),('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),
                  ('szExeFile',w.WCHAR*260)]
    k=c.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.Process32FirstW.argtypes=k.Process32NextW.argtypes=[w.HANDLE,c.POINTER(Entry)]
    k.Process32FirstW.restype=k.Process32NextW.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    handle=k.CreateToolhelp32Snapshot(2,0)
    if handle==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
    try:
        entry=Entry();entry.dwSize=c.sizeof(entry);rows=[]
        available=k.Process32FirstW(handle,c.byref(entry))
        while available:
            if all_names:rows.append({'pid':int(entry.th32ProcessID),'name':entry.szExeFile})
            elif entry.szExeFile.casefold()=='worldapart.exe':rows.append(int(entry.th32ProcessID))
            available=k.Process32NextW(handle,c.byref(entry))
        return rows
    finally:k.CloseHandle(handle)

def discover_game():
    games=[];rejected=[]
    for pid in process_candidates():
        try:games.append(game_location(pid))
        except (OSError,RuntimeError,ValueError) as exc:rejected.append({'pid':pid,'reason':str(exc),'winerror':getattr(exc,'winerror',None),'stage':getattr(exc,'stage','game_validation')})
    if len(games)>1:raise RuntimeError('检测到多个游戏进程，请关闭多余的游戏窗口：'+','.join(str(x['pid']) for x in games))
    if not games:
        if rejected:
            denied=any(x['winerror']==5 for x in rejected)
            hint='可点击“管理员重启”；若仍失败，请导出运行日志，检查权限诊断。' if denied else '请导出运行日志。'
            raise RuntimeError('已找到 WorldApart.exe，但无法读取游戏进程。'+hint+'具体原因：'+str(rejected))
        raise RuntimeError('未找到 WorldApart.exe 进程。请启动游戏；若已经在游戏中，请导出连接诊断，确认实际游戏进程名称。')
    return games[0]
