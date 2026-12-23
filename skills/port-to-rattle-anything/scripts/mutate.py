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
import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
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
PYTHON_HIDDEN = re.compile(
    r'''\#[^\n]*|""".*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'''', re.S
)
# A raw string ends only at a quote with as many `#` as opened it. A lone `'a` is a lifetime.
RUST_HIDDEN = re.compile(
    r"""//[^\n]*|/\*|\bb?r(\#*)".*?"\1|"(?:\\.|[^"\\])*"|\'(?:\\.[^\'\n]*|[^\'\\\n])\'""", re.S
)
COMMENT_EDGE = re.compile(r"/\*|\*/")
# `if always {` tests a variable of that name, and opens no clause.
CLAUSE = re.compile(
    r"(?<!\bif )(?<!\bwhile )(?<!\bmatch )"
    r"(?:\b(?:requires|ensures|always|ghost|spec)\b|\bprove!)[^{};]*\{"
)


def blank(text):
    return re.sub(r"[^\n]", " ", text)


def comment_end(text, start):
    """Return where the block comment at start ends. Rust comments nest."""
    depth = 0
    for edge in COMMENT_EDGE.finditer(text, start):
        depth += 1 if edge.group() == "/*" else -1
        if depth == 0:
            return edge.end()
    return len(text)


def mask_rust(text):
    """Blank comments and literals, then contract and specification blocks."""
    parts = []
    done = 0
    while found := RUST_HIDDEN.search(text, done):
        end = comment_end(text, found.start()) if found.group() == "/*" else found.end()
        parts += [text[done : found.start()], blank(text[found.start() : end])]
        done = end
    masked = "".join(parts) + text[done:]
    chars = list(masked)
    for clause in CLAUSE.finditer(masked):
        depth = 0
        end = clause.end() - 1
        while end < len(masked):
            depth += {"{": 1, "}": -1}.get(masked[end], 0)
            if depth == 0:
                break
            end += 1
        chars[clause.start() : end + 1] = blank(masked[clause.start() : end + 1])
    return "".join(chars)


def mask(text, suffix):
    """Return the text with everything that must not change replaced by spaces."""
    if suffix in RUST_LIKE:
        return mask_rust(text)
    return PYTHON_HIDDEN.sub(lambda match: blank(match.group()), text)


def mutants(text, suffix):
    """Yield (line number, old, new, changed text) for each single change."""
    for match in TARGET.finditer(mask(text, suffix)):
        old = match.group()
        new = REPLACEMENTS.get(old) or WORDS[old]
        line = text.count("\n", 0, match.start()) + 1
        yield line, old.strip(), new.strip(), text[: match.start()] + new + text[match.end() :]


def passes(command, timeout, output=subprocess.DEVNULL):
    """Run the check. Return None if it timed out."""
    try:
        process = subprocess.Popen(
            command,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as error:
        raise RuntimeError(f"cannot run {command[0]}: {error}") from error
    try:
        return process.wait(timeout=timeout) == 0
    except subprocess.TimeoutExpired:
        return None
    finally:
        # The check's own children must not outlive it and read the next change.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def interrupt(*_):
    raise KeyboardInterrupt


def check_file(path, command, timeout, limit):
    backup = path.with_name(path.name + ".orig")
    if backup.exists() or backup.is_symlink():
        raise RuntimeError(f"{backup} exists: restore or delete it first")
    original = path.read_bytes()
    changes = list(mutants(original.decode("utf-8"), path.suffix))[:limit]
    if not changes:
        raise RuntimeError(f"nothing to change in {path}")
    with tempfile.TemporaryFile() as output:
        if not passes(command, timeout, output):
            output.seek(0)
            tail = output.read()[-2000:].decode("utf-8", "replace")
            raise RuntimeError(f"the check fails on the unchanged file:\n{tail}")
    survivors = []
    timeouts = 0
    # A closed terminal or a dropped connection must restore the file too.
    stops = (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
    previous = {stop: signal.signal(stop, interrupt) for stop in stops}
    # Mode "x" never writes to a file or link that is already there.
    with open(backup, "xb") as handle:
        handle.write(original)
    try:
        for line, old, new, text in changes:
            path.write_bytes(text.encode("utf-8"))
            result = passes(command, timeout)
            timeouts += result is None
            if result:
                survivors.append((line, old, new))
                print(f"SURVIVED {path}:{line}: {old} -> {new}", flush=True)
    finally:
        path.write_bytes(original)
        backup.unlink()
        for stop, handler in previous.items():
            signal.signal(stop, handler)
    return len(changes), survivors, timeouts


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
        total, survivors, timeouts = check_file(
            Path(options.file), command, options.timeout, options.limit
        )
    except (OSError, UnicodeError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("error: interrupted, the file is restored", file=sys.stderr)
        return 2
    note = f", {timeouts} of them by timeout" if timeouts else ""
    print(f"{total - len(survivors)}/{total} changes caught{note}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
