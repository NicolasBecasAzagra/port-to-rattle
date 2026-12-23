#!/usr/bin/env python3
"""Run an original program and its port on the same cases and report differences.

Exit codes: 0 all cases match, 1 at least one differs, 2 the comparison could not run.
"""

import argparse
import base64
import json
import shlex
import subprocess
import sys


class CompareError(Exception):
    pass


def load_cases(path):
    cases = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                if "stdin_b64" in case:
                    stdin = base64.b64decode(case["stdin_b64"], validate=True)
                else:
                    stdin = case.get("stdin", "").encode()
                args = case.get("args", [])
                if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                    raise ValueError("args must be a list of strings")
            except (ValueError, TypeError, AttributeError) as error:
                raise CompareError(f"{path}:{number}: bad case: {error}") from error
            cases.append((case.get("name", f"line {number}"), args, stdin))
    if not cases:
        raise CompareError(f"{path}: no cases")
    return cases


def run(command, args, stdin, timeout):
    """Return (exit code, stdout, stderr), or None on timeout."""
    try:
        done = subprocess.run(
            command + args, input=stdin, capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return None
    except OSError as error:
        raise CompareError(f"cannot run {command[0]}: {error}") from error
    return done.returncode, done.stdout, done.stderr


def differences(original, port, check_stderr):
    if port is None:
        return ["port timed out"]
    found = []
    if original[0] != port[0]:
        found.append(f"exit code: {original[0]} != {port[0]}")
    if original[1] != port[1]:
        found.append(f"stdout: {original[1][:200]!r} != {port[1][:200]!r}")
    if check_stderr and original[2] != port[2]:
        found.append(f"stderr: {original[2][:200]!r} != {port[2][:200]!r}")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--original", required=True, help="command for the original program")
    parser.add_argument("--port", required=True, help="command for the port")
    parser.add_argument("--cases", required=True, help="JSON Lines file of cases")
    parser.add_argument("--timeout", type=float, default=10.0, help="seconds per run")
    parser.add_argument("--stderr", action="store_true", help="also compare standard error")
    options = parser.parse_args(argv)

    try:
        cases = load_cases(options.cases)
        original_command = shlex.split(options.original)
        port_command = shlex.split(options.port)
        if not original_command or not port_command:
            raise CompareError("--original and --port must not be empty")
        failed = 0
        for name, args, stdin in cases:
            original = run(original_command, args, stdin, options.timeout)
            if original is None:
                raise CompareError(f"original timed out on case {name!r}")
            port = run(port_command, args, stdin, options.timeout)
            found = differences(original, port, options.stderr)
            if found:
                failed += 1
                print(f"DIFF {name}")
                for difference in found:
                    print(f"  {difference}")
    except (CompareError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"{len(cases) - failed}/{len(cases)} cases match")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
