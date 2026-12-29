# dev-flow

実装を伴う開発タスク（機能開発・仕様実装・改善・リファクタリング）を、短い依頼から
最終報告まで個別指示なしで進めるための実行フローをまとめたプラグイン。

## 何が入っているか

- `skills/dev-task-flow/` — 規模判定 → 目標探索 → 委譲と設計相談 → 実装 → 検証 →
  self-review と PR → 最終報告、の順序と規模ごとに実行する手順だけを持つスキル。
  各手順の中身は下の依存スキルに任せ、このスキルには複製しない。
- `hooks/` — 最後の差分の確かめを機械で行う PreToolUse hook（Claude Code だけ。Codex には効かない）。
  受け入れテストは `tests/`（`python3 -m unittest discover -s plugins/dev-flow/tests`）。

## hook（最後の差分の確かめ）

dev-task-flow を開いたセッションで、PR の作成・ready・完了の報告のコマンドを実行する直前にだけ判定し、
足りないものがあればそのコマンドを拒否して、次にすることを返す。

| 場面 | 判定 |
| --- | --- |
| `gh pr create`・`gh pr ready`・`orca orchestration send --type worker_done` の直前で、最後に self-review を当てた時点（まだ当てていなければ dev-task-flow を開いた時点）のブランチから PR の head までに、既定のブランチ（`origin/HEAD`）の取り込みと rebase のほかの変更が入った。コメントや空白だけの commit、行を動かしただけの commit、競合を解いた取り込みも含む | 止める |
| 同じコマンドの中で、上の 3 つより前に `git commit` する（その commit に self-review を当てていない） | 止める |
| 同じ直前で、self-review を当てた時点にまだ無かったブランチ | 止める |
| 同じ直前で、PR の head のブランチを含むスタック（`feature/x-pr1`・`feature/x-pr2` や `stack/1`・`stack/2` のように末尾の番号だけが違うブランチ）の下の段が、隣の上の段に入っていない | 止める |
| dev-task-flow を開いていないセッション | 止めない |
| self-review を当てた時点から commit していないか、競合の無い main の取り込みと main への rebase だけをした。commit していない変更と、git の管理外のファイル（PR に入らない）は見ない | 止めない |
| 上の 3 つ以外のコマンド（`gh pr view`・`gh pr ready --undo`・worker_done 以外の `orca orchestration send`、`grep` やコミットメッセージ、ヒアドキュメントの本文の中に同じ文字列があるだけのもの）と、Bash 以外のツール | 止めない |
| 判定できない（入力や記録が読めない、`python3` が無い、対象のフォルダが git の repo でない、gh が PR の head を返さない、`origin/HEAD` が無い、git が 5 秒で返らない） | 止めない |

- 止めたときは、そのコマンドを 1 つも実行していない（同じコマンドの中で書いたファイルも作られていない）。拒否の文の最初にそう書く
- self-review は、Skill ツールでの起動（`self-review`・`<プラグイン>:self-review`）、`/self-review`、`skills/self-review/SKILL.md` の Read を数える
- 誤って止めたとき: コマンドの頭に `DEV_FLOW_FINAL_CHECK_SKIP="<理由>"` を付けて実行し直すと通る（理由が空なら通さない）
- 対象の repo と PR の head は、コマンドから決める。repo は前にある `cd` を当てたフォルダ（無ければ hook の cwd）。
  head は、`gh pr create` なら `--head`（無ければ checkout しているブランチ）、`gh pr ready` なら `gh pr view [<番号>] [-R <repo>]` が返すもの、worker_done なら checkout しているブランチ
- 1 つのコマンドに引き金が 2 つ以上あるときは、最初の 1 つだけを判定する。`cd "$DIR"` や `gh pr ready "$PR"` のように変数で渡した先は読めないので、判定できずに通す
- 対象のフォルダで実行するのは、git と gh の読み取り（`rev-parse`・`log -g`・`for-each-ref`・`merge-base`・`gh pr view`）だけ。そのフォルダのスクリプトは実行しない
- self-review を当てた時点のブランチの commit は、記録の時刻でブランチの reflog を引いて求める。main の取り込みだけかは、その commit に main を `git merge-tree` で取り込んだ中身が今の head と同じかで見る。計算は一時 repo で行い、対象の repo には書かず、その設定の merge driver なども動かさない。拒否の文には、その時点と今の commit を出す
- hook そのものを止めたいとき: settings の `env` に `"DEV_FLOW_FINAL_CHECK": "off"` を書く（全部のセッションで止まる）

### PR を作る前に確かめる（dry-run）

同じ `gh pr create` に別の hook（PR 前レビューや証跡の検査など）も掛かっていると、Claude Code は拒否の理由を
1 つしか返さないことがある。拒否されてから直すと hook ごとに PR の作成をやり直すことになるので、作る前に確かめる。

```
python3 <プラグインのディレクトリ>/hooks/final_diff_check.py --dry-run [--transcript <記録のパス>]
```

- 実行したディレクトリについて、hook と同じ判定（self-review とスタック）を出す。何も止めない
- 記録は、`--transcript` が無ければ、Claude Code が Bash に渡す `CLAUDE_CODE_SESSION_ID` から
  `~/.claude/projects/*/<ID>.jsonl`（`CLAUDE_CONFIG_DIR` があればその下）を探す
- 終了コード: 0 は止めない、1 は止める（理由と次にすることを出す）、2 は判定できない（記録が見つからないなど）。
  hook は判定できないと通すが、dry-run の 2 は通るという意味ではない

### ほかのセッションへの影響

プラグインの hook は、プラグインを有効にした全部のセッション（サブエージェントを含む）で動く。

- dev-task-flow を開いていないセッションでは止めない。Bash を実行するたびに hook のシェルが 1 回動く。
  入力に `gh pr` か `orchestration send` が無ければ python を起動せずに終わる（手元の macOS で中央値 13 ms）。
  該当するコマンドでは記録を頭から読む（50 MB の記録で約 0.5 秒）
- dev-task-flow を開いたセッションでは、ほかのスキル（pr-creator など）から `gh pr create` を実行する場合も同じ判定で止める
- 同じコマンドに別の PreToolUse hook（review-checklist など）があるときは、どれか 1 つが拒否すればコマンドは実行されない
- サブエージェントが commit した変更も、ブランチの head が変わるので数える

## 依存するスキル

dev-task-flow はパスではなくスキル名で次のスキルを参照する。このプラグインには含まないので、
別途入れておく。

| スキル | 置き場所 |
| --- | --- |
| goal-exploration（`cases.md` の回帰ケースを含む） | 個人スキル（このマーケットプレイスには未収録） |
| self-review | 個人スキル（このマーケットプレイスには未収録） |
| good-code-review | このマーケットプレイスの `book-skills` プラグイン |
| pr-split | このマーケットプレイスの `pr-split` プラグイン |
| orchestration（Orca） | Orca が配布するスキル |
| pr-creator | このマーケットプレイスには未収録 |
| incremental-commit / review-checklist / PR 前レビュー | 対象プロジェクト側にあれば使う |

## 使い方

```
/plugin install dev-flow@sei-plugin
```

インストール後は `dev-flow:dev-task-flow` として読み込まれる。実装を伴う依頼を受けたときに
description の条件で自動的に発動するほか、`/dev-flow:dev-task-flow` で明示的に呼び出せる。
