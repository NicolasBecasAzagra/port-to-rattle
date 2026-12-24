"""Print the smallest and largest of the unsigned 32-bit integers on standard input."""

import sys

LIMIT = 2**32 - 1

values = []
for word in sys.stdin.buffer.read().split():
    # isdigit() on bytes accepts ASCII digits only: no sign, no "_".
    if not word.isdigit() or int(word) > LIMIT:
        print("bad input", file=sys.stderr)
        sys.exit(2)
    values.append(int(word))

if values:
    print(f"min={min(values)} max={max(values)}")
else:
    print("empty")
