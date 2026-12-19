# AGENTS.md - Experimenters' Notebook

Rules for any AI agent working in this project. The design came first, and the code must follow it.

## 1. Source of truth

Read these before writing anything:

- `design/phase_1/01_problem_brief.md` (rules, persistence, decisions)
- `design/phase_1/02_use_cases.md` (UC-01 to UC-06)
- `design/phase_1/03_crc_cards.md`
- `design/phase_2/04_class_diagram.puml`
- `design/phase_2/05_state_diagram.puml`
- `design/phase_2/06_sequence_diagrams.puml`
- `design/phase_2/07_test_plan.md`

Never edit files in `design/`. If the design is wrong, unclear, or two files disagree, stop and report it. Don't guess and don't work around it.

## 2. Stack

- Python 3.11 or newer, with type hints on every method
- `PyYAML` (6.x) for files, `pytest` (9.x) for tests, `nicegui` (4.x) for the UI
- No other libraries, no database. The app makes no network requests itself. Images from a web link are loaded by the browser

## 3. Project layout

| File | Contains |
|---|---|
| `src/domain/errors.py` | `ValidationError`, `InvalidStateError`, `CycleDetectedError`, `StorageError` |
| `src/domain/models.py` | `Value`, `NodeStatus`, `Attachment`, `SearchCondition`, `SearchFilter`, `DeletePreview` |
| `src/domain/node.py` | `ExperimentNode` |
| `src/domain/graph.py` | `ExperimentGraph` |
| `src/domain/search.py` | `GraphSearchEngine` |
| `src/domain/repository.py` | `NodeStorageRepository` |
| `src/domain/service.py` | `NotebookService` |
| `src/ui/app.py` | NiceGUI interface (Phase 4 only) |
| `tests/` | `test_node.py`, `test_graph.py`, `test_search.py`, `test_repository.py`, `test_service.py` |

## 4. Follow the UML exactly

- Use the same class names, method names, parameters and return types as `04_class_diagram.puml`.
- Don't add classes, public methods or helper methods that are not in the diagram. If one is really needed, stop and ask first.
- `{readOnly}` fields are Python properties without a setter. Lists and dicts are returned as copies.
- The `<<value>>` types are frozen dataclasses.
- Every public method of `NotebookService` has a docstring that starts with its use case, like `"""UC-02: ..."""`. Other public methods name the use cases they support.

## 5. Domain rules that are easy to get wrong

- Check the status first (`InvalidStateError`), then the input (`ValidationError`).
- When something fails, nothing changes: not the node, not the graph, not the data in the files. If a delete fails halfway, the old children are saved back. Only if that fails too, `_commit()` sets `_graph` to `None`, so every later action raises `InvalidStateError` until `open_notebook()` is called again.
- `start()` is allowed with 0 parameters. Only a listed parameter without a value (`None`) blocks it. `0` and `false` are real values.
- `bool` is a kind of `int` in Python. `true` must not match the number `1`, and `<`, `<=`, `>`, `>=` must skip true/false.
- Names are compared without upper/lower case, but saved with the upper/lower case the user typed.
- Deleting a node never deletes its children. Children that have it as primary parent move to its primary parent. Children that only have it as extra parent lose that link and keep their own primary parent.
- `_check_graph()` checks in this order: missing parent, exactly 1 baseline (if the graph is not empty), loop. With no baseline, `node_ids` holds all ids.
- Conditions with the same name must match the same value. A parameter `lr` and a result `lr` are two different values.
- Trim titles, names, values and reasons before checking them.
- Every change goes through `NotebookService._commit()`: copy the graph, change the copy, save, then keep it.
- `src/domain/` never imports `nicegui` or anything from `src/ui/`.

## 6. File format

One file per experiment, named `<node_id>.md`, in UTF-8. `node_id` is `uuid.uuid4().hex`.

```markdown
---
node_id: 3f2b8c1e9a7d4f60b5c2d1e0f9a8b7c6
title: Lower learning rate
status: COMPLETED
created_at: 2026-12-19 10:15:00
executed_at: 2026-12-19 11:40:00
primary_parent_id: a1b2c3d4e5f60718293a4b5c6d7e8f90
parent_ids:
- a1b2c3d4e5f60718293a4b5c6d7e8f90
parameters:
  learning_rate: 0.001
  optimizer: adam
  augment: true
results:
  accuracy: 0.95
attachments:
- label: Loss curve
  target: images/loss.png
abandon_reason: null
---
Converged faster than the baseline.
```

- Write with `yaml.safe_dump(..., sort_keys=False, allow_unicode=True)` and read with `yaml.safe_load`. No regex parsing of YAML.
- `safe_load` silently keeps only the last of two identical keys. Check the mapping nodes from `yaml.compose(text, Loader=yaml.SafeLoader)` for repeated keys first, and raise `StorageError`. Only a key repeated in the same mapping is wrong. The same name once in `parameters` and once in `results` is valid.
- The frontmatter ends at the first line that is exactly `---` after the opening one. Everything below it is the notes, unchanged, even if the notes also contain `---`.
- `child_ids` is never saved.
- Save by writing a temporary file in the same folder, then `os.replace()`. Only `.md` files are loaded.
- Only `NodeStorageRepository` reads or writes experiment files and looks for image files.

## 7. Tests

- Every `TC-xx` in `07_test_plan.md` has a test with the number in its name, like `test_tc14_start_with_empty_value`.
- Tests run offline, use `tmp_path`, and never touch the real notebook folder.
- Never weaken, skip or delete a test to make it pass. Fix the code, or report that the design and the test disagree.

## 8. UI rules (Phase 4)

- `src/ui/app.py` has no business logic. It calls `NotebookService` and shows the result.
- It never changes a node directly, and never reads or writes `.md` files.
- To show an image, it gives the path or link from `NotebookService.get_image()` to `ui.image`.
- It catches the 4 domain errors and shows a clear message. The app must not crash.
- The graph is drawn with `ui.mermaid`, coloured by status, with solid arrows for primary parents and dashed arrows for extra parents. Titles must be escaped so they can't break the diagram.
- Clicking a node opens its detail. A dropdown does the same.

## 9. Phases

| Phase | Allowed to create or change |
|---|---|
| 2 (PLAN mode) | Nothing. Read only |
| 3 (BUILD, stage 1) | `src/domain/`, `tests/`, and project setup files |
| 4 (BUILD, stage 2) | `src/ui/` |

Never run `git commit`, `git tag` or `git push`. The student does that by hand.
