import re
def standard_lua(f):
    data=f.read_bytes()
    if f.parent.name not in ('Modules','Classes'): return data
    text=data.decode()
    def expand(m):
        v,op,expr=m.groups()
        return f"{v} = {v} {op} ({expr})"
    text=re.sub(r'([\w.\[\]]+) ([-+]|\.\.)= (.+?)(?= elseif | end$|$)',expand,text,flags=re.M)
    text=text.replace('|_, key| -> skillCfg.skillCond[key] or cfg.skillCond[key]', 'function(_,key) return skillCfg.skillCond[key] or cfg.skillCond[key] end')
    text=re.sub(r'([\w.]+(?:\[\w+\])?)\?\.(\[?)',lambda m:'('+m[1]+' or {})'+(m[2] or '.'),text)
    lines=text.splitlines(True)
    cases={'Item.lua':[(770,788),(1724,1788),(1736,1786)],'BuildExportPoE2.lua':[(147,176)]}
    for a,b in cases.get(f.name,[]):
        assert 'continue' in lines[a-1] and lines[b-1].strip()=='end'
        lines[a-1]=lines[a-1].replace('continue','goto next'+str(a))
        lines[b-1]='::next'+str(a)+':: '+lines[b-1]
    return ''.join(lines).encode()
