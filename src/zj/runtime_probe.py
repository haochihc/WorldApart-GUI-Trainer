"""Inspect IL2CPP metadata only; no gameplay methods are called."""
import json, pathlib, hashlib, datetime
from native import Process

TYPE_NAMES={1:'void',2:'bool',3:'char',4:'int8',5:'uint8',6:'int16',7:'uint16',8:'int32',9:'uint32',10:'int64',11:'uint64',12:'float32',13:'float64',14:'string',15:'pointer',16:'byref',17:'value_type',18:'class',20:'array',21:'generic_instance',24:'native_int',25:'native_uint',28:'object',29:'szarray'}

def select_target_image(images,type_images,full_name):
    expected=type_images.get(full_name)
    if not expected: raise ValueError('Missing metadata assembly mapping: '+full_name)
    matches=[x for x in images if x['name'].casefold()==expected.casefold()]
    if len(matches)!=1: raise RuntimeError('Expected exactly one loaded image '+expected)
    return matches[0]

def metadata_verified(report,expected_count):
    classes=report.get('classes',[])
    return bool(expected_count and len(classes)==expected_count and all(
        row.get('found') and row.get('methods') and all(
            m.get('found') and m.get('signature_verified') and int(m.get('native_entrypoint','0x0'),16)
            for m in row['methods']) for row in classes))

def build_check(root,pid=None):
    build=json.loads((root/'build.json').read_text(encoding='utf8'))
    if pid is not None:
        from discovery import game_location
        game=pathlib.Path(game_location(pid)['game_directory'])
    else:
        # Offline development inspection may use the recorded installation.
        game=pathlib.Path(build['game_path']).parent
    files=[]
    for path,key in ((game/'GameAssembly.dll','gameassembly_sha256'),(game/'WorldApart_Data/il2cpp_data/Metadata/global-metadata.dat','metadata_sha256')):
        try:actual=hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            error.stage='read_game_build_file';raise
        files.append({'file':path.name,'expected_sha256':build[key],'actual_sha256':actual,'matches':actual==build[key]})
    return {'game_directory':str(game),'files':files,'compatible':all(x['matches'] for x in files),'metadata_sha256':build['metadata_sha256']}

def validate_build(root,pid=None):
    report=build_check(root,pid)
    # Fingerprints identify/cache the running build, not a connection allowlist.
    # Reflected commands validate their own signatures before invocation.
    return next(x['actual_sha256'] for x in report['files'] if x['file']=='global-metadata.dat')

def require_fixed_patch_build(root,pid):
    report=build_check(root,pid)
    if not report['compatible']:
        raise RuntimeError('该功能使用固定地址补丁，当前游戏接口尚未适配；其他通过运行时校验的功能仍可使用。请导出连接诊断。')

def inspect(pid,on_progress=None):
    root=pathlib.Path(__file__).parent
    fingerprint=validate_build(root,pid)
    features=json.loads((root/'features.json').read_text(encoding='utf8'))
    type_images=json.loads((root/'type_images.json').read_text(encoding='utf8'))
    targets={}
    for feature in features:
        for evidence in feature['evidence']:
            targets.setdefault(evidence['type'],set()).add((evidence['name'],evidence['parameters']))
    report={'pid':pid,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'metadata_sha256':fingerprint,
            'probe_version':2,'mode':'temporary_thread_metadata_inspection','gameplay_methods_invoked':0,
            'gameplay_verified':False,'runtime_metadata_verified':False,'classes':[]}
    process=Process(pid,invoke=True)
    try:
        if not process.api: raise ValueError('Not the actual game process')
        if on_progress: on_progress('Enumerating loaded IL2CPP assemblies')
        images=process.inspect_images()
        report['images']=[{'name':x['name'],'address':hex(x['address'])} for x in images]
        def type_info(pointer):
            if not pointer: return {'code':None,'kind':'unavailable'}
            code,_=process.call('il2cpp_type_get_type',pointer)
            return {'code':code,'kind':TYPE_NAMES.get(code,'other')}
        for ordinal,(full,methods) in enumerate(sorted(targets.items()),1):
            if on_progress: on_progress(f'Inspecting {ordinal}/{len(targets)}: {full}')
            namespace,classname=full.rsplit('.',1)
            image=select_target_image(images,type_images,full)
            klass,_=process.call('il2cpp_class_from_name',image['address'],namespace,classname)
            row={'name':full,'image':image['name'],'found':bool(klass),'address':hex(klass),'methods':[]}
            report['classes'].append(row)
            if not klass: continue
            for name,count in sorted(methods):
                method,_=process.call('il2cpp_class_get_method_from_name',klass,name,count)
                entry={'name':name,'expected_parameter_count':count,'found':bool(method),'method_info':hex(method)}
                row['methods'].append(entry)
                if not method: continue
                entry['native_entrypoint']=hex(process.pointer(method))
                actual,_=process.call('il2cpp_method_get_param_count',method)
                if actual!=count or actual>32: raise ValueError('Unexpected method signature')
                entry['parameters']=[]
                for index in range(actual):
                    param_name,_=process.call('il2cpp_method_get_param_name',method,index)
                    param_type,_=process.call('il2cpp_method_get_param',method,index)
                    entry['parameters'].append({'name':process.cstring(param_name) if param_name else '',**type_info(param_type)})
                return_type,_=process.call('il2cpp_method_get_return_type',method)
                entry['return_type']=type_info(return_type)
                entry['signature_verified']=bool(return_type and all(x['code'] is not None for x in entry['parameters']))
        report['runtime_metadata_verified']=metadata_verified(report,len(targets))
        if not report['runtime_metadata_verified']:
            report['verification_error']='Some target classes or method signatures were not resolved; no gameplay functionality is verified'
        return report
    finally:
        process.close()
        # Preserve completed observations even if a later class query fails.
        (root/'runtime_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
