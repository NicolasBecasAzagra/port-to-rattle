import contextlib
import io
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "skills" / "port-to-rattle-anything" / "scripts")
)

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


class RustLexingTest(unittest.TestCase):
    def changed_lines(self, text):
        return [line for line, *_ in mutate.mutants(text, ".rt")]

    def test_spec_blocks_are_kept(self):
        text = "fn f()\n    spec { λ run. total_if (a < b) }\n{\n    a < b\n}\n"
        self.assertEqual(self.changed_lines(text), [4])

    def test_raw_strings_do_not_flip_the_quotes(self):
        text = 'let a = r#"x " 1 < 2"#;\nlet b = br"\\";\nif c < d {}\nlet e = "f < g";\n'
        self.assertEqual(self.changed_lines(text), [3])

    def test_nested_block_comments_are_kept(self):
        text = "/* a /* b */ c < d */\nif e < f {}\n"
        self.assertEqual(self.changed_lines(text), [2])

    def test_lifetimes_are_not_character_literals(self):
        text = "fn f<'a>(x: &'a u8) -> bool { *x < 2 || '}' == 'b' }\n"
        self.assertEqual(
            [old for _, old, _, _ in mutate.mutants(text, ".rt")], ["<", "2", "||", "=="]
        )

    def test_a_variable_named_like_a_clause_is_not_a_clause(self):
        self.assertEqual(self.changed_lines("if always {\n    a < b\n}\n"), [2])


class Project(unittest.TestCase):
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


class MoreChangesTest(Project):
    def test_arithmetic_bit_operators_and_constants_are_changed(self):
        text = "a = x % 65521\nb = y << 16u32\nc += z * 3\n"
        changed = [(old, new) for _, old, new, _ in mutate.mutants(text, ".rt")]
        self.assertEqual(
            changed,
            [
                ("%", "/"),
                ("65521", "65522"),
                ("<<", ">>"),
                ("16", "17"),
                ("+=", "-="),
                ("*", "/"),
                ("3", "4"),
            ],
        )

    def test_a_sample_is_spread_over_the_file(self):
        self.assertEqual(mutate.spread(list(range(10)), 3), [0, 3, 6])
        self.assertEqual(mutate.spread([1, 2], 9), [1, 2])

    def test_build_and_check_are_counted_apart(self):
        build = f"{shlex.quote(sys.executable)} -B -c " + shlex.quote(
            f"import sys; sys.path.insert(0, {str(self.folder)!r}); from sign import sign; "
            "assert sign(5)"
        )
        code, output = self.run_check("assert sign(1) and not sign(0)", "--build", build)
        self.assertEqual(code, 0, output)
        self.assertIn("2/2 changes caught: 2 by the check", output)
        self.assertIn("[2/2]", output)


class MutateTest(Project):
    def test_a_weak_check_lets_changes_survive(self):
        code, output = self.run_check("assert sign(5)")
        self.assertEqual(code, 1)
        self.assertIn("> -> >=", output)

    def test_a_strong_check_catches_every_change(self):
        code, output = self.run_check("assert sign(1) and not sign(0)")
        self.assertEqual(code, 0, output)
        self.assertIn("2/2 changes caught", output)

    def test_a_check_that_fails_before_any_change_is_an_error(self):
        code, output = self.run_check("assert False, 'why it failed'")
        self.assertEqual(code, 2)
        self.assertIn("why it failed", output)

    def test_a_hanging_check_counts_as_caught(self):
        check = "import time\nif not (sign(1) and not sign(0)): time.sleep(30)"
        command = f"; exec({check!r})"
        self.assertEqual(self.run_check(command.lstrip("; "), "--timeout", "3")[0], 0)

    def test_a_leftover_backup_stops_the_run(self):
        (self.folder / "sign.py.orig").write_text("x")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main([str(self.source), "--", "true"]), 2)


class SafetyTest(Project):
    def test_a_closed_terminal_restores_the_file(self):
        script = Path(mutate.__file__)
        check = (
            f"import time, sys; sys.path.insert(0, {str(self.folder)!r}); from sign import sign\n"
        )
        started = str(self.folder / "started")
        check += f"if not sign(1) or sign(0): open({started!r}, 'w').close(); time.sleep(30)"
        process = subprocess.Popen(
            [
                sys.executable,
                str(script),
                str(self.source),
                "--",
                sys.executable,
                "-B",
                "-c",
                check,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(process.kill)
        for _ in range(200):
            if (self.folder / "started").exists():
                break
            time.sleep(0.05)
        process.send_signal(signal.SIGHUP)
        self.assertEqual(process.wait(timeout=10), 2)
        self.assertEqual(self.source.read_bytes(), self.text.encode())

    def test_a_dangling_backup_link_is_not_written_through(self):
        target = self.folder / "elsewhere"
        (self.folder / "sign.py.orig").symlink_to(target)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main([str(self.source), "--", "true"]), 2)
        self.assertFalse(target.exists())

    def test_children_of_the_check_are_killed(self):
        marker = self.folder / "late"
        mutate.passes(["sh", "-c", f"(sleep 1; touch '{marker}') &"], 10)
        time.sleep(1.5)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
