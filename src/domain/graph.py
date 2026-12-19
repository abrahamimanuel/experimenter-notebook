from graphlib import CycleError, TopologicalSorter

from .errors import CycleDetectedError, ValidationError
from .models import DeletePreview, SearchFilter
from .node import ExperimentNode
from .search import GraphSearchEngine


class ExperimentGraph:
    def __init__(self, nodes: list[ExperimentNode]) -> None:
        """UC-04: Validate all saved parent links before rebuilding child links."""
        self._nodes: dict[str, ExperimentNode] = {}
        self._search_engine = GraphSearchEngine()
        for node in nodes:
            if node.node_id in self._nodes:
                raise ValidationError("Duplicate experiment ID.", [node.node_id])
            self._nodes[node.node_id] = node
        self._check_graph()
        self._rebuild_child_ids()

    def get_nodes(self) -> list[ExperimentNode]:
        """UC-04, UC-05: Return the experiments in a separate list."""
        return list(self._nodes.values())

    def get_node(self, node_id: str) -> ExperimentNode:
        """UC-02, UC-03, UC-04, UC-06: Look up an experiment by ID."""
        if node_id not in self._nodes:
            raise ValidationError(f"Experiment {node_id} does not exist.", [node_id])
        return self._nodes[node_id]

    def get_baseline(self) -> ExperimentNode | None:
        """UC-01, UC-04: Find the baseline, or None for an empty notebook."""
        return next((node for node in self._nodes.values() if node.primary_parent_id is None), None)

    def add_node(self, node: ExperimentNode) -> None:
        """UC-01, UC-02: Validate the proposed membership before accepting a new node."""
        candidate = ExperimentGraph([*self._nodes.values(), node])
        self._nodes = candidate._nodes

    def link_parent(self, child_id: str, parent_id: str) -> None:
        """UC-06: Link an extra parent only if the graph remains acyclic."""
        child = self.get_node(child_id)
        self.get_node(parent_id)
        if self._creates_cycle(child_id, parent_id):
            raise CycleDetectedError(
                "Linking this parent would create a cycle.", list(dict.fromkeys([child_id, parent_id]))
            )
        try:
            child.add_extra_parent(parent_id)
        except ValidationError as error:
            raise ValidationError(str(error), [child_id, parent_id]) from error
        self._rebuild_child_ids()

    def unlink_parent(self, child_id: str, parent_id: str) -> None:
        """UC-06: Remove an extra parent link from both sides."""
        child = self.get_node(child_id)
        self.get_node(parent_id)
        try:
            child.remove_extra_parent(parent_id)
        except ValidationError as error:
            raise ValidationError(str(error), [child_id, parent_id]) from error
        self._rebuild_child_ids()

    def preview_delete(self, node_id: str) -> DeletePreview:
        """UC-06: Identify moves, removed extra links and promotions without editing nodes."""
        node = self.get_node(node_id)
        new_parent_id = node.primary_parent_id
        if new_parent_id is None:
            raise ValidationError("The baseline cannot be deleted.", [node_id])

        moved: list[str] = []
        unlinked: list[str] = []
        promoted: list[str] = []
        for child_id in node.child_ids:
            child = self.get_node(child_id)
            if child.primary_parent_id == node_id:
                moved.append(child_id)
                if new_parent_id in child.parent_ids:
                    promoted.append(child_id)
            else:
                unlinked.append(child_id)
        return DeletePreview(node_id, new_parent_id, moved, unlinked, promoted)

    def delete_node(self, node_id: str) -> None:
        """UC-06: Delete one experiment, keeping all children and their data."""
        preview = self.preview_delete(node_id)
        for child_id in preview.moved_child_ids:
            self._nodes[child_id].move_to_parent(preview.new_parent_id)
        for child_id in preview.unlinked_child_ids:
            self._nodes[child_id].remove_extra_parent(node_id)
        del self._nodes[node_id]
        self._rebuild_child_ids()

    def search(self, search_filter: SearchFilter) -> list[ExperimentNode]:
        """UC-05: Search the current experiments using the supplied filters."""
        return self._search_engine.search(self.get_nodes(), search_filter)

    def _check_graph(self) -> None:
        parents = {node.node_id: node.parent_ids for node in self._nodes.values()}
        missing = [
            node_id for node_id, ids in parents.items()
            if any(parent_id not in self._nodes for parent_id in ids)
        ]
        if missing:
            raise ValidationError("An experiment refers to a missing parent.", missing)

        baselines = [node_id for node_id, ids in parents.items() if not ids]
        if self._nodes and len(baselines) != 1:
            raise ValidationError(
                "A non-empty notebook must have exactly one baseline.", baselines or list(self._nodes)
            )

        try:
            TopologicalSorter(parents).prepare()
        except CycleError as error:
            # graphlib repeats the starting ID at the end of the cycle path.
            raise CycleDetectedError("The parent links form a cycle.", error.args[1][:-1]) from error

    def _creates_cycle(self, child_id: str, parent_id: str) -> bool:
        # Follow both primary and extra parents back from the proposed parent.
        pending = [parent_id]
        visited: set[str] = set()
        while pending:
            current = pending.pop()
            if current == child_id:
                return True
            if current not in visited:
                visited.add(current)
                pending.extend(self._nodes[current].parent_ids)
        return False

    def _rebuild_child_ids(self) -> None:
        children: dict[str, list[str]] = {node_id: [] for node_id in self._nodes}
        for node in self._nodes.values():
            for parent_id in node.parent_ids:
                children[parent_id].append(node.node_id)
        for node_id, child_ids in children.items():
            self._nodes[node_id].set_child_ids(child_ids)
