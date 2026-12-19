import os, hashlib, json, base64, zipfile, io, tarfile, ast
from pathlib import Path
root=Path(__file__).resolve().parents[1]
version=json.loads((root/'package.json').read_text())['version']
p=root/'dist'/('poe2-skills-'+version+'.tgz')
tar=tarfile.open(p)
assert all(m.isfile() and m.name.startswith('package/') and '..' not in m.name.split('/') for m in tar)
data={m.name[8:]:tar.extractfile(m).read() for m in tar}
expected=json.loads(data['checks.json'])
assert len(data)==len(tar.getmembers())
assert set(data)==set(expected)|set(['LICENSE','NOTICE.md','POB-LICENSE.md','README.md','VERSION','checks.json','cli.js','package.json'])
assert {name.split('/')[1] for name in expected if name.startswith('skills/')} == set('poe2-atlas-tree poe2-campaign poe2-coach poe2-ocr poe2-gear-system poe2-graphics poe2-item-check poe2-loot-filter poe2-map-mods poe2-meta-builds poe2-passive-optimize poe2-skill-gems'.split())
assert {name[4:] for name in expected if name.startswith("ocr/")} == {
 'read.cjs','check.png','engine.js','LICENSE','chi_sim.traineddata.gz','eng.traineddata.gz'}
for name,h in expected.items():
 assert hashlib.sha256(data[name]).hexdigest()==h,name
 if name.endswith('.py'): ast.parse(data[name])
arc=zipfile.ZipFile(io.BytesIO(data['engine.zip']))
assert all(x.endswith('.lua') and x.startswith(('src/','runtime/lua/')) and '..' not in x.split('/') for x in arc.namelist())
assert len(arc.namelist())==len(set(arc.namelist()))
for f in arc.namelist(): data[f]=arc.read(f)
for name,b in data.items():
 for forbidden in [str(Path.home()).encode(),b'.npmrc',b'_authToken',b'BEGIN PRIVATE KEY',b'synthetic-1.0.xml']:
  assert forbidden not in b, name
 assert not name.endswith(('.env','.xml','.log','.sqlite','.pyc','.pem','.tgz')),name
assert not json.loads(data['package.json']).get('scripts')
print(len(tar.getmembers()),'files,',len(arc.namelist()),'engine files, clean.','sha512-'+base64.b64encode(hashlib.sha512(p.read_bytes()).digest()).decode())
