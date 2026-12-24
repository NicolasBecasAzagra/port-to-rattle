"""Find which project files each file needs, and order them for porting.

Only imports that name a file of the project are followed: Rust `mod` and `use crate::`, Python
imports, relative JavaScript and TypeScript imports, C and C++ quoted includes, Go packages of the
project's own modules and Java classes.
"""

import posixpath
import re

SCRIPT_ENDINGS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
RESOLVED = {"Rust", "Python", "JavaScript", "TypeScript", "C", "C++", "Go", "Java"}

RUST_MOD = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", re.M)
RUST_USE = re.compile(r"\bcrate::(\w+)(?:::(\w+))?(?:::(\w+))?")
PY_IMPORT = re.compile(r"^\s*import\s+([\w.]+(?:\s*,\s*[\w.]+)*)", re.M)
PY_FROM = re.compile(r"^\s*from\s+(\.*)([\w.]*)\s+import\s+\(?([\w, \t]*)", re.M)
JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\brequire\s*\(\s*|\bimport\s*\(?\s*)['"](\.[^'"]*)['"]""")
C_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.M)


GO_IMPORT = re.compile(r'^\s*(?:import\s+)?(?:[\w.]+\s+)?"([^"\s]+)"\s*$', re.M)
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+(?:\.\*)?)\s*;", re.M)


def join(*parts):
    path = posixpath.normpath(posixpath.join("", *[p for p in parts if p]))
    return "" if path == "." else path


def parents(path):
    """Yield the folders of path, nearest first, ending with the project's root."""
    folder = posixpath.dirname(path)
    while folder:
        yield folder
        folder = posixpath.dirname(folder)
    yield ""


def rust_targets(path, text, files):
    folder, name = posixpath.split(path)
    stem = name.removesuffix(".rs")
    child = folder if stem in {"lib", "main", "mod"} else join(folder, stem)
    for module in RUST_MOD.findall(text):
        yield from (join(child, f"{module}.rs"), join(child, module, "mod.rs"))
    roots = (f for f in parents(path) if join(f, "lib.rs") in files or join(f, "main.rs") in files)
    root = next(roots, folder)
    for segments in RUST_USE.findall(text):
        # The longest path that is a file is the module; what follows is an item of it.
        used = [s for s in segments if s]
        for size in range(len(used), 0, -1):
            found = [
                c
                for c in (join(root, *used[:size]) + ".rs", join(root, *used[:size], "mod.rs"))
                if c in files
            ]
            if found:
                yield from found
                break


def python_targets(path, text, files):
    def module(base, dotted):
        target = join(base, *dotted.split("."))
        return [c for c in (f"{target}.py", join(target, "__init__.py")) if c in files]

    def lookup(dotted):
        for base in [posixpath.dirname(path), "", "src"]:
            found = module(base, dotted)
            if found:
                return found
        return []

    for group in PY_IMPORT.findall(text):
        for dotted in group.split(","):
            yield from lookup(dotted.strip())
    for dots, dotted, names in PY_FROM.findall(text):
        wanted = [n.split()[0] for n in names.split(",") if n.strip()]
        if dots:
            base = posixpath.dirname(path)
            for _ in dots[1:]:
                base = posixpath.dirname(base)
            yield from module(base, dotted) if dotted else module(base, "__init__")
            for name in wanted:
                yield from module(base, f"{dotted}.{name}".lstrip("."))
        else:
            yield from lookup(dotted)
            for name in wanted:
                yield from lookup(f"{dotted}.{name}")


def script_targets(path, text, files):
    for wanted in JS_IMPORT.findall(text):
        target = join(posixpath.dirname(path), wanted)
        # TypeScript sources are imported under the name of the file that they compile to.
        stem = re.sub(r"\.[mc]?jsx?$", "", target)
        candidates = [target]
        candidates += [stem + ending for ending in SCRIPT_ENDINGS]
        candidates += [join(target, "index" + ending) for ending in SCRIPT_ENDINGS]
        yield from next(([c] for c in candidates if c in files), [])


def c_targets(path, text, files):
    for wanted in C_INCLUDE.findall(text):
        candidates = [join(posixpath.dirname(path), wanted), join(wanted), join("include", wanted)]
        header = next((c for c in candidates if c in files), None)
        if header:
            yield header
            # Using a header means using the code that implements it.
            stem = posixpath.splitext(header)[0]
            yield from (stem + ending for ending in (".c", ".cc", ".cpp"))


def go_package(folder, files):
    """Return the files that make up the package in folder."""
    return [
        f
        for f in files
        if f.endswith(".go") and not f.endswith("_test.go") and posixpath.dirname(f) == folder
    ]


def go_targets(path, text, files, modules):
    # The files of a package see each other without imports.
    yield from go_package(posixpath.dirname(path), files)
    for wanted in GO_IMPORT.findall(text):
        for root, module in modules.items():
            if wanted == module or wanted.startswith(module + "/"):
                yield from go_package(join(root, wanted[len(module) :].lstrip("/")), files)


def java_targets(path, text, files):
    sources = [f for f in files if f.endswith(".java")]
    for wanted in JAVA_IMPORT.findall(text):
        parts = wanted.split(".")
        if parts[-1] == "*":
            folder = "/".join(parts[:-1])
            yield from (f for f in sources if f"/{posixpath.dirname(f)}".endswith(f"/{folder}"))
            continue
        # A static import names a member after the class.
        for end in (len(parts), len(parts) - 1):
            name = "/".join(parts[:end]) + ".java"
            found = [f for f in sources if f"/{f}".endswith(f"/{name}")]
            if found:
                yield from found
                break
    # A class of the same package needs no import.
    for other in sources:
        name = posixpath.splitext(posixpath.basename(other))[0]
        near = posixpath.dirname(other) == posixpath.dirname(path)
        if near and re.search(rf"\b{re.escape(name)}\b", text):
            yield other


FINDERS = {
    "Rust": rust_targets,
    "Python": python_targets,
    "JavaScript": script_targets,
    "TypeScript": script_targets,
    "C": c_targets,
    "C++": c_targets,
    "Java": java_targets,
}


def dependencies(sources, modules=()):
    """sources maps a path to (language, text without comments). Return path -> needed paths.

    modules maps the folder of each go.mod to the module path that it declares.
    """
    files = set(sources)
    graph = {}
    for path, (language, text) in sources.items():
        finder = FINDERS.get(language)
        if language == "Go":
            found = go_targets(path, text, files, dict(modules))
        else:
            found = finder(path, text, files) if finder else ()
        graph[path] = sorted({t for t in found if t in files and t != path})
    return graph


def groups(graph):
    """Return the files in porting order, grouping those that need each other.

    Tarjan's algorithm, without recursion: each group comes after every group that it needs.
    """
    index, low, stack, on_stack, ordered = {}, {}, [], set(), []
    for start in sorted(graph):
        if start in index:
            continue
        work = [(start, iter(graph[start]))]
        index[start] = low[start] = len(index)
        stack.append(start)
        on_stack.add(start)
        while work:
            node, needed = work[-1]
            for target in needed:
                if target not in index:
                    index[target] = low[target] = len(index)
                    stack.append(target)
                    on_stack.add(target)
                    work.append((target, iter(graph[target])))
                    break
                if target in on_stack:
                    low[node] = min(low[node], index[target])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    group = []
                    while not group or group[-1] != node:
                        group.append(stack.pop())
                        on_stack.discard(group[-1])
                    ordered.append(sorted(group))
    return ordered
