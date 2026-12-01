"""Live readback for the fingerprinted build. Does not allocate or write game memory."""
import json, pathlib, struct, datetime
from native import Process
from runtime_probe import validate_build

class RuntimeReader:
    def __init__(self,pid):
        self.root=pathlib.Path(__file__).parent; self.fingerprint=validate_build(self.root,pid)
        self.report=json.loads((self.root/'object_probe.json').read_text(encoding='utf8'))
        if self.report['pid']!=pid or self.report['metadata_sha256']!=self.fingerprint: raise ValueError('Object layout report is stale')
        self.process=Process(pid); self.pid=pid; self.layout={x['name']:x for x in self.report['classes']}
        manager=self.layout['Game.Model.GameStoreManager']['hierarchy'][0]
        klass=int(manager['class'],16); first=int(manager['fields'][0]['field_info'],16)
        offsets=[i for i in range(0,320,8) if self.process.pointer(klass+i)==first]
        if len(offsets)!=1: self.close(); raise RuntimeError('Cannot identify class field-table layout')
        self.field_table_offset=offsets[0]; self._field_cache={}
        self.name_offset=self._getter_offset('il2cpp_class_get_name')
        self.parent_offset=self._getter_offset('il2cpp_class_get_parent')
        self.static_offset=self._getter_offset('il2cpp_class_get_static_field_data')
        if self.class_name(klass)!='GameStoreManager': self.close(); raise RuntimeError('Class report no longer matches the running process')
        self.objects=self._resolve()
    def close(self): self.process.close()
    def _getter_offset(self,api):
        p=self.process; address=p.api[api]
        for _ in range(4):
            code=p.read(address,16)
            if code[0]!=0xe9: break
            address+=5+struct.unpack_from('<i',code,1)[0]
        if code[:3]==b'\x48\x8b\x41' and code[4]==0xc3: return struct.unpack_from('<b',code,3)[0]
        if code[:3]==b'\x48\x8b\x81' and code[7]==0xc3: return struct.unpack_from('<i',code,3)[0]
        raise RuntimeError('Unrecognized class accessor; refuse guessed offsets')
    def class_name(self,klass): return self.process.cstring(self.process.pointer(klass+self.name_offset))
    def object_name(self,address): return self.class_name(self.process.pointer(address))
    def fields(self,klass,inherited=True):
        key=(klass,inherited)
        if key in self._field_cache: return self._field_cache[key]
        result={}; visited=set(); p=self.process
        for _ in range(16):
            if not klass or klass in visited: break
            visited.add(klass); table=p.pointer(klass+self.field_table_offset)
            if table:
                for index in range(2048):
                    raw=p.read(table+index*32,32)
                    name,tp,parent,offset,token=struct.unpack('<QQQiI',raw)
                    if parent!=klass or token>>24!=4: break
                    typebytes=p.read(tp,12); flags=struct.unpack_from('<H',typebytes,8)[0]
                    fieldname=p.cstring(name)
                    result.setdefault(fieldname,{'name':fieldname,'offset':offset,'static':bool(flags&16),'type_code':typebytes[10],
                                                'declaring_class':klass,'field_info':table+index*32})
            if not inherited: break
            klass=p.pointer(klass+self.parent_offset)
        self._field_cache[key]=result
        return result
    def field(self,obj,name):
        f=self.fields(self.process.pointer(obj)).get(name)
        if not f or f['static'] or f['offset']<16: raise ValueError('Missing instance field '+name)
        return f
    def reference(self,obj,name,expected=None):
        f=self.field(obj,name); value=self.process.pointer(obj+f['offset'])
        if value and expected and self.object_name(value)!=expected: raise ValueError('Unexpected reference type for '+name)
        return value
    def integer(self,obj,name):
        f=self.field(obj,name); code=f['type_code']
        if code not in (8,9,10,11,2): raise ValueError('Field is not a primitive integer: '+name)
        fmt={8:'<i',9:'<I',10:'<q',11:'<Q',2:'<?'}[code]
        return struct.unpack(fmt,self.process.read(obj+f['offset'],struct.calcsize(fmt)))[0]
    def string(self,address):
        if not address: return ''
        if self.object_name(address)!='String': raise ValueError('Expected managed string')
        length=struct.unpack('<i',self.process.read(address+16,4))[0]
        if not 0<=length<=32768: raise ValueError('Invalid managed string length')
        return self.process.read(address+20,length*2).decode('utf-16-le') if length else ''
    def _resolve(self):
        p=self.process; klass=int(self.layout['Game.Model.GameStoreManager']['hierarchy'][0]['class'],16)
        candidates=set()
        for field in self.fields(klass).values():
            if not field['static'] or field['offset']<0 or field['type_code'] not in (18,21):continue
            static=p.pointer(field['declaring_class']+self.static_offset)
            if not static:continue
            obj=p.pointer(static+field['offset'])
            if not obj:continue
            kind=self.object_name(obj)
            if kind=='GameStoreManager':candidates.add(obj)
            elif kind=='Lazy`1':
                for name in ('_value','m_value','value','<Value>k__BackingField'):
                    valuefield=self.fields(p.pointer(obj)).get(name)
                    if not valuefield or valuefield['static'] or valuefield['offset']<16 or valuefield['type_code'] not in (18,21):continue
                    manager=p.pointer(obj+valuefield['offset'])
                    if manager and self.object_name(manager)=='GameStoreManager':candidates.add(manager)
        if len(candidates)!=1:raise RuntimeError('Store singleton missing or ambiguous; do not force initialization')
        manager=candidates.pop()
        store=self.reference(manager,'_gameStore','GameStore')
        if not store: raise RuntimeError('No save loaded')
        world=self.reference(store,'_gameWorld','GameWorldModel')
        if not world: raise RuntimeError('No game world loaded')
        player=self.reference(world,'<PlayerModel>k__BackingField','PlayerModel')
        if not player: raise RuntimeError('No current player')
        result={'store_manager':manager,'store':store,'world':world,'player':player}
        expected={'bag':'BagModel','combat':'CombatModel','alchemy':'AlchemyModel','refiningPills':'RefiningPillsModel','talentPath':'TalentPathModel'}
        for name,kind in expected.items(): result[name]=self.reference(player,name,kind)
        return result
    def object_summary(self,name):
        obj=self.objects[name]; result={'address':hex(obj),'class':self.object_name(obj),'primitive_fields':{}}
        for field in self.fields(self.process.pointer(obj)).values():
            if not field['static'] and field['type_code'] in (2,8,9,10,11):
                result['primitive_fields'][field['name']]=self.integer(obj,field['name'])
        return result
    def inventory(self,bag=None):
        from catalog import Catalog
        p=self.process; catalog=Catalog(); bag=self.objects['bag'] if bag is None else bag
        items=self.reference(bag,'<Items>k__BackingField','List`1')
        count=self.integer(items,'_size'); version=self.integer(items,'_version')
        if not 0<=count<=100000: raise ValueError('Invalid inventory size')
        array=self.reference(items,'_items')
        capacity=p.pointer(array+24)
        if count>capacity or capacity>1000000: raise ValueError('Invalid inventory array bounds')
        pointers=struct.unpack('<'+'Q'*count,p.read(array+32,count*8)) if count else []
        rows=[]
        for index,obj in enumerate(pointers):
            if not obj:
                rows.append({'slot_index':index,'empty':True}); continue
            itemfield=self.field(obj,'ItemId'); countfield=self.field(obj,'Count')
            if countfield['offset']-itemfield['offset']!=4: raise ValueError('Unverified item ID structure size')
            itemid=struct.unpack('<i',p.read(obj+itemfield['offset'],4))[0]
            row={'slot_index':index,'uid':self.integer(obj,'Uid'),'item_id':itemid,'count':self.integer(obj,'Count'),
                 'is_equipped':self.integer(obj,'IsEquipped'),'runtime_class':self.object_name(obj)}
            if itemid in catalog.items:
                info=catalog.item(itemid)
                row.update({k:info[k] for k in ('name','bag','type','description')})
            else: row['name']='Unmapped runtime item ID'
            rows.append(row)
        if self.integer(items,'_version')!=version or self.integer(items,'_size')!=count: raise RuntimeError('Inventory changed during read; retry')
        return rows
    def snapshot(self):
        p=self.process; player=self.objects['player']; manager=self.objects['store_manager']
        result={'pid':self.pid,'metadata_sha256':self.fingerprint,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'read_only':True,'objects':{k:hex(v) for k,v in self.objects.items()},
                'player_name':self.string(self.reference(player,'playerName')),
                'selected_slot':self.string(self.reference(manager,'<SelectedSlotId>k__BackingField')),
                'components':{name:self.object_summary(name) for name in ('alchemy','refiningPills','talentPath') if self.objects.get(name)},
                'inventory':self.inventory()}
        return result

    def bag_item_details(self,uid):
        """Resolve a bag instance by stable UID, then read its primitive fields."""
        if type(uid) is not int: raise ValueError('UID must be an integer')
        p=self.process; items=self.reference(self.objects['bag'],'<Items>k__BackingField','List`1')
        count=self.integer(items,'_size'); version=self.integer(items,'_version'); array=self.reference(items,'_items')
        if not 0<=count<=100000 or count>p.pointer(array+24): raise ValueError('Inventory bounds mismatch')
        pointers=struct.unpack('<'+'Q'*count,p.read(array+32,count*8)) if count else []
        matches=[obj for obj in pointers if obj and self.integer(obj,'Uid')==uid]
        if len(matches)!=1: raise ValueError('Expected exactly one bag instance for UID')
        obj=matches[0]; result={'uid':uid,'runtime_class':self.object_name(obj),'primitive_fields':{},'fields':[]}
        formats={2:'<?',4:'<b',5:'<B',6:'<h',7:'<H',8:'<i',9:'<I',10:'<q',11:'<Q',12:'<f',13:'<d'}
        for field in self.fields(p.pointer(obj)).values():
            if field['static'] or field['offset']<16: continue
            result['fields'].append({k:field[k] for k in ('name','offset','type_code')})
            fmt=formats.get(field['type_code'])
            if fmt: result['primitive_fields'][field['name']]=struct.unpack(fmt,p.read(obj+field['offset'],struct.calcsize(fmt)))[0]
        if self.integer(items,'_version')!=version: raise RuntimeError('Inventory changed during instance read')
        return result

    def bag_object(self,uid):
        """Resolve exactly one current instance by UID without invoking game code."""
        p=self.process;items=self.reference(self.objects['bag'],'<Items>k__BackingField','List`1')
        count=self.integer(items,'_size');version=self.integer(items,'_version');array=self.reference(items,'_items')
        if not 0<=count<=100000 or count>p.pointer(array+24):raise RuntimeError('Inventory bounds changed')
        pointers=struct.unpack('<'+'Q'*count,p.read(array+32,count*8)) if count else []
        rows=[obj for obj in pointers if obj and self.integer(obj,'Uid')==uid]
        if len(rows)!=1 or self.integer(items,'_version')!=version:raise RuntimeError('所选物品已变更，请重新读取背包')
        return rows[0]

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(); parser.add_argument('--pid',type=int,required=True); args=parser.parse_args()
    reader=RuntimeReader(args.pid)
    try:
        snapshot=reader.snapshot()
        (reader.root/'runtime_state.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({k:snapshot[k] for k in ('player_name','selected_slot','objects','components')},ensure_ascii=True,indent=2))
    finally: reader.close()
