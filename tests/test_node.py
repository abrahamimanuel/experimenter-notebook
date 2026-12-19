from datetime import datetime
from operator import attrgetter
from uuid import UUID

import pytest

from src.domain.errors import InvalidStateError, ValidationError
from src.domain.models import Attachment, NodeStatus, Value
from src.domain.node import ExperimentNode


# Snapshot the public properties, including derived links, before a rejected action.
NODE_STATE = attrgetter(
    "node_id", "title", "created_at", "executed_at", "status", "parameters",
    "results", "notes", "attachments", "abandon_reason", "primary_parent_id",
    "parent_ids", "child_ids",
)

# Valid saved fields for exercising the same operation in different statuses.
SAVED = {
    "node_id": "3f2b8c1e9a7d4f60b5c2d1e0f9a8b7c6",
    "title": "Lower learning rate",
    "created_at": datetime(2026, 1, 1, 10),
    "executed_at": None,
    "parameters": {"LR": 0.01, "optimizer": "adam"},
    "results": {},
    "notes": "Original notes",
    "attachments": [Attachment("Loss curve", "images/loss.png")],
    "abandon_reason": None,
    "primary_parent_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "parent_ids": ["a1b2c3d4e5f60718293a4b5c6d7e8f90", "88c222cf22cc4219b19aed3e9c21d213"],
}
PLANNED = {**SAVED, "status": NodeStatus.PLANNED}
RUNNING = {**SAVED, "status": NodeStatus.IN_PROGRESS, "results": {"Acc": 0.9}}
COMPLETED = {**RUNNING, "status": NodeStatus.COMPLETED, "executed_at": datetime(2026, 1, 1, 11)}
ABANDONED = {**RUNNING, "status": NodeStatus.ABANDONED, "abandon_reason": "too slow"}


def test_tc01_create_baseline() -> None:
    parameters = [("Width", 12), (" alpha ", None), ("optimizer", " adam ")]
    notes = "  First run\n---\nNotes stay unchanged.\n"
    before = datetime.now()
    node = ExperimentNode.create_baseline("  Baseline  ", parameters, notes)
    assert before <= node.created_at <= datetime.now()
    assert UUID(node.node_id).version == 4
    assert UUID(node.node_id).hex == node.node_id
    assert node.title == "Baseline"
    assert node.notes == notes
    assert node.status is NodeStatus.PLANNED
    assert node.executed_at is None
    assert node.abandon_reason is None
    assert node.primary_parent_id is None
    assert node.parent_ids == node.child_ids == []
    assert list(node.parameters.items()) == [("Width", 12), ("alpha", None), ("optimizer", "adam")]
    assert node.results == {}
    assert node.attachments == []


def test_tc02_create_without_parameters() -> None:
    node = ExperimentNode.create_baseline("Baseline", [], "")
    assert node.status is NodeStatus.PLANNED
    assert node.parameters == {}


@pytest.mark.parametrize("title", ["", "   "])
def test_tc03_reject_empty_title(title: str) -> None:
    parent = ExperimentNode(**PLANNED)
    before = NODE_STATE(parent)
    with pytest.raises(ValidationError):
        ExperimentNode.create_baseline(title, [], "")
    with pytest.raises(ValidationError):
        parent.branch_child(title)
    assert NODE_STATE(parent) == before


@pytest.mark.parametrize("name", ["", "   ", "bad=name"])
def test_tc04_reject_invalid_parameter_name(name: str) -> None:
    node = ExperimentNode(**PLANNED)
    before = NODE_STATE(node)
    parameters = [("first", 1), (name, 2)]
    with pytest.raises(ValidationError):
        ExperimentNode.create_baseline("Baseline", parameters, "")
    with pytest.raises(ValidationError):
        node.branch_child("Child", parameters)
    assert NODE_STATE(node) == before
    with pytest.raises(ValidationError):
        node.set_parameters(parameters)
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("duplicate", ["LR", "lr", " LR "])
def test_tc05_reject_duplicate_parameters(duplicate: str) -> None:
    node = ExperimentNode(**PLANNED)
    before = NODE_STATE(node)
    parameters = [("LR", 1), (duplicate, 2)]
    with pytest.raises(ValidationError):
        ExperimentNode.create_baseline("Baseline", parameters, "")
    with pytest.raises(ValidationError):
        node.branch_child("Child", parameters)
    assert NODE_STATE(node) == before
    with pytest.raises(ValidationError):
        node.set_parameters(parameters)
    assert NODE_STATE(node) == before
    assert parameters == [("LR", 1), (duplicate, 2)]


def test_tc06_parameter_limit() -> None:
    twenty = [(f"p{i}", i) for i in range(20)]
    too_many = twenty + [("extra", 20)]
    node = ExperimentNode.create_baseline("Baseline", twenty, "")
    assert list(node.parameters.items()) == twenty
    child = node.branch_child("Child", twenty)
    assert list(child.parameters.items()) == twenty
    child.set_parameters(twenty[::-1])
    assert list(child.parameters.items()) == twenty[::-1]
    before = NODE_STATE(node)
    with pytest.raises(ValidationError):
        ExperimentNode.create_baseline("Baseline", too_many, "")
    with pytest.raises(ValidationError):
        node.branch_child("Child", too_many)
    assert NODE_STATE(node) == before
    with pytest.raises(ValidationError):
        node.set_parameters(too_many)
    assert NODE_STATE(node) == before
    assert list(node.parameters.items()) == twenty


@pytest.mark.parametrize("parameters", [{"LR": 0.1, "epochs": 5}, {}])
def test_tc07_branch_inherits_only_parameters(parameters: dict[str, Value | None]) -> None:
    parent = ExperimentNode(**{**COMPLETED, "parameters": parameters})
    before = NODE_STATE(parent)
    started = datetime.now()
    child = parent.branch_child("Variation")
    assert started <= child.created_at <= datetime.now()
    assert child.node_id != parent.node_id
    assert child.title == "Variation"
    assert child.status is NodeStatus.PLANNED
    assert list(child.parameters.items()) == list(parameters.items())
    assert child.primary_parent_id == parent.node_id
    assert child.parent_ids == [parent.node_id]
    assert child.child_ids == []
    assert child.results == {}
    assert child.notes == ""
    assert child.attachments == []
    assert child.executed_at is child.abandon_reason is None
    assert NODE_STATE(parent) == before


@pytest.mark.parametrize("parameters", [[("LR", 0.1), ("batch", 8)], []])
def test_tc08_branch_replaces_parameters(parameters: list[tuple[str, Value | None]]) -> None:
    parent = ExperimentNode(**PLANNED)
    before = NODE_STATE(parent)
    child = parent.branch_child("Variation", parameters)
    assert list(child.parameters.items()) == parameters
    assert NODE_STATE(parent) == before


def test_tc09_parent_and_child_are_independent() -> None:
    parent = ExperimentNode.create_baseline("Parent", [("a", 1)], "")
    child = parent.branch_child("Child")
    child_before = NODE_STATE(child)
    parent.set_parameters([("a", 2), ("b", 3)])
    assert NODE_STATE(child) == child_before
    parent_before = NODE_STATE(parent)
    child.set_parameters([("a", 4)])
    assert NODE_STATE(parent) == parent_before
    assert child.parameters == {"a": 4}


@pytest.mark.parametrize("fields", [PLANNED, RUNNING, COMPLETED, ABANDONED])
def test_tc10_branch_in_every_status(fields: dict) -> None:
    parent = ExperimentNode(**fields)
    before = NODE_STATE(parent)
    child = parent.branch_child("Child")
    assert child.status is NodeStatus.PLANNED
    assert child.parameters == parent.parameters
    assert child.parent_ids == [parent.node_id]
    assert child.primary_parent_id == parent.node_id
    assert child.abandon_reason is None
    assert NODE_STATE(parent) == before


def test_tc11_replace_planned_parameters() -> None:
    node = ExperimentNode(**PLANNED)
    node.set_parameters([("LR", 0.5), ("new", None)])
    assert list(node.parameters.items()) == [("LR", 0.5), ("new", None)]
    assert node.status is NodeStatus.PLANNED


def test_tc12_start_with_filled_parameters() -> None:
    node = ExperimentNode(**PLANNED)
    node.start()
    assert node.status is NodeStatus.IN_PROGRESS
    assert node.executed_at is None


def test_tc13_start_without_parameters() -> None:
    node = ExperimentNode.create_baseline("Baseline", [], "")
    node.start()
    assert node.status is NodeStatus.IN_PROGRESS


@pytest.mark.parametrize("empty", [None, "", "  "])
def test_tc14_start_with_empty_value(empty: str | None) -> None:
    node = ExperimentNode.create_baseline("Baseline", [("a", 1), ("b", empty)], "")
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.start()
    assert node.status is NodeStatus.PLANNED
    assert NODE_STATE(node) == before


def test_tc15_start_with_zero_and_false() -> None:
    node = ExperimentNode.create_baseline("Baseline", [("offset", 0), ("augment", False)], "")
    node.start()
    assert node.status is NodeStatus.IN_PROGRESS
    assert type(node.parameters["offset"]) is int and node.parameters["offset"] == 0
    assert node.parameters["augment"] is False


def test_tc16_add_typed_results_in_order() -> None:
    node = ExperimentNode(**PLANNED)
    node.start()
    node.add_result(" LR ", 0.2)
    node.add_result("Comment", "  good  ")
    node.add_result("Converged", True)
    node.add_result("Failed", False)
    assert list(node.results.items()) == [
        ("LR", 0.2), ("Comment", "good"), ("Converged", True), ("Failed", False),
    ]
    assert node.results["Converged"] is True
    assert node.results["Failed"] is False
    assert node.parameters["LR"] == 0.01


def test_tc17_correct_and_remove_result() -> None:
    node = ExperimentNode(**RUNNING)
    node.add_result("Loss", 0.8)
    node.correct_result(" acc ", 0.95)
    assert list(node.results.items()) == [("Acc", 0.95), ("Loss", 0.8)]
    node.remove_result(" LOSS ")
    assert node.results == {"Acc": 0.95}


@pytest.mark.parametrize(
    "operation, name, value",
    [
        ("add", "", 1), ("add", "   ", 1), ("add", "x=y", 1),
        ("add", "x", None), ("add", "x", ""), ("add", "x", "   "),
        ("add", "Acc", 2), ("add", "acc", 2), ("add", " ACC ", 2),
        ("overflow", "extra", 1),
        ("correct", "Acc", None), ("correct", "Acc", ""), ("correct", "Acc", "   "),
    ],
)
def test_tc18_reject_bad_results(operation: str, name: str, value: Value | None) -> None:
    node = ExperimentNode(**RUNNING)
    if operation == "overflow":
        for i in range(19):
            node.add_result(f"result{i}", i)
        assert len(node.results) == 20
    before = NODE_STATE(node)
    ordered = list(node.results.items())
    with pytest.raises(ValidationError):
        if operation == "correct":
            node.correct_result(name, value)
        else:
            node.add_result(name, value)
    assert NODE_STATE(node) == before
    assert list(node.results.items()) == ordered


def test_tc19_reject_unknown_result() -> None:
    node = ExperimentNode(**RUNNING)
    before = NODE_STATE(node)
    with pytest.raises(ValidationError):
        node.correct_result("missing", 1)
    assert NODE_STATE(node) == before
    with pytest.raises(ValidationError):
        node.remove_result("missing")
    assert NODE_STATE(node) == before


def test_tc20_complete_with_one_result() -> None:
    node = ExperimentNode(**RUNNING)
    before = datetime.now()
    node.complete()
    assert node.status is NodeStatus.COMPLETED
    assert node.executed_at is not None
    assert before <= node.executed_at <= datetime.now()
    assert node.created_at == RUNNING["created_at"]
    assert node.results == {"Acc": 0.9}


@pytest.mark.parametrize("removed", [False, True])
def test_tc21_reject_completion_without_results(removed: bool) -> None:
    node = ExperimentNode(**PLANNED)
    node.start()
    if removed:
        node.add_result("Acc", 0.9)
        node.remove_result("Acc")
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.complete()
    assert node.status is NodeStatus.IN_PROGRESS
    assert node.executed_at is None
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, RUNNING])
def test_tc22_abandon_keeps_results(fields: dict) -> None:
    node = ExperimentNode(**fields)
    results = node.results
    node.abandon("  too slow  ")
    assert node.status is NodeStatus.ABANDONED
    assert node.abandon_reason == "too slow"
    assert node.results == results
    assert node.executed_at is None


@pytest.mark.parametrize("fields", [PLANNED, RUNNING])
@pytest.mark.parametrize("reason", ["", "   "])
def test_tc23_reject_empty_reason(fields: dict, reason: str) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(ValidationError):
        node.abandon(reason)
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [RUNNING, COMPLETED, ABANDONED])
def test_tc24_parameters_locked(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.set_parameters([("new", 1)])
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [RUNNING, COMPLETED, ABANDONED])
def test_tc25_reject_restart(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.start()
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, COMPLETED, ABANDONED])
def test_tc26_reject_add_result_unless_running(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.add_result("Loss", 0.3)
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, COMPLETED, ABANDONED])
def test_tc27_reject_correction_unless_running(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.correct_result("Acc", 0.1)
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, COMPLETED, ABANDONED])
def test_tc28_reject_removal_unless_running(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.remove_result("Acc")
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, COMPLETED, ABANDONED])
def test_tc29_reject_completion_unless_running(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.complete()
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [COMPLETED, ABANDONED])
def test_tc30_reject_abandon_in_final_status(fields: dict) -> None:
    node = ExperimentNode(**fields)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.abandon("new reason")
    assert NODE_STATE(node) == before


def test_tc31_check_status_before_reason() -> None:
    node = ExperimentNode(**COMPLETED)
    before = NODE_STATE(node)
    with pytest.raises(InvalidStateError):
        node.abandon("")
    assert NODE_STATE(node) == before


@pytest.mark.parametrize("fields", [PLANNED, RUNNING, COMPLETED, ABANDONED])
def test_tc32_edit_details_in_every_status(fields: dict) -> None:
    node = ExperimentNode(**fields)
    times = node.created_at, node.executed_at
    status = node.status
    attachments = [Attachment("Report", "results/report.txt")]
    node.edit_details(" New title ", "  New notes\n", attachments)
    attachments.clear()
    assert node.title == "New title"
    assert node.notes == "  New notes\n"
    assert node.attachments == [Attachment("Report", "results/report.txt")]
    assert node.status is status
    assert (node.created_at, node.executed_at) == times


@pytest.mark.parametrize(
    "title, attachment",
    [
        ("", Attachment("Image", "a.png")),
        ("  ", Attachment("Image", "a.png")),
        ("New title", Attachment("", "a.png")),
        ("New title", Attachment("Image", "")),
        ("New title", Attachment("   ", "a.png")),
        ("New title", Attachment("Image", "   ")),
    ],
)
def test_tc33_invalid_details_are_atomic(title: str, attachment: Attachment) -> None:
    node = ExperimentNode(**COMPLETED)
    before = NODE_STATE(node)
    with pytest.raises(ValidationError):
        node.edit_details(title, "New notes", [Attachment("Valid", "b.png"), attachment])
    assert NODE_STATE(node) == before


def test_tc34_read_only_properties_and_collection_copies() -> None:
    node = ExperimentNode(**COMPLETED)
    before = NODE_STATE(node)
    with pytest.raises(AttributeError):
        node.status = NodeStatus.PLANNED
    assert NODE_STATE(node) == before
    node.parameters["LR"] = 42
    node.results.clear()
    node.attachments.clear()
    node.parent_ids.clear()
    node.child_ids.append("another")
    assert node.parameters == {"LR": 0.01, "optimizer": "adam"}
    assert node.results == {"Acc": 0.9}
    assert node.attachments == [Attachment("Loss curve", "images/loss.png")]
    assert len(node.parent_ids) == 2
    assert node.child_ids == []
    assert NODE_STATE(node) == before
