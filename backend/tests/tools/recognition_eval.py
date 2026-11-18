"""Reproducible OCR + candidate-matching evaluation on the labelled FICTIONAL dataset.

Usage (from ``backend/``; needs the Tesseract binary with ``tur`` data and a PostgreSQL URL
whose user may CREATE DATABASE — a disposable database is created and dropped)::

    TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db \\
        python -m tests.tools.recognition_eval [--report report.json]

Metrics (all measured, nothing estimated):
- ocr_token_recall      share of the rendered words found in the usable OCR text
- retrieval_recall      expected / acceptable product present among the candidates
- top1 / top3_accuracy  expected product ranked first / within the first three
- status_accuracy       returned status equals the labelled status
- ambiguous_handled     labelled "needs_confirmation" cases not auto-matched
- false_positives       a "matched" result whose product is not the labelled one (including
                        any "matched" on cases labelled not_recognized) — a serious failure
- unexpected_candidates candidates returned for cases labelled not_recognized
- latency_ms            OCR + matching time per case on this machine

These numbers describe this synthetic fixture set only. They are NOT a measure of real-world
medication package recognition accuracy.
"""

import argparse
import json
import os
import statistics
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.services.medications.normalization import normalize_name
from app.services.recognition.images import ImageLimits, prepare_image
from app.services.recognition.ocr import OcrProvider, TesseractOcrProvider
from app.services.recognition.service import match_candidates
from app.services.recognition.text import normalize_lines

DATASET_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "recognition"
LIMITS = ImageLimits(max_bytes=8 * 1024 * 1024, max_pixels=40_000_000, max_side=2400, min_side=64)


def _words(text: str) -> list[str]:
    return [
        w for w in "".join(c if c.isalnum() else " " for c in normalize_name(text)).split() if w
    ]


def evaluate(
    session: Session,
    provider: OcrProvider,
    product_ids: dict[str, uuid.UUID],
    dataset_dir: Path = DATASET_DIR,
    timeout_seconds: float = 20.0,
) -> dict[str, Any]:
    labels = json.loads((dataset_dir / "labels.json").read_text(encoding="utf-8"))
    names = {value: key for key, value in product_ids.items()}
    cases: list[dict[str, Any]] = []
    for label in labels["cases"]:
        started = time.monotonic()
        image = prepare_image(
            (dataset_dir / label["file"]).read_bytes(), label["content_type"], LIMITS
        )
        lines: list[str] = []
        rotation = 0
        if not image.blank:
            ocr = provider.recognize(image, timeout_seconds=timeout_seconds)
            lines, rotation = ocr.usable_lines, ocr.rotation_degrees
        status, candidates, _ = match_candidates(session, normalize_lines(lines))
        latency = round((time.monotonic() - started) * 1000)

        expected_words = [w for line in label["text"] for w in _words(line)]
        found = {w for line in lines for w in _words(line)}
        recall = (
            sum(1 for w in expected_words if w in found) / len(expected_words)
            if expected_words
            else None
        )
        ranked = [names.get(c.product.id, str(c.product.id)) for c in candidates]
        cases.append(
            {
                "id": label["id"],
                "expected_status": label["expected_status"],
                "status": status,
                "expected_product": label["expected_product"],
                "acceptable_products": label["acceptable_products"],
                "candidates": ranked,
                "top_level": candidates[0].level if candidates else None,
                "ocr_token_recall": recall,
                "rotation_degrees": rotation,
                "latency_ms": latency,
            }
        )
    return {
        "dataset": labels["description"],
        "font": labels["font"],
        **summarize(cases),
        "cases": cases,
    }


def summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    def share(hits: int, total: int) -> float | None:
        return round(hits / total, 3) if total else None

    with_expected = [c for c in cases if c["expected_product"]]
    with_target = [c for c in cases if c["expected_product"] or c["acceptable_products"]]
    ambiguous = [c for c in cases if c["expected_status"] == "needs_confirmation"]
    negatives = [c for c in cases if c["expected_status"] == "not_recognized"]
    recalls = [c["ocr_token_recall"] for c in cases if c["ocr_token_recall"] is not None]
    false_positives = [
        c["id"]
        for c in cases
        if c["status"] == "matched"
        and (not c["candidates"] or c["candidates"][0] != c["expected_product"])
    ]
    latencies = [c["latency_ms"] for c in cases]
    return {
        "case_count": len(cases),
        "ocr_token_recall": round(statistics.mean(recalls), 3) if recalls else None,
        "retrieval_recall": share(
            sum(
                1
                for c in with_target
                if {c["expected_product"], *c["acceptable_products"]} & set(c["candidates"])
            ),
            len(with_target),
        ),
        "top1_accuracy": share(
            sum(1 for c in with_expected if c["candidates"][:1] == [c["expected_product"]]),
            len(with_expected),
        ),
        "top3_accuracy": share(
            sum(1 for c in with_expected if c["expected_product"] in c["candidates"][:3]),
            len(with_expected),
        ),
        "status_accuracy": share(
            sum(1 for c in cases if c["status"] == c["expected_status"]), len(cases)
        ),
        "ambiguous_handled": share(
            sum(1 for c in ambiguous if c["status"] == "needs_confirmation"), len(ambiguous)
        ),
        "false_positives": false_positives,
        "unexpected_candidates": [c["id"] for c in negatives if c["candidates"]],
        "latency_ms": {
            "mean": round(statistics.mean(latencies)) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
    }


def _print(report: dict[str, Any]) -> None:
    print(f"Dataset: {report['dataset']} (font: {report['font']}, {report['case_count']} cases)")
    print("NOTE: synthetic fixtures only - not real-world package recognition accuracy.\n")
    print(f"{'case':<32} {'expected':<19} {'status':<19} {'top':<8} {'recall':>6} {'ms':>6}")
    for case in report["cases"]:
        recall = "-" if case["ocr_token_recall"] is None else f"{case['ocr_token_recall']:.2f}"
        top = case["top_level"] or "-"
        print(
            f"{case['id']:<32} {case['expected_status']:<19} {case['status']:<19} "
            f"{top:<8} {recall:>6} {case['latency_ms']:>6}"
        )
    print()
    for key in (
        "ocr_token_recall",
        "retrieval_recall",
        "top1_accuracy",
        "top3_accuracy",
        "status_accuracy",
        "ambiguous_handled",
        "false_positives",
        "unexpected_candidates",
        "latency_ms",
    ):
        print(f"{key:<22}: {report[key]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, help="Also write the full report as JSON.")
    args = parser.parse_args(argv)
    if not os.environ.get("TEST_DATABASE_URL"):
        print("TEST_DATABASE_URL is required (a disposable database is created).", file=sys.stderr)
        return 2

    from alembic import command

    from app.db.session import create_db_engine
    from tests.factories import make_settings
    from tests.fixtures.recognition_catalog import seed_recognition_catalog
    from tests.integration.conftest import _temporary_database, alembic_config

    with _temporary_database("recognition_eval") as url:
        command.upgrade(alembic_config(url), "head")
        engine = create_db_engine(make_settings(database_url=url))
        try:
            with Session(engine) as session:
                product_ids = seed_recognition_catalog(session)
                session.commit()
                report = evaluate(session, TesseractOcrProvider(), product_ids)
        finally:
            engine.dispose()
    _print(report)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if report["false_positives"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
