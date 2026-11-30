"""Run the trusted agent package when called from a separate CI checkout."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nightshift.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
