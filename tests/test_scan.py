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

    def test_unchecked_languages_say_so(self):
        self.write("App.swift", "let a = 1\n")
        code, output = self.run_scan()
        self.assertEqual(code, 0)
        self.assertIn("| Swift | 1 | 1 | not checked |", output)
        self.assertIn("No checked file is free of findings.", output)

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
