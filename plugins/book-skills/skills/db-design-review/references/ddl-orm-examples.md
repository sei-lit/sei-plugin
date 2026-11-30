# DDL・ORM 修正例集

指摘の「修正案」に使うための例。題材は自作で、書籍の例ではない。プロジェクトの DBMS と ORM に
合わせて1つを選んで示す。ORM のバージョンで書き方が変わるものには注記を付けた。
提示前に、プロジェクトのバージョン(`package.json` / `Gemfile.lock` / `requirements` 等)を確認する。

## 1. N:M を中間テーブルで表す(非スカラ値の解消)

指摘例:

````
[観点: アンチパターン/非スカラ値] articles.tag_ids にカンマ区切りでタグIDを保存している
重大度: high
原則: 第1正規形(1セル1値)、N:M は関連実体で表す(第3・4・7章)
影響: 整合性 — 削除済みタグのIDが残っても検出できない。特定タグの記事検索が LIKE になり遅い
修正案: article_tags 中間テーブルに分け、(article_id, tag_id) に複合主キー
````

PostgreSQL / MySQL 共通:

```sql
CREATE TABLE article_tags (
  article_id BIGINT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  tag_id     BIGINT NOT NULL REFERENCES tags(id)     ON DELETE RESTRICT,
  PRIMARY KEY (article_id, tag_id)
);
-- tag 側からの検索用(複合主キーの左端は article_id なので別途必要)
CREATE INDEX idx_article_tags_tag_id ON article_tags (tag_id);
```

注: MySQL では列定義の中に書いた `REFERENCES` は無視される(MySQL 8.0 時点)ため、
`FOREIGN KEY (article_id) REFERENCES articles(id)` のように表制約として書く。

Prisma(明示的な中間モデル。関係そのものに属性を持たせられる):

```prisma
model ArticleTag {
  articleId BigInt
  tagId     BigInt
  article   Article @relation(fields: [articleId], references: [id], onDelete: Cascade)
  tag       Tag     @relation(fields: [tagId], references: [id], onDelete: Restrict)

  @@id([articleId, tagId])
  @@index([tagId])
}
```

Rails:

```ruby
create_table :article_tags, primary_key: [:article_id, :tag_id] do |t|
  t.references :article, null: false, foreign_key: { on_delete: :cascade }, index: false
  t.references :tag,     null: false, foreign_key: true
end
# モデル: has_many :article_tags; has_many :tags, through: :article_tags
```

(複合主キーを避けて `id` を持つ場合は `add_index :article_tags, [:article_id, :tag_id], unique: true`。)

Django:

```python
class ArticleTag(models.Model):
    article = models.ForeignKey("Article", on_delete=models.CASCADE)
    tag = models.ForeignKey(Tag, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["article", "tag"], name="uniq_article_tag"),
        ]

class Article(models.Model):
    tags = models.ManyToManyField(Tag, through="ArticleTag")
```

## 2. 推移的関数従属を分ける(第3正規形)

指摘例: `employees` に `department_id` と `department_name` がある。部署名変更で全社員行の更新が
必要になり、更新漏れで同じ部署に2つの名前が残る。

```sql
CREATE TABLE departments (
  id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- MySQL: BIGINT AUTO_INCREMENT PRIMARY KEY
  code CHAR(4)      NOT NULL UNIQUE,                     -- 業務上のコードにも一意制約
  name VARCHAR(100) NOT NULL
);

-- 移行: 1) departments を埋める 2) employees.department_id を張り替え 3) 名前列を削除
ALTER TABLE employees
  ADD CONSTRAINT fk_employees_department FOREIGN KEY (department_id) REFERENCES departments(id);
ALTER TABLE employees DROP COLUMN department_name;
```

画面で部署名が要るなら結合するかビューで出す。表示のためだけに `department_name` を残さない。

## 3. 業務上の一意キーに一意制約(代理キーだけにしない)

指摘例: `users` の主キーは `id` だけで、`email` に一意制約がない。同時登録で同じメールの
ユーザーが2行できる。

論理削除がない場合:

```sql
ALTER TABLE users ADD CONSTRAINT uq_users_email UNIQUE (email);
```

論理削除(`deleted_at`)がある場合、PostgreSQL は部分一意インデックス:

```sql
CREATE UNIQUE INDEX CONCURRENTLY uq_users_email_alive ON users (email) WHERE deleted_at IS NULL;
```

MySQL は部分インデックスがないため、生成列で「有効な行だけ値を持つ」列を作る:

```sql
ALTER TABLE users
  ADD COLUMN email_alive VARCHAR(255)
    GENERATED ALWAYS AS (CASE WHEN deleted_at IS NULL THEN email END) STORED,
  ADD UNIQUE KEY uq_users_email_alive (email_alive);  -- NULL は重複可なので削除済み行は衝突しない
```

大文字小文字を区別しない一意性が要るなら、PostgreSQL は `citext` 型か `UNIQUE (LOWER(email))` の
式インデックス、MySQL は大文字小文字を区別しない照合順序(`utf8mb4_0900_ai_ci` など)を使う。

ORM:

- Prisma: `email String @unique`。部分一意インデックスはスキーマで表現できない場合があるため
  `prisma migrate dev --create-only` で生成したマイグレーション SQL に手で追記する
  (Prisma のバージョンによりプレビュー機能で対応していることがあるので確認する)。
- Rails: `add_index :users, :email, unique: true, where: "deleted_at IS NULL", algorithm: :concurrently`
  (`where:` は PostgreSQL のみ。`concurrently` を使うマイグレーションには `disable_ddl_transaction!`)。
  モデルの `validates :email, uniqueness: true` だけでは同時実行で重複するので DB 制約が必須。
- Django: `models.UniqueConstraint(fields=["email"], condition=Q(deleted_at__isnull=True), name="uq_users_email_alive")`
  (`condition` 付きは PostgreSQL / SQLite で有効。MySQL では無視される)。

## 4. CHECK 制約で値の範囲を守る

```sql
ALTER TABLE orders ADD CONSTRAINT ck_orders_amount_nonneg CHECK (total_amount >= 0);
ALTER TABLE orders ADD CONSTRAINT ck_orders_status
  CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled'));
ALTER TABLE campaigns ADD CONSTRAINT ck_campaigns_period CHECK (starts_on <= ends_on);
```

- MySQL は 8.0.16 以降で強制される。それ以前は構文だけ通って何も守られない。
- PostgreSQL で既存の大きなテーブルに追加するときは `... NOT VALID` で追加してから
  `ALTER TABLE ... VALIDATE CONSTRAINT ...` を別途実行すると、長い排他ロックを避けられる。
- Prisma: スキーマで CHECK を表現できないため、マイグレーション SQL に追記する。
- Rails(6.1 以降): `add_check_constraint :orders, "total_amount >= 0", name: "ck_orders_amount_nonneg"`。
- Django: `models.CheckConstraint(condition=Q(total_amount__gte=0), name="ck_orders_amount_nonneg")`
  (Django 5.1 未満は `check=` 引数)。

## 5. 単一参照テーブルをマスタごとに分ける

指摘例: `codes(type, code, name)` に都道府県・注文ステータス・支払方法が全部入っていて、
`orders.payment_method_code` に外部キーが張れない。

```sql
CREATE TABLE payment_methods (
  code CHAR(2)     PRIMARY KEY,   -- 表記体系の決まったコードを固定長で
  name VARCHAR(50) NOT NULL
);
ALTER TABLE orders
  ADD CONSTRAINT fk_orders_payment_method
  FOREIGN KEY (payment_method_code) REFERENCES payment_methods(code);
```

値が少数で増減しないなら、マスタテーブルではなく CHECK 制約(§4)や enum 型
(PostgreSQL の `CREATE TYPE ... AS ENUM`、MySQL の `ENUM`、Prisma の `enum`、Rails の `enum`、
Django の `TextChoices` + CHECK 制約)でもよい。ただし DB の enum 型は値の削除・並べ替えが
難しいので、変更がありそうならマスタテーブルにする。

## 6. 複合インデックスを安全に追加する

指摘例: `SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 20` が遅い。
`user_id` 単独インデックスしかなく、ソートが発生している。

```sql
-- PostgreSQL(トランザクション外で実行)
CREATE INDEX CONCURRENTLY idx_orders_user_created ON orders (user_id, created_at DESC);
DROP INDEX CONCURRENTLY idx_orders_user_id;  -- 左端が同じで冗長になった単独インデックス

-- MySQL(InnoDB オンライン DDL)
ALTER TABLE orders ADD INDEX idx_orders_user_created (user_id, created_at), ALGORITHM=INPLACE, LOCK=NONE;
```

- 列順: 等値条件の `user_id` を先、ソート・範囲の `created_at` を後。
- 追加後に `EXPLAIN` で使われていること、ソート(`Sort` / `Using filesort`)が消えたことを確認する。
- Prisma: `@@index([userId, createdAt(sort: Desc)])`。`CONCURRENTLY` が要るならマイグレーション
  SQL を手で編集し、トランザクション外で実行されるか確認する `[要検証]`。
- Rails: `add_index :orders, [:user_id, :created_at], order: { created_at: :desc }, algorithm: :concurrently`
  と `disable_ddl_transaction!`。
- Django: `Meta.indexes = [models.Index(fields=["user", "-created_at"], name="idx_orders_user_created")]`。
  PostgreSQL で無停止追加するなら、マイグレーションで
  `django.contrib.postgres.operations.AddIndexConcurrently` を使い `atomic = False` にする。

## 7. 木構造: 閉包テーブル `[要検証]`

`[要検証]` の理由: 第9章は学習まとめ記事で省略されているため、一般的な実装例として示す。

MySQL では §1 の注のとおり外部キーを表制約(`FOREIGN KEY (...) REFERENCES ...`)で書く。

```sql
CREATE TABLE categories (
  id        BIGINT PRIMARY KEY,
  parent_id BIGINT REFERENCES categories(id),  -- 隣接リストも併用すると直下の子が取りやすい
  name      VARCHAR(100) NOT NULL
);
CREATE TABLE category_paths (
  ancestor_id   BIGINT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  descendant_id BIGINT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  depth         INT    NOT NULL CHECK (depth >= 0),
  PRIMARY KEY (ancestor_id, descendant_id)
);
CREATE INDEX idx_category_paths_desc ON category_paths (descendant_id);

-- 子孫すべて
SELECT c.* FROM categories c
JOIN category_paths p ON p.descendant_id = c.id
WHERE p.ancestor_id = :id AND p.depth > 0;
```

隣接リストのままで足りる場合の再帰 CTE(PostgreSQL、MySQL 8.0 以降):

```sql
WITH RECURSIVE sub AS (
  SELECT id, parent_id, name FROM categories WHERE id = :id
  UNION ALL
  SELECT c.id, c.parent_id, c.name FROM categories c JOIN sub ON c.parent_id = sub.id
)
SELECT * FROM sub;
```

ORM 側は、Rails なら `ancestry`(経路列挙)や `closure_tree`(閉包テーブル)gem、Django なら
`django-treebeard`(隣接リスト/入れ子集合/経路列挙)や `django-mptt`、Prisma は自己参照リレーション+
`$queryRaw` の再帰 CTE が定番。ライブラリの選定はモデルの選択(`schema-checklist.md` §7)に従う。
