# Claude Desktop First Mate Setup

A first mate for the Claude desktop app (Code tab): one chat that remembers all your projects and
hands the work to helpers.

The idea comes from [firstmate](https://github.com/kunchenguid/firstmate), which does this in the
terminal. There, one agent runs a crew for Claude Code, Codex, Cursor and others; each crewmate works
in its own tmux window and git worktree, and comes back with a pull request or a report. If you work
in a terminal, use that one: it is larger and does more. This is a separate, smaller project that
follows the same idea with only what the desktop app already has: background helpers, question
prompts, linked sessions (called sub chats here), saved workflows, skills and hooks. There is no
server, no background program and nothing to install besides Python 3.

```mermaid
flowchart LR
  You["You (the captain)"] <--> FM["First mate: one chat"]
  FM <--> DB[("data/first-mate.db: projects, tasks, notes, chats")]
  FM --> H["helper-hard: opus, high effort"]
  FM --> N["helper-normal: sonnet, medium effort"]
  FM --> S["helper-simple: haiku, low effort"]
  H & N & S -- "report, saved on the task" --> FM
```

## Quick start

You need the Claude desktop app with the Code tab, git, and Python 3.9 or newer.

1. Clone it, under any folder name:
   `git clone https://github.com/brendanpotter00/claude-desktop-first-mate-setup.git`
2. In Claude desktop, open the Code tab and start a new session on that folder.
3. Say hello.

On the first start the first mate asks which folder holds your code, lists the git repositories it
finds there with a short key and a summary for each, and saves the ones you keep. It reads only the
folders you name. It also offers to let helpers edit in those folders without asking each time; say no
and Claude Code keeps asking, as it does by default. Run `/setup` again when you have new repositories; it does not touch what is saved.

If Claude asks whether you trust the folder, that is about its hooks and permission rules. They are
all in `.claude/settings.json`, and every hook calls the one script `fm`.

## What a day looks like

> **You:** the logout button on the shop does nothing, fix it
>
> **First mate:** That is WEB-12, simple work. A helper is on it.
>
> *(you talk about something else; the helper reports; the first mate checks the change)*
>
> **First mate:** WEB-12 is fixed on branch `web-12-logout`, tests pass. Merge it into main?
>
> **You** *(next week, new chat)*: what did we do on web 12?
>
> **First mate:** You asked for the logout button to work. The click handler was never attached...

## How it divides work

- Every piece of work is a task with a level: hard, normal or simple. The level picks the helper, and
  the helper file names the model and effort.
- One task goes to one helper. Helpers are told to work in their own git worktree of your project, so
  two never share a copy.
- A guard on the Agent tool refuses a helper that has no task. It adds the project's folder, rules and
  notes and your own words to the brief. It also replaces whatever helper type was asked for with one
  of the three; only read-only lookups (such as Explore and Plan) pass through.
- A helper's report moves its task to `check`. The first mate looks at the result before calling it done.
- For many parts at once, `/fan-out` runs a saved workflow with one helper per part, after you agree.
- For long work you want to watch, the first mate can start a sub chat: a linked session in the sidebar.
- `git push`, `git merge` and `gh pr merge` ask you first. The main chat cannot use its edit tools
  outside this folder.

## How it keeps track

- **Projects** have a short key (`WEB`). **Tasks** have the key and a number (`WEB-12`). Say "web 12" or
  "task 12" in any chat and the first mate gets the task's record with your message.
- **Statuses:** next, running, check, waiting (on you), done, dropped.
- **Notes** are facts, rules and decisions on a project or task. Unconfirmed ones are marked as guesses.
- **Chats** are saved as they happen: your messages, the first mate's answers, each brief and report.
  All of it is searchable: ask in chat, or use `/recall <key or words>` and `/open-work`.

## Make it yours

Your own things stay out of the shared files, so `git pull` brings updates without conflicts.

| To | Do this | Kept in |
| --- | --- | --- |
| add projects | `/setup`, or just mention one | `data/` |
| change a model | `/helper-models hard sonnet high`, or `all sonnet` for all three levels | `data/` |
| add your own rules | say "from now on ...", or write them yourself | `CLAUDE.local.md` |
| add a rule for one project | tell the first mate; it reaches every helper on that project | `data/` |
| let helpers edit in a folder | say yes in `/setup`, or type `/add-dir <folder>` for one chat | `.claude/settings.local.json` |
| add a permission | allow it when asked, or edit the file | `.claude/settings.local.json` |
| add a skill | `~/.claude/skills/<name>/SKILL.md` | your home folder |

The three helper types are fixed. To add a fourth level or change a helper's instructions, edit
the shared files on a branch or fork of your own: `.claude/agents/`, plus `LEVELS` in `fm` and in
`.claude/workflows/helpers.js` for a new level. Those edits can conflict with a later `git pull`.

## On a work computer

- Everything you type here, and every answer and report, is stored as plain text in `data/` on that
  computer. Check your company's rules first.
- This setup sends nothing anywhere itself. Claude Code sends your chats to its model provider as usual,
  and those chats include what the first mate looks up in the database.
- Only some models? `/helper-models all sonnet` changes all three levels in one step. Models go by
  their short names (opus, sonnet, haiku, fable).
- A company policy can block project hooks. Then nothing is saved by itself and the guards are off;
  the first mate is told to notice and say so.

## In a terminal instead

The same folder opens with `claude`. Helpers, the database, skills and hooks are ordinary Claude Code
features and work there too. Sub chats do not: they need the desktop app, so the first mate uses
helpers instead.

## What each file does

| File | What it is |
| --- | --- |
| `CLAUDE.md` | the first mate's rules |
| `.claude/agents/helper-*.md` | the three helpers: instructions, model and effort |
| `.claude/settings.json` | what asks first, and the hooks that save the chat and apply the guards |
| `.claude/skills/` | `/setup`, `/open-work`, `/recall`, `/helper-models`, `/fan-out` |
| `.claude/workflows/helpers.js` | the workflow behind `/fan-out` |
| `fm` | the one command for the memory (`./fm help`), also what the hooks call |
| `seed.json` | what a new database starts with: only this folder, as project `FM` |
| `tests/` | `python3 tests/test_fm.py` |
| `data/` | your database, a daily copy in `data/backups` (14 kept), your models. Not in git |

## Limits

- The guards cover the usual ways, not every way. A shell command can still write outside this folder, a
  push inside a script or a merge through the GitHub API does not ask, and if the memory itself fails,
  the check on helpers steps aside instead of stopping you.
- Text shaped like a key, token or password is removed before it is saved. That catches common shapes,
  not all of them.
- Helpers stop when the app or their chat closes. Their tasks then show under `check`. Opening a second
  chat on this folder also moves running tasks there, so keep to one chat at a time.
- To delete everything it remembers, delete the `data/` folder. Claude Code keeps its own transcripts
  separately, in `~/.claude/projects`.
- Tested on macOS with Python 3.9 and 3.14. Linux should work but is not tested. Windows is not supported.

MIT license.
