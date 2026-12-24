# Field test: four public projects

On 2026-12-24, one agent per project followed the skill on Rattle `3237c14`. Afterwards all four
ports were rebuilt from copies, compared again and audited.

| Project | Language | Build | Behavior | Proved, as reported by the porting agent |
|---|---|---|---|---|
| [leven](https://github.com/sindresorhus/leven) | JavaScript | proved | 2602/2602 | The textbook edit distance without a limit; with one, only that it is not exceeded |
| [base58](https://github.com/keis/base58) | Python | proved | 2588/2588 | Encoding in full; decoding has no functional contract |
| [jsmn](https://github.com/zserge/jsmn) | C | proved | 3025/3025 | Partial guarantees on positions and open tokens, not the token values |
| [adler2](https://github.com/oyvindln/adler2) | Rust | proved | 718/718 | Ranges only, not the textbook definition of Adler-32 |

"Proved" means that the build passed with the contracts written, and `audit.py` found no disabled
proofs, axioms or foreign code. The contracts themselves were not reviewed line by line.

The ports, their originals and a script to verify them are in [`examples/field`](../examples/field).

## What this shows

- Porting and matching the original worked for all four, on the cases tried.
- Proving full behavior worked only in part. A port is rarely "verified" as a whole.
- A build in the Rust dialect with no contracts proves memory safety, not the absence of panics.

## Not tried

- Go: no Go toolchain on the test machine.
- Projects with more than a few hundred lines of logic, concurrency or many dependencies.

## What it changed

The mutation check missed whole kinds of change, the case generator could not build several inputs
or block sizes, and the scanner said nothing about Python's unbounded integers. See the
[changelog](../CHANGELOG.md) for 0.6.0.
