"""Build shared/skilltree_<tag>.json, the compact passive-tree graph poe2planner.py checks links against.

Usage: python3 tools/gen_skilltree.py [--tag 1.0.0] [--data path/to/data.json]
Source: GGG's official export (github.com/grindinggear/poe2-skilltree-export, data.json at the tag), read in memory.
Keeps what the doryani planner keeps (its scripts/build-data.mjs): positioned nodes, named ascendancies only, no masteries,
no Blighted socket bank; edges from out/in within the main tree or within one ascendancy, without hidden connections.
"""
import argparse, datetime, json, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://raw.githubusercontent.com/grindinggear/poe2-skilltree-export/{}/data.json"


def kind(n):
    if n.get("classStartIndex") is not None:
        return "c"
    if n.get("isAscendancyStart"):
        return "a"
    if n.get("isKeystone"):
        return "k"
    if n.get("isJewelSocket"):
        return "j"
    if n.get("isNotable"):
        return "n"
    return "s"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", default="1.0.0")
    ap.add_argument("--data", help="a local data.json instead of downloading the tag")
    a = ap.parse_args()
    if a.data:
        d = json.loads(Path(a.data).read_text(encoding="utf-8"))
    else:
        with urllib.request.urlopen(URL.format(a.tag), timeout=120) as r:
            d = json.load(r)
    raw = d["nodes"]
    starts = {}
    asc_start = {}
    for k, n in raw.items():
        csi = n.get("classStartIndex")
        for i in (csi if isinstance(csi, list) else [csi] if csi is not None else []):
            starts[i] = k
        if n.get("isAscendancyStart") and n.get("ascendancyId"):
            asc_start[n["ascendancyId"]] = k

    classes, valid_asc = {}, set()
    for i, c in enumerate(d["classes"]):
        start = starts.get(i)
        nb = {str(x) for x in (raw.get(start, {}).get("out") or []) + (raw.get(start, {}).get("in") or [])} if start else set()
        entry = sorted(x for x in nb if x in raw and not raw[x].get("ascendancyId") and not raw[x].get("isMastery")
                       and isinstance(raw[x].get("x"), (int, float)))
        s, dx, it = c.get("base_str", 0), c.get("base_dex", 0), c.get("base_int", 0)
        attr = "dex" if dx >= s and dx >= it else "int" if it >= s and it >= dx else "str"
        ascs = {}
        for asc in c.get("ascendancies") or []:
            if not asc.get("name"):
                continue  # placeholder, not playable
            base = asc["id"] if asc["id"] in asc_start else re.sub(r"[a-z]$", "", asc["id"], flags=re.I)
            if base not in asc_start:
                continue
            ascs[asc["name"]] = {"id": asc["id"], "base": base, "start": asc_start[base]}
            valid_asc.add(base)
        classes[c["name"].lower()] = {"name": c["name"], "attr": attr, "start": start, "entry": entry, "asc": ascs}

    nodes, unsupported = {}, {}
    for k, n in raw.items():
        if not isinstance(n.get("x"), (int, float)) or n.get("isMastery"):
            continue
        if n.get("ascendancyId") and n["ascendancyId"] not in valid_asc:
            continue
        if n.get("isJewelSocket") and n.get("isBlighted"):
            unsupported[k] = re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", n.get("name") or "")  # Sinister sockets: the planner has none
            continue
        uc = (n.get("unlockConstraint") or {}).get("ascendancy", "") if isinstance(n.get("unlockConstraint"), dict) else ""
        nodes[k] = [kind(n), n.get("ascendancyId") or "", 1 if n.get("isGenericAttribute") else 0, uc, n.get("name") or ""]

    edges, seen = [], set()
    for k, n in raw.items():
        if k not in nodes:
            continue
        for t in {str(x) for x in (n.get("out") or []) + (n.get("in") or [])}:
            if t not in nodes or nodes[k][1] != nodes[t][1]:
                continue
            if n.get("hideConnection") or raw[t].get("hideConnection"):
                continue
            key = (min(int(k), int(t)), max(int(k), int(t)))
            if key not in seen:
                seen.add(key)
                edges.append(list(key))

    out = {"tag": a.tag, "source": "grindinggear/poe2-skilltree-export " + a.tag, "read": datetime.date.today().isoformat(),
           "fields": ["kind (s small, n notable, k keystone, j jewel socket, c class start, a ascendancy start)",
                      "ascendancy id or ''", "generic attribute node", "unlocked only by this ascendancy", "name"],
           "classes": classes, "nodes": nodes, "edges": sorted(edges), "unsupported": unsupported}
    dst = ROOT / "shared" / f"skilltree_{a.tag.replace('.', '_')}.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{dst.relative_to(ROOT)}: {len(nodes)} nodes, {len(edges)} edges, {len(classes)} classes, "
          f"{sum(len(c['asc']) for c in classes.values())} ascendancies, {dst.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
