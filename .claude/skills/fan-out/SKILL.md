---
name: fan-out
description: Run one task with many helpers at once as a dynamic workflow. Only for work that needs many helpers, after the captain agreed, because it uses their plan faster.
argument-hint: <task key or what to do>
allowed-tools: Bash(./fm *)
---
The captain asked for a workflow on: $ARGUMENTS

This is their yes to the Workflow tool for this one piece of work.

1. Find or make the task (`./fm task <PROJECT> "title" --level .. --goal ..`). One task, one key,
   however many helpers work on it.
2. Scout first, yourself or with one helper: list the parts (files, pages, services, questions). Each
   part must be something one helper can finish without the others. Fewer than three parts is not a
   workflow: start ordinary helpers instead.
3. Run `./fm start <KEY> --in workflow --brief "the plan in a line or two"`. It marks the task
   running and prints the header every helper needs.
4. Call the Workflow tool with `name: "helpers"` and
   `args: { "header": "<what step 3 printed, whole>", "level": "<the task's level>", "parts": [{ "label": "short name", "brief": "what this helper does and where" }, ...] }`.
   A part may carry its own `"level"`. For another shape (stages, a second helper checking each
   result), write your own script instead: every `agent()` call still takes
   `agentType: "helper-hard"`, `"helper-normal"` or `"helper-simple"`, the `model` and `effort` that
   the header's `fm-models:` line gives for that level, and a prompt that starts with the header.
5. Answer the captain now. The workflow runs in the background and reports to you, not to them.
6. When its result arrives, check it yourself, then save the whole outcome with
   `./fm note <KEY> "..." --kind report` and close the task with `./fm done` or `./fm wait`.
