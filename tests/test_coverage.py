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

import coverage

PORT = """#[total]
pub fn proved(x: u8) -> u8
    requires { x < 9 }
    ensures { result ≡ x }
{
    x
}

#[total]
pub fn calm(x: [u8; 4]) -> u8 {
    x[0]
}

fn bare() {
    let s = "fn fake() {}";
}

fn only_requires(x: u8)
    requires { x < 9 }
{
}

trait T {
    fn declared(&self) -> u8;
}

#[test]
fn a_test() {}
"""


class CoverageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def levels(self, text, name="lib.rt"):
        (self.root / name).write_text(text)
        return {f["function"]: f["level"] for f in coverage.survey(self.root)}

    def run_main(self, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            return coverage.main([str(self.root), *argv]), output.getvalue()

    def test_each_function_gets_its_level(self):
        self.assertEqual(
            self.levels(PORT),
            {"proved": "contract", "calm": "total", "bare": "none", "only_requires": "none"},
        )

    def test_a_crate_wide_promise_applies_unless_opted_out(self):
        text = "#![total]\nfn a() {}\n#[partial]\nfn b() {}\n"
        self.assertEqual(self.levels(text), {"a": "total", "b": "none"})

    def test_a_dialect_file_has_no_contracts(self):
        self.assertEqual(self.levels("#[total]\nfn a() {}\n", "lib.rs"), {"a": "none"})

    def test_minimum_share_fails_the_run(self):
        self.levels(PORT)
        self.assertEqual(self.run_main("--min-contract", "1")[0], 0)
        self.assertEqual(self.run_main("--min-contract", "99")[0], 1)
        code, output = self.run_main("--json")
        self.assertEqual(code, 0)
        self.assertGreater(json.loads(output)["contract_share"], 0)

    def test_nothing_to_read_is_an_error(self):
        self.assertEqual(self.run_main()[0], 2)


if __name__ == "__main__":
    unittest.main()
