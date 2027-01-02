import hashlib, json, zipfile, base64, pathlib, sys, zlib
from pathlib import Path
def digest(b): return hashlib.sha256(b).hexdigest()
def pack(name,prior,final):
    old=prior.read_bytes()
    new=final.read_bytes()
    plan=[]
    cursor=0
    def literal(buf):
        if buf:plan.append(base64.b64encode(buf).decode())
    with zipfile.ZipFile(prior) as src,zipfile.ZipFile(final) as dst:
        for info in dst.infolist():
            if info.filename not in src.NameToInfo:continue
            source=src.getinfo(info.filename)
            def offset(raw,entry):
                n=entry.header_offset
                return n+30+int.from_bytes(raw[n+26:n+28],'little')+int.from_bytes(raw[n+28:n+30],'little')
            start=offset(new,info)
            origin=offset(old,source)
            size=info.compress_size
            if size<64 or old[origin:origin+size]!=new[start:start+size]:continue
            literal(new[cursor:start])
            plan.append([origin,size])
            cursor=start+size
        literal(new[cursor:])
    data=zlib.compress(json.dumps([digest(old),digest(new),plan]).encode(),9)
    print(name,len(data),digest(new))
    Path(name+'.delta').write_bytes(data)
def restore(name,prior,final):
    old=prior.read_bytes()
    before,after,plan=json.loads(zlib.decompress(Path(name+'.delta').read_bytes()))
    if digest(old)!=before:raise ValueError('Unsigned input hash mismatch')
    new=b''.join(base64.b64decode(v) if isinstance(v,str) else old[v[0]:v[0]+v[1]] for v in plan)
    if digest(new)!=after:raise ValueError('Signed output hash mismatch')
    final.write_bytes(new)
if __name__=='__main__':
    for name in ('Qpeo','Qpeo-Runtime'):
        restore(name,Path('build',name+'-candidate-unsigned.apk'),Path(name+'-0.29.0-rc18-release.apk'))

