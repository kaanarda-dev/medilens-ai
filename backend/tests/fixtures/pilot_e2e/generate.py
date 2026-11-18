"""Generate the EXPLICITLY FICTIONAL package images of the pilot end-to-end test.

"PİLOTKURGU" and "BİLİNMEZKURGU" are invented names; the images are plain rendered text on a
flat background (same renderer as the recognition dataset) and do not imitate any real
package. Run from ``backend/``::

    python -m tests.fixtures.pilot_e2e.generate

The committed PNG files were produced with this script (font: arial.ttf, like the recognition
dataset); committing them keeps the test independent of the fonts installed on a machine.
"""

from pathlib import Path

from tests.fixtures.recognition.generate import _font_path, render

HERE = Path(__file__).parent

IMAGES: dict[str, list[str]] = {
    # Brand + strength + form of exactly one catalogue product.
    "pilotkurgu_500": ["PİLOTKURGU", "500 mg", "Film Kaplı Tablet", "Kurgusal örnek ambalaj"],
    # Brand + form only: two strengths of the same brand remain possible.
    "pilotkurgu_no_strength": ["PİLOTKURGU", "Film Kaplı Tablet", "Kurgusal örnek ambalaj"],
    # A name that is not in the catalogue.
    "unknown_brand": ["BİLİNMEZKURGU", "5 mg", "Tablet", "Kurgusal örnek ambalaj"],
}


def main() -> None:
    font_path = _font_path()
    for name, lines in IMAGES.items():
        render({"lines": lines}, font_path).save(HERE / f"{name}.png", format="PNG", optimize=True)
    print(f"Wrote {len(IMAGES)} images to {HERE} using {Path(font_path).name}")


if __name__ == "__main__":
    main()
