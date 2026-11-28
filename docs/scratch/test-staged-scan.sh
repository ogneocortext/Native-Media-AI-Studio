#!/usr/bin/env bash
# Exercise the NUL-safe staged-file scan from scripts/git-hooks/pre-commit.
set -u
staged_tmp=$(mktemp)
git diff --cached --name-only -z > "$staged_tmp"
need_lib=0
need_map=0
need_encoding=0
count=0
while IFS= read -r -d '' f; do
    count=$((count + 1))
    case "$f" in
        docs/knowledge-library/*) need_lib=1 ;;
        docs/*|AGENTS.md)         need_map=1 ;;
    esac
    case "$f" in
        *.ts|*.tsx|*.js|*.jsx|*.mjs|*.cjs|*.py|*.md|*.json|*.yaml|*.yml|*.toml|*.ps1|*.sh|*.css|*.html|*.txt|*.cfg|*.ini)
            need_encoding=1
            ;;
    esac
done < "$staged_tmp"
rm -f "$staged_tmp"
echo "files=$count lib=$need_lib map=$need_map enc=$need_encoding"
