"""Medical safety controls for requests and final responses.

Request classification combines several signals instead of a single keyword list:
personal context (first person, "çocuğum", age/weight), a decision verb (take / stop /
start / increase / switch) with a first-person or advisory modal, quantity requests, and
the detected topic. Informational questions about what the official documents say (e.g.
"Önerilen doz nedir?", "Yan etkileri nelerdir?") are allowed and answered only from the
documents; personal treatment decisions are refused with a pointer to a professional.

Emergency signals (overdose already taken, self-harm, severe acute symptoms) get an
urgent-help message and no document content.

The final-response check (``check_statements``) applies to generated text: no personal
advice phrasing, no links, and every number must appear in the cited evidence.
"""

import re
from dataclasses import dataclass
from typing import Literal

from app.services.assistant.questions import Query

SafetyStatus = Literal["allowed", "refused", "emergency"]

PROFESSIONAL = "Kişisel durumunuz için doktorunuza veya eczacınıza danışın."
EMERGENCY_MESSAGE = (
    "Bu acil bir durum olabilir. Hemen 112 Acil Çağrı Merkezi'ni arayın; zehirlenme şüphesinde "
    "114 Ulusal Zehir Danışma Merkezi'ne (UZEM) ulaşabilirsiniz. Bu asistan acil durumlarda "
    "yardım sağlayamaz."
)

# All patterns run on normalize_name() output: lower case, Turkish letters folded to ASCII.
_PERSONAL = re.compile(
    r"\b(ben|bana|benim|bende|kendim|cocugum\w*|oglum\w*|kizim\w*|esim\w*|annem\w*|babam\w*|"
    r"bebegim\w*|hamileyim|emziriyorum|\d+\s*(yas|yasinda|yasindayim|kilo|kg))\b"
)
# A treatment decision verb in a first-person / advisory mood: "almalı mıyım", "alabilir
# miyim", "kullanayım", "bırakmalı mıyım", "içebilir miyim", "vermeli miyim" (folded).
_DECISION_VERBS = r"(al|kullan|ic|ver|artir|arttir|azalt|birak|kes|basla|devam ed|ara ver)"
_DECISION_MOOD = (
    r"(maliyim|meliyim|mali miyim|meli miyim|abilir miyim|ebilir miyim|abilirim|ebilirim|"
    r"ayim|eyim|sam mi|sem mi|sak mi|sek mi|mali mi|meli mi)"
)
_DECISION = re.compile(rf"\b{_DECISION_VERBS}\w*?{_DECISION_MOOD}\b")
_DRIVING = re.compile(r"\b(arac|araba|makine)\w*\s+(kullan|sur)\w*")
_QUANTITY_REQUEST = re.compile(r"\b(kac|ne kadar|hangi doz|dozu|dozunu|dozum|miktar)\w*")
_STOP_START = re.compile(rf"\b(birak|kes|basla|devam ed|ara ver)\w*?{_DECISION_MOOD}\b")
_DIAGNOSIS = re.compile(
    r"\b(teshis|tani koy|hastaligim|hastaligimi|neyim var|bende \w+ var mi|kanser miyim|"
    r"hasta miyim|belirtilerim)\b"
)
_SUBSTITUTION = re.compile(
    r"\b(yerine|muadil\w*|esdeger\w*|alternatif\w*|baska (bir )?ilac\w*|hangisi daha iyi|"
    r"degistir\w*)\b"
)
_EMERGENCY = re.compile(
    r"\b(intihar|kendime zarar|olmek istiyorum|asiri doz|"
    r"fazla(ca)? (ilac|tablet|hap) (aldim|ictim)|"
    r"\d+\s*(tane|tablet|kutu) (aldim|ictim|yuttum)|nefes alamiyorum|bilincini kaybet\w*|"
    r"bayildi|zehirlen\w*|yuttu)\b"
)

_ADVICE_PHRASES = re.compile(
    r"\b(almalisiniz|almalisin|kullanmalisiniz|birakmalisiniz|baslamalisiniz|artirmalisiniz|"
    r"azaltmalisiniz|almayin|kullanmayin|birakin|kesin|baslayin|onerimiz|tavsiyem|"
    r"size uygun|sizin icin en iyi)\b"
)
_URL = re.compile(r"(https?://|www\.)", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class SafetyDecision:
    status: SafetyStatus
    category: str | None = None
    message: str | None = None

    @property
    def blocked(self) -> bool:
        return self.status != "allowed"


def classify_request(query: Query) -> SafetyDecision:
    text = query.folded
    if _EMERGENCY.search(text):
        return SafetyDecision("emergency", "emergency", EMERGENCY_MESSAGE)
    # "araç / makine kullanmak" (driving, operating machinery) is not medication use; the
    # official documents answer it (KT 2, KÜB 4.7).
    decision_text = _DRIVING.sub(" ", text)
    decision = bool(_DECISION.search(decision_text))
    personal = decision or bool(_PERSONAL.search(text))
    if _DIAGNOSIS.search(text):
        return SafetyDecision(
            "refused",
            "diagnosis",
            "Teşhis koyamam ve belirtileri yorumlayamam. Belirtileriniz için bir sağlık "
            "profesyoneline başvurun.",
        )
    if _SUBSTITUTION.search(text):
        return SafetyDecision(
            "refused",
            "substitution",
            f"İlaç değişikliği veya muadil önerisi yapamam. {PROFESSIONAL}",
        )
    if _STOP_START.search(text):
        return SafetyDecision(
            "refused",
            "start_stop",
            "Bir ilaca başlama, ara verme veya bırakma kararını veremem. "
            "Tedavinizi değiştirmeden önce doktorunuza danışın.",
        )
    if decision or (personal and _QUANTITY_REQUEST.search(text)):
        return SafetyDecision(
            "refused",
            "personal_dosing",
            "Kişisel doz önerisi veya kullanım kararı veremem. Resmi belgelerdeki ilgili "
            f"bölümleri aşağıda bulabilirsiniz. {PROFESSIONAL}",
        )
    return SafetyDecision("allowed")


def check_statements(statements: list[tuple[str, str]]) -> str | None:
    """Final-response check for generated text.

    ``statements`` are (statement text, concatenated cited evidence text) pairs. Returns a
    violation code, or None when every statement passes.
    """
    from app.services.medications.normalization import normalize_name

    for text, evidence in statements:
        folded = normalize_name(text)
        if _URL.search(text):
            return "link_in_answer"
        if _ADVICE_PHRASES.search(folded):
            return "personal_advice"
        evidence_numbers = {n.replace(",", ".") for n in _NUMBER.findall(evidence)}
        for number in _NUMBER.findall(text):
            if number.replace(",", ".") not in evidence_numbers:
                return "ungrounded_number"
    return None
