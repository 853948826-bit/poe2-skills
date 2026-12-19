import ast, json, hashlib, shutil
from pathlib import Path
p=Path(__file__).resolve().parents[1]
pkg=json.loads((p/'package.json').read_text())
snippet='''import os as _os, sys as _sys
from pathlib import Path as _Path
_root = _Path.home() / ".poe2-skills" / "runtime" / "VERSION"
_bridge = _root / "bridge"
_venv = _bridge / ".venv"
_py = _venv / ("Scripts/python.exe" if _os.name == "nt" else "bin/python")
_os.environ.update(POB_MCP_SOURCE_DIR=str(_root / "engine"), POB_MCP_DIR=str(_bridge),
                   POB_MCP_LUAJIT=str(_root / "bin" / ("luajit.exe" if _os.name == "nt" else "luajit")),
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
if __name__ == "__main__" and _Path(_sys.prefix).resolve() != _venv.resolve():
    if not _py.is_file():
        raise SystemExit("请运行 npx poe2-skills 修复本地环境")
    _os.execve(str(_py), [str(_py), _os.path.abspath(__file__), *_sys.argv[1:]], dict(_os.environ))
'''.replace('VERSION',pkg['version'])
(p/'bridge/src/poe2env.py').write_bytes(snippet.split('if __name__')[0].encode())
original=p.parent
checks=json.loads((original/'skills.sha256.json').read_text())
for name,h in checks.items():
    if not name.startswith("skills/poe2-") or ".." in Path(name).parts:
        raise ValueError(name)
    f=original/name
    if hashlib.sha256(f.read_bytes()).hexdigest()!=h:
        raise ValueError(f"Lite manifest mismatch: {name}")
    (p/name).parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(f,p/name)
    if f.suffix=='.py':
        src=f.read_text(encoding="utf-8")
        lines=src.splitlines(True)
        pos=next(n.lineno-1 for n in ast.parse(src).body if not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) or isinstance(n,ast.ImportFrom) and n.module=='__future__'))
        lines.insert(pos,snippet+'\n')
        out=''.join(lines)
        ast.parse(out)
        (p/name).write_bytes(out.encode())
    if f.name=='SKILL.md':
        intro,body=f.read_text(encoding="utf-8").split('\n---\n',1)
        note=f'\nnpm 版统一用 `npx poe2-skills@{pkg["version"]} run {f.parent.name} <脚本.py> [原参数]`。故障用 `npx poe2-skills doctor`。勿上传角色资料。\n'
        (p/name).write_bytes((intro+'\n---\n'+note+body).encode())
assert set(checks)=={f.relative_to(p).as_posix() for f in (p/'skills').rglob('*') if f.is_file()}
files=[f for d in ['skills','bridge','native','ocr'] for f in (p/d).rglob('*') if f.is_file()]+[p/f for f in ['engine.zip','platforms.json','selftest.py']]
(p/'checks.json').write_bytes((json.dumps({f.relative_to(p).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(files,key=lambda item:item.as_posix())},indent=2)+'\n').encode())
