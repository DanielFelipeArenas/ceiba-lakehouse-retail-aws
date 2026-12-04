
import logging
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


API_DIR = Path(__file__).resolve().parent
BUILD_DIR = API_DIR / "build"
ZIP_PATH = BUILD_DIR / "api_kpis.zip"

SOURCE_FILES = [
    "handler.py",
    "database.py",
    "validators.py",
    "responses.py",
    "remaining.py"
]


def install_dependencies(package_dir):
    logger.info("Installing Lambda dependencies")

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--requirement",
            str(API_DIR / "requirements.txt"),
            "--platform",
            "manylinux_2_28_x86_64",
            "--platform",
            "manylinux2014_x86_64",
            "--implementation",
            "cp",
            "--python-version",
            "3.12",
            "--only-binary=:all:",
            "--no-compile",
            "--target",
            str(package_dir)
        ],
        check=True
    )


def copy_source_files(package_dir):
    logger.info("Copying Python source files")

    for filename in SOURCE_FILES:
        shutil.copy2(
            API_DIR / filename,
            package_dir / filename
        )

    logger.info("Copying SQL queries")

    shutil.copytree(
        API_DIR / "queries",
        package_dir / "queries"
    )


def create_zip(package_dir, output_path):
    logger.info("Creating Lambda deployment package")

    with zipfile.ZipFile(
        output_path,
        "w",
        compression=zipfile.ZIP_DEFLATED
    ) as archive:

        for file in sorted(package_dir.rglob("*")):
            if file.is_file():
                archive.write(
                    file,
                    file.relative_to(package_dir)
                )


def validate_package(zip_path):
    logger.info("Validating deployment package")

    with zipfile.ZipFile(zip_path) as archive:
        files = set(archive.namelist())

        for filename in SOURCE_FILES:
            if filename not in files:
                raise RuntimeError(
                    f"Missing source file: {filename}"
                )

        for query in (API_DIR / "queries").glob("*.sql"):
            if f"queries/{query.name}" not in files:
                raise RuntimeError(
                    f"Missing SQL query: {query.name}"
                )

        if "queries/filter_options.sql" not in files:
            raise RuntimeError(
                "Missing filter_options.sql"
            )

        if not any(name.endswith(".so") for name in files):
            raise RuntimeError(
                "Missing Linux native dependencies"
            )

        if any(name.endswith(".pyd") for name in files):
            raise RuntimeError(
                "Windows dependencies detected"
            )

        if archive.testzip() is not None:
            raise RuntimeError(
                "Corrupted ZIP archive"
            )


def main():
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        dir=BUILD_DIR
    ) as temporary_dir:

        temporary_path = Path(temporary_dir)

        package_dir = temporary_path / "lambda"
        package_dir.mkdir()

        temporary_zip = temporary_path / "api_kpis.zip"

        install_dependencies(package_dir)
        copy_source_files(package_dir)
        create_zip(package_dir, temporary_zip)
        validate_package(temporary_zip)

        temporary_zip.replace(ZIP_PATH)

    logger.info(
        "Lambda package created: %s",
        ZIP_PATH
    )

    logger.info(
        "Package size: %.2f MB",
        ZIP_PATH.stat().st_size / (1024 * 1024)
    )


if __name__ == "__main__":
    try:
        main()

    except Exception:
        logger.exception("Lambda build failed")
        sys.exit(1)
