#!/usr/bin/env python3
"""Break a port on purpose, one change at a time, and report the changes that a check misses.

    python3 mutate.py src/lib.rt -- bazel build //pkg:name
    python3 mutate.py src/lib.rt --build "bazel build //pkg:name" -- sh compare.sh

With --build, a change is first built; only one that still builds reaches the check, and the two are
counted apart. --sample N tries N changes spread over the file.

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
import shlex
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
    " * ": " / ",
    " / ": " * ",
    " % ": " / ",
    " << ": " >> ",
    " >> ": " << ",
    " & ": " | ",
    " | ": " & ",
    " ^ ": " & ",
    " += ": " -= ",
    " -= ": " += ",
    " *= ": " /= ",
    " /= ": " *= ",
    " %= ": " /= ",
}
WORDS = {"true": "false", "false": "true", "True": "False", "False": "True"}
# A decimal literal, with the type suffix that Rust allows, left as it is.
NUMBER = r"(?<![\w.])\d[\d_]*(?=(?:[iu](?:8|16|32|64|128|size))?(?![\w.]))"
TARGET = re.compile(
    "|".join(map(re.escape, REPLACEMENTS))
    + r"|(?<![\w.])(?:"
    + "|".join(WORDS)
    + r")(?![\w.])|"
    + NUMBER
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
        new = REPLACEMENTS.get(old) or WORDS.get(old)
        if new is None:
            number = int(old)
            new = str({0: 1, 1: 0}.get(number, number + 1))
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


def spread(changes, count):
    """Return count changes taken evenly from the whole list."""
    if count is None or count >= len(changes):
        return changes
    return [changes[i * len(changes) // count] for i in range(count)]


def judge(command, build, timeout):
    """Return what caught the current file ("build", "check" or "timeout"), or None."""
    if build:
        result = passes(build, timeout)
        if not result:
            return "timeout" if result is None else "build"
    result = passes(command, timeout)
    if result:
        return None
    return "timeout" if result is None else "check"


def require(command, timeout):
    """Fail, showing why, unless the command passes on the unchanged file."""
    with tempfile.TemporaryFile() as output:
        if not passes(command, timeout, output):
            output.seek(0)
            tail = output.read()[-2000:].decode("utf-8", "replace")
            raise RuntimeError(f"the check fails on the unchanged file:\n{tail}")


def check_file(path, command, build, options, counts):
    """Try each change, adding to counts as it goes, so that an interrupted run can report."""
    backup = path.with_name(path.name + ".orig")
    if backup.exists() or backup.is_symlink():
        raise RuntimeError(f"{backup} exists: restore or delete it first")
    original = path.read_bytes()
    changes = list(mutants(original.decode("utf-8"), path.suffix))
    changes = spread(changes, options.sample)[: options.limit]
    if not changes:
        raise RuntimeError(f"nothing to change in {path}")
    for step in filter(None, (build, command)):
        require(step, options.timeout)
    # A closed terminal or a dropped connection must restore the file too.
    stops = (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
    previous = {stop: signal.signal(stop, interrupt) for stop in stops}
    # Mode "x" never writes to a file or link that is already there.
    with open(backup, "xb") as handle:
        handle.write(original)
    try:
        for index, (line, old, new, text) in enumerate(changes, 1):
            path.write_bytes(text.encode("utf-8"))
            caught = judge(command, build, options.timeout)
            counts[caught] = counts.get(caught, 0) + 1
            print(f"[{index}/{len(changes)}] line {line}: {old} -> {new}", file=sys.stderr)
            if caught is None:
                print(f"SURVIVED {path}:{line}: {old} -> {new}", flush=True)
    finally:
        path.write_bytes(original)
        backup.unlink()
        for stop, handler in previous.items():
            signal.signal(stop, handler)


def summary(counts):
    tried = sum(counts.values())
    caught = tried - counts.get(None, 0)
    names = {"build": "by the build", "check": "by the check", "timeout": "by timeout"}
    parts = [f"{counts[key]} {name}" for key, name in names.items() if key in counts]
    return f"{caught}/{tried} changes caught" + (f": {', '.join(parts)}" if parts else "")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0], usage="%(prog)s FILE [options] -- COMMAND ..."
    )
    parser.add_argument("file", help="source file to change")
    parser.add_argument("--build", help="command that must pass before the check, counted apart")
    parser.add_argument("--timeout", type=float, default=600.0, help="seconds per command")
    parser.add_argument("--sample", type=int, help="try this many changes, spread over the file")
    parser.add_argument("--limit", type=int, help="try at most the first changes")
    argv = sys.argv[1:] if argv is None else argv
    split = argv.index("--") if "--" in argv else len(argv)
    options = parser.parse_args(argv[:split])
    command = argv[split + 1 :]

    counts = {}
    try:
        if not command:
            raise RuntimeError("give the check after --")
        build = shlex.split(options.build) if options.build else None
        check_file(Path(options.file), command, build, options, counts)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"interrupted, the file is restored. So far: {summary(counts)}", file=sys.stderr)
        return 2
    print(summary(counts))
    return 1 if counts.get(None) else 0


if __name__ == "__main__":
    sys.exit(main())
