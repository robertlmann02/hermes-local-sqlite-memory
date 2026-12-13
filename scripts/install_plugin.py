"""Source-checkout entrypoint for the complete Hermes Local Mann Memory installer."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mann_memory.install import main

if __name__ == "__main__":
    raise SystemExit(main())
