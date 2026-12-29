#!/usr/bin/env python3
"""hooks/final_diff_check.py の受け入れテスト。標準ライブラリと git だけで動く。

hook と同じ入口で確かめる: Claude Code の PreToolUse の入力（JSON）を stdin に渡し、stdout と終了コードを見る。
時刻は固定する: dev-task-flow を開くのが 01:00、self-review の前の commit が 02:00、self-review が 03:00、その後が 04:00。

USAGE: python3 -m unittest discover -s <このディレクトリ> -p 'test_*.py'
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOK = PLUGIN_ROOT / "hooks" / "final_diff_check.py"

START, FLOW_AT, BEFORE_REVIEW, REVIEW_AT, AFTER_REVIEW = (f"2026-01-01T0{h}:00:00Z" for h in range(5))


def tool_use(name, at=AFTER_REVIEW, **inp):
    return {"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_x", "name": name, "input": inp}]}}


def slash_command(name, at):
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content":
            f"<command-message>{name}</command-message>\n<command-name>/{name}</command-name>"}}


def tool_result(text):
    return {"type": "user", "timestamp": FLOW_AT, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_x", "content": text}]}}


FLOW = tool_use("Skill", at=FLOW_AT, skill="dev-flow:dev-task-flow")
REVIEW = tool_use("Skill", at=REVIEW_AT, skill="self-review")


class HookRunner(unittest.TestCase):
    """feature/search を checkout した repo。self-review の前に 1 つ commit してある。既定のブランチは origin/main"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")
        self.commit("base", START)
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.git("checkout", "-q", "-b", "feature/search")
        self.commit("search", BEFORE_REVIEW)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, at=START, cwd=None):
        env = {**os.environ, "GIT_COMMITTER_DATE": at, "GIT_AUTHOR_DATE": at}
        return subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def commit(self, name, at, cwd=None, text=None):
        (Path(cwd or self.repo) / f"{name}.swift").write_text(text or f"let {name} = 1\n")
        self.git("add", ".", at=at, cwd=cwd)
        self.git("commit", "-q", "-m", name, at=at, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def advance_main(self, at, name="other", text=None):
        """main に commit を足して origin/main に載せ、feature/search に戻る"""
        self.git("checkout", "-q", "main", at=at)
        self.commit(name, at, text=text)
        self.git("update-ref", "refs/remotes/origin/main", "main", at=at)
        self.git("checkout", "-q", "feature/search", at=at)

    def add_worktree(self, branch, at=BEFORE_REVIEW):
        path = self.dir / "wt-other"
        self.git("worktree", "add", "-q", "-b", branch, str(path), "main", at=at)
        self.commit("other", at, cwd=path)
        return path

    def fake_gh(self, head_ref, head_oid, status=0):
        """gh pr view の答えを固定し、渡された引数を記録する gh"""
        log = self.dir / "gh-args.txt"
        out = json.dumps({"headRefName": head_ref, "headRefOid": head_oid})
        script = self.bin / "gh"
        script.write_text(f"#!/bin/sh\necho \"$@\" >> '{log}'\necho '{out}'\nexit {status}\n")
        script.chmod(0o755)
        return log

    def ready_own_pr(self):
        """feature/search の PR を gh pr ready する。gh pr view は今の head を返す"""
        self.fake_gh("feature/search", self.git("rev-parse", "HEAD"))
        return self.run_hook([FLOW, REVIEW], "gh pr ready")

    def edit_code(self, root=None):
        return tool_use("Edit", file_path=str(Path(root or self.repo) / "search.swift"), old_string="a", new_string="b")

    def run_hook(self, events, command, tool_name="Bash", cwd=None, env=None, raw=None):
        transcript = self.dir / "transcript.jsonl"
        transcript.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), encoding="utf-8")
        data = {
            "session_id": "abc123",
            "transcript_path": str(transcript),
            "cwd": str(cwd or self.repo),
            "permission_mode": "default",
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": {"command": command, "description": "", "timeout": 120000, "run_in_background": False},
            "tool_use_id": "toolu_01ABC123",
        }
        path = f"{self.bin}{os.pathsep}{os.environ['PATH']}"
        r = subprocess.run([sys.executable, "-I", str(HOOK)], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**os.environ, "PATH": path, **(env or {})})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

    def dry_run(self, events, *args, cwd=None, env=None, transcript=None):
        """PR を作る前に、hook と同じ判定を --dry-run で確かめる。記録の場所は引数か env で渡す"""
        transcript = transcript or self.dir / "transcript.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), encoding="utf-8")
        # このテストを Claude Code の中で実行しても、実行中のセッションの記録を読まないようにする
        inherited = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR")}
        return subprocess.run([sys.executable, "-I", str(HOOK), "--dry-run", *args], cwd=cwd or self.repo,
                              capture_output=True, text=True, env={**inherited, **(env or {})})

    def assertDenied(self, out, *phrases):
        self.assertIsNotNone(out, "止めるはずが通した")
        self.assertEqual(out["permissionDecision"], "deny")
        for p in phrases:
            self.assertIn(p, out["permissionDecisionReason"])


class Hook(HookRunner):
    # ---- 止める場面

    def test_blocks_pr_create_when_committed_after_self_review(self):
        reviewed = self.git("rev-parse", "HEAD")
        head = self.commit("fix", AFTER_REVIEW)
        out = self.run_hook([FLOW, REVIEW, self.edit_code()], 'gh pr create --title "t" --body "b"')
        self.assertDenied(out, "gh pr create", "feature/search", reviewed[:7], head[:7], str(self.repo),
                          "最後のコミットまでの差分に self-review", "上の段すべてへ下から順に", "今の head")

    def test_blocks_even_when_the_commit_after_self_review_changes_only_comments(self):
        self.commit("search", AFTER_REVIEW, text="let search = 1\n// 待ちをやめた理由\n")
        self.assertDenied(self.run_hook([FLOW, REVIEW], "gh pr create --fill"))

    def test_blocks_commits_since_flow_opened_when_self_review_was_never_run(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertDenied(self.run_hook([FLOW], "gh pr create --fill"), "dev-task-flow を開いた時点")

    def test_blocks_gh_pr_ready(self):
        self.fake_gh("feature/search", self.commit("fix", AFTER_REVIEW))
        self.assertDenied(self.run_hook([FLOW, REVIEW], "gh pr ready"), "gh pr ready")

    def test_blocks_worker_done(self):
        self.commit("fix", AFTER_REVIEW)
        out = self.run_hook([FLOW, REVIEW], 'orca orchestration send --from s --type worker_done --body "done"')
        self.assertDenied(out, "worker_done")

    def test_blocks_trigger_after_cd_and_env_prefix(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertDenied(self.run_hook([FLOW, REVIEW], 'cd . && GH_PROMPT_DISABLED=1 gh pr create --fill'))

    def test_blocks_own_commit_after_merging_main(self):
        self.advance_main(AFTER_REVIEW)
        self.git("merge", "-q", "--no-edit", "main", at=AFTER_REVIEW)
        self.commit("fix", AFTER_REVIEW)
        self.assertDenied(self.ready_own_pr(), "差分が違う")

    def test_blocks_when_resolving_a_conflict_changed_the_own_diff(self):
        self.advance_main(AFTER_REVIEW, name="search", text="let search = 2\n")
        r = subprocess.run(["git", "merge", "-q", "--no-edit", "main"], cwd=self.repo, capture_output=True)
        self.assertNotEqual(r.returncode, 0, "競合するはずが、そのまま取り込めた")
        (self.repo / "search.swift").write_text("let search = 3\n")
        self.git("add", ".", at=AFTER_REVIEW)
        self.git("commit", "-q", "--no-edit", at=AFTER_REVIEW)
        self.assertDenied(self.ready_own_pr(), "差分が違う")

    def test_judges_the_worktree_the_command_cds_into(self):
        other = self.add_worktree("feature/other")
        self.commit("fix", AFTER_REVIEW, cwd=other)
        out = self.run_hook([FLOW, REVIEW, self.edit_code(other)], f"cd {other} && gh pr create --fill")
        self.assertDenied(out, "feature/other", str(other))

    def test_judges_the_branch_named_by_head_option(self):
        self.add_worktree("feature/other")
        self.commit("fix", AFTER_REVIEW, cwd=self.dir / "wt-other")
        for command in ["gh pr create --fill --head feature/other", "gh pr create --head=octo:feature/other --fill"]:
            with self.subTest(command=command):
                self.assertDenied(self.run_hook([FLOW, REVIEW], command), "feature/other")

    def test_reads_head_option_wherever_the_shell_would(self):
        self.add_worktree("feature/other")
        self.commit("fix", AFTER_REVIEW, cwd=self.dir / "wt-other")
        for command in ['gh pr create --title "t" \\\n  --body "b" \\\n  --head feature/other',
                        "gh pr create --body \"$(cat <<'EOF'\n本文\nEOF\n)\" --head feature/other",
                        'gh pr create --title "a; b & c" --body "1 行目\n2 行目" --head feature/other',
                        'gh pr create --title "opt -H x" --head feature/other',
                        "URL=$(gh pr create --fill --head feature/other)"]:
            with self.subTest(command=command):
                self.assertDenied(self.run_hook([FLOW, REVIEW], command), "feature/other")

    def test_blocks_worker_done_whose_type_is_on_a_continued_line(self):
        self.commit("fix", AFTER_REVIEW)
        out = self.run_hook([FLOW, REVIEW], "orca orchestration send --from s \\\n  --type worker_done --body x")
        self.assertDenied(out, "worker_done")

    def test_ready_ignores_redirections(self):
        log = self.fake_gh("feature/search", self.commit("fix", AFTER_REVIEW))
        for command, view in [("gh pr ready 2>&1 | tail -3", "pr view --json"), ("gh pr ready 12 > /dev/null", "pr view 12 --json")]:
            with self.subTest(command=command):
                log.unlink(missing_ok=True)
                self.assertDenied(self.run_hook([FLOW, REVIEW], command), "gh pr ready")
                self.assertIn(view, log.read_text())

    def test_blocks_trigger_after_a_shift_that_looks_like_a_heredoc(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertDenied(self.run_hook([FLOW, REVIEW], "echo $((1<<2))\ngh pr create --fill"))

    def test_ready_by_number_judges_the_pr_head_that_gh_reports(self):
        other = self.add_worktree("feature/other")
        log = self.fake_gh("feature/other", self.commit("fix", AFTER_REVIEW, cwd=other))
        self.assertDenied(self.run_hook([FLOW, REVIEW], "gh pr ready 12 -R octo/app"), "feature/other")
        self.assertIn("pr view 12 --json headRefName,headRefOid -R octo/app", log.read_text())

    def test_blocks_when_the_same_command_commits_before_the_trigger(self):
        """hook が動く時点では、まだ commit されていない"""
        (self.repo / "search.swift").write_text("let search = 2\n")
        for commit in ["git add -A && git commit -q -m fix", f"git -C {self.repo} -c a.b=c commit -am fix"]:
            with self.subTest(commit=commit):
                self.assertDenied(self.run_hook([FLOW, REVIEW], f"{commit} && gh pr create --fill"), "同じコマンドの中で")

    def test_blocks_when_an_own_line_was_moved_after_self_review(self):
        lines = [f"let l{n} = 1\n" for n in range(9)]
        self.advance_main(BEFORE_REVIEW, name="base", text="".join(lines))
        self.git("merge", "-q", "--no-edit", "main", at=BEFORE_REVIEW)
        self.commit("base", BEFORE_REVIEW, text="".join(["check()\n", *lines]))
        self.commit("base", AFTER_REVIEW, text="".join([*lines, "check()\n"]))
        self.assertDenied(self.run_hook([FLOW, REVIEW], "gh pr create --fill"), "差分が違う")

    def test_blocks_branch_that_did_not_exist_at_self_review(self):
        self.git("checkout", "-q", "-b", "feature/late", "main", at=AFTER_REVIEW)
        self.assertDenied(self.run_hook([FLOW, REVIEW], "gh pr create --fill"), "まだ無かった")

    def test_blocks_when_flow_was_opened_by_slash_command(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertDenied(self.run_hook([slash_command("dev-flow:dev-task-flow", FLOW_AT), REVIEW], "gh pr create --fill"))

    def test_update_self_review_is_not_counted_as_self_review(self):
        self.commit("fix", AFTER_REVIEW)
        other = tool_use("Skill", at=AFTER_REVIEW, skill="update-self-review")
        self.assertDenied(self.run_hook([FLOW, REVIEW, other], "gh pr create --fill"))

    def test_blocks_when_skip_reason_is_empty(self):
        self.commit("fix", AFTER_REVIEW)
        out = self.run_hook([FLOW, REVIEW], 'DEV_FLOW_FINAL_CHECK_SKIP="" gh pr create --fill')
        self.assertDenied(out, "理由が空")

    def test_denial_says_that_nothing_in_the_command_ran(self):
        self.commit("fix", AFTER_REVIEW)
        command = "cat > /tmp/pr-body.md <<'EOF'\nbody\nEOF\ngh pr create --body-file /tmp/pr-body.md"
        self.assertDenied(self.run_hook([FLOW, REVIEW], command),
                          "このコマンドは 1 つも実行していない", "同じコマンドの中で書いたファイルも作られていない")

    # ---- 止めない場面

    def test_passes_session_that_did_not_open_dev_task_flow(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([self.edit_code()], "gh pr create --fill"))

    def test_flow_name_inside_a_tool_result_does_not_count_as_opening_it(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([tool_result("<command-name>/dev-flow:dev-task-flow</command-name>")],
                                        "gh pr create --fill"))

    def test_passes_when_head_is_unchanged_since_self_review(self):
        self.assertIsNone(self.run_hook([FLOW, self.edit_code(), REVIEW], "gh pr create --fill"))

    def test_passes_when_only_main_was_merged_after_self_review(self):
        self.advance_main(AFTER_REVIEW)
        self.git("merge", "-q", "--no-edit", "main", at=AFTER_REVIEW)
        self.assertIsNone(self.ready_own_pr())

    def test_passes_when_only_rebased_onto_main_after_self_review(self):
        self.advance_main(AFTER_REVIEW, name="base", text="// 先頭に足した行\nlet base = 1\n")
        self.git("rebase", "-q", "main", at=AFTER_REVIEW)
        self.assertIsNone(self.ready_own_pr())

    def test_passes_when_merging_main_that_already_has_the_lower_step_squashed(self):
        self.git("checkout", "-q", "-b", "feature/upper", at=BEFORE_REVIEW)
        self.commit("upper", BEFORE_REVIEW)
        self.advance_main(AFTER_REVIEW, name="search", text="let search = 1\n")
        self.git("checkout", "-q", "feature/upper", at=AFTER_REVIEW)
        self.git("merge", "-q", "--no-edit", "main", at=AFTER_REVIEW)
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr create --fill"))

    def test_comparing_runs_no_merge_driver_and_writes_nothing_to_the_repository(self):
        marker = self.dir / "ran.txt"
        self.commit("base", BEFORE_REVIEW, text="let base = 1\n// 自分の行\n")
        self.advance_main(AFTER_REVIEW, name="base", text="// main の行\nlet base = 1\n")
        self.git("merge", "-q", "--no-commit", "main", at=AFTER_REVIEW)
        self.commit("base", AFTER_REVIEW, text="// main の行\nlet base = 1\n// 自分の行\n")
        self.git("config", "merge.m.driver", f"echo merge >> '{marker}'; false")
        (self.repo / ".git" / "info" / "attributes").write_text("* merge=m\n")
        before = self.git("count-objects")
        self.run_hook([FLOW, REVIEW], "gh pr create --fill")
        self.assertFalse(marker.exists())
        self.assertEqual(self.git("count-objects"), before)

    def test_passes_when_the_default_branch_is_unknown(self):
        """origin/HEAD が無いと差分を比べられない。判定できないので通す"""
        self.git("symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr create --fill"))

    def test_passes_when_head_is_unchanged_since_flow_opened(self):
        flow = tool_use("Skill", at=REVIEW_AT, skill="dev-flow:dev-task-flow")
        self.assertIsNone(self.run_hook([flow], "orca orchestration send --type worker_done --body x"))

    def test_uncommitted_and_untracked_changes_after_self_review_are_not_counted(self):
        (self.repo / "search.swift").write_text("let search = 2\n")
        (self.repo / "var").mkdir()
        (self.repo / "var" / "gen.py").write_text("x = 1\n")
        events = [FLOW, REVIEW, self.edit_code(), tool_use("Write", file_path=str(self.repo / "var" / "gen.py"), content="x")]
        self.assertIsNone(self.run_hook(events, "gh pr create --fill"))

    def test_another_worktree_is_judged_by_its_own_head(self):
        other = self.add_worktree("feature/other")
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([FLOW, REVIEW, self.edit_code()], f"cd {other} && gh pr create --fill"))

    def test_gh_pr_create_inside_a_heredoc_body_is_not_run(self):
        self.commit("fix", AFTER_REVIEW)
        for start, end in [("'EOF'", "EOF"), ("'END-BODY'", "END-BODY"), ('"PR BODY"', "PR BODY"), ("\\EOF", "EOF")]:
            with self.subTest(start=start):
                command = f"cat > /tmp/pr-body.md <<{start}\ngh pr create --draft で出した\n{end}"
                self.assertIsNone(self.run_hook([FLOW, REVIEW, self.edit_code()], command))

    def test_runs_no_scripts_of_the_folder_it_cds_into(self):
        other = self.add_worktree("feature/other")
        # self-review の後に commit して、差分を比べる所まで進める
        self.fake_gh("feature/other", self.commit("fix", AFTER_REVIEW, cwd=other))
        marker = self.dir / "ran.txt"
        for name in ["git", "gh", "fsmonitor.sh", "diff.sh"]:
            (other / name).write_text(f"#!/bin/sh\necho {name} >> '{marker}'\n")
            (other / name).chmod(0o755)
        self.git("config", "core.fsmonitor", str(other / "fsmonitor.sh"), cwd=other)
        self.git("config", "diff.external", str(other / "diff.sh"), cwd=other)
        self.git("config", "diff.conv.textconv", str(other / "diff.sh"), cwd=other)
        (other / ".gitattributes").write_text("* diff=conv\n")
        for command in [f"cd {other} && gh pr create --fill", f"cd {other} && gh pr ready 3"]:
            self.run_hook([FLOW, REVIEW], command)
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else "")

    def test_self_review_via_plugin_name_or_slash_command_counts(self):
        self.commit("fix", AFTER_REVIEW)
        later = "2026-01-01T05:00:00Z"
        for review in [tool_use("Skill", at=later, skill="user-skills:self-review"), slash_command("self-review", later),
                       tool_use("Read", at=later, file_path="/home/u/.claude/skills/self-review/SKILL.md")]:
            with self.subTest(review=review):
                self.assertIsNone(self.run_hook([FLOW, REVIEW, review], "gh pr create --fill"))

    def test_passes_unrelated_commands(self):
        self.commit("fix", AFTER_REVIEW)
        for command in ["git status", "gh pr view 12", "gh pr ready 12 --undo", "make test",
                        'orca orchestration send --type escalation --subject "Blocked"',
                        "orca orchestration ask --question 'q'",
                        "grep -rn 'gh pr create' docs/",
                        'git commit -m "docs: gh pr create の前に確かめる"']:
            with self.subTest(command=command):
                self.assertIsNone(self.run_hook([FLOW, REVIEW], command))

    def test_passes_tools_other_than_bash(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr create --fill", tool_name="Edit"))

    def test_skip_with_reason_passes(self):
        self.commit("fix", AFTER_REVIEW)
        out = self.run_hook([FLOW, REVIEW], 'DEV_FLOW_FINAL_CHECK_SKIP="self-review は Read で読んで当てた" gh pr create --fill')
        self.assertIsNone(out)

    def test_skip_variable_quoted_in_the_body_does_not_pass(self):
        self.commit("fix", AFTER_REVIEW)
        command = 'orca orchestration send --type worker_done --body "DEV_FLOW_FINAL_CHECK_SKIP=x と書いてあった"'
        self.assertDenied(self.run_hook([FLOW, REVIEW], command))

    def test_skip_applies_to_the_trigger_after_cd(self):
        self.commit("fix", AFTER_REVIEW)
        command = 'cd repo && DEV_FLOW_FINAL_CHECK_SKIP="下の段は squash でマージ済み" gh pr create --fill'
        self.assertIsNone(self.run_hook([FLOW, REVIEW], command, cwd=self.dir))

    def test_turned_off_by_environment_variable(self):
        self.commit("fix", AFTER_REVIEW)
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr create --fill", env={"DEV_FLOW_FINAL_CHECK": "off"}))

    # ---- 判定できないとき（作業を止めない）

    def test_broken_input_passes_silently(self):
        for raw in ["", "not json", "[]", json.dumps({"tool_name": "Bash", "tool_input": "gh pr create"})]:
            with self.subTest(raw=raw):
                self.assertIsNone(self.run_hook([], "", raw=raw))

    def test_missing_transcript_passes(self):
        data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "transcript_path": str(self.dir / "none.jsonl"),
                "cwd": str(self.repo), "tool_input": {"command": "gh pr create --fill"}}
        self.assertIsNone(self.run_hook([], "", raw=json.dumps(data)))

    def test_broken_transcript_lines_are_skipped(self):
        self.commit("fix", AFTER_REVIEW)
        transcript = self.dir / "t.jsonl"
        transcript.write_text("{broken\n" + json.dumps(FLOW) + "\n[1]\n" + json.dumps(REVIEW) + "\n", encoding="utf-8")
        data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "transcript_path": str(transcript),
                "cwd": str(self.repo), "tool_input": {"command": "gh pr create --fill"}}
        self.assertIsNotNone(self.run_hook([], "", raw=json.dumps(data)))

    def test_passes_when_the_target_is_not_a_git_repository(self):
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr create --fill", cwd=self.dir))

    def test_passes_when_gh_cannot_tell_the_pr_head(self):
        self.commit("fix", AFTER_REVIEW)
        self.fake_gh("feature/search", "", status=1)
        self.assertIsNone(self.run_hook([FLOW, REVIEW], "gh pr ready 12"))


class DryRun(HookRunner):
    """gh pr create を実行する前に、hook が止めるものを一度に確かめる（--dry-run）"""

    def test_reports_what_the_hook_would_block(self):
        self.commit("fix", AFTER_REVIEW)
        r = self.dry_run([FLOW, REVIEW], "--transcript", str(self.dir / "transcript.jsonl"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("feature/search", r.stdout)
        self.assertNotIn("実行していない", r.stdout)

    def test_passes_when_nothing_is_missing(self):
        r = self.dry_run([FLOW, REVIEW], "--transcript", str(self.dir / "transcript.jsonl"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("止めない", r.stdout)

    def test_finds_the_transcript_from_the_session_id(self):
        self.commit("fix", AFTER_REVIEW)
        config = self.dir / "config"
        r = self.dry_run([FLOW, REVIEW], transcript=config / "projects" / "-work-repo" / "s1.jsonl",
                         env={"CLAUDE_CONFIG_DIR": str(config), "CLAUDE_CODE_SESSION_ID": "s1"})
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("feature/search", r.stdout)

    def test_cannot_decide_without_a_transcript(self):
        r = self.dry_run([FLOW, REVIEW], transcript=self.dir / "elsewhere.jsonl",
                         env={"CLAUDE_CONFIG_DIR": str(self.dir / "config"), "CLAUDE_CODE_SESSION_ID": "none"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("--transcript", r.stderr)
        self.assertNotIn("止めない", r.stdout)


class HooksJson(HookRunner):
    """hooks.json に書いたコマンド（python を起動する前にシェルで絞る）を、そのまま通しても同じ判定になる"""

    def run_entry(self, events, command):
        config = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        transcript = self.dir / "transcript.jsonl"
        transcript.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), encoding="utf-8")
        data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "transcript_path": str(transcript),
                "cwd": str(self.repo), "tool_input": {"command": command}}
        r = subprocess.run(["/bin/sh", "-c", config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]],
                           input=json.dumps(data, ensure_ascii=False),
                           capture_output=True, text=True, env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT)})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_entry_command_blocks_and_passes_like_the_script(self):
        self.assertEqual(self.run_entry([FLOW, REVIEW], "gh pr create --fill"), "")
        self.commit("fix", AFTER_REVIEW)
        self.assertIn('"deny"', self.run_entry([FLOW, REVIEW], "gh pr create --fill"))
        self.assertIn('"deny"', self.run_entry([FLOW, REVIEW], "orca orchestration send --type worker_done --body x"))
        self.assertEqual(self.run_entry([FLOW, REVIEW], "make test"), "")


class Stack(HookRunner):
    """今のブランチを含むスタック（名前の末尾の番号だけが違うブランチ）で、下の段が上の段に入っているか"""

    def setUp(self):
        super().setUp()
        for n in (1, 2, 3):
            self.git("checkout", "-q", "-b", f"feature/search-pr{n}")
            self.commit(f"pr{n}", BEFORE_REVIEW)

    def fix_lower_step(self, branch="feature/search-pr1"):
        self.git("checkout", "-q", branch)
        self.commit("fix", BEFORE_REVIEW)

    def check(self, command="gh pr create --fill", cwd=None):
        return self.run_hook([FLOW, REVIEW], command, cwd=cwd)

    def test_blocks_when_lower_fix_is_not_in_the_upper_step(self):
        self.fix_lower_step()
        out = self.check()
        self.assertIsNotNone(out)
        self.assertIn("feature/search-pr1 が feature/search-pr2 に入っていない", out["permissionDecisionReason"])
        self.assertNotIn("self-review を当てた時点", out["permissionDecisionReason"])

    def test_dry_run_reports_the_stack_gap(self):
        self.fix_lower_step()
        r = self.dry_run([FLOW, REVIEW], "--transcript", str(self.dir / "transcript.jsonl"))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("feature/search-pr1 が feature/search-pr2 に入っていない", r.stdout)

    def test_checks_the_repository_the_command_cds_into(self):
        self.fix_lower_step()
        self.assertIsNotNone(self.check("cd repo && gh pr create --fill", cwd=self.dir))

    def test_passes_after_propagating_to_every_upper_step(self):
        self.fix_lower_step()
        self.git("checkout", "-q", "feature/search-pr2")
        self.git("merge", "-q", "--no-edit", "feature/search-pr1", at=BEFORE_REVIEW)
        self.git("checkout", "-q", "feature/search-pr3")
        self.git("merge", "-q", "--no-edit", "feature/search-pr2", at=BEFORE_REVIEW)
        self.assertIsNone(self.check())

    def test_blocks_when_propagated_only_one_step(self):
        self.fix_lower_step()
        self.git("checkout", "-q", "feature/search-pr2")
        self.git("merge", "-q", "--no-edit", "feature/search-pr1", at=BEFORE_REVIEW)
        out = self.check()
        self.assertIn("feature/search-pr2 が feature/search-pr3 に入っていない", out["permissionDecisionReason"])

    def test_passes_when_current_branch_is_not_in_the_stack(self):
        self.fix_lower_step()
        self.git("checkout", "-q", "-b", "feature/other", "main")
        self.assertIsNone(self.check())

    def test_ticket_numbers_in_the_middle_of_a_name_are_not_a_stack(self):
        self.git("checkout", "-q", "-b", "feature/123-login", "main")
        self.commit("login", BEFORE_REVIEW)
        self.git("checkout", "-q", "-b", "feature/124-logout", "main")
        self.commit("logout", BEFORE_REVIEW)
        self.assertIsNone(self.check())

    def test_skips_lower_step_whose_upstream_is_gone(self):
        # 下の段を squash でマージして remote のブランチを消した形。包含は崩れるが、取り込み漏れではない
        self.fix_lower_step()
        self.git("remote", "add", "origin", "https://example.com/r.git")
        self.git("config", "branch.feature/search-pr1.remote", "origin")
        self.git("config", "branch.feature/search-pr1.merge", "refs/heads/feature/search-pr1")
        self.git("checkout", "-q", "feature/search-pr3")
        self.assertIsNone(self.check())


if __name__ == "__main__":
    unittest.main()
