from datetime import datetime

import pytest

from src.domain.errors import CycleDetectedError, ValidationError
from src.domain.graph import ExperimentGraph
from src.domain.models import NodeStatus, Value
from src.domain.node import ExperimentNode


def make_node(
    node_id: str,
    primary: str | None = None,
    extra: list[str] | None = None,
    status: NodeStatus = NodeStatus.PLANNED,
    title: str | None = None,
    parameters: dict[str, Value | None] | None = None,
    results: dict[str, Value] | None = None,
) -> ExperimentNode:
    executed_at = None
    abandon_reason = None
    if status is NodeStatus.COMPLETED:
        executed_at = datetime(2026, 1, 1, 11)
    elif status is NodeStatus.ABANDONED:
        abandon_reason = "too slow"
    if parameters is None:
        parameters = {"lr": 0.1}
    if results is None:
        results = {} if status is not NodeStatus.COMPLETED else {"acc": 0.9}
    parent_ids = [] if primary is None else [primary, *(extra or [])]
    return ExperimentNode(
        node_id=node_id,
        title=title or f"Title {node_id}",
        created_at=datetime(2026, 1, 1, 10),
        executed_at=executed_at,
        status=status,
        parameters=parameters,
        results=results,
        notes="",
        attachments=[],
        abandon_reason=abandon_reason,
        primary_parent_id=primary,
        parent_ids=parent_ids,
    )


def build_graph(*nodes: ExperimentNode) -> ExperimentGraph:
    return ExperimentGraph(list(nodes))


def snapshot(graph: ExperimentGraph) -> dict:
    return {
        node.node_id: (
            node.title,
            node.status,
            node.parameters,
            node.results,
            node.primary_parent_id,
            tuple(node.parent_ids),
            tuple(node.child_ids),
            node.executed_at,
            node.abandon_reason,
        )
        for node in graph.get_nodes()
    }


def test_tc35_graph_without_nodes() -> None:
    graph = ExperimentGraph([])
    assert graph.get_baseline() is None
    assert graph.get_nodes() == []


def test_tc36_add_second_baseline() -> None:
    base = make_node("base")
    graph = build_graph(base)
    before = snapshot(graph)
    second = make_node("second")
    with pytest.raises(ValidationError) as exc:
        graph.add_node(second)
    assert set(exc.value.node_ids) == {"base", "second"}
    assert snapshot(graph) == before


def test_tc37_children_with_same_title() -> None:
    base = make_node("base", title="Baseline")
    graph = build_graph(base)
    child1 = make_node("c1", primary="base", title="Same Title")
    child2 = make_node("c2", primary="base", title="Same Title")
    graph.add_node(child1)
    graph.add_node(child2)
    assert {node.node_id for node in graph.get_nodes()} == {"base", "c1", "c2"}
    assert child1.node_id != child2.node_id
    assert child1.title == child2.title == "Same Title"
    assert set(base.child_ids) == {"c1", "c2"}
    assert graph.get_baseline().node_id == "base"


def test_tc38_unknown_id_and_missing_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    graph = build_graph(base, a)
    before = snapshot(graph)
    with pytest.raises(ValidationError) as exc:
        graph.get_node("missing")
    assert exc.value.node_ids == ["missing"]
    with pytest.raises(ValidationError):
        graph.link_parent("a", "ghost")
    assert snapshot(graph) == before
    with pytest.raises(ValidationError):
        graph.unlink_parent("a", "ghost")
    assert snapshot(graph) == before
    orphan = make_node("orphan", primary="ghost")
    with pytest.raises(ValidationError) as exc:
        graph.add_node(orphan)
    assert exc.value.node_ids == ["orphan"]
    assert snapshot(graph) == before


def test_tc39_link_extra_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base")
    graph = build_graph(base, a, b)
    graph.link_parent("a", "b")
    assert a.primary_parent_id == "base"
    assert set(a.parent_ids) == {"base", "b"}
    assert b.child_ids == ["a"]


def test_tc40_link_own_descendants() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="a")
    c = make_node("c", primary="b")
    graph = build_graph(base, a, b, c)
    before = snapshot(graph)
    with pytest.raises(CycleDetectedError):
        graph.link_parent("a", "b")
    assert snapshot(graph) == before
    with pytest.raises(CycleDetectedError):
        graph.link_parent("a", "c")
    assert snapshot(graph) == before


def test_tc41_loop_through_extra_link() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base")
    c = make_node("c", primary="a", extra=["b"])
    graph = build_graph(base, a, b, c)
    before = snapshot(graph)
    with pytest.raises(CycleDetectedError):
        graph.link_parent("b", "c")
    assert snapshot(graph) == before


def test_tc42_link_to_itself() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    graph = build_graph(base, a)
    before = snapshot(graph)
    with pytest.raises(CycleDetectedError):
        graph.link_parent("a", "a")
    assert snapshot(graph) == before


def test_tc43_baseline_gets_extra_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    graph = build_graph(base, a)
    before = snapshot(graph)
    with pytest.raises(CycleDetectedError):
        graph.link_parent("base", "a")
    assert snapshot(graph) == before


def test_tc44_link_existing_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base")
    graph = build_graph(base, a, b)
    before = snapshot(graph)
    with pytest.raises(ValidationError):
        graph.link_parent("a", "base")
    assert snapshot(graph) == before
    graph.link_parent("a", "b")
    before = snapshot(graph)
    with pytest.raises(ValidationError):
        graph.link_parent("a", "b")
    assert snapshot(graph) == before


def test_tc45_unlink_extra_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base")
    graph = build_graph(base, a, b)
    graph.link_parent("a", "b")
    graph.unlink_parent("a", "b")
    assert a.parent_ids == ["base"]
    assert b.child_ids == []


def test_tc46_unlink_primary_or_non_parent() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base")
    graph = build_graph(base, a, b)
    before = snapshot(graph)
    with pytest.raises(ValidationError):
        graph.unlink_parent("a", "base")
    assert snapshot(graph) == before
    with pytest.raises(ValidationError):
        graph.unlink_parent("a", "b")
    assert snapshot(graph) == before


def test_tc47_preview_delete() -> None:
    base = make_node("base")
    d = make_node("d", primary="base")
    moved = make_node("m", primary="d")
    unlinked = make_node("u", primary="base", extra=["d"])
    promoted = make_node("p", primary="d", extra=["base"])
    graph = build_graph(base, d, moved, unlinked, promoted)
    before = snapshot(graph)
    preview = graph.preview_delete("d")
    assert preview.node_id == "d"
    assert preview.new_parent_id == "base"
    assert set(preview.moved_child_ids) == {"m", "p"}
    assert preview.unlinked_child_ids == ["u"]
    assert preview.promoted_child_ids == ["p"]
    assert snapshot(graph) == before


def test_tc48_delete_middle_node() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node(
        "b", primary="a", status=NodeStatus.IN_PROGRESS, parameters={"lr": 0.2}, results={"acc": 0.8}
    )
    graph = build_graph(base, a, b)
    b_params, b_results, b_status = b.parameters, b.results, b.status
    graph.delete_node("a")
    assert {node.node_id for node in graph.get_nodes()} == {"base", "b"}
    assert b.primary_parent_id == "base"
    assert b.parent_ids == ["base"]
    assert b.parameters == b_params
    assert b.results == b_results
    assert b.status is b_status


def test_tc49_delete_extra_parent_only() -> None:
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base", extra=["a"])
    graph = build_graph(base, a, b)
    graph.delete_node("a")
    assert {node.node_id for node in graph.get_nodes()} == {"base", "b"}
    assert b.primary_parent_id == "base"
    assert b.parent_ids == ["base"]


def test_tc50_delete_promotes_extra_to_primary() -> None:
    base = make_node("base")
    x = make_node("x", primary="base")
    c = make_node("c", primary="x", extra=["base"])
    graph = build_graph(base, x, c)
    graph.delete_node("x")
    assert c.primary_parent_id == "base"
    assert c.parent_ids == ["base"]


@pytest.mark.parametrize(
    "status",
    [NodeStatus.PLANNED, NodeStatus.IN_PROGRESS, NodeStatus.COMPLETED, NodeStatus.ABANDONED],
)
def test_tc51_delete_leaf_in_each_status(status: NodeStatus) -> None:
    base = make_node("base")
    leaf = make_node("leaf", primary="base", status=status)
    graph = build_graph(base, leaf)
    graph.delete_node("leaf")
    assert {node.node_id for node in graph.get_nodes()} == {"base"}
    assert base.child_ids == []


def test_tc52_delete_baseline() -> None:
    base = make_node("base")
    graph = build_graph(base)
    before = snapshot(graph)
    with pytest.raises(ValidationError):
        graph.preview_delete("base")
    assert snapshot(graph) == before
    with pytest.raises(ValidationError):
        graph.delete_node("base")
    assert snapshot(graph) == before

    child = make_node("c", primary="base")
    graph = build_graph(base, child)
    before = snapshot(graph)
    with pytest.raises(ValidationError):
        graph.preview_delete("base")
    assert snapshot(graph) == before
    with pytest.raises(ValidationError):
        graph.delete_node("base")
    assert snapshot(graph) == before


def test_tc53_missing_parent() -> None:
    base = make_node("base")
    orphan = make_node("orphan", primary="ghost")
    with pytest.raises(ValidationError) as exc:
        ExperimentGraph([base, orphan])
    assert exc.value.node_ids == ["orphan"]


def test_tc53_two_baselines() -> None:
    b1 = make_node("b1")
    b2 = make_node("b2")
    with pytest.raises(ValidationError) as exc:
        ExperimentGraph([b1, b2])
    assert set(exc.value.node_ids) == {"b1", "b2"}


def test_tc53_no_baseline() -> None:
    a = make_node("a", primary="b")
    b = make_node("b", primary="a")
    with pytest.raises(ValidationError) as exc:
        ExperimentGraph([a, b])
    assert set(exc.value.node_ids) == {"a", "b"}


def test_tc53_duplicate_node_id() -> None:
    a = make_node("dup")
    b = make_node("dup")
    with pytest.raises(ValidationError) as exc:
        ExperimentGraph([a, b])
    assert exc.value.node_ids == ["dup"]


def test_tc54_baseline_and_loop() -> None:
    base = make_node("base")
    a = make_node("a", primary="base", extra=["b"])
    b = make_node("b", primary="a")
    with pytest.raises(CycleDetectedError) as exc:
        ExperimentGraph([base, a, b])
    assert set(exc.value.node_ids) == {"a", "b"}
