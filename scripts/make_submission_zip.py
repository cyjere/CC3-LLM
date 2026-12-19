"""Build the TOMUSS submission: one ZIP with the report PDF and the source code.

    python scripts/make_submission_zip.py      ->  DECODE_CC3_submission.zip

Excluded: .env (your API key!), .venv, .git, caches, LaTeX build files, the video file and video/tools.
Put the final PDF downloaded from Overleaf at report/paper.pdf before running it.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "DECODE_CC3_submission.zip"
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "tools", "overleaf", "Claude outputs"}
SKIP_FILES = {".env", ".DS_Store", OUT.name}
SKIP_SUFFIX = {".mp4", ".aux", ".log", ".fls", ".fdb_latexmk", ".blg", ".out", ".tmp", ".zip", ".pyc"}

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if p.is_dir() or set(rel.parts) & SKIP_DIRS or p.name in SKIP_FILES or p.suffix in SKIP_SUFFIX:
            continue
        z.write(p, Path("DECODE") / rel)
    assert not any(n.endswith("/.env") for n in z.namelist())
print(f"{OUT.name}: {OUT.stat().st_size / 1e6:.1f} MB")
