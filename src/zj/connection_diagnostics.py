"""Read-only connection diagnostics; no remote allocations or game calls."""
import datetime,platform,sys
from discovery import process_candidates,game_location
from runtime_probe import build_check
from access_diagnostics import collect_access

def collect(root):
    report={'trainer_version':'1.4','created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'windows':platform.platform(),'python_bits':64 if sys.maxsize>2**32 else 32,
            'gameplay_methods_invoked':0,'game_memory_written':False,'processes':[]}
    try:report['backend_access']=collect_access()
    except Exception as error:report['backend_access_error']=str(error)
    rows=process_candidates(all_names=True)
    # Include executable names only, not command lines, environment or save data.
    report['process_names']=sorted({x['name'] for x in rows})
    for row in rows:
        if row['name'].casefold()!='worldapart.exe':continue
        entry=dict(row);report['processes'].append(entry)
        try:entry['permissions']=collect_access(row['pid'])
        except Exception as error:entry['permissions_error']=str(error)
        try:
            entry['location']=game_location(row['pid'])
            entry['build']=build_check(root,row['pid'])
        except Exception as error:
            entry['error']=str(error);entry['winerror']=getattr(error,'winerror',None);entry['stage']=getattr(error,'stage',None);entry['file']=getattr(error,'filename',None)
    if not report['processes']:report['summary']='未检测到 WorldApart.exe；请确认实际游戏进程名称。'
    elif any(x.get('error') for x in report['processes']):report['summary']='找到游戏，但读取失败；详见每个进程的错误。'
    elif any(not x['build']['compatible'] for x in report['processes']):report['summary']='找到不同版本游戏，将按运行时接口校验尝试连接；固定地址补丁需单独适配。'
    else:report['summary']='找到支持版本游戏；若仍连接失败，请同时提供 trainer.log。'
    return report
