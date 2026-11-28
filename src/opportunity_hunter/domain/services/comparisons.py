"""Explicit comparison operators; source text is never evaluated as code."""

from opportunity_hunter.domain.models.criteria import ComparisonOperator
from opportunity_hunter.domain.models.profile import FactValue


def _normalized(value: FactValue) -> FactValue | frozenset[str]:
    if isinstance(value, str):
        return value.strip().casefold()
    if isinstance(value, tuple):
        return frozenset(item.strip().casefold() for item in value)
    return value


def compare(actual: FactValue, operator: ComparisonOperator, expected: FactValue) -> bool:
    """Compare values already validated against the same profile field schema."""
    left, right = _normalized(actual), _normalized(expected)
    match operator:
        case ComparisonOperator.EQUALS:
            return left == right
        case ComparisonOperator.NOT_EQUALS:
            return left != right
        case ComparisonOperator.IN:
            return left in right
        case ComparisonOperator.NOT_IN:
            return left not in right
        case ComparisonOperator.GREATER_THAN:
            return left > right
        case ComparisonOperator.GREATER_OR_EQUAL:
            return left >= right
        case ComparisonOperator.LESS_THAN:
            return left < right
        case ComparisonOperator.LESS_OR_EQUAL:
            return left <= right
        case ComparisonOperator.CONTAINS_ANY:
            return bool(left & right)
        case ComparisonOperator.CONTAINS_ALL:
            return right <= left
    raise ValueError(f"unsupported comparison operator: {operator}")
