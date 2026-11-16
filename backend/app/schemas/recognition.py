"""Response schemas for photo recognition.

OCR observations, matching evidence, candidate records and the overall status are separate
objects. Candidates expose only public catalogue fields (no import provenance). There is no
numeric match score: ``match_level`` names the evidence that was actually observed.
"""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.models import ProductStatus
from app.services.recognition.ocr import BoundingBox as OcrBox
from app.services.recognition.ranking import Candidate
from app.services.recognition.service import RecognitionOutcome

DISCLAIMER = (
    "Bu sonuç ambalaj metninin otomatik okunmasına ve katalog eşleştirmesine dayanır; tıbbi "
    "doğrulama değildir. Kutudaki ad, güç ve formu kendiniz karşılaştırıp onaylayın."
)


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_box(cls, box: OcrBox | None) -> "BoundingBox | None":
        return cls(x=box.x, y=box.y, width=box.width, height=box.height) if box else None


class OcrWord(BaseModel):
    text: str
    confidence: float | None = Field(
        description="Per-word confidence exactly as supplied by the OCR engine (Tesseract, "
        "0-100). Not a probability; null if the engine supplies none."
    )
    bbox: BoundingBox | None
    used_as_evidence: bool = Field(description="Above the minimum confidence used for matching.")


class OcrLine(BaseModel):
    text: str
    bbox: BoundingBox | None = Field(description="Pixels in the processed (rotated) image.")
    words: list[OcrWord]


class OcrObservations(BaseModel):
    provider: str
    provider_version: str | None
    languages: str
    status: Literal["text_found", "no_text", "skipped"]
    skipped_reason: str | None = None
    rotation_degrees: int = Field(description="Counter-clockwise rotation applied before OCR.")
    duration_ms: int
    lines: list[OcrLine]


class MatchEvidence(BaseModel):
    brand: bool = Field(description="Brand name visible (exact, whole words).")
    strength: bool = Field(description="This product's strength text visible.")
    pharmaceutical_form: bool = Field(description="This product's form visible.")
    active_ingredients: list[str] = Field(description="Active ingredient names visible.")
    all_active_ingredients: bool
    manufacturer: bool


class RecognitionCandidate(BaseModel):
    product_id: uuid.UUID
    medication_id: uuid.UUID
    brand_name: str
    manufacturer: str | None
    strength: str
    pharmaceutical_form: str
    package_description: str | None
    status: ProductStatus
    active_ingredients: list[str]
    match_level: Literal["exact", "partial", "weak"] = Field(
        description="exact: brand + strength + form visible; partial: brand + strength or "
        "form (or all ingredients + strength + form); weak: brand or ingredient only."
    )
    evidence: MatchEvidence

    @classmethod
    def from_candidate(cls, candidate: Candidate) -> "RecognitionCandidate":
        product, evidence = candidate.product, candidate.evidence
        return cls(
            product_id=product.id,
            medication_id=product.medication_id,
            brand_name=product.medication.brand_name,
            manufacturer=product.medication.manufacturer,
            strength=product.strength,
            pharmaceutical_form=product.pharmaceutical_form,
            package_description=product.package_description,
            status=product.status,
            active_ingredients=sorted(
                link.active_ingredient.name for link in product.active_ingredients
            ),
            match_level=candidate.level,
            evidence=MatchEvidence(
                brand=evidence.brand,
                strength=evidence.strength,
                pharmaceutical_form=evidence.pharmaceutical_form,
                active_ingredients=evidence.active_ingredients,
                all_active_ingredients=evidence.all_active_ingredients,
                manufacturer=evidence.manufacturer,
            ),
        )


class ObservedText(BaseModel):
    strengths: list[str] = Field(description="Strength expressions visible in the text.")


class ProcessedImage(BaseModel):
    source_format: Literal["JPEG", "PNG"]
    original_width: int
    original_height: int
    width: int
    height: int


class RecognitionResponse(BaseModel):
    status: Literal["matched", "needs_confirmation", "not_recognized"] = Field(
        description="matched: exactly one exact candidate (still requires user confirmation); "
        "needs_confirmation: several or only partial candidates; not_recognized: none."
    )
    reason: Literal["blank_image", "no_text", "no_catalog_match"] | None
    candidates: list[RecognitionCandidate]
    candidates_truncated: bool
    observed: ObservedText
    ocr: OcrObservations
    image: ProcessedImage
    processing_ms: int
    disclaimer: str = DISCLAIMER

    @classmethod
    def from_outcome(cls, outcome: RecognitionOutcome) -> "RecognitionResponse":
        ocr = outcome.ocr
        if ocr.skipped_reason:
            ocr_status: Literal["text_found", "no_text", "skipped"] = "skipped"
        else:
            ocr_status = "text_found" if ocr.has_text else "no_text"
        image = outcome.image
        return cls(
            status=outcome.status,
            reason=outcome.reason,  # type: ignore[arg-type]
            candidates=[RecognitionCandidate.from_candidate(c) for c in outcome.candidates],
            candidates_truncated=outcome.candidates_truncated,
            observed=ObservedText(strengths=outcome.strengths_seen),
            ocr=OcrObservations(
                provider=ocr.provider,
                provider_version=ocr.provider_version,
                languages=ocr.languages,
                status=ocr_status,
                skipped_reason=ocr.skipped_reason,
                rotation_degrees=ocr.rotation_degrees,
                duration_ms=ocr.duration_ms,
                lines=[
                    OcrLine(
                        text=line.text,
                        bbox=BoundingBox.from_box(line.bbox),
                        words=[
                            OcrWord(
                                text=word.text,
                                confidence=word.confidence,
                                bbox=BoundingBox.from_box(word.bbox),
                                used_as_evidence=word.usable,
                            )
                            for word in line.words
                        ],
                    )
                    for line in ocr.lines
                ],
            ),
            image=ProcessedImage(
                source_format=image.source_format,  # type: ignore[arg-type]
                original_width=image.original_width,
                original_height=image.original_height,
                width=image.width,
                height=image.height,
            ),
            processing_ms=outcome.processing_ms,
        )
