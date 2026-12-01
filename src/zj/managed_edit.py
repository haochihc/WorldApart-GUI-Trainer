"""Rooted game objects for UID-scoped artifact list replacements."""
import struct,json,pathlib
from runtime_probe import select_target_image

class Objects:
    def __init__(self,session):self.s=session;self.handles=[]
    def klass(self,full):
        p=self.s.process;maps=json.loads((pathlib.Path(__file__).parent/'type_images.json').read_text(encoding='utf8'))
        image=select_target_image(p.inspect_images(),maps,full);ns,name=full.rsplit('.',1)
        result=p.call('il2cpp_class_from_name',image['address'],ns,name)[0]
        if not result:raise RuntimeError('Required artifact entry class not found')
        return result
    def new(self,klass):
        p=self.s.process;handle=p.call('il2cpp_object_new',klass)[0]
        if not handle:raise RuntimeError('Managed allocation failed')
        self.handles.append(handle);obj=p.call('il2cpp_gchandle_get_target',handle)[0]
        if not obj:raise RuntimeError('Managed allocation was not rooted')
        return obj
    def invoke(self,obj,name,codes,args,ret=1):
        self.s.reader.objects['edit_object']=obj;self.s.edit_handles=self.handles
        return self.s.invoke('edit_object',name,codes,args,ret)
    def list(self,old,entry_class,rows,fields):
        if not old:raise RuntimeError('Artifact collection is not initialized')
        r=self.s.reader;result=self.new(r.process.pointer(old))
        self.invoke(result,'.ctor',[],[])
        klass=self.klass(entry_class)
        for row in rows:
            obj=self.new(klass);self.invoke(obj,'.ctor',[],[])
            for prop,code,key in fields:
                if code is None:
                    code=r.field(obj,'<'+prop+'>k__BackingField')['type_code']
                    if code not in (8,17):raise RuntimeError('Artifact entry identifier type changed')
                self.invoke(obj,'set_'+prop,[code],[struct.pack('<f' if code==12 else '<i',row[key])])
            self.invoke(result,'Add',[18],[struct.pack('<Q',obj)])
        return result
    def close(self):
        for handle in reversed(self.handles):self.s.process.call('il2cpp_gchandle_free',handle)
        self.handles=[]
