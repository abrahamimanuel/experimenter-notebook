from copy import deepcopy
from math import isfinite
from pathlib import Path

from .errors import InvalidStateError, StorageError
from .graph import ExperimentGraph
from .models import Attachment, DeletePreview, SearchCondition, SearchFilter, Value
from .node import ExperimentNode
from .repository import NodeStorageRepository


class NotebookService:
    def __init__(self, repository: NodeStorageRepository) -> None:
        """Store the repository; the notebook starts closed."""
        self._repository = repository
        self._graph: ExperimentGraph | None = None

    def create_baseline(
        self, title: str, parameters: list[tuple[str, str]], notes: str
    ) -> ExperimentNode:
        """UC-01: Create the baseline experiment and save it."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = [(name, self._parse_value(value)) for name, value in parameters]
        node = ExperimentNode.create_baseline(title, parsed, notes)
        new_graph = ExperimentGraph([deepcopy(item) for item in self._graph.get_nodes()])
        new_graph.add_node(node)
        self._commit(new_graph, [node.node_id], None)
        return deepcopy(new_graph.get_node(node.node_id))

    def branch(self, parent_id: str, title: str, parameters: list[tuple[str, str]]) -> ExperimentNode:
        """UC-02: Branch a new planned experiment from an existing one."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = [(name, self._parse_value(value)) for name, value in parameters]
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        parent = new_graph.get_node(parent_id)
        child = parent.branch_child(title, parsed)
        new_graph.add_node(child)
        self._commit(new_graph, [child.node_id], None)
        return deepcopy(new_graph.get_node(child.node_id))

    def update_parameters(
        self, node_id: str, parameters: list[tuple[str, str]]
    ) -> ExperimentNode:
        """UC-03: Replace the parameters of a planned experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = [(name, self._parse_value(value)) for name, value in parameters]
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.set_parameters(parsed)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def start(self, node_id: str) -> ExperimentNode:
        """UC-03: Start a planned experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.start()
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def add_result(self, node_id: str, name: str, value: str) -> ExperimentNode:
        """UC-03: Add a result to a running experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = self._parse_value(value)
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.add_result(name, parsed)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def correct_result(self, node_id: str, name: str, value: str) -> ExperimentNode:
        """UC-03: Correct a result of a running experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = self._parse_value(value)
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.correct_result(name, parsed)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def remove_result(self, node_id: str, name: str) -> ExperimentNode:
        """UC-03: Remove a result from a running experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.remove_result(name)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def complete(self, node_id: str) -> ExperimentNode:
        """UC-03: Complete a running experiment and record its finish time."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.complete()
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def abandon(self, node_id: str, reason: str) -> ExperimentNode:
        """UC-03: Abandon a planned or running experiment with a reason."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.abandon(reason)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def edit_details(
        self, node_id: str, title: str, notes: str, attachments: list[Attachment]
    ) -> ExperimentNode:
        """UC-03: Edit the title, notes and attachments of an experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        node = new_graph.get_node(node_id)
        node.edit_details(title, notes, attachments)
        self._commit(new_graph, [node_id], None)
        return deepcopy(new_graph.get_node(node_id))

    def open_notebook(self) -> None:
        """UC-04: Load every experiment from the notebook folder."""
        self._graph = None
        self._graph = self._repository.load_all()

    def get_nodes(self) -> list[ExperimentNode]:
        """UC-04: Return independent copies of all experiments."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        return [deepcopy(node) for node in self._graph.get_nodes()]

    def get_node(self, node_id: str) -> ExperimentNode:
        """UC-04: Return an independent copy of one experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        return deepcopy(self._graph.get_node(node_id))

    def is_image(self, attachment: Attachment) -> bool:
        """UC-04: Tell whether an attachment targets an image file."""
        target = attachment.target
        if self.is_web_link(attachment):
            target = target.split("?")[0].split("#")[0]
        filename = target.rsplit("/", 1)[-1]
        if "." not in filename:
            return False
        return filename.rsplit(".", 1)[-1].lower() in {"png", "jpg", "jpeg", "gif", "webp"}

    def is_web_link(self, attachment: Attachment) -> bool:
        """UC-04: Tell whether an attachment targets a web link."""
        return attachment.target.lower().startswith(("http://", "https://"))

    def get_image(self, attachment: Attachment) -> Path | str:
        """UC-04: Resolve an attachment to an image path or a web link."""
        if self.is_web_link(attachment):
            return attachment.target
        return self._repository.find_image(attachment)

    def add_condition(
        self, search_filter: SearchFilter, name: str, operator: str, value: str
    ) -> SearchFilter:
        """UC-05: Build a new search filter with one more condition."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        parsed = self._parse_value(value)
        condition = SearchCondition(name, operator, parsed)
        new_filter = SearchFilter(
            keyword=search_filter.keyword,
            statuses=search_filter.statuses,
            conditions=(*search_filter.conditions, condition),
        )
        self._graph.search(new_filter)
        return new_filter

    def search(self, search_filter: SearchFilter) -> list[ExperimentNode]:
        """UC-05: Find experiments matching the given filters."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        return [deepcopy(node) for node in self._graph.search(search_filter)]

    def link_parent(self, child_id: str, parent_id: str) -> ExperimentNode:
        """UC-06: Link an extra parent to an experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        new_graph.link_parent(child_id, parent_id)
        self._commit(new_graph, [child_id], None)
        return deepcopy(new_graph.get_node(child_id))

    def unlink_parent(self, child_id: str, parent_id: str) -> ExperimentNode:
        """UC-06: Unlink an extra parent from an experiment."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        new_graph.unlink_parent(child_id, parent_id)
        self._commit(new_graph, [child_id], None)
        return deepcopy(new_graph.get_node(child_id))

    def preview_delete(self, node_id: str) -> DeletePreview:
        """UC-06: Show what deleting one experiment would change."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        return self._graph.preview_delete(node_id)

    def delete(self, node_id: str) -> None:
        """UC-06: Delete one experiment, keeping all of its children."""
        if self._graph is None:
            raise InvalidStateError("The notebook is not open.")
        preview = self._graph.preview_delete(node_id)
        changed_ids = [*preview.moved_child_ids, *preview.unlinked_child_ids]
        new_graph = ExperimentGraph([deepcopy(node) for node in self._graph.get_nodes()])
        new_graph.delete_node(node_id)
        self._commit(new_graph, changed_ids, node_id)

    def _parse_value(self, text: str) -> Value | None:
        trimmed = text.strip()
        if not trimmed:
            return None
        lowered = trimmed.lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
        if "_" in trimmed:
            return trimmed
        try:
            return int(trimmed)
        except ValueError:
            pass
        try:
            number = float(trimmed)
        except ValueError:
            return trimmed
        if not isfinite(number):
            return trimmed
        return number

    def _commit(
        self, new_graph: ExperimentGraph, changed_ids: list[str], deleted_id: str | None
    ) -> None:
        saved: list[str] = []
        try:
            for node_id in changed_ids:
                self._repository.save_node(new_graph.get_node(node_id))
                saved.append(node_id)
            if deleted_id is not None:
                self._repository.delete_node(deleted_id)
        except StorageError as error:
            failed_paths = list(error.paths)
            unrestored: list[str] = []
            for node_id in saved:
                try:
                    self._repository.save_node(self._graph.get_node(node_id))
                except StorageError as rollback_error:
                    unrestored.extend(rollback_error.paths)
            if unrestored:
                self._graph = None
                raise StorageError(f"Could not restore files: {unrestored}.", unrestored) from error
            raise StorageError(str(error), failed_paths) from error
        self._graph = new_graph
