# Proof techniques that worked

From ports of `leven`, `jsmn`, `base58` and `adler2` on Rattle `3237c14`. They supplement the
`rattle` and `antt` skills.

## Writing clauses

- One `ghost { from A use b };` per import. Two `from` lines in one block fail.
- In `requires`, a `&mut` argument is `.old` and a slice `.now`. A returned `Vec` is `result`, not
  `result.now`.
- `-1` is `negsuc 0`.
- A lemma in `proofs/` needs `pub`, or it is silently ignored.

## Contracts that the default tactic often closes

| Want | Shape |
|---|---|
| An error restores the position | `(k : ℕ) → result ≡ negsuc k → p.new.pos ≡ p.old.pos` |
| Success leaves nothing open | A loop invariant over the indices from `now.i` up |
| An index found in a loop is valid | `now.found ≡ true → now.i < length …` |

## Loops

- **Dynamic programming:** state each cell as the textbook recursion on prefixes, with the invariant
  "below `index` is the new row, the rest the old one".
- **Big numbers:** do digit arithmetic in a `Vec<u8>`. Each pass builds a new vector, the
  specification recurses as the loop does, and the invariant is
  `next ++ step carry iter ≡ step add input`. Prove the value and the canonical form as separate
  lemmas.

## Lemmas

- Put list lemmas in a rule set:
  `ruleset default_tactic = (auto, drop_next, take_next, your-lemmas)`.
- When `grind` fails, instantiate the lemma yourself.
- `(hi << 16) | lo`: `mul-two-pow-bit_or 16 hi lo low` from `native.Bits`, where `low : lo < 2^16`.
- A wrapped index: `mod-eq_of_lt` from `native.Nat`, with `address_space` from
  `RattleLanguage.Target`.

## When the full contract does not come out

Prove what you can, such as ranges and that the function ends, and report it as partial. Never
present a weaker contract as the one you set out to prove.
