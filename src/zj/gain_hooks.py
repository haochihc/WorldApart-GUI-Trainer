"""Checked, reversible scalar hooks: harvest reward count and player cultivate EXP.

Resolve methods from IL2CPP, match independent prefixes, never patch caller RVAs.
No loot source guesses or inventory polling; multiply one settlement exactly once.
"""
import pathlib,struct,math
from native import Process
from persistent_transport import birth
from combat_switches import Code,jump,FrozenThreads,write_code
from live_time import disk_bytes
STATES={}
ROOT=pathlib.Path(__file__).parent
ROUTES={
 # Build 26559738 prologues. Harvest's 7-byte RIP-relative compare is relocated
 # when the trampoline is built; the EXP prologue contains no relative instruction.
 'basic.harvest_multiplier':{'prefix':bytes.fromhex('40555641564883ec30803d4eb9180700'),'boundaries':[0,2,3,5,9],'kind':'harvest'},
 'basic.experience_multiplier':{'prefix':bytes.fromhex('488bc4488958184889702089501048894808'),'boundaries':[0,3,7,11,14],'kind':'exp'},
}

def prologue_matches(route,memory):
    """prefix 里若含 RIP 相对偏移，游戏每次构建都会变，不能整段比较。

    harvest 的前缀布局：40 55 56 41 56 | 48 83 ec 30 | 80 3d <rel32> 00
    固定段 = [0:10] 与末字节 0；rel32（10:14）必须重新从内存读，交给
    relocate_prefix 换算成绝对地址，否则会跳到旧版本的变量上去。
    """
    pfx = route['prefix']
    if len(memory) != len(pfx):
        return False
    if route.get('kind') == 'harvest':
        return memory[:10] == pfx[:10] and memory[-1] == pfx[-1]
    return memory == pfx


def relocate_prefix(original,address):
    """Replace a trailing `cmp byte [rip+d],0` with an absolute equivalent."""
    if original[-7:-5]!=b'\x80\x3d' or original[-1]!=0:return original
    target=address+len(original)+struct.unpack('<i',original[-5:-1])[0]
    return original[:-7]+b'\x50\x48\xb8'+struct.pack('<Q',target)+b'\x80\x38\x00\x58'

def scale(value,factor):
    if value<=0:return value
    return min(2147483647,max(0,int(value*factor)))

def world_guard(b,control,offsets,kind):
    b.add(b'\x49\xbb'+struct.pack('<Q',control)) # r11=control
    b.add(b'\x41\x80\x3b\x01');b.branch(b'\x0f\x85','done')
    b.add(b'\x4d\x8b\x53\x10') # r10=store manager
    b.add(b'\x4d\x8b\x92'+struct.pack('<i',offsets['store']))
    b.add(b'\x4d\x3b\x53\x18');b.branch(b'\x0f\x85','done')
    b.add(b'\x4d\x8b\x92'+struct.pack('<i',offsets['world']))
    b.add(b'\x4d\x3b\x53\x20');b.branch(b'\x0f\x85','done')
    b.add(b'\x4d\x8b\x92'+struct.pack('<i',offsets['player']))
    b.add(b'\x4d\x3b\x53\x28');b.branch(b'\x0f\x85','done')
    if kind=='exp':
        b.add(b'\x49\x3b\x4b\x30');b.branch(b'\x0f\x85','done') # exact combat instance

def scaler(kind,control,offsets):
    b=Code();b.add(b'\x9c\x50\x41\x52\x41\x53') # preserve flags/rax/r10/r11
    b.add(b'\x48\x83\xec\x10\xf3\x0f\x7f\x04\x24') # save xmm0
    world_guard(b,control,offsets,kind)
    # exp argument EDX; harvest return EAX is saved 32 bytes above local scratch.
    if kind=='harvest':b.add(b'\x8b\x44\x24\x20\x85\xc0')
    else:b.add(b'\x85\xd2')
    b.branch(b'\x0f\x8e','done')
    b.add(b'\x41\x89'+(b'\x43' if kind=='harvest' else b'\x53')+b'\x48') # before
    b.add(b'\xf2\x0f\x2a'+(b'\xc0' if kind=='harvest' else b'\xc2'))
    b.add(b'\xf2\x41\x0f\x59\x43\x08\xf2\x41\x0f\x5d\x43\x50') # *=double factor; min INTMAX
    if kind=='harvest':
        b.add(b'\xf2\x0f\x2c\xc0\x89\x44\x24\x20\x41\x89\x43\x4c')
    else:b.add(b'\xf2\x0f\x2c\xd0\x41\x89\x53\x4c')
    b.add(b'\xf0\x49\xff\x43\x40') # atomic hit counter
    b.label('done');b.add(b'\xf3\x0f\x6f\x04\x24\x48\x83\xc4\x10\x41\x5b\x41\x5a\x58\x9d')
    return b.finish()

def stub(kind,control,offsets,original,address,allocation,original_length=None):
    if original_length is None:original_length=len(original)
    if kind=='exp':
        code=scaler(kind,control,offsets);tail=len(code)
        return code+original+jump(address+original_length),tail
    # Native harvest callback returns the final reward count incl. bonus herbs.
    trampoline=allocation+1024
    wrapper=b'\x48\x83\xec\x28\x48\xb8'+struct.pack('<Q',trampoline)+b'\xff\xd0\x48\x83\xc4\x28'
    code=wrapper+scaler(kind,control,offsets)+b'\xc3'
    if len(code)>1024:raise RuntimeError('Harvest stub too large')
    return code+bytes(1024-len(code))+original+jump(address+original_length),1024

def locate(s,feature):
    from npc_details import checked_method
    p=s.process;r=s.reader
    if feature=='basic.experience_multiplier':
        obj=r.objects['combat'];m=checked_method(s,obj,'AddCultivateExp',[8,2,8],2)
        return p.pointer(m)
    images=p.inspect_images();matches=[]
    for image in images:
        cl=p.call('il2cpp_class_from_name',image['address'],'Game','SpaceInteractAreaElementModel')[0]
        if cl:matches.append(cl)
    if len(matches)!=1:raise RuntimeError('采集模型类型缺失或歧义')
    methods=[];it=bytes(8)
    for _ in range(128):
        child,it=p.call('il2cpp_class_get_nested_types',matches[0],it)
        if not child:break
        mi=bytes(8)
        for _ in range(128):
            m,mi=p.call('il2cpp_class_get_methods',child,mi)
            if not m:break
            name=p.cstring(p.call('il2cpp_method_get_name',m)[0])
            if not name.startswith('<OpenTargetSceneHarvestImpl>b__') or p.call('il2cpp_method_get_param_count',m)[0]!=2:continue
            if p.call('il2cpp_method_get_flags',m,bytes(4))[0]&16:continue
            codes=[p.call('il2cpp_type_get_type',p.call('il2cpp_method_get_param',m,i)[0])[0] for i in range(2)]
            ret=p.call('il2cpp_type_get_type',p.call('il2cpp_method_get_return_type',m)[0])[0]
            if codes!=[17,8] or ret!=8:continue
            tp=p.call('il2cpp_method_get_param',m,0)[0];tc=p.call('il2cpp_class_from_il2cpp_type',tp)[0]
            if r.class_name(tc)!='TbItemId' or p.call('il2cpp_class_value_size',tc,bytes(4))[0]!=4:continue
            methods.append(p.pointer(m))
    if len(methods)!=1:raise RuntimeError('采集奖励数量回调缺失或接口改变，未安装倍率')
    return methods[0]

def read(s,feature):
    state=STATES.get((s.pid,birth(s.process),feature))
    if not state:return {'value':1.0,'enabled':False,'hits':0,'last_before':None,'last_after':None}
    data=s.process.read(state['control'],88)
    return {'value':struct.unpack_from('<d',data,8)[0],'enabled':bool(data[0]),'hits':struct.unpack_from('<Q',data,64)[0],
            'last_before':struct.unpack_from('<i',data,72)[0],'last_after':struct.unpack_from('<i',data,76)[0]}

def restore(p,state):
    p.write_bridge_buffer(state['control'],bytes(1))
    with FrozenThreads(p) as frozen:
        current=p.read(state['address'],len(state['original']))
        if current==state['patch']:
            # Threads still in old stubs may finish via original trampoline.
            # Retain the allocation until the game exits.
            write_code(p,state['address'],state['original'])
        elif current!=state['original']:raise RuntimeError('倍率补丁已被其他程序改变，未覆盖未知代码')

def configure(s,feature,value):
    if feature not in ROUTES or isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):raise ValueError('倍率参数无效')
    minimum=.01 if feature=='basic.harvest_multiplier' else 0
    if not minimum<=value<=10000:raise ValueError('倍率超出允许范围')
    p=s.process;r=s.reader;key=(s.pid,birth(p),feature);state=STATES.get(key);before=read(s,feature)
    if value==1:
        if state:restore(p,state);STATES.pop(key)
        return {'feature':feature,'before':before,'after':read(s,feature),'verified':True,'restored':True}
    if state is None:
        address=locate(s,feature);route=ROUTES[feature];size=len(route['prefix'])
        # 用内存里的真实字节当作 original：RIP 偏移随版本变化，必须现场读
        original=p.read(address,size)
        if not prologue_matches(route,original):
            raise RuntimeError('倍率方法结构与预期不符（游戏版本可能已更新），未安装')
        if disk_bytes(p,address,size)!=original:
            raise RuntimeError('该方法已被其他程序修改，为避免覆盖未安装')
        manager=r.objects['store_manager'];store=r.objects['store'];world=r.objects['world'];player=r.objects['player']
        offsets={'store':r.field(manager,'_gameStore')['offset'],'world':r.field(store,'_gameWorld')['offset'],'player':r.field(world,'<PlayerModel>k__BackingField')['offset']}
        if r._resolve()['world']!=world:raise RuntimeError('存档正在切换，请重新连接')
        allocation=p.allocate(4096);control=allocation+2048;data=bytearray(128)
        struct.pack_into('<d',data,8,float(value));struct.pack_into('<5Q',data,16,manager,store,world,player,r.objects['combat']);struct.pack_into('<d',data,80,2147483647.)
        p.write_bridge_buffer(control,bytes(data))
        trampoline_original=relocate_prefix(original,address)
        code,tail=stub(route['kind'],control,offsets,trampoline_original,address,allocation,len(original))
        p.write_bridge_buffer(allocation,code)
        patch=jump(allocation)+bytes([0x90])*(len(original)-14)
        state={'address':address,'original':original,'patch':patch,'control':control,'allocation':allocation,'world':world,'trampoline':allocation+tail,'boundaries':route['boundaries']}
        with FrozenThreads(p) as frozen:
            frozen.relocate(address,len(original),state['trampoline'],state['boundaries'])
            try:write_code(p,address,patch)
            except Exception:write_code(p,address,original);raise
        STATES[key]=state
    if r._resolve()['world']!=state['world']:raise RuntimeError('倍率已绑定旧存档，请设为1恢复后在当前存档重新应用')
    with FrozenThreads(p):
        p.write_bridge_buffer(state['control']+8,struct.pack('<d',float(value)));p.write_bridge_buffer(state['control'],b'\x01')
    after=read(s,feature)
    return {'feature':feature,'before':before,'after':after,'verified':after['enabled'] and after['value']==float(value),
            'scope':'采集最终奖励数量' if feature=='basic.harvest_multiplier' else '主控角色正向修为经验；不含生活技能经验','reset_value':1}

def close_all():
    errors=[]
    for key,state in list(STATES.items()):
        p=None
        try:
            p=Process(key[0],invoke=True)
            if birth(p)==key[1]:restore(p,state)
            STATES.pop(key,None)
        except OSError:
            from discovery import process_candidates
            if key[0] not in process_candidates():STATES.pop(key,None)
            else:errors.append('无法恢复游戏倍率：PID '+str(key[0]))
        except Exception as error:errors.append(str(error))
        finally:
            if p:p.close()
    if errors:raise RuntimeError('；'.join(errors))
