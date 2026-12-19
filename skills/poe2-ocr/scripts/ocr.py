"""Retrieve small, cited evidence from one PoE2 screenshot or an opt-in snapshot."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import unicodedata

TERMS = {
    "fire": r"火(?:焰)?抗|fire res(?:ist(?:ance)?)?",
    "cold": r"冰(?:霜|冷)?抗|cold res(?:ist(?:ance)?)?",
    "lightning": r"(?:闪)?电抗|雷抗|lightning res(?:ist(?:ance)?)?",
    "chaos": r"混(?:沌)?抗|chaos res(?:ist(?:ance)?)?",
    "res": r"抗性|res(?:ist(?:ances?)?)?",
    "regen": r"秒回|再生|每秒(?:回复|恢复|再生)|regen(?:eration)?|regenerate",
    "recovery": r"回[复復]|恢复|recovery|regeneration|再生",
    "rate": r"(?:回[复復]|恢复)速[度率]|recovery rate",
    "maximum": r"最大|上限|max(?:imum)?",
    "block": r"格挡|block",
    "speed": r"移动速度|movement speed",
    "leech": r"偷取|吸血|leech",
    "life": r"生命|血量|life|hp",
    "es": r"能量[护護]盾|护盾|es|energy shield",
    "armour": r"护甲|護甲|armou?r",
    "evasion": r"闪避|evasion",
    "rage": r"盛怒|怒气|rage|berserk",
    "spirit": r"精魂|spirit",
    "mana": r"魔力|法力|mana",
    "damage": r"伤害|damage|dps",
}
PRIVATE = re.compile(r"@|://|www\.|[\\/]{2}|#\d+|[A-Za-z0-9_-]{24}|\d{9}|账号|帳號|聊天|[：:]\s*https|password|token|account|cookie", re.I)
MAP = Path(__file__).resolve().parents[2] / "poe2-map-mods/data/waystone_mods.json"


def tags(s):
    return {k for k, pattern in TERMS.items()
            if re.search(r"(?<![a-z])(?:" + pattern + r")(?![a-z])", s, re.I)}


def waystone(line):
    # Only match a complete, single rolled range. Never substitute a reference roll.
    if not MAP.is_file() or len(re.findall(r"\d+", line)) != 1:
        return
    data = json.loads(MAP.read_text(encoding="utf-8"))
    compact = lambda x: re.sub(r"\s+", "", x).casefold()
    for i, (en, zh) in enumerate(zip(data["mods"], data["mods_zh"])):
        for template in (en[1][0], zh[0]):
            span = re.search(r"\((\d+)[—–-](\d+)\)", template)
            if span and int(span[1]) <= int(re.search(r"\d+", line)[0]) <= int(span[2]):
                if compact(template[:span.start()] + "#" + template[span.end():]) == compact(re.sub(r"\d+", "#", line)):
                    return {"index": i, "template": template, "version": data["game_version"].split()[0]}


def tsv_lines(tsv):
    lines = {}
    for row in tsv.splitlines():
        fields = row.split("\t", 11)
        if len(fields) == 12 and fields[0] == "5" and fields[11].strip():
            lines.setdefault(tuple(fields[1:5]), []).append((fields[11], float(fields[10]) / 100))
    return [(" ".join(w for w, _ in words), min(c for _, c in words)) for words in lines.values()]


def recognize(data):
    def run(cmd):
        return subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=45, check=True).stdout.decode("utf-8")
    if sys.platform == "darwin" and shutil.which("swift"):
        try:
            result = run(["swift", str(Path(__file__).with_name("vision.swift"))])
            rows = sorted(map(json.loads, result.splitlines()), key=lambda b: b["y"])
            if rows:
                return "vision", [(b["text"], b["score"]) for b in rows]
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    if sys.platform == "win32" and Path(sys.prefix).parent.name == "bridge":
        reader = Path(sys.prefix).parents[1] / "ocr/read.cjs"
        node = os.environ.get("POE2_NODE") or shutil.which("node.exe")
        if not reader.is_file() or not node:
            sys.exit("请运行 npx poe2-skills 修复 Windows OCR。")
        return "tesseract-wasm/chi_sim+eng", tsv_lines(run([node, str(reader)]))
    if shutil.which("tesseract"):
        langs = run(["tesseract", "--list-langs"]).splitlines()
        lang = "+".join(k for k in ("chi_sim", "chi_tra", "eng") if k in langs)
        if lang:
            return "tesseract/" + lang, tsv_lines(run(["tesseract", "stdin", "stdout", "-l", lang, "--psm", "6", "tsv"]))
    sys.exit("未读到文字。请用多模态助手查看局部截图，或复制属性行使用 --stdin。")


def snapshot(a, rows, source):
    path = Path(os.getenv("POE2_OCR_DB", Path.home() / ".poe2-skills/ocr.sqlite"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = (a.save or a.recall or a.forget, a.set)
    if os.name == "posix" and not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS shots(alias TEXT, weapon TEXT, payload TEXT, PRIMARY KEY(alias,weapon))")
        if a.forget:
            count = db.execute("DELETE FROM shots WHERE alias=? AND weapon=?", key).rowcount
            print(json.dumps({"deleted": count}))
            return
        if a.save:
            rows = [r for r in rows if tags(r["text"]) and re.search(r"\d", r["text"])]
            if not rows:
                sys.exit("没有可保存的带数值属性行，原快照未变。")
            shot = dict(source, saved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), rows=rows)
            db.execute("INSERT OR REPLACE INTO shots VALUES(?,?,?)", (*key, json.dumps(shot)))
            return shot
        found = db.execute("SELECT payload FROM shots WHERE alias=? AND weapon=?", key).fetchone()
        if not found:
            sys.exit("未找到该代号和武器组的快照。")
        return json.loads(found[0])


def normalize(s):
    s = unicodedata.normalize("NFKC", s).replace("−", "-").strip()
    return re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", s)


def retrieve(shot, query, limit, budget):
    rows = shot.pop("rows")
    ranked = []
    wanted = tags(query)
    if wanted & {"fire", "cold", "lightning", "chaos"}:
        wanted.discard("res")
    if "regen" in wanted or "rate" in wanted:
        wanted.discard("recovery")
    for r in rows:
        line = r["text"].casefold()
        exact = query in line
        if exact or (wanted and wanted <= tags(line)):
            ranked.append((int(exact), r))
    ranked.sort(key=lambda pair: -pair[0])
    out = dict(shot, matches=len(ranked), hits=[])
    encode = lambda: json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    for _, row in ranked[:limit]:
        ref = waystone(row["text"])
        if ref:
            row["waystone"] = ref
        out["hits"].append(row)
        if len(encode()) > budget:
            row.pop("waystone", None)
            if len(encode()) > budget:
                out["hits"].pop()
    sys.stdout.buffer.write(encode())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--image", type=Path)
    g.add_argument("--stdin", action="store_true")
    g.add_argument("--recall")
    g.add_argument("--forget")
    p.add_argument("--save")
    p.add_argument("--set", choices=["1", "2", "common"])
    p.add_argument("--query", "-q", default="")
    p.add_argument("--limit", type=int, default=3)
    p.add_argument("--budget", type=int, default=1200, help="UTF-8 bytes (400..4096)")
    a = p.parse_args()
    query = normalize(a.query).casefold()
    if (not a.forget and not 1 <= len(query) <= 80) or not 1 <= a.limit <= 8 or not 400 <= a.budget <= 4096:
        p.error("需要 --query (1..80 字符)，--limit 1..8，--budget 400..4096")
    if a.save is not None and not (a.image or a.stdin):
        p.error("--save 只用于新输入")
    for key in (a.save, a.recall, a.forget):
        if key is not None and (not a.set or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", key)):
            p.error("保存、读取和删除需要短代号和 --set 1/2/common")
    if a.recall or a.forget:
        shot = snapshot(a, [], {})
        if a.forget:
            return
    else:
        if a.image:
            if not a.image.is_file() or a.image.stat().st_size > 16 * 1024**2:
                sys.exit("请提供 16 MiB 以内的本地截图。")
            engine, pairs = recognize(a.image.read_bytes())
        else:
            data = sys.stdin.buffer.read(65537)
            if len(data) > 65536:
                sys.exit("请缩小到 64 KiB 以内。")
            engine, pairs = "text", [(s, None) for s in data.decode("utf-8-sig").splitlines()]
        rows = []
        for n, (text, score) in enumerate(pairs, 1):
            text = normalize(text)
            if not text or len(text) > 240 or PRIVATE.search(text):
                continue
            row = dict(line=n, text=text)
            if (score is not None and score < .8) or "?" in text or not re.search(r"\d", text):
                row["review"] = True
            rows.append(row)
        source = dict(source=engine, set=a.set)
        shot = snapshot(a, rows, source) if a.save else dict(source, rows=rows)
    retrieve(shot, query, a.limit, a.budget)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        sys.exit("读取失败，请检查本地文件、文字编码、OCR 引擎或快照。可改用 --stdin。")
