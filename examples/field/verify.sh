#!/usr/bin/env bash
# Build and prove one of these ports, compare it with its original and audit it.
# Usage: RATTLE_REPO=/path/to/rattle ./verify.sh levenjs|base58py|jsmnc|adler2rs
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
scripts="$here/../../skills/port-to-rattle-anything/scripts"
rattle=${RATTLE_REPO:?set it to your anthropics/rattle checkout}/rattle
name=${1:?name a port}
source_dir="$here/$name"
[ -f "$source_dir/BUILD.bazel" ] || { echo "error: no port called $name" >&2; exit 1; }
target="$rattle/ports/$name"
[ ! -e "$target" ] || { echo "error: $target already exists" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$target" "$work"' EXIT
mkdir -p "$target"
cp -R "$source_dir/BUILD.bazel" "$source_dir/src" "$source_dir/specs" "$source_dir/proofs" "$target/"

original="$source_dir/original"
case $name in
  levenjs) run="node $original/cli.mjs" ;;
  base58py) run="python3 -B $original/original.py" ;;
  jsmnc)
    cc -o "$work/cli" -I "$original" "$original/cli.c"
    run="$work/cli" ;;
  adler2rs)
    rustc --edition 2021 -O --crate-type rlib --crate-name adler2 --cfg 'feature="std"' \
      -o "$work/libadler2.rlib" "$original/lib.rs"
    rustc --edition 2021 -O --extern adler2="$work/libadler2.rlib" -o "$work/cli" "$original/cli.rs"
    run="$work/cli" ;;
esac

(cd "$rattle" && bazel build "//ports/$name:$name")
python3 "$scripts/compare.py" --cases "$source_dir/cases.jsonl" --stderr \
  --original "$run" --port "$rattle/bazel-bin/ports/$name/$name"
python3 "$scripts/audit.py" "$target"
