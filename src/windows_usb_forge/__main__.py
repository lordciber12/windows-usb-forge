import sys

from .cli import main

sys.exit(main(["gui"] if len(sys.argv) == 1 else None))
