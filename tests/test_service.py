from pathlib import Path

import pytest

from src.domain.errors import CycleDetectedError, InvalidStateError, StorageError, ValidationError
from src.domain.models import Attachment, NodeStatus, SearchFilter
from src.domain.repository import NodeStorageRepository
from src.domain.service import NotebookService


def graph_snapshot(service: NotebookService) -> dict:
    return {
        node.node_id: (
            node.title,
            node.status,
            node.parameters,
            node.results,
            node.notes,
            tuple(node.attachments),
            node.created_at,
            node.executed_at,
            node.abandon_reason,
            node.primary_parent_id,
            tuple(node.parent_ids),
            tuple(node.child_ids),
        )
        for node in service.get_nodes()
    }


def files_snapshot(folder: Path) -> dict:
    return {path.name: path.read_bytes() for path in sorted(folder.glob("*.md"))}


def test_tc77_parse_values(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    parameters = [
        ("a", "10"), ("b", "-2.5"), ("c", "1e-3"), ("d", "true"), ("e", "True"),
        ("f", "adam"), ("g", "nan"), ("h", "inf"), ("i", "1e999"), ("j", " 5 "),
        ("k", "   "), ("l", ""), ("m", "2024_01"), ("n", "1_000"),
    ]
    node = service.create_baseline("Baseline", parameters, "")
    values = node.parameters
    assert values["a"] == 10 and isinstance(values["a"], int)
    assert values["b"] == -2.5
    assert values["c"] == 0.001
    assert values["d"] is True
    assert values["e"] is True
    assert values["f"] == "adam"
    assert values["g"] == "nan"
    assert values["h"] == "inf"
    assert values["i"] == "1e999"
    assert values["j"] == 5 and isinstance(values["j"], int)
    assert values["k"] is None
    assert values["l"] is None
    assert values["m"] == "2024_01" and isinstance(values["m"], str)
    assert values["n"] == "1_000" and isinstance(values["n"], str)


def test_tc78_create_baseline_reopen(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    created = service.create_baseline("Baseline", [("lr", "0.001"), ("opt", "adam")], "notes")

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    loaded = service2.get_node(created.node_id)
    assert loaded.node_id == created.node_id
    assert loaded.title == "Baseline"
    assert loaded.parameters == {"lr": 0.001, "opt": "adam"}
    assert loaded.notes == "notes"
    assert loaded.status is NodeStatus.PLANNED


def test_tc79_create_baseline_twice(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    first = service.create_baseline("Baseline", [], "")
    before_graph = graph_snapshot(service)
    before_files = files_snapshot(tmp_path)
    with pytest.raises(ValidationError):
        service.create_baseline("Second", [], "")
    assert graph_snapshot(service) == before_graph
    assert files_snapshot(tmp_path) == before_files
    assert [path.name for path in tmp_path.glob("*.md")] == [f"{first.node_id}.md"]


def test_tc80_branch_and_missing_parent(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    parent_before = (tmp_path / f"{base.node_id}.md").read_bytes()

    child = service.branch(base.node_id, "Child", [])
    assert (tmp_path / f"{child.node_id}.md").exists()
    assert (tmp_path / f"{base.node_id}.md").read_bytes() == parent_before

    graph_before = graph_snapshot(service)
    files_before = files_snapshot(tmp_path)
    with pytest.raises(ValidationError):
        service.branch("nonexistent", "X", [])
    assert graph_snapshot(service) == graph_before
    assert files_snapshot(tmp_path) == files_before


def test_tc81_full_lifecycle(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    node = service.create_baseline("Base", [("lr", "0.1")], "")
    node = service.update_parameters(node.node_id, [("lr", "0.2"), ("batch", "8")])
    node = service.start(node.node_id)
    node = service.add_result(node.node_id, "acc1", "0.9")
    node = service.add_result(node.node_id, "acc2", "0.8")
    node = service.correct_result(node.node_id, "acc1", "0.95")
    node = service.remove_result(node.node_id, "acc2")
    node = service.edit_details(node.node_id, "Base v2", "note", [Attachment("Loss", "loss.png")])
    node = service.complete(node.node_id)

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    loaded = service2.get_node(node.node_id)
    assert loaded.status is NodeStatus.COMPLETED
    assert loaded.parameters == {"lr": 0.2, "batch": 8}
    assert loaded.results == {"acc1": 0.95}
    assert loaded.title == "Base v2"
    assert loaded.notes == "note"
    assert loaded.attachments == [Attachment("Loss", "loss.png")]
    assert loaded.executed_at is not None
    assert loaded.created_at is not None


def test_tc82_abandon_reopen(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    node = service.create_baseline("Base", [], "")
    service.abandon(node.node_id, "too slow")

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    loaded = service2.get_node(node.node_id)
    assert loaded.status is NodeStatus.ABANDONED
    assert loaded.abandon_reason == "too slow"


def test_tc83_link_unlink_reopen(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    a = service.branch(base.node_id, "A", [])
    b = service.branch(base.node_id, "B", [])
    service.link_parent(a.node_id, b.node_id)

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    assert set(service2.get_node(a.node_id).parent_ids) == {base.node_id, b.node_id}

    service2.unlink_parent(a.node_id, b.node_id)
    service3 = NotebookService(NodeStorageRepository(tmp_path))
    service3.open_notebook()
    assert service3.get_node(a.node_id).parent_ids == [base.node_id]


def test_tc84_link_loop(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    a = service.branch(base.node_id, "A", [])
    b = service.branch(a.node_id, "B", [])
    before_graph = graph_snapshot(service)
    before_files = files_snapshot(tmp_path)
    with pytest.raises(CycleDetectedError):
        service.link_parent(a.node_id, b.node_id)
    assert graph_snapshot(service) == before_graph
    assert files_snapshot(tmp_path) == before_files


def test_tc85_delete_reopen(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    d = service.branch(base.node_id, "D", [])
    m = service.branch(d.node_id, "M", [])
    u = service.branch(base.node_id, "U", [])
    service.link_parent(u.node_id, d.node_id)

    preview = service.preview_delete(d.node_id)
    assert preview.node_id == d.node_id
    assert preview.new_parent_id == base.node_id
    assert preview.moved_child_ids == [m.node_id]
    assert preview.unlinked_child_ids == [u.node_id]

    base_file_before = (tmp_path / f"{base.node_id}.md").read_bytes()
    service.delete(d.node_id)
    assert not (tmp_path / f"{d.node_id}.md").exists()
    assert (tmp_path / f"{base.node_id}.md").read_bytes() == base_file_before

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    assert service2.get_node(m.node_id).primary_parent_id == base.node_id
    assert service2.get_node(u.node_id).primary_parent_id == base.node_id
    assert set(service2.get_node(u.node_id).parent_ids) == {base.node_id}
    assert {path.stem for path in tmp_path.glob("*.md")} == {base.node_id, m.node_id, u.node_id}


def test_tc86_delete_save_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    service = NotebookService(repo)
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    d = service.branch(base.node_id, "D", [])
    m = service.branch(d.node_id, "M", [])
    u = service.branch(base.node_id, "U", [])
    service.link_parent(u.node_id, d.node_id)

    calls: list[tuple[str, str]] = []
    real_save = repo.save_node
    real_delete = repo.delete_node

    def spy_save(node: object) -> None:
        calls.append(("save", node.node_id))
        real_save(node)

    def spy_delete(node_id: str) -> None:
        calls.append(("delete", node_id))
        real_delete(node_id)

    monkeypatch.setattr(repo, "save_node", spy_save)
    monkeypatch.setattr(repo, "delete_node", spy_delete)

    service.delete(d.node_id)

    assert ("delete", d.node_id) in calls
    delete_index = calls.index(("delete", d.node_id))
    assert all(call[0] == "save" for call in calls[:delete_index])
    assert calls[-1] == ("delete", d.node_id)


def test_tc87_save_second_child_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    service = NotebookService(repo)
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    d = service.branch(base.node_id, "D", [])
    service.branch(d.node_id, "M", [])
    service.branch(d.node_id, "U", [])
    before_graph = graph_snapshot(service)
    before_files = files_snapshot(tmp_path)

    real_save = repo.save_node
    real_delete = repo.delete_node
    count = {"n": 0}
    delete_calls = {"n": 0}

    def flaky_save(node: object) -> None:
        count["n"] += 1
        if count["n"] == 2:
            raise StorageError("cannot save", [str(tmp_path / f"{node.node_id}.md")])
        real_save(node)

    def spy_delete(node_id: str) -> None:
        delete_calls["n"] += 1
        real_delete(node_id)

    monkeypatch.setattr(repo, "save_node", flaky_save)
    monkeypatch.setattr(repo, "delete_node", spy_delete)
    with pytest.raises(StorageError):
        service.delete(d.node_id)

    assert delete_calls["n"] == 0
    assert graph_snapshot(service) == before_graph
    assert files_snapshot(tmp_path) == before_files

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    assert {node.node_id for node in service2.get_nodes()} == set(before_graph)


def test_tc87_delete_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    service = NotebookService(repo)
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    d = service.branch(base.node_id, "D", [])
    service.branch(d.node_id, "M", [])
    before_graph = graph_snapshot(service)
    before_files = files_snapshot(tmp_path)

    def fail_delete(node_id: str) -> None:
        raise StorageError("cannot delete", [str(tmp_path / f"{node_id}.md")])

    monkeypatch.setattr(repo, "delete_node", fail_delete)
    with pytest.raises(StorageError):
        service.delete(d.node_id)

    assert graph_snapshot(service) == before_graph
    assert files_snapshot(tmp_path) == before_files

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()
    assert {node.node_id for node in service2.get_nodes()} == set(before_graph)


def test_tc87_rollback_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    service = NotebookService(repo)
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    d = service.branch(base.node_id, "D", [])
    m1 = service.branch(d.node_id, "M1", [])
    m2 = service.branch(d.node_id, "M2", [])
    service.branch(d.node_id, "M3", [])

    m2_before = (tmp_path / f"{m2.node_id}.md").read_bytes()

    real_save = repo.save_node
    count = {"n": 0}

    def flaky_save(node: object) -> None:
        count["n"] += 1
        if count["n"] in (3, 4):
            raise StorageError("cannot restore", [str(tmp_path / f"{node.node_id}.md")])
        real_save(node)

    monkeypatch.setattr(repo, "save_node", flaky_save)
    with pytest.raises(StorageError) as exc:
        service.delete(d.node_id)

    assert exc.value.paths == [str(tmp_path / f"{m1.node_id}.md")]
    assert (tmp_path / f"{m2.node_id}.md").read_bytes() == m2_before
    with pytest.raises(InvalidStateError):
        service.get_nodes()

    service2 = NotebookService(NodeStorageRepository(tmp_path))
    service2.open_notebook()


@pytest.mark.parametrize(
    "action",
    [
        "create", "branch", "update_parameters", "start", "add_result", "correct_result",
        "remove_result", "complete", "abandon", "edit_details", "link_parent", "unlink_parent",
    ],
)
def test_tc88_save_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str) -> None:
    folder = tmp_path / action
    folder.mkdir()
    repo = NodeStorageRepository(folder)
    service = NotebookService(repo)
    service.open_notebook()

    base = None
    a = None
    b = None
    if action != "create":
        base = service.create_baseline("Base", [], "")
        if action == "branch":
            service.branch(base.node_id, "Child", [])
        elif action in ("add_result", "correct_result", "remove_result", "complete"):
            service.start(base.node_id)
            service.add_result(base.node_id, "acc", "0.9")
        elif action in ("link_parent", "unlink_parent"):
            a = service.branch(base.node_id, "A", [])
            b = service.branch(base.node_id, "B", [])
            if action == "unlink_parent":
                service.link_parent(a.node_id, b.node_id)

    before_graph = graph_snapshot(service)
    before_files = files_snapshot(folder)

    def fail_save(node: object) -> None:
        raise StorageError("cannot save", [str(folder / f"{node.node_id}.md")])

    monkeypatch.setattr(repo, "save_node", fail_save)

    with pytest.raises(StorageError):
        if action == "create":
            service.create_baseline("New", [], "")
        elif action == "branch":
            service.branch(base.node_id, "Child2", [])
        elif action == "update_parameters":
            service.update_parameters(base.node_id, [("lr", "0.1")])
        elif action == "start":
            service.start(base.node_id)
        elif action == "add_result":
            service.add_result(base.node_id, "acc2", "0.8")
        elif action == "correct_result":
            service.correct_result(base.node_id, "acc", "0.8")
        elif action == "remove_result":
            service.remove_result(base.node_id, "acc")
        elif action == "complete":
            service.complete(base.node_id)
        elif action == "abandon":
            service.abandon(base.node_id, "too slow")
        elif action == "edit_details":
            service.edit_details(base.node_id, "New", "notes changed", [Attachment("Loss", "loss.png")])
        elif action == "link_parent":
            service.link_parent(a.node_id, b.node_id)
        elif action == "unlink_parent":
            service.unlink_parent(a.node_id, b.node_id)

    assert graph_snapshot(service) == before_graph
    assert files_snapshot(folder) == before_files


def test_tc89_returned_node_is_copy(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()

    def mutate_and_verify(*nodes: object) -> None:
        before_graph = graph_snapshot(service)
        before_files = files_snapshot(tmp_path)
        for node in nodes:
            node.edit_details("Mutated", "changed", [Attachment("X", "x.png")])
        assert graph_snapshot(service) == before_graph
        assert files_snapshot(tmp_path) == before_files

    base = service.create_baseline("Base", [("lr", "0.1")], "")
    mutate_and_verify(base)

    a = service.branch(base.node_id, "A", [])
    mutate_and_verify(a)

    a = service.update_parameters(a.node_id, [("lr", "0.2")])
    mutate_and_verify(a)

    a = service.start(a.node_id)
    mutate_and_verify(a)

    a = service.add_result(a.node_id, "acc", "0.9")
    mutate_and_verify(a)

    a = service.correct_result(a.node_id, "acc", "0.95")
    mutate_and_verify(a)

    a = service.add_result(a.node_id, "acc2", "0.8")
    mutate_and_verify(a)
    a = service.remove_result(a.node_id, "acc2")
    mutate_and_verify(a)

    a = service.complete(a.node_id)
    mutate_and_verify(a)

    b = service.branch(base.node_id, "B", [])
    mutate_and_verify(b)
    b = service.abandon(b.node_id, "too slow")
    mutate_and_verify(b)

    base = service.edit_details(base.node_id, "Base2", "note", [])
    mutate_and_verify(base)

    a = service.link_parent(a.node_id, b.node_id)
    mutate_and_verify(a)

    a = service.unlink_parent(a.node_id, b.node_id)
    mutate_and_verify(a)

    mutate_and_verify(*service.get_nodes())

    mutate_and_verify(service.get_node(base.node_id))

    mutate_and_verify(*service.search(SearchFilter()))


def test_tc90_broken_file_open(tmp_path: Path) -> None:
    (tmp_path / "broken.md").write_bytes(b"just notes\n")
    service = NotebookService(NodeStorageRepository(tmp_path))
    with pytest.raises(StorageError):
        service.open_notebook()
    with pytest.raises(InvalidStateError):
        service.create_baseline("B", [], "")
    assert (tmp_path / "broken.md").read_bytes() == b"just notes\n"


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda s: s.create_baseline("B", [], ""), id="create_baseline"),
        pytest.param(lambda s: s.branch("x", "C", []), id="branch"),
        pytest.param(lambda s: s.update_parameters("x", [("a", "1")]), id="update_parameters"),
        pytest.param(lambda s: s.start("x"), id="start"),
        pytest.param(lambda s: s.add_result("x", "a", "1"), id="add_result"),
        pytest.param(lambda s: s.correct_result("x", "a", "1"), id="correct_result"),
        pytest.param(lambda s: s.remove_result("x", "a"), id="remove_result"),
        pytest.param(lambda s: s.complete("x"), id="complete"),
        pytest.param(lambda s: s.abandon("x", "r"), id="abandon"),
        pytest.param(lambda s: s.edit_details("x", "t", "n", []), id="edit_details"),
        pytest.param(lambda s: s.get_nodes(), id="get_nodes"),
        pytest.param(lambda s: s.get_node("x"), id="get_node"),
        pytest.param(lambda s: s.add_condition(SearchFilter(), "a", "=", "1"), id="add_condition"),
        pytest.param(lambda s: s.search(SearchFilter()), id="search"),
        pytest.param(lambda s: s.link_parent("x", "y"), id="link_parent"),
        pytest.param(lambda s: s.unlink_parent("x", "y"), id="unlink_parent"),
        pytest.param(lambda s: s.preview_delete("x"), id="preview_delete"),
        pytest.param(lambda s: s.delete("x"), id="delete"),
    ],
)
def test_tc90_methods_need_open_notebook(tmp_path: Path, call: object) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    with pytest.raises(InvalidStateError):
        call(service)
    assert list(tmp_path.glob("*.md")) == []


def test_tc90_reopen_broken_file(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    assert service.get_nodes() == []

    (tmp_path / "broken.md").write_bytes(b"just notes\n")
    with pytest.raises(StorageError):
        service.open_notebook()
    with pytest.raises(InvalidStateError):
        service.get_nodes()


def test_tc91_add_condition(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    service.create_baseline("Base", [], "")
    search_filter = SearchFilter()
    new_filter = service.add_condition(search_filter, "lr", "<=", "0.01")
    assert new_filter.keyword == ""
    assert new_filter.statuses == ()
    assert len(new_filter.conditions) == 1
    assert new_filter.conditions[0].name == "lr"
    assert new_filter.conditions[0].operator == "<="
    assert new_filter.conditions[0].value == 0.01

    old = search_filter
    with pytest.raises(ValidationError):
        service.add_condition(search_filter, "", "=", "1")
    assert search_filter == old
    assert search_filter.conditions == ()


def test_tc92_search_planned(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    base = service.create_baseline("Base", [], "")
    planned = service.branch(base.node_id, "P", [])
    running = service.branch(base.node_id, "R", [])
    service.start(running.node_id)

    results = service.search(SearchFilter(statuses=(NodeStatus.PLANNED,)))
    ids = {node.node_id for node in results}
    assert ids == {base.node_id, planned.node_id}
    assert running.node_id not in ids


def test_tc93_image_and_link(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    cases = [
        ("a.png", True, False),
        ("A.JPG", True, False),
        ("https://x.org/a.webp", True, True),
        ("https://x.org/page", False, True),
        ("log.txt", False, False),
        ("loss#2.png", True, False),
        ("https://x.org/a.png?v=1", True, True),
    ]
    for target, expected_image, expected_link in cases:
        attachment = Attachment("L", target)
        assert service.is_image(attachment) is expected_image
        assert service.is_web_link(attachment) is expected_link


def test_tc94_get_image(tmp_path: Path) -> None:
    service = NotebookService(NodeStorageRepository(tmp_path))
    service.open_notebook()
    (tmp_path / "images").mkdir()
    image = tmp_path / "images" / "x.png"
    image.write_bytes(b"png")

    missing = Attachment("Missing", "nope.png")
    node = service.create_baseline("Base", [], "")
    service.edit_details(node.node_id, "Base", "", [missing])

    assert service.get_image(Attachment("L", "https://x.org/a.png")) == "https://x.org/a.png"
    assert service.get_image(Attachment("F", "images/x.png")) == image

    with pytest.raises(StorageError):
        service.get_image(missing)

    assert len(service.get_nodes()) == 1

    service.open_notebook()
    loaded = service.get_node(node.node_id)
    assert loaded.attachments == [missing]


def test_tc95_no_ui_imports() -> None:
    import src.domain as domain_package

    domain_dir = Path(domain_package.__file__).parent
    for pyfile in domain_dir.glob("*.py"):
        text = pyfile.read_text(encoding="utf-8")
        assert "nicegui" not in text, pyfile.name
        assert "src.ui" not in text, pyfile.name
