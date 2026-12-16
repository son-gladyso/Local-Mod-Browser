"""Run the optional Playwright catalog checks on a disposable loopback service."""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fixture_service import isolated_service


if __name__ == "__main__":
    with isolated_service("catalog-states", start_worker=False) as service:
        subprocess.run(["node", str(HERE / "browser_states.cjs"), service.info["url"]],
                       cwd=HERE.parent, check=True, timeout=120)
