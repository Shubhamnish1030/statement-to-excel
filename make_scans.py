"""Make hard versions of the clean sample PDFs, to test what real client documents look like.

    python make_scans.py      # needs samples/*.pdf from make_samples.py

For each sample it writes two image-only PDFs (no text layer, so the model has to read pixels):
  *_scan.pdf   office scanner: grey, 150 dpi, tilted, speckled, heavy JPEG compression
  *_photo.pdf  phone photo: low resolution, perspective skew, shadow across the page, warm tint
The truth JSON is copied for each, so score.py works on them unchanged.
"""
import io
import random
import shutil
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

S = Path("samples")


def render(pdf, dpi):
    return [Image.open(io.BytesIO(p.get_pixmap(dpi=dpi).tobytes("png"))).convert("RGB")
            for p in pymupdf.open(pdf)]


def jpeg(img, q):
    b = io.BytesIO(); img.save(b, "JPEG", quality=q); b.seek(0)
    return Image.open(b).convert("RGB")


def scan(img, rng):
    g = img.convert("L").rotate(rng.uniform(-1.5, 1.5), expand=True, fillcolor=245)
    a = np.asarray(g, dtype=np.float32)
    a += rng.normal(0, 12, a.shape)                          # sensor noise
    specks = rng.random(a.shape) < 0.002
    a[specks] = 30                                           # dust
    g = Image.fromarray(a.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    return jpeg(g.convert("RGB"), 35)


def perspective_coeffs(src, dst):
    m = []
    for (x, y), (u, v) in zip(dst, src):
        m += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    return np.linalg.solve(np.array(m, float), np.array(src, float).reshape(8))


def photo(img, rng):
    w, h = img.size
    j = lambda: rng.uniform(0.02, 0.06)
    dst = [(w * j(), h * j()), (w * (1 - j()), h * j() * 0.5), (w * (1 - j() * 0.5), h * (1 - j())), (w * j() * 0.7, h * (1 - j() * 0.4))]
    out = img.transform((w, h), Image.PERSPECTIVE, perspective_coeffs([(0, 0), (w, 0), (w, h), (0, h)], dst),
                        Image.BICUBIC, fillcolor=(90, 80, 70))   # desk showing around the page
    a = np.asarray(out, dtype=np.float32)
    shade = np.linspace(1.0, 0.55, w)[None, :, None] * np.linspace(0.9, 1.0, h)[:, None, None]
    a = a * shade * np.array([1.0, 0.95, 0.85])                  # shadow + warm indoor light
    a += rng.normal(0, 6, a.shape)
    out = Image.fromarray(a.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    return jpeg(out, 50)


def save_pdf(pages, path):
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=150)


if __name__ == "__main__":
    rng = np.random.default_rng(7); random.seed(7)
    for pdf in sorted(S.glob("*.pdf")):
        if pdf.stem.endswith(("_scan", "_photo")):
            continue
        for kind, dpi, fn in [("scan", 150, scan), ("photo", 110, photo)]:
            out = S / f"{pdf.stem}_{kind}.pdf"
            save_pdf([fn(p, rng) for p in render(pdf, dpi)], out)
            shutil.copy(pdf.with_suffix(".truth.json"), S / f"{pdf.stem}_{kind}.truth.json")
            print("wrote", out)
