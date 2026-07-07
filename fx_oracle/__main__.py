"""Entry point for `python -m fx_oracle`."""
from __future__ import annotations

import sys

from fx_oracle.cli import main


if __name__ == "__main__":
    sys.exit(main())
