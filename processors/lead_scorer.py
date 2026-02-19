"""
Lead scoring engine.

Each lead is scored 0-100 on two dimensions:
  1. Fundability  — how likely is this business to qualify for MCA?
  2. Intent       — how clearly has the business expressed a need for capital?

Composite score = fundability * 0.6 + intent * 0.4

Leads below config.MIN_FUNDABLE_SCORE are dropped.
Leads are tagged with a TIER:
  A  ≥ 75  — Hot lead, call first
  B  50-74 — Warm lead
  C  40-49 — Cold but qualified
"""
import re
import logging
from config import SCORE_WEIGHTS, MIN_FUNDABLE_SCORE, MCA_TARGET_CATEGORIES, FUNDING_KEYWORDS

logger = logging.getLogger(__name__)

_INTENT_RE = re.compile(
    "|".join(re.escape(k) for k in FUNDING_KEYWORDS),
    re.IGNORECASE,
)

_HIGH_VALUE_CATS = {
    "restaurant", "bar", "auto repair", "body shop", "salon", "spa",
    "trucking", "dental", "contractor", "clinic", "pharmacy",
    "retailstore", "retail store", "hotel", "motel", "daycare",
}


class LeadScorer:
    """Scores and filters a list of raw lead dicts."""

    def process(self, leads: list[dict]) -> list[dict]:
        scored = []
        for lead in leads:
            lead = self._score(lead)
            if lead["fundability_score"] >= MIN_FUNDABLE_SCORE:
                scored.append(lead)
            else:
                logger.debug(
                    "Dropped low-score lead: %s (score=%d)",
                    lead.get("business_name"),
                    lead["fundability_score"],
                )

        scored.sort(key=lambda l: l["composite_score"], reverse=True)
        logger.info(
            "[Scorer] %d / %d leads passed min score %d",
            len(scored),
            len(leads),
            MIN_FUNDABLE_SCORE,
        )
        return scored

    # ── internal ──────────────────────────────────────────────────────────────

    def _score(self, lead: dict) -> dict:
        f_score = self._fundability(lead)  # 0-100
        i_score = self._intent(lead)       # 0-100
        composite = round(f_score * 0.6 + i_score * 0.4)

        lead["fundability_score"] = f_score
        lead["intent_score"] = i_score
        lead["composite_score"] = composite
        lead["tier"] = self._tier(composite)
        return lead

    def _fundability(self, lead: dict) -> int:
        w = SCORE_WEIGHTS
        score = 0

        if lead.get("phone"):
            score += w["has_phone"]
        if lead.get("email"):
            score += w["has_email"]
        if lead.get("website"):
            score += w["has_website"]
        if lead.get("address"):
            score += w["has_address"]

        rc = lead.get("review_count", 0)
        if rc > 50:
            score += w["review_count_51_plus"]
        elif rc > 10:
            score += w["review_count_11_50"]
        elif rc > 0:
            score += w["review_count_1_10"]

        rating = lead.get("rating", 0.0)
        if rating >= 4.0:
            score += w["rating_4_plus"]
        elif rating >= 3.0:
            score += w["rating_3_plus"]

        cat = (lead.get("category") or "").lower()
        if any(hv in cat for hv in _HIGH_VALUE_CATS):
            score += w["high_value_industry"]

        return min(score, 100)

    def _intent(self, lead: dict) -> int:
        if lead.get("mca_intent"):
            # Reddit / explicit intent posts start at 80
            return 80

        # Check if any MCA keyword appears in the intent_notes or category
        text = " ".join([
            lead.get("intent_notes", ""),
            lead.get("category", ""),
            lead.get("business_name", ""),
        ])
        if _INTENT_RE.search(text):
            return SCORE_WEIGHTS["mca_intent_keyword"] * 3  # 60

        return 0

    @staticmethod
    def _tier(score: int) -> str:
        if score >= 75:
            return "A"
        if score >= 50:
            return "B"
        return "C"
