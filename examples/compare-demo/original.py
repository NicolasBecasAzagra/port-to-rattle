import sys

# Sum the integers on standard input.
print(sum(int(word) for word in sys.stdin.read().split()))
