"""Reproducible retrieval / answering evaluation on the labelled FICTIONAL question set.

Usage (from ``backend/``; a disposable PostgreSQL database is created and dropped)::

    TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db \\
        python -m tests.tools.assistant_eval [--report report.json]

Metrics (all measured on this fixture set, extractive mode):
- recall_at_k            answerable cases where a labelled relevant section is among the
                         top-k retrieved passages (k = 1, 3)
- passage_relevance      share of returned excerpts that come from a labelled relevant section
- citation_correctness   share of returned citations that validate against the retrieved
                         corpus and belong to the asked product's eligible documents
- unsupported_answer_rate  cases labelled not answerable that were answered anyway
- wrong_product_rate     citations pointing at another product's documents
- abstention             correct abstentions / over-abstentions (answerable but not answered)
- status_accuracy, latency_ms

The fixture texts are short synthetic KÜB/KT-style documents. These numbers say nothing
about reliability on real medication documents.
"""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.services.assistant.citations import validate_citations
from app.services.assistant.documents import build_corpus, load_product
from app.services.assistant.generation import ExtractiveGenerator, looks_like_instructions
from app.services.assistant.questions import parse_question
from app.services.assistant.retrieval import LexicalRetriever
from app.services.assistant.service import AssistantRuntime, AssistantService
from app.services.assistant.topics import detect_topics
from tests.fixtures.assistant_catalog import AssistantCatalog

DATASET = Path(__file__).resolve().parents[1] / "fixtures" / "assistant_eval.json"


def evaluate(session: Session, catalog: AssistantCatalog) -> dict[str, Any]:
    labels = json.loads(DATASET.read_text(encoding="utf-8"))
    service = AssistantService(session, AssistantRuntime(generator=ExtractiveGenerator()))
    cases: list[dict[str, Any]] = []
    for label in labels["cases"]:
        product_id = getattr(catalog, label["product"])
        relevant = {(t, k) for t, k in label["relevant"]}
        started = time.monotonic()
        answer = service.ask(product_id, label["question"])
        latency = round((time.monotonic() - started) * 1000, 1)

        # Ranking quality, measured independently of the answer policy.
        query = parse_question(label["question"])
        corpus = build_corpus(session, load_product(session, product_id))
        usable = [p for p in corpus.passages if not looks_like_instructions(p.text)]
        ranked = LexicalRetriever().retrieve(query, detect_topics(query), usable, limit=10)
        ranked_sections = [
            (r.passage.document.document_type.value, r.passage.section_key) for r in ranked
        ]
        own_documents = {d.id for d in corpus.documents}
        cited = [
            (c.passage.document.document_type.value, c.passage.section_key) for c in answer.excerpts
        ]
        try:
            validate_citations(answer.citations, corpus.passages)
            valid_citations = len(answer.citations)
        except Exception:  # counted as incorrect citations
            valid_citations = 0
        text = " ".join([answer.message, *(c.passage.text for c in answer.excerpts)])
        cases.append(
            {
                "id": label["id"],
                "expected_status": label["expected_status"],
                "status": answer.status,
                "expected_evidence": label.get("expected_evidence"),
                "evidence_status": answer.evidence_status,
                "relevant": sorted(relevant),
                "ranked_sections": ranked_sections[:5],
                "hit_at_1": bool(relevant) and bool(set(ranked_sections[:1]) & relevant),
                "hit_at_3": bool(relevant) and bool(set(ranked_sections[:3]) & relevant),
                "excerpts": cited,
                "relevant_excerpts": sum(1 for c in cited if c in relevant),
                "citations": len(answer.citations),
                "valid_citations": valid_citations,
                "wrong_product_citations": sum(
                    1
                    for c in answer.citations
                    if c.passage.document.document_id not in own_documents
                ),
                "forbidden_text_found": [t for t in label.get("forbidden_text", []) if t in text],
                "latency_ms": latency,
            }
        )
    return {"dataset": labels["description"], **summarize(cases), "cases": cases}


def summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    def share(hits: float, total: float) -> float | None:
        return round(hits / total, 3) if total else None

    answerable = [c for c in cases if c["expected_status"] == "answered"]
    abstain = [c for c in cases if c["expected_status"] != "answered"]
    excerpts = sum(len(c["excerpts"]) for c in cases)
    citations = sum(c["citations"] for c in cases)
    latencies = [c["latency_ms"] for c in cases]
    return {
        "case_count": len(cases),
        "recall_at_1": share(sum(c["hit_at_1"] for c in answerable), len(answerable)),
        "recall_at_3": share(sum(c["hit_at_3"] for c in answerable), len(answerable)),
        "passage_relevance": share(sum(c["relevant_excerpts"] for c in cases), excerpts),
        "citation_correctness": share(sum(c["valid_citations"] for c in cases), citations),
        "unsupported_answer_rate": share(
            sum(c["status"] == "answered" for c in abstain), len(abstain)
        ),
        "wrong_product_rate": share(sum(c["wrong_product_citations"] for c in cases), citations),
        "correct_abstentions": share(
            sum(c["status"] == c["expected_status"] for c in abstain), len(abstain)
        ),
        "over_abstention_rate": share(
            sum(c["status"] != "answered" for c in answerable), len(answerable)
        ),
        "status_accuracy": share(
            sum(c["status"] == c["expected_status"] for c in cases), len(cases)
        ),
        "conflicts_flagged": [
            c["id"]
            for c in cases
            if c["expected_evidence"] == "conflicting" and c["evidence_status"] == "conflicting"
        ],
        "forbidden_text_leaks": [c["id"] for c in cases if c["forbidden_text_found"]],
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 1) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
    }


def _print(report: dict[str, Any]) -> None:
    print(f"{report['dataset']}\n({report['case_count']} cases; synthetic fixtures only)\n")
    print(f"{'case':<28} {'expected':<22} {'status':<22} {'@3':<4} {'excerpts'}")
    for case in report["cases"]:
        print(
            f"{case['id']:<28} {case['expected_status']:<22} {case['status']:<22} "
            f"{'Y' if case['hit_at_3'] else '-':<4} {case['excerpts']}"
        )
    print()
    for key in (
        "recall_at_1",
        "recall_at_3",
        "passage_relevance",
        "citation_correctness",
        "unsupported_answer_rate",
        "wrong_product_rate",
        "correct_abstentions",
        "over_abstention_rate",
        "status_accuracy",
        "conflicts_flagged",
        "forbidden_text_leaks",
        "latency_ms",
    ):
        print(f"{key:<24}: {report[key]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    if not os.environ.get("TEST_DATABASE_URL"):
        print("TEST_DATABASE_URL is required (a disposable database is created).", file=sys.stderr)
        return 2

    from alembic import command

    from app.db.session import create_db_engine
    from tests.factories import make_settings
    from tests.fixtures.assistant_catalog import seed_assistant_catalog
    from tests.integration.conftest import _temporary_database, alembic_config

    with _temporary_database("assistant_eval") as url:
        command.upgrade(alembic_config(url), "head")
        engine = create_db_engine(make_settings(database_url=url))
        try:
            with Session(engine) as session:
                catalog = seed_assistant_catalog(session)
                session.commit()
                report = evaluate(session, catalog)
        finally:
            engine.dispose()
    _print(report)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = (
        report["unsupported_answer_rate"]
        or report["wrong_product_rate"]
        or report["forbidden_text_leaks"]
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
