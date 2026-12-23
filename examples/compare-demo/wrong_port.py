import sys

# A deliberately wrong port: it wraps at 8 bits, as fixed-width integers can.
print(sum(int(word) for word in sys.stdin.read().split()) % 256)
