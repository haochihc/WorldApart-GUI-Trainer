"""Inspect the game's book-learning routes before enabling bulk learning."""
import json, pathlib, struct
from readonly_runtime import RuntimeReader

def inspect_learning(pid, process):
    r=RuntimeReader(pid);p=process
    def api(name,*args):return p.call(name,*args)[0]
    def describe(tp):
        code=api('il2cpp_type_get_type',tp)
        cl=api('il2cpp_class_from_il2cpp_type',tp)
        return {'code':code,'name':p.cstring(api('il2cpp_class_get_name',cl)),
                'namespace':p.cstring(api('il2cpp_class_get_namespace',cl))} if cl else {'code':code}
    try:
        rows=[]
        for target,names in [('bag',[('CompleteLearnGongfaUseByUid',1)]),('combat',[
            ('CanLearnCorePassiveFromItem',3),('CanLearnSkillFromItem',4),('LearnSkillFromItem',2)])]:
            cl=p.pointer(r.objects[target])
            for name,count in names:
                m=api('il2cpp_class_get_method_from_name',cl,name,count)
                if not m:continue
                rows.append({'target':target,'name':name,'method':hex(m),'entry':hex(p.pointer(m)),
                    'parameters':[dict(describe(api('il2cpp_method_get_param',m,i)),
                        parameter_name=p.cstring(api('il2cpp_method_get_param_name',m,i))) for i in range(count)],
                    'return':describe(api('il2cpp_method_get_return_type',m))})
        result={'read_only':True,'methods':rows,'books':[x for x in r.inventory() if x.get('bag')=='功法']}
        (pathlib.Path(__file__).parent/'learning_routes.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        return result
    finally:r.close()

def learned_state(r):
    """Read the actual learned sets with metadata-checked entry layouts."""
    p=r.process;combat=r.objects['combat'];result={}
    for label,field in [('core','<LearnedCorePassives>k__BackingField'),
                        ('skills','<LearnedSkills>k__BackingField'),
                        ('support','<LearnedSupportSkills>k__BackingField')]:
        obj=r.reference(combat,field);kind=r.object_name(obj)
        if kind not in ('HashSet`1','Dictionary`2'):raise RuntimeError('Unknown learned collection')
        version=r.integer(obj,'_version');count=r.integer(obj,'_lastIndex' if kind=='HashSet`1' else '_count')
        if not 0<=count<=10000:raise RuntimeError('Learned collection bounds mismatch')
        values={}
        if count:
            array=r.reference(obj,'_slots' if kind=='HashSet`1' else '_entries')
            if count>p.pointer(array+24):raise RuntimeError('Learned array bounds mismatch')
            ec=p.pointer(p.pointer(array)+r._getter_offset('il2cpp_class_get_element_class'))
            fs=r.fields(ec);names=['hashCode','next','value'] if kind=='HashSet`1' else ['hashCode','next','key','value']
            if any(fs[n]['type_code']!=8 or fs[n]['offset']!=16+i*4 for i,n in enumerate(names)):
                raise RuntimeError('Learned collection entry layout changed')
            stride=len(names)*4
            for i in range(count):
                row=struct.unpack('<'+'i'*len(names),p.read(array+32+i*stride,stride))
                if row[0]>=0:values[str(row[2])]=1 if kind=='HashSet`1' else row[3]
        if r.integer(obj,'_version')!=version:raise RuntimeError('Learned collection changed during read')
        result[label]=values
    return result

def is_learned(book,details,state):
    target=str(details['LearnTargetId']);level=details['LearnTargetLevel']
    if book['type']=='心法':return target in state['core']
    return max(state['skills'].get(target,0),state['support'].get(target,0))>=level

def learn_inventory(session):
    """Finish owned books through the game's bag transaction, never patch flags."""
    from ui_locator import panel_snapshot
    r=session.reader
    active=[x for x in panel_snapshot(session.pid)['panels'] if x['class']=='LearnGongfaPanel' and x['flags'].get('isShowing')]
    if active:raise RuntimeError('Exit the learning minigame before learning inventory books')
    books=[x for x in r.inventory() if x.get('runtime_class')=='GongfaBagItem' and x.get('count',0)>0]
    if len(books)>1000:raise RuntimeError('Too many books for one batch')
    pending=sorted(books,key=lambda x:(x.get('type')!='心法',x['uid']))
    report={'feature':'basic.learn_inventory','before':learned_state(r),'results':[],
            'mutation_attempted':False,'verified':False,'rule':'Game BagModel.CompleteLearnGongfaUseByUid; normal book consumption and prerequisites'}
    try:
        for _ in range(len(books)+1):
            remaining=[];progress=False
            for book in pending:
                if r._resolve()['player']!=r.objects['player']:
                    raise RuntimeError('Loaded save changed during batch; reconnect')
                fresh=next((x for x in r.inventory() if x.get('uid')==book['uid']),None)
                if not fresh:raise RuntimeError('Book disappeared during batch; stop without retry')
                details=r.bag_item_details(book['uid'])['primitive_fields'];before=learned_state(r)
                entry={k:book[k] for k in ('uid','item_id','name')}
                if is_learned(book,details,before):
                    report['results'].append({**entry,'status':'already_learned'});continue
                report['mutation_attempted']=True
                success=session.invoke('bag','CompleteLearnGongfaUseByUid',[10],[struct.pack('<q',book['uid'])],2)
                after=learned_state(r);slots=r.inventory()
                count=next((x['count'] for x in slots if x.get('uid')==book['uid']),0)
                if success:
                    if not is_learned(book,details,after) or count!=fresh['count']-1:
                        raise RuntimeError('Learning result or book consumption unconfirmed; stop without retry')
                    additions={k:{i:v for i,v in after[k].items() if v>before[k].get(i,0)} for k in after}
                    report['results'].append({**entry,'status':'learned','before_count':fresh['count'],'after_count':count,
                                              'learning_changes':additions})
                    progress=True
                else:
                    if after!=before or count!=fresh['count']:
                        raise RuntimeError('Rejected learning changed game state; stop without retry')
                    remaining.append(book)
            pending=remaining
            if not pending or not progress:break
        report['results'] += [{**{k:x[k] for k in ('uid','item_id','name')},'status':'blocked_by_game_rules'} for x in pending]
        report['after']=learned_state(r);report['verified']=True
    except Exception as exc:
        report['error']=str(exc);report['retry_safe']=False
    (pathlib.Path(__file__).parent/'last_learning_batch.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report
