"""Package src/ as a zip for Spark --py-files and AWS Glue --extra-py-files."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


logger = logging.getLogger(__name__)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="build/src.zip")
    args = parser.parse_args()

    output = (ROOT / args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(SOURCE.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            archive.write(path, path.relative_to(ROOT).as_posix())
    try:
        display_path = output.relative_to(ROOT)
    except ValueError:
        display_path = output
    logger.info(f"Paquete creado: {display_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
