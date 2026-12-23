#!/usr/bin/env python3
"""Report what stands between a project folder and a Rattle port.

This is a text search, not a parser. It reports what it recognizes: a file with no finding has
not been shown to be portable.

Exit codes: 0 report written, 2 the folder could not be scanned.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

LANGUAGES = {
    ".rs": "Rust",
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".hpp": "C++",
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".java": "Java",
    ".cs": "C#",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
}

SKIPPED_DIRS = {
    ".git",
    ".claude",
    "node_modules",
    "vendor",
    "target",
    "dist",
    "build",
    ".venv",
    "venv",
    "__pycache__",
}

MAX_BYTES = 1_000_000


def rules(*pairs):
    return tuple((re.compile(pattern), reason) for pattern, reason in pairs)


C_RULES = rules(
    (r"\b(fork|execv[pe]?|execl[pe]?|posix_spawn|popen|system)\s*\(", "starts processes"),
    (r"\bmmap\s*\(", "uses mmap"),
    (r"\b(asm|__asm__)\b", "inline assembly"),
    (r"#\s*include\s*<windows\.h>", "Windows only API"),
)

BLOCKERS = {
    "Rust": rules(
        (r"\bprocess::Command\b|\bCommand::new\s*\(", "starts processes"),
        (r"\bmmap\b|\bmemmap2?\b", "uses mmap"),
        (r"\bio_uring\b", "uses io_uring"),
        (r"\b(core|std)::arch\b|\basm!\s*[(\[{]", "uses core::arch or asm!"),
        (r"\binclude_bytes!", "uses include_bytes!"),
        (r"\bstatic\s+mut\b", "static mut"),
        (r"^\s*(pub(\([^)]*\))?\s+)?union\s+\w+", "union"),
        (r"\brepr\s*\([^)]*packed", "repr(packed)"),
        (r'\bextern\s+"C"', "foreign functions: each contract becomes an axiom"),
        (r"#\[proc_macro", "procedural macro"),
        (r'target_os\s*=\s*"(windows|macos|ios|android)"|cfg\(windows\)', "non-Linux code"),
        (r"\bwasm_bindgen\b", "targets WebAssembly"),
    ),
    "C": C_RULES,
    "C++": C_RULES,
    "Python": rules(
        (r"\bsubprocess\b|\bos\.(system|popen|fork|exec\w*|spawn\w*)\b", "starts processes"),
        (r"\bmultiprocessing\b", "starts processes"),
        (r"\bmmap\b", "uses mmap"),
        (r"\bctypes\b|\bcffi\b", "calls C"),
        (r"\b(eval|exec)\s*\(", "runs code at run time"),
    ),
    "JavaScript": rules(
        (r"\bchild_process\b", "starts processes"),
        (r"\b(document|window)\.\w+", "needs a browser"),
        (r"\beval\s*\(|\bnew\s+Function\s*\(", "runs code at run time"),
    ),
    "Go": rules(
        (r'"os/exec"', "starts processes"),
        (r'^\s*import\s+"C"', "uses cgo"),
        (r"\bsyscall\.Mmap\b", "uses mmap"),
    ),
    "Java": rules(
        (r"\bProcessBuilder\b|Runtime\.getRuntime\(\)\.exec", "starts processes"),
        (r"\bnative\s+[\w<>\[\]]+\s+\w+\s*\(", "calls native code"),
        (r"\bjava\.lang\.reflect\b", "uses reflection"),
    ),
}
BLOCKERS["TypeScript"] = BLOCKERS["JavaScript"]


def manifest_dependencies(path):
    """Return the names of the third-party packages that a manifest declares."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.name == "package.json":
        data = json.loads(text)
        return sorted(data.get("dependencies", {}))
    if path.name == "requirements.txt":
        lines = (line.strip() for line in text.splitlines())
        return [re.split(r"[\s<>=!~;\[@]", line)[0] for line in lines if line[:1].isalnum()]
    if path.name == "go.mod":
        required = re.findall(r"^(?:require\s+|\t)([\w./~-]+)\s+v[\w.+-]+(.*)$", text, re.M)
        return [name for name, rest in required if "indirect" not in rest]
    if path.name == "Cargo.toml":
        names = []
        section = ""
        for line in text.splitlines():
            header = re.match(r"\s*\[([^\]]+)\]", line)
            if header:
                section = header.group(1).strip()
                table = re.search(r"(?:^|\.)dependencies\.([\w-]+)$", section)
                if table:
                    names.append(table.group(1))
                continue
            if re.search(r"\bpath\s*=", line):
                continue
            entry = re.match(r"\s*([\w-]+)\s*(?:\.\w+)?\s*=", line)
            if entry and re.search(r"(?:^|\.)dependencies$", section):
                names.append(entry.group(1))
        return names
    return []


def local_crate(path):
    """Return the package name that a Cargo.toml declares, if any."""
    text = path.read_text(encoding="utf-8", errors="replace")
    name = re.search(r'^\[package\][^\[]*?^name\s*=\s*"([^"]+)"', text, re.M)
    return name.group(1) if name else None


MANIFESTS = {"package.json", "requirements.txt", "go.mod", "Cargo.toml"}


def project_files(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED_DIRS and not d.startswith("bazel-"))
        for name in sorted(files):
            path = Path(folder) / name
            # A link may point outside the project.
            if not path.is_symlink() and path.is_file():
                yield path


def scan(root):
    report = {"files": [], "dependencies": [], "unread": []}
    local = set()
    for path in project_files(root):
        language = LANGUAGES.get(path.suffix)
        relative = path.relative_to(root).as_posix()
        if path.name not in MANIFESTS and not language and path.name != "build.rs":
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                report["unread"].append({"path": relative, "reason": "larger than 1 MB"})
                continue
            if path.name == "Cargo.toml":
                local.add(local_crate(path))
            if path.name in MANIFESTS:
                for name in manifest_dependencies(path):
                    report["dependencies"].append({"name": name, "manifest": relative})
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except (OSError, ValueError, AttributeError, TypeError, RecursionError) as error:
            report["unread"].append({"path": relative, "reason": str(error)})
            continue
        findings = []
        if path.name == "build.rs":
            findings.append({"line": 1, "reason": "build script"})
        for number, line in enumerate(lines, 1):
            if line.lstrip().startswith(("//", "*", "/*")) or (
                language == "Python" and line.lstrip().startswith("#")
            ):
                continue
            for pattern, reason in BLOCKERS.get(language, ()):
                if pattern.search(line):
                    findings.append({"line": number, "reason": reason})
        report["files"].append(
            {
                "path": relative,
                "language": language,
                "lines": len(lines),
                "checked": language in BLOCKERS,
                "findings": findings,
            }
        )
    # A crate of the same project is ported with it.
    report["dependencies"] = [
        d
        for d in report["dependencies"]
        if not (d["manifest"].endswith("Cargo.toml") and d["name"] in local)
    ]
    return report


def markdown(report):
    files = report["files"]
    total = sum(f["lines"] for f in files)
    out = ["# Rattle port scan", ""]
    out.append(f"{len(files)} source files, {total} lines.")
    out += ["", "| Language | Files | Lines | Files with findings |", "|---|---|---|---|"]
    for language in sorted({f["language"] for f in files}):
        group = [f for f in files if f["language"] == language]
        flagged = sum(1 for f in group if f["findings"])
        if not group[0]["checked"]:
            flagged = "not checked"
        out.append(f"| {language} | {len(group)} | {sum(f['lines'] for f in group)} | {flagged} |")
    out += ["", "## Possible blockers", ""]
    found = [(f["path"], x) for f in files for x in f["findings"]]
    out += [f"- `{path}:{x['line']}`: {x['reason']}" for path, x in found] or ["None recognized."]
    out += ["", "## Dependencies to port or drop", ""]
    out += [f"- {d['name']} (`{d['manifest']}`)" for d in report["dependencies"]] or ["None found."]
    clean = [f for f in files if f["checked"] and not f["findings"]]
    out += ["", "## Where to start", ""]
    out += [
        f"- `{f['path']}` ({f['lines']} lines)"
        for f in sorted(clean, key=lambda f: (f["lines"], f["path"]))[:10]
    ] or ["No checked file is free of findings."]
    if report["unread"]:
        out += ["", "## Not read", ""]
        out += [f"- `{u['path']}`: {u['reason']}" for u in report["unread"]]
    out += [
        "",
        "This is a text search: it also matches inside strings, and a file with no finding",
        "has not been shown to be portable.",
    ]
    # A file name may hold bytes that are not valid text.
    return "\n".join(out).encode("utf-8", "backslashreplace").decode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", default=".", help="project folder")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    options = parser.parse_args(argv)

    root = Path(options.folder)
    if not root.is_dir():
        print(f"error: {root} is not a folder", file=sys.stderr)
        return 2
    report = scan(root)
    if not report["files"]:
        print(f"error: no source files in {root}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if options.json else markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
