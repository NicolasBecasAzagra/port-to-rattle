#!/usr/bin/env python3
"""Say which functions of a Rattle port carry a contract, and which a proof says nothing about.

Levels, from most to least:
  contract  an `ensures` or `always` clause: the build checks what the function does
  total     `#[total]` or `#[never_panics]` only: it does not panic, and nothing about its result
  none      memory safety only: it may panic or return anything

This reads the source text. It does not show that a contract is strong: use mutate.py for that.

Exit codes: 0 report written, 1 below --min-contract, 2 nothing to read.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import lexing
import mutate

LEVELS = ("contract", "total", "none")
FUNCTION = re.compile(r"\bfn\s+(\w+)")
ATTRIBUTE = re.compile(r"#(!?)\[\s*(\w+)")
PROMISES = {"total", "never_panics"}


def block_end(code, start):
    """Return the index after the brace that closes the one at start."""
    depth = 0
    for index in range(start, len(code)):
        depth += {"{": 1, "}": -1}.get(code[index], 0)
        if depth == 0:
            return index + 1
    return len(code)


def body_start(code, start):
    """Return the index of the body's brace after a signature, or None if there is no body."""
    depth = 0
    index = start
    while index < len(code):
        clause = mutate.CLAUSE.match(code, index)
        if clause:
            index = block_end(code, clause.end() - 1)
            continue
        char = code[index]
        depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(char, 0)
        if depth == 0 and char == "{":
            return index
        if depth == 0 and char == ";":
            return None
        index += 1
    return None


def attributes_before(code, start):
    """Return the names of the attributes written just before the function at start."""
    head = code[: code.rfind("\n", 0, start) + 1].rstrip()
    names = set()
    for line in reversed(head.split("\n")):
        found = ATTRIBUTE.findall(line)
        if not line.lstrip().startswith("#[") or not found:
            break
        names.update(name for _, name in found)
    names.update(
        name for _, name in ATTRIBUTE.findall(code[code.rfind("\n", 0, start) + 1 : start])
    )
    return names


def functions(text):
    """Yield (name, line, lines of body, level) for each function that has a body."""
    _, code = lexing.strip(text, "Rust")
    crate_wide = {name for bang, name in ATTRIBUTE.findall(code) if bang}
    for found in FUNCTION.finditer(code):
        brace = body_start(code, found.end())
        if brace is None:
            continue
        attributes = attributes_before(code, found.start())
        if "test" in attributes:
            continue
        signature = code[found.end() : brace]
        if re.search(r"\b(ensures|always)\b", signature):
            level = "contract"
        elif PROMISES & (attributes | (crate_wide if "partial" not in attributes else set())):
            level = "total"
        else:
            level = "none"
        line = code.count("\n", 0, found.start()) + 1
        yield found.group(1), line, code.count("\n", brace, block_end(code, brace)) + 1, level


def survey(root):
    found = []
    for path in sorted(root.rglob("*")):
        parts = path.relative_to(root).parts
        if path.suffix not in {".rt", ".rs"} or path.is_symlink() or not path.is_file():
            continue
        if any(part.startswith("bazel-") or part == "original" for part in parts):
            continue
        for name, line, lines, level in functions(path.read_text("utf-8", "replace")):
            # A .rs file cannot hold a contract.
            found.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "function": name,
                    "line": line,
                    "lines": lines,
                    "level": "none" if path.suffix == ".rs" else level,
                }
            )
    return found


def share(found, level):
    total = sum(f["lines"] for f in found)
    return 100 * sum(f["lines"] for f in found if f["level"] == level) // total if total else 0


def markdown(found):
    out = ["# Proof coverage", "", "| Level | Functions | Lines | Share |", "|---|---|---|---|"]
    for level in LEVELS:
        group = [f for f in found if f["level"] == level]
        lines = sum(f["lines"] for f in group)
        out.append(f"| {level} | {len(group)} | {lines} | {share(found, level)}% |")
    weak = sorted((f for f in found if f["level"] != "contract"), key=lambda f: -f["lines"])
    out += ["", "## Without a contract", ""]
    out += [
        f"- `{f['function']}` at `{f['path']}:{f['line']}` ({f['lines']} lines, {f['level']})"
        for f in weak
    ] or ["Every function has a contract."]
    out += [
        "",
        "A contract can be too weak to matter. `mutate.py` shows what a proof lets through.",
    ]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", help="the port's folder")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    parser.add_argument(
        "--min-contract", type=int, help="fail below this share of lines, in percent"
    )
    options = parser.parse_args(argv)

    root = Path(options.folder)
    found = survey(root) if root.is_dir() else []
    if not found:
        print(f"error: no functions found in {root}", file=sys.stderr)
        return 2
    report = {"functions": found, "contract_share": share(found, "contract")}
    print(json.dumps(report, indent=2) if options.json else markdown(found))
    if options.min_contract is not None and report["contract_share"] < options.min_contract:
        print(f"error: contracts cover {report['contract_share']}%", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
