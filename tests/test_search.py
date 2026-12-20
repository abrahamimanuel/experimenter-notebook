from datetime import datetime

import pytest

from src.domain.errors import ValidationError
from src.domain.models import NodeStatus, SearchCondition, SearchFilter, Value
from src.domain.node import ExperimentNode
from src.domain.search import GraphSearchEngine


def make_node(
    node_id: str,
    status: NodeStatus = NodeStatus.PLANNED,
    parameters: dict[str, Value | None] | None = None,
    results: dict[str, Value] | None = None,
    title: str = "",
    notes: str = "",
) -> ExperimentNode:
    executed_at = None
    abandon_reason = None
    if status is NodeStatus.COMPLETED:
        executed_at = datetime(2026, 1, 1, 11)
    elif status is NodeStatus.ABANDONED:
        abandon_reason = "too slow"
    if parameters is None:
        parameters = {}
    if results is None:
        results = {} if status is not NodeStatus.COMPLETED else {"acc": 0.9}
    return ExperimentNode(
        node_id=node_id,
        title=title or f"Title {node_id}",
        created_at=datetime(2026, 1, 1, 10),
        executed_at=executed_at,
        status=status,
        parameters=parameters,
        results=results,
        notes=notes,
        attachments=[],
        abandon_reason=abandon_reason,
        primary_parent_id=None,
        parent_ids=[],
    )


def cond(name: str, operator: str, value: Value | None) -> SearchCondition:
    return SearchCondition(name, operator, value)


def found_ids(engine: GraphSearchEngine, nodes: list[ExperimentNode], f: SearchFilter) -> set[str]:
    return {node.node_id for node in engine.search(nodes, f)}


def test_tc55_keyword_in_every_field() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("t", title="Loss curve"),
        make_node("n", notes="The loss went up"),
        make_node("nm", parameters={"loss_rate": 0.1}),
        make_node("v", status=NodeStatus.IN_PROGRESS, results={"note": "loss"}),
    ]
    for keyword in ("LOSS", "loss"):
        f = SearchFilter(keyword=keyword)
        assert found_ids(engine, nodes, f) == {"t", "n", "nm", "v"}


def test_tc56_status_filter() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("p", status=NodeStatus.PLANNED),
        make_node("r", status=NodeStatus.IN_PROGRESS),
        make_node("c", status=NodeStatus.COMPLETED),
    ]
    assert found_ids(engine, nodes, SearchFilter(statuses=(NodeStatus.PLANNED,))) == {"p"}
    assert found_ids(
        engine, nodes, SearchFilter(statuses=(NodeStatus.PLANNED, NodeStatus.COMPLETED))
    ) == {"p", "c"}


def test_tc57_numeric_operators() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("low", parameters={"score": 5}),
        make_node("mid", parameters={"score": 10}),
        make_node("high", parameters={"score": 15}),
    ]

    def names(operator: str, value: int) -> set[str]:
        return found_ids(engine, nodes, SearchFilter(conditions=(cond("score", operator, value),)))

    assert names("=", 10) == {"mid"}
    assert names("<", 10) == {"low"}
    assert names("<=", 10) == {"low", "mid"}
    assert names(">", 10) == {"high"}
    assert names(">=", 10) == {"mid", "high"}


def test_tc58_name_in_parameter_and_result() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("a", parameters={"lr": 0.1}),
        make_node("b", status=NodeStatus.IN_PROGRESS, results={"LR": 0.1}),
    ]
    f = SearchFilter(conditions=(cond("LR", "=", 0.1),))
    assert found_ids(engine, nodes, f) == {"a", "b"}


def test_tc59_range_needs_one_matching_value() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("split", status=NodeStatus.IN_PROGRESS, parameters={"lr": 0.0001}, results={"lr": 0.1}),
        make_node("inside", parameters={"lr": 0.005}),
    ]
    f = SearchFilter(conditions=(cond("lr", ">=", 0.001), cond("lr", "<=", 0.01)))
    assert found_ids(engine, nodes, f) == {"inside"}


def test_tc60_text_and_bool_equality() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("text", status=NodeStatus.IN_PROGRESS, results={"opt": "Adam"}),
        make_node("flag", parameters={"aug": True}),
    ]
    assert found_ids(engine, nodes, SearchFilter(conditions=(cond("opt", "=", "adam"),))) == {"text"}
    assert found_ids(engine, nodes, SearchFilter(conditions=(cond("aug", "=", True),))) == {"flag"}
    assert engine.search(nodes, SearchFilter(conditions=(cond("aug", "=", 1),))) == []


def test_tc61_non_numeric_values_are_skipped() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("text", parameters={"lr": "abc"}),
        make_node("flag", parameters={"lr": True}),
        make_node("empty", parameters={"lr": None}),
        make_node("missing", parameters={"x": 1}),
    ]
    f = SearchFilter(conditions=(cond("lr", "<=", 0.01),))
    assert engine.search(nodes, f) == []


def test_tc62_combined_filters() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("m", status=NodeStatus.COMPLETED, parameters={"lr": 0.001}, title="good"),
        make_node("ws", status=NodeStatus.PLANNED, parameters={"lr": 0.001}, title="good"),
        make_node("wv", status=NodeStatus.COMPLETED, parameters={"lr": 5}, title="good"),
        make_node("wk", status=NodeStatus.COMPLETED, parameters={"lr": 0.001}, title="other"),
    ]
    f = SearchFilter(
        keyword="good",
        statuses=(NodeStatus.COMPLETED,),
        conditions=(cond("lr", "<=", 0.01),),
    )
    assert found_ids(engine, nodes, f) == {"m"}


def test_tc63_empty_filter_and_no_match() -> None:
    engine = GraphSearchEngine()
    nodes = [
        make_node("a", title="Alpha"),
        make_node("b", title="Beta"),
    ]
    assert found_ids(engine, nodes, SearchFilter()) == {"a", "b"}
    assert engine.search(nodes, SearchFilter(keyword="zzz")) == []
    assert engine.search(nodes, SearchFilter(conditions=(cond("nope", "=", 1),))) == []


def test_tc64_invalid_conditions() -> None:
    engine = GraphSearchEngine()
    empty: list[ExperimentNode] = []
    comparison_operators = ("<", "<=", ">", ">=")
    non_numeric = ["abc", True, False]
    invalid = [
        cond("", "=", 1),
        cond("  ", "=", 1),
        cond("x", "=", None),
        cond("x", "=", ""),
        cond("x", "~", 1),
        *[cond("x", op, value) for op in comparison_operators for value in non_numeric],
        cond("x", "<", float("nan")),
        cond("x", "<", float("inf")),
    ]
    for condition in invalid:
        with pytest.raises(ValidationError):
            engine.search(empty, SearchFilter(conditions=(condition,)))
