"""Checks for fm. Each test says what it protects. Run: python3 tests/test_fm.py

The hook payloads below are the shapes Claude Code 2.1.358 sent in real runs, shortened.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="fm-test-")
        for name in ("fm", "seed.json"):
            shutil.copy(os.path.join(ROOT, name), self.home)
        os.makedirs(os.path.join(self.home, ".claude"))
        shutil.copy(os.path.join(ROOT, ".claude", "settings.json"), os.path.join(self.home, ".claude"))
        shutil.copytree(os.path.join(ROOT, ".claude", "agents"), os.path.join(self.home, ".claude", "agents"))
        self.addCleanup(shutil.rmtree, self.home, True)

    def fm(self, *args, stdin=None, code=0):
        env = dict(os.environ, FM_HOME=self.home)
        env.pop("CLAUDE_PROJECT_DIR", None)
        run = subprocess.run([sys.executable, os.path.join(self.home, "fm")] + list(args), input=stdin, capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def hook(self, name, payload, code=0):
        return self.fm("hook", name, stdin=json.dumps(payload), code=code)

    def rows(self, sql):
        con = sqlite3.connect(os.path.join(self.home, "data", "first-mate.db"))
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def stored_text(self):
        return "\n".join(str(v) for table in ("projects", "tasks", "notes", "turns", "search") for row in self.rows("SELECT * FROM %s" % table) for v in row)


class FmCase(Base):
    """A memory in use: three projects, and one task that waits on the captain (so new tasks start at 2)."""

    def setUp(self):
        super().setUp()
        for key, name in (("APP", "shop-app"), ("WEB", "shop-web"), ("DOCS", "handbook")):
            self.fm("project", key, name)
        self.fm("task", "FM", "Pick a backup day", "--status", "waiting", "--needs", "a day")

    # Old work is found by words.
    def test_old_work_is_found_by_words_however_they_are_inflected(self):
        self.fm("task", "APP", "Stop the nightly export timing out", "--level", "hard")
        self.fm("done", "APP-2", "Raised the request timeout and added one retry")
        self.fm("note", "DOCS", "The captain decided release notes go in the handbook", "--kind", "decision")
        found = self.fm("find", "exports", "timeout")
        self.assertIn("APP-2", found.splitlines()[0])
        self.assertIn("DOCS", self.fm("find", "releases", "decide", "-k", "note"))
        self.assertIn("Nothing matches", self.fm("find", "zeppelin"))

    # A task can be named in chat the way people say it or dictate it.
    def test_a_task_named_in_a_chat_message_is_shown_however_it_is_said(self):
        self.fm("task", "APP", "Stop the nightly export timing out")
        for said in ("what happened with APP-2?", "read the chat for app2", "any news on App 2", "close task 2", "is #2 done"):
            shown = self.hook("prompt", {"prompt": said, "session_id": "s1"})
            self.assertIn("APP-2  [next, normal]  Stop the nightly export timing out", shown, said)
        self.assertEqual(self.hook("prompt", {"prompt": "I have 2 ideas for the top 10 list", "session_id": "s1"}), "")
        self.assertIn("APP-2", self.fm("show", "docs 2"))  # wrong letters, right number

    # A task's past conversation reads back by its key.
    def test_a_tasks_conversation_reads_back_in_order_by_its_key(self):
        self.hook("prompt", {"prompt": "The logout button does nothing, fix it", "session_id": "s1"})
        self.fm("task", "WEB", "Fix the logout button", "--level", "simple")
        self.hook("delegate", {"tool_input": {"description": "WEB-2 logout button", "prompt": "Wire the button in Header.tsx.", "subagent_type": "helper-normal"}})
        self.hook("reply", {"session_id": "s1", "last_assistant_message": "WEB-2 is with a helper."})
        transcript = os.path.join(self.home, "agent.jsonl")
        with open(transcript, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "fm-task: WEB-2\nYou are a helper"}}) + "\n")
            f.write(json.dumps({"type": "assistant", "effort": "low", "message": {"model": "claude-haiku-5-5", "content": [{"type": "text", "text": "The button now signs people out."}]}}) + "\n")
        self.hook("report", {"agent_id": "a1", "agent_type": "helper-simple", "model": "claude-haiku-5-5", "effort": {"level": "low"}, "agent_transcript_path": transcript})
        self.hook("prompt", {"prompt": "<task-notification>\n<summary>Agent finished</summary>", "session_id": "s1"})
        self.hook("reply", {"session_id": "s1", "last_assistant_message": "WEB-2 reported; checking it."})
        self.hook("prompt", {"prompt": "did web 2 work?", "session_id": "s2"})
        chat = self.fm("chat", "WEB-2")
        order = [chat.index(piece) for piece in ("CAPTAIN:\nThe logout button does nothing", "BRIEF TO HELPER (helper-simple: haiku, low effort):\nWire the button",
                                                 "FIRST MATE:\nWEB-2 is with a helper.", "HELPER REPORT (helper-simple on claude-haiku-5-5, low effort):\nThe button now signs people out.",
                                                 "FIRST MATE:\nWEB-2 reported; checking it.", "CAPTAIN:\ndid web 2 work?")]
        self.assertEqual(order, sorted(order), chat)
        self.assertIn("The logout button does nothing, fix it", self.fm("show", "WEB-2"))  # the captain's words became the task's words
        self.assertNotIn("task-notification", chat)  # the app's own messages are not the captain's
        self.assertIn("WEB-2       check", self.fm("tasks"))

    # A task's level picks the helper, its model and its effort. A change stays in data/, out of git.
    def test_a_helper_is_the_one_its_tasks_level_names_with_that_helper_files_model_and_effort(self):
        self.fm("task", "APP", "Design offline mode", "--level", "hard")
        self.fm("task", "APP", "Rename a variable", "--level", "easy")
        call = {"tool_input": {"description": "APP-2 design", "prompt": "fm-task: APP-2\nDesign it.", "subagent_type": "general-purpose", "model": "haiku", "run_in_background": True}}
        sent = json.loads(self.hook("delegate", call))["hookSpecificOutput"]["updatedInput"]
        self.assertEqual((sent["subagent_type"], sent["model"], sent["effort"], sent["run_in_background"]), ("helper-hard", "opus", "high", True))
        self.assertTrue(sent["prompt"].startswith("fm-task: APP-2\nYou are a helper on task APP-2: Design offline mode\n"), sent["prompt"])
        self.assertTrue(sent["prompt"].endswith("--- The first mate's brief ---\nDesign it."), sent["prompt"])
        shipped = self.helper_files()
        self.assertIn("hard    model sonnet   effort max ", self.fm("models", "hard", "sonnet", "max"))
        self.assertEqual(self.helper_files(), shipped)
        sent = json.loads(self.hook("delegate", call))["hookSpecificOutput"]["updatedInput"]
        self.assertEqual((sent["subagent_type"], sent["model"], sent["effort"]), ("helper-hard", "sonnet", "max"))
        call["tool_input"]["description"] = "task 3 rename"
        sent = json.loads(self.hook("delegate", call))["hookSpecificOutput"]["updatedInput"]
        self.assertEqual((sent["subagent_type"], sent["model"], sent["effort"]), ("helper-simple", "haiku", "low"))
        self.fm("models", "hard", "opus", "ultra", code=1)
        everywhere = self.fm("models", "all", "sonnet")  # a computer with one model: one step
        for line in ("hard    model sonnet   effort max ", "normal  model sonnet   effort medium ", "simple  model sonnet   effort low "):
            self.assertIn(line, everywhere)
        self.assertIn("fm-models: hard=sonnet/max normal=sonnet/medium simple=sonnet/low\n", self.fm("start", "APP-3", "--in", "workflow"))
        self.assertIn("hard    model opus     effort high ", self.fm("models", "reset"))

    def helper_files(self):
        folder = os.path.join(self.home, ".claude", "agents")
        out = {}
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name)) as f:
                out[name] = f.read()
        return out

    # The main chat delegates project work, and every helper is on a task.
    def test_a_helper_without_a_task_is_refused_and_a_helpers_own_helper_is_left_alone(self):
        call = {"tool_input": {"description": "fix the header", "prompt": "Fix it.", "subagent_type": "helper-normal"}}
        self.assertIn("Every helper works on a task", self.hook("delegate", call, code=2))
        self.assertEqual(self.hook("delegate", dict(call, agent_id="a1")), "")
        self.assertEqual(self.hook("delegate", {"tool_input": {"description": "where is the header", "prompt": "Find it.", "subagent_type": "Explore"}}), "")

    # The main chat cannot edit outside its folder while helpers can.
    def test_the_main_chat_cannot_edit_outside_its_folder_and_a_helper_can(self):
        outside = {"tool_input": {"file_path": "/tmp/fm-outside.txt"}, "cwd": self.home}
        self.assertIn("does not edit files outside", self.hook("edit", outside, code=2))
        self.hook("edit", dict(outside, agent_id="a1"))
        self.hook("edit", {"tool_input": {"file_path": os.path.join(self.home, "CLAUDE.md")}, "cwd": self.home})
        self.hook("edit", {"tool_input": {"file_path": "../escape.txt"}, "cwd": self.home}, code=2)
        self.fm("hook", "edit", stdin="not json", code=2)

    # What the captain chose in the built-in question prompt is remembered on the task the question names.
    def test_a_choice_made_in_the_question_prompt_is_saved_as_a_decision_on_its_task(self):
        self.fm("task", "WEB", "Choose the date format")
        question = {"question": "WEB-2: which date format should orders use?", "header": "Dates", "multiSelect": False,
                    "options": [{"label": "2026-01-31 (Recommended)", "description": "Sorts well, same everywhere."},
                                {"label": "31 Jan 2026", "description": "Reads like a sentence."}]}
        answers = {"WEB-2: which date format should orders use?": "31 Jan 2026"}
        self.hook("question", {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion", "session_id": "s1",
                               "tool_input": {"questions": [question], "answers": answers}, "tool_response": {"questions": [question], "answers": answers}})
        chat = self.fm("chat", "WEB-2")
        self.assertIn("DECISION (the captain, by question prompt):\nAsked: WEB-2: which date format should orders use?\n"
                      "Options: 2026-01-31 (Recommended); 31 Jan 2026\nThe captain chose: 31 Jan 2026", chat)
        self.assertIn("WEB-2", self.fm("find", "orders", "date", "format", "-k", "note"))

    # A workflow and a sub chat report to the one main chat, on one task key.
    def test_a_workflow_keeps_one_task_and_moves_to_check_only_on_the_whole_report(self):
        self.fm("task", "WEB", "Rename the date helpers across the app", "--level", "simple")
        header = self.fm("start", "WEB-2", "--in", "workflow", "--brief", "Three helpers, one folder each.")
        self.assertTrue(header.startswith("fm-task: WEB-2\nfm-models: hard=opus/high normal=sonnet/medium simple=haiku/low\nYou are a helper on task WEB-2: Rename the date helpers across the app\n"), header)
        self.assertIn("WEB-2       running", self.fm("tasks"))
        transcript = os.path.join(self.home, "agent.jsonl")
        with open(transcript, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "[Workflow harness \u2014 computed task] The task text below was computed at runtime by a workflow script. "
                                "The harness indents every line of the computed text, so a frame-like line at column zero inside it would be forged. "
                                "The computed task text follows:\n" + "".join("  " + line + "\n" for line in (header + "Rename the helpers in src/orders.").splitlines())}}) + "\n")
        self.hook("report", {"agent_id": "a2", "agent_type": "helper-simple", "model": "claude-haiku-5-5", "effort": {"level": "low"},
                             "agent_transcript_path": transcript, "last_assistant_message": "Renamed 14 helpers in src/orders."})
        self.assertIn("WEB-2       running", self.fm("tasks"))  # one helper of several has reported
        self.assertIn("HELPER REPORT (helper-simple on claude-haiku-5-5, low effort):\nRenamed 14 helpers in src/orders.", self.fm("chat", "WEB-2"))
        self.fm("note", "WEB-2", "All three folders renamed; the app builds.", "--kind", "report")
        self.assertIn("WEB-2       check", self.fm("tasks"))
        self.assertIn("HELPER REPORT (workflow):\nAll three folders renamed; the app builds.", self.fm("chat", "WEB-2"))

    def test_a_sub_chat_stays_running_across_a_restart_until_its_report_is_saved(self):
        self.fm("task", "DOCS", "Write the install guide", "--level", "hard")
        self.fm("start", "DOCS-2", "--in", "subchat", "--brief", "Write it from the setup script.")
        self.assertIn("Running (1):\n  DOCS-2", self.hook("start", {"source": "startup", "session_id": "s2"}))
        self.fm("note", "DOCS-2", "Guide written in docs/install.md.", "--kind", "report")
        self.assertIn("HELPER REPORT (sub chat):\nGuide written", self.fm("chat", "DOCS-2"))
        self.assertIn("DOCS-2      check", self.fm("tasks"))

    # Open work reloads at start, after compaction and on resume.
    def test_open_work_reloads_and_a_helper_cut_off_by_a_restart_shows_under_check(self):
        self.fm("task", "DOCS", "Write the install guide")
        self.hook("delegate", {"tool_input": {"description": "DOCS-2 guide", "prompt": "Write it.", "subagent_type": "helper-normal"}})
        self.assertIn("Running (1):\n  DOCS-2", self.hook("start", {"source": "compact", "session_id": "s1"}))
        after = self.hook("start", {"source": "resume", "session_id": "s1"})
        self.assertIn("Reported by a helper, check before calling done (1):\n  DOCS-2", after)
        self.assertIn("Waiting on the captain (1):\n  FM-1", after)

    # Guesses stay marked until the captain confirms them.
    def test_a_guess_is_marked_until_the_captain_confirms_it(self):
        self.fm("project", "TOOLS", "scripts", "--summary", "build helpers, by the folder name", "--guess")
        self.assertIn("TOOLS      what it is: build helpers, by the folder name", self.fm("unsure"))
        self.fm("confirm", "TOOLS")
        self.assertNotIn("TOOLS", self.fm("unsure"))

    # The value of a key, token, password or header is never stored.
    def test_secret_values_never_reach_the_database(self):
        # Built from pieces, so that no file here holds text shaped like a real key.
        secrets = ["-".join(("sk", "ant", "api03", "AbCdEfGhIjKlMnOpQrStUvWx")), "_".join(("ghp", "abcdefghijklmnopqrstuvwxyz0123456789")), "hunter2!", "s3cr3tvalue",
                   "Zm9vYmFyYmF6" + "cXV4MTIzNDU2" + "Nzg5MGFiY2RlZg", ".".join(("eyJ" + "hbGciOiJIUzI1NiJ9", "eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0", "abcDEF123")),
                   "p4ssw0rd", "AKIA" + "IOSFODNN7" + "EXAMPLE"]
        said = ("Use key %s and token %s. password: %s\nexport API_SECRET=\"%s\"\ncurl -H 'Authorization: Bearer %s' -H 'X-Api-Key: %s' "
                "postgresql://reader:%s@db.example.com/app with %s") % tuple(secrets)
        self.hook("prompt", {"prompt": said, "session_id": "s1"})
        self.fm("task", "APP", "Rotate " + secrets[0])
        self.fm("note", "APP", "token=" + secrets[1], "--kind", "fact")
        self.hook("delegate", {"tool_input": {"description": "APP-2", "prompt": said, "subagent_type": "helper-normal"}})
        self.hook("reply", {"session_id": "s1", "last_assistant_message": "Noted " + said})
        self.fm("sql", "--write", "UPDATE tasks SET outcome='pwd=%s' WHERE id=2" % secrets[2])
        stored = self.stored_text()
        for secret in secrets:
            self.assertNotIn(secret, stored)
        self.assertIn("[secret-removed]", stored)
        kept = "commit 0123456789abcdef0123456789abcdef01234567 in ~/Documents/code/customer-portal-worktrees/fix-123-checkout, session 00000000-1111-4222-8333-444444444444"
        self.fm("note", "APP", kept)
        self.assertIn(kept, self.stored_text())


class FirstStart(Base):
    """A new clone: nothing saved, on a computer nobody has described yet."""

    def repository(self, *path, remote="", readme="", date="2026-01-02T03:04:05Z"):
        folder = os.path.join(self.home, "code", *path)
        os.makedirs(folder)
        if readme:
            with open(os.path.join(folder, "README.md"), "w") as f:
                f.write(readme)
        env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        who = ["-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        for command in (["init", "-q"], ["add", "."], who + ["commit", "-q", "--allow-empty", "-m", "start"]) + ((["remote", "add", "origin", remote],) if remote else ()):
            subprocess.run(["git", "-C", folder] + command, check=True, env=env, capture_output=True)
        return folder

    def test_an_empty_memory_asks_for_setup_and_stops_asking_after_the_first_project(self):
        brief = self.hook("start", {"source": "startup", "session_id": "s1"})
        self.assertIn("FIRST START", brief)
        self.assertIn("setup skill", brief)
        self.assertEqual(self.rows("SELECT key, name FROM projects"), [("FM", "First mate")])  # no made-up projects
        self.assertEqual(self.rows("SELECT COUNT(*) FROM tasks"), [(0,)])
        self.fm("project", "WEB", "shop-web")
        self.assertNotIn("FIRST START", self.hook("start", {"source": "startup", "session_id": "s2"}))
        self.assertFalse(os.path.exists(os.path.join(self.home, "data", "hook-errors.log")))

    def test_a_choice_made_before_any_task_exists_is_kept(self):
        question = {"question": "Keep all three?", "options": [{"label": "Yes"}, {"label": "No"}]}
        self.hook("question", {"tool_input": {"questions": [question]}, "tool_response": {"answers": {"Keep all three?": "Yes"}}})
        self.assertIn("The captain chose: Yes", self.fm("show", "FM"))

    def test_discover_lists_new_repositories_in_the_named_folder_only_and_saves_nothing(self):
        token = "tok" + "en123"
        self.repository("shop-web", remote="https://me:%s@git.example.com/acme/shop-web.git" % token, readme="<img src=x>\n# Shop web\n\nThe store front.\n", date="2026-03-01T00:00:00Z")
        self.repository("team", "billing", remote="git@github.com:acme/billing.git")
        self.repository("shop-web", "vendored")  # a repository inside a repository is part of it
        elsewhere = os.path.join(self.home, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "hidden-away", ".git"))
        os.symlink(elsewhere, os.path.join(self.home, "code", "link"))
        code = os.path.join(self.home, "code")
        found = self.fm("discover", code)
        self.assertLess(found.index("shop-web"), found.index("billing"))  # newest commit first
        self.assertIn("last commit 2026-03-01, remote: git.example.com\n           README: Shop web / The store front.", found)
        self.assertIn("BILLING    billing", found)
        self.assertIn("remote: github.com", found)
        self.assertIn("2 new, 0 already saved", found)
        for absent in (token, "vendored", "hidden-away"):
            self.assertNotIn(absent, found)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM projects"), [(1,)])
        self.fm("discover", os.path.join(self.home, "nowhere"), code=1)

    def test_setup_again_offers_only_what_is_new_and_cannot_overwrite(self):
        saved = self.repository("shop-web")
        self.fm("project", "SHOP", "Storefront", "--path", saved, "--summary", "my own words", "--new")
        self.repository("shop-api")
        again = self.fm("discover", os.path.join(self.home, "code"))
        self.assertIn("1 new, 1 already saved", again)
        self.assertIn("API        shop-api", again)  # SHOP is taken
        self.assertIn("already Storefront", self.fm("project", "shop", "shop-api", "--new", code=1))
        self.assertIn("my own words", self.fm("show", "SHOP"))

    # Claude Code cuts a hook's output off at 10,000 characters and keeps only a preview.
    def test_the_brief_stays_under_the_hook_limit_with_very_many_projects(self):
        for n in range(90):
            self.fm("sql", "--write", "INSERT INTO projects(key, name, summary, created, updated) VALUES('K%s', 'service-%d', '%s', '', '')" % (chr(65 + n // 26) + chr(65 + n % 26), n, "does a thing " * 12))
        brief = self.hook("start", {"source": "startup", "session_id": "s1"})
        self.assertLess(len(brief), 10000)
        self.assertRegex(brief, r"\.\.\. \d+ more: \./fm projects")

    def test_without_python_the_chat_is_told_and_the_guards_block(self):
        fm = os.path.join(self.home, "fm")
        with open(fm) as f:
            text = f.read()
        with open(fm, "w") as f:  # this computer has python3, so point the search at nothing
            f.write(text.replace("for python in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do", "for python in no-such-python; do"))
        for args, code, stream in ((["hook", "start"], 0, "stdout"), (["hook", "edit"], 2, "stderr"), (["hook", "delegate"], 2, "stderr"), (["brief"], 1, "stderr")):
            run = subprocess.run(["/bin/sh", fm] + args, input="{}", capture_output=True, text=True)
            self.assertEqual(run.returncode, code)
            self.assertIn("needs Python 3.9 or newer", getattr(run, stream))
        self.assertEqual(subprocess.run(["/bin/sh", fm, "hook", "prompt"], input="{}", capture_output=True, text=True).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
