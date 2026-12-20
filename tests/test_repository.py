from datetime import date, datetime
import os
from pathlib import Path

import pytest
import yaml

from src.domain.errors import StorageError
from src.domain.models import Attachment, NodeStatus, Value
from src.domain.node import ExperimentNode
from src.domain.repository import NodeStorageRepository


def make_node(
    node_id: str,
    *,
    primary: str | None = None,
    extra: list[str] | None = None,
    status: NodeStatus = NodeStatus.PLANNED,
    parameters: dict[str, Value | None] | None = None,
    results: dict[str, Value] | None = None,
    notes: str = "",
    attachments: list[Attachment] | None = None,
    abandon_reason: str | None = None,
    created_at: datetime | None = None,
    executed_at: datetime | None = None,
    title: str | None = None,
) -> ExperimentNode:
    parent_ids = [] if primary is None else [primary, *(extra or [])]
    return ExperimentNode(
        node_id=node_id,
        title=title or f"Title {node_id}",
        created_at=created_at or datetime(2026, 1, 1, 10),
        executed_at=executed_at,
        status=status,
        parameters={} if parameters is None else parameters,
        results={} if results is None else results,
        notes=notes,
        attachments=[] if attachments is None else attachments,
        abandon_reason=abandon_reason,
        primary_parent_id=primary,
        parent_ids=parent_ids,
    )


def md_data(node_id: str, **overrides: object) -> dict:
    data: dict[str, object] = {
        "node_id": node_id,
        "title": f"Title {node_id}",
        "status": "PLANNED",
        "created_at": "2026-01-01 10:00:00",
        "executed_at": None,
        "primary_parent_id": None,
        "parent_ids": [],
        "parameters": {},
        "results": {},
        "attachments": [],
        "abandon_reason": None,
    }
    data.update(overrides)
    return data


def serialize(data: dict, notes: str = "") -> bytes:
    return ("---\n" + yaml.safe_dump(data, sort_keys=False, allow_unicode=True) + "---\n" + notes).encode("utf-8")


def write_md(folder: Path, name: str, data: dict, notes: str = "") -> Path:
    path = folder / name
    path.write_bytes(serialize(data, notes))
    return path


def md_snapshot(folder: Path) -> dict:
    return {path.name: path.read_bytes() for path in sorted(folder.glob("*.md"))}


def test_tc65_save_and_load_all_statuses(tmp_path: Path) -> None:
    repo = NodeStorageRepository(tmp_path)
    notes = "\r\nFirst line\r\n---\r\nΔοκιμή 中文\r\n"
    baseline = make_node(
        "base",
        parameters={"epochs": 10, "lr": 0.001, "optimizer": "adam", "augment": True, "dropout": False, "note": None},
        notes=notes,
        attachments=[Attachment("Loss curve", "images/loss.png")],
        created_at=datetime(2026, 1, 1, 10, 0, 0, 123456),
    )
    running = make_node(
        "a",
        primary="base",
        status=NodeStatus.IN_PROGRESS,
        parameters={"lr": 0.001},
        results={"lr": 0.95, "comment": "good", "converged": True},
    )
    completed = make_node(
        "b",
        primary="base",
        extra=["a"],
        status=NodeStatus.COMPLETED,
        results={"acc": 0.9},
        created_at=datetime(2026, 1, 2, 10),
        executed_at=datetime(2026, 1, 2, 11, 0, 0, 654321),
    )
    abandoned = make_node("c", primary="base", status=NodeStatus.ABANDONED, abandon_reason="too slow\n---\nretry later")
    expected = [baseline, running, completed, abandoned]

    for node in expected:
        repo.save_node(node)

    loaded = {node.node_id: node for node in repo.load_all().get_nodes()}
    assert set(loaded) == {"base", "a", "b", "c"}
    for original in expected:
        node = loaded[original.node_id]
        assert node.node_id == original.node_id
        assert node.title == original.title
        assert node.created_at == original.created_at
        assert node.executed_at == original.executed_at
        assert node.status == original.status
        assert list(node.parameters.items()) == list(original.parameters.items())
        assert list(node.results.items()) == list(original.results.items())
        assert node.notes == original.notes
        assert node.attachments == original.attachments
        assert node.abandon_reason == original.abandon_reason
        assert node.primary_parent_id == original.primary_parent_id
        assert list(node.parent_ids) == list(original.parent_ids)


def test_tc66_text_values_stay_text(tmp_path: Path) -> None:
    repo = NodeStorageRepository(tmp_path)
    node = make_node("base", parameters={"a": "nan", "b": "yes", "c": "2026-01-01"})
    repo.save_node(node)
    loaded = repo.load_all().get_node("base")
    assert loaded.parameters == {"a": "nan", "b": "yes", "c": "2026-01-01"}
    assert all(isinstance(value, str) for value in loaded.parameters.values())


def test_tc67_file_layout_and_title_change(tmp_path: Path) -> None:
    repo = NodeStorageRepository(tmp_path)
    node = make_node("base", title="Original", notes="Some notes")
    repo.save_node(node)
    path = tmp_path / "base.md"
    assert path.exists()
    assert [entry.name for entry in tmp_path.glob("*.md")] == ["base.md"]
    text = path.read_bytes().decode("utf-8")
    assert text.startswith("---")
    assert "created_at: 2026-01-01 10:00:00" in text
    assert "created_at: '" not in text
    assert "primary_parent_id" in text
    assert "parent_ids" in text
    assert "child_ids" not in text
    opening = text.index("---")
    closing = text.index("---", opening + 3)
    assert "Some notes" in text
    assert text.index("Some notes") > closing

    node.edit_details("New title", "Some notes", [])
    repo.save_node(node)
    assert [entry.name for entry in tmp_path.glob("*.md")] == ["base.md"]
    loaded = repo.load_all().get_node("base")
    assert loaded.title == "New title"
    assert loaded.notes == "Some notes"


def test_tc68_load_graph_links(tmp_path: Path) -> None:
    repo = NodeStorageRepository(tmp_path)
    base = make_node("base")
    a = make_node("a", primary="base")
    b = make_node("b", primary="base", extra=["a"])
    for node in (base, a, b):
        repo.save_node(node)

    graph = repo.load_all()
    assert graph.get_node("a").primary_parent_id == "base"
    assert set(graph.get_node("a").parent_ids) == {"base"}
    assert graph.get_node("b").primary_parent_id == "base"
    assert set(graph.get_node("b").parent_ids) == {"base", "a"}
    assert set(graph.get_node("base").child_ids) == {"a", "b"}
    assert graph.get_node("a").child_ids == ["b"]


def test_tc69_folder_creation_and_ignored_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = tmp_path / "nope" / "sub"
    assert NodeStorageRepository(missing).load_all().get_nodes() == []
    assert missing.exists()

    empty = tmp_path / "empty"
    empty.mkdir()
    assert NodeStorageRepository(empty).load_all().get_nodes() == []

    folder = tmp_path / "withtxt"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")
    assert NodeStorageRepository(folder).load_all().get_nodes() == []

    blocked = tmp_path / "blocked"
    blocked.mkdir()

    def fail_iterdir(path: object = None) -> None:
        raise OSError("cannot list")

    monkeypatch.setattr(Path, "iterdir", fail_iterdir)
    with pytest.raises(StorageError) as exc:
        NodeStorageRepository(blocked).load_all()
    assert exc.value.paths == [str(blocked)]


def test_tc70_broken_files(tmp_path: Path) -> None:
    fields = (
        "node_id", "title", "status", "created_at", "executed_at",
        "primary_parent_id", "parent_ids", "parameters", "results",
        "attachments", "abandon_reason",
    )
    cases: list[tuple[str, bytes, str | None]] = []

    for field in fields:
        node_id = f"miss_{field}"
        data = md_data(node_id)
        del data[field]
        cases.append((f"{node_id}.md", serialize(data), f"missing the field {field!r}"))

    cases.extend([
        ("nofm.md", b"just notes\n", "no frontmatter"),
        ("badyaml.md", b"---\nnode_id: [unclosed\n---\n", "broken YAML"),
        ("impossibledate.md", b"---\nnode_id: impossibledate\ntitle: t\nstatus: PLANNED\n"
                               b"created_at: 2026-13-01 10:00:00\nexecuted_at: null\n"
                               b"primary_parent_id: null\nparent_ids: []\nparameters: {}\n"
                               b"results: {}\nattachments: []\nabandon_reason: null\n---\n",
         "broken YAML"),
        ("nonutf8.md", b"\xff\xfe\x00\xff", "Cannot read"),
        ("noclose.md", b"---\nnode_id: noclose\ntitle: t\n", "no end of its frontmatter"),
        ("badstatus.md", serialize(md_data("badstatus", status="DONE")), "unknown status"),
        ("dupparam.md", b"---\nnode_id: dupparam\ntitle: t\nstatus: PLANNED\n"
                         b"created_at: '2026-01-01 10:00:00'\nexecuted_at: null\n"
                         b"primary_parent_id: null\nparent_ids: []\nparameters:\n  lr: 1\n  lr: 2\n"
                         b"results: {}\nattachments: []\nabandon_reason: null\n---\n",
         "Repeated key 'lr'"),
        ("dupresult.md", b"---\nnode_id: dupresult\ntitle: t\nstatus: IN_PROGRESS\n"
                         b"created_at: '2026-01-01 10:00:00'\nexecuted_at: null\n"
                         b"primary_parent_id: null\nparent_ids: []\nparameters: {}\n"
                         b"results:\n  acc: 1\n  acc: 2\nattachments: []\nabandon_reason: null\n---\n",
         "Repeated key 'acc'"),
        ("dupcase.md", b"---\nnode_id: dupcase\ntitle: t\nstatus: PLANNED\n"
                       b"created_at: '2026-01-01 10:00:00'\nexecuted_at: null\n"
                       b"primary_parent_id: null\nparent_ids: []\nparameters:\n  LR: 1\n  lr: 2\n"
                       b"results: {}\nattachments: []\nabandon_reason: null\n---\n",
         "Duplicate parameter name"),
        ("wrongname.md", serialize(md_data("right")), "named differently"),
    ])

    for name, content, message in cases:
        folder = tmp_path / name[: -len(".md")]
        folder.mkdir()
        path = folder / name
        path.write_bytes(content)
        before = path.read_bytes()
        with pytest.raises(StorageError) as exc:
            NodeStorageRepository(folder).load_all()
        assert exc.value.paths == [str(path)], name
        assert path.read_bytes() == before, name
        if message is not None:
            assert message in str(exc.value), name


def test_tc71_rule_breaking_files(tmp_path: Path) -> None:
    cases = [
        ("c1.md", md_data("c1", status="COMPLETED", executed_at="2026-01-01 11:00:00", results={}), "finish time and results"),
        ("c2.md", md_data("c2", status="COMPLETED", executed_at=None, results={"acc": 0.9}), "finish time and results"),
        ("c3.md", md_data("c3", status="PLANNED", executed_at="2026-01-01 11:00:00"), "Only completed experiments have a finish time"),
        ("c4.md", md_data("c4", status="ABANDONED", abandon_reason=None), "abandoned experiment needs a reason"),
        ("c5.md", md_data("c5", status="PLANNED", results={"acc": 0.9}), "planned experiment cannot have results"),
        ("c6.md", md_data("c6", status="IN_PROGRESS", parameters={"lr": None}), "started experiment cannot have empty parameters"),
        ("c7.md", md_data("c7", parameters={f"p{i}": i for i in range(21)}), "at most 20 parameters"),
        ("c8.md", md_data("c8", primary_parent_id="x", parent_ids=["y"]), "primary parent must be in the parent list"),
        ("c9.md", md_data("c9", primary_parent_id=None, parent_ids=["x"]), "baseline cannot have parents"),
        ("c10.md", md_data("c10", primary_parent_id="x", parent_ids=["x", "x"]), "Parent links must be distinct"),
        ("c11.md", md_data("c11", primary_parent_id="c11", parent_ids=["c11"]), "cannot link to self"),
        ("c12.md", md_data("c12", status="PLANNED", abandon_reason="reason"), "Only abandoned experiments have an abandon reason"),
        ("c13.md", md_data("c13", parameters={"d": date(2026, 1, 1)}), "Invalid parameter value"),
        ("c14.md", md_data("c14", parameters={"x": float("nan")}), "must be finite"),
        ("c15.md", md_data("c15", status="IN_PROGRESS", results={f"r{i}": i for i in range(21)}), "at most 20 results"),
    ]
    for name, data, message in cases:
        folder = tmp_path / name[: -len(".md")]
        folder.mkdir()
        path = folder / name
        path.write_bytes(serialize(data))
        before = path.read_bytes()
        with pytest.raises(StorageError) as exc:
            NodeStorageRepository(folder).load_all()
        assert exc.value.paths == [str(path)], name
        assert path.read_bytes() == before, name
        assert message in str(exc.value), name


def test_tc72_graph_level_files(tmp_path: Path) -> None:
    cases = [
        (
            "missing",
            [("base.md", md_data("base")), ("child.md", md_data("child", primary_parent_id="ghost", parent_ids=["ghost"]))],
            {"child.md"},
        ),
        (
            "loop",
            [
                ("base.md", md_data("base")),
                ("a.md", md_data("a", primary_parent_id="base", parent_ids=["base", "b"])),
                ("b.md", md_data("b", primary_parent_id="a", parent_ids=["a"])),
            ],
            {"a.md", "b.md"},
        ),
        (
            "twobase",
            [("b1.md", md_data("b1")), ("b2.md", md_data("b2"))],
            {"b1.md", "b2.md"},
        ),
        (
            "nobase",
            [("a.md", md_data("a", primary_parent_id="b", parent_ids=["b"])),
             ("b.md", md_data("b", primary_parent_id="a", parent_ids=["a"]))],
            {"a.md", "b.md"},
        ),
    ]
    for case_name, files, expected_names in cases:
        folder = tmp_path / case_name
        folder.mkdir()
        for name, data in files:
            write_md(folder, name, data)
        before = md_snapshot(folder)
        with pytest.raises(StorageError) as exc:
            NodeStorageRepository(folder).load_all()
        assert {Path(path).name for path in exc.value.paths} == expected_names, case_name
        assert md_snapshot(folder) == before, case_name


def test_tc73_save_failure_replace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    node = make_node("base", title="Original")
    repo.save_node(node)
    old = (tmp_path / "base.md").read_bytes()

    node.edit_details("Changed", "", [])

    def fail_replace(source: object, destination: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(StorageError) as exc:
        repo.save_node(node)

    assert exc.value.paths == [str(tmp_path / "base.md")]
    assert (tmp_path / "base.md").read_bytes() == old
    assert [entry.name for entry in tmp_path.glob("*.md")] == ["base.md"]
    assert [entry.name for entry in tmp_path.glob("*.tmp")] == []


def test_tc73_save_failure_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    node = make_node("base", title="Original")
    repo.save_node(node)
    old = (tmp_path / "base.md").read_bytes()

    node.edit_details("Changed", "", [])

    def fail_write_bytes(path: object, data: object) -> None:
        raise OSError("cannot write")

    monkeypatch.setattr(Path, "write_bytes", fail_write_bytes)
    with pytest.raises(StorageError) as exc:
        repo.save_node(node)

    assert exc.value.paths == [str(tmp_path / "base.md")]
    assert (tmp_path / "base.md").read_bytes() == old
    assert [entry.name for entry in tmp_path.glob("*.md")] == ["base.md"]
    assert [entry.name for entry in tmp_path.glob("*.tmp")] == []


def test_tc74_delete_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    repo.save_node(make_node("a"))
    repo.save_node(make_node("b"))
    repo.delete_node("a")
    assert not (tmp_path / "a.md").exists()
    assert (tmp_path / "b.md").exists()

    def fail_unlink(path: object) -> None:
        raise OSError("permission denied")

    monkeypatch.setattr(Path, "unlink", fail_unlink)
    with pytest.raises(StorageError) as exc:
        repo.delete_node("b")
    assert exc.value.paths == [str(tmp_path / "b.md")]
    assert (tmp_path / "b.md").exists()


def test_tc75_find_image_full_and_relative(tmp_path: Path) -> None:
    repo = NodeStorageRepository(tmp_path)
    (tmp_path / "images").mkdir()
    relative = tmp_path / "images" / "loss.png"
    relative.write_bytes(b"png")
    assert repo.find_image(Attachment("Loss", "images/loss.png")) == relative

    outside = tmp_path / "outside"
    outside.mkdir()
    absolute = outside / "a.png"
    absolute.write_bytes(b"png")
    assert repo.find_image(Attachment("A", str(absolute))) == absolute


def test_tc76_find_image_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = NodeStorageRepository(tmp_path)
    with pytest.raises(StorageError) as exc:
        repo.find_image(Attachment("Missing", "nope.png"))
    assert exc.value.paths == [str(tmp_path / "nope.png")]

    (tmp_path / "adir").mkdir()
    with pytest.raises(StorageError) as exc:
        repo.find_image(Attachment("Dir", "adir"))
    assert exc.value.paths == [str(tmp_path / "adir")]

    unreadable = tmp_path / "unreadable.png"
    unreadable.write_bytes(b"png")

    def fail_open(*args: object, **kwargs: object) -> object:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "open", fail_open)
    with pytest.raises(StorageError) as exc:
        repo.find_image(Attachment("Unreadable", "unreadable.png"))
    assert exc.value.paths == [str(unreadable)]
