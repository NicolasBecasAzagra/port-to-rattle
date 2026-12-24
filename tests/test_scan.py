import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "skills" / "port-to-rattle-anything" / "scripts")
)

import scan


class ScanTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_scan(self, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = scan.main([str(self.root), *argv])
        return code, output.getvalue()

    def reasons(self):
        report = scan.scan(self.root)
        return {(f["path"], x["line"], x["reason"]) for f in report["files"] for x in f["findings"]}

    def test_blockers_are_reported_with_their_line(self):
        self.write("src/main.rs", 'fn main() {\n    Command::new("ls");\n}\n')
        self.write("tool.py", "import subprocess\n")
        self.write("web.ts", "window.alert(1)\n")
        self.assertEqual(
            self.reasons(),
            {
                ("src/main.rs", 2, "starts processes"),
                ("tool.py", 1, "starts processes"),
                ("web.ts", 1, "needs a browser"),
            },
        )

    def test_comments_are_ignored(self):
        self.write("a.rs", "// static mut X\nfn a() {}\n")
        self.write("b.py", "# import subprocess\n")
        self.assertEqual(self.reasons(), set())

    def test_dependencies_come_from_manifests(self):
        self.write(
            "Cargo.toml",
            '[package]\nname = "p"\n[dependencies]\nserde = "1"\nlog.workspace = true\n'
            '[dependencies.tokio]\nversion = "1"\n[features]\nextra = []\n',
        )
        self.write("web/package.json", '{"dependencies": {"react": "1"}}')
        self.write("requirements.txt", "# pinned\nrequests>=2\n-r other.txt\n")
        self.write("go.mod", "require (\n\ta.com/x v1.0.0\n\tb.com/y v1.0.0 // indirect\n)\n")
        self.write("main.go", "package main\n")
        names = {d["name"] for d in scan.scan(self.root)["dependencies"]}
        self.assertEqual(names, {"serde", "log", "tokio", "react", "requests", "a.com/x"})

    def statuses(self):
        report = scan.scan(self.root)
        ordered = sorted(report["files"], key=lambda f: f["order"])
        return [(f["path"], f["status"]) for f in ordered], report

    def test_a_file_waits_for_the_blocked_file_that_it_needs(self):
        self.write("app.py", "import store\n")
        self.write("store.py", "from tool import run\n")
        self.write("tool.py", "import subprocess\ndef run():\n    pass\n")
        self.write("pure.py", "x = 1\n")
        order, report = self.statuses()
        self.assertEqual(
            order,
            [
                ("tool.py", "blocked"),
                ("store.py", "waits"),
                ("app.py", "waits"),
                ("pure.py", "ready"),
            ],
        )
        tool = next(f for f in report["files"] if f["path"] == "tool.py")
        self.assertEqual(tool["holds_back"], 2)

    def test_imports_are_followed_in_each_language(self):
        self.write("src/main.rs", "mod a;\nfn main() {}\n")
        self.write("src/a.rs", "use crate::b::Thing;\n")
        self.write("src/b.rs", "pub struct Thing;\n")
        self.write("web/app.ts", "import { x } from './lib.js'\n")
        self.write("web/lib.ts", "export const x = 1\n")
        self.write("c/main.c", '#include "util.h"\n')
        self.write("c/util.h", "int f(void);\n")
        self.write("c/util.c", '#include "util.h"\n')
        self.write("pkg/a.py", "from . import b\n")
        self.write("pkg/b.py", "y = 1\n")
        needs = {f["path"]: f["needs"] for f in scan.scan(self.root)["files"]}
        self.assertEqual(needs["src/main.rs"], ["src/a.rs"])
        self.assertEqual(needs["src/a.rs"], ["src/b.rs"])
        self.assertEqual(needs["web/app.ts"], ["web/lib.ts"])
        self.assertEqual(needs["c/main.c"], ["c/util.c", "c/util.h"])
        self.assertEqual(needs["pkg/a.py"], ["pkg/b.py"])

    def test_go_packages_and_java_classes_are_followed(self):
        self.write("go.mod", "module example.com/app\n")
        self.write("main.go", 'package main\nimport (\n\t"fmt"\n\tu "example.com/app/util"\n)\n')
        self.write("util/a.go", "package util\n")
        self.write("util/b.go", "package util\n")
        self.write("util/a_test.go", "package util\n")
        self.write("src/x/Main.java", "package x;\nimport y.Tool;\nclass Main { Near n; }\n")
        self.write("src/x/Near.java", "package x;\nclass Near {}\n")
        self.write("src/y/Tool.java", "package y;\npublic class Tool {}\n")
        needs = {f["path"]: f["needs"] for f in scan.scan(self.root)["files"]}
        self.assertEqual(needs["main.go"], ["util/a.go", "util/b.go"])
        self.assertEqual(needs["util/a.go"], ["util/b.go"])
        self.assertEqual(needs["util/a_test.go"], ["util/a.go", "util/b.go"])
        self.assertEqual(needs["src/x/Main.java"], ["src/x/Near.java", "src/y/Tool.java"])

    def test_a_go_package_at_the_root_is_followed(self):
        self.write("go.mod", "module example.com/app\n")
        self.write("lib.go", "package app\n")
        self.write("lib_test.go", 'package app_test\nimport "example.com/app"\n')
        needs = {f["path"]: f["needs"] for f in scan.scan(self.root)["files"]}
        self.assertEqual(needs["lib_test.go"], ["lib.go"])

    def test_files_that_need_each_other_share_their_blockers(self):
        self.write("a.py", "import b\n")
        self.write("b.py", "import a\nimport mmap\n")
        order, _ = self.statuses()
        self.assertEqual(sorted(order), [("a.py", "waits"), ("b.py", "blocked")])

    def test_literals_and_comments_are_not_blockers(self):
        self.write("a.py", 'x = "subprocess"\n"""\nimport mmap\n"""\n')
        self.write("b.rs", 'let s = "static mut"; /* process::Command\n mmap */\n')
        self.write("c.ts", "const s = `window.alert`\n")
        self.assertEqual(self.reasons(), set())

    def test_rules_that_read_literals_still_match(self):
        self.write("a.rs", 'extern "C" {}\n')
        self.write("b.js", "const cp = require('node:child_process')\n")
        self.write("c.go", 'import "os/exec"\n')
        self.assertEqual({path for path, *_ in self.reasons()}, {"a.rs", "b.js", "c.go"})

    def test_a_long_chain_does_not_exhaust_the_stack(self):
        for i in range(1500):
            self.write(f"m{i}.py", f"import m{i + 1}\n")
        self.assertEqual(len(self.statuses()[0]), 1500)

    def test_crates_of_the_project_are_not_dependencies(self):
        self.write(
            "Cargo.toml",
            '[workspace.dependencies]\ncore = { path = "core" }\nlibc = "0.2"\n',
        )
        self.write("core/Cargo.toml", '[package]\nname = "core"\n')
        self.write(
            "app/Cargo.toml", '[package]\nname = "app"\n[dependencies]\ncore.workspace = true\n'
        )
        self.write("app/src/main.rs", "fn main() {}\n")
        self.assertEqual([d["name"] for d in scan.scan(self.root)["dependencies"]], ["libc"])

    def test_optional_dependencies_are_left_out(self):
        self.write("Cargo.toml", '[dependencies]\ncore = { version = "1", optional = true }\n')
        self.write("src/lib.rs", "fn a() {}\n")
        self.assertEqual(scan.scan(self.root)["dependencies"], [])

    def test_installed_and_generated_folders_are_skipped(self):
        self.write("node_modules/x/index.js", "require('child_process')\n")
        self.write(".claude/skills/s/tool.py", "import subprocess\n")
        self.write("main.py", "print(1)\n")
        paths = [f["path"] for f in scan.scan(self.root)["files"]]
        self.assertEqual(paths, ["main.py"])

    def test_links_are_not_followed(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = Path(outside.name) / "secret.py"
        target.write_text("import subprocess\n")
        (self.root / "link.py").symlink_to(target)
        self.write("main.py", "print(1)\n")
        self.assertEqual([f["path"] for f in scan.scan(self.root)["files"]], ["main.py"])

    def test_a_broken_manifest_is_listed_as_not_read(self):
        self.write("package.json", "{")
        self.write("main.js", "let a = 1\n")
        report = scan.scan(self.root)
        self.assertEqual(report["unread"][0]["path"], "package.json")

    def test_a_hostile_manifest_is_listed_as_not_read(self):
        self.write("package.json", "[" * 200_000)
        self.write("main.js", "let a = 1\n")
        self.assertEqual(scan.scan(self.root)["unread"][0]["path"], "package.json")

    def test_an_unprintable_file_name_does_not_break_the_report(self):
        self.write("main.py", "print(1)\n")
        report = scan.scan(self.root)
        report["files"][0]["path"] = "bad\udcff.py"
        scan.markdown(report).encode("utf-8")

    def test_a_language_without_import_following_says_so(self):
        self.write("App.swift", "let a = 1\n")
        code, output = self.run_scan()
        self.assertEqual(code, 0)
        self.assertIn("| Swift | 1 | 1 | 0 |", output)
        self.assertIn("Imports are not followed in: Swift.", output)

    def test_json_output(self):
        self.write("main.py", "print(1)\n")
        code, output = self.run_scan("--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["files"][0]["language"], "Python")

    def test_a_folder_without_sources_is_an_error(self):
        self.write("notes.txt", "hello\n")
        self.assertEqual(self.run_scan()[0], 2)


if __name__ == "__main__":
    unittest.main()
