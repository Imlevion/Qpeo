import hashlib, json, zipfile, base64, pathlib, sys, zlib
from pathlib import Path
def digest(b): return hashlib.sha256(b).hexdigest()
def restore(name,prior,final):
    old=prior.read_bytes()
    before,after,plan=json.loads(zlib.decompress(Path(name+'.delta').read_bytes()))
    if digest(old)!=before:raise ValueError('Unsigned input hash mismatch')
    new=b''.join(base64.b64decode(v) if isinstance(v,str) else old[v[0]:v[0]+v[1]] for v in plan)
    if digest(new)!=after:raise ValueError('Signed output hash mismatch')
    final.write_bytes(new)
if __name__=='__main__':
    for name in ('Qpeo','Qpeo-Runtime'):
        restore(name,Path('build',name+'-candidate-unsigned.apk'),Path(name+'-0.29.0-rc12-release.apk'))
