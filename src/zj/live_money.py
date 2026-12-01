"""Currency edits through real bag transactions, not raw stack writes."""
import struct
from main_thread_probe import item_add_signature

def count(session):return session.number('bag','GetItemCount',10,[struct.pack('<i',50000)],[17])

def set_count(session,value):
    if type(value) is not int or not 0<=value<=2147483647:raise ValueError('Currency must be an Int32 nonnegative integer')
    before=count(session)
    if before!=value:
        signature=item_add_signature(session.process,session.process.pointer(session.reader.objects['bag']))
        fields=signature['parameters'][2].get('fields',[])
        sources=[x['literal_value'] for x in fields if x.get('name')=='GMCommand']
        if len(sources)!=1:raise RuntimeError('GM currency source is missing')
        source=struct.pack('<i',sources[0]);delta=value-before
        if abs(delta)>2147483647:raise ValueError('Currency delta exceeds the game transaction limit')
        if delta>0:
            size=signature['parameters'][3].get('size')
            if size!=28:raise RuntimeError('Game item context layout changed')
            session.invoke('bag','AddItem',[17,8,17,21,18],[struct.pack('<i',50000),struct.pack('<i',delta),source,bytes(size),None],18)
        else:
            ok=session.invoke('bag','Remove',[17,8,17,18],[struct.pack('<i',50000),struct.pack('<i',-delta),source,None],2)
            if not ok:raise RuntimeError('Game rejected currency removal')
    after=count(session)
    return {'feature':'character.spirit_stones','before':before,'after':after,'verified':after==value}

