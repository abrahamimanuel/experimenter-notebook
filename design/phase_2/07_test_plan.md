# Test Plan

The tests check the domain layer (`src/domain/`) with `pytest`. There are 95 test cases, from TC-01 to TC-95. Some have several inputs and are written as one parametrized test.

## How we test

- Every test function has its TC number in the name, like `test_tc01_create_baseline`.
- Tests run offline and without the UI. Files are only written in pytest's `tmp_path`, never in the real notebook folder.
- For "saving fails", `monkeypatch` makes the repository or the file write raise an error. No extra class is needed in `src/domain/`.
- A test for an error also checks that nothing changed.
- Tests use the public methods. Private helpers like `_parse_value()` are tested through them.
- Phase 3 is done when every TC has a test and `pytest` passes 100%.

---

## A. ExperimentNode (`tests/test_node.py`)

| ID | Use case | What is tested | Expected |
|---|---|---|---|
| TC-01 | UC-01 | `create_baseline()` with title, parameters and notes | PLANNED, `created_at` set, `executed_at` empty, no parents, parameter order kept |
| TC-02 | UC-01 | `create_baseline()` without parameters | Works, `parameters` is empty |
| TC-03 | UC-01, UC-02 | Create or branch with title `""` or only spaces | `ValidationError` |
| TC-04 | UC-01, UC-02, UC-03 | Parameter name is empty, only spaces, or contains `=` (create, branch, `set_parameters()`) | `ValidationError` |
| TC-05 | UC-01, UC-02, UC-03 | Same parameter name twice, also `LR` and `lr` | `ValidationError`, no value is overwritten |
| TC-06 | UC-01, UC-02, UC-03 | 20 parameters, then 21 | 20 works, 21 gives `ValidationError` |
| TC-07 | UC-02 | `branch_child()` without a parameter list, on a parent that has results, notes, attachments and an extra parent. Again on a parent with no parameters | PLANNED child with the same parameters. The parent is its only parent and its primary parent. Nothing else is copied |
| TC-08 | UC-02 | `branch_child()` with changed, added and deleted parameters, and with an empty list | Child has exactly the given list, parent is unchanged |
| TC-09 | UC-02 | Change the parent after branching, then change the child | The other one doesn't change |
| TC-10 | UC-02 | `branch_child()` on a parent in each of the 4 statuses | Works in every status |
| TC-11 | UC-03 | `set_parameters()` while PLANNED: change, add, delete | New list replaces the old one |
| TC-12 | UC-03 | `start()` when every parameter has a value | IN_PROGRESS |
| TC-13 | UC-03 | `start()` without any parameters | IN_PROGRESS |
| TC-14 | UC-03 | `start()` when one parameter has no value | `InvalidStateError`, still PLANNED |
| TC-15 | UC-03 | `start()` with the values `0` and `false` | IN_PROGRESS, because these are real values |
| TC-16 | UC-03 | `add_result()` with a number, text and true/false | All saved, order kept |
| TC-17 | UC-03 | `correct_result()` and `remove_result()` | Value is changed / result is gone |
| TC-18 | UC-03 | `add_result()` with an empty name, empty value, name with `=`, same name twice (`Acc`, `acc`), and a 21st result. `correct_result()` with an empty value | `ValidationError`, results unchanged |
| TC-19 | UC-03 | Correct or remove a result name that doesn't exist | `ValidationError` |
| TC-20 | UC-03 | `complete()` with 1 result | COMPLETED, `executed_at` set |
| TC-21 | UC-03 | `complete()` with no result, also after the only result was removed | `InvalidStateError`, still IN_PROGRESS, `executed_at` empty |
| TC-22 | UC-03 | `abandon("too slow")` from PLANNED and from IN_PROGRESS | ABANDONED, reason saved, results kept, `executed_at` empty |
| TC-23 | UC-03 | `abandon()` with an empty reason or only spaces | `ValidationError`, status unchanged |
| TC-24 | UC-03 | `set_parameters()` in IN_PROGRESS, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, nothing changed |
| TC-25 | UC-03 | `start()` in IN_PROGRESS, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, nothing changed |
| TC-26 | UC-03 | `add_result()` in PLANNED, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, nothing changed |
| TC-27 | UC-03 | `correct_result()` in PLANNED, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, nothing changed |
| TC-28 | UC-03 | `remove_result()` in PLANNED, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, nothing changed |
| TC-29 | UC-03 | `complete()` in PLANNED, COMPLETED, ABANDONED (3 cases) | `InvalidStateError`, `executed_at` unchanged |
| TC-30 | UC-03 | `abandon()` in COMPLETED, ABANDONED (2 cases) | `InvalidStateError`, nothing changed |
| TC-31 | UC-03 | `abandon("")` on a COMPLETED experiment | `InvalidStateError`, because the status is checked first |
| TC-32 | UC-03 | `edit_details()` in each of the 4 statuses | Title, notes and attachments change. Status and times don't |
| TC-33 | UC-03 | `edit_details()` with an empty title, or an attachment without a label or path | `ValidationError`, nothing changed |
| TC-34 | all | Assign to `node.status`, or change the dict from `node.parameters` | Assigning fails with `AttributeError`, changing the dict has no effect on the node |

---

## B. ExperimentGraph (`tests/test_graph.py`)

| ID | Use case | What is tested | Expected |
|---|---|---|---|
| TC-35 | UC-04 | Graph without nodes | Works, `get_baseline()` returns `None` |
| TC-36 | UC-01 | `add_node()` with a second baseline | `ValidationError` |
| TC-37 | UC-02 | `add_node()` with two children that have the same title | Both work, have different ids, and are in the `child_ids` of the parent |
| TC-38 | UC-02, UC-06 | `get_node()` with an unknown id, and `add_node()` with a parent that doesn't exist | `ValidationError` |
| TC-39 | UC-06 | `link_parent()` between two branches | Extra parent is in `parent_ids`, primary parent is unchanged, `child_ids` updated |
| TC-40 | UC-06 | baseline -> A -> B -> C: choose B, then C, as the extra parent of A | `CycleDetectedError`, no link added |
| TC-41 | UC-06 | Make a loop that goes through an extra parent link | `CycleDetectedError`, no link added |
| TC-42 | UC-06 | Link an experiment to itself | `CycleDetectedError` |
| TC-43 | UC-06 | Give the baseline an extra parent | `CycleDetectedError` |
| TC-44 | UC-06 | Link a parent that is already the primary or an extra parent | `ValidationError` |
| TC-45 | UC-06 | `unlink_parent()` on an extra parent | Link is gone on both sides |
| TC-46 | UC-06 | Unlink the primary parent, or an experiment that is not a parent | `ValidationError`, link stays |
| TC-47 | UC-06 | `preview_delete()` on a node with a moved, an unlinked and a promoted child | Right new parent. Promoted child is in both `moved_child_ids` and `promoted_child_ids`. Graph unchanged |
| TC-48 | UC-06 | Delete the middle one of baseline -> A -> B | B moves to the baseline. Its parameters, results and status are unchanged |
| TC-49 | UC-06 | Delete a node that is only an extra parent of a child | Dashed link is gone, primary parent stays |
| TC-50 | UC-06 | Delete a node whose primary parent is already an extra parent of the child | It becomes the primary parent and is in `parent_ids` only once |
| TC-51 | UC-06 | Delete a node without children, in each of the 4 statuses | Only this node is gone |
| TC-52 | UC-06 | `preview_delete()` and `delete_node()` on the baseline, with and without children | `ValidationError`, graph unchanged |
| TC-53 | UC-04 | Build a graph with a missing parent, with 2 baselines, and with no baseline (two nodes that are each other's primary parent) | `ValidationError` with the ids of the node with the missing parent, of both baselines, and of all nodes |
| TC-54 | UC-04 | Build a graph that has a baseline and a loop | `CycleDetectedError` with the right `node_ids` |

---

## C. GraphSearchEngine (`tests/test_search.py`)

| ID | Use case | What is tested | Expected |
|---|---|---|---|
| TC-55 | UC-05 | Keyword in the title, notes, a name and a value, with different upper/lower case | Found in all of them |
| TC-56 | UC-05 | Choose 1 status, then 2 statuses | With 2, matching one of them is enough |
| TC-57 | UC-05 | `=`, `<`, `<=`, `>`, `>=` on numbers, also exactly on the limit | Right matches for each operator |
| TC-58 | UC-05 | Condition on a name that is a parameter in one node and a result in another, typed in different case | Both are found |
| TC-59 | UC-05 | Two conditions: `lr >= 0.001` and `lr <= 0.01`. One node has the parameter `lr = 0.0001` and the result `lr = 0.1` | Only values inside the range. That node doesn't match, because no single value fits both |
| TC-60 | UC-05 | `=` on text and on true/false | Text ignores upper/lower case. The number `1` doesn't match `true` |
| TC-61 | UC-05 | `lr <= 0.01` where `lr` is text, true/false, empty or missing | Node is skipped, no error |
| TC-62 | UC-05 | Keyword, status and condition together | Only nodes that match all of them |
| TC-63 | UC-05 | Empty filter, then a filter that matches nothing | All nodes, then an empty list |
| TC-64 | UC-05 | Condition without a name, without a value, with an unknown operator, or `<`, `<=`, `>`, `>=` with text or true/false | `ValidationError`, also when the notebook is empty |

---

## D. NodeStorageRepository (`tests/test_repository.py`, uses `tmp_path`)

| ID | Use case | What is tested | Expected |
|---|---|---|---|
| TC-65 | UC-04 | Save and load one valid node in each of the 4 statuses. Together they cover every field: number, text, true/false and empty values, results, both times, reason, attachments, extra parents, and notes with several lines, a `---` line and non-English letters. One node has the same name in its parameters and its results | Every field is the same, order kept |
| TC-66 | UC-04 | Save and load the text values `nan`, `yes`, `2026-01-01` | Still text |
| TC-67 | UC-04 | Read the saved file as plain text. Then change the title and save again | Still one file, named `<node_id>.md`, YAML on top, notes below, has `primary_parent_id` and `parent_ids`, no `child_ids` |
| TC-68 | UC-04 | Load a graph with branches and extra parents | Same links, `child_ids` rebuilt |
| TC-69 | UC-04 | Folder doesn't exist, folder is empty, folder also has a `.txt` file | Folder is created, graph is empty, `.txt` is ignored |
| TC-70 | UC-04 | File without frontmatter, with wrong YAML, with a missing field, with an unknown status, with the same name twice in `parameters` or twice in `results`, or named differently than its `node_id` | `StorageError` with the path, file unchanged |
| TC-71 | UC-04 | File that breaks a rule: COMPLETED without result, COMPLETED without finish time, PLANNED with a finish time, ABANDONED without reason, PLANNED with results, IN_PROGRESS with an empty parameter, 21 parameters, primary parent not in `parent_ids` | `StorageError` with the path, file unchanged |
| TC-72 | UC-04 | Files with a missing parent, a loop, 2 baselines, or no baseline | `StorageError` with the paths, files unchanged |
| TC-73 | UC-01, UC-02, UC-03, UC-06 | Writing the file fails | `StorageError`, the old file is still complete |
| TC-74 | UC-06 | `delete_node()` on one file, then make deleting fail | Only that file is gone. The failure gives `StorageError` |
| TC-75 | UC-04 | `find_image()` with a full path and with a path inside the notebook folder | Right path |
| TC-76 | UC-04 | `find_image()` with a missing file, a path that is a folder, and a file that can't be opened | `StorageError` with the path |

---

## E. NotebookService (`tests/test_service.py`, uses `tmp_path`)

| ID | Use case | What is tested | Expected |
|---|---|---|---|
| TC-77 | UC-01, UC-03 | Type `10`, `-2.5`, `1e-3`, `true`, `True`, `adam`, `nan`, `inf`, `1e999`, ` 5 `, only spaces and nothing as values | Number, number, number, true, true, text, text, text, text, the number 5, empty, empty |
| TC-78 | UC-01 | `create_baseline()`, then open the notebook again with a new service | Baseline is there with the same data |
| TC-79 | UC-01 | `create_baseline()` twice | `ValidationError`, no new file |
| TC-80 | UC-02 | `branch()`, then branch from an id that doesn't exist | Child file is saved and the parent file is unchanged. Then `ValidationError` |
| TC-81 | UC-03 | `update_parameters()`, `start()`, `add_result()` twice, `correct_result()` on the 1st, `remove_result()` on the 2nd, `edit_details()`, `complete()`, then open again | COMPLETED with the new parameters, the corrected 1st result only, the new details and both times |
| TC-82 | UC-03 | `abandon()`, then open again | ABANDONED with the reason |
| TC-83 | UC-06 | `link_parent()`, open again, `unlink_parent()`, open again | Link is there, then it is gone |
| TC-84 | UC-06 | `link_parent()` that makes a loop | `CycleDetectedError`, no file changed |
| TC-85 | UC-06 | `delete()` on a node with a moved child and an unlinked child, then open again | Both children are updated, only the deleted file is gone, other files unchanged |
| TC-86 | UC-06 | Watch the order of the repository calls during `delete()` | All children are saved before the file is deleted |
| TC-87 | UC-06 | `delete()` where saving the 2nd child fails, where deleting the file fails, and where putting a child back fails too | `StorageError`. First two: deleting is not tried after a failed save, and all files have the same data as before. The graph in the app is unchanged. Last one: the error names the file, and the next action gives `InvalidStateError` because the notebook is closed. Opening it again works in all three |
| TC-88 | UC-01, UC-02, UC-03, UC-06 | Saving fails during each action: create, branch, update parameters, start, add / correct / remove result, complete, abandon, edit, link and unlink | `StorageError`, graph in the app is unchanged |
| TC-89 | all | Call `start()` directly on a node returned by the service | The notebook is unchanged |
| TC-90 | UC-04 | `open_notebook()` with a broken file, then try `create_baseline()` | `StorageError`, then `InvalidStateError`. No file changed |
| TC-91 | UC-05 | `add_condition()` with a right and a wrong condition | New filter with the value as a number. Then `ValidationError`, and the old filter is unchanged |
| TC-92 | UC-05 | `search()` with only the status PLANNED (the **To do** button) | All planned experiments |
| TC-93 | UC-04 | `is_image()` and `is_web_link()` with `a.png`, `A.JPG`, `https://x.org/a.webp`, `https://x.org/page`, `log.txt` | Right answer for each |
| TC-94 | UC-04 | `get_image()` with a web link, a file, and a missing file. Open the notebook again with the missing file | The link, the path, then `StorageError`. The notebook stays open, and opening it again works |
| TC-95 | all | Look at the imports in `src/domain/` | Nothing imports `nicegui` or `src/ui` |

---
## Use case errors and their tests

| Use case | Error | Tests |
|---|---|---|
| UC-01 | `ValidationError`: title, names, more than 20 | TC-03, TC-04, TC-05, TC-06 |
| UC-01 | `ValidationError`: second baseline | TC-36, TC-79 |
| UC-02 | `ValidationError`: title, names, more than 20 | TC-03, TC-04, TC-05, TC-06 |
| UC-02 | `ValidationError`: parent already deleted | TC-38, TC-80 |
| UC-03 | `InvalidStateError`: start with an empty value | TC-14 |
| UC-03 | `InvalidStateError`: complete without a result | TC-21 |
| UC-03 | `InvalidStateError`: parameters after start | TC-24 |
| UC-03 | `InvalidStateError`: results when not IN_PROGRESS | TC-26, TC-27, TC-28 |
| UC-03 | `InvalidStateError`: other wrong moves | TC-25, TC-29, TC-30, TC-31 |
| UC-03 | `ValidationError`: parameter or result input | TC-04, TC-05, TC-06, TC-18, TC-19 |
| UC-03 | `ValidationError`: no reason, empty title, bad attachment | TC-23, TC-33 |
| UC-04 | `StorageError`: broken file, missing parent, loop | TC-70, TC-71, TC-72, TC-90 |
| UC-04 | `StorageError`: no baseline or more than one | TC-72 (the check in the graph itself is TC-53) |
| UC-04 | `StorageError`: image not found | TC-76, TC-94 |
| UC-05 | `ValidationError`: wrong condition | TC-64, TC-91 |
| UC-06 | `CycleDetectedError`: loop, itself, baseline | TC-40, TC-41, TC-42, TC-43, TC-84 |
| UC-06 | `ValidationError`: link exists, unlink the primary parent or a non-parent | TC-44, TC-46 |
| UC-06 | `ValidationError`: delete the baseline | TC-52 |
| UC-06 | `StorageError`: delete fails | TC-74, TC-87 |
| UC-01, UC-02, UC-03, UC-06 | `StorageError`: saving fails | TC-73, TC-88 |

---

## Guard check

If one of these guards is commented out in `src/domain/`, at least one of its tests must fail.

| Guard | Where | Tests that must fail |
|---|---|---|
| Start needs a value for every listed parameter | `ExperimentNode.start()` | TC-14 |
| Complete needs at least 1 result | `ExperimentNode.complete()` | TC-21 |
| Abandon needs a reason | `ExperimentNode.abandon()` | TC-23 |
| Parameters are locked after start | `ExperimentNode.set_parameters()` | TC-24 |
| Results only change while IN_PROGRESS | `add_result()`, `correct_result()`, `remove_result()` | TC-26, TC-27, TC-28 |
| Only the allowed status moves | `start()`, `complete()`, `abandon()` | TC-25, TC-29, TC-30 |
| No loops | `ExperimentGraph.link_parent()` | TC-40, TC-41, TC-42, TC-43 |
| No loops when loading | `ExperimentGraph._check_graph()` | TC-54, TC-72 |
| Only one baseline | `ExperimentGraph.add_node()` | TC-36, TC-79 |
| The baseline can't be deleted | `ExperimentGraph.delete_node()` | TC-52 |
| The primary parent can't be unlinked | `ExperimentNode.remove_extra_parent()` | TC-46 |
| A failed delete puts the old files back | `NotebookService._commit()` | TC-87 |

---

## Manual checks for the UI (Phase 4)

These are done by hand in the browser, before the demo.

| ID | Use case | Check |
|---|---|---|
| M-01 | UC-01, UC-04 | Start with an empty folder: "No experiments yet" shows. Click New baseline and cancel: nothing is created. Create the baseline and it appears on the graph |
| M-02 | UC-02 | Branch: the form is filled with the parent's parameters, and a new arrow shows after Create. Cancel: nothing is created |
| M-03 | UC-03 | Start and complete: the node colour changes. Add a result: the text on the node changes, the colour stays |
| M-04 | UC-04 | A node shows its title and first result, or only the title without results. Click a node and use the dropdown: both show title, status, parameters, results, attachments, notes, parents, created time, finish time, and the reason for an abandoned experiment |
| M-05 | UC-04 | Click an image attachment: a popup shows the image and can be closed. With a missing file an error shows and the app keeps working. Another web link opens in a new tab, another file path is only text |
| M-06 | UC-05 | Type in the search bar: the list and highlights update right away. With several filters on, remove one condition, then click **To do** (only PLANNED is left), then **Clear** (all experiments, no highlight). Search for something that doesn't exist: "0 matches" |
| M-07 | UC-06 | Link, unlink and delete: the dashed arrows are right, and the delete message lists the children. Cancel an unlink and a delete: nothing changes |
| M-08 | all | Cause each of the 4 errors: a clear message shows and the app doesn't crash |
| M-09 | all | Close and start the app again: everything is still there |
