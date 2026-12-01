"""Player UI alignment = serialized reputation.playerGood + playerEvil."""
import struct
from live_reputation import bound,manager
from npc_details import checked_method
from persistent_transport import call

def read(s,parameters=None):
    component=bound(s);obj=manager(s)
    m=checked_method(s,obj,'GetPlayerAlignmentValue',[],8)
    value=call(s.process,s.user,s.window,m,obj,[],True,'<i')['value']
    good=s.reader.integer(component,'playerGood');evil=s.reader.integer(component,'playerEvil')
    if good<0 or evil>0 or good+evil!=value:raise RuntimeError('主控角色善恶组件与游戏界面读取值不一致')
    return value

def apply(s,parameters):
    value=parameters['value'];before=read(s)
    if value!=before:
        delta=value-before
        if not -2147483648<=delta<=2147483647:raise ValueError('善恶差值超出游戏整数范围')
        obj=manager(s);s.reader.objects['alignment_manager']=obj
        m=s.method('alignment_manager','ChangePlayerAlignment',[8,14,2,2,21],2)
        t=s.process.call('il2cpp_method_get_param',m,4)[0];cl=s.process.call('il2cpp_class_from_il2cpp_type',t)[0]
        if s.reader.class_name(cl)!='Nullable`1' or not s.process.call('il2cpp_class_is_valuetype',cl)[0] or s.process.call('il2cpp_class_value_size',cl,bytes(4))[0]!=8:
            raise RuntimeError('善恶显示差值的可空整数参数发生变化')
        fields=s.reader.fields(cl)
        if {(x['offset'],x['type_code']) for x in fields.values() if not x['static']}!={(16,2),(20,8)}:raise RuntimeError('善恶可空参数字段布局发生变化')
        bound(s)
        call(s.process,s.user,s.window,m,obj,[struct.pack('<i',delta),None,b'\0',b'\0',bytes(8)],True,'<?')
    after=read(s);component=bound(s)
    good=s.reader.integer(component,'playerGood');evil=s.reader.integer(component,'playerEvil')
    return {'feature':'character.alignment','before':before,'after':after,'good':good,'evil':evil,'serialized_alignment':good+evil,'verified':after==value==good+evil,'value_scope':'player_reputation_alignment'}
