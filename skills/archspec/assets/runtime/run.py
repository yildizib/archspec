import sys
sys.dont_write_bytecode = True
from archspec.__main__ import main
if __name__ == "__main__":
    raise SystemExit(main())
