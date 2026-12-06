import sys
from . import main

# Keep the standalone CLI usage label stable across the package move.
sys.argv[0] = "likec4_import.py"
raise SystemExit(main())
