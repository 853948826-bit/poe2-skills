"""Regenerate skills/poe2-loot-filter/scripts/poe2_filter_names.json from NeverSink's PoE2 filters + PoB item bases."""
import glob, json, os, re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
classes, ns_bases, pob_bases = set(), set(), set()
import argparse
ap = argparse.ArgumentParser(description="regenerate the loot filter name list")
ap.add_argument("--neversink-dir", default=str(ROOT / "tests/fixtures/neversink"))
ap.add_argument("--out", default=str(ROOT / "skills/poe2-loot-filter/scripts/poe2_filter_names.json"))
args = ap.parse_args()
for f in glob.glob(str(Path(args.neversink_dir) / "*.filter")):
    for line in open(f, encoding="utf-8-sig"):
        s = line.split("#", 1)[0].strip()
        if s.startswith("Class"):
            classes.update(re.findall(r'"([^"]+)"', s))
        elif s.startswith("BaseType"):
            ns_bases.update(re.findall(r'"([^"]+)"', s))
pob = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser() / "src/Data/Bases"
for f in pob.glob("*.lua"):
    for m in re.finditer(r'^itemBases\["([^"]+)"\] = \{(.*?)^\}', f.read_text(encoding="utf-8"), re.M | re.S):
        n = re.search(r'^\s*name = "([^"]+)"', m.group(2), re.M)  # PoB 1.0 keys by metadata path; the name is a field
        pob_bases.add(n.group(1) if n else m.group(1))
out = {"source": "NeverSink PoE2 filter (MIT) + PathOfBuilding-PoE2 Data/Bases", "classes": sorted(classes),
       "bases": sorted(ns_bases | pob_bases), "counts": {"classes": len(classes), "neversink_bases": len(ns_bases),
       "pob_bases": len(pob_bases), "both": len(ns_bases & pob_bases)}}
Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=0))
print(out["counts"])
