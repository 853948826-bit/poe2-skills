#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
version="$(node -p "require(process.argv[1]).version" "$root/package.json")"
pack="$root/dist/poe2-skills-$version.tgz"
test -s "$pack"
export HOME="$(mktemp -d)/Test 玩家"
mkdir -p "$HOME/.claude" "$HOME/.codex" "$HOME/.workbuddy"
cd "$HOME"
run_package() { npx --yes --package="$pack" poe2-skills "$@"; }
run_package --dry-run --json
test ! -d "$HOME/.poe2-skills"
run_package --json
run_package --json |tee repeat.json
grep -q '"changes":0' repeat.json
run_package doctor --json
printf '%s\n' 'Fire Resistance +73%' 'Cold Resistance -12%' | run_package ocr --stdin --query 火抗 --save panel --set 1 > fire.json
run_package ocr --recall panel --set 1 -q 冰抗 > cold.json
node -e "for(const [k,t] of [['fire','Fire Resistance +73%'],['cold','Cold Resistance -12%']]){const r=require('./'+k+'.json');if(r.matches!==1||r.hits[0].text!==t) throw Error('OCR '+k)}"
run_package ocr --forget panel --set 1 | grep -q '"deleted": 1'
run_package run poe2-map-mods map_mods.py sustain --rage 30 --loss-per-rage 0.1 --regen-pct 4 --less-recovery 40 --map-effect 50 > sustain.json
node -e "if(require('./sustain.json').net!==-1.4)throw Error('sustain failed')"
mkdir "$HOME/.agents/skills/poe2-budget-upgrade"
if run_package --agent codex --json; then exit 2; fi
echo CUSTOM > "$HOME/.claude/skills/poe2-coach/SKILL.md"
run_package --agent claude --json
grep -r -l '^CUSTOM$' "$HOME/.claude/.poe2-backup"
test "$(find "$HOME/.workbuddy/skills" -name SKILL.md |wc -l)" -eq 12
if run_package run poe2-coach ../../other.py; then exit 3; fi
echo PASS
