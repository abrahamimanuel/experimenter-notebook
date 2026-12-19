# CRC Cards

| Class | Information holder / Service / Controller | Why |
|---|---|---|
| ExperimentNode | Information holder | holds the data of 1 experiment and the status rules |
| ExperimentGraph | Information holder (structurer) | holds all the nodes and the links between them |
| GraphSearchEngine | Service | has no data, it just filters the nodes |
| NodeStorageRepository | Service (interfacer to files) | only saves and loads files |
| NotebookService | Controller | runs the use cases by calling the other classes |

Supporting types (no card, because they only hold values or have no responsibility of their own):

| Type | What it is |
|---|---|
| NodeStatus | enum: PLANNED, IN_PROGRESS, COMPLETED, ABANDONED |
| Attachment | label + file path or link |
| SearchCondition | name + operator (`=`, `<`, `<=`, `>`, `>=`) + value |
| SearchFilter | keyword + statuses + list of SearchCondition |
| DeletePreview | the node to delete + the new parent + the children that move + the children that lose their dashed link to the deleted node + the moved children whose dashed link to the new parent becomes the primary one |
| Errors | ValidationError, InvalidStateError, CycleDetectedError, StorageError |

---

## ExperimentNode

Type: Information holder

Data: node_id, title, created_at, executed_at, status (NodeStatus), parameters, results, notes, attachments (list of Attachment), abandon_reason, primary_parent_id (empty only for the baseline), parent_ids (all parents, primary included), child_ids

| Responsibilities | Collaborators |
|---|---|
| Know its own data. node_id is unique and never changes | NodeStatus, Attachment |
| Check that the title is not empty | |
| Check names: any text, not empty, no `=`, no same name twice (ignoring upper/lower case). A repeated name is rejected, not overwritten | |
| Check the limits: max 20 parameters and 20 results. A result value can't be empty | |
| Start / complete / abandon following the status rules. Start is okay with 0 parameters, but a listed parameter can't be empty. Complete needs at least 1 result | NodeStatus |
| Only allow parameters to be changed, added or deleted when PLANNED, and results to be added, corrected or removed when IN_PROGRESS | |
| Set created_at when created and executed_at when completed. They can't change after that | |
| Require a reason to abandon | |
| Allow title, notes and attachments to be edited anytime | |
| branch_child: make a new PLANNED child with a copy of the parameters as defaults (nothing else is copied) and itself as primary parent | |

## ExperimentGraph

Type: Information holder (structurer)

Data: nodes (all experiments by node_id)

| Responsibilities | Collaborators |
|---|---|
| Keep all nodes, get a node by id | ExperimentNode |
| Add a node and link it to its parent (child_ids must match parent_ids) | ExperimentNode |
| Know the baseline and allow only one. Reject a second baseline (ValidationError) | ExperimentNode |
| Link / unlink an extra parent. Reject loops (CycleDetectedError). The primary parent can't be unlinked | ExperimentNode |
| Delete 1 node only. Reject the baseline (ValidationError). Move its children to its primary parent (no double link), and remove it from nodes that have it as an extra parent | ExperimentNode |
| Tell which children will move, to which parent, and which dashed links will be removed, for the confirm message | ExperimentNode, DeletePreview |
| Search the nodes | GraphSearchEngine, SearchFilter |

## GraphSearchEngine

Type: Service

Data: none (it just uses the nodes and SearchFilter it is given)

| Responsibilities | Collaborators |
|---|---|
| Filter by status (matching one of the chosen statuses is enough) | NodeStatus |
| Filter by keyword in title, notes, names and values (ignoring upper/lower case) | ExperimentNode |
| Filter by condition, e.g. `lr <= 0.01` or `accuracy >= 0.9`. Look in both parameters and results, one match is enough. A range is 2 conditions. Conditions with the same name must match the same value | ExperimentNode, SearchCondition |
| Make sure all filled filters match. `<`, `<=`, `>`, `>=` only compare numbers, so a node with a text value or without that name is skipped | ExperimentNode, SearchFilter |
| Condition with no name, no value or an unknown operator, or `<`, `<=`, `>`, `>=` with a value that is not a number -> ValidationError | SearchCondition |

## NodeStorageRepository

Type: Service (interfacer to files)

Data: folder path of the notebook

| Responsibilities | Collaborators |
|---|---|
| Save a node to a .md file, with YAML frontmatter on top and notes below (PyYAML). The file name is node_id, and the order of parameters and results is kept | ExperimentNode |
| Write to a temporary file first, then replace the old one | |
| Save primary_parent_id and parent_ids only. child_ids are not saved | |
| Delete a node file | |
| Find the image file of an attachment. Not found or can't be read -> StorageError with the path | Attachment |
| Load all files, rebuild child_ids, return the graph | ExperimentGraph, ExperimentNode |
| Broken file / same name twice in the parameters or twice in the results / missing parent / loop / not exactly 1 baseline (an empty folder is okay) -> StorageError with the file name. Don't overwrite the file | |

## NotebookService

Type: Controller

Data: graph (current ExperimentGraph), repository

| Responsibilities | Collaborators |
|---|---|
| Open the notebook when the app starts | NodeStorageRepository |
| Have 1 method per user action: create, branch, start, add / correct / remove result, complete, abandon, edit, link, unlink, delete, search | ExperimentGraph, ExperimentNode |
| Convert typed text to number / true-false / text (`nan` and `inf` are text) | |
| Change a copy of the graph, save it, then keep it. If saving fails, nothing changes | ExperimentGraph, NodeStorageRepository |
| Delete: save all changed children first (moved or lost a dashed link), delete the file last. If one step fails, stop and save the old children back. If that fails too, close the notebook | ExperimentGraph, NodeStorageRepository |
| Return copies of nodes to the UI so the UI can't change the real data | |
| Tell the UI if an attachment can be previewed (image type) or is a web link, and give it the image file or web link to show | Attachment, NodeStorageRepository |
