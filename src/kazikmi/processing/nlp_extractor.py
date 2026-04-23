"""
Turkish-language NLP extraction from listing descriptions.

Rule-based extraction optimized for the Turkish classified car market.
Extracts positive/negative signals, detects contradictions, and computes
a trust score for each listing.

Why rule-based instead of LLM?
- Deterministic and reproducible
- Zero latency and cost per listing
- Domain-specific patterns are well-defined
- Easier to debug and improve incrementally
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import structlog

logger = structlog.get_logger()


@dataclass
class NLPResult:
    """Result of description text analysis."""

    signals: dict[str, bool] = field(default_factory=dict)
    positive_count: int = 0
    negative_count: int = 0
    contradictions: list[str] = field(default_factory=list)
    trust_score: float = 1.0
    damage_keywords: list[str] = field(default_factory=list)
    highlights: list[str] = field(default_factory=list)


class DescriptionAnalyzer:
    """
    Extracts signals from Turkish classified car listing descriptions.

    Signals are categorized as positive (increase value/trust) or
    negative (decrease value/trust). Contradictions between signals
    reduce trust score significantly.
    """

    POSITIVE_SIGNALS: dict[str, str] = {
        "boyasız": r"boyası[zs]|boya\s*de[gğ]i[sş]ikli[gğ]i\s*yok",
        "tramersiz": r"tramer[sz]i[zs]|tramer\s*yok|tramer\s*kaydı\s*yok",
        "garaj_arabası": r"garaj\s*(arabası|aracı)",
        "ilk_sahibi": r"ilk\s*sahib|1\.\s*el|birinci\s*el|tek\s*elden",
        "servis_bakımlı": r"servis\s*bakımlı|yetkili\s*servis\s*bakım",
        "full_donanım": r"full\s*(paket|donanım)|tam\s*donanım|eksiksiz",
        "nakit_satılık": r"vade\s*yok|nakit|pe[sş]in",
        "kazasız": r"kazası[zs]|kaza\s*yok|kaza\s*kaydı\s*yok",
        "değişensiz": r"de[gğ]i[sş]en\s*(yok|siz)|de[gğ]i[sş]ensiz",
        "az_kullanılmış": r"az\s*kullanılmı[sş]|temiz\s*kullanılmı[sş]",
        "orjinal": r"orjinal|orijinal",
        "bakımlı": r"bakımlı|düzenli\s*bakım",
    }

    NEGATIVE_SIGNALS: dict[str, str] = {
        "ağır_hasar": r"a[gğ]ır\s*hasar",
        "motor_arızası": r"motor\s*(arıza|problem|sorun)|motor\s*yak",
        "hasarlı": r"hasarlı|hasar\s*kaydı|kaza(lı|sı\s*var)",
        "sel_baskını": r"sel\s*(baskın|gör)|su\s*basmı[sş]",
        "boya_var": r"boya(lı|sı\s*var|nan)|boyalı\s*(parça|kısım)",
        "değişen_var": r"de[gğ]i[sş]en\s*(var|parça)|parça\s*de[gğ]i[sş]mi[sş]",
        "lpg_var": r"lpg\s*(tak|var|mevcut|dönü[sş]üm)",
        "çürük_var": r"[cç]ürü(k|mü[sş])|pas(lı|lanmı[sş])",
        "takas_olur": r"takas(a\s*açık|olur|yapılır)",
        "acil_satılık": r"acil\s*(satılık|satı[sş])|fiyat\s*dü[sş]ürüldü",
        "opsiyon_yok": r"opsiyon\s*yok|opsiyonsuz",
    }

    # Contradictions: (claim, contradiction) — if both present, trust drops
    CONTRADICTION_PATTERNS: list[tuple[str, str, str]] = [
        # Claims "boyasız" (no paint work) but mentions painted parts
        ("boyasız", r"boyası[zs]", r"boya(lı|nan|sı\s*var)"),
        # Claims "tramersiz" (no damage record) but mentions heavy damage
        ("tramersiz", r"tramer[sz]i[zs]", r"(a[gğ]ır\s*hasar|kaza)"),
        # Claims "kazasız" (no accident) but mentions accident details
        ("kazasız", r"kazası[zs]", r"(kaza(lı|sı\s*var)|hasar\s*kaydı)"),
        # Claims "değişensiz" (no replaced parts) but mentions replacements
        ("değişensiz", r"de[gğ]i[sş]ensiz", r"de[gğ]i[sş]en\s*(var|parça)"),
    ]

    def analyze(self, description: str | None) -> NLPResult:
        """
        Analyze a listing description and extract all signals.

        Args:
            description: Raw description text from the listing.

        Returns:
            NLPResult with signals, counts, contradictions, and trust score.
        """
        if not description:
            return NLPResult()

        text = description.lower().strip()
        result = NLPResult()

        # Extract positive signals
        for name, pattern in self.POSITIVE_SIGNALS.items():
            found = bool(re.search(pattern, text, re.IGNORECASE))
            result.signals[name] = found
            if found:
                result.positive_count += 1
                result.highlights.append(name)

        # Extract negative signals
        for name, pattern in self.NEGATIVE_SIGNALS.items():
            found = bool(re.search(pattern, text, re.IGNORECASE))
            result.signals[name] = found
            if found:
                result.negative_count += 1
                result.damage_keywords.append(name)

        # Detect contradictions
        result.contradictions = self._detect_contradictions(text)

        # Compute trust score
        result.trust_score = self._compute_trust_score(
            result.positive_count,
            result.negative_count,
            len(result.contradictions),
            len(text),
        )

        if result.contradictions:
            logger.warning(
                "nlp.contradictions_detected",
                contradictions=result.contradictions,
                description_preview=text[:200],
            )

        return result

    def _detect_contradictions(self, text: str) -> list[str]:
        """
        Check for contradictory claims in the description.

        Example: Claiming "boyasız" (no paint) while also mentioning
        "boyalı kapı" (painted door) is a red flag.
        """
        contradictions = []

        for label, claim_pattern, contra_pattern in self.CONTRADICTION_PATTERNS:
            has_claim = bool(re.search(claim_pattern, text, re.IGNORECASE))
            has_contradiction = bool(re.search(contra_pattern, text, re.IGNORECASE))

            if has_claim and has_contradiction:
                contradictions.append(
                    f"Claims '{label}' but description contradicts this"
                )

        return contradictions

    def _compute_trust_score(
        self,
        positive_count: int,
        negative_count: int,
        contradiction_count: int,
        text_length: int,
    ) -> float:
        """
        Compute a trust score for the listing based on description signals.

        Factors:
        - Contradictions heavily penalize trust
        - Very short descriptions are slightly suspicious
        - Excessive positive claims without substance reduce trust
        - Negative signals don't reduce trust (they're honest)
        """
        score = 1.0

        # Contradiction penalty: each contradiction is a major red flag
        score -= contradiction_count * 0.25

        # Very short description (< 50 chars) — suspicious
        if 0 < text_length < 50:
            score -= 0.1

        # Too many positive claims (> 5) without supporting detail
        if positive_count > 5 and text_length < 200:
            score -= 0.15  # Suspiciously many claims in short text

        return max(0.0, min(1.0, round(score, 3)))

    def detect_damage_from_text(self, description: str | None) -> int:
        """
        Derive damage_level (0–4) from description text.

        Supplements structured damage fields with text-based detection.
        The higher of structural and text-based damage levels should be used.

        Scale:
        0 = Clean (no mentions)
        1 = Minor (scratches, minor paint)
        2 = Painted parts
        3 = Replaced parts
        4 = Heavy/structural damage
        """
        if not description:
            return 0

        text = description.lower()

        if re.search(r"a[gğ]ır\s*hasar|sel\s*baskın|su\s*basmı[sş]", text):
            return 4
        if re.search(r"de[gğ]i[sş]en\s*(var|parça)|parça\s*de[gğ]i[sş]mi[sş]", text):
            return 3
        if re.search(r"boya(lı|nan|sı\s*var)|boyalı\s*(parça|kısım)", text):
            return 2
        if re.search(r"[cç]izik|ufak\s*(hasar|çarpma)", text):
            return 1

        return 0
