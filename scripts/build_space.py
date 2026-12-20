"""Put together the files for the Hugging Face Space in build/hf_space/.

Run the frontend build first (cd frontend && npm run build), then:
    python scripts/build_space.py
and upload the contents of build/hf_space/ to the Space.
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "hf_space"
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc")


def main() -> int:
    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").exists():
        print("frontend/dist is missing. Run: cd frontend && npm run build")
        return 1

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    shutil.copytree(ROOT / "app", OUT / "app", ignore=SKIP)
    shutil.copytree(ROOT / "demo_data", OUT / "demo_data", ignore=SKIP)
    shutil.copytree(dist, OUT / "frontend" / "dist")
    for name in ("space_app.py", "requirements.txt", "README.md"):
        shutil.copy2(ROOT / "deploy" / "huggingface" / name, OUT / name)

    files = [p for p in OUT.rglob("*") if p.is_file()]
    size_mb = sum(p.stat().st_size for p in files) / 1024**2
    print(f"Ready: {OUT}  ({len(files)} files, {size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
