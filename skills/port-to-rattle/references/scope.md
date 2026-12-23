# What can be ported

Taken from `anthropics/rattle` at commit `3237c14`. Newer checkouts may differ, so read
`rattle/docs/GUIDE.md` ("What is missing") and `rattle/docs/REFERENCE.md` again.

## Blockers

| The project needs | State in Rattle | Way around |
|---|---|---|
| macOS, Windows, ARM, browser, mobile | x86-64 Linux only | None |
| Third-party packages | No package manager | Port the code you use, or drop the feature |
| Procedural macros, build scripts | Not available | Write the generated code by hand |
| Starting processes | The library cannot | Keep that part outside the port |
| `mmap`, `io_uring` | Not in `os::linux` | Use ordinary reads and writes |
| `asm!`, `core::arch`, `include_bytes!` | Not available | `asm fn` with a proof, or plain code |
| `static mut`, `union`, `repr(packed)`, `repr(C)` enums | Not available | Redesign the type |
| Calling C | Each foreign contract is an axiom | Ask the user first: one false axiom voids every guarantee |
| Being called from C | Needs `proved = False` | No proof for that part |

## Limits on what a proof gives

- A verified program can still abort by running out of stack or heap.
- Nothing is claimed about time, memory use or side channels.
- Much of the standard library has no functional contracts, so some facts cannot be proved.
- Very large functions can exceed the proof checker's step limit.
- The proof checker and front end have known holes: see `rattle/docs/THREAT_MODEL.md`.

Do not propose a port for security-critical use. The project calls itself a research preview that
is not audited.

## Sizing

Estimate from what you read, not from line count alone. Raw pointers, concurrency and heavy trait
or iterator code cost far more proof work than loops over slices and integers. Offer a first slice
of pure functions with clear contracts.
