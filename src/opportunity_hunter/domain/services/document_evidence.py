"""Conservative value-to-quote checks; unsupported wording requires manual profile entry."""

import re

from opportunity_hunter.domain.models.profile import FactValue, ProfileField, LIST_FIELDS


def document_value_supported(field: ProfileField, value: FactValue, quote: str) -> bool:
    """Accept explicit values and a small documented vocabulary, never arbitrary inference."""
    text = " ".join(quote.casefold().split())

    def literal(term: str) -> bool:
        pattern = r"(?<!\w)" + re.escape(term.casefold().strip()) + r"(?!\w)"
        return bool(re.search(pattern, text)) and not bool(re.search(
            r"\b(?:no|not|without|lack(?:ing)?)\s+(?:\w+\s+){0,3}" + pattern, text
        ))

    if field in LIST_FIELDS:
        return isinstance(value, tuple) and bool(value) and all(literal(item) for item in value)
    if field == ProfileField.EDUCATION_LEVEL and isinstance(value, str):
        aliases = {
            "undergraduate": r"\b(?:bachelor|b\.?\s?tech|b\.?\s?sc|undergraduate)\b",
            "postgraduate": r"\b(?:master|m\.?\s?tech|m\.?\s?sc|mba|postgraduate)\b",
            "doctoral": r"\b(?:ph\.?d|doctorate|doctoral)\b",
            "secondary": r"\b(?:high school|secondary|12th|class 12)\b",
        }
        return literal(value) or bool(re.search(aliases.get(value, r"(?!)"), text))
    if field == ProfileField.IS_STUDENT:
        if type(value) is not bool:
            return False
        negative = bool(re.search(r"\b(?:not (?:a |an )?(?:current )?student|no longer (?:a )?student)\b", text))
        if value is False:
            return negative
        return not negative and bool(re.search(
            r"\b(?:currently (?:a |an )?student|enrolled student|pursuing (?:a |an )?(?:bachelor|master|degree))\b",
            text,
        ))
    if isinstance(value, str):
        return literal(value)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    amounts: set[float] = set()
    if field == ProfileField.EXPERIENCE_MONTHS:
        for match in re.finditer(
            r"\b(\d+(?:\.\d+)?)\s*(months?|years?|yrs?)\b.{0,40}\b(?:experience|internship|employment)\b", text
        ):
            amounts.add(float(match[1]) * (12 if match[2].startswith(("year", "yr")) else 1))
    elif field == ProfileField.GRADUATION_YEAR:
        amounts = {float(m[1]) for m in re.finditer(
            r"\b(?:graduat\w*|expected|class of|batch of).{0,80}?\b(20\d{2})\b", text
        )}
    elif field == ProfileField.MARKS_PERCENTAGE:
        amounts = {float(m[1]) for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*%", text)}
    elif field == ProfileField.HOURS_PER_WEEK:
        # A range is not an exact statement of the applicant's available hours.
        if re.search(r"\d+\s*[-–]\s*\d+\s*(?:hours?|hrs?)", text):
            return False
        amounts = {float(m[1]) for m in re.finditer(
            r"\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b", text
        )}
    elif field == ProfileField.ANNUAL_INCOME:
        amounts = {float(m[1].replace(",", "")) for m in re.finditer(
            r"\bannual income\s*[:=-]?\s*(?:inr|rs\.?|₹)?\s*(\d[\d,]*(?:\.\d+)?)", text
        )}
    return amounts == {float(value)}
