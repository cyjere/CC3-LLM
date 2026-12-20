"""sources/ (PDF, HTML) -> corpus/{bdf,bce,insee,viepublique}_*.md

    python database/build_corpus.py
"""
import hashlib
import re
import subprocess
import unicodedata
from pathlib import Path

import trafilatura

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"
OUT = HERE / "corpus"
SKIP = {"821039_EEB_Lutte_blanchiment_23_06_2025_pdf.pdf",  # off topic
        "Le déficit budgétaire _ Vie publique.html",  # only the site menu (content is on sub-pages)
        "PIB - Croissance _ Insee.html", "PIB - Croissance _ Insee_2.html"}  # list of links
TITLES = {"825184_EEB_Pol_monetaire_0.pdf": "Qu'est-ce que la politique monétaire ? (Banque de France)"}


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:60]


def clean(text):
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.match(r"^(https?://|www\.)\S+$", line):
            continue
        if "Retrouvez-nous sur le site internet de la Banque de France" in line:
            continue
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)          # words cut at line end
    text = re.sub(r"(?<![.:!?»])\n(?=[a-zà-ÿ(])", " ", text)  # lines cut inside a sentence
    return re.sub(r"[ \t]+", " ", text).strip()


def source_of(name):
    low = name.lower()
    if "insee" in low:
        return "insee"
    if "vie publique" in low:
        return "viepublique"
    if low.startswith(("booklet", "cinq choses", "what is")):
        return "bce"
    return "bdf"


def from_pdf(p):
    return subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True, text=True).stdout


def from_html(p):
    html = p.read_text(encoding="utf-8", errors="ignore")
    return trafilatura.extract(html, include_tables=True, favor_recall=True) or ""


OUT.mkdir(exist_ok=True)
for prefix in ("bdf", "bce", "insee", "viepublique"):
    for old in OUT.glob(f"{prefix}_*.md"):
        old.unlink()
seen, kept = set(), []
for p in sorted(SRC.iterdir()):
    if p.name in SKIP or p.suffix.lower() not in {".pdf", ".html", ".htm"}:
        continue
    raw = from_pdf(p) if p.suffix.lower() == ".pdf" else from_html(p)
    text = clean(raw)
    h = hashlib.md5(re.sub(r"\W", "", text.lower())[:3000].encode()).hexdigest()
    if len(text.split()) < 80 or h in seen:
        print(f"  skip {p.name} ({len(text.split())} words{', duplicate' if h in seen else ''})")
        continue
    seen.add(h)
    title = TITLES.get(p.name, re.sub(r"[_ ]+(pdf|DEF)?$", "", p.stem.replace("_", " ")).strip())
    out = OUT / f"{source_of(p.name)}_{slug(title)}.md"
    out.write_text(f"# {title}\n\nSource: {p.name}\n\n{text}\n", encoding="utf-8")
    kept.append((out.name, len(text.split())))
for name, n in kept:
    print(f"{n:6d} words  {name}")
print(f"{len(kept)} documents, {sum(n for _, n in kept)} words in {OUT}")
