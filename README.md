# port-to-rattle-anything

[![CI](https://github.com/NicolasBecasAzagra/port-to-rattle-anything/actions/workflows/ci.yml/badge.svg)](https://github.com/NicolasBecasAzagra/port-to-rattle-anything/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An agent skill for porting programs to [Rattle](https://github.com/anthropics/rattle), Anthropic's
Rust-like language with machine-checked proofs.

> Unofficial. Not affiliated with or endorsed by Anthropic.

## Status

Early (0.6.0). The scripts are tested, and small ports have been built, proved and compared on a real
toolchain at Rattle commit `3237c14`: see [`examples/minmax`](examples/minmax) and a
[field test on four public projects](docs/field-test.md) ([the ports](examples/field)), where full behavior was proved only in
part. Larger ports have not been tried. If you try one, please
[tell us what happened](https://github.com/NicolasBecasAzagra/port-to-rattle-anything/issues).

## Why

A proof shows that code meets its contracts. It does not show that the code does what the
original did, and Rattle's front end has
[known bugs that silently miscompile some programs](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md).
So the skill makes the agent check behavior and proof separately and report each one.

## What it does

1. Checks for blockers before writing code: platform, dependencies, missing language features.
2. Records how the original behaves.
3. Ports module by module, using Rattle's Rust dialect as the first step.
4. Compares the port with the original.
5. Adds contracts, proves them and audits for shortcuts.

## Install

In Claude Code:

```text
/plugin marketplace add NicolasBecasAzagra/port-to-rattle-anything
/plugin install port-to-rattle-anything@port-to-rattle-anything
```

To add it to one project only, run this from the project's root:

```sh
git clone --depth 1 https://github.com/NicolasBecasAzagra/port-to-rattle-anything /tmp/port-to-rattle-anything
mkdir -p .claude/skills
cp -R /tmp/port-to-rattle-anything/skills/port-to-rattle-anything .claude/skills/
```

For other agents, copy [`skills/port-to-rattle-anything`](skills/port-to-rattle-anything) into the agent's skills
folder.

Then ask, for example: `Port this project to Rattle`.

## Requirements

- Python 3.10 or newer for the scripts.
- To build and prove: x86-64 Linux with AVX2 and a built Rattle toolchain. See
  [Rattle's requirements](https://github.com/anthropics/rattle/blob/main/rattle/README.md#getting-started),
  which include hours of build time and 32 GiB of memory for a build from source. Our build took 18
  hours on 6 cores with 11 GiB of memory and 32 GiB of swap. It is done once. After it, the first
  example took 30 minutes to prove the standard library, and the port itself under a minute.
- To write proofs: the `rattle` and `antt` skills that ship with Rattle.

## See what your project needs

```sh
python3 skills/port-to-rattle-anything/scripts/scan.py path/to/project
```

The report shows how much of the code has no recognized blocker, how much waits for a blocked file,
and an order that ports each file after the ones it needs. Imports are followed in Rust, Python,
JavaScript, TypeScript, C, C++, Go and Java.

## Scripts

All work without the skill and have no dependencies.

| Script | Purpose |
|---|---|
| [`scan.py`](skills/port-to-rattle-anything/scripts/scan.py) | Reports blockers, dependencies, what can be ported now, in what order and what to unblock first |
| [`cases.py`](skills/port-to-rattle-anything/scripts/cases.py) | Generates inputs for the comparison: edge values first, then seeded random ones, with alphabets, block sizes and several fields |
| [`compare.py`](skills/port-to-rattle-anything/scripts/compare.py) | Compares exit code, output and written files on the same cases, and shrinks failing inputs |
| [`fuzz.py`](skills/port-to-rattle-anything/scripts/fuzz.py) | Searches for a differing input, guided by how the original behaves |
| [`mutate.py`](skills/port-to-rattle-anything/scripts/mutate.py) | Breaks the port on purpose and lists what survives, counting apart what the build and the cases caught |
| [`coverage.py`](skills/port-to-rattle-anything/scripts/coverage.py) | Says which functions have a contract, which only cannot panic, and which have nothing |
| [`report.py`](skills/port-to-rattle-anything/scripts/report.py) | Runs build, comparison, audit, coverage and mutation, and writes the evidence from what ran |
| [`audit.py`](skills/port-to-rattle-anything/scripts/audit.py) | Lists disabled proofs, axioms, foreign code and unproved builds |

Try the [comparison demo](examples/compare-demo), which needs no Rattle toolchain.

## Limits

- It does not make Rattle run anywhere new: x86-64 Linux only.
- `compare.py` does not compare network traffic, timing or files written outside the case's folder.
  Running a case in its own folder is not a sandbox.
- `scan.py` and `audit.py` are text searches, so a clean result proves nothing.

## Related work

- [rattle-anything](https://github.com/fatihuzuntas/rattle-anything): a CLI that checks ports of
  single pure functions over unsigned integers, with contract inference.
- [rust-anything](https://github.com/erkamyaman/rust-anything): the same idea for Rust.
- [port-to-rust](https://github.com/FaridMahmudlu/port-to-rust): a porting skill for Rust.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The ports in [`examples/field`](examples/field) keep their originals' licenses.
