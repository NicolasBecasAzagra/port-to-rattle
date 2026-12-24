# From other languages

Rattle has Rust's ownership model, so design the data first and translate second. Decide who owns
each value, what is borrowed and which errors exist before writing functions.

Porting to Rust first and then following [from-rust.md](from-rust.md) can help for large
programs, but it adds a step that needs its own comparison. Ask the user.

## Where ports usually change behavior

| Source | Check |
|---|---|
| C, C++ | Signed overflow and other undefined behavior, implicit conversions, shared mutable pointers, global state |
| Python | Unbounded integers, `//` and `%` with negative operands, dictionary order, string indexing by character. `int()` accepts `_` and non-ASCII digits. `str.split()` also splits on U+001C to U+001F, which Rust's `split_whitespace` does not |
| TypeScript, JavaScript | Numbers are floats, string length counts UTF-16 units (decode to `&[u16]`), `undefined` against `null`, async order |
| Go | Integers wrap, map order is random, `nil` slices and maps, `defer` order, goroutines |
| Java, C# | Integers wrap, `null`, exceptions as control flow, UTF-16 strings |

## Rattle specifics

- In plain `.rt` code, `+`, `[i]` and `as` are proof goals and nothing checks them at run time.
  Start in the dialect (`#![dialect(Rust)]`), where they are checked and abort.
- `&str` and `String` are bytes in contracts.
- Where the original wraps, say so with `wrapping_*`. Where it has unbounded integers, ask the
  user what range is valid, or do the arithmetic on digits in a `Vec`, which can be proved. Input from outside the program has to be checked at run time, with an
  agreed error. A `requires` only binds callers that are verified too.
- A type cannot go out of scope in plain Rattle unless it is `Drop` or `Copy`.

## Exceptions and errors

Map each error path to a `Result` variant and keep the same messages and exit codes. Compare with
`--stderr` to check the messages.
