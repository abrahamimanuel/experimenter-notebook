import operator
from math import isfinite

from .errors import ValidationError
from .models import NodeStatus, SearchCondition, SearchFilter, Value
from .node import ExperimentNode


_COMPARISONS = {
    "=": operator.eq,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


class GraphSearchEngine:
    def search(
        self, nodes: list[ExperimentNode], search_filter: SearchFilter
    ) -> list[ExperimentNode]:
        """UC-05: Validate the filter even for an empty notebook, then find matches."""
        for condition in search_filter.conditions:
            self._check_condition(condition)
        return [
            node for node in nodes
            if self._matches_keyword(node, search_filter.keyword)
            and self._matches_status(node, search_filter.statuses)
            and self._matches_conditions(node, search_filter.conditions)
        ]

    def _check_condition(self, condition: SearchCondition) -> None:
        if not condition.name.strip():
            raise ValidationError("Enter a name for the search condition.")
        value = condition.value
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValidationError("Enter a value for the search condition.")
        if condition.operator not in _COMPARISONS:
            raise ValidationError(f"Unknown search operator: {condition.operator}.")
        if condition.operator != "=" and type(value) not in (int, float):
            raise ValidationError(f"The {condition.operator} operator needs a number.")
        if isinstance(value, float) and not isfinite(value):
            raise ValidationError("A numeric search value must be finite.")

    def _matches_keyword(self, node: ExperimentNode, keyword: str) -> bool:
        keyword = keyword.strip().casefold()
        if not keyword or keyword in node.title.casefold() or keyword in node.notes.casefold():
            return True
        return any(
            keyword in name.casefold() or (value is not None and keyword in str(value).casefold())
            for fields in (node.parameters, node.results)
            for name, value in fields.items()
        )

    def _matches_status(self, node: ExperimentNode, statuses: tuple[NodeStatus, ...]) -> bool:
        return not statuses or node.status in statuses

    def _matches_conditions(
        self, node: ExperimentNode, conditions: tuple[SearchCondition, ...]
    ) -> bool:
        if not conditions:
            return True

        # Narrow the candidates for each name so two fields cannot split a range.
        candidates: dict[str, list[Value]] = {}
        for fields in (node.parameters, node.results):
            for name, value in fields.items():
                if value is not None:
                    candidates.setdefault(name.casefold(), []).append(value)

        for condition in conditions:
            name = condition.name.strip().casefold()
            expected = condition.value
            compare = _COMPARISONS[condition.operator]
            matches: list[Value] = []
            for value in candidates.get(name, []):
                if isinstance(expected, str):
                    if isinstance(value, str) and value.casefold() == expected.strip().casefold():
                        matches.append(value)
                elif isinstance(expected, bool):
                    if value is expected:
                        matches.append(value)
                elif type(value) in (int, float) and compare(value, expected):
                    matches.append(value)
            if not matches:
                return False
            candidates[name] = matches
        return True
