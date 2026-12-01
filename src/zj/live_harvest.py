"""Clear actual current-scene recovery keys through the game's notification path."""
import struct
from ui_locator import game_manager

def context(r):
    manager=game_manager(r,'SpaceManager')
    handler=r.reference(manager,'_currentSpaceHandler')
    if not handler:raise RuntimeError('No current scene handler')
    model=r.reference(handler,'<Model>k__BackingField','SpaceModel')
    state=r.reference(model,'<InteractState>k__BackingField','SpaceInteractStateData')
    collection=r.reference(state,'<HarvestUnits>k__BackingField','Dictionary`2')
    return handler,collection

def keys(r,collection):
    p=r.process;count=r.integer(collection,'_count');version=r.integer(collection,'_version')
    if not 0<=count<=10000:raise RuntimeError('Harvest dictionary bounds invalid')
    if not count:return []
    array=r.reference(collection,'_entries')
    if count>p.pointer(array+24):raise RuntimeError('Harvest capacity mismatch')
    ec=p.pointer(p.pointer(array)+r._getter_offset('il2cpp_class_get_element_class'));fs=r.fields(ec)
    if any((fs[n]['offset'],fs[n]['type_code'])!=pair for n,pair in {'hashCode':(16,8),'key':(24,17),'value':(32,10)}.items()):
        raise RuntimeError('Harvest dictionary entry layout changed')
    result=[]
    for index in range(count):
        row=p.read(array+32+24*index,24)
        if struct.unpack_from('<i',row,0)[0]>=0:result.append(struct.unpack_from('<i',row,8)[0])
    if r.integer(collection,'_version')!=version:raise RuntimeError('Harvest dictionary changed during read')
    return result

def clear(session):
    r=session.reader;handler,collection=context(r);before=keys(r,collection)
    r.objects['space_handler']=handler
    session.method('space_handler','ClearHarvestCooldown',[17,2],1)
    for key in before:session.invoke('space_handler','ClearHarvestCooldown',[17,2],[struct.pack('<i',key),struct.pack('<?',True)])
    after=keys(r,context(r)[1])
    return {'feature':'basic.harvest_reset','cleared_keys':before,'remaining_keys':after,'verified':not after}
