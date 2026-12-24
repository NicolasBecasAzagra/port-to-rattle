import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import base58

data = sys.stdin.buffer.read()
try:
    run = base58.b58decode if sys.argv[1:2] == ["decode"] else base58.b58encode
    sys.stdout.buffer.write(run(data))
except ValueError as error:
    sys.stderr.write("%s\n" % error)
    sys.exit(1)
