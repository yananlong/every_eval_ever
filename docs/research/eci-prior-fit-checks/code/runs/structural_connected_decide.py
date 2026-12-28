"""Apply the fixed combined-arm screen to the connected-testlet replacement."""

import sys
from pathlib import Path

import structural_decide as decision

if __name__ == '__main__':
    decision.ROOT = Path('eci_work/structural_repairs/merged')
    sys.exit(decision.main())
