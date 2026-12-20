import os
from datetime import datetime
from pathlib import Path

import yaml

from .errors import CycleDetectedError, StorageError, ValidationError
from .graph import ExperimentGraph
from .models import Attachment, NodeStatus
from .node import ExperimentNode


class NodeStorageRepository:
    def __init__(self, folder: Path) -> None:
        """UC-04: Remember the notebook folder. It is created on the first load."""
        self._folder = Path(folder)

    def load_all(self) -> ExperimentGraph:
        """UC-04: Read every .md file, rebuild child links and return the graph."""
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise StorageError(f"Cannot create the notebook folder {self._folder}.", [str(self._folder)]) from error

        try:
            entries = sorted(self._folder.iterdir(), key=lambda entry: entry.name)
        except OSError as error:
            raise StorageError(f"Cannot list the notebook folder {self._folder}.", [str(self._folder)]) from error

        nodes: list[ExperimentNode] = []
        for path in entries:
            if path.is_file() and path.suffix == ".md":
                nodes.append(self._from_markdown(path))

        try:
            return ExperimentGraph(nodes)
        except (ValidationError, CycleDetectedError) as error:
            paths = [str(self._folder / f"{node_id}.md") for node_id in error.node_ids]
            raise StorageError(str(error), paths) from error

    def save_node(self, node: ExperimentNode) -> None:
        """UC-01, UC-02, UC-03, UC-06: Write one experiment atomically."""
        target = self._folder / f"{node.node_id}.md"
        temp = self._folder / f".{node.node_id}.tmp"
        try:
            temp.write_bytes(self._to_markdown(node).encode("utf-8"))
            os.replace(temp, target)
        except OSError as error:
            try:
                temp.unlink()
            except OSError:
                pass
            raise StorageError(f"Cannot save {target.name}.", [str(target)]) from error

    def delete_node(self, node_id: str) -> None:
        """UC-06: Remove the file of one experiment."""
        target = self._folder / f"{node_id}.md"
        try:
            target.unlink()
        except OSError as error:
            raise StorageError(f"Cannot delete {target.name}.", [str(target)]) from error

    def find_image(self, attachment: Attachment) -> Path:
        """UC-04: Resolve an attachment to a readable image file."""
        raw = Path(attachment.target)
        path = raw if raw.is_absolute() else self._folder / raw
        if not path.exists():
            raise StorageError(f"Image not found: {path}.", [str(path)])
        if not path.is_file():
            raise StorageError(f"Not an image file: {path}.", [str(path)])
        try:
            with path.open("rb") as handle:
                handle.read(1)
        except OSError as error:
            raise StorageError(f"Cannot read image {path}.", [str(path)]) from error
        return path

    def _to_markdown(self, node: ExperimentNode) -> str:
        frontmatter = {
            "node_id": node.node_id,
            "title": node.title,
            "status": node.status.value,
            "created_at": node.created_at,
            "executed_at": node.executed_at,
            "primary_parent_id": node.primary_parent_id,
            "parent_ids": list(node.parent_ids),
            "parameters": dict(node.parameters),
            "results": dict(node.results),
            "attachments": [{"label": item.label, "target": item.target} for item in node.attachments],
            "abandon_reason": node.abandon_reason,
        }
        body = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)
        return "---\n" + body + "---\n" + node.notes

    def _from_markdown(self, path: Path) -> ExperimentNode:
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise StorageError(f"Cannot read {path.name}.", [str(path)]) from error

        lines = text.split("\n")
        if not lines or lines[0] not in ("---", "---\r"):
            raise StorageError(f"{path.name} has no frontmatter.", [str(path)])
        closing = None
        for index in range(1, len(lines)):
            if lines[index] in ("---", "---\r"):
                closing = index
                break
        if closing is None:
            raise StorageError(f"{path.name} has no end of its frontmatter.", [str(path)])
        frontmatter = "\n".join(lines[1:closing])
        notes = "\n".join(lines[closing + 1:])

        try:
            root = yaml.compose(frontmatter, Loader=yaml.SafeLoader)
            data = yaml.safe_load(frontmatter)
        except (yaml.YAMLError, ValueError) as error:
            raise StorageError(f"{path.name} has broken YAML.", [str(path)]) from error

        stack = [root]
        while stack:
            current = stack.pop()
            if isinstance(current, yaml.MappingNode):
                seen: set[str] = set()
                for key_node, _value_node in current.value:
                    key = key_node.value
                    if key in seen:
                        raise StorageError(f"Repeated key {key!r} in {path.name}.", [str(path)])
                    seen.add(key)
                for key_node, value_node in current.value:
                    stack.append(key_node)
                    stack.append(value_node)
            elif isinstance(current, yaml.SequenceNode):
                stack.extend(current.value)

        if not isinstance(data, dict):
            raise StorageError(f"{path.name} has no frontmatter data.", [str(path)])

        for field in (
            "node_id", "title", "status", "created_at", "executed_at",
            "primary_parent_id", "parent_ids", "parameters", "results",
            "attachments", "abandon_reason",
        ):
            if field not in data:
                raise StorageError(f"{path.name} is missing the field {field!r}.", [str(path)])

        node_id = data["node_id"]
        if not isinstance(node_id, str):
            raise StorageError(f"{path.name} has no node_id.", [str(path)])
        if node_id != path.stem:
            raise StorageError(f"{path.name} is named differently than its node_id.", [str(path)])

        status_text = data["status"]
        if not isinstance(status_text, str):
            raise StorageError(f"{path.name} has no status.", [str(path)])
        try:
            status = NodeStatus(status_text)
        except ValueError:
            raise StorageError(f"{path.name} has an unknown status {status_text!r}.", [str(path)])

        created_at_value = data["created_at"]
        if isinstance(created_at_value, datetime):
            created_at = created_at_value
        elif isinstance(created_at_value, str):
            try:
                created_at = datetime.fromisoformat(created_at_value)
            except ValueError:
                raise StorageError(f"{path.name} has a broken created_at.", [str(path)])
        else:
            raise StorageError(f"{path.name} has no created_at.", [str(path)])

        executed_at_value = data["executed_at"]
        executed_at = None
        if executed_at_value is not None:
            if isinstance(executed_at_value, datetime):
                executed_at = executed_at_value
            elif isinstance(executed_at_value, str):
                try:
                    executed_at = datetime.fromisoformat(executed_at_value)
                except ValueError:
                    raise StorageError(f"{path.name} has a broken executed_at.", [str(path)])
            else:
                raise StorageError(f"{path.name} has a broken executed_at.", [str(path)])

        attachments: list[Attachment] = []
        raw_attachments = data["attachments"]
        if not isinstance(raw_attachments, list):
            raise StorageError(f"{path.name} has broken attachments.", [str(path)])
        for item in raw_attachments:
            if not isinstance(item, dict):
                raise StorageError(f"{path.name} has broken attachments.", [str(path)])
            attachments.append(Attachment(item.get("label"), item.get("target")))

        try:
            return ExperimentNode(
                node_id=node_id,
                title=data["title"],
                created_at=created_at,
                executed_at=executed_at,
                status=status,
                parameters=data["parameters"],
                results=data["results"],
                notes=notes,
                attachments=attachments,
                abandon_reason=data["abandon_reason"],
                primary_parent_id=data["primary_parent_id"],
                parent_ids=data["parent_ids"],
            )
        except ValidationError as error:
            raise StorageError(f"{path.name} is broken: {error}", [str(path)]) from error
