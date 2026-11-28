"""Profile-form labels and conversions without UI or storage dependencies."""

from opportunity_hunter.domain.models.profile import FactValue, ProfileField, UserProfile

TEXT_INPUTS = {
    ProfileField.COUNTRY: "Country of residence",
    ProfileField.EDUCATION_LEVEL: "Education level",
    ProfileField.FIELD_OF_STUDY: "Field of study",
}
LIST_INPUTS = {
    ProfileField.SKILLS: "Skills",
    ProfileField.INTERESTS: "Interests",
    ProfileField.RESEARCH_AREAS: "Research areas",
    ProfileField.WORK_AUTHORIZATION_COUNTRIES: "Work authorization countries",
}
INTEGER_INPUTS = {
    ProfileField.GRADUATION_YEAR: ("Graduation year", 1900, 2200),
    ProfileField.EXPERIENCE_MONTHS: ("Experience in months", 0, None),
}
DECIMAL_INPUTS = {
    ProfileField.MARKS_PERCENTAGE: ("Marks percentage", 100.0),
    ProfileField.HOURS_PER_WEEK: ("Hours available per week", 168.0),
}


def split_list(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item.strip() for item in text.split(",") if item.strip()))


def editor_defaults(profile: UserProfile) -> dict[str, object]:
    result: dict[str, object] = {
        "profile_name": profile.display_name,
        "profile_goals": ", ".join(profile.goals),
        "profile_confirm": False,
        "profile_student": "Not provided",
    }
    for field in ProfileField:
        fact = profile.fact_for(field)
        value = fact.value if fact else None
        key = f"profile_{field.value}"
        if field in LIST_INPUTS:
            result[key] = ", ".join(value) if isinstance(value, tuple) else ""
        elif field in TEXT_INPUTS:
            result[key] = value if isinstance(value, str) else ""
        elif field in DECIMAL_INPUTS:
            result[key] = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
        elif field in INTEGER_INPUTS:
            result[key] = value
        elif field == ProfileField.IS_STUDENT:
            result["profile_student"] = "Student" if value is True else "Not student" if value is False else "Not provided"
    return result


def editor_values(state) -> dict[ProfileField, FactValue | None]:
    values: dict[ProfileField, FactValue | None] = {}
    for field in TEXT_INPUTS:
        value = state[f"profile_{field.value}"].strip()
        values[field] = value or None
    for field in LIST_INPUTS:
        text = state[f"profile_{field.value}"]
        values[field] = split_list(text) if text.strip() else None
    for field in (*INTEGER_INPUTS, *DECIMAL_INPUTS):
        values[field] = state[f"profile_{field.value}"]
    student = state["profile_student"]
    values[ProfileField.IS_STUDENT] = None if student == "Not provided" else student == "Student"
    return values
