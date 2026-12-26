---
name: helper-models
description: Show or change which model and effort helpers use for hard, normal and simple work.
argument-hint: "[hard|normal|simple|all model [effort]]"
allowed-tools: Bash(./fm *)
---
The mapping on this computer now:

!`./fm models`

The captain said: $ARGUMENTS

Nothing said: show them the mapping in three lines. A change asked for: run
`./fm models <level> <model> [effort]` (model: opus, sonnet, haiku or fable; effort: low, medium,
high, xhigh or max), then show the new mapping. `all` as the level changes all three at once, for a
computer or plan that has only some models. `./fm models reset` goes back to what this setup ships
with. The choice is kept in `data/models.json`, never in the helper files. The next helper started
follows it.
