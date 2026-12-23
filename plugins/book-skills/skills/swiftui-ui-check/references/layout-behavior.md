# 配置・振る舞い・一貫性

## 1. 配置

### 近接

関係するものは近くに、関係しないものは離す。区切り線や枠で分ける前に、間隔で分けられないかを考える。

### 操作は変える対象の隣

```swift
// 悪い: 画面下にまとめた「編集」ボタンが、どの項目を変えるのか分からない
// 良い: 各行のスワイプ操作、または行の中の Menu
List(items) { item in
    Row(item)
        .swipeActions { Button("削除", role: .destructive) { remove(item) } }
}
```

並べ替え・絞り込みは、それが効く一覧の上(`toolbar` か一覧の見出し)に置く。

### 主役は 1 つ、スクロールせずに見える

画面を開いて最初に見てほしいものを 1 つ決め、一番大きく、セーフエリアの上の方に置く。
大きな装飾のヘッダーで主役を画面の下へ押し出さない。

### 幅と揃え

- 既存のコンテナ(`List`、`Form`、アプリ共通の余白)に揃える。独自の `padding` の値を画面ごとに作らない。
- 横に並ぶ同種のボタンは同じ大きさ(`.frame(maxWidth: .infinity)` をそろえる)。
- 揃えは文字の先頭・数字の桁でそろえる(数字は `.monospacedDigit()`)。

### レイアウトのずれを起こさない

- 読み込み前と後で高さが変わる場所は、先に場所を確保する(プレースホルダ、`.frame(minHeight:)`)。
- 選択中の項目を `fontWeight(.bold)` にすると文字幅が変わり、横の要素がずれる。色・背景・チェックマークで示す。
- 一時的なメッセージは上に差し込まず、`overlay` やトーストで重ねる。

## 2. 振る舞い

### 行全体をタップできるように

```swift
// 悪い: 文字の部分しか反応しない
HStack { Text(item.name); Spacer() }
    .onTapGesture { open(item) }

// 良い
NavigationLink(value: item) { Text(item.name) }   // 右の chevron が印になる
// 独自の行なら
HStack { Text(item.name); Spacer(); Image(systemName: "chevron.right").foregroundStyle(.tertiary) }
    .contentShape(Rectangle())
    .onTapGesture { open(item) }
```

### 要約が先、長い一覧は絞る

最初は要約と上位の数件を出し、残りは「すべて表示」「さらに表示」で開く。

### 読み込み中

- 最終形と同じ形のプレースホルダを 1 つ出す。`.redacted(reason: .placeholder)` に仮のデータを渡すのが手早い。
- 読み込み中に「データがありません」を一瞬でも出さない。読み込み・空・エラーは別の状態として持つ。

```swift
enum LoadState<T> { case loading, loaded(T), failed(Error) }

switch state {
case .loading: ListContent(items: .placeholders).redacted(reason: .placeholder)
case .loaded(let items) where items.isEmpty: ContentUnavailableView("写真がありません", systemImage: "photo")
case .loaded(let items): ListContent(items: items)
case .failed: ContentUnavailableView("読み込めませんでした", systemImage: "wifi.slash")
}
```

### 主ボタンは 1 つ

塗りのボタン(`.buttonStyle(.borderedProminent)`)は 1 画面に 1 つ。ほかは `.bordered` や文字だけにする。
ナビゲーションバーの確定ボタンは `.confirmationAction` に置き、`.bold` を足さない(システムが太くする)。

### シートを重ねない

シートの中から別のシートを開かない。シートの中で先へ進むときは、シートの中の `NavigationStack` で push する。
確認には `confirmationDialog` を使う。

### 状態を残す `[iOS 補足]`

選んだタブ・セグメント・フィルタは、画面を離れて戻っても残す(`@SceneStorage`、`@AppStorage`、ナビゲーションのパス)。
ディープリンクで開く画面があるなら、その状態をパスから復元できるようにする。

### 文字の大きさとセーフエリア `[iOS 補足]`

- 固定の `font(.system(size:))` より `.font(.body)` などのテキストスタイルを使い、Dynamic Type に追従させる。
- 大きな文字で横に並ばなくなる場所は `ViewThatFits` や `@Environment(\.dynamicTypeSize)` で縦に組み替える。
- 背景は `ignoresSafeArea` してよいが、文字とボタンはセーフエリアの内側に置く。

## 3. 一貫性

- 新しい部品を作る前に、同じ役割の既存の部品を探す。あればそれを使う。
- 1 画面を直したら、同じ構造の兄弟画面にも同じ変更を入れる(片方だけ新しい見た目にしない)。
- **簡素だが平凡ではない**: 画面ごとに 1 つ、強い視覚の拠り所(大きな数字、写真、アートワーク)を置く。
- 外部サービス・連携先は、名前の文字よりロゴで示す。
- 等幅フォント(`.monospaced()`)は、コード・ID・コマンドなど機械が読む文字にだけ使う。数字を揃えたいだけなら `.monospacedDigit()`。
- Swift Charts は `LineMark` を `.interpolationMethod(.linear)` でつなぎ、`PointMark` は `.symbol(.square)`。
  前後に点がない 1 点も `PointMark` で見えるようにする。

## 4. 進め方

- 大きな作り直しでは、構成の違う案を 3 つほど(言葉か簡単な図で)示し、選ばれてから作る。
- 作る前に、同じ種類の実在の画面(Mobbin などの画面集)を見る。
- 見せる前に自分で批評し、さらに消す(SKILL.md の手順 2)。
- UI を消したら、それを支えていた状態・ネットワーク呼び出し・モデルのフィールドも消す。
