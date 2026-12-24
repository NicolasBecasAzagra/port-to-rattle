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

import cases
import compare

U8 = {"type": "int", "min": 0, "max": 255}


class CasesTest(unittest.TestCase):
    def test_edges_of_integers_come_first(self):
        found = cases.generate({"args": [U8]}, 0, 0)
        self.assertEqual([c["args"][0] for c in found], ["0", "1", "254", "255", "127", "128"])

    def test_small_spaces_combine_every_edge(self):
        found = cases.generate({"args": [U8, U8]}, 0, 0)
        self.assertIn(["255", "255"], [c["args"] for c in found])

    def test_the_same_seed_gives_the_same_cases(self):
        spec = {"args": [U8], "stdin": {"type": "text", "max_len": 5}}
        self.assertEqual(cases.generate(spec, 100, 7), cases.generate(spec, 100, 7))
        self.assertNotEqual(cases.generate(spec, 100, 7), cases.generate(spec, 100, 8))

    def test_count_is_reached_without_repeats(self):
        found = cases.generate({"stdin": {"type": "ints", "min": -9, "max": 9}}, 300, 0)
        self.assertEqual(len(found), 300)
        self.assertEqual(len({c["stdin"] for c in found}), 300)

    def test_an_exhausted_space_stops(self):
        spec = {"args": [{"type": "choice", "values": ["a", "b"]}]}
        self.assertEqual(len(cases.generate(spec, 50, 0)), 2)

    def test_a_given_alphabet_and_sizes_are_used(self):
        spec = {"stdin": {"type": "text", "alphabet": "12", "max_len": 3, "sizes": [16]}}
        found = [c["stdin"] for c in cases.generate(spec, 40, 0)]
        self.assertIn("1212121212121212", found)
        self.assertEqual(set("".join(found)), {"1", "2"})

    def test_joined_fields_make_several_inputs_in_one(self):
        part = {"type": "text", "alphabet": "ab", "max_len": 2}
        spec = {"stdin": {"type": "join", "parts": [part, part], "sep": "\n"}}
        found = [c["stdin"] for c in cases.generate(spec, 30, 0)]
        self.assertTrue(all(c.count("\n") == 1 for c in found))
        self.assertIn("aa\n", found)

    def test_output_is_read_by_compare(self):
        with tempfile.TemporaryDirectory() as folder:
            spec = Path(folder) / "spec.json"
            spec.write_text(json.dumps({"stdin": {"type": "bytes", "max_len": 8}}))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(cases.main([str(spec), "--count", "20"]), 0)
            written = Path(folder) / "cases.jsonl"
            written.write_text(output.getvalue())
            self.assertEqual(len(compare.load_cases(written)), 20)

    def test_bad_specifications_are_errors(self):
        bad = [
            "[]",
            '{"other": 1}',
            '{"args": [{"type": "float"}]}',
            '{"args": [{"type": "int", "min": 2, "max": 1}]}',
            '{"args": [{"type": "bytes"}]}',
            '{"args": [{"type": "choice", "values": []}]}',
            '{"stdin": {"type": "text", "max_len": -1}}',
        ]
        with tempfile.TemporaryDirectory() as folder:
            spec = Path(folder) / "spec.json"
            for text in bad:
                with self.subTest(text=text):
                    spec.write_text(text)
                    with contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(cases.main([str(spec)]), 2)


if __name__ == "__main__":
    unittest.main()
