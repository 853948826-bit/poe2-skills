#!/usr/bin/env python3
"""poe2kb: local memory + retrieval layer shared by the poe2 skills (stdlib only).

Saves agent tokens three ways:
  1. result cache   - the same build + the same options returns the stored report instantly
  2. player memory  - profile facts (main skill, content, things to keep, budget) and decisions persist
  3. retrieval      - keyword search (works for Chinese and English) over results, profiles, decisions, insights

CLI:
  poe2kb.py search "<query>" [--build ID] [--kind result|profile|decision|insight] [--k 5]
  poe2kb.py add --kind profile|decision|insight --build ID --title "<short>" "<text>"
  poe2kb.py profile --build ID          # everything remembered about one build
  poe2kb.py get ID [--full]             # one entry (with --full: stored JSON data)
  poe2kb.py stats
Store: $POE2_KB_PATH, else ~/.poe2-skills/kb.sqlite, else ./.poe2-kb/kb.sqlite (sandboxed agents).
"""
import argparse, hashlib, json, os, re, sqlite3, sys, time
from pathlib import Path

KINDS = ("result", "profile", "decision", "insight")


def _writable_dir(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".probe"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


NO_STORE = "poe2kb: no writable location; set POE2_KB_PATH or run from a writable folder"


def db_path(required=True):
    if os.environ.get("POE2_KB_PATH"):
        return Path(os.environ["POE2_KB_PATH"]).expanduser()
    for d in (Path.home() / ".poe2-skills", Path.cwd() / ".poe2-kb"):
        if _writable_dir(d):
            return d / "kb.sqlite"
    if required:
        raise SystemExit(NO_STORE)
    return None


def connect(path=None) -> sqlite3.Connection:
    c = sqlite3.connect(path or db_path())
    c.execute("""create table if not exists entries(
        id integer primary key, kind text not null, build text, key text unique,
        title text, body text, data text, created real)""")
    c.execute("create index if not exists entries_build on entries(build)")
    return c


def _pob_commit():
    pob = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser()
    try:
        head = (pob / ".git/HEAD").read_text().strip()
        if head.startswith("ref: "):
            ref = head[5:]
            f = pob / ".git" / ref
            if f.is_file():
                return f.read_text().strip()
            packed = (pob / ".git/packed-refs").read_text()
            return next((l.split()[0] for l in packed.splitlines() if l.endswith(" " + ref)), ref)
        return head
    except OSError:
        d = pob / "src/Data"
        return str(int(d.stat().st_mtime)) if d.exists() else "no-pob"


def data_stamp():
    """Changes when anything behind a cached result can change: the Path of Building checkout (game data, tree) and the
    calling skill's own scripts and data files. Part of every result-cache key, so an update never serves an old result."""
    here = Path(sys.argv[0]).resolve().parent
    files = [f for d in (here, here.parent / "data") if d.is_dir() for f in sorted(d.iterdir()) if f.suffix in (".py", ".json", ".lua")]
    bridge = sys.modules.get("pob_mcp.bridge")
    mcp = Path(bridge.__file__).resolve().parents[2] if bridge else Path(os.environ.get("POB_MCP_DIR", "~/dev/pob-mcp")).expanduser()
    files += [mcp / "lua/pob_bridge.lua", mcp / "src/pob_mcp/importers.py"]
    h = hashlib.sha256(_pob_commit().encode())
    for f in files:
        if f.is_file():
            h.update(f.name.encode())
            h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def _ckey(key):
    return f"{key}@{data_stamp()}" if key else key


def add(kind, build, title, body, data=None, key=None):
    assert kind in KINDS, kind
    if kind == "result" and not key:
        return None
    path = db_path(required=kind != "result")  # a result is only a cache: skip it rather than fail
    if kind == "result":
        key = _ckey(key)
    if path is None:
        print(NO_STORE + " (result not cached)", file=sys.stderr)
        return None
    with connect(path) as c:
        if key:
            c.execute("delete from entries where key = ?", (key,))
        cur = c.execute("insert into entries(kind, build, key, title, body, data, created) values (?,?,?,?,?,?,?)",
                        (kind, build, key, title, body, json.dumps(data, ensure_ascii=False) if data is not None else None, time.time()))
        return cur.lastrowid


def cache_get(key):
    if not key:
        return None
    key = _ckey(key)
    path = db_path(required=False)
    if path is None:
        return None
    with connect(path) as c:
        row = c.execute("select data from entries where key = ? and kind = 'result'", (key,)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def _terms(q):
    """Whitespace words, plus CJK bigrams so Chinese matches without a segmenter."""
    out = []
    for w in re.findall(r"[\w\-+%.]+", q.lower()):
        cjk = re.findall(r"[一-鿿]+", w)
        if cjk:
            for run in cjk:
                out += [run] if len(run) <= 2 else [run[i:i + 2] for i in range(len(run) - 1)]
            w = re.sub(r"[一-鿿]+", " ", w).strip()
        out += [x for x in w.split() if len(x) > 1]
    return list(dict.fromkeys(out))


def search(query, build=None, kind=None, k=5):
    terms = _terms(query)
    sql, args = "select id, kind, build, title, body, created from entries where 1=1", []
    if build:
        sql += " and build = ?"; args.append(build)
    if kind:
        sql += " and kind = ?"; args.append(kind)
    with connect() as c:
        rows = c.execute(sql, args).fetchall()
    scored = []
    for r in rows:
        text = f"{r[3] or ''} {r[4] or ''}".lower()
        s = sum(text.count(t) for t in terms) if terms else 1
        if s:
            scored.append((s, r[5], r))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [r for _, _, r in scored[:k]]


def _fmt(r, width=320):
    body = re.sub(r"\s+", " ", r[4] or "")
    when = time.strftime("%Y-%m-%d", time.localtime(r[5]))
    return f"#{r[0]} [{r[1]}] build={r[2] or '-'} {when} | {r[3] or ''}\n    {body[:width]}{'…' if len(body) > width else ''}"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--build"); s.add_argument("--kind", choices=KINDS); s.add_argument("--k", type=int, default=5)
    a = sub.add_parser("add"); a.add_argument("--kind", required=True, choices=KINDS[1:]); a.add_argument("--build"); a.add_argument("--title", default=""); a.add_argument("text")
    pr = sub.add_parser("profile"); pr.add_argument("--build", required=True)
    g = sub.add_parser("get"); g.add_argument("id", type=int); g.add_argument("--full", action="store_true")
    sub.add_parser("stats")
    clear = sub.add_parser("clear-cache")
    clear.add_argument("--build")
    clear.add_argument("--yes", action="store_true")
    export = sub.add_parser("export")
    export.add_argument("--build", required=True)
    export.add_argument("--out", required=True)
    forget = sub.add_parser("forget")
    forget.add_argument("--build", required=True)
    forget.add_argument("--yes", action="store_true")
    a_ = p.parse_args(argv)
    if a_.cmd == "search":
        rows = search(a_.query, a_.build, a_.kind, a_.k)
        print("\n".join(_fmt(r) for r in rows) if rows else "no matches")
    elif a_.cmd == "add":
        print(f"saved #{add(a_.kind, a_.build, a_.title, a_.text)}")
    elif a_.cmd == "profile":
        with connect() as c:
            rows = c.execute("select id, kind, build, title, body, created from entries where build = ? and kind != 'result' "
                             "order by created", (a_.build,)).fetchall()
            last = c.execute("select id, kind, build, title, body, created from entries where build = ? and kind = 'result' "
                             "order by created desc limit 3", (a_.build,)).fetchall()
        print("\n".join(_fmt(r) for r in rows + last) if rows or last else "nothing remembered for this build")
    elif a_.cmd == "get":
        with connect() as c:
            r = c.execute("select id, kind, build, title, body, created, data from entries where id = ?", (a_.id,)).fetchone()
        if not r:
            sys.exit("no such entry")
        print(r[6] if a_.full and r[6] else _fmt(r[:6], width=10000))
    elif a_.cmd in ("clear-cache", "forget", "export"):
        if a_.build is not None and not a_.build.strip():
            sys.exit("empty build ID")
        where = "kind = 'result'" if a_.cmd == "clear-cache" else "1=1"
        args = []
        if a_.build:
            where += " and build = ?"
            args.append(a_.build)
        with connect() as c:
            c.row_factory = sqlite3.Row
            if a_.cmd == "export":
                rows = [dict(r) for r in c.execute("select * from entries where " + where, args)]
                with open(a_.out, "x", encoding="utf-8") as out:
                    json.dump(rows, out, ensure_ascii=False, indent=2)
            elif a_.yes:
                print("deleted", c.execute("delete from entries where " + where, args).rowcount)
            else:
                print("preview only, matching entries:", c.execute("select count(*) from entries where " + where, args).fetchone()[0])
    elif a_.cmd == "stats":
        with connect() as c:
            n = dict(c.execute("select kind, count(*) from entries group by kind").fetchall())
        print(json.dumps({"path": str(db_path()), **n}, ensure_ascii=False))


if __name__ == "__main__":
    main()
