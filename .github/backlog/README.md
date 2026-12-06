# Backlog: one file = one GitHub issue

`scripts/setup_github.sh` reads this folder and creates the issues on GitHub, adds them to the *SafeSiteAI Board*.
Edit the files, re-run the script: nothing is duplicated.

```
---
key: P3                      # unique and permanent, never reuse. Links the file to its GitHub issue.
title: [PPE][Model] ...      # free, can change
labels: area:ppe, type:model, priority:high    # names from _labels.txt
milestone: 2                 # line number in _milestones.txt, empty = none
assignee: MOHAMED            # MOHAMED / IBRAHIM / SKANDAR (set in the script), a GitHub username, or empty
status: ready                # ready = created on GitHub; draft = not yet (waiting for agreement)
---
Issue body in Markdown. {{DOD}} is replaced by _definition-of-done.md.
```

| I want to... | Do |
|---|---|
| add a task | copy a file, give it a **new** `key`, run the script. Files are created in file-name order (`11-S1-...` before `21-P1-...`) |
| publish a draft (teammate agreed) | `status: ready`, run the script |
| change a created issue (title, body, labels, milestone, assignee) | edit the file, run `bash scripts/setup_github.sh --issues-only --update` |
| check my edits without touching GitHub | `bash scripts/setup_github.sh --dry-run` |
| add a label / a sprint | a line in `_labels.txt` / `_milestones.txt` |

Key prefixes: `S` setup, `P` PPE, `V` vehicles, `H` persons, `O` orchestrator, `I` innovation, `E` epic.

**Careful with `--update`:** the file overwrites the issue title and body, including boxes ticked on GitHub.
For an issue in progress, tick boxes on GitHub and skip `--update` (or tick them in the file too).

Without `--update` the script never overwrites an existing issue, so edits made on GitHub are kept.
With `--update` the file wins (title, body, milestone, assignee; labels are only added, never removed).
Closing or deleting an issue is done on GitHub, not here.

Files starting with `_` and this README are not issues.
