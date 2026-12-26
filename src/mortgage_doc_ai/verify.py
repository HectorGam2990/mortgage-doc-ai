"""Never trust an extracted value until it is found on the page.

An AI model can return a number that looks right and is not in the document. Each
value must come with the line that proves it. We look for that line among the words we
read ourselves, and check that the value is part of it.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .reader import Page
from .schemas import FIELDS, Box, FieldValue, RawExtraction, VerifiedField

DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%m-%d-%Y", "%m/%d/%y")
FREQUENCIES = {
    "weekly": 52,
    "biweekly": 26,
    "everytwoweeks": 26,
    "semimonthly": 24,
    "twiceamonth": 24,
    "monthly": 12,
}


def _key(text: str) -> str:
    """Letters and digits only, so spacing and punctuation cannot break a match."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def parse_value(raw: str, kind: str) -> FieldValue | None:
    raw = raw.strip()
    if kind == "text":
        return " ".join(raw.split()) or None
    if kind == "money":
        try:
            amount = Decimal(re.sub(r"[$,\s]", "", raw))
        except InvalidOperation:
            return None
        return amount if amount.is_finite() and amount >= 0 else None
    if kind == "date":
        return _parse_date(raw)
    if kind == "year":
        return int(raw) if re.fullmatch(r"(19|20)\d{2}", raw) else None
    if kind == "frequency":
        return FREQUENCIES.get(_key(raw))
    raise ValueError(f"Unknown field kind: {kind}")


def _parse_date(raw: str) -> date | None:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def locate(quote: str, page: Page) -> Box | None:
    """Find a quote on the page and return the area it covers."""
    wanted = _key(quote)
    if not wanted:
        return None
    words = [word for line in page.lines for word in line if _key(word.text)]
    for start in range(len(words)):
        joined = ""
        for end in range(start, len(words)):
            joined += _key(words[end].text)
            if not wanted.startswith(joined):
                break
            if joined == wanted:
                boxes = [w.box for w in words[start : end + 1]]
                return Box(
                    x0=min(b.x0 for b in boxes),
                    y0=min(b.y0 for b in boxes),
                    x1=max(b.x1 for b in boxes),
                    y1=max(b.y1 for b in boxes),
                )
    return None


def _value_in_quote(value: str, quote: str) -> bool:
    """Match whole tokens: 600.00 must not be accepted as part of 4,600.00."""
    pattern = r"(?<![\w.,])" + re.escape(value.strip().lstrip("$").strip()) + r"(?![\w]|[.,]\d)"
    return re.search(pattern, quote, re.I) is not None


def verify(extraction: RawExtraction, pages: list[Page]) -> list[VerifiedField]:
    wanted = FIELDS[extraction.doc_type]
    result, seen = [], set()
    for item in extraction.fields:
        if item.name not in wanted or item.name in seen:
            continue
        seen.add(item.name)
        value = parse_value(item.value, wanted[item.name])
        box = None
        if 1 <= item.page <= len(pages):
            box = locate(item.quote, pages[item.page - 1])

        problem = None
        if value is None:
            problem = "The value could not be parsed."
        elif box is None:
            problem = "The quoted line was not found on the page."
        elif not _value_in_quote(item.value, item.quote):
            problem = "The value is not part of the quoted line."

        result.append(
            VerifiedField(
                name=item.name,
                raw=item.value,
                value=value,
                quote=item.quote,
                page=item.page,
                box=box,
                verified=problem is None,
                problem=problem,
            )
        )
    return result
