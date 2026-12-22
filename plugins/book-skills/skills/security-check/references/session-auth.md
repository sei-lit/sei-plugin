# 利用者の識別と本人確認(演習 00・05)

問いは 1 つ: **相手を何で識別し、何で本人と確かめているか。**
Cookie やリクエストの中身は利用者が自由に読み書きできる(ブラウザの開発者ツールや curl で好きな値を送れる)。
良い例は Security-Handson の `solutions/` の模範解答(Python / Flask)から持ってきている。

各節の並び: 見つけ方 → 安全な形 → 悪い例と良い例 → 練習する場所。

---

## §1 セッション管理と Cookie(演習 00)

### 見つけ方

- Cookie の値をそのまま利用者の識別に使っている(値がユーザー名・ユーザー ID・連番)。
  「この Cookie の値を、ログインしていない人が自分で作れるか」と問うて、作れるなら脆弱。
- セッション ID を `random`・時刻・連番など予測できる方法で作っている。
- `set_cookie` に `httponly`・`samesite`・(本番で)`secure` が付いていない。
- ログイン成功時に ID を新しく発行し直していない(ログイン前の ID をそのまま使い続ける。**セッション固定**)。
- ログアウトがブラウザの Cookie を消すだけで、サーバー側のセッションを無効にしていない。
  パスワード変更時の無効化や有効期限もない。

### 安全な形

- セッション ID は**暗号論的に安全な乱数**で十分に長く作る(`secrets.token_urlsafe(32)`。`random` は予測できる)。
  本番ではフレームワーク標準のセッションの仕組みを使う。
- **ID と利用者の対応はサーバー側だけが持つ。** Cookie には意味を持たない ID だけを入れる。
- **ログインに成功するたびに ID を新しく発行し直す**(セッション固定の対策)。フレームワークのセッションを使うときは、
  ログイン時に ID を再生成する API を呼ぶ。`[要検証]`(API 名はフレームワークごとに違う)
- Cookie の属性:
  - `HttpOnly`: JavaScript から読めなくし、XSS(`injection.md` §2)の被害を減らす。
  - `SameSite=Lax` 以上: 他サイト起点のリクエストに Cookie を付けない(CSRF 対策の土台)。
  - `Secure`: HTTPS でしか送らない。本番では必須(教材は `http://127.0.0.1` なので省略している)。
- ログアウト・パスワード変更でサーバー側のセッションを消す。有効期限を設ける。

### 悪い例と良い例

```python
# 悪い: Cookie の値(ユーザー名)をそのまま信じる。値は推測でき、属性もない(starter)
def current_user():
    name = request.cookies.get("session")
    return name if name in USERS else None

resp.set_cookie("session", name)

# ログアウト: ブラウザの Cookie を消すだけ。サーバー側では何も無効にしていない
resp.delete_cookie("session")
```

```python
# 良い: 推測できない ID を毎回新しく発行し、対応はサーバーだけが持つ
# (solutions/00_http_sessions/app.py)
SESSIONS = {}  # セッション ID -> ユーザー名。本番では Redis や DB に置く


def current_user():
    sid = request.cookies.get("session")
    return SESSIONS.get(sid) if sid else None


# ログイン成功時
sid = secrets.token_urlsafe(32)
SESSIONS[sid] = name
resp.set_cookie("session", sid, httponly=True, samesite="Lax")  # 本番では secure=True も付ける

# ログアウト: サーバー側のセッションを消す。古い Cookie を持っていても、もう使えない
SESSIONS.pop(request.cookies.get("session", ""), None)
resp.delete_cookie("session")
```

### 練習する場所

Security-Handson `exercises/00_http_sessions/`(ログイン付きメモ)。
模範解答 `solutions/00_http_sessions/app.py`、採点 `make check EX=00`。
書籍 Day 1、TryHackMe Tutorial、Web Application Basics。

---

## §2 認証の不備(演習 05)

### 見つけ方

- パスワードを平文で保存している、またはソルトなしの速いハッシュ(MD5・SHA-1・SHA-256 一発)で保存している。
  DB やバックアップが漏れたら読める・高速に逆算される。
- 「ユーザーが存在しない」と「パスワードが違う」でステータスやメッセージが違う(**ユーザー列挙**)。
  ユーザーがいないときだけハッシュの計算を飛ばしていて、応答時間に差が出るのも同じ問題。
  登録画面・パスワードリセット画面も同じ観点で見る。
- 何回失敗してもログインを試し続けられる。
- 短いパスワード・よく使われるパスワード・ユーザー名と同じパスワードで登録できる。
- 秘密の値(パスワード、API トークン、管理用トークン)を `==` / `!=` で比較している。

### 安全な形

- **パスワードはソルト付きの遅いハッシュ**(argon2 / scrypt / bcrypt / PBKDF2)で保存する。自作せず、
  言語・フレームワーク標準のものを使う(Flask なら Werkzeug の `generate_password_hash` / `check_password_hash`)。
- **失敗時の応答をそろえる**: ユーザーの有無にかかわらず同じステータス・同じメッセージ。
  ユーザーがいないときもダミーのハッシュで同じ重さの計算をし、応答時間の差で存在がばれないようにする。
- **試行回数を制限する**: 上限を超えたら一定時間 `429 Too Many Requests`。アカウント単位だけだと
  「わざと失敗させてロックする」嫌がらせができるので、本番では IP 単位の制限・CAPTCHA・通知と組み合わせる。
- **パスワードポリシーは長さ重視**: 最小の長さ、よく使われるパスワードやユーザー名と同じものを拒否する
  (「記号を必ず入れる」より長さが効く)。漏えい済みパスワードの拒否も有効。
- **秘密の値は定数時間で比較する**(`secrets.compare_digest`)。`==` は一致しない位置で早く終わる。
- 可能なら多要素認証(MFA)やパスキーを用意する。パスワードが漏れても突破されにくくする最も効果的な手段。

### 悪い例と良い例

```python
# 悪い: 平文保存、返事の出し分け、試行回数の制限なし(starter)
USERS = {"alice": {"password": "alice-long-passphrase"}, ...}

user = USERS.get(name)
if user is None:
    return jsonify(error="ユーザーが存在しません"), 404
if user["password"] != password:
    return jsonify(error="パスワードが違います"), 401
```

```python
# 良い: 遅いハッシュ、同じ応答、ダミーハッシュ、試行回数制限(solutions/05_broken_auth/app.py)
from werkzeug.security import check_password_hash, generate_password_hash

USERS[name] = {"password_hash": generate_password_hash(password)}  # ソルト付き scrypt
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))
GENERIC_ERROR = "ユーザー名またはパスワードが違います"


@app.post("/login")
def login():
    name = request.form.get("username", "")
    password = request.form.get("password", "")
    if is_locked(name):  # 5 回失敗したら 300 秒ロック
        return jsonify(error="試行回数が多すぎます。しばらくしてからやり直してください"), 429
    user = USERS.get(name)
    ok = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
    if user is None or not ok:
        record_failure(name)
        return jsonify(error=GENERIC_ERROR), 401  # ユーザーの有無にかかわらず同じ
    FAILURES.pop(name, None)
    return jsonify(ok=True, user=name)


# 登録時: 長さ重視のポリシー
if len(password) < MIN_LENGTH or password.lower() in COMMON_PASSWORDS or password == name:
    return jsonify(error="パスワードは {} 文字以上で、推測されにくいものにしてください".format(MIN_LENGTH)), 400


# 秘密の値の比較は定数時間で
if not secrets.compare_digest(request.headers.get("X-Admin-Token", ""), ADMIN_TOKEN):
    return jsonify(error="forbidden"), 403
```

`is_locked` / `record_failure` は、ユーザー名ごとに「失敗回数と最初の失敗時刻」を数える小さな関数である。
ロックの判定はこの 2 つにまとめ、ログイン処理の中に回数や時刻の if を散らさない。

### 練習する場所

Security-Handson `exercises/05_broken_auth/`(ログイン API と登録)。
模範解答 `solutions/05_broken_auth/app.py`、採点 `make check EX=05`。
書籍 Day 2・Day 4、TryHackMe Hydra、OWASP Juice Shop。

アプリ側(iOS など)でパスワードやトークンを保存するなら、`UserDefaults` ではなく Keychain に置く。
