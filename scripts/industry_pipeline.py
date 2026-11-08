"""V2 serial pipeline. Unsupported stages fail explicitly, never build samples."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.cli import run_cli


if __name__ == '__main__':
    raise SystemExit(run_cli())
