import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "port-to-rattle" / "scripts"))

import mutate

RATTLE = """// a < b
pub fn max(x: u8, y: u8) -> u8
    ensures { result ≡ specs.larger x y }
    ensures low { (i : ℕ) → { i < 1 } }
{
    let s = "1 < 2";
    prove! { x + y < 512 };
    if x < y { y } else { x }
}
fn wrap<T: Drop>(v: Vec<T>) -> Vec<T> { v }
"""  # noqa: RUF001


class MaskTest(unittest.TestCase):
    def test_only_code_is_changed(self):
        changes = [(line, old, new) for line, old, new, _ in mutate.mutants(RATTLE, ".rt")]
        self.assertEqual(changes, [(8, "<", "<=")])

    def test_python_comments_and_strings_are_kept(self):
        text = '# a < b\nx = "1 + 1"\nif a == 0:\n    pass\n'
        changes = [(line, old, new) for line, old, new, _ in mutate.mutants(text, ".py")]
        self.assertEqual(changes, [(3, "==", "!="), (3, "0", "1")])


class MutateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.source = self.folder / "sign.py"
        self.text = "def sign(n):\r\n    return n > 0\r\n"
        self.source.write_bytes(self.text.encode())

    def run_check(self, assertion, *options):
        check = f"import sys; sys.path.insert(0, {str(self.folder)!r}); from sign import sign; "
        output = io.StringIO()
        command = [sys.executable, "-B", "-c", check + assertion]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = mutate.main([str(self.source), *options, "--", *command])
        self.assertEqual(self.source.read_bytes(), self.text.encode())
        self.assertFalse((self.folder / "sign.py.orig").exists())
        return code, output.getvalue()

    def test_a_weak_check_lets_changes_survive(self):
        code, output = self.run_check("assert sign(5)")
        self.assertEqual(code, 1)
        self.assertIn("> -> >=", output)

    def test_a_strong_check_catches_every_change(self):
        code, output = self.run_check("assert sign(1) and not sign(0)")
        self.assertEqual(code, 0, output)
        self.assertIn("2/2 changes caught", output)

    def test_a_check_that_fails_before_any_change_is_an_error(self):
        self.assertEqual(self.run_check("assert False")[0], 2)

    def test_a_hanging_check_counts_as_caught(self):
        check = "import time\nif not (sign(1) and not sign(0)): time.sleep(30)"
        command = f"; exec({check!r})"
        self.assertEqual(self.run_check(command.lstrip("; "), "--timeout", "3")[0], 0)

    def test_a_leftover_backup_stops_the_run(self):
        (self.folder / "sign.py.orig").write_text("x")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main([str(self.source), "--", "true"]), 2)


if __name__ == "__main__":
    unittest.main()
