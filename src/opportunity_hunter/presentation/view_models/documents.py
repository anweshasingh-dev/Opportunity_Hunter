"""Editable document-proposal values without introducing new profile rules."""

from opportunity_hunter.domain.models.profile import FactValue, ProfileField
from opportunity_hunter.presentation.view_models.profile import split_list

FIELD_LABELS = {
    ProfileField.COUNTRY: "Country of residence",
    ProfileField.EDUCATION_LEVEL: "Education level",
    ProfileField.FIELD_OF_STUDY: "Field of study",
    ProfileField.GRADUATION_YEAR: "Graduation year",
    ProfileField.MARKS_PERCENTAGE: "Marks percentage",
    ProfileField.SKILLS: "Skills",
    ProfileField.INTERESTS: "Interests",
    ProfileField.RESEARCH_AREAS: "Research areas",
    ProfileField.EXPERIENCE_MONTHS: "Experience in months",
    ProfileField.WORK_AUTHORIZATION_COUNTRIES: "Work authorization countries",
    ProfileField.ANNUAL_INCOME: "Annual income",
    ProfileField.IS_STUDENT: "Student status",
    ProfileField.HOURS_PER_WEEK: "Hours available per week",
}


def format_edit_value(value: FactValue) -> str:
    if isinstance(value, tuple):
        return ", ".join(value)
    if type(value) is bool:
        return "Yes" if value else "No"
    return str(value)


def parse_edit_value(field: ProfileField, text: str) -> FactValue:
    cleaned = text.strip()
    if field in {
        ProfileField.SKILLS, ProfileField.INTERESTS, ProfileField.RESEARCH_AREAS,
        ProfileField.WORK_AUTHORIZATION_COUNTRIES,
    }:
        values = split_list(cleaned)
        if not values:
            raise ValueError(f"{FIELD_LABELS[field]} needs at least one entry.")
        return values
    if field == ProfileField.IS_STUDENT:
        if cleaned.casefold() in {"yes", "true", "student"}:
            return True
        if cleaned.casefold() in {"no", "false", "not student"}:
            return False
        raise ValueError("Student status must be yes, no or not provided.")
    if field in {
        ProfileField.GRADUATION_YEAR, ProfileField.EXPERIENCE_MONTHS,
        ProfileField.ANNUAL_INCOME, ProfileField.HOURS_PER_WEEK,
    }:
        try:
            return int(cleaned)
        except ValueError:
            raise ValueError(f"{FIELD_LABELS[field]} must be a whole number.") from None
    if field == ProfileField.MARKS_PERCENTAGE:
        try:
            return float(cleaned)
        except ValueError:
            raise ValueError("Marks percentage must be a number.") from None
    if not cleaned:
        raise ValueError(f"{FIELD_LABELS[field]} cannot be empty.")
    return cleaned
