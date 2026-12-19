"""Read a public PoE2 Helper share from stdin. No player identifiers, raw replies or cache on disk."""
import argparse
import http.client
import json
import re
import sys
import time
from pathlib import Path

HOST = "www.wegame.com.cn"
ORIGIN = "https://" + HOST
LIMIT = 4 * 1024 * 1024


def post(method, params):
    for attempt in range(3):
        conn = http.client.HTTPSConnection(HOST, timeout=12)
        try:
            conn.request("POST", "/api/v1/wegame.pallas.poe2.Profile/Get" + method,
                         json.dumps(params).encode(), {"Content-Type": "application/json",
                         "Origin": ORIGIN, "Referer": ORIGIN + "/helper/poe2/"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError
            data = json.loads(raw)
        finally:
            conn.close()
        code = str(data["result"]["error_code"])
        if code == "0":
            return data
        if code != "8000014" or attempt == 2:
            raise ValueError
        time.sleep(attempt + 0.5)


def read_share(url):
    match = re.fullmatch(r"https://www\.wegame\.com\.cn/helper/poe2/#/share/([\w-]{16,256}={0,2})",
                         url.strip(), re.ASCII)
    if not match:
        raise ValueError
    args = {"share_code": match[1], "area": 0, "from_src": "poe2_helper"}
    role = post("RoleInfo", args)["role"]
    if not role["role_id"]:
        raise ValueError
    args["role_id"] = role["role_id"]
    equipment = post("Equipments", args)["equipments"]
    skills = post("Skills", args)["skills"]
    tree = post("TalentTree", args)["talent_tree"]
    jewels = post("Jewels", args)["jewel_data"]
    if isinstance(jewels, str):
        jewels = json.loads(jewels)
    return inspect(role, equipment, skills, tree, jewels)


def clean(line):
    if isinstance(line, dict):
        line = line["description"]
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]+)\]", r"\1", line)


def properties(item):
    return [[clean(p["name"]), *[clean(v[0]) for v in p["values"]]]
            for p in item.get("properties", []) if p.get("values")]


def gem(g):
    stats = [clean(s) for tab in g.get("gemTabs", []) for page in tab.get("pages", [])
             for s in page.get("stats", [])]
    return {"gem": g["baseType"], "properties": properties(g), "stats": stats}


def inspect(role, equipment, skills, tree, jewels):
    if not all(isinstance(x, list) for x in (equipment, skills, jewels)) or not equipment or not skills:
        raise ValueError
    graph = json.loads(Path(__file__).with_name("skilltree_1_0_0.json").read_text(encoding="utf-8"))
    nodes = graph["nodes"]
    groups = {"common": tree["hashes"], **tree.get("specialisations", {})}
    if set(groups) - {"common", "set1", "set2"} or not groups["common"]:
        raise ValueError
    passives = {}
    for group, ids in groups.items():
        if not isinstance(ids, list) or not all(type(i) is int for i in ids):
            raise ValueError
        passives[group] = [[i, nodes[str(i)][-1] if str(i) in nodes else None] for i in ids]
    items = []
    for item in equipment:
        mods = [clean(m) for k, lines in item.items() if k.endswith("Mods") for m in lines]
        items.append({"slot": item["inventoryId"], "base": item["baseType"],
                      "unique": item.get("name") if item.get("rarity") == "Unique" else None,
                      "properties": properties(item), "mods": mods,
                      "grants": [gem(g) for g in item.get("socketedItems", []) if g.get("gemTabs")]})
    links = [dict(gem(s), supports=[gem(g) for g in s.get("socketedItems", [])]) for s in skills]
    reservations = []
    for link in links:
        costs = []
        for g in [link] + link["supports"]:
            for name, *values in g["properties"]:
                if name in ("保留", "额外保留") and values and re.fullmatch(r"[0-9]+ *精魂", values[0]):
                    costs.append([g["gem"], int(values[0].replace("精魂", ""))])
        if costs:
            reservations.append({"skill": link["gem"], "costs": costs, "listed_sum": sum(n for _, n in costs)})
    checks = ["切换武器后分别核对生命、护甲、抗性上限、精魂和实际启用的增益。"]
    if reservations:
        checks.append("精魂为每组技能和辅助所列保留的简单合计。启用状态、减免和切换武器后的余量需看面板。")
    if any("盛怒" == g["gem"] for g in links):
        checks.append("若盛怒生效，比较满怒停手时的失血和常驻回复。关闭时也要扣除它所带辅助的收益。")
    if any("偷取" in m for x in items for m in x["mods"]):
        checks.append("分开测试能命中时和无目标时的回复。偷取和击杀回复不能当作常驻秒回。")
    if any(name in ("Sturdy Metal", "Relentless", "Urgent Call") for k, ns in passives.items() if k != "common" for _, name in ns):
        checks.append("武器专精含防御或回复节点。对照两组分配，确认受击时哪一组生效。")
    return {"source": "WeGame", "class": role["class_name"], "level": int(role["level"]),
            "limits": "只读分享快照。未验证技能启用、有效属性和节点连通性。没有计算 PoB、最大受击或死因。",
            "checks": checks, "listed_spirit": reservations, "items": items, "skills": links, "graph": graph["tag"], "passives": passives,
            "quest_mods": [clean(m) for v in tree.get("skill_overrides", {}).values()
                           if v.get("isFree") for m in v.get("stats", [])],
            "jewels": [[clean(s) for m in j["jewel"]["mod_descriptions"] for s in m["values"]] for j in jewels]}


def brief(result, focus=None):
    out = {k: result[k] for k in ("source", "class", "level", "limits", "checks")}
    if focus:
        def walk(obj, path):
            if isinstance(obj, (dict, list)):
                for key, value in (obj.items() if isinstance(obj, dict) else enumerate(obj)):
                    yield from walk(value, f"{path}.{key}")
            elif isinstance(obj, str) and focus.casefold() in obj.casefold():
                yield [path, obj[:180]]
        fields = ("items", "skills", "passives", "quest_mods", "jewels", "listed_spirit")
        matches = [hit for field in fields for hit in walk(result[field], field)]
        out.update(matches=len(matches), hits=matches[:5])
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--brief", action="store_true")
    parser.add_argument("--focus", help="只列出前五个含该词的字段")
    args = parser.parse_args()
    try:
        result = read_share(sys.stdin.readline(512))
    except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        sys.exit("无法读取 WeGame 公开分享。请检查链接或稍后重试，也可以改用面板截图和 PoB 导出。")
    if args.brief or args.focus:
        print(json.dumps(brief(result, args.focus), ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
