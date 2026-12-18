"""Draws clean, generic cover images for demo books (real covers can be uploaded instead)."""
import hashlib
import io
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parent / "assets"
W, H = 480, 680
# Muted corporate palette: (background, accent)
PALETTE = [
    ("#1E3A5F", "#60A5FA"), ("#0F4C5C", "#5EEAD4"), ("#3B2F63", "#A78BFA"), ("#5B2333", "#FDA4AF"),
    ("#1F4D3A", "#86EFAC"), ("#4A3B1F", "#FCD34D"), ("#263238", "#90CAF9"), ("#3E2C41", "#F0ABFC"),
    ("#123C69", "#FBBF24"), ("#2D3E50", "#F97316"),
]


def _font(name, size):
    try:
        return ImageFont.truetype(str(ASSETS / name), size)
    except OSError:
        return ImageFont.load_default()


def make_cover(title, author, edition="", label="", key=None):
    """Return PNG bytes for a simple typographic cover."""
    digest = int(hashlib.sha1((key or title).encode(), usedforsecurity=False).hexdigest(), 16)
    bg, accent = PALETTE[digest % len(PALETTE)]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    # Geometric motif: offset circles and a band, varied per title.
    r = 95 + digest % 45
    cx, cy = W - 70 - digest % 90, 430 + digest % 30
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent, width=3)
    d.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), fill=accent)
    d.rectangle((0, H - 150, W, H), fill="#0B1220")
    d.rectangle((40, 58, 110, 64), fill=accent)
    if label:
        d.text((40, 30), label.upper(), font=_font("Inter-Medium.otf", 17), fill="#CBD5E1")
    size = 44 if len(title) < 28 else 36 if len(title) < 50 else 30
    lines = textwrap.wrap(title, width=max(12, int(560 / size)))[:5]
    y = 84
    for line in lines:
        d.text((40, y), line, font=_font("Inter-Bold.otf", size), fill="#FFFFFF")
        y += int(size * 1.18)
    d.text((40, H - 112), author[:34], font=_font("Inter-Medium.otf", 22), fill="#F1F5F9")
    if edition:
        d.text((40, H - 72), f"{edition} edition" if edition[0].isdigit() else edition,
               font=_font("Inter-Medium.otf", 18), fill=accent)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
