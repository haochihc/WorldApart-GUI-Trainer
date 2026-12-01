import json, pathlib, math

def localize(value):
    return value.get('zh-Hans') or value.get('en-US') or '' if isinstance(value,dict) else str(value or '')

class Catalog:
    def __init__(self,root=None):
        self.root=pathlib.Path(root or pathlib.Path(__file__).parent/'data')
        self._cache={}
        self.items={x['id']:x for x in self.table('tbitem')}
        self.types={x['id']:x for x in self.table('tbitemtype')}
        self.bags={x['id']:x for x in self.table('tbbagtype')}
        proofpath=pathlib.Path(__file__).parent/'item_add_verification.json'
        self.addition_proofs={}
        if proofpath.exists() and self.root.resolve()==(pathlib.Path(__file__).parent/'data').resolve():
            proof=json.loads(proofpath.read_text(encoding='utf8'))
            build=json.loads((pathlib.Path(__file__).parent/'build.json').read_text(encoding='utf8'))
            if proof.get('metadata_sha256')==build['metadata_sha256']: self.addition_proofs=proof.get('items',{})
        for item in self.items.values():
            if item['itemType'] not in self.types: raise ValueError('Unknown item type')
        for typ in self.types.values():
            if typ['bagType'] not in self.bags: raise ValueError('Unknown bag category')
    def table(self,name):
        if name not in self._cache:
            if not name.replace('_','').isalnum(): raise ValueError('Invalid table name')
            self._cache[name]=json.loads((self.root/(name+'.json')).read_text(encoding='utf8'))
        return self._cache[name]
    def item(self,item_id):
        raw=self.items.get(item_id)
        if raw is None: raise ValueError('Item ID does not exist in this build')
        typ=self.types[raw['itemType']]; bag=self.bags[typ['bagType']]
        name=localize(raw['itemName']); description=localize(raw['itemDesc'])
        placeholder='开发组' in description and '正在' in description
        return {'id':item_id,'name':localize(raw['itemName']),'description':localize(raw['itemDesc']),
                'bag_id':bag['id'],'bag':localize(bag['typeName']),'type_id':typ['id'],'type':localize(typ['typeName']),
                'hidden':typ['hideInBag'],'auto_use':raw.get('autoUse'),'quality':raw['quality'],'realm':raw['cultivateRealm'],
                'stack_limit':raw['maxCntPerGrid'],'icon':raw['itemIcon'],'sort_id':raw['sortId'],
                'source_routes':raw['sourceRoutes'],'creation_strategy':'game_BagModel_AddItem_factory',
                'ea_placeholder':placeholder,'addition_verified':bool(self.addition_proofs.get(str(item_id),{}).get('verified')),
                'availability':'explicit_ea_placeholder' if placeholder else ('live_addition_verified' if self.addition_proofs.get(str(item_id),{}).get('verified') else 'configured_not_gameplay_verified')}
    def search(self,query='',bag_id=None,type_id=None,include_hidden=False):
        rows=[]; query=query.casefold()
        for item_id in self.items:
            item=self.item(item_id)
            if not include_hidden and item['hidden']: continue
            if bag_id is not None and item['bag_id']!=bag_id: continue
            if type_id is not None and item['type_id']!=type_id: continue
            if query and query not in (str(item_id)+' '+item['name']+' '+item['description']).casefold(): continue
            rows.append(item)
        return sorted(rows,key=lambda x:(x['bag_id'],x['sort_id'],x['id']))
    def validate_add(self,item_id,count):
        if isinstance(item_id,bool) or not isinstance(item_id,int): raise ValueError('Item ID must be an integer')
        if isinstance(count,bool) or not isinstance(count,int) or not 1<=count<=2147483647: raise ValueError('Count must be an integer between 1 and 2147483647')
        item=self.item(item_id)
        if item['ea_placeholder']: raise ValueError('Item description explicitly marks unfinished EA content')
        # maxCntPerGrid is a per-stack bound, not a total grant bound.
        item['requested_count']=count
        item['side_effects']='auto-use effect' if item['auto_use'] else ('inventory grant' if item['auto_use'] is False else 'runtime factory must determine auto-use behavior')
        return item
