from dataclasses import dataclass
from enum import Enum
from typing import TypeAlias


Value: TypeAlias = int | float | str | bool


class NodeStatus(Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"


@dataclass(frozen=True)
class Attachment:
    label: str
    target: str


@dataclass(frozen=True)
class SearchCondition:
    name: str
    operator: str
    value: Value | None


@dataclass(frozen=True)
class SearchFilter:
    keyword: str = ""
    statuses: tuple[NodeStatus, ...] = ()
    conditions: tuple[SearchCondition, ...] = ()


@dataclass(frozen=True)
class DeletePreview:
    node_id: str
    new_parent_id: str
    moved_child_ids: list[str]
    unlinked_child_ids: list[str]
    promoted_child_ids: list[str]
