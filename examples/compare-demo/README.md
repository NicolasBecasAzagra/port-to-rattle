# Comparison demo

This shows how `compare.py` catches a porting bug. Both programs are Python, so it needs no
Rattle toolchain. **No Rattle code runs here.**

From the repository root:

```sh
python3 skills/port-to-rattle-anything/scripts/compare.py \
  --cases examples/compare-demo/cases.jsonl \
  --original "python3 examples/compare-demo/original.py" \
  --port "python3 examples/compare-demo/wrong_port.py"
```

It reports the `over 255` case and exits with code 1.
