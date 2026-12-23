#!/usr/bin/env python3
"""List places in a Rattle port that skip or assume proofs.

This is a text search, not a parser. A clean result does not show that anything was proved.

Exit codes: 0 nothing found, 1 something to review, 2 the audit could not run.
"""

import re
import sys
from pathlib import Path

BUILD_RULES = (
    (re.compile(r"\bproved\s*=\s*(False|0|select)\b"), "proofs are turned off or conditional"),
    (re.compile(r"\bunproved\s*="), "modules are listed as unproved"),
    (re.compile(r"\baxioms\s*="), "axioms are allowed"),
    (re.compile(r"--unproved\b"), "build without proofs"),
)
SOURCE_RULES = ((re.compile(r'\bextern\s+"'), "foreign code: its contracts are axioms"),)
SCRIPT_RULES = ((re.compile(r"--unproved\b"), "build without proofs"),)

BUILD_NAMES = {"BUILD", "BUILD.bazel", "MODULE.bazel"}


def rules_for(path):
    if path.name in BUILD_NAMES or path.suffix == ".bzl":
        return BUILD_RULES, "#"
    if path.suffix in {".rt", ".rs"}:
        return SOURCE_RULES, "//"
    if path.suffix in {".sh", ".yml", ".yaml"} or path.name in {"Makefile", ".bazelrc"}:
        return SCRIPT_RULES, "#"
    return (), ""


def audit(root):
    """Return findings as (path, line number, reason) and the number of files read."""
    findings = []
    read = 0
    for path in sorted(root.rglob("*")):
        rules, comment = rules_for(path)
        # Bazel links its output folders into the project.
        parts = path.relative_to(root).parts
        if not rules or not path.is_file() or any(p.startswith("bazel-") for p in parts):
            continue
        read += 1
        for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if line.lstrip().startswith(comment):
                continue
            findings.extend(
                (path, number, reason) for pattern, reason in rules if pattern.search(line)
            )
    return findings, read


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("usage: audit.py PROJECT_DIR", file=sys.stderr)
        return 2
    findings, read = audit(Path(args[0]))
    if not read:
        print(f"error: no Rattle or build files in {args[0]}", file=sys.stderr)
        return 2
    for path, number, reason in findings:
        print(f"{path}:{number}: {reason}")
    print(f"{len(findings)} findings in {read} files")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
