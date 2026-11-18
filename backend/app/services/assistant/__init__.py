"""Source-grounded medication question answering (Milestone 8).

Pipeline (one module per stage):

    questions   validate and normalize the question
    safety      request classification (personal / emergency / out of scope) and final
                response checks
    documents   product context + eligible documents (current, verified, published only)
    passages    retrieval units cut from DocumentSection text (offsets, never rewritten)
    topics      question topic -> standard KT / KÜB section numbers
    retrieval   Retriever protocol; implemented: product-scoped lexical BM25 (Turkish-aware)
    evidence    passage selection, sufficiency and conflict checks
    generation  AnswerGenerator protocol: extractive (default) and optional LLM
    citations   structured references and their validation
    service     orchestration, time budget, content-free logging

See docs/medication-rag.md.
"""
