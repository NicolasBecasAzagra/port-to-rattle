#!/usr/bin/env python3
"""Generate cases for compare.py: the edge values of each input first, then random ones.

The specification is a JSON file such as:

    {"args": [{"type": "int", "min": 0, "max": 255}], "stdin": {"type": "text", "max_len": 40}}

Types: int (min, max), choice (values), text (max_len, alphabet), ints (min, max, max_len: a list
separated by spaces), join (parts: other fields, sep: the text between them) and, for stdin only,
bytes (max_len). text and bytes take "sizes", lengths to always try, such as a block size and its
neighbors.

Exit codes: 0 cases written, 2 the specification is not usable.
"""

import argparse
import base64
import itertools
import json
import random
import sys

# Characters that often break ports: separators, controls, and 2, 3 and 4 byte encodings.
TEXT_ALPHABET = "aZ09 \t\n\r-_.,;:'\"\\/é€漢🙂"
TEXT_EDGES = ["", " ", "\n", "a", "0", "-1", "é€漢🙂", "a\r\nb"]
MAX_PRODUCT = 200


def limits(field):
    low, high = field["min"], field["max"]
    if type(low) is not int or type(high) is not int or low > high:
        raise ValueError("min and max must be integers with min <= max")
    return low, high


def length(field):
    size = field.get("max_len", 20)
    if type(size) is not int or size < 0:
        raise ValueError("max_len must be a non-negative integer")
    return size


def sizes(field):
    wanted = field.get("sizes", [])
    if not all(type(n) is int and n >= 0 for n in wanted):
        raise ValueError("sizes must be non-negative integers")
    return wanted


def alphabet(field):
    letters = field.get("alphabet", TEXT_ALPHABET)
    if not isinstance(letters, str) or not letters:
        raise ValueError("alphabet must be a non-empty string")
    return letters


def int_edges(low, high):
    # The powers of two around the usual integer widths, where ports overflow.
    near = [low, low + 1, -1, 0, 1, high - 1, high]
    for bits in (7, 8, 15, 16, 31, 32, 63, 64):
        near += [2**bits - 1, 2**bits, -(2**bits)]
    return list(dict.fromkeys(v for v in near if low <= v <= high))


def edges(field):
    kind = field["type"]
    if kind == "int":
        return int_edges(*limits(field))
    if kind == "choice":
        if not field["values"]:
            raise ValueError("choice needs at least one value")
        return list(field["values"])
    if kind == "join":
        # Every part at its first edge, then one part at a time at each of the others.
        choices = [edges(part) for part in field["parts"]]
        base = [values[0] for values in choices]
        rows = [base] + [
            [*base[:i], value, *base[i + 1 :]]
            for i, values in enumerate(choices)
            for value in values[1:]
        ]
        return list(dict.fromkeys(field["sep"].join(map(str, row)) for row in rows))
    size = length(field)
    if kind == "text":
        letters = alphabet(field)
        known = TEXT_EDGES if "alphabet" not in field else ["", letters[0], letters[-1]]
        found = [t for t in known if len(t) <= size] + [letters[0] * size]
        found += [(letters * (n // len(letters) + 1))[:n] for n in sizes(field)]
        return list(dict.fromkeys(found))
    if kind == "bytes":
        found = [v[:size] for v in (b"", b"\x00", b"\xff\xfe", bytes(range(256)))]
        found += [(b"\xff" * n) for n in sizes(field)]
        return list(dict.fromkeys(found))
    if kind == "ints":
        low, high = limits(field)
        single = [str(v) for v in int_edges(low, high)]
        longest = " ".join([str(high)] * size)
        return list(dict.fromkeys(["", *(single if size else []), longest]))
    raise ValueError(f"unknown type {kind!r}")


def sample(field, rng):
    kind = field["type"]
    if kind == "int":
        return rng.randint(*limits(field))
    if kind == "choice":
        return rng.choice(field["values"])
    if kind == "join":
        return field["sep"].join(str(sample(part, rng)) for part in field["parts"])
    size = rng.randint(0, length(field))
    if kind == "text":
        return "".join(rng.choice(alphabet(field)) for _ in range(size))
    if kind == "bytes":
        return rng.randbytes(size)
    low, high = limits(field)
    return " ".join(str(rng.randint(low, high)) for _ in range(size))


def as_case(values, has_stdin):
    args = values[:-1] if has_stdin else values
    case = {"args": [str(v) for v in args]}
    if has_stdin:
        stdin = values[-1]
        if isinstance(stdin, bytes):
            case["stdin_b64"] = base64.b64encode(stdin).decode()
        else:
            case["stdin"] = str(stdin)
    return case


def generate(spec, count, seed):
    if not isinstance(spec, dict) or set(spec) - {"args", "stdin"}:
        raise ValueError('the specification takes only "args" and "stdin"')
    fields = list(spec.get("args", []))
    if any(f["type"] == "bytes" for f in fields):
        raise ValueError("bytes is for stdin only")
    has_stdin = "stdin" in spec
    if has_stdin:
        fields.append(spec["stdin"])
    choices = [edges(f) for f in fields]

    def edge_values():
        product = 1
        for values in choices:
            product *= len(values)
        if product <= MAX_PRODUCT:
            yield from (list(p) for p in itertools.product(*choices))
            return
        base = [values[0] for values in choices]
        yield base
        for index, values in enumerate(choices):
            for value in values[1:]:
                yield [*base[:index], value, *base[index + 1 :]]

    rng = random.Random(seed)
    cases = {}
    for values in edge_values():
        case = as_case(values, has_stdin)
        cases[json.dumps(case, sort_keys=True)] = case
    wanted = max(count, len(cases))
    # A small input space has fewer distinct cases than asked for.
    for _ in range(count * 20):
        if len(cases) >= wanted:
            break
        case = as_case([sample(f, rng) for f in fields], has_stdin)
        cases[json.dumps(case, sort_keys=True)] = case
    return list(cases.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", help="JSON specification of the inputs")
    parser.add_argument("--count", type=int, default=500, help="cases wanted, edges included")
    parser.add_argument("--seed", type=int, default=0, help="seed for the random cases")
    options = parser.parse_args(argv)

    try:
        with open(options.spec, encoding="utf-8") as handle:
            spec = json.load(handle)
        cases = generate(spec, options.count, options.seed)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: {options.spec}: {error!r}", file=sys.stderr)
        return 2
    for number, case in enumerate(cases, 1):
        print(json.dumps({"name": f"case {number}", **case}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
