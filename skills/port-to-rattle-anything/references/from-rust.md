# From Rust

Rattle accepts a Rust dialect, so a Rust port starts from the original source and tightens it.
The source is `rattle/tests/dialect/README.md` in `anthropics/rattle`. Read it before porting.

## Order of work

1. Copy the source. A `.rs` file is in the dialect with no attribute.
2. Replace Cargo with Bazel: one `rattle_library` or `rattle_binary` rule per crate. Set
   `crate_edition` for an edition older than 2024.
3. Fix what the build refuses. This first build gives memory safety proofs only: an overflow or a
   bad index still panics at run time until the function is `#[total]` or `#[never_panics]`.
   Keep the module tree when you add a driver: moving a module to be a sibling can make fields
   private.
4. Compare with the original.
5. To add contracts to a file, rename it to `.rt` and add `#![dialect(Rust)]`.
6. Later, remove the dialect module by module and answer the new goals.

## Silent differences to test

The code can build and still behave differently.

| Area | What changes |
|---|---|
| Overflow | The dialect panics. A Rust release build wraps by default. Use `wrapping_*` where the original relies on it |
| Method lookup | A call takes the first method that fits in Rattle's library, which may not be Rust's choice. Call through the trait: `Trait::name(&value)` |
| Editions | A `.rs` file gets 2024 rules unless the edition is named, which can release a lock earlier |
| `HashMap`, `HashSet` | `new()` has a fixed seed. Ask for `RandomState` if keys are untrusted |
| `BTreeMap`, `BTreeSet` | Collecting drops duplicates by `cmp`, never `==` |
| Function pointers | Each use of a constructor as a value has its own address and type |
| Lints | `allow`, `deny` and the like are erased |

## Dependencies

There is no crates.io. For each dependency, list what the code calls, then port it, replace it
with the Rattle standard library, or drop it with the user's agreement. Derives that rely on
procedural macros, such as `serde`'s, must be written by hand.

## Unsafe code

Unsafe blocks are verified too, and raw pointers need a handwritten proof. Prefer indices,
`split_at_mut` and the library's collections.
