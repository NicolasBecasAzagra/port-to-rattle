#!/usr/bin/env python3
"""Run every check on a port and write an evidence report from what actually ran.

    python3 report.py port.json

port.json, with paths relative to its own folder:

    {"project": "path/to/port",             folder with the port's sources
     "cases": "cases.jsonl",
     "original": "python3 original.py",
     "port": "path/to/binary",
     "build": "bazel build //ports/name",   optional: without it the port is reported unbuilt
     "build_dir": "path/to/rattle",         optional: where the build runs
     "compiler": "path/to/build/rattle",    optional: its checksum is recorded
     "mutate": {"file": "src/main.rt", "sample": 20}}   optional

Writes report.md and report.json next to port.json, or in --out. The verdict is PASS only if the
build, the comparison and the audit all pass. Surviving mutants are listed and do not fail it.

Exit codes: 0 PASS, 1 FAIL or UNBUILT, 2 the specification is not usable.
"""

import argparse
import datetime
import hashlib
import json
import platform
import shlex
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SOURCE_ENDINGS = {".rt", ".rs", ".antt"}
BUILD_NAMES = {"BUILD", "BUILD.bazel"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(project):
    """Return the checksum of every source and build file of the port."""
    found = {}
    for path in sorted(project.rglob("*")):
        parts = path.relative_to(project).parts
        if path.is_symlink() or not path.is_file() or any(p.startswith("bazel-") for p in parts):
            continue
        if path.suffix in SOURCE_ENDINGS or path.name in BUILD_NAMES:
            found[path.relative_to(project).as_posix()] = digest(path)
    return found


def run(command, folder, timeout):
    """Return the step's exit code and the end of its output."""
    try:
        done = subprocess.run(
            command,
            cwd=folder,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"exit": None, "output": f"timed out after {timeout} seconds"}
    except OSError as error:
        return {"exit": None, "output": f"cannot run {command[0]}: {error}"}
    text = (done.stdout + done.stderr).decode("utf-8", "replace")
    return {"exit": done.returncode, "output": text[-4000:]}


def script(name, *args):
    return [sys.executable, str(SCRIPTS / name), *map(str, args)]


def collect(spec, base, timeout):
    """Run the steps that the specification describes."""
    project = (base / spec["project"]).resolve()
    cases = (base / spec["cases"]).resolve()
    if not project.is_dir() or not cases.is_file():
        raise ValueError("project must be a folder and cases a file")
    port = str((base / spec["port"]).resolve())
    result = {
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "machine": f"{platform.system()} {platform.machine()}",
        "sources": sources(project),
        "cases": {
            "sha256": digest(cases),
            "count": sum(1 for line in cases.read_bytes().splitlines() if line.strip()),
        },
        "steps": {},
    }
    if "compiler" in spec:
        result["compiler_sha256"] = digest((base / spec["compiler"]).resolve())
    steps = result["steps"]
    compare = script("compare.py", "--cases", cases, "--stderr")
    compare += ["--original", spec["original"], "--port", shlex.quote(port)]
    if "build" in spec:
        folder = (base / spec.get("build_dir", ".")).resolve()
        steps["build"] = run(shlex.split(spec["build"]), folder, timeout)
    built = "build" not in spec or steps["build"]["exit"] == 0
    if built:
        steps["compare"] = run(compare, base, timeout)
    steps["audit"] = run(script("audit.py", project), base, timeout)
    steps["coverage"] = run(script("coverage.py", project), base, timeout)
    if "mutate" in spec and "build" in spec and built and steps["compare"]["exit"] == 0:
        wanted = spec["mutate"]
        check = shlex.join([*compare, "--fail-fast"])
        build = f"cd {shlex.quote(str(folder))} && {spec['build']}"
        command = script("mutate.py", project / wanted["file"])
        command += ["--build", shlex.join(["sh", "-c", build])]
        if "sample" in wanted:
            command += ["--sample", str(wanted["sample"])]
        command += ["--", "sh", "-c", f"cd {shlex.quote(str(base))} && {check}"]
        steps["mutate"] = run(command, base, timeout * 100)
    return result


def verdict(result):
    steps = result["steps"]
    if any(steps[name]["exit"] != 0 for name in ("build", "compare", "audit") if name in steps):
        return "FAIL"
    return "PASS" if "build" in steps else "UNBUILT"


def markdown(result):
    out = [f"# Port evidence: {result['verdict']}", ""]
    out += [f"- Time: {result['time']}", f"- Machine: {result['machine']}"]
    if "compiler_sha256" in result:
        out.append(f"- Compiler sha256: `{result['compiler_sha256']}`")
    out.append(f"- Cases: {result['cases']['count']}, sha256 `{result['cases']['sha256']}`")
    out += ["", "| Step | Exit code |", "|---|---|"]
    out += [f"| {name} | {step['exit']} |" for name, step in result["steps"].items()]
    for name, step in result["steps"].items():
        out += ["", f"## {name}", "", "````text", step["output"].rstrip(), "````"]
    out += ["", "## Sources", "", "| File | sha256 |", "|---|---|"]
    out += [f"| {name} | `{value}` |" for name, value in result["sources"].items()]
    out += ["", "Passing cases do not show equivalence, and a proof covers only its contracts."]
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", help="JSON description of the port")
    parser.add_argument("--out", help="folder for the report, by default the specification's")
    parser.add_argument("--timeout", type=float, default=1800.0, help="seconds per step")
    options = parser.parse_args(argv)

    try:
        path = Path(options.spec).resolve()
        spec = json.loads(path.read_text(encoding="utf-8"))
        result = collect(spec, path.parent, options.timeout)
        result["verdict"] = verdict(result)
        out = Path(options.out).resolve() if options.out else path.parent
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        (out / "report.md").write_text(markdown(result), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: {options.spec}: {error!r}", file=sys.stderr)
        return 2
    print(f"{result['verdict']}: {out / 'report.md'}")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
