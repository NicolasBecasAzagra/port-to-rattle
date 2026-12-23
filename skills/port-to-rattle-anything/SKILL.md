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

Start with the scanner, run from the project's root:

```sh
python3 <this skill's folder>/scripts/scan.py .
```

It lists recognized blockers and third-party dependencies, says which files can be ported now and
which wait for a blocked one, gives the porting order and what to unblock first. It is a text
search: confirm each finding by reading the line, and read the code it did not flag too.

Then read [references/scope.md](references/scope.md) and check the project against it **before writing
any code**. Report blockers to the user with file and line. Stop if a blocker has no way around it
and let the user choose a smaller scope.

Then check the toolchain. Rattle runs on x86-64 Linux with AVX2 only:

```sh
uname -sm && grep -o -m1 avx2 /proc/cpuinfo
ls "$RATTLE_REPO/rattle/build/rattle" && command -v bazel
```

`RATTLE_REPO` is the user's checkout of `anthropics/rattle`. If there is no toolchain, say so.
You may still plan the port and write code, but call all of it **unbuilt**.

## 2. Record the behavior

Before porting, write cases as JSON Lines, one per line:

```json
{"name": "empty input", "args": [], "stdin": ""}
```

Generate them from a description of the inputs, which covers edge values first:

```sh
echo '{"args": [{"type": "int", "min": 0, "max": 255}]}' > spec.json
python3 <this skill's folder>/scripts/cases.py spec.json > cases.jsonl
```

The script's header lists the input types. Add by hand the cases it cannot guess, such as each
error path. `stdin_b64` takes binary input instead of `stdin`. Cover empty input, limits of every integer
type, overflow, non-ASCII text, malformed input and every error path. Run the original's own
tests too and record the result.

For a library, write a small driver on each side that reads a case and prints the result.

## 3. Plan and get approval

List the modules, leaves first, with what each needs and which contracts it could get. Show the
plan and wait for the user's approval.

## 4. Port one module at a time

- From Rust: read [references/from-rust.md](references/from-rust.md).
- From any other language: read [references/from-other-languages.md](references/from-other-languages.md).

Translate faithfully, keeping names and structure. Get each module building and matching before
starting the next one.

## 5. Compare

```sh
python3 scripts/compare.py --cases cases.jsonl \
  --original "python3 original.py" \
  --port "bazel-bin/path/to/port"
```

It compares standard output and the exit code, standard error with `--stderr`, and the files each
side writes with `--files`. Give a case input files with `"files": {"in.txt": "..."}`. Add
`--shrink` to get the smallest input that still differs, and debug from that. It does not compare
network traffic or timing, nor files written outside the case's folder.

Fix the port on any difference, never the recorded behavior. Then check that the cases can tell
right from wrong: `mutate.py` breaks the port one change at a time and runs a check on each.

```sh
python3 <this skill's folder>/scripts/mutate.py path/to/lib.rt -- sh -c \
  'bazel build //pkg:port && python3 <skill>/scripts/compare.py --cases cases.jsonl \
   --original "python3 original.py" --port bazel-bin/pkg/port'
```

Add a case for every change that survives.

## 6. Add contracts and prove

Add contracts one function at a time, starting where a bug would cost most. Contract what the
caller relies on, not a restatement of the body. A contract can be too weak and still prove, so
run `mutate.py` with the build alone as the check:

```sh
python3 <this skill's folder>/scripts/mutate.py path/to/lib.rt -- bazel build //pkg:port
```

A surviving change is something the contracts allow. Strengthen them, or say so in the report.
The script skips contract clauses, comments and literals, and restores the file.

Finish with a full `bazel build`, since `.dev` gives no verdict. Then compare again with the
proved binary, and audit for shortcuts:

```sh
python3 scripts/audit.py path/to/port
```

## 7. Report

| Item | Say |
|---|---|
| Behavior | Number of cases, what they cover, any differences |
| Proof | Functions with contracts and the clauses, and whether the full build passed |
| Not covered | Functions without contracts, side effects not compared, cases not tried |
| Shortcuts | Output of `audit.py` |
| Preserved bugs | Each one with its location |
