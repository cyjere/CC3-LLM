"""Title and end cards for the demo video (1920x1080 PNG).

    python video/make_cards.py                                  # -> video/card_title.png, video/card_end.png
    python video/make_cards.py --repo https://github.com/you/decode   # adds the code link to the end card
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
BG, FG, MUTED, ACCENT = (17, 24, 39), (243, 244, 246), (156, 163, 175), (214, 118, 43)
OUT = Path(__file__).resolve().parent
STUDENTS = "Yennipena Jérémie Coulibaly  ·  Antoine Salazar"
COURSE = "Theory and Practical Applications of Large Language Models"
DATE = "December 2026"


def font(size, bold=False):
    names = (["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf", "Helvetica.ttc"] if bold else
             ["LiberationSans-Regular.ttf", "DejaVuSans.ttf", "Arial.ttf", "Helvetica.ttc"])
    dirs = ["/usr/share/fonts/truetype/liberation2/", "/usr/share/fonts/truetype/liberation/",
            "/usr/share/fonts/truetype/dejavu/", "/Library/Fonts/", "/System/Library/Fonts/Supplemental/",
            "/System/Library/Fonts/", ""]
    for d in dirs:
        for n in names:
            try:
                return ImageFont.truetype(d + n, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


def centered(d, y, text, f, fill):
    w = d.textlength(text, font=f)
    d.text(((W - w) / 2, y), text, font=f, fill=fill)


def card(lines, path):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    total = sum(h for _, h, _, _ in lines)
    y = (H - total) / 2
    for text, h, f, fill in lines:
        if text == "---":
            d.rounded_rectangle(((W - 160) / 2, y + h / 2 - 4, (W + 160) / 2, y + h / 2 + 4), 4, fill=ACCENT)
        else:
            centered(d, y, text, f, fill)
        y += h
    im.save(path)
    print(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="")
    a = ap.parse_args()
    card([("DECODE", 170, font(150, True), FG),
          ("Democratizing Economic Concepts via Open Dialogue Engines", 110, font(46), MUTED),
          ("---", 90, None, None),
          (STUDENTS, 80, font(52, True), FG),
          (COURSE, 64, font(38), MUTED),
          (DATE, 60, font(38), ACCENT)], OUT / "card_title.png")
    end = [("Thank you", 150, font(120, True), FG),
           ("---", 80, None, None),
           ("DECODE  ·  knowledge graph + statistics tools + figure check", 70, font(40), MUTED)]
    if a.repo:
        end.append(("Code: " + a.repo, 70, font(40, True), ACCENT))
    end.append((STUDENTS, 70, font(36), MUTED))
    card(end, OUT / "card_end.png")
