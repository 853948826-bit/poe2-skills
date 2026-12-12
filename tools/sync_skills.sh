#!/usr/bin/env bash
# Validate every skills/<name>/SKILL.md, then copy each skill to the platforms' user skill dirs.
#   Claude Code: ~/.claude/skills   WorkBuddy: ~/.workbuddy/skills   DeepSeek Harness(dsh): ~/.agents/skills
# Usage: tools/sync_skills.sh [--check]   (--check = validate only)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGETS=("$HOME/.claude/skills" "$HOME/.workbuddy/skills" "$HOME/.agents/skills")
fail=0

for dir in "$ROOT"/skills/*/; do
  name="$(basename "$dir")"; md="$dir/SKILL.md"
  [[ -f "$md" ]] || { echo "FAIL $name: missing SKILL.md"; fail=1; continue; }
  fm="$(awk 'NR==1&&$0=="---"{f=1;next} f&&$0=="---"{exit} f' "$md")"
  keys="$(printf '%s\n' "$fm" | sed -n 's/^\([A-Za-z_-]*\):.*/\1/p' | sort | tr '\n' ' ')"
  fm_name="$(printf '%s\n' "$fm" | sed -n 's/^name: //p')"
  desc="$(printf '%s\n' "$fm" | sed -n 's/^description: //p')"
  [[ "$keys" == "description name " ]] || { echo "FAIL $name: frontmatter keys must be exactly name+description (got: $keys)"; fail=1; }
  [[ "$fm_name" == "$name" ]] || { echo "FAIL $name: name '$fm_name' != folder"; fail=1; }
  [[ "$name" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || { echo "FAIL $name: not kebab-case"; fail=1; }
  [[ -n "$desc" && "$desc" != \"* && "$desc" != \'* ]] || { echo "FAIL $name: description empty or quoted"; fail=1; }
  printf '%s\n' "$fm" | grep -qE '^[a-z]+:[^ ]' && { echo "FAIL $name: key without space after colon"; fail=1; }
  printf '%s' "$desc" | grep -q ': ' && { echo "FAIL $name: description contains ': ' (breaks strict YAML)"; fail=1; }
  [[ $fail -eq 0 ]] && echo "ok   $name"
done
[[ $fail -eq 0 ]] || exit 1
[[ "${1:-}" == "--check" ]] && exit 0

# shared modules (single source in shared/) are copied into every skill so each folder stays self-contained
for dir in "$ROOT"/skills/*/; do
  mkdir -p "$dir/scripts"
  cp "$ROOT"/shared/*.py "$ROOT"/shared/*.lua "$dir/scripts/"
  if grep -qsE '^[[:space:]]*(import|from) poe2planner' "$dir"/scripts/*.py; then cp "$ROOT"/shared/skilltree_*.json "$dir/scripts/"; fi
done

for t in "${TARGETS[@]}"; do
  mkdir -p "$t"
  for dir in "$ROOT"/skills/*/; do
    name="$(basename "$dir")"
    rsync -a --exclude '__pycache__' "$dir" "$t/$name/"  # overwrite only; files removed from source stay at target
  done
  echo "synced -> $t"
done
