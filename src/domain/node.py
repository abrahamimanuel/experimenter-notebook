from __future__ import annotations

import uuid
from copy import copy
from datetime import datetime
from math import isfinite

from .errors import InvalidStateError, ValidationError
from .models import Attachment, NodeStatus, Value


class ExperimentNode:
    def __init__(
        self,
        node_id: str,
        title: str,
        created_at: datetime,
        executed_at: datetime | None,
        status: NodeStatus,
        parameters: dict[str, Value | None],
        results: dict[str, Value],
        notes: str,
        attachments: list[Attachment],
        abandon_reason: str | None,
        primary_parent_id: str | None,
        parent_ids: list[str],
    ) -> None:
        """UC-01, UC-02, UC-04: Validate a new or restored experiment."""
        self._node_id = node_id
        self._title = title
        self._created_at = created_at
        self._executed_at = executed_at
        self._status = status
        self._parameters = parameters
        self._results = results
        self._notes = notes
        self._attachments = attachments
        self._abandon_reason = abandon_reason
        self._primary_parent_id = primary_parent_id
        self._parent_ids = parent_ids
        self._child_ids: list[str] = []
        self._check_rules()
        self._attachments = attachments.copy()
        self._parent_ids = parent_ids.copy()

    @property
    def node_id(self) -> str:
        return self._node_id

    @property
    def title(self) -> str:
        return self._title

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def executed_at(self) -> datetime | None:
        return self._executed_at

    @property
    def status(self) -> NodeStatus:
        return self._status

    @property
    def parameters(self) -> dict[str, Value | None]:
        return self._parameters.copy()

    @property
    def results(self) -> dict[str, Value]:
        return self._results.copy()

    @property
    def notes(self) -> str:
        return self._notes

    @property
    def attachments(self) -> list[Attachment]:
        return self._attachments.copy()

    @property
    def abandon_reason(self) -> str | None:
        return self._abandon_reason

    @property
    def primary_parent_id(self) -> str | None:
        return self._primary_parent_id

    @property
    def parent_ids(self) -> list[str]:
        return self._parent_ids.copy()

    @property
    def child_ids(self) -> list[str]:
        return self._child_ids.copy()

    @staticmethod
    def create_baseline(
        title: str, parameters: list[tuple[str, Value | None]], notes: str
    ) -> ExperimentNode:
        """UC-01: Create a planned experiment without parents."""
        values = dict(parameters)
        if len(values) != len(parameters):
            raise ValidationError("Parameter names must be unique.")
        return ExperimentNode(
            node_id=uuid.uuid4().hex,
            title=title,
            created_at=datetime.now(),
            executed_at=None,
            status=NodeStatus.PLANNED,
            parameters=values,
            results={},
            notes=notes,
            attachments=[],
            abandon_reason=None,
            primary_parent_id=None,
            parent_ids=[],
        )

    def branch_child(
        self, title: str, parameters: list[tuple[str, Value | None]] | None = None
    ) -> ExperimentNode:
        """UC-02: Inherit parameters only when no replacement list is given."""
        values = self._parameters if parameters is None else dict(parameters)
        if parameters is not None and len(values) != len(parameters):
            raise ValidationError("Parameter names must be unique.")
        return ExperimentNode(
            node_id=uuid.uuid4().hex,
            title=title,
            created_at=datetime.now(),
            executed_at=None,
            status=NodeStatus.PLANNED,
            parameters=values,
            results={},
            notes="",
            attachments=[],
            abandon_reason=None,
            primary_parent_id=self._node_id,
            parent_ids=[self._node_id],
        )

    def start(self) -> None:
        """UC-03: Start a planned experiment with all listed values filled."""
        if self._status is not NodeStatus.PLANNED:
            raise InvalidStateError("Only a planned experiment can start.")
        if None in self._parameters.values():
            raise InvalidStateError("Fill in every listed parameter before starting.")
        self._status = NodeStatus.IN_PROGRESS

    def complete(self) -> None:
        """UC-03: Finish a running experiment and record its finish time."""
        if self._status is not NodeStatus.IN_PROGRESS:
            raise InvalidStateError("Only a running experiment can be completed.")
        if not self._results:
            raise InvalidStateError("Record at least one result before completing.")
        self._executed_at = datetime.now()
        self._status = NodeStatus.COMPLETED

    def abandon(self, reason: str) -> None:
        """UC-03: Stop a planned or running experiment, keeping its results."""
        if self._status not in (NodeStatus.PLANNED, NodeStatus.IN_PROGRESS):
            raise InvalidStateError("A finished experiment cannot be abandoned.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError("Give a reason for abandoning the experiment.")
        self._abandon_reason = reason.strip()
        self._status = NodeStatus.ABANDONED

    def set_parameters(self, parameters: list[tuple[str, Value | None]]) -> None:
        """UC-03: Replace the entire parameter list while planned."""
        if self._status is not NodeStatus.PLANNED:
            raise InvalidStateError("Only planned experiments can change parameters.")
        candidate = copy(self)
        candidate._parameters = dict(parameters)
        if len(candidate._parameters) != len(parameters):
            raise ValidationError("Parameter names must be unique.")
        candidate._check_rules()
        self._parameters = candidate._parameters

    def add_result(self, name: str, value: Value | None) -> None:
        """UC-03: Append a result without overwriting an existing name."""
        if self._status is not NodeStatus.IN_PROGRESS:
            raise InvalidStateError("Results can only be added while running.")
        if name in self._results:
            raise ValidationError("A result with that name already exists.")
        candidate = copy(self)
        candidate._results = {**self._results, name: value}
        candidate._check_rules()
        self._results = candidate._results

    def correct_result(self, name: str, value: Value | None) -> None:
        """UC-03: Change a result in place, preserving its name and order."""
        if self._status is not NodeStatus.IN_PROGRESS:
            raise InvalidStateError("Results can only be corrected while running.")
        key = name.strip().casefold()
        for existing in self._results:
            if existing.casefold() == key:
                candidate = copy(self)
                candidate._results = {**self._results, existing: value}
                candidate._check_rules()
                self._results = candidate._results
                return
        raise ValidationError("There is no result with that name.")

    def remove_result(self, name: str) -> None:
        """UC-03: Remove a named result while the experiment is running."""
        if self._status is not NodeStatus.IN_PROGRESS:
            raise InvalidStateError("Results can only be removed while running.")
        key = name.strip().casefold()
        for existing in self._results:
            if existing.casefold() == key:
                del self._results[existing]
                return
        raise ValidationError("There is no result with that name.")

    def edit_details(self, title: str, notes: str, attachments: list[Attachment]) -> None:
        """UC-03: Update the title, notes and attachments in any status."""
        candidate = copy(self)
        candidate._title = title
        candidate._notes = notes
        candidate._attachments = attachments
        candidate._check_rules()
        self._title = candidate._title
        self._notes = notes
        self._attachments = attachments.copy()

    def add_extra_parent(self, parent_id: str) -> None:
        """UC-06: Record an extra link after the graph checks for cycles."""
        if self._primary_parent_id is None or parent_id == self._node_id:
            raise ValidationError("Invalid extra parent.")
        if not isinstance(parent_id, str) or not parent_id.strip() or parent_id in self._parent_ids:
            raise ValidationError("An extra parent must be a new parent.")
        self._parent_ids.append(parent_id)

    def remove_extra_parent(self, parent_id: str) -> None:
        """UC-06: Remove an extra link without unlinking the primary parent."""
        if parent_id == self._primary_parent_id or parent_id not in self._parent_ids:
            raise ValidationError("Only an existing extra parent can be unlinked.")
        self._parent_ids.remove(parent_id)

    def move_to_parent(self, new_parent_id: str) -> None:
        """UC-06: Replace a deleted primary parent, promoting an extra link if present."""
        if (
            self._primary_parent_id is None
            or not isinstance(new_parent_id, str)
            or not new_parent_id.strip()
            or new_parent_id == self._node_id
        ):
            raise ValidationError("Invalid replacement primary parent.")
        extras = [
            parent for parent in self._parent_ids
            if parent not in (self._primary_parent_id, new_parent_id)
        ]
        self._parent_ids = [new_parent_id, *extras]
        self._primary_parent_id = new_parent_id

    def set_child_ids(self, child_ids: list[str]) -> None:
        """UC-02, UC-04, UC-06: Store child links rebuilt by the graph."""
        if not isinstance(child_ids, list) or any(
            not isinstance(child, str) or not child.strip() for child in child_ids
        ):
            raise ValidationError("Child IDs must be non-empty text.")
        if self._node_id in child_ids or len(set(child_ids)) != len(child_ids):
            raise ValidationError("Child links must be distinct and cannot link to self.")
        self._child_ids = child_ids.copy()

    def _check_rules(self) -> None:
        if not isinstance(self._status, NodeStatus):
            raise ValidationError("Unknown experiment status.")
        if not isinstance(self._node_id, str) or not self._node_id.strip():
            raise ValidationError("An experiment needs an ID.")
        if not isinstance(self._title, str) or not self._title.strip():
            raise ValidationError("An experiment needs a title.")
        if not isinstance(self._notes, str):
            raise ValidationError("Notes must be text.")
        if not isinstance(self._created_at, datetime):
            raise ValidationError("An experiment needs a creation time.")
        if self._status is NodeStatus.COMPLETED:
            if not isinstance(self._executed_at, datetime) or not self._results:
                raise ValidationError("A completed experiment needs a finish time and results.")
        elif self._executed_at is not None:
            raise ValidationError("Only completed experiments have a finish time.")
        if self._status is NodeStatus.PLANNED and self._results:
            raise ValidationError("A planned experiment cannot have results.")
        if self._status is NodeStatus.ABANDONED:
            if not isinstance(self._abandon_reason, str) or not self._abandon_reason.strip():
                raise ValidationError("An abandoned experiment needs a reason.")
        elif self._abandon_reason is not None:
            raise ValidationError("Only abandoned experiments have an abandon reason.")

        if not isinstance(self._attachments, list) or any(
            not isinstance(item, Attachment)
            or not isinstance(item.label, str) or not item.label.strip()
            or not isinstance(item.target, str) or not item.target.strip()
            for item in self._attachments
        ):
            raise ValidationError("Each attachment needs a label and a path or link.")
        if not isinstance(self._parent_ids, list) or any(
            not isinstance(parent, str) or not parent.strip() for parent in self._parent_ids
        ):
            raise ValidationError("Parent IDs must be non-empty text.")
        if self._primary_parent_id is None:
            if self._parent_ids:
                raise ValidationError("The baseline cannot have parents.")
        elif self._primary_parent_id not in self._parent_ids:
            raise ValidationError("The primary parent must be in the parent list.")
        if self._node_id in self._parent_ids or len(set(self._parent_ids)) != len(self._parent_ids):
            raise ValidationError("Parent links must be distinct and cannot link to self.")

        # Build fresh mappings: a candidate may still share the original node's data.
        parameters: dict[str, Value | None] = {}
        results: dict[str, Value] = {}
        for kind, values in (("parameter", self._parameters), ("result", self._results)):
            if not isinstance(values, dict) or len(values) > 20:
                raise ValidationError(f"Expected a mapping of at most 20 {kind}s.")
            seen: set[str] = set()
            for name, value in values.items():
                if not isinstance(name, str) or not name.strip() or "=" in name:
                    raise ValidationError(f"A {kind} name cannot be empty or contain '='.")
                name = name.strip()
                if name.casefold() in seen:
                    raise ValidationError(f"Duplicate {kind} name: {name}.")
                seen.add(name.casefold())
                if isinstance(value, str):
                    value = value.strip() or None
                if value is not None and not isinstance(value, Value):
                    raise ValidationError(f"Invalid {kind} value for {name}.")
                if isinstance(value, float) and not isfinite(value):
                    raise ValidationError(f"The number for {name} must be finite.")
                if kind == "result":
                    if value is None:
                        raise ValidationError("A result needs a value.")
                    results[name] = value
                else:
                    parameters[name] = value

        # A planned node may be abandoned before its parameters have been filled.
        if self._status in (NodeStatus.IN_PROGRESS, NodeStatus.COMPLETED) or results:
            if None in parameters.values():
                raise ValidationError("A started experiment cannot have empty parameters.")
        self._title = self._title.strip()
        if self._abandon_reason is not None:
            self._abandon_reason = self._abandon_reason.strip()
        self._parameters = parameters
        self._results = results
