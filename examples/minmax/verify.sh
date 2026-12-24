#!/usr/bin/env bash
# Build and prove this port, compare it with the original and audit it.
# Usage: RATTLE_REPO=/path/to/rattle ./verify.sh  (needs a built compiler and Bazel)
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
scripts="$here/../../skills/port-to-rattle-anything/scripts"
rattle=${RATTLE_REPO:?set it to your anthropics/rattle checkout}/rattle
target="$rattle/ports/minmax"

[ ! -e "$target" ] || { echo "error: $target already exists" >&2; exit 1; }
mkdir -p "$target"
trap 'rm -rf "$target"' EXIT
cp -R "$here/BUILD.bazel" "$here/src" "$here/specs" "$here/proofs" "$target/"

echo "rattle commit: $(git -C "$rattle" rev-parse HEAD)"
echo "compiler sha256: $(sha256sum "$rattle/build/rattle" | cut -d' ' -f1)"
(cd "$rattle" && bazel build //ports/minmax:minmax)
python3 "$scripts/compare.py" --cases "$here/cases.jsonl" --stderr \
  --original "python3 $here/original.py" --port "$rattle/bazel-bin/ports/minmax/minmax"
python3 "$scripts/audit.py" "$target"
