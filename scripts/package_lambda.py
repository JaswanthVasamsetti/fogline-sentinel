"""Build the Lambda ZIP from pinned, platform-independent wheels."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build" / "fogline-lambda.zip"


def main():
    with tempfile.TemporaryDirectory(prefix="fogline-package-") as directory:
        staging = Path(directory)
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
            "--only-binary=:all:", "--no-compile", "--target", str(staging),
            "-r", str(ROOT / "backend" / "requirements-lambda.txt"),
        ], check=True)
        for name in ("app.py", "persistence.py", "dynamodb_repository.py", "lambda_entry.py"):
            (staging / name).write_bytes((ROOT / "backend" / name).read_bytes())
        OUTPUT.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(staging.rglob("*")):
                if path.is_file():
                    entry = zipfile.ZipInfo(path.relative_to(staging).as_posix(), (2020, 1, 1, 0, 0, 0))
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(entry, path.read_bytes())
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    main()
