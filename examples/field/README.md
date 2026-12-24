# Ports of four public projects

Each folder holds a Rattle port, its original, the original's license and the cases that compare
them. Agents wrote the ports by following the skill; see the [field test](../../docs/field-test.md).

| Folder | Original | Commit | License |
|---|---|---|---|
| [levenjs](levenjs) | [sindresorhus/leven](https://github.com/sindresorhus/leven), JavaScript | `0c8c7f4` | MIT |
| [base58py](base58py) | [keis/base58](https://github.com/keis/base58), Python | `a815165` | MIT |
| [jsmnc](jsmnc) | [zserge/jsmn](https://github.com/zserge/jsmn), C | `25647e6` | MIT |
| [adler2rs](adler2rs) | [oyvindln/adler2](https://github.com/oyvindln/adler2), Rust | `89a031a` | 0BSD |

Each port is derived from its original and stays under that license. The `LICENSE` file in each
folder applies to it, not the license of this repository.

## What is proved, and what is not

| Port | Proved | Not proved |
|---|---|---|
| levenjs | Without a limit, the result is the textbook edit distance. With one, it is not exceeded | The exact value with a limit, UTF-16 decoding, `main` |
| base58py | `encode` gives what the specification says; `convert` keeps the value | `decode`, `main` |
| jsmnc | Positions stay in bounds, errors restore the position, success leaves no token open | The values of the tokens, `count` |
| adler2rs | Both halves of a sum stay below 65521 | That the result is Adler-32 |

Share of the lines in function bodies that have a contract, from `coverage.py`: levenjs 71%,
base58py 43%, jsmnc 81%, adler2rs 61%. A contract may still be weak, as the table above says.

The proofs do not show that a port is equivalent to its original.

## Reproduce

Needs x86-64 Linux, a built compiler at Rattle `3237c14`, and Python. `levenjs` also needs Node,
`jsmnc` a C compiler and `adler2rs` `rustc`.

```sh
RATTLE_REPO=/path/to/rattle ./verify.sh levenjs
```

The `adler2rs` cases here are those under 6 KB. The field test also ran inputs up to 1 MiB.
