# Use Cases

The actor is the researcher, who uses the app alone on their laptop. All experiment files are saved in the notebook folder. Every change is saved right away. If something fails, the app shows an error and nothing changes.

## Diagram

```
              +------------- Experimenters' Notebook -------------+
              |                                                   |
              |  (UC-01 Create baseline)                          |
              |  (UC-02 Branch experiment)                        |
 Researcher --+  (UC-03 Run & record)                             +-- Notebook folder
              |  (UC-04 View graph) ..include..> (Load files)     |
              |  (UC-05 Search) ..extend..> (UC-04)               |
              |  (UC-06 Link, unlink, delete)                     |
              +---------------------------------------------------+
```

---

## UC-01: Create baseline

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher makes the first experiment, the root of all other experiments, with their own parameters. |
| Precondition | The notebook is open and has no baseline yet. |
| Postcondition | The baseline is saved as PLANNED and shown on the graph. |
| Main flow | 1. Researcher clicks **New baseline**.<br>2. Types a title, parameters (`name = value`) and notes. A value can be empty for now.<br>3. Clicks **Create**.<br>4. App saves it and shows it on the graph. |
| Alternative flow | Researcher adds no parameters: the baseline is created without parameters.<br>Researcher cancels: nothing is created. |
| Exception | Empty title, empty name or name with `=`, same name twice or more than 20 parameters: `ValidationError`.<br>Notebook already has a baseline: `ValidationError`.<br>Saving fails: `StorageError`. |

---

## UC-02: Branch experiment

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher makes a variation of an experiment. The parent's parameters become the child's default parameters, and the researcher can change, delete or add some. |
| Precondition | The parent experiment exists (any status). |
| Postcondition | A new PLANNED child is linked to the parent. The parent's own data and file are not changed. |
| Main flow | 1. Researcher opens an experiment and clicks **Branch**.<br>2. The form shows the parent's parameters as defaults.<br>3. Researcher types a title, then changes, deletes or adds parameters.<br>4. Clicks **Create**.<br>5. App saves the child and shows a new arrow on the graph. |
| Alternative flow | Researcher changes nothing: the child has the same parameters as the parent (for a re-run).<br>Parent has no parameters, or researcher deletes all of them: the child is created without parameters.<br>Researcher cancels: nothing is created. |
| Exception | Empty title, empty name or name with `=`, same name twice or more than 20 parameters after adding: `ValidationError`.<br>Parent already deleted: `ValidationError`.<br>Saving fails: `StorageError`. |

---

## UC-03: Run & record experiment

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher starts the experiment, runs it outside the app, then records the results and completes it. |
| Precondition | The experiment exists. For the main flow it is PLANNED. |
| Postcondition | The experiment is COMPLETED with results, or ABANDONED with a reason. |
| Main flow | 1. Researcher fills in the empty parameters, and changes, adds or deletes parameters if needed.<br>2. Clicks **Start**. The experiment becomes IN_PROGRESS.<br>3. Runs the experiment outside the app.<br>4. Adds results (e.g. `accuracy = 0.95`), attachments and notes.<br>5. Clicks **Complete**. The experiment becomes COMPLETED. |
| Alternative flow | Experiment has no parameters: it can still start.<br>Researcher clicks **Abandon** while PLANNED or IN_PROGRESS and writes a reason: it becomes ABANDONED.<br>Researcher typed a wrong result: they correct or remove it before clicking **Complete**.<br>Title, notes and attachments can be edited in any status. |
| Exception | Start while a listed parameter has no value: `InvalidStateError`.<br>Complete without a result: `InvalidStateError`.<br>Change, add or delete a parameter after start: `InvalidStateError`.<br>Empty parameter name, name with `=`, same name twice or more than 20 parameters: `ValidationError`.<br>Add, correct or remove a result when not IN_PROGRESS: `InvalidStateError`.<br>Empty result name or value, name with `=`, same name twice or more than 20 results: `ValidationError`.<br>Correct or remove a result that doesn't exist: `ValidationError`.<br>Abandon without a reason: `ValidationError`.<br>Change the title to empty, or add an attachment without a label or path: `ValidationError`.<br>Any other wrong move (like starting a completed one): `InvalidStateError`.<br>Saving fails: `StorageError`. |

---

## UC-04: View graph / see detail

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher sees all experiments on the graph and opens one to see its detail. |
| Precondition | The app is started with a notebook folder. |
| Postcondition | The graph shows all experiments with their status colour. Nothing is changed. |
| Main flow | 1. App loads all files when it starts.<br>2. The graph shows each experiment's title and first result (only the title if there is no result yet).<br>3. Researcher clicks a node (or picks one from the dropdown).<br>4. App shows the detail: title, status, parameters, results, attachments, notes, parents, created time, finish time and the abandon reason if there is one. |
| Alternative flow | Folder is empty: the graph shows "No experiments yet".<br>Researcher clicks an image attachment: app shows the image in a popup, then the researcher closes it.<br>Attachment is not an image: a web link opens in a new tab, a file path is only shown as text. |
| Exception | A file is broken, has a missing parent or makes a loop: `StorageError` with the file name.<br>There are files but no baseline, or more than one baseline: `StorageError` with the file names.<br>With any of these loading errors the notebook is not opened and no file is changed.<br>The clicked image file is not found or can't be read: `StorageError` with the path, and the notebook stays open. |

---

## UC-05: Search

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher finds experiments by keyword, status or value, using a normal form. |
| Precondition | The notebook is open. |
| Postcondition | Matching experiments are listed and highlighted on the graph. |
| Main flow | 1. Researcher types a keyword and/or chooses one or more statuses.<br>2. To search by value, fills in a condition (e.g. `accuracy >= 0.9`) and clicks **Add condition**.<br>3. After every change, app updates the list of matches right away and highlights them on the graph. |
| Alternative flow | **To do** removes the other filters and shows all PLANNED experiments.<br>**Clear** removes all filters.<br>Researcher removes one condition: the matches are updated.<br>No filter is filled: all experiments are shown without highlight.<br>An experiment where the value is text, or the name doesn't exist, is skipped for `<`, `<=`, `>`, `>=`.<br>No match: the list shows "0 matches". |
| Exception | Condition without a name or value, or with an unknown operator: `ValidationError`.<br>Condition `<`, `<=`, `>`, `>=` with a value that is not a number: `ValidationError`.<br>The wrong condition is not added and the other filters stay. |

---

## UC-06: Link, unlink, delete

| | |
|---|---|
| Actor | Researcher |
| Description | The researcher adds an extra parent to show where an idea came from, removes it, or deletes one experiment (not the baseline). |
| Precondition | The experiments exist. |
| Postcondition | The graph still has no loop. Files are updated or removed. After a delete, all children still exist and every experiment still leads back to the baseline. |
| Main flow | **Link:**<br>1. Researcher opens the child experiment, chooses another one as the extra parent and clicks **Link parent**.<br>2. App checks that there is no loop, then saves it.<br>3. A dashed arrow from the extra parent to the child shows on the graph.<br><br>**Delete:**<br>1. Researcher clicks **Delete**.<br>2. App shows the experiment, the new parent each child will get, and the dashed links that will be removed.<br>3. Researcher confirms.<br>4. App moves each child to the nearest existing parent, removes the dashed links, saves the changed children, then deletes only this one experiment.<br>5. The graph is updated. |
| Alternative flow | Researcher clicks **Unlink** on an extra parent and confirms: the link is removed.<br>Deleted experiment has no children: it is just deleted.<br>Deleted experiment is only an extra parent of a child: the dashed arrow is removed and the child keeps its primary parent.<br>Researcher cancels: nothing changes. |
| Exception | Link makes a loop, links to itself or gives the baseline a parent: `CycleDetectedError`.<br>Link already exists, unlinking the primary parent, or unlinking something that is not a parent: `ValidationError`.<br>Deleting the baseline: `ValidationError`.<br>Saving a link or unlink fails: `StorageError`.<br>Delete fails: `StorageError`, and the experiment and its children stay as they were.<br>Delete fails and a child's file can't be put back: `StorageError` with the file name, and the notebook is closed until the app is started again. |
