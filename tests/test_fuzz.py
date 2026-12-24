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

import fuzz


def python(code):
    return f"{shlex.quote(sys.executable)} -S -c {shlex.quote(code)}"


ECHO = python("import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())")
# Wrong only for a tab that follows the header: reaching it takes a new input.
BUGGY = python(
    "import sys; d = sys.stdin.buffer.read(); "
    "sys.stdout.buffer.write(d.replace(b'\\t', b' ') if d.startswith(b'ab') else d)"
)


class FuzzTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cases = Path(folder.name) / "cases.jsonl"
        self.cases.write_text(json.dumps({"stdin": "ab"}) + "\n")

    def fuzz(self, port, *extra):
        output = io.StringIO()
        argv = ["--original", ECHO, "--port", port, "--cases", str(self.cases), *extra]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            return fuzz.main(argv), output.getvalue()

    def test_a_hidden_difference_is_found_and_made_small(self):
        code, output = self.fuzz(BUGGY, "--runs", "600")
        self.assertEqual(code, 1, output)
        self.assertIn('case: {"args": [], "stdin": "ab\\t"}', output)

    def test_equal_programs_pass(self):
        code, output = self.fuzz(ECHO, "--runs", "30")
        self.assertEqual(code, 0, output)
        self.assertIn("no difference in 30 runs", output)

    def test_the_same_seed_gives_the_same_search(self):
        self.assertEqual(
            self.fuzz(ECHO, "--runs", "40", "--seed", "3"),
            self.fuzz(ECHO, "--runs", "40", "--seed", "3"),
        )

    def test_a_missing_program_is_an_error(self):
        self.assertEqual(self.fuzz("no-such-program-here", "--runs", "5")[0], 2)


if __name__ == "__main__":
    unittest.main()
