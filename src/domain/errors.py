class ValidationError(Exception):
    """Invalid input or inconsistent experiment data."""

    def __init__(self, message: str, node_ids: list[str] | None = None) -> None:
        super().__init__(message)
        self.node_ids: list[str] = [] if node_ids is None else node_ids.copy()


class InvalidStateError(Exception):
    """The current experiment or notebook state does not allow this action."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


class CycleDetectedError(Exception):
    """The specified experiments form a cycle."""

    def __init__(self, message: str, node_ids: list[str] | None = None) -> None:
        super().__init__(message)
        self.node_ids: list[str] = [] if node_ids is None else node_ids.copy()


class StorageError(Exception):
    """The specified files could not be loaded, saved or removed."""

    def __init__(self, message: str, paths: list[str] | None = None) -> None:
        super().__init__(message)
        self.paths: list[str] = [] if paths is None else paths.copy()
