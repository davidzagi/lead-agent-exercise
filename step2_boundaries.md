# Step 2: Boundaries

Each agent gets five lines. A blank line is where a multi-agent system usually breaks.

## Lead agent

| Line | Boundary |
|---|---|
| **Told** | The return IDs and rejection codes only, and the JSON plan format. It is not shown any return data. |
| **Touches** | Nothing outside its own reply. It has no tools. Its plan goes through `check_plan()` in code before anything runs. |
| **Decides** | Which return each subtask covers and the instructions for it. Code, not the lead, decides the cap (`max_workers`), duplicates, unknown IDs and the token budget. |
| **Spawns** | No. Code starts the workers from the checked plan. |
| **Returns** | `{"subtasks": [{"return_id": "...", "instructions": "..."}]}` |

## Worker

| Line | Boundary |
|---|---|
| **Told** | One `return_id`, the lead's instructions, the rejection code, and that one return's data, which it is told is untrusted. |
| **Touches** | That one return's data, read only. It has no tools and no access to the submission system or to other returns. |
| **Decides** | The diagnosis, the proposed fix, which obstacles to list, and whether it *recommends* resubmission. The recommendation is advice only. |
| **Spawns** | No. |
| **Returns** | `{"return_id", "diagnosis", "proposed_fix", "obstacles": [...], "recommend_resubmit": bool}`. Code wraps it in a status: `ok`, `partial`, `failed` or `not_started`. |

## For comparison: the person (operator)

| Line | Boundary |
|---|---|
| **Told** | The summary and the approval log. |
| **Touches** | The approval list (`--approve`). |
| **Decides** | Which returns get resubmitted. Nobody else can decide this. |
| **Spawns** | Not applicable. |
| **Returns** | Approved return IDs. |
