"""Read this build's header-wrapped UnityFS bundle without changing game files."""
import pathlib, struct, json, lzma

def lz4(data, expected):
    out=bytearray(); p=0
    def length(base):
        nonlocal p
        n=base
        if base==15:
            while True:
                x=data[p]; p+=1; n+=x
                if x!=255: break
        return n
    while p<len(data):
        token=data[p]; p+=1; n=length(token>>4)
        out.extend(data[p:p+n]); p+=n
        if p==len(data): break
        distance=int.from_bytes(data[p:p+2],'little'); p+=2
        if not distance or distance>len(out): raise ValueError('Invalid LZ4 distance')
        n=length(token&15)+4
        while n:
            take=min(n,distance); out.extend(out[-distance:][:take]); n-=take
    if len(out)!=expected: raise ValueError(f'LZ4 size {len(out)} != {expected}')
    return bytes(out)

def decompress(data, size, flags):
    mode=flags&63
    if mode==0:
        if len(data)!=size: raise ValueError('Raw block length mismatch')
        return data
    if mode in (2,3): return lz4(data,size)
    if mode==1: return lzma.decompress(data)
    raise ValueError(f'Unsupported compression {mode}')

def unpack_bundle(path):
    raw=path.read_bytes()
    if raw.startswith(b'A1BNDLHP'):
        version,offset=struct.unpack_from('<II',raw,8)
        if version!=2: raise ValueError('Unknown wrapper version')
        raw=raw[offset:]
    if not raw.startswith(b'UnityFS\0'): raise ValueError('Not UnityFS')
    p=8; version=struct.unpack_from('>I',raw,p)[0]; p+=4
    for _ in range(2): p=raw.index(b'\0',p)+1
    size,compressed,uncompressed,flags=struct.unpack_from('>QIII',raw,p); p+=20
    if size!=len(raw): raise ValueError('Bundle size mismatch')
    if version>=7: p=(p+15)&~15
    info_start=len(raw)-compressed if flags&128 else p
    info=decompress(raw[info_start:info_start+compressed],uncompressed,flags)
    if not flags&128: p+=compressed
    if flags&512: p=(p+15)&~15
    q=16; count=struct.unpack_from('>I',info,q)[0]; q+=4
    blocks=[]
    for _ in range(count):
        us,cs,bf=struct.unpack_from('>IIH',info,q); q+=10
        blocks.append(decompress(raw[p:p+cs],us,bf)); p+=cs
    stream=b''.join(blocks)
    nodes=struct.unpack_from('>I',info,q)[0]; q+=4; result={}
    for _ in range(nodes):
        offset,length,nodeflags=struct.unpack_from('>QQI',info,q); q+=20
        end=info.index(b'\0',q); name=info[q:end].decode('utf8'); q=end+1
        result[name]=stream[offset:offset+length]
    return result

def extract_json_textassets(data):
    # A TextAsset begins with an aligned name string followed by the script byte array.
    # Validate lengths, table names and the entire JSON document before accepting it.
    import re
    result={}
    for match in re.finditer(rb'tb[a-z0-9_]{2,100}',data):
        p=match.start(); n=match.end()-p
        if p<4 or struct.unpack_from('<I',data,p-4)[0]!=n: continue
        q=(p+n+3)&~3
        if q+4>len(data): continue
        size=struct.unpack_from('<I',data,q)[0]; q+=4
        if size>len(data)-q or not size: continue
        script=data[q:q+size]
        if script[:1] not in (b'[',b'{'): continue
        try: value=json.loads(script.decode('utf-8-sig'))
        except (ValueError,UnicodeError): continue
        name=match.group().decode()
        if name in result and result[name]!=value: raise ValueError('Conflicting table '+name)
        result[name]=value
    return result

if __name__=='__main__':
    package=pathlib.Path(r'B:\steam\steamapps\common\A1\WorldApart_Data\StreamingAssets\yoo\DefaultPackage')
    manifest=json.loads((package/'DefaultPackage_1.0.json').read_text(encoding='utf-8-sig'))
    bundle=next(b for b in manifest['BundleList'] if b['BundleName']=='defaultpackage_assets_luban_data.bundle')
    tables={}
    for name,data in unpack_bundle(package/(bundle['FileHash']+'.bundle')).items():
        print('node',name,len(data)); tables.update(extract_json_textassets(data))
    dest=pathlib.Path('outputs/backend/data'); dest.mkdir(parents=True,exist_ok=True)
    for name,value in tables.items():
        (dest/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    print('tables_extracted',len(tables))
    for name in ('tbitem','tbitemtype','tbbagtype','tbsceneharvest'):
        value=tables.get(name)
        print(name,'count',len(value) if value is not None else None,'sample',str(value[:2] if isinstance(value,list) else value)[:1600])

