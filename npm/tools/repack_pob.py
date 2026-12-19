from adapt import standard_lua
import sys, subprocess, tarfile, zipfile, io, hashlib, json, os
from pathlib import Path
p=Path(__file__).resolve().parents[1]
def save(d, name, data):
    d.mkdir(parents=True,exist_ok=True)
    (d/name).write_bytes(data)
for platform,info in json.loads((p/'platforms.json').read_text()).items():
    archive=Path(('mac' if platform=='darwin-arm64' else platform)+'.conda')
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==info['luaHash']
    dest=p/'native'/platform
    z=zipfile.ZipFile(archive)
    for n in z.namelist():
        if not n.endswith('.zst'):continue
        raw=subprocess.check_output(['node','-e','process.stdout.write(require("zlib").zstdDecompressSync(require("fs").readFileSync(0)))'],input=z.read(n))
        t=tarfile.open(fileobj=io.BytesIO(raw))
        for item in t:
            name=item.name
            if name=='info/licenses/COPYRIGHT':
                save(dest,'COPYRIGHT', t.extractfile(item).read())
            if name in ['Library/bin/luajit.exe','Library/bin/lua51.dll','bin/luajit-2.1.1744318430','lib/libluajit-5.1.so.2.1.1744318430']:
                save(dest,{'bin/luajit-2.1.1744318430':'luajit','lib/libluajit-5.1.so.2.1.1744318430':'libluajit-5.1.so.2'}.get(name,Path(name).name),t.extractfile(item).read())
assert (p/'native/win32-x64/zlib1.dll').is_file()
with zipfile.ZipFile(p/'engine.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
    for f in sorted(Path('test').rglob('*.lua')):
        if 'Export' not in f.parts:
            z.writestr(f.relative_to("test").as_posix(),standard_lua(f))
    z.write(p/'tools/lua-utf8.lua','runtime/lua/lua-utf8.lua')
