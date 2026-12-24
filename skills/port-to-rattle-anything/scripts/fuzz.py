#!/usr/bin/env python3
"""Search for an input on which the port differs, guided by how the original behaves.

    python3 fuzz.py --cases cases.jsonl --original "python3 original.py" --port ./port

The cases are the starting inputs. Each run changes one of them a little. An input that makes the
original behave in a new way (exit code, and shape of its output) is kept and changed further, so
the search reaches behavior that random inputs rarely do. It does not measure code coverage.

The first difference is made small and printed as a case, ready to add to cases.jsonl.

Exit codes: 0 no difference found, 1 a difference, 2 the search could not run.
"""

import argparse
import random
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import compare

# Pieces that often separate or break inputs.
TOKENS = [b"0", b"1", b"-", b"+", b" ", b"\t", b"\n", b"\r\n", b",", b".", b'"', b"{", b"}", b"[",
          b"]", b"\\", b"\x00", b"\x0b", b"\xff", "é".encode(), "🙂".encode(), b"4294967296",
          b"18446744073709551616"]  # fmt: skip
MAX_INPUT = 1 << 16


def change(data, other, rng):
    """Return data with one small edit."""
    start = rng.randrange(len(data) + 1)
    end = min(len(data), start + rng.randint(1, 8))
    kind = rng.randrange(6)
    if kind == 0:
        return data[:start] + rng.choice(TOKENS) + data[start:]
    if kind == 1:
        return data[:start] + data[end:]
    if kind == 2:
        return data[:end] + data[start:end] * rng.randint(1, 16) + data[end:]
    if kind == 3 and data:
        start = min(start, len(data) - 1)
        return data[:start] + bytes([data[start] ^ (1 << rng.randrange(8))]) + data[start + 1 :]
    if kind == 4 and other:
        return data[:start] + other[rng.randrange(len(other)) :]
    return data[:start] + rng.randbytes(rng.randint(1, 4)) + data[end:]


CLASSES = (
    (re.compile(rb"\d+"), b"0"),
    (re.compile(rb"[A-Za-z]+"), b"a"),
    (re.compile(rb"\s+"), b" "),
    (re.compile(rb"[^0a !-/:-@\[-`{-~]+"), b"?"),
)


def shape(run):
    """Summarize a run coarsely, so that outputs which differ only in their values look alike."""
    code, out, err = run[:3]

    def squeeze(data):
        kept = data[:200]
        for pattern, letter in CLASSES:
            kept = pattern.sub(letter, kept)
        # Roughly how long it was: telling every length apart would keep almost every input.
        return kept[:6], len(data).bit_length() // 2

    return code, squeeze(out), squeeze(err)


def search(cases, original, port, options):
    """Return (runs, kinds of behavior, the first differing case or None)."""
    rng = random.Random(options.seed)
    corpus = [(args, stdin, files) for _, args, stdin, files in cases]
    seen = set()
    runs = 0

    def once(args, stdin, files):
        left = compare.run(original, args, stdin, files, options.timeout, False)
        if left is None:
            return None, []
        right = compare.run(port, args, stdin, files, options.timeout, False)
        return left, compare.differences(left, right, options.stderr)

    queue = list(corpus)
    while runs < options.runs:
        if queue:
            args, stdin, files = queue.pop(0)
        else:
            # Half the runs stay near the given cases, so that new finds do not crowd them out.
            # Of two picks take the shorter: an edit to a short input is more likely to matter.
            pool = corpus[: len(cases)] if rng.random() < 0.5 else corpus
            picks = rng.choice(pool), rng.choice(pool)
            args, stdin, files = min(picks, key=lambda case: len(case[1]))
            other = rng.choice(corpus)[1]
            if args and rng.random() < 0.5:
                index = rng.randrange(len(args))
                new = change(args[index].encode(), other, rng)
                # An argument cannot hold a NUL byte.
                new = new.replace(b"\x00", b"").decode("utf-8", "replace")
                args = [*args[:index], new, *args[index + 1 :]]
            else:
                for _ in range(rng.randint(1, 4)):
                    stdin = change(stdin, other, rng)[:MAX_INPUT]
        runs += 1
        left, found = once(args, stdin, files)
        if left is None:
            continue
        if found:
            kinds = {kind for kind, _ in found}

            def differs(new_args, new_stdin, files=files, kinds=kinds):
                return {kind for kind, _ in once(new_args, new_stdin, files)[1]} == kinds

            args, stdin = compare.shrink(args, stdin, differs)
            return (
                runs,
                len(seen),
                (compare.as_case(args, stdin, files), once(args, stdin, files)[1]),
            )
        if shape(left) not in seen:
            seen.add(shape(left))
            corpus.append((args, stdin, files))
    return runs, len(seen), None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--original", required=True, help="command for the original program")
    parser.add_argument("--port", required=True, help="command for the port")
    parser.add_argument("--cases", required=True, help="JSON Lines file of starting cases")
    parser.add_argument("--runs", type=int, default=2000, help="inputs to try")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=10.0, help="seconds per run")
    parser.add_argument("--stderr", action="store_true", help="also compare standard error")
    options = parser.parse_args(argv)

    try:
        cases = compare.load_cases(options.cases)
        original, port = shlex.split(options.original), shlex.split(options.port)
        if not original or not port:
            raise compare.CompareError("--original and --port must not be empty")
        if any(files for *_, files in cases):
            original, port = compare.absolute(original), compare.absolute(port)
        runs, kinds, failure = search(cases, original, port, options)
    except (compare.CompareError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if failure:
        case, found = failure
        print(f"DIFF after {runs} runs")
        for _, description in found:
            print(f"  {description}")
        print(f"  case: {case}")
        return 1
    print(f"no difference in {runs} runs, {kinds} kinds of behavior seen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
