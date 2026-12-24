---
name: port-to-rattle-anything
description: Port an existing program or library (Rust, C, C++, Python, TypeScript, Go and others) to Anthropic's Rattle language, check that the port behaves like the original, and prove its contracts. Use when the user asks to port, migrate, rewrite or translate code to Rattle, or asks whether a project can be ported to Rattle.
license: MIT
---

# Port to Rattle

A port has two separate claims. Keep them apart in everything you report:

- **Behavior**: the port does what the original does. Only comparison runs can support this.
- **Proof**: the port meets the contracts that are written in it. Only a proved Rattle build can support this.

Neither implies the other. A proof says nothing about the original, and Rattle's front end is
trusted and has bugs that silently miscompile some programs, so test behavior even after a proof.

To write `.rt` code and close proof goals, use the `rattle` and `antt` skills that ship in
`anthropics/rattle` under `skills/`. Read `rattle/docs/GUIDE.md` there before writing code. This
skill covers the porting around them and does not repeat the language.

Rattle is a young research preview. Check anything here against the checkout in use, and trust the
checkout when they disagree.

## Rules

1. Never edit or delete the original. It is the reference for every comparison.
2. Never make a build pass by weakening an `ensures`, strengthening a `requires`, or adding
   `proved = False`, `unproved` or `axioms`, unless the user asks for it.
3. Keep the original's bugs, list them, and ask before fixing any.
4. Do not say "equivalent" or "verified" without the run that shows it. Name the inputs that were
   compared and the functions that have contracts.
5. Unproved builds can corrupt memory. Run them only in a disposable sandbox.

## 1. Check that it can be done

Run every script from the project's root. Set `SKILL` to the folder that holds this file:

```sh
SKILL=.claude/skills/port-to-rattle-anything   # adjust to where this file is
python3 "$SKILL/scripts/scan.py" .
```

It lists recognized blockers and third-party dependencies, says which files can be ported now and
which wait for a blocked one, gives the porting order and what to unblock first. It is a text
search: confirm each finding by reading the line, and read the code it did not flag too.

Then read [references/scope.md](references/scope.md) and check the project against it **before writing
any code**. Report blockers to the user with file and line. Stop if a blocker has no way around it
and let the user choose a smaller scope.

Then check the toolchain. Rattle runs on x86-64 Linux with AVX2 only:

```sh
uname -sm; grep -q -w avx2 /proc/cpuinfo && echo "avx2: yes" || echo "avx2: no"
command -v bazel || echo "bazel: missing"
test -x "${RATTLE_REPO:?set it to your anthropics/rattle checkout}/rattle/build/rattle" \
  && echo "compiler: built" || echo "compiler: missing"
```

The quickest toolchain is the container image, which needs Docker on x86-64 with AVX2 and 16 GiB.
It holds an unofficial build of the compiler; say so to the user before using it:

```sh
docker run --rm -it -v "$PWD:/work" ghcr.io/nicolasbecasazagra/port-to-rattle-anything/toolchain:3237c14
```

Inside, `$RATTLE_REPO` is set and the standard library is already proved. Building the compiler
yourself takes hours: 4 to 6 on 12 cores with 32 GiB of memory, and 18 on 6 cores
with 11 GiB and 32 GiB of swap. Tell the user before starting. The first build of any program also
proves the standard library, which can take half an hour.

**With the toolchain on another machine**, copy this skill's `scripts` folder and the cases there, and
run comparisons and mutations there.

**Without a toolchain**, say so. You may still plan and write leaf modules, but skip the comparison
and the proofs of the port, and report it as **unbuilt**.

## 2. Record the behavior

Before porting, write cases as JSON Lines, one per line:

```json
{"name": "empty input", "args": [], "stdin": ""}
```

Generate them from a description of the inputs, which covers edge values first:

```sh
echo '{"stdin": {"type": "ints", "min": -1000, "max": 1000, "max_len": 8}}' > spec.json
python3 "$SKILL/scripts/cases.py" spec.json > cases.jsonl
```

The script's header lists the input types. **It only makes well-formed input**, so add malformed
cases by hand, for example:

```json
{"name": "letters", "stdin": "abc"}
{"name": "decimal", "stdin": "1.5"}
{"name": "plus sign", "stdin": "+5"}
{"name": "underscore", "stdin": "1_000"}
{"name": "non-ASCII digits", "stdin": "١٢"}
{"name": "invalid UTF-8", "stdin_b64": "/w=="}
```

Also add cases at the sizes where the code changes behavior, such as a block size and one more
(`sizes` in the specification), and give `alphabet` to text that must be mostly valid.

`stdin_b64` takes binary input instead of `stdin`. Cover empty input, limits of every integer
type, overflow, non-ASCII text, malformed input and every error path. Run the original's own
tests too and record the result.

For a library, write a small driver on each side that reads a case and prints the result.

## 3. Plan and get approval

List the modules, leaves first, with what each needs and which contracts it could get. Show the
plan and wait for the user's approval.

## 4. Port one module at a time

- From Rust: read [references/from-rust.md](references/from-rust.md).
- From any other language: read [references/from-other-languages.md](references/from-other-languages.md).

Keep the port out of the original's folders. The simplest place to build it is inside the Rattle
checkout, which needs no Bazel setup of its own:

```text
$RATTLE_REPO/rattle/ports/NAME/
  BUILD.bazel
  src/main.rt        # or src/lib.rt
```

```python
load("//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name="NAME",
    deps=["//library/std"],
)
```

Build with `bazel build //ports/NAME:NAME` from `$RATTLE_REPO/rattle`. While working, `bazel run
//ports/NAME:NAME.dev` rechecks only what changed. In `specs/`, import `List`, `[]` and `◌∷◌` from
`RattleGenerated.Prelude`. To keep the port in another
Bazel module, start from `rattle/tests/outside` and note that Bazel reads the Rust toolchain
settings from the root module only, so copy them from `rattle/MODULE.bazel` and `rattle/.bazelrc`.

Translate faithfully, keeping names and structure. Get each module building and matching before
starting the next one.

## 5. Compare

```sh
python3 "$SKILL/scripts/compare.py" --cases cases.jsonl --stderr \
  --original "python3 original.py" \
  --port "$RATTLE_REPO/rattle/bazel-bin/ports/NAME/NAME"
```

It compares standard output and the exit code, standard error with `--stderr`, and the files each
side writes with `--files`. Drop `--stderr` only if the user agrees that messages may differ. Give a case input files with `"files": {"in.txt": "..."}`. Add
`--shrink` to get the smallest input that still differs, and debug from that. It does not compare
network traffic or timing, nor files written outside the case's folder.

When the cases all match, search around them. `fuzz.py` changes the inputs, keeps the ones that
make the original behave in a new way, and prints a small case for the first difference:

```sh
python3 "$SKILL/scripts/fuzz.py" --cases cases.jsonl --stderr --runs 5000 \
  --original "python3 original.py" --port "$RATTLE_REPO/rattle/bazel-bin/ports/NAME/NAME"
```

Fix the port on any difference, never the recorded behavior. A difference that cannot or should not
be reproduced needs the user's approval: move its case to `cases-known-diff.jsonl` and list it in
the report, so that the main cases pass. Then check that the cases can tell
right from wrong: `mutate.py` breaks the port one change at a time and runs a check on each.

```sh
python3 "$SKILL/scripts/mutate.py" path/to/main.rt --sample 40 --build 'BUILD' -- sh -c 'COMPARE'
```

`BUILD` builds the port and `COMPARE` runs the comparison with `--fail-fast`, both with paths that
work from the folder you run this in. The summary says how many changes each one caught. Each
change takes a full build, often minutes, so sample first and run long passes detached (`tmux`).
For every change that survives, add a case that catches it, or explain why it behaves the same (`<`
for `<=` in a minimum does).

## 6. Add contracts and prove

Read [references/proof-techniques.md](references/proof-techniques.md) before the first contract.

Add contracts one function at a time, starting where a bug would cost most. Keep input and output in
a small `main` and move parsing and logic into functions without them, which are far easier to prove
(see `examples/minmax` in this skill's repository). Contract what the
caller relies on, not a restatement of the body. A contract can be too weak and still prove, so
run `mutate.py` with the build alone as the check:

```sh
python3 "$SKILL/scripts/mutate.py" path/to/lib.rt -- bazel build //ports/NAME:NAME
```

A function without a contract lets every change through, so read the survivors by function. Where
the script finds nothing to change in a proved function, break it by hand.

A surviving change is something the contracts allow. Strengthen them, or say so in the report.
The script skips contract clauses, comments and literals, and restores the file.

List what the proofs say nothing about, and put it in the report:

```sh
python3 "$SKILL/scripts/coverage.py" "$RATTLE_REPO/rattle/ports/NAME"
```

Finish with a full `bazel build`, since `.dev` gives no verdict. Then compare again with the
proved binary, and audit for shortcuts:

```sh
python3 "$SKILL/scripts/audit.py" "$RATTLE_REPO/rattle/ports/NAME"
```

## 7. Report

Write the specification that `report.py` describes in its header, run it, and give the user the
report it writes. It records what ran, with checksums of the sources and cases:

```sh
python3 "$SKILL/scripts/report.py" port.json
```

Add in your own words what it cannot know:

| Item | Say |
|---|---|
| Build | Built and proved, built without proofs, or **unbuilt** |
| Behavior | Number of cases, what they cover, any differences |
| Proof | Functions with contracts and the clauses, `coverage.py`'s table, and whether the full build passed |
| Not covered | Functions without contracts, side effects not compared, cases not tried |
| Shortcuts | Output of `audit.py` |
| Preserved bugs | Each one with its location |
