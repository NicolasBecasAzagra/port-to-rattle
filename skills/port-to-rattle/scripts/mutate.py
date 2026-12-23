#!/usr/bin/env python3
"""Break a port on purpose, one change at a time, and report the changes that a check misses.

    python3 mutate.py src/lib.rt -- bazel build //pkg:name

A surviving change means that the check cannot tell the code from a wrong one: a contract is too
weak, or the comparison cases miss an input. Contract clauses, comments and literals are never
changed. A change that does not compile counts as caught, so read the total with that in mind.

The file is changed in place and restored afterwards. Do not edit it while this runs.

Exit codes: 0 every change was caught, 1 some survived, 2 the check could not run.
"""

import argparse
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

# Operators are changed only with spaces around them, which leaves generics and `->` alone.
REPLACEMENTS = {
    " <= ": " < ",
    " >= ": " > ",
    " < ": " <= ",
    " > ": " >= ",
    " == ": " != ",
    " != ": " == ",
    " + ": " - ",
    " - ": " + ",
    " && ": " || ",
    " || ": " && ",
    " and ": " or ",
    " or ": " and ",
}
WORDS = {"true": "false", "false": "true", "True": "False", "False": "True", "0": "1", "1": "0"}
TARGET = re.compile(
    "|".join(map(re.escape, REPLACEMENTS)) + r"|(?<![\w.])(?:" + "|".join(WORDS) + r")(?![\w.])"
)

RUST_LIKE = {".rt", ".rs"}
HIDDEN = {
    "rust": re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\\n])'""", re.S),
    "python": re.compile(
        r'''\#[^\n]*|""".*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*\'''', re.S
    ),
}
CLAUSE = re.compile(r"(?:\b(?:requires|ensures|always|ghost)\b|\bprove!)[^{};]*\{")


def blank(match):
    return re.sub(r"[^\n]", " ", match.group())


def mask(text, suffix):
    """Return the text with everything that must not change replaced by spaces."""
    if suffix not in RUST_LIKE:
        return HIDDEN["python"].sub(blank, text)
    masked = HIDDEN["rust"].sub(blank, text)
    chars = list(masked)
    for clause in CLAUSE.finditer(masked):
        depth = 0
        end = clause.end() - 1
        while end < len(masked):
            depth += {"{": 1, "}": -1}.get(masked[end], 0)
            if depth == 0:
                break
            end += 1
        for index in range(clause.start(), min(end + 1, len(masked))):
            if chars[index] != "\n":
                chars[index] = " "
    return "".join(chars)


def mutants(text, suffix):
    """Yield (line number, old, new, changed text) for each single change."""
    for match in TARGET.finditer(mask(text, suffix)):
        old = match.group()
        new = REPLACEMENTS.get(old) or WORDS[old]
        line = text.count("\n", 0, match.start()) + 1
        yield line, old.strip(), new.strip(), text[: match.start()] + new + text[match.end() :]


def passes(command, timeout):
    """Run the check. A timeout counts as a failed check."""
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as error:
        raise RuntimeError(f"cannot run {command[0]}: {error}") from error
    try:
        return process.wait(timeout=timeout) == 0
    except subprocess.TimeoutExpired:
        return False
    finally:
        # The check's own children must not outlive it and read the next change.
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def interrupt(*_):
    raise KeyboardInterrupt


def check_file(path, command, timeout, limit):
    backup = path.with_name(path.name + ".orig")
    if backup.exists():
        raise RuntimeError(f"{backup} exists: restore or delete it first")
    original = path.read_bytes()
    changes = list(mutants(original.decode("utf-8"), path.suffix))[:limit]
    if not changes:
        raise RuntimeError(f"nothing to change in {path}")
    if not passes(command, timeout):
        raise RuntimeError("the check fails on the unchanged file")
    survivors = []
    previous = signal.signal(signal.SIGTERM, interrupt)
    backup.write_bytes(original)
    try:
        for line, old, new, text in changes:
            path.write_bytes(text.encode("utf-8"))
            if passes(command, timeout):
                survivors.append((line, old, new))
                print(f"SURVIVED {path}:{line}: {old} -> {new}", flush=True)
    finally:
        path.write_bytes(original)
        backup.unlink()
        signal.signal(signal.SIGTERM, previous)
    return len(changes), survivors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0], usage="%(prog)s FILE [options] -- COMMAND ..."
    )
    parser.add_argument("file", help="source file to change")
    parser.add_argument("--timeout", type=float, default=600.0, help="seconds per check")
    parser.add_argument("--limit", type=int, help="try at most this many changes")
    argv = sys.argv[1:] if argv is None else argv
    split = argv.index("--") if "--" in argv else len(argv)
    options = parser.parse_args(argv[:split])
    command = argv[split + 1 :]

    try:
        if not command:
            raise RuntimeError("give the check after --")
        total, survivors = check_file(Path(options.file), command, options.timeout, options.limit)
    except (OSError, UnicodeError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("error: interrupted, the file is restored", file=sys.stderr)
        return 2
    print(f"{total - len(survivors)}/{total} changes caught")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
