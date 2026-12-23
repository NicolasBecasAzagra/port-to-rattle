import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "skills" / "port-to-rattle-anything" / "scripts")
)

import audit
import compare


def python(code):
    return f"{shlex.quote(sys.executable)} -c {shlex.quote(code)}"


ECHO = python("import sys; sys.stdout.write(sys.stdin.read())")
UPPER = python("import sys; sys.stdout.write(sys.stdin.read().upper())")
FAIL = python("import sys; sys.stdout.write(sys.stdin.read()); sys.exit(3)")
NOISY = python("import sys; d = sys.stdin.read(); sys.stdout.write(d); sys.stderr.write('x')")
SLEEP = python("import time; time.sleep(5)")


class CompareTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cases = Path(folder.name) / "cases.jsonl"
        self.write({"name": "greeting", "stdin": "hello"})

    def write(self, *cases):
        self.cases.write_text("".join(json.dumps(case) + "\n" for case in cases))

    def compare(self, original, port, *extra):
        output = io.StringIO()
        argv = ["--original", original, "--port", port, "--cases", str(self.cases), *extra]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            return compare.main(argv), output.getvalue()

    def test_same_behavior_passes(self):
        code, output = self.compare(ECHO, ECHO)
        self.assertEqual(code, 0)
        self.assertIn("1/1 cases match", output)

    def test_different_output_fails(self):
        code, output = self.compare(ECHO, UPPER)
        self.assertEqual(code, 1)
        self.assertIn("DIFF greeting", output)

    def test_different_exit_code_fails(self):
        code, output = self.compare(ECHO, FAIL)
        self.assertEqual(code, 1)
        self.assertIn("exit code: 0 != 3", output)

    def test_stderr_is_compared_only_on_request(self):
        self.assertEqual(self.compare(ECHO, NOISY)[0], 0)
        self.assertEqual(self.compare(ECHO, NOISY, "--stderr")[0], 1)

    def test_binary_input_and_arguments(self):
        self.write({"args": ["a b"], "stdin_b64": "AP8="})
        command = python(
            "import sys; sys.stdout.buffer.write(sys.argv[1].encode() + sys.stdin.buffer.read())"
        )
        self.assertEqual(self.compare(command, command)[0], 0)

    def test_port_timeout_is_a_difference(self):
        code, output = self.compare(ECHO, SLEEP, "--timeout", "1")
        self.assertEqual(code, 1)
        self.assertIn("port timed out", output)

    def test_original_timeout_is_an_error(self):
        self.assertEqual(self.compare(SLEEP, ECHO, "--timeout", "1")[0], 2)

    def test_missing_program_is_an_error(self):
        self.assertEqual(self.compare(ECHO, "no-such-program-here")[0], 2)

    def test_fail_fast_stops_at_the_first_difference(self):
        self.write({"stdin": "a"}, {"stdin": "b"})
        code, output = self.compare(ECHO, UPPER, "--fail-fast")
        self.assertEqual(code, 1)
        self.assertIn("0/1 cases match", output)

    def test_no_cases_is_an_error(self):
        self.cases.write_text("\n")
        self.assertEqual(self.compare(ECHO, ECHO)[0], 2)

    def test_bad_case_is_an_error(self):
        for line in ("not json", "[1]", '{"args": "x"}', '{"stdin_b64": "!"}'):
            with self.subTest(line=line):
                self.cases.write_text(line + "\n")
                self.assertEqual(self.compare(ECHO, ECHO)[0], 2)

    def test_unusable_cases_are_errors_not_differences(self):
        for content in (b"\xff\n", b'{"args": ["a\\u0000b"]}\n'):
            with self.subTest(content=content):
                self.cases.write_bytes(content)
                self.assertEqual(self.compare(ECHO, ECHO)[0], 2)


class FilesAndShrinkTest(unittest.TestCase):
    setUp = CompareTest.setUp
    write = CompareTest.write
    compare = CompareTest.compare

    def writer(self, text):
        return python(f"open('out.txt', 'w').write(open('in.txt').read() + {text!r})")

    def test_files_written_are_compared(self):
        self.write({"files": {"in.txt": "a"}})
        self.assertEqual(self.compare(self.writer("!"), self.writer("!"))[0], 0)
        code, output = self.compare(self.writer("!"), self.writer("?"))
        self.assertEqual(code, 1)
        self.assertIn("file out.txt: b'a!' != b'a?'", output)

    def test_an_extra_file_is_a_difference(self):
        self.write({"args": []})
        port = python("open('extra', 'w').close()")
        self.assertEqual(self.compare(python("pass"), port)[0], 0)
        self.assertEqual(self.compare(python("pass"), port, "--files")[0], 1)

    def test_a_script_path_still_works_in_the_case_folder(self):
        script = self.cases.parent / "echo.py"
        script.write_text("print(open('in.txt').read())")
        self.write({"files": {"in.txt": "a"}})
        command = f"{shlex.quote(sys.executable)} {shlex.quote(os.path.relpath(script))}"
        self.assertEqual(self.compare(command, command)[0], 0)

    def test_files_cannot_leave_the_folder(self):
        for name in ("../x", "/tmp/x", ""):
            with self.subTest(name=name):
                self.write({"files": {name: "a"}})
                self.assertEqual(self.compare(ECHO, ECHO)[0], 2)

    def test_a_failing_input_is_made_small(self):
        self.write({"stdin": "aaaaaaaaaaXaaaaaaaaaaaaaaaa"})
        port = python("import sys; d = sys.stdin.read(); sys.stdout.write(d.replace('X', 'Y'))")
        code, output = self.compare(ECHO, port, "--shrink")
        self.assertEqual(code, 1)
        self.assertIn('smallest found: {"args": [], "stdin": "X"}', output)


class AuditTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def audit(self, **files):
        for name, text in files.items():
            (self.root / name.replace("__", ".")).write_text(text)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            return audit.main([str(self.root)]), output.getvalue()

    def test_clean_project_passes(self):
        build = 'rattle_binary(name = "p")\n# proved = False in a comment\n'
        self.assertEqual(self.audit(BUILD__bazel=build)[0], 0)

    def test_every_shortcut_is_reported(self):
        code, output = self.audit(
            BUILD__bazel='proved = False,\nunproved = ["a"],\naxioms = ["Prim.Axiom.lem"],\n',
            lib__rt='extern "C" {}\n',
            build__sh="rattle build --unproved\n",
        )
        self.assertEqual(code, 1)
        self.assertIn("5 findings in 3 files", output)

    def test_other_ways_to_skip_proofs_are_reported(self):
        code, output = self.audit(
            BUILD__bazel='proved = select({"//x": False}),\nproved = 0,\nargs = ["--unproved"],\n',
            __bazelrc="build --unproved\n",
        )
        self.assertEqual(code, 1)
        self.assertIn("4 findings in 2 files", output)

    def test_nothing_to_read_is_an_error(self):
        self.assertEqual(self.audit(notes__txt="proved = False")[0], 2)


if __name__ == "__main__":
    unittest.main()
