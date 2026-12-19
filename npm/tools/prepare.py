"""Restore versioned runtime files only. Rebuild all skills from the public checkout."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from urllib.request import urlopen

root = Path(__file__).resolve().parents[1]
url = "https://registry.npmjs.org/poe2-skills/-/poe2-skills-2026.12.18.tgz"
integrity = "IdHN0QGzdX2U7O528k4OQn9I61TJutGbpLChYgV6c5dIwAGsNaw1CG3W6gJ2C3DusHXlFA06NxvBEjY1GfZDkw=="
if len(sys.argv) == 2:
    data = Path(sys.argv[1]).read_bytes()
elif len(sys.argv) == 1:
    with urlopen(url, timeout=120) as response:
        data = response.read()
else:
    sys.exit("usage: python3 tools/prepare.py [original.tgz]")
if hashlib.sha512(data).digest() != base64.b64decode(integrity):
    sys.exit("Unexpected runtime archive. Check the pinned release.")
checks = json.loads((root / "checks.json").read_text())
with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tgz:
    for name, expected in checks.items():
        if not (name == "engine.zip" or name.startswith(("native/", "bridge/"))):
            continue
        target = root / name
        if not target.resolve().is_relative_to(root) or target.is_symlink():
            sys.exit(f"Unsafe output path: {name}")
        member = tgz.getmember("package/" + name)
        if not member.isfile():
            sys.exit(f"Not a file: {name}")
        content = tgz.extractfile(member).read()
        if hashlib.sha256(content).hexdigest() != expected:
            sys.exit(f"Unexpected runtime file: {name}")
        if target.exists() and target.read_bytes() != content:
            sys.exit(f"Local edit protected: {name}")
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(content)
subprocess.run([sys.executable, str(root / "tools/sync_lite.py")], check=True)
