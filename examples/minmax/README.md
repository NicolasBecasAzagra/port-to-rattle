# A proved port: smallest and largest

[`original.py`](original.py) prints the smallest and largest unsigned 32-bit integers on standard
input. [`src/main.rt`](src/main.rt) is its Rattle port. It was built and proved on a real toolchain:
see [the evidence](evidence/2026-12-24.txt).

## What is proved

| Function | Contract |
|---|---|
| `smaller`, `larger` | The result is the smaller, or larger, of the two |
| `smallest`, `largest` | The result is the fold of the whole list with them, as [specified](specs/Lib.antt) |

All four are `#[total]`: they end and do not panic. The default tactic closes every goal, given the
[loop invariants](proofs/Invariants.antt).

## What is not proved

`main`, which reads and parses the input, has no contract. Changing it does not fail the build.
Only the comparison with the original covers it: 418 cases, including malformed input.

The proof does not show that the port is equivalent to the Python program.

## Reproduce

Needs x86-64 Linux and a built compiler, at the commit in the evidence.

```sh
RATTLE_REPO=/path/to/rattle ./verify.sh
```

## What the tools found

The first set of cases had no tab between numbers, so a parser that rejected tabs passed all 416 of
them. `mutate.py` showed it, and the case was added.
