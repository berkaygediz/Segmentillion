"""Build the application and bundled packages with uv."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("imgomni-pil",)


def main():
    uv = shutil.which("uv")
    if uv is None:
        raise SystemExit("uv executable not found on PATH")
    subprocess.run([uv, "build", str(ROOT)], check=True)
    for name in PACKAGES:
        package = ROOT / "packages" / name
        subprocess.run(
            [uv, "build", str(package), "--out-dir", str(package / "dist")],
            check=True,
        )
    for path in sorted((ROOT / "dist").glob("*")):
        if path.suffix in (".whl", ".gz"):
            print(path.relative_to(ROOT))
    for name in PACKAGES:
        dist = ROOT / "packages" / name / "dist"
        for path in sorted(dist.glob("*")):
            if path.suffix in (".whl", ".gz"):
                print(path.relative_to(ROOT))


if __name__ == "__main__":
    sys.exit(main())
