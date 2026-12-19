# Problem Brief - Experimenters' Notebook (Option B)

## Background

Researchers usually run one baseline experiment and then try many variations of it. In a normal notebook or spreadsheet you can't see which run came from which, planned runs get forgotten, and old results are hard to find.

Our app keeps the experiments as a graph. Each experiment is one node, and a child starts with a copy of its parent's parameters. Every experiment is saved as its own text file. The app only records experiments. It doesn't run them.

## Goal

- Record experiments with the user's own parameters and results.
- See where each run came from.
- Don't forget planned runs.
- Find old runs quickly.
- Keep the data after the app is closed.

## Interview outcomes

- Parameters are not fixed, users make their own. Templates are okay.
- A child gets the parent's parameters and can change them.
- Around 20 parameters is enough.
- Plain text input is enough. Values are not always numbers.
- Results can have any name or be free text.
- No plots inside, only a file path or link.
- Search by text, parameter values and results.
- The graph arranges itself and shows a short summary. Click a node to see the detail.
- Nodes can be added and deleted.

## Scope

- Create the baseline experiment with a title, parameters and notes. One notebook has one baseline.
- Branch a child from any experiment, then change, add or delete its parameters.
- Start, complete or abandon an experiment, and add results, notes and attachments.
- Show all experiments as a graph coloured by status, and show the detail when a node is clicked.
- Show a preview of an attached image when its link is clicked.
- Load all files when the app starts.
- Search by keyword, status and condition (like `lr <= 0.01`), plus a **To do** button for planned runs.
- Link an extra parent, unlink it, and delete experiments one by one (not the baseline).
- Save every experiment as its own file.

Out of scope: running experiments, calculating metrics, making plots, drag and drop, multiple users, login, database, undo, deleting many experiments at once, ready templates.

## Concepts

- **Experiment**: one run. It has a title, status, times, parameters, results, attachments, notes and parents.
- **Baseline**: the first experiment and the root of the graph. All other experiments come from it. A different project uses a different notebook folder.
- **Parameter**: a name and a value (number, text or true/false). The value can be empty while the experiment is planned.
- **Result**: a name and a value, added (or corrected) while the experiment is running. A free text result is a name with text as its value.
- **Attachment**: a label with a file path or link, for example a loss curve image. The app only keeps the path and doesn't copy the file. If the path is not a full path, it is read from the notebook folder.
- **Primary parent**: the experiment this one was branched from. Parameters are copied from it when branching. If it gets deleted, the nearest parent above it takes its place. Every experiment has one, except the baseline.
- **Extra parent**: added later, only to show where an idea came from. It is drawn as a dashed arrow and doesn't change any parameters.

## Experiment status

An experiment goes from PLANNED to IN_PROGRESS to COMPLETED. It can also go to ABANDONED from PLANNED or IN_PROGRESS. COMPLETED and ABANDONED are final.

The created time is set when the experiment is created. The finish time (`executed_at`) is set when it is completed, so it stays empty in every other status.

- An experiment can start without any parameters. But if a parameter is listed, its value can't be empty.
- Completing needs at least one result.
- Parameters can only be changed, added or deleted while PLANNED.
- Results can only be added, corrected or removed while IN_PROGRESS. They are locked after COMPLETED, so a late correction goes in the notes.
- Abandoning needs a reason.
- No other moves are allowed.

Title, notes, attachments and extra parents can be edited anytime. To try new values after a run, make a new branch.

## Rules (invariants)

The graph:

- A graph that is not empty has exactly one baseline. It can't be deleted, and a second one can't be created.
- Every other experiment has exactly one primary parent, so all of them lead back to the baseline.
- The graph never has a loop, and an experiment can't link to itself. This also means the baseline can't get an extra parent, because all experiments come from it.
- Every parent must exist. The primary parent can't be unlinked.

Inside one experiment:

- The title can't be empty, but two experiments can have the same title.
- Parameter and result names can be any text, as long as they are not empty and don't contain `=`. Upper/lower case is ignored, so `LR` and `lr` are the same name.
- The same name can't appear twice in the parameters, or twice in the results. The maximum is 20 parameters and 20 results.
- A result value can't be empty.
- A planned experiment has no results. A completed one has at least one result and its finish time is locked. An abandoned one has a reason.

Branching:

- The child gets a copy of the parent's parameters at that time as its defaults. Nothing else is copied: no results, notes, attachments or extra parents.
- The user can change, delete or add parameters in the child.
- Later changes to the parent don't affect the child, and changes to the child don't affect the parent.

Deleting:

- Only one experiment is deleted at a time, in any status, and only after the user confirms. Its children are never deleted.
- Each child that was branched from the deleted experiment moves to the nearest parent that still exists, which is the primary parent of the deleted one. This parent always exists because the baseline can't be deleted.
- If the deleted experiment was only an extra parent of a child, that dashed link is just removed.
- If the new parent is already an extra parent of the child, it becomes the primary parent and the dashed link is removed, so there is no double link.
- Moving to a new parent never changes the child's parameters, results or status.

Saving:

- If saving fails, nothing changes. The only exception is a failed delete where a file can't be put back (see the persistence rules).

## Persistence rules

Each experiment is one Markdown file in the notebook folder. The data is at the top as YAML frontmatter (read and written with PyYAML) and the notes are below it. The order of parameters and results is kept.

The folder is given when the app starts (default `notebook`) and is created if it doesn't exist. The app makes a unique `node_id` for each experiment. The id never changes and is used as the file name, so changing the title doesn't change the file.

Only parents are saved. Children are rebuilt when loading. `parent_ids` holds all parents, and `primary_parent_id` says which one is the primary (empty only for the baseline).

Files are only read when the app starts, so a file edited by hand is seen after a restart. A file is broken if it can't be read, if a needed field is missing, if the same name is twice in its parameters or twice in its results, or if it breaks a rule above (like COMPLETED without a result, or a finish time on an experiment that is not completed). If a file is broken, or there are files but not exactly one baseline, the app shows the error with the file name and doesn't open the notebook. That way nothing is overwritten. An empty folder is okay.

When saving, the app writes a temporary file first and then replaces the old one, so a file is never half written.

When deleting, the app first saves all children that change (the ones with a new parent and the ones that lose a dashed link) and removes the deleted file last. If one step fails, it stops, puts the old children files back and the experiment is not deleted. The files then have the same data as before. Only the layout of a file edited by hand may look different. If putting a file back fails too, the error names that file and the app closes the notebook, because the graph on the screen no longer matches the files. No more changes are possible until the app is started again and reads the files. With this order no file points to a missing parent, so the notebook can always be opened again, even if the app crashes in the middle.

## Our decisions

- Parameters lock when the experiment starts.
- Values are typed as text and the app guesses the type. It is a number if it can be read as a normal number (`1e-3` is okay), and true/false if it is `true` or `false` (upper/lower case is ignored). Everything else is text, including `nan`, `inf` and numbers that are too big (`1e999`).
- Spaces at the start and end of a title, name, value or reason are removed. If only spaces were typed, it counts as empty.
- The graph shows the title and the first result in the list (only the title if there is no result yet). The colour is the status. Arrows go from parent to child.
- An abandoned experiment can't be restarted. Make a new branch instead.
- Attachments are shown as links. Images (`png`, `jpg`, `jpeg`, `gif`, `webp`) open in a popup when clicked, from a file or a web link. Other web links open in a new tab, and other file paths are only shown as text.
- An image file is only checked when it is clicked, so a moved or deleted image never stops the notebook from opening.
- Search uses a normal form, not a search language. It is live, so the matches update right away when a filter changes.
- All filled filters must match. If more than one status is chosen, matching one of them is enough.
- A condition looks in both parameters and results, and one match is enough. If several conditions use the same name (like a range), one value must match all of them. `=` on text ignores upper/lower case.
- A condition can use `=`, `<`, `<=`, `>`, `>=`. The last four only work for numbers. An experiment where `lr` is text or doesn't exist is skipped for `lr <= 0.01`, it is not an error.

## Acceptance

All six use cases and their errors work in the demo, the data is still there after a restart, and the rules are tested without the UI.

## Risk

- Clicking the graph may not work in some NiceGUI versions, so there is also a dropdown.
- A file could be edited by hand and broken. The app shows which file it is and doesn't touch it.
- With too many nodes the graph gets hard to read. Search highlights the matches.
