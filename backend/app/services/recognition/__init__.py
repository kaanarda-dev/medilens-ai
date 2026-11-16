"""Photo-based medication recognition foundation (Milestone 7).

Pipeline (one module per stage):

    images   → validate and preprocess the photo in memory
    ocr      → OCR text observations (OcrProvider; implemented: self-hosted Tesseract)
    text     → normalization with the catalogue's normalize_name, evidence primitives
    (repository) MedicationRepository.find_products_by_names → candidate retrieval
    ranking  → evidence levels, deterministic ranking, classification
    service  → orchestration, concurrency limit, content-free logging

User confirmation happens in the mobile app; nothing here selects a product on its own.
See docs/photo-recognition.md.
"""
