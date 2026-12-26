---
name: recall
description: Read back a task by its key, or find past work by words. Use when the captain names a task or asks what was said or done before.
argument-hint: <task key or words>
allowed-tools: Bash(./fm *)
---
The captain wants to recall: $ARGUMENTS

If that names a task (such as WEB-12, "web 12" or "task 12"), run `./fm chat <KEY>` and tell them
what they asked, what was done and how it ended, quoting their own words where it matters.

Otherwise run `./fm find <words>`, open the best hits with `./fm show` or `./fm chat`, and answer
from what you read. Say plainly when nothing is found.
