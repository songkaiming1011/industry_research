"""V2 industry research dashboard entry. Historical source is archived in R9/before."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from industry_workbench import main

if __name__ == "__main__":
    main()
