"""python -m pdl.web [DIR or FILE]: the programs of a directory (the tour by default) as pages."""
import sys

from .server import main

if __name__ == "__main__":   # (not in a process the server starts: see server._built_engine)
    sys.exit(main())
