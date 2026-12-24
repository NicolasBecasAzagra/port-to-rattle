# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com) and
[Semantic Versioning](https://semver.org).

## [0.7.0] - 2026-12-24

### Added

- `scan.py` gives a porting order for Go and Java too.
- `fuzz.py`, a search for differences guided by the original's behavior.
- `report.py`, one command that runs every check and writes the evidence.
- `coverage.py`, a report of which functions the proofs say nothing about.
- A container image with a ready Rattle toolchain, and CI that proves every example with it.
- `docs/field-test.md`, the results of porting four public projects.
- `examples/field`, those four ports with their originals, licenses and a verification script.

### Changed

- `examples/minmax` reports its mutation results from the current `mutate.py`.

## [0.6.0] - 2026-12-24

### Added

- `mutate.py`: changes arithmetic and bit operators and constants, `--build` to count proofs apart
  from cases, `--sample`, and progress with a partial summary.
- `cases.py`: `alphabet`, `sizes` and `join`.
- `references/proof-techniques.md`, and guidance from porting four public projects.

### Fixed

- `mutate.py` tried too few kinds of change, so earlier scores overstated what was checked.
- `scan.py` flags Python code that may rely on unbounded integers and skips optional dependencies.

## [0.5.0] - 2026-12-24

### Added

- `examples/minmax` proves its input parsing against a specification. Only `main` has no contract.

## [0.4.0] - 2026-12-24

### Added

- `examples/minmax`, the first port proved on a real Rattle toolchain, with its evidence.
- Measured build times and working notes in the skill.

## [0.3.0] - 2026-12-23

### Added

- `compare.py --fail-fast`, and `mutate.py` shows why the unchanged file fails.
- `scan.py` follows imports: status of each file, porting order and what to unblock first. It skips
  comments and literals, and checks C#, Kotlin, Swift, Ruby and PHP too.
- `compare.py --files` compares the files each side writes, and `--shrink` reduces failing inputs.

### Changed

- The project, plugin and skill are now called `port-to-rattle-anything`.

### Fixed

- Eleven problems in the skill's instructions, found by having a fresh agent follow them.

## [0.2.0] - 2026-12-23

### Added

- `cases.py`, to generate comparison inputs.
- `mutate.py`, to find changes that contracts or cases miss.
- `scan.py`, to report what stands between a project and a port.

### Fixed

- `mutate.py` leaves specifications and literals unchanged and restores the file on a closed terminal.
- `compare.py` reports unusable cases as errors, not as differences.
- `scan.py` survives hostile manifests and unprintable file names.
- `audit.py` reports more ways of skipping proofs.

## [0.1.0] - 2026-12-23

### Added

- `port-to-rattle-anything` skill with scope, Rust and other-language references.
- `compare.py`, to compare a port with the original.
- `audit.py`, to list disabled proofs and assumptions.
- Comparison demo, tests and CI.

[0.7.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.7.0
[0.6.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.6.0
[0.5.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.5.0
[0.4.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.4.0
[0.3.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.3.0
[0.2.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.2.0
[0.1.0]: https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/v0.1.0
