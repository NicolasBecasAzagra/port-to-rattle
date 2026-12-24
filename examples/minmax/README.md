# A proved port: smallest and largest

[`original.py`](original.py) prints the smallest and largest unsigned 32-bit integers on standard
input. [`src/main.rt`](src/main.rt) is its Rattle port. It was built and proved on a real toolchain:
see [the evidence](evidence/2026-12-24.txt).

## What is proved

| Function | Contract |
|---|---|
| `parse` | The result is what [the specification](specs/Lib.antt) says the input means: the numbers, or nothing if the input is bad |
| `is_separator` | True exactly for the bytes that Python's `bytes.split()` splits on |
| `smaller`, `larger` | The result is the smaller, or larger, of the two |
| `smallest`, `largest` | The result is the fold of the whole list with them |

All are `#[total]`: they end and do not panic, including on arithmetic overflow. The default tactic
closes every goal, given the [loop invariants](proofs/Invariants.antt). There are no handwritten
proofs.

## What is not proved

`main` reads standard input, calls the functions above, prints and sets the exit code. It has no
contract: swapping the two numbers it prints, or changing an exit code, does not fail the build. Only
the comparison with the original covers it, with 418 cases including malformed input.

The specification of `parse` is written by hand to describe the Python program. It reads much like
the code, so read it before trusting it. The proof shows that the code meets the specification, not
that the specification matches the Python program.

## Reproduce

Needs x86-64 Linux and a built compiler, at the commit in the evidence.

```sh
RATTLE_REPO=/path/to/rattle ./verify.sh
```

## What the tools found

The first set of cases had no tab between numbers, so a parser that rejected tabs passed all 416 of
them. `mutate.py` showed it, and the case was added.

With contracts only on the minimum and maximum, `mutate.py` with the build as its check caught none
of 22 changes. With `parse` proved, it catches 16 of 18, and the other 2 behave the same.
