#!/usr/bin/env python3
"""Run an original program and its port on the same cases and report differences.

A case is a JSON line with "name", "args", "stdin" or "stdin_b64", and optionally "files", a map of
relative paths to text. With --files, or for a case with "files", each side runs in its own empty
folder holding those files, and the files left afterwards are compared too. That is not a sandbox.

Exit codes: 0 all cases match, 1 at least one differs, 2 the comparison could not run.
"""

import argparse
import base64
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

# Runs spent on making one failing case smaller.
SHRINK_RUNS = 200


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
                files = case.get("files", {})
                for name, content in files.items():
                    parts = PurePosixPath(name).parts
                    if not parts or name.startswith("/") or ".." in parts:
                        raise ValueError(f"file path must stay inside the folder: {name!r}")
                    if not isinstance(content, str):
                        raise ValueError("file contents must be strings")
            except (ValueError, TypeError, AttributeError) as error:
                raise CompareError(f"{path}:{number}: bad case: {error}") from error
            cases.append((case.get("name", f"line {number}"), args, stdin, files))
    if not cases:
        raise CompareError(f"{path}: no cases")
    return cases


def snapshot(folder):
    """Return the contents of every file under folder, without following links."""
    found = {}
    for path in Path(folder).rglob("*"):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            found[name] = b"link to " + bytes(path.readlink())
        elif path.is_file():
            found[name] = path.read_bytes()
    return found


def execute(command, args, stdin, timeout, folder):
    try:
        done = subprocess.run(
            command + args,
            input=stdin,
            capture_output=True,
            timeout=timeout,
            check=False,
            cwd=folder,
        )
    except subprocess.TimeoutExpired:
        return None
    except OSError as error:
        raise CompareError(f"cannot run {command[0]}: {error}") from error
    return done.returncode, done.stdout, done.stderr


def run(command, args, stdin, files, timeout, isolate):
    """Return (exit code, stdout, stderr, files left), or None on timeout."""
    if not isolate and not files:
        done = execute(command, args, stdin, timeout, None)
        return done and (*done, {})
    with tempfile.TemporaryDirectory() as folder:
        for name, content in files.items():
            path = Path(folder, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        done = execute(command, args, stdin, timeout, folder)
        return done and (*done, snapshot(folder))


def absolute(command):
    """Make the paths in a command still work when it runs in another folder."""
    return [str(Path(word).resolve()) if Path(word).exists() else word for word in command]


def differences(original, port, check_stderr):
    """Return (kind, description) for each way the two runs differ."""
    if port is None:
        return [("timeout", "port timed out")]
    found = []
    if original[0] != port[0]:
        found.append(("exit", f"exit code: {original[0]} != {port[0]}"))
    if original[1] != port[1]:
        found.append(("stdout", f"stdout: {original[1][:200]!r} != {port[1][:200]!r}"))
    if check_stderr and original[2] != port[2]:
        found.append(("stderr", f"stderr: {original[2][:200]!r} != {port[2][:200]!r}"))
    for name in sorted(original[3].keys() | port[3].keys()):
        left, right = original[3].get(name), port[3].get(name)
        if left != right:
            short = [None if side is None else side[:200] for side in (left, right)]
            found.append(("files", f"file {name}: {short[0]!r} != {short[1]!r}"))
    return found


def smaller(data):
    """Yield data with a chunk removed, largest chunks first."""
    size = len(data) // 2 or len(data)
    while size:
        for start in range(0, len(data), size):
            yield data[:start] + data[start + size :]
        size //= 2


def shrink(args, stdin, differs):
    """Make the input smaller while differs(args, stdin) stays true."""
    runs = 0
    changed = True
    while changed and runs < SHRINK_RUNS:
        changed = False
        candidates = [(args, data) for data in smaller(stdin)]
        for index, arg in enumerate(args):
            candidates += [([*args[:index], a, *args[index + 1 :]], stdin) for a in smaller(arg)]
        candidates += [([*args[:i], *args[i + 1 :]], stdin) for i in range(len(args))]
        for new_args, new_stdin in candidates:
            runs += 1
            if runs > SHRINK_RUNS:
                break
            if differs(new_args, new_stdin):
                args, stdin, changed = new_args, new_stdin, True
                break
    return args, stdin


def as_case(args, stdin, files):
    case = {"args": args}
    try:
        case["stdin"] = stdin.decode()
    except UnicodeDecodeError:
        case["stdin_b64"] = base64.b64encode(stdin).decode()
    if files:
        case["files"] = files
    return json.dumps(case)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--original", required=True, help="command for the original program")
    parser.add_argument("--port", required=True, help="command for the port")
    parser.add_argument("--cases", required=True, help="JSON Lines file of cases")
    parser.add_argument("--timeout", type=float, default=10.0, help="seconds per run")
    parser.add_argument("--stderr", action="store_true", help="also compare standard error")
    parser.add_argument("--files", action="store_true", help="also compare the files written")
    parser.add_argument(
        "--shrink", action="store_true", help="reduce the first 3 failing inputs to small ones"
    )
    parser.add_argument("--fail-fast", action="store_true", help="stop at the first difference")
    options = parser.parse_args(argv)

    try:
        cases = load_cases(options.cases)
        original_command = shlex.split(options.original)
        port_command = shlex.split(options.port)
        if not original_command or not port_command:
            raise CompareError("--original and --port must not be empty")
        if options.files or any(files for *_, files in cases):
            original_command, port_command = absolute(original_command), absolute(port_command)

        def compare_once(args, stdin, files):
            isolate = options.files
            original = run(original_command, args, stdin, files, options.timeout, isolate)
            if original is None:
                return None
            port = run(port_command, args, stdin, files, options.timeout, isolate)
            return differences(original, port, options.stderr)

        failed = 0
        tried = 0
        for name, args, stdin, files in cases:
            found = compare_once(args, stdin, files)
            if found is None:
                raise CompareError(f"original timed out on case {name!r}")
            tried += 1
            if not found:
                continue
            failed += 1
            print(f"DIFF {name}")
            for _, description in found:
                print(f"  {description}")
            if options.shrink and failed <= 3:
                kinds = {kind for kind, _ in found}

                def differs(new_args, new_stdin, kinds=kinds, files=files):
                    again = compare_once(new_args, new_stdin, files)
                    return again is not None and {kind for kind, _ in again} == kinds

                print(f"  smallest found: {as_case(*shrink(args, stdin, differs), files)}")
            if options.fail_fast:
                break
    except (CompareError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"{tried - failed}/{tried} cases match")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
