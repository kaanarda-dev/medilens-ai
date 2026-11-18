"""Generate the EXPLICITLY FICTIONAL, labelled photo-recognition dataset.

Every brand, ingredient and text is invented (see tests/fixtures/fictional_catalog.py and
``seed_recognition_catalog`` below); the images are plain rendered text on a flat
background and do not imitate any real package or official document. They exercise OCR
and matching mechanics only — results on them say nothing about real-world package
recognition accuracy.

Run from ``backend/``::

    python -m tests.fixtures.recognition.generate

The committed PNG/JPEG files and ``labels.json`` were produced with this script; the font
used is recorded in labels.json. Re-running on another system may use a different font.
"""

import json
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/Library/Fonts/Arial.ttf",
)
WIDTH, HEIGHT = 1200, 800

# (id, lines, options, label)
CASES: list[dict[str, Any]] = [
    {
        "id": "clear_exact",
        "lines": [
            "KURGULİN",
            "500 mg",
            "Film Kaplı Tablet",
            "20 film kaplı tablet",
            "Kurgusal örnek ambalaj",
        ],
        "expected_status": "matched",
        "expected_product": "kurgulin_500",
    },
    {
        "id": "clear_exact_jpeg",
        "lines": ["KURGULİN", "500 mg", "Film Kaplı Tablet", "Kurgusal örnek ambalaj"],
        "format": "JPEG",
        "expected_status": "matched",
        "expected_product": "kurgulin_500",
    },
    {
        "id": "turkish_characters",
        "lines": ["ŞİMDİKURGU", "40 mg", "Film Kaplı Tablet", "Çizgimol 40 mg"],
        "expected_status": "matched",
        "expected_product": "simdikurgu_40_film",
    },
    {
        "id": "rotated_90",
        "lines": ["KURGULİN", "500 mg", "Film Kaplı Tablet", "Kurgusal örnek ambalaj"],
        "rotate": 90,
        "expected_status": "matched",
        "expected_product": "kurgulin_500",
    },
    {
        "id": "low_contrast",
        "lines": ["KURGULİN", "500 mg", "Film Kaplı Tablet"],
        "background": 205,
        "ink": 150,
        "expected_status": "matched",
        "expected_product": "kurgulin_500",
    },
    {
        "id": "multiple_regions",
        "layout": "regions",
        "lines": [
            "KURGULİN",
            "250 mg",
            "Film Kaplı Tablet",
            "Reçete ile satılır.",
            "25°C altındaki oda sıcaklığında saklayınız.",
            "Kurgusal örnek ambalaj",
        ],
        "expected_status": "matched",
        "expected_product": "kurgulin_250",
    },
    {
        "id": "missing_strength",
        "lines": ["KURGULİN", "Film Kaplı Tablet"],
        "expected_status": "needs_confirmation",
        "acceptable_products": ["kurgulin_250", "kurgulin_500"],
    },
    {
        "id": "conflicting_strengths",
        "lines": ["KURGULİN", "250 mg", "500 mg", "Film Kaplı Tablet"],
        "expected_status": "needs_confirmation",
        "acceptable_products": ["kurgulin_250", "kurgulin_500"],
    },
    {
        "id": "same_brand_other_form",
        "lines": ["ŞİMDİKURGU", "40 mg", "Efervesan Tablet"],
        "expected_status": "matched",
        "expected_product": "simdikurgu_40_effervescent",
    },
    {
        "id": "syrup_form",
        "lines": ["KURGULİN", "125 mg/5 ml", "Şurup", "100 ml şişe"],
        "expected_status": "matched",
        "expected_product": "kurgulin_syrup",
    },
    {
        "id": "similar_brand_in_catalogue",
        "lines": ["KURGULİNE", "10 mg", "Tablet"],
        "expected_status": "matched",
        "expected_product": "kurguline_10",
    },
    {
        "id": "similar_brand_not_in_catalogue",
        "lines": ["KURGULIM", "500 mg", "Film Kaplı Tablet"],
        "expected_status": "not_recognized",
    },
    {
        "id": "active_ingredient_only",
        "lines": ["Fiktivol 500 mg", "Film Kaplı Tablet"],
        "expected_status": "needs_confirmation",
        "expected_product": "kurgulin_500",
        "acceptable_products": ["kurgulin_500"],
    },
    {
        "id": "combination_product",
        "lines": ["DEMOKOMBİN", "200 mg + 50 mg", "Tablet", "Demozin / Örnekamid"],
        "expected_status": "matched",
        "expected_product": "demokombin",
    },
    {
        "id": "unknown_medication",
        "lines": ["BİLİNMEZOL", "10 mg", "Tablet"],
        "expected_status": "not_recognized",
    },
    {"id": "blank_image", "kind": "blank", "expected_status": "not_recognized"},
    {"id": "unrelated_shapes", "kind": "shapes", "expected_status": "not_recognized"},
    {"id": "random_noise", "kind": "noise", "expected_status": "not_recognized"},
]


def _font_path() -> str:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("No TrueType font with Turkish glyphs found (DejaVuSans or Arial).")


def render(case: dict[str, Any], font_path: str) -> Image.Image:
    kind = case.get("kind", "text")
    background = case.get("background", 250)
    image = Image.new("L", (WIDTH, HEIGHT), background)
    draw = ImageDraw.Draw(image)
    if kind == "blank":
        return image
    if kind == "shapes":
        for index in range(8):
            x, y = 80 + index * 130, 150 + (index % 3) * 160
            draw.ellipse((x, y, x + 110, y + 110), outline=40, width=6)
            draw.rectangle((x + 20, y + 300, x + 90, y + 420), fill=90)
        return image
    if kind == "noise":
        rng = random.Random(7)  # deterministic; small because noise does not compress
        size = (480, 320)
        return Image.frombytes(
            "L", size, bytes(rng.randrange(256) for _ in range(size[0] * size[1]))
        )

    ink = case.get("ink", 15)
    lines: list[str] = case["lines"]
    if case.get("layout") == "regions":
        positions = [
            (70, 60, 96),
            (70, 190, 64),
            (70, 290, 52),
            (640, 470, 34),
            (70, 560, 30),
            (70, 700, 30),
        ]
        for text, (x, y, size) in zip(lines, positions, strict=True):
            draw.text((x, y), text, fill=ink, font=ImageFont.truetype(font_path, size))
    else:
        y = 90
        for index, text in enumerate(lines):
            size = 96 if index == 0 else 56
            draw.text((80, y), text, fill=ink, font=ImageFont.truetype(font_path, size))
            y += size + 48
    if case.get("rotate"):
        image = image.rotate(case["rotate"], expand=True, fillcolor=background)
    return image


def main() -> None:
    font_path = _font_path()
    labels = []
    for case in CASES:
        image_format = case.get("format", "PNG")
        filename = f"{case['id']}.{'jpg' if image_format == 'JPEG' else 'png'}"
        image = render(case, font_path)
        if image_format == "JPEG":
            image.convert("RGB").save(HERE / filename, format="JPEG", quality=85)
        else:
            image.save(HERE / filename, format="PNG", optimize=True)
        labels.append(
            {
                "id": case["id"],
                "file": filename,
                "content_type": "image/jpeg" if image_format == "JPEG" else "image/png",
                "text": case.get("lines", []),
                "expected_status": case["expected_status"],
                "expected_product": case.get("expected_product"),
                "acceptable_products": case.get("acceptable_products", []),
            }
        )
    payload = {
        "description": "EXPLICITLY FICTIONAL synthetic packaging text images (tests only).",
        "font": Path(font_path).name,
        "cases": labels,
    }
    (HERE / "labels.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(labels)} cases to {HERE}")


if __name__ == "__main__":
    main()
