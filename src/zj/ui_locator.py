"""Read existing manager and panel registries. No Unity searches or initialization."""
import struct,json,pathlib
from readonly_runtime import RuntimeReader

def _list_refs(reader,obj):
    if reader.object_name(obj)!='List`1':raise ValueError('Expected a managed reference list')
    p=reader.process;count=reader.integer(obj,'_size');version=reader.integer(obj,'_version');array=reader.reference(obj,'_items')
    if not 0<=count<=10000 or count>p.pointer(array+24):raise ValueError('List bounds mismatch')
    values=struct.unpack('<'+'Q'*count,p.read(array+32,count*8)) if count else []
    if reader.integer(obj,'_version')!=version:raise RuntimeError('Manager list changed during read')
    return [x for x in values if x]

def game_manager(reader,name):
    klass=int(reader.layout['Game.A1Main']['hierarchy'][0]['class'],16)
    field=reader.fields(klass)['_instance'];p=reader.process
    main=p.pointer(p.pointer(field['declaring_class']+reader.static_offset)+field['offset'])
    if not main or reader.object_name(main)!='A1Main':raise RuntimeError('Game manager root unavailable')
    managers=_list_refs(reader,reader.reference(main,'_managers'))
    matches=[x for x in managers if reader.object_name(x)==name]
    if len(matches)!=1:raise RuntimeError('Expected one current manager '+name)
    return matches[0]

def dictionary_refs(reader,obj):
    p=reader.process
    if reader.object_name(obj)!='Dictionary`2':raise ValueError('Expected a managed dictionary')
    count=reader.integer(obj,'_count');version=reader.integer(obj,'_version')
    if not 0<=count<=10000:raise ValueError('Dictionary count invalid')
    if not count:return []
    array=reader.reference(obj,'_entries')
    if count>p.pointer(array+24):raise ValueError('Dictionary array bounds mismatch')
    ec=p.pointer(p.pointer(array)+reader._getter_offset('il2cpp_class_get_element_class'))
    fields=reader.fields(ec);h=fields['hashCode'];key=fields['key'];value=fields['value']
    if h['offset']!=16 or key['offset']!=24 or key['type_code'] not in (8,17) or value['type_code'] not in (18,28):
        raise ValueError('Dictionary is not the expected int-key, object-value layout')
    stride=(value['offset']-16+8+7)//8*8
    if stride!=24:raise ValueError('Dictionary entry size is not verified')
    rows=[]
    for index in range(count):
        raw=p.read(array+32+index*stride,stride)
        if struct.unpack_from('<i',raw,0)[0]<0:continue
        ptr=struct.unpack_from('<Q',raw,value['offset']-16)[0]
        if ptr:rows.append({'key':struct.unpack_from('<i',raw,key['offset']-16)[0],'object':ptr,'class':reader.object_name(ptr)})
    if reader.integer(obj,'_version')!=version:raise RuntimeError('Panel dictionary changed during read')
    return rows

def panel_snapshot(pid):
    r=RuntimeReader(pid)
    try:
        ui=game_manager(r,'UIManager');registry=r.reference(ui,'_panelRegistry','PanelRegistry')
        panels=dictionary_refs(r,r.reference(registry,'_instances'))
        result=[]
        for row in panels:
            obj=row['object'];fields=r.fields(r.process.pointer(obj));flags={}
            for name in ('isShowing','isInitialized','<IsPaused>k__BackingField','<IsInteractable>k__BackingField'):
                if name in fields:flags[name]=r.integer(obj,name)
            result.append({**row,'object':hex(obj),'flags':flags})
        return {'pid':pid,'read_only':True,'player_name':r.string(r.reference(r.objects['player'],'playerName')),
                'registry':'UIManager._panelRegistry._instances','panels':result}
    finally:r.close()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--pid',type=int,required=True);args=parser.parse_args()
    result=panel_snapshot(args.pid)
    (pathlib.Path(__file__).parent/'ui_panels.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=True,indent=2))
