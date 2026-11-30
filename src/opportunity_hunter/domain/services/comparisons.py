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
    """Compare typed values; reject mismatched operator operands explicitly."""
    left, right = _normalized(actual), _normalized(expected)
    match operator:
        case ComparisonOperator.EQUALS:
            return left == right
        case ComparisonOperator.NOT_EQUALS:
            return left != right
        case ComparisonOperator.IN | ComparisonOperator.NOT_IN:
            if not isinstance(left, str) or not isinstance(right, frozenset):
                raise ValueError("membership comparisons require text and a collection")
            contained = left in right
            return contained if operator == ComparisonOperator.IN else not contained
        case ComparisonOperator.CONTAINS_ANY | ComparisonOperator.CONTAINS_ALL:
            if not isinstance(left, frozenset) or not isinstance(right, frozenset):
                raise ValueError("collection comparisons require two collections")
            return bool(left & right) if operator == ComparisonOperator.CONTAINS_ANY else right <= left
        case _:
            if (
                isinstance(left, bool) or isinstance(right, bool)
                or not isinstance(left, (int, float)) or not isinstance(right, (int, float))
            ):
                raise ValueError("ordered comparisons require numeric values")
            match operator:
                case ComparisonOperator.GREATER_THAN:
                    return left > right
                case ComparisonOperator.GREATER_OR_EQUAL:
                    return left >= right
                case ComparisonOperator.LESS_THAN:
                    return left < right
                case ComparisonOperator.LESS_OR_EQUAL:
                    return left <= right
    raise ValueError(f"unsupported comparison operator: {operator}")
