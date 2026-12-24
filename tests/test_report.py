import contextlib
import io
import json
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "skills" / "port-to-rattle-anything" / "scripts")
)

import report

PYTHON = shlex.quote(sys.executable)


class ReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "port").mkdir()
        (self.root / "port" / "lib.rt").write_text("fn a(x: u8) -> u8 {\n    x + 1\n}\n")
        (self.root / "cases.jsonl").write_text('{"stdin": "a"}\n')
        self.write_program("original.py", "print(input())")
        self.write_program("good", "print(input())")

    def write_program(self, name, body):
        path = self.root / name
        path.write_text(f"#!{sys.executable}\n{body}\n")
        path.chmod(0o755)

    def run_report(self, **changes):
        spec = {
            "project": "port",
            "cases": "cases.jsonl",
            "original": f"{PYTHON} original.py",
            "port": "good",
            "build": f'{PYTHON} -c "pass"',
        }
        spec.update(changes)
        spec = {key: value for key, value in spec.items() if value is not None}
        (self.root / "port.json").write_text(json.dumps(spec))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = report.main([str(self.root / "port.json")])
        written = self.root / "report.json"
        return code, json.loads(written.read_text()) if written.exists() else None

    def test_a_good_port_passes_and_records_what_ran(self):
        code, result = self.run_report()
        self.assertEqual((code, result["verdict"]), (0, "PASS"))
        self.assertEqual(result["cases"]["count"], 1)
        self.assertEqual(list(result["sources"]), ["lib.rt"])
        self.assertIn("1/1 cases match", result["steps"]["compare"]["output"])
        self.assertIn("# Port evidence: PASS", (self.root / "report.md").read_text())

    def test_a_different_port_fails(self):
        self.write_program("bad", "print('no')")
        code, result = self.run_report(port="bad")
        self.assertEqual((code, result["verdict"]), (1, "FAIL"))

    def test_a_failed_build_stops_before_comparing(self):
        code, result = self.run_report(build=f'{PYTHON} -c "raise SystemExit(3)"')
        self.assertEqual((code, result["verdict"]), (1, "FAIL"))
        self.assertNotIn("compare", result["steps"])

    def test_without_a_build_command_the_port_is_unbuilt(self):
        code, result = self.run_report(build=None)
        self.assertEqual((code, result["verdict"]), (1, "UNBUILT"))

    def test_surviving_mutants_are_listed(self):
        self.write_program("good", "print(input())")
        code, result = self.run_report(mutate={"file": "lib.rt"})
        self.assertEqual(code, 0)
        self.assertIn("SURVIVED", result["steps"]["mutate"]["output"])

    def test_a_missing_field_is_an_error(self):
        self.assertEqual(self.run_report(cases=None)[0], 2)


if __name__ == "__main__":
    unittest.main()
