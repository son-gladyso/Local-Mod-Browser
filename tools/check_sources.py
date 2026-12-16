"""Read only the source configuration. Do not print inventory, paths or tokens."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import catalog


def main():
    try:
        path, sources = catalog.source_configuration()
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if not path.is_file():
        print("No configuration yet. Copy config/sources.example.json to data/sources.json.")
        return 1
    print(f"Valid source configuration: {len(sources)} entries. Catalog files were not opened.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
