"""UI-independent command contracts. Unverified writes fail closed."""
import json, pathlib, math, uuid, datetime
from catalog import Catalog

class FeatureUnavailable(RuntimeError): pass
EXECUTION_STATES={'gameplay_verified','runtime_readback_verified','implemented'}

class Backend:
    def __init__(self,pid=None):
        self.root=pathlib.Path(__file__).parent
        self.catalog=Catalog()
        self.features={x['id']:x for x in json.loads((self.root/'features.json').read_text(encoding='utf8'))}
        self._handlers={}; self._readbacks={}
        if pid is not None:
            if type(pid) is not int or pid<=0: raise ValueError('Invalid game PID')
            if self.features['items.add']['verification'] in EXECUTION_STATES:
                from live_items import add_item
                from readonly_runtime import RuntimeReader
                def add(parameters):
                    result=add_item(pid,**parameters)
                    if not result.get('verified'): raise RuntimeError(result.get('error','Item addition was not confirmed; do not retry automatically'))
                    return result
                def readback(parameters):
                    reader=RuntimeReader(pid)
                    try:
                        slots=[x for x in reader.inventory() if x.get('item_id')==parameters['item_id']]
                        return {'count':sum(x['count'] for x in slots),'slots':slots}
                    finally: reader.close()
                fingerprint=json.loads((self.root/'build.json').read_text(encoding='utf8'))['metadata_sha256']
                self.register_verified_handler('items.add',add,readback,fingerprint)
            from live_core import SUPPORTED,execute_core,CoreSession
            fingerprint=json.loads((self.root/'build.json').read_text(encoding='utf8'))['metadata_sha256']
            for feature_id in SUPPORTED:
                if self.features[feature_id]['verification'] not in EXECUTION_STATES:continue
                def core(parameters,feature=feature_id):
                    result=execute_core(pid,feature,parameters)
                    if not result.get('verified'):raise RuntimeError('Core modification did not match readback; do not retry automatically')
                    return result
                def core_readback(parameters,feature=feature_id):
                    session=CoreSession(pid)
                    try:return {'value':session.read(feature,parameters)}
                    finally:session.close()
                self.register_verified_handler(feature_id,core,core_readback,fingerprint)
    def register_verified_handler(self,feature_id,handler,readback,version_fingerprint):
        feature=self.features[feature_id]
        if feature['verification'] not in EXECUTION_STATES: raise FeatureUnavailable('Feature is not implemented')
        current=json.loads((self.root/'build.json').read_text(encoding='utf8'))['metadata_sha256']
        if current!=version_fingerprint: raise FeatureUnavailable('Build fingerprint mismatch')
        self._handlers[feature_id]=handler; self._readbacks[feature_id]=readback
    def prepare(self,feature_id,parameters):
        if feature_id not in self.features: raise ValueError('Unknown feature')
        feature=self.features[feature_id]; schema=feature['parameters']
        if set(parameters)!=set(schema): raise ValueError('Parameters must match command schema')
        for name,spec in schema.items():
            value=parameters[name]; kind=spec['type']
            if kind=='bool': valid=isinstance(value,bool)
            elif kind=='int': valid=isinstance(value,int) and not isinstance(value,bool)
            elif kind=='number': valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
            elif kind=='string': valid=isinstance(value,str) and bool(value)
            else: raise ValueError('Unknown parameter type')
            if not valid: raise ValueError('Invalid parameter '+name)
            if 'choices' in spec and value not in spec['choices']:raise ValueError('Invalid choice for '+name)
            if 'min' in spec and value<spec['min']: raise ValueError('Parameter below minimum: '+name)
            if 'max' in spec and value>spec['max']: raise ValueError('Parameter exceeds maximum: '+name)
        details=None
        if feature_id=='items.add': details=self.catalog.validate_add(parameters['item_id'],parameters['count'])
        if feature_id=='character.reputation':
            from live_reputation import validate
            details=validate(parameters)
        if feature_id in ('character.attribute','npc.attribute','artifact.attribute'):
            if parameters['attribute_id'] not in {x['id'] for x in self.catalog.table('tbattribute')}: raise ValueError('Unknown attribute ID')
        if feature_id.startswith('npc.'):
            if str(uuid.UUID(parameters['npc_eid']))!=parameters['npc_eid']:raise ValueError('NPC must use a canonical live entity ID')
        return {'command_id':str(uuid.uuid4()),'feature':feature_id,'parameters':parameters,'details':details,
                'executable':feature_id in self._handlers,'status':feature['verification'],
                'blockers':(['Game is not connected'] if feature['verification'] in EXECUTION_STATES and feature_id not in self._handlers else feature['blockers']),
                'persistent':feature['persistent']}
    def execute(self,command):
        # Revalidate to reject forged/stale prepared commands.
        prepared=self.prepare(command['feature'],command['parameters'])
        if not prepared['executable']: raise FeatureUnavailable('; '.join(prepared['blockers']))
        handler=self._handlers[prepared['feature']]
        result=handler(prepared['parameters'])
        readback=self._readbacks[prepared['feature']](prepared['parameters'])
        return {'result':result,'readback':readback}
