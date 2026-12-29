#!/usr/bin/env python3
"""dev-task-flow の「最後の差分の確かめ」を、PR の作成・ready・完了の報告の直前に確かめる PreToolUse hook。

dev-task-flow を開いたセッションで、次のどれかのコマンドを実行する直前にだけ判定する。
  gh pr create / gh pr ready（--undo を除く）/ orca orchestration send --type worker_done
止めるのは、最後に self-review を当てた時点（まだ当てていなければ dev-task-flow を開いた時点）のブランチから PR の head
までに、既定のブランチ（origin/HEAD）の取り込みと rebase のほかの変更が入ったときと、そのブランチを含む
スタック（名前の末尾の番号だけが違うブランチ）で、下の段が隣の上の段に入っていないとき。
対象の repo とブランチは、コマンドの cd・--head・PR 番号・-R から決める。

Stop hook にしなかった理由: ワーカーは裏の処理を待つたびにターンを終えるので、Stop で判定すると
ターンの終わりのほとんどで止め、そのたびに self-review を当て直させることになる（記録に当てて数えた）。

--dry-run を付けて直接実行すると、gh pr create の直前と同じ判定を、何も止めずに出す。
  python3 final_diff_check.py --dry-run [--transcript <記録のパス>]
"""
import json
import os
import re
import shlex
import subprocess
import sys
from collections import namedtuple
import tempfile
from datetime import datetime
from pathlib import Path

SKIP_ENV = "DEV_FLOW_FINAL_CHECK_SKIP"
OFF_ENV = "DEV_FLOW_FINAL_CHECK"

# コマンドの位置（行頭か ; & | ( の後ろ、頭の VAR=value は飛ばす）にあるときだけ数える。
# grep や echo の引数、コミットメッセージの中に同じ文字列があるだけでは止めない
_CMD_START = r"(?:^|[;&|(\n])\s*(?P<env>(?:\w+=(?:\"[^\"]*\"|'[^']*'|\S*)\s+)*)"
# コマンドの引数の終わりまで。引用符の中の ; & | と改行は引数の一部で、引用符の外の ) とリダイレクトで終わる
_ARGS = r"\b(?P<args>(?:\"(?:\\.|[^\"\\])*\"|'[^']*'|\\.|(?!\d*[<>])[^;&|\n)\"'\\])*)"
_PR_CREATE = re.compile(_CMD_START + r"gh\s+pr\s+create" + _ARGS)
_PR_READY = re.compile(_CMD_START + r"gh\s+pr\s+ready" + _ARGS)
_ORCA_SEND = re.compile(_CMD_START + r"orca\s+orchestration\s+send" + _ARGS)
_GIT_COMMIT = re.compile(_CMD_START + r"git\s+(?:-[cC]\s+\S+\s+)*commit\b")
_SKIP = re.compile(SKIP_ENV + r"=(?:\"(?P<dq>[^\"]*)\"|'(?P<sq>[^']*)'|(?P<bare>[^\s;&|]*))")
_HEREDOC = re.compile(r"(?<!<)<<-?(?!<)\s*(?:\"([^\"\n]+)\"|'([^'\n]+)'|\\?([A-Za-z_][\w.-]*))")
_CD = re.compile(r"(?:^|[;&|(\n])\s*cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&|)]+)")

_SLASH_COMMAND = re.compile(r"<command-name>/(?:[\w-]+:)?([\w-]+)</command-name>")
_SKILL_FILE = re.compile(r"skills/([\w-]+)/SKILL\.md$")
_STACK_BRANCH = re.compile(r"^(?P<base>.+?(?:pr|/|-|_))(?P<n>\d+)$")

GIT_TIMEOUT_SEC = 5
GH_TIMEOUT_SEC = 10

# what はコマンドの名前、env は頭の VAR=value の並び、args はコマンドの引数の並び、before はそれより前に実行する部分
Trigger = namedtuple("Trigger", "what env args before")


def without_heredoc_bodies(command):
    """ヒアドキュメントの本文を除いたコマンド。PR の本文に書いた gh pr create は実行ではないため"""
    kept, ends = [], []
    for line in command.split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        kept.append(line)
        ends.extend(m.group(m.lastindex) for m in _HEREDOC.finditer(line))
    return "\n".join(kept)


def _option(args, *names):
    for i, t in enumerate(args):
        for name in names:
            if t == name and i + 1 < len(args):
                return args[i + 1]
            if t.startswith(name + "="):
                return t[len(name) + 1:]
    return None


def trigger(command):
    """止める判定をするコマンドなら Trigger を返す。そうでなければ None"""
    command = without_heredoc_bodies(command).replace("\\\n", " ")
    m = _PR_CREATE.search(command)
    if m:
        return Trigger("gh pr create", m.group("env"), shlex.split(m.group("args")), command[:m.start()])
    m = _PR_READY.search(command)
    if m and "--undo" not in shlex.split(m.group("args")):
        return Trigger("gh pr ready", m.group("env"), shlex.split(m.group("args")), command[:m.start()])
    m = _ORCA_SEND.search(command)
    if m and _option(shlex.split(m.group("args")), "--type") == "worker_done":
        return Trigger("worker_done", m.group("env"), [], command[:m.start()])
    return None


def skip_reason(env_prefix):
    """引き金のコマンドの頭に付けた抜け道の理由。変数が無ければ None、あっても理由が空なら ""。
    コマンド全体からは探さない。報告の本文に拒否の文を引用しただけで通らないようにするため"""
    m = _SKIP.search(env_prefix)
    if not m:
        return None
    return (m.group("dq") or m.group("sq") or m.group("bare") or "").strip()


def _skill_of(name, inp):
    """Skill ツールで開いたスキル、または SKILL.md を Read で読んだスキルの名前（プラグインの接頭辞を外す）"""
    if name == "Skill":
        return str(inp.get("skill", "")).split(":")[-1]
    if name == "Read":
        m = _SKILL_FILE.search(str(inp.get("file_path", "")))
        return m.group(1) if m else ""
    return ""


def _user_slash_commands(message):
    """利用者が打ったスラッシュコマンドの名前。ツールの結果に出た同じ文字列は数えない"""
    content = message.get("content")
    if isinstance(content, str):
        texts = [content]
    elif isinstance(content, list) and not any(isinstance(x, dict) and x.get("type") == "tool_result" for x in content):
        texts = [str(x.get("text", "")) for x in content if isinstance(x, dict) and x.get("type") == "text"]
    else:
        texts = []
    return [m.group(1) for t in texts for m in _SLASH_COMMAND.finditer(t)]


def _skills_opened(d):
    """記録の 1 行で開いたスキルの名前。利用者のスラッシュコマンドと、Skill ツール・SKILL.md の Read"""
    message = d.get("message") if isinstance(d.get("message"), dict) else {}
    if d.get("type") == "user":
        return _user_slash_commands(message)
    if d.get("type") != "assistant":
        return []
    return [_skill_of(x.get("name"), x.get("input") if isinstance(x.get("input"), dict) else {})
            for x in message.get("content") or [] if isinstance(x, dict) and x.get("type") == "tool_use"]


def read_history(transcript_path):
    """記録を頭から読み、(dev-task-flow を最初に開いた時刻, 最後に self-review を当てた時刻) を UNIX 時刻で返す。
    無ければ None"""
    flow_at, review_at = None, None
    with open(transcript_path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
                at = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
            skills = _skills_opened(d)
            if "dev-task-flow" in skills and flow_at is None:
                flow_at = at
            if "self-review" in skills:
                review_at = at
    return flow_at, review_at


def _git(repo, *args):
    # repo はコマンドの cd 先で、その設定の core.fsmonitor はそのフォルダのスクリプトになりうる。
    # 今の呼び出しはどれも動かさないが、作業ツリーを見るコマンドを足すと動くので、ここで切っておく
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=repo, capture_output=True, text=True,
                          timeout=GIT_TIMEOUT_SEC)


def _git_out(repo, *args):
    r = _git(repo, *args)
    r.check_returncode()
    return r.stdout.strip()


def target_repo(before, cwd):
    """引き金のコマンドを実行する場所。前にある cd を順に当てる"""
    path = cwd
    for m in _CD.finditer(before):
        path = os.path.join(path, os.path.expanduser(m.group(1).strip("\"'")))
    return os.path.normpath(path)


def _ref(branch):
    return "HEAD" if branch == "HEAD" else f"refs/heads/{branch}"


def _head_of_existing_pr(args, repo):
    """gh pr ready の引数（PR の番号・URL・ブランチと -R）が指す PR の head を、gh pr view で読む"""
    values = {i + 1 for i, t in enumerate(args) if t in ("-R", "--repo")}
    selector = [t for i, t in enumerate(args) if not t.startswith("-") and i not in values][:1]
    repo_option = _option(args, "-R", "--repo")
    view = ["gh", "pr", "view", *selector, "--json", "headRefName,headRefOid", *(["-R", repo_option] if repo_option else [])]
    pr = json.loads(subprocess.run(view, cwd=repo, capture_output=True, text=True, timeout=GH_TIMEOUT_SEC, check=True).stdout)
    return pr["headRefName"], pr["headRefOid"]


def pr_head(found, repo):
    """PR の head の (ブランチ, commit)。gh pr ready は PR を gh に聞き、ほかは手元のブランチを読む"""
    if found.what == "gh pr ready":
        return _head_of_existing_pr(found.args, repo)
    named = _option(found.args, "--head", "-H")
    branch = named.split(":")[-1] if named else _git_out(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return branch, _git_out(repo, "rev-parse", "--verify", _ref(branch))


def commit_at(repo, branch, at):
    """at の時点で branch が指していた commit。その時点にブランチがまだ無かったなら None"""
    for row in _git_out(repo, "log", "-g", "--format=%H %gd", "--date=unix", _ref(branch)).splitlines():
        oid, selector = row.split(" ", 1)
        if int(selector[selector.rindex("{") + 1:-1]) <= at:
            return oid
    return None


def only_main_came_in(repo, then, head):
    """then から head までに入ったのが、既定のブランチの変更だけ（取り込みか rebase）か

    then に、head が分かれた所までの既定のブランチを機械で取り込み、できた中身が head と同じかで見る。
    競合したら、人が解いた所があるので違うとみなす。commit が同じかで比べると、PR を Ready にする前の取り込みのたびに
    止まる。patch-id で比べると、行の位置を見ないので、自分の行を別の場所へ動かした commit を見逃す。
    空の一時 repo から object だけを借りて計算するのは、対象の repo の設定にある merge driver や filter を動かさず、
    対象の repo に object を書かないため。origin/HEAD が無いと例外になり、判定できないので通す
    """
    main_in_head = _git_out(repo, "merge-base", "refs/remotes/origin/HEAD", head)
    objects = os.path.abspath(os.path.join(repo, _git_out(repo, "rev-parse", "--git-path", "objects")))
    with tempfile.TemporaryDirectory() as scratch:
        _git_out(scratch, "init", "-q")
        merged = subprocess.run(["git", "merge-tree", "--write-tree", then, main_in_head], cwd=scratch, capture_output=True,
                                text=True, timeout=GIT_TIMEOUT_SEC,
                                env={**os.environ, "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects})
    if merged.returncode == 1:
        return False
    merged.check_returncode()
    return merged.stdout.strip() == _git_out(repo, "rev-parse", f"{head}^{{tree}}")


def stack_gaps(repo, branch):
    """branch を含むスタックで、下の段が隣の上の段に入っていない (下の段, 上の段) の組を返す。

    スタックは、名前の末尾の番号だけが違うローカルブランチ（feature/x-pr1, feature/x-pr2 や stack/1, stack/2）の連番の組。
    branch を含む組に限るのは、ほかの worktree のブランチ（別のワーカーのスタック）も for-each-ref に出るため。
    upstream が消えた段（[gone]。マージして remote のブランチを消したもの）は、squash で包含が崩れるので見ない。
    """
    cm = _STACK_BRANCH.match(branch)
    if not cm:
        return []
    steps = {}
    for row in _git_out(repo, "for-each-ref", "--format=%(refname:short)\t%(upstream:track)", "refs/heads/").splitlines():
        name, _, track = row.partition("\t")
        m = _STACK_BRANCH.match(name)
        if m and m.group("base") == cm.group("base"):
            steps[int(m.group("n"))] = (name, "gone" in track)
    gaps = []
    for n in sorted(steps):
        if n + 1 not in steps:
            continue
        (lower, lower_gone), (upper, _) = steps[n], steps[n + 1]
        if not lower_gone and _git(repo, "merge-base", "--is-ancestor", lower, upper).returncode == 1:
            gaps.append((lower, upper))
    return gaps


def deny_reason(what, repo, moved, gaps):
    found = [f"{moved}（{repo}）"] if moved else []
    found += [f"スタックの {lower} が {upper} に入っていない（{repo}）" for lower, upper in gaps]
    return "\n".join([
        f"dev-task-flow の最後の差分の確かめ（{what} の前）: " + "。".join(found) + "。",
        "次にすること:",
        "1. 最後のコミットまでの差分に self-review を当て、指摘を直す。PR が複数なら PR ごとに当てる",
        "2. スタックは、直した段より上の段すべてへ下から順に伝える（merge か restack）。"
        "隣り合う段ごとに `git merge-base --is-ancestor <下の段> <上の段>` が成功することと、各段のテストが通ることを確かめる",
        "3. PR の本文や報告に書く動作確認・QA の結果が、今の head に対するものかを見直す。前の head の結果なら、そう書くか、やり直す",
        f"この判定が誤っているとき（self-review を Skill ツール以外で当てた、下の段が squash でマージ済み、など）だけ、"
        f"コマンドの頭に {SKIP_ENV}=\"<理由>\" を付けて実行し直す。理由は空にしない",
    ])


def head_moved(repo, branch, head, flow_at, review_at):
    """PR の head の差分が、self-review を当てた時点（まだなら dev-task-flow を開いた時点）の差分と違えば、その説明"""
    since = review_at if review_at is not None else flow_at
    then = commit_at(repo, branch, since)
    if then is not None and (then == head or only_main_came_in(repo, then, head)):
        return None
    when = "self-review を当てた" if review_at is not None else "self-review をまだ当てていない。dev-task-flow を開いた"
    stamp = datetime.fromtimestamp(since).astimezone().strftime("%m-%d %H:%M")
    if then is None:
        return f"{when}時点（{stamp}）に {branch} はまだ無かった。PR の head は {head[:7]}"
    return (f"{when}時点（{stamp}）の {branch}（{then[:7]}）と PR の head（{head[:7]}）とで、"
            "既定のブランチから分かれた後の差分が違う")


def decide(data):
    """hook の入力から、止める理由を返す。止めないときは None"""
    if os.environ.get(OFF_ENV, "").lower() in ("0", "off", "false"):
        return None
    if data.get("tool_name") != "Bash":
        return None
    found = trigger(str((data.get("tool_input") or {}).get("command", "")))
    if not found:
        return None
    reason = skip_reason(found.env)
    if reason:
        return None
    path = data.get("transcript_path")
    if not path or not Path(path).is_file():
        return None
    flow_at, review_at = read_history(path)
    if flow_at is None:
        return None
    repo = target_repo(found.before, data.get("cwd") or ".")
    branch, head = pr_head(found, repo)
    if _GIT_COMMIT.search(found.before):
        moved = f"同じコマンドの中で、{found.what} の前に git commit する。その commit に self-review を当てていない"
    else:
        moved = head_moved(repo, branch, head, flow_at, review_at)
    gaps = stack_gaps(repo, branch)
    if not (moved or gaps):
        return None
    text = deny_reason(found.what, repo, moved, gaps)
    if reason == "":
        text += f"\n（{SKIP_ENV} の理由が空だったので通さなかった）"
    return text


def find_transcript(args):
    """dry-run で読む記録。--transcript で渡すか、Claude Code が Bash に渡すセッションの ID から探す"""
    if "--transcript" in args:
        i = args.index("--transcript") + 1
        return Path(args[i]) if i < len(args) and Path(args[i]).is_file() else None
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        return None
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return next(iter(sorted((config / "projects").glob(f"*/{session}.jsonl"))), None)


def dry_run(args):
    """hook と同じ判定を出す。終了コードは 0 が止めない、1 が止める、2 が判定できない。
    判定できないときに hook は通すが、dry-run では通るとは言わない。記録の探し方が hook と違い、通ると言うと誤るため"""
    path = find_transcript(args)
    if not path:
        print("final_diff_check --dry-run: 記録が見つからないので判定できない。--transcript <記録のパス> で渡す", file=sys.stderr)
        return 2
    try:
        reason = decide({"tool_name": "Bash", "tool_input": {"command": "gh pr create"},
                         "transcript_path": str(path), "cwd": os.getcwd()})
    except Exception as e:
        print(f"final_diff_check --dry-run: 判定できなかった（{e!r}）", file=sys.stderr)
        return 2
    if reason:
        print(reason)
        return 1
    print("dev-task-flow の最後の差分の確かめ: gh pr create・gh pr ready・worker_done を止めない")
    return 0


def main():
    if "--dry-run" in sys.argv[1:]:
        sys.exit(dry_run(sys.argv[1:]))
    # 判定できないとき（入力が読めない、記録が無い、git が固まった、想定しない形）は、作業を止めずに通す
    try:
        reason = decide(json.load(sys.stdin))
    except Exception as e:
        print(f"final_diff_check: 判定できなかったので通した（{e!r}）", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "このコマンドは 1 つも実行していない（同じコマンドの中で書いたファイルも作られていない）。\n" + reason,
        }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
