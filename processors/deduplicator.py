"""
Deduplicator — removes duplicate leads.

Primary key: normalised phone number (digits only).
Secondary key: normalised business name + city if no phone.
"""
import re
import logging

logger = logging.getLogger(__name__)

_DIGITS_RE = re.compile(r"\D")
_NONALPHA_RE = re.compile(r"[^a-z0-9]")


def _phone_key(phone: str) -> str:
    return _DIGITS_RE.sub("", phone or "")


def _name_city_key(lead: dict) -> str:
    name = _NONALPHA_RE.sub("", (lead.get("business_name") or "").lower())
    city = _NONALPHA_RE.sub("", (lead.get("city") or "").lower())
    return f"{name}|{city}"


class Deduplicator:
    def process(self, leads: list[dict]) -> list[dict]:
        seen_phones: set[str] = set()
        seen_namecity: set[str] = set()
        unique: list[dict] = []

        for lead in leads:
            pk = _phone_key(lead.get("phone", ""))
            sk = _name_city_key(lead)

            if pk and pk in seen_phones:
                continue
            if not pk and sk in seen_namecity:
                continue

            if pk:
                seen_phones.add(pk)
            else:
                seen_namecity.add(sk)

            unique.append(lead)

        removed = len(leads) - len(unique)
        logger.info("[Dedup] Removed %d duplicates, %d unique leads remain", removed, len(unique))
        return unique
