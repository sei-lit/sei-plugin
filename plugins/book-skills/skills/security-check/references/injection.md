# 命令とデータが混ざる脆弱性(演習 01〜04)

4 つとも構造は同じで、外から来た値を命令の文字列に混ぜて別の解釈器に渡している。
違うのは解釈器(DB・ブラウザ・シェル・OS のファイルシステム)だけである。
良い例は Security-Handson の `solutions/` の模範解答(Python / Flask)から持ってきている。

各節の並び: 見つけ方 → 安全な形 → 悪い例と良い例 → 練習する場所。

---

## §1 SQL インジェクション(演習 01)

### 見つけ方

- SQL 文を文字列の連結・フォーマット・補間で作っている:
  `"... WHERE name = '" + name + "'"`、f 文字列、`%` や `.format()`、テンプレートリテラル。
- ORM を使っていても、生 SQL を書ける API(`raw()`、`execute()`、`text()`、`$queryRawUnsafe` など)に
  組み立てた文字列を渡している。
- 自作のエスケープ関数(`replace("'", "''")` など)がある。
- 名前に `'` を含むデータ(`O'Brien`)で 500 エラーになる。

### 安全な形

- **SQL 文は固定し、値はプレースホルダで渡す**(パラメータ化クエリ)。値は DB ドライバが
  データとして扱うので、`'` が入っていても文字列の一部にしかならない。これが根本対策。
- ORM・クエリビルダは内部でプレースホルダを使う。生 SQL の API だけは同じ注意が要る。
- 列名・テーブル名・`ORDER BY` の向きのようにプレースホルダにできない部分は、
  コード内の許可リストから選ぶ。外の値をそのまま入れない。`[要検証]`(演習 01 の範囲外)
- 多層防御: DB ユーザーの権限を最小にする、エラーの詳細(SQL 文)を応答に出さない。
- 入力チェック(文字種の制限)は補助。正当な名前を弾いてしまうことがある。

### 悪い例と良い例

```python
# 悪い: 入力がそのまま SQL の文法の一部になる(starter)
sql = "SELECT name, email FROM users WHERE name = '" + name + "'"
rows = db().execute(sql).fetchall()
```

```python
# 良い: SQL 文は固定。値は ? の位置にデータとして渡す(solutions/01_sql_injection/app.py)
rows = db().execute("SELECT name, email FROM users WHERE name = ?", (name,)).fetchall()

row = db().execute(
    "SELECT name, salary FROM users WHERE name = ? AND pw_hash = ?",
    (name, pw_hash(password)),
).fetchone()
```

プレースホルダの書き方はドライバごとに違う(`?`、`%s`、`$1`、`:name`)。書き方が違っても、
値を SQL 文と別の引数で渡す点は同じである。

### 練習する場所

Security-Handson `exercises/01_sql_injection/`(社員名簿の検索とログイン)。
模範解答 `solutions/01_sql_injection/app.py`、採点 `make check EX=01`。
書籍 Day 4、TryHackMe OWASP Juice Shop。

---

## §2 XSS(クロスサイトスクリプティング、演習 02)

### 見つけ方

- HTML を文字列の連結で作り、そこに外の値を入れている(`'<li>' + name + '</li>'`)。
- テンプレートの自動エスケープを外す書き方に外の値を通している:
  Jinja2 の `|safe` や `Markup()`、React の `dangerouslySetInnerHTML`、ブラウザ側の `innerHTML`。
- 属性の値(`title="..."`、`href="..."`、`value="..."`)に外の値を入れている。属性の中は `"` 1 文字で抜け出される。
- 応答に `Content-Security-Policy` がない、または `'unsafe-inline'` を許している。
- 名前に `<b>太字</b>` と入れると太字で表示される(入力が HTML として解釈されている)。

### 安全な形

- **出力する直前に、出力先の文脈に合わせてエスケープする。** HTML の本文・属性・JavaScript・URL で
  方法が違う。保存時ではなく出力時に行う。
- 一番確実なのは、自動エスケープするテンプレート・UI フレームワークに任せること(Jinja2、React など)。
  そのうえで抜け道(`|safe`、`dangerouslySetInnerHTML`、`innerHTML`)を外の値に使わない。
- 手で組み立てるしかないときは `html.escape(value, quote=True)` を出力直前に通す。
  `quote=True` で `"` と `'` もエスケープされ、属性の中でも使える。
- 多層防御: `Content-Security-Policy`(`'unsafe-inline'` なし)でエスケープ漏れがあってもスクリプトを実行させない。
  `X-Content-Type-Options: nosniff`。Cookie の `HttpOnly`(→ `session-auth.md` §1)。
- 入力時のフィルタ(`<script>` を消すなど)は補助。抜け道が多く、根本対策にならない。

### 悪い例と良い例

```python
# 悪い: 文字列の連結で HTML を作る。属性の中にも本文にもそのまま入る(starter)
items.append('<li><b title="' + name + '">' + name + "</b>: " + message + "</li>")
```

```python
# 良い: テンプレートの {{ }} は自動で HTML エスケープされる。属性の中も同じ
# (solutions/02_xss/app.py)
PAGE = """...
{% for name, message in posts %}<li><b title="{{ name }}">{{ name }}</b>: {{ message }}</li>
{% endfor %}..."""

return render_template_string(PAGE, posts=POSTS, q=None)


@app.after_request
def security_headers(resp):
    # 多層防御: エスケープ漏れがあっても、インラインスクリプトや外部スクリプトを実行させない
    resp.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp
```

### 練習する場所

Security-Handson `exercises/02_xss/`(ひとこと掲示板の投稿と検索語の表示。保存型と反射型)。
模範解答 `solutions/02_xss/app.py`、採点 `make check EX=02`。
書籍 Day 4、TryHackMe OWASP Juice Shop。

---

## §3 コマンドインジェクション・引数インジェクション(演習 03)

### 見つけ方

- 外部コマンドに 1 本の文字列を渡し、シェルに解釈させている:
  Python の `subprocess.run(cmd, shell=True)`・`os.system()`・`os.popen()`、Node の `child_process.exec()`、
  Ruby のバッククォートなど。
- 外の値をクォートで囲んで混ぜている(`"grep -c '" + keyword + "' " + LOG`)。入力に `'` があれば囲みは閉じる。
- シェルを使っていなくても、外の値をオプションの位置に置いている。先頭が `-` の値はオプションとして読まれる
  (**引数インジェクション**)。
- `it's` のような普通の入力で結果が空になる。`--version` のような入力でコマンドのバージョンが返る。

### 安全な形

1. **外部コマンドを使わない。** 言語の標準ライブラリで同じことができるなら、それが最善。
2. 使うなら**シェルを通さず、引数を配列で渡す**(`shell=False`、引数のリスト)。
   シェルが介在しないので、`;` `|` `$( )` などはただの文字として 1 つの引数に入る。
3. **`--` を付けて**「ここから先はオプションではない」とコマンドに伝える。または値が `-` で始まらないことを確かめる。
   `shlex.quote()` で囲むだけでは、オプションとして読まれる問題は残る。
4. 補助: 長さ・文字種の許可リスト、タイムアウト。
5. 多層防御: アプリを最小権限で動かす(教材のコンテナは nobody・読み取り専用ファイルシステム)。

### 悪い例と良い例

```python
# 悪い: 1 本の文字列をシェルが解釈する。値の先頭が - ならオプションにもなる(starter)
cmd = "grep -c '" + keyword + "' " + LOG
subprocess.run(cmd, shell=True, capture_output=True, text=True)
```

```python
# 良い: シェルを通さず引数をリストで渡し、-- 以降はオプションとして読ませない
# (solutions/03_command_injection/app.py)
if not keyword:
    return jsonify(error="keyword is required"), 400
if len(keyword) > 100:
    return jsonify(error="keyword is too long"), 400
result = subprocess.run(
    ["grep", "-c", "-F", "--", keyword, LOG], capture_output=True, text=True, timeout=5
)
```

```python
# もっと良い: 外部コマンドを使わない(模範解答のコメントにある形)
with open(LOG) as f:
    n = sum(keyword in line for line in f)
```

### 練習する場所

Security-Handson `exercises/03_command_injection/`(ログ検索ツール)。
模範解答 `solutions/03_command_injection/app.py`、採点 `make check EX=03`。
書籍の Day に直接の対応はない(Day 5 の後に)。TryHackMe Vulnversity、RootMe。

---

## §4 パストラバーサル・危険なファイルアップロード(演習 04)

### 見つけ方

- 外から来た名前をパスにつないで読み書きしている: `os.path.join(UPLOAD_DIR, name)`、`open(base + "/" + name)`。
  `os.path.join` は `..` を取り除かず、2 つ目が絶対パスなら 1 つ目を捨てる。
- アップロードでクライアントが送ったファイル名(`f.filename`)をそのまま保存名にしている。
- 「フォルダの中か」を文字列の `startswith(base)` だけで判定している
  (`/tmp/uploads-evil/...` のような名前で抜けられる)。
- 拡張子を禁止リストで弾いている、または何もチェックしていない。サイズの上限がない。
- アップロードされたファイルをそのまま `send_file(path)` で返し、ブラウザが HTML として表示してしまう。

### 安全な形

- **保存名はサーバーが生成する**(`uuid.uuid4().hex + 拡張子` など)。元のファイル名はパスに使わず、
  必要なら DB に別に保存する。こうすればファイル名を使ったパス操作がそもそもできない。
- 外から来た名前で読むときは、**正規化した絶対パス**(`os.path.realpath()` で `..` とシンボリックリンクを解決)が
  **許可したフォルダの中にあるか**を `os.path.commonpath([base, target]) == base` で確かめてから使う。
  この判定は 1 つの関数にまとめ、呼び出し側は「中のパスか、None か」だけを受け取る。
- 拡張子は**許可リスト**。サイズに上限(Flask なら `MAX_CONTENT_LENGTH`)。可能なら中身(マジックナンバー)も確かめる。
- 配信は `Content-Disposition: attachment` と `X-Content-Type-Options: nosniff` で、ブラウザにその場で表示・実行させない。
- アップロード先はスクリプトが実行されない場所(別ドメインやオブジェクトストレージ)にする。

### 悪い例と良い例

```python
# 悪い: クライアントのファイル名をそのまま保存名に、外から来た名前をそのままパスに(starter)
saved = f.filename
f.save(os.path.join(UPLOAD_DIR, saved))

path = os.path.join(UPLOAD_DIR, name)
return send_file(path)
```

```python
# 良い: 許可リスト・サイズ上限・サーバーが決める保存名(solutions/04_path_traversal_upload/app.py)
ALLOWED_EXT = {".txt", ".png", ".jpg", ".jpeg", ".pdf"}
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024  # 大きすぎるファイルは 413 で拒否

ext = os.path.splitext(f.filename)[1].lower()
if ext not in ALLOWED_EXT:
    return jsonify(error="この種類のファイルはアップロードできません"), 400
saved = uuid.uuid4().hex + ext
f.save(os.path.join(UPLOAD_DIR, saved))


def resolve_in_upload_dir(name):
    """name を UPLOAD_DIR の中のパスに変換する。外に出るなら None"""
    base = os.path.realpath(UPLOAD_DIR)
    target = os.path.realpath(os.path.join(base, name))
    if os.path.commonpath([base, target]) != base or target == base:
        return None
    return target


path = resolve_in_upload_dir(request.args.get("name", ""))
if path is None or not os.path.isfile(path):
    return jsonify(error="not found"), 404
resp = send_file(path, as_attachment=True)
resp.headers["X-Content-Type-Options"] = "nosniff"
return resp
```

### 練習する場所

Security-Handson `exercises/04_path_traversal_upload/`(ファイル置き場のアップロードとダウンロード)。
模範解答 `solutions/04_path_traversal_upload/app.py`、採点 `make check EX=04`。
書籍 Day 5、TryHackMe Vulnversity、RootMe。
