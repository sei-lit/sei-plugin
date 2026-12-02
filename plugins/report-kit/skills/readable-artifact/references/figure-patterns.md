# 図の雛形

写して、部品の名前と座標だけを替えて使う。例の題材は「通知の配信を、夜間のバッチからキューに移す」。
1〜8 の雛形は `tests/cases/labels-without-lines/after.html`、まとまりの枠と 9 は `tests/cases/code-without-blocks/after.html`（題材は「決済の処理をパッケージに切り出す」）、10 は `tests/cases/image-two-column/after.html`（題材は架空の設定画面）に入っていて、`check_artifact.py` を通る。

目次:

1. 共通の CSS（色の変数・図の箱・横に動く箱）
2. 部品どうしの関係: インラインの SVG
3. 前と後: 左右に並べる（HTML と CSS）
4. 順番のある流れ（HTML と CSS）
5. 時期（HTML と CSS）
6. 選択肢の比較: 表
7. 確かさのラベルと、根拠の折りたたみ
8. 画像を埋め込む
9. 図と番号で対応させたコード
10. 画像と説明の 2 カラム、画像の上の番号付きの枠

## 1. 共通の CSS

色はすべて `:root` の変数にし、暗いテーマで定義し直す。図の中の色も、この変数から取る。
`--chg` は「変わる所」、`--gone` は「なくなる所」に使い、それ以外には使わない。

```css
:root {
  --bg: #f5f6f8; --surface: #ffffff; --fg: #1d2430; --muted: #5d6878; --line: #d6dbe3;
  --accent: #2459a6; --accent-soft: #e5edf9;
  --chg: #b4521d; --chg-soft: #fbeadf;
  --gone: #8a8f98;
  --ok: #2b7a55; --ok-soft: #e2f2ea;
  --font-text: "Noto Sans JP", "Hiragino Sans", system-ui, sans-serif;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #14181f; --surface: #1b212b; --fg: #e5e9ef; --muted: #9ba6b5; --line: #303a47;
    --accent: #84b1ef; --accent-soft: #1e2d44;
    --chg: #f2a774; --chg-soft: #3b291c;
    --gone: #7d8694;
    --ok: #75cfa5; --ok-soft: #183128;
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  /* 上の @media の中と同じ値を、そのまま写す */
}
body {
  background: var(--bg); color: var(--fg); font-family: var(--font-text); line-height: 1.7;
  padding-left: max(16px, env(safe-area-inset-left, 0px));
  padding-right: max(16px, env(safe-area-inset-right, 0px));
  padding-block: 24px 48px;
}
figure { margin: 0; display: flex; flex-direction: column; gap: 10px; min-width: 0;
  background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
figcaption { color: var(--muted); font-size: 13px; }
.scroll { overflow-x: auto; }
```

決まり:

- 図は必ず `<figure>` で包み、`<figcaption>` に「何を見ればよいか」を `caption` の上限（SKILL.md の表）の中で書く。検査は `<figure>`・`<svg>`・`<table>`・`<img>`・`<pre class="mermaid">`・`role="img"` を図として数え、`<div class="fig">` は数えない。
- 幅の決まった図（SVG・表・コード）は `.scroll` の中に入れる。ページ全体を横に動かさない。

## 2. 部品どうしの関係: インラインの SVG

3 つ以上の部品の依存・呼び出し・包含は、箱と矢印で描く。手順:

1. **層を決める。** 呼ぶ側を上、呼ばれる側を下にする（データの流れなら左から右）。同じ層の部品は同じ y に置く。
2. **格子を決める。** 箱の高さは 40、層の間は 100、箱の間の横の隙間は 40。x は 20 から始める。
3. **箱の幅を決める。** 文字の幅（日本語は 1 字 13px、英数字は 1 字 8px）に 24 を足し、同じ層では最も広い箱に揃える。
4. **viewBox を決める。** 幅 = 最も右の箱の右端 + 20、高さ = 最も下の箱の下端 + 20。幅は 960 までにする（超えるなら層を分ける）。
   線の太さ・矢尻・文字を含む外形から viewBox の各辺までは、`svg-space` の数（SKILL.md の 3）以上を空ける。x と y を 20 から始めれば足りる。
5. **矢印を引く。** 箱の下の辺の中央から、相手の箱の上の辺の中央へ。矢印の向きは「依存する側 → 依存される側」に揃え、凡例か図の説明で 1 回だけ言う。
   途中の箱（つなぐ 2 つ以外の箱）と矢印の間は 12 以上空ける。当たるなら、下の「折れ曲がる矢印」で回り込む。
6. **矢印に名前を付ける。** 意味が 1 つでないとき（「呼ぶ」「書く」「読む」）、線の中ほどに `d-note` の文字を置く。
7. **変わる所だけ色を付ける。** 変わる箱と矢印に `is-chg`、なくなる箱と矢印に `is-gone` を付ける。ほかは灰色のまま。
8. **幅を決める。** `.scroll` の中に入れ、SVG に viewBox の幅の 0.8 倍の `min-width` を付ける（13px の文字がスマホで 10px より小さくならない）。

```css
.dep { display: block; width: 100%; height: auto; min-width: 576px; } /* viewBox の幅 720 × 0.8 */
.d-node { fill: var(--surface); stroke: var(--muted); stroke-width: 1.5; }
.d-node.is-chg { fill: var(--chg-soft); stroke: var(--chg); }
.d-node.is-gone { fill: none; stroke: var(--gone); stroke-dasharray: 5 4; }
.d-edge { stroke: var(--muted); stroke-width: 1.5; fill: none; }
.d-edge.is-chg { stroke: var(--chg); stroke-width: 2.5; }
.d-edge.is-gone { stroke: var(--gone); stroke-dasharray: 5 4; }
.d-head { fill: var(--muted); }
.d-head.is-chg { fill: var(--chg); }
.d-label { fill: var(--fg); font-size: 13px; font-family: var(--font-text); }
.d-note { fill: var(--muted); font-size: 12px; font-family: var(--font-text); }
```

```html
<figure>
  <div class="scroll">
    <svg class="dep" viewBox="0 0 720 260" role="img" aria-label="変更後は、API がキューに書き、ワーカーがキューから読んで、メールとプッシュの送信を呼ぶ">
      <defs>
        <!-- id はページの中で 1 つにする（図ごとに名前を変える） -->
        <marker id="dep-a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="d-head"/></marker>
        <marker id="dep-a-chg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="d-head is-chg"/></marker>
      </defs>
      <!-- 層 0（y=20） -->
      <rect x="20" y="20" width="160" height="40" rx="8" class="d-node"/>
      <text x="100" y="45" text-anchor="middle" class="d-label">API サーバー</text>
      <!-- 層 1（y=120） -->
      <rect x="20" y="120" width="160" height="40" rx="8" class="d-node is-chg"/>
      <text x="100" y="145" text-anchor="middle" class="d-label">キュー</text>
      <rect x="280" y="120" width="160" height="40" rx="8" class="d-node is-chg"/>
      <text x="360" y="145" text-anchor="middle" class="d-label">ワーカー</text>
      <rect x="540" y="120" width="160" height="40" rx="8" class="d-node is-gone"/>
      <text x="620" y="145" text-anchor="middle" class="d-label">夜間のバッチ</text>
      <!-- 層 2（y=200） -->
      <rect x="200" y="200" width="160" height="40" rx="8" class="d-node"/>
      <text x="280" y="225" text-anchor="middle" class="d-label">メール送信</text>
      <rect x="380" y="200" width="160" height="40" rx="8" class="d-node"/>
      <text x="460" y="225" text-anchor="middle" class="d-label">プッシュ送信</text>
      <!-- 矢印: 箱の縁から縁へ -->
      <line x1="100" y1="60" x2="100" y2="118" class="d-edge is-chg" marker-end="url(#dep-a-chg)"/>
      <text x="108" y="94" class="d-note">書く</text>
      <line x1="278" y1="140" x2="182" y2="140" class="d-edge is-chg" marker-end="url(#dep-a-chg)"/>
      <text x="206" y="132" class="d-note">読む</text>
      <line x1="340" y1="160" x2="290" y2="198" class="d-edge"   marker-end="url(#dep-a)"/>
      <line x1="380" y1="160" x2="450" y2="198" class="d-edge"   marker-end="url(#dep-a)"/>
    </svg>
  </div>
  <figcaption>色の付いた 2 つが新しく入る部品。点線の夜間のバッチはなくなる。</figcaption>
</figure>
```

箱の文字は、名前と中身（何が入るか）を「名前（中身）」の形で書く。名前だけの箱は、読む人が何の箱か分からない。

まとまり（パッケージ・サービスの境界）は、中の箱より外側に点線の枠を描き、枠の左上に名前と性質を書く。
枠の上の辺と中の箱の間は 34 空け、名前の文字を置く。依存は矢印、所属は枠で表し、所属を矢印で描かない。
コードと対応させる箱には、左上の角に番号のバッジを置く（9 のコードの見出しと同じ番号）。

```css
.d-group { fill: none; stroke: var(--muted); stroke-width: 1.5; stroke-dasharray: 6 4; }
.d-num { fill: var(--accent); }
.d-numtext { fill: var(--surface); font-size: 12px; font-weight: 600; font-family: var(--font-text); }
```

```html
<rect x="20" y="14" width="640" height="92" rx="10" class="d-group"/>
<text x="36" y="34" class="d-note">PaymentKit（本体に依存しない）</text>
<rect x="40" y="48" width="270" height="40" rx="8" class="d-node is-chg"/>
<text x="175" y="73" text-anchor="middle" class="d-label">PaymentCore（型と口。SDK なし）</text>
<!-- 番号のバッジ: 箱の左上の角に半径 11 の円。class の d-num と d-numtext を検査が数える -->
<circle cx="40" cy="48" r="11" class="d-num"/><text x="40" y="52" text-anchor="middle" class="d-numtext">1</text>
```

折れ曲がる矢印は `<polyline>` で描き、最後の曲がり角から先端までを 24 以上、かつ矢尻の長さ + 8 以上の直線にする。
雛形の marker（`markerWidth="7"`、viewBox の幅 10）の矢尻の長さは、線の太さの 7 倍（1.5 なら 10.5、2.5 なら 17.5）。
例は `tests/cases/svg-bent-arrow/after.html`（題材は問い合わせの受付）。

```html
<!-- 層 0 の右の箱から、層 2 の左の箱へ。層 1 の箱の下を回り、最後の直線は 33 -->
<polyline points="640,60 640,195 120,195 120,228" class="d-edge" marker-end="url(#dep-a)"/>
```

`svg-space` の検査が測るのは、図の SVG（`<figure>` の中か `role="img"`）で viewBox のあるものの、`rect`・`circle`・`ellipse`・`line`・`polyline`・`polygon`・
直線だけの `path`（M・L・H・V・Z）・`tspan` の無い `text` と、`marker-end` の矢尻。線の太さと文字の大きさは、属性・`style` 属性・
要素名とクラスだけのセレクタの CSS から読む。文字の幅は手順 3 と同じ見積もり（全角 1 字 = 文字の大きさ、ほかは 13px で 8px）。
次の形は測らない（描画を見て確かめる）: 曲線の `path`、`tspan` のある文字、`translate` 以外の `transform` の下の要素、`use`・`image`・`foreignObject`・入れ子の `svg`、
`marker-start` の矢尻、矢尻を別の `polygon` で描いた矢印、viewBox の無い SVG、`em` など px 以外の大きさ。
矢印と箱の距離は、矢印の両端に 12 以内で接する箱をつなぐ 2 つの箱とみなし、まとまりの枠（中に別の箱がある枠）を出入りする矢印は、枠の線をまたいでよい。

確かめる点（`render_check.py` が検出する）: 文字が箱からはみ出していない、文字どうしが重ならない、文字が図の外に出ない。
矢印の名前は箱や線と重ならない位置（線の右か上に 6〜8px ずらす）に置く。

部品が 12 個を超えるときは、同じ扱いの部品（例: 同じ親に依存するプラグイン 7 つ）を、小さな丸い箱にして縦横に詰め、
そのまとまりから親へ矢印を 1 本だけ引く。部品ごとに線を引くと、線が重なって読めなくなる。25 個を超えるなら、
全体の図には 5〜8 個のまとまりだけを描き、まとまりの中は別の図か表にする。

図の起点（いちばん上の層の箱）は、横に動く箱の中でスマホの幅でも最初に見える位置（左寄せ）に置く。
中央に置いた図は、ページの最後で横に動く箱を中央から見せる 1 行の script を足す。

```html
<script>
document.querySelectorAll(".scroll").forEach(function (el) { el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2; });
</script>
```

mermaid（`<pre class="mermaid">flowchart TD ...</pre>`）でも描ける。座標を決めずに済むが、
手元の `render_check.py` では描画されず、色は mermaid の既定の配色になる。
変わる所の色分けが要る図や、両方のテーマで色を合わせたい図は SVG で描く。

## 3. 前と後: 左右に並べる

今と変更後、案 A と案 B を比べる図。決まり:

- 左右の列で、同じ部品を同じ行に置く。行がずれると、どこが変わったか探すことになる。
- 変わる行だけ `is-chg`（色）、なくなる行は `is-gone`（打ち消し線と点線）、新しい行は反対側を空けて `is-new`。
- スマホの幅でも 2 列のままにする（1 列にすると比べられない）。文字は短くする。

```css
.ba { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 6px 10px; }
.ba-head { font-size: 12px; font-weight: 600; color: var(--muted); }
.ba-cell { border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; font-size: 14px; min-width: 0; overflow-wrap: anywhere; }
.ba-cell.is-chg, .ba-cell.is-new { background: var(--chg-soft); border-color: var(--chg); }
.ba-cell.is-gone { color: var(--gone); text-decoration: line-through; border-style: dashed; }
.ba-cell.is-empty { border-style: dashed; color: var(--muted); }
```

```html
<figure>
  <div class="ba">
    <span class="ba-head">今</span><span class="ba-head">変更後</span>
    <div class="ba-cell">API サーバーが DB に書く</div><div class="ba-cell">API サーバーが DB に書く</div>
    <div class="ba-cell is-gone">夜間のバッチが 1 日 1 回送る</div><div class="ba-cell is-chg">ワーカーがすぐ送る</div>
    <div class="ba-cell is-empty">（なし）</div><div class="ba-cell is-new">キューに積む</div>
  </div>
  <figcaption>変わるのは送る時期だけで、DB への書き方は変えない。</figcaption>
</figure>
```

比べる観点が 3 つ以上あるときは、左に行の名前の列を置く（`.ba` を 3 列にする）。

```css
.ba.has-name { grid-template-columns: minmax(64px, 0.5fr) minmax(0, 1fr) minmax(0, 1fr); }
.ba-name { font-size: 13px; color: var(--muted); align-self: center; }
```

```html
<div class="ba has-name">
  <span class="ba-head"></span><span class="ba-head">今</span><span class="ba-head">案</span>
  <span class="ba-name">本体の依存</span><div class="ba-cell">SDK を直接呼ぶ</div><div class="ba-cell is-chg">PaymentCore を通す</div>
</div>
```

部品どうしの線が要る比較（つなぎ方が変わる）は、2 の SVG を左右に 2 枚並べるか、
1 枚の中で変わる線だけを `is-chg` にする（1 枚の方が比べやすい）。

## 4. 順番のある流れ

手順、リクエストの通り道。番号は、順番に意味があるときだけ付ける。
PC では左から右、スマホの幅では上から下に並び替わる。

```css
.flow { list-style: none; margin: 0; padding: 0; display: flex; gap: 28px; flex-wrap: wrap; }
.flow > li { position: relative; flex: 1 1 140px; min-width: 0; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font-size: 14px; }
.flow > li.is-chg { background: var(--chg-soft); border-color: var(--chg); }
.flow > li + li::before { content: "→"; position: absolute; left: -22px; top: 50%; transform: translateY(-50%); color: var(--muted); }
.flow-sub { display: block; font-size: 12px; color: var(--muted); }
@media (max-width: 560px) {
  .flow { flex-direction: column; gap: 22px; }
  .flow > li { flex: none; } /* 縦に並べると flex-basis が高さになり、箱が 140px に伸びる */
  .flow > li + li::before { content: "↓"; left: 50%; top: -20px; transform: none; }
}
```

```html
<figure>
  <ol class="flow">
    <li>受け付ける<span class="flow-sub">API サーバー</span></li>
    <li class="is-chg">キューに積む<span class="flow-sub">新しい</span></li>
    <li class="is-chg">取り出して送る<span class="flow-sub">ワーカー</span></li>
    <li>結果を記録する<span class="flow-sub">DB</span></li>
  </ol>
  <figcaption>色の付いた 2 つが、今は夜間のバッチがまとめてしている仕事。</figcaption>
</figure>
```

箱の中は 1 語か 1 句にする。説明が要る段は、図の下に番号つきの表を置く（長ければ折りたたみに入れる）。
段が 6 つを超えて PC の幅で 1 行に収まらないときは、横に並べるときだけ `flex-basis` を 72px に下げる。
スマホの幅の縦並びでも効く場所に書くと、`flex-basis` が箱の高さになる。

```css
@media (min-width: 561px) { .flow.is-long > li { flex-basis: 72px; } }
```

## 5. 時期

横軸に時期、縦に作業。色の付いたマスは「できる時期」か「する時期」かを図の説明で言う。

```css
.tl { display: grid; grid-template-columns: minmax(90px, 160px) repeat(4, minmax(0, 1fr)); gap: 4px; font-size: 13px; }
.tl > span { padding: 5px 4px; border-radius: 6px; text-align: center; min-width: 0; overflow-wrap: anywhere; }
.tl .tl-name { text-align: left; }
.tl .tl-head { font-weight: 600; color: var(--muted); }
.tl .tl-on { background: var(--accent-soft); color: var(--accent); }
.tl .tl-chg { background: var(--chg-soft); color: var(--chg); }
```

```html
<figure>
  <div class="tl">
    <span class="tl-name"></span><span class="tl-head">1 月</span><span class="tl-head">2 月</span><span class="tl-head">3 月</span><span class="tl-head">4 月</span>
    <span class="tl-name">キューを作る</span><span class="tl-on">作る</span><span></span><span></span><span></span>
    <span class="tl-name">両方で送る</span><span></span><span class="tl-on">並行</span><span class="tl-on">並行</span><span></span>
    <span class="tl-name">バッチを消す</span><span></span><span></span><span></span><span class="tl-chg">消す</span>
  </div>
  <figcaption>色の付いたマスは予定で、決まった日付ではない。</figcaption>
</figure>
```

## 6. 選択肢の比較: 表

行 = 選択肢、列 = 観点。セルは `cell` の上限（SKILL.md の表）まで。推す案の行に印を付け、理由を列の 1 つにする。
観点が 5 つを超えるときは、判断に効く 3〜4 個だけを表に出し、残りは折りたたみに入れる。
列が 2 つの表には `min-width` を付けない（スマホの幅で、2 列目が横に動く箱の外に隠れる）。

```html
<figure>
  <div class="scroll">
    <table>
      <thead><tr><th>案</th><th>成り立つ条件</th><th>壊れやすい所</th><th>判断</th></tr></thead>
      <tbody>
        <tr class="is-pick"><td>キューに移す</td><td>ワーカーを 1 つ動かせる</td><td>二重に送る</td><td>推す（送る時期を選べる）</td></tr>
        <tr><td>バッチを 1 時間ごとにする</td><td>今の仕組みのまま</td><td>最大 1 時間遅れる</td><td>遅れが残る</td></tr>
      </tbody>
    </table>
  </div>
  <figcaption>2 つの案の比較。推す案に色を付けた。</figcaption>
</figure>
```

案が 3 つで観点が案より多いときは、向きを変えて行 = 観点、列 = 案にする（列の見出しに「A. …」と案の名前を書く）。
表の下に、案を選んだ場合の順番を 4 の流れの図で置く（「A を選んだときの順番」）。

```css
table { border-collapse: collapse; width: 100%; min-width: 560px; font-size: 14px; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--line); }
tr.is-pick td { background: var(--accent-soft); }
```

## 7. 確かさのラベルと、根拠の折りたたみ

実行して確かめたこと・読んだだけのこと・推定・未確認を、文の後ろのラベルで分ける。
ラベルは 4 種類だけにし、ページの中で言い方を変えない。

```css
.lbl { font-size: 11.5px; font-weight: 600; padding: 1px 7px; border-radius: 4px; white-space: nowrap; }
.lbl.is-run { background: var(--ok-soft); color: var(--ok); }
.lbl.is-read { background: var(--accent-soft); color: var(--accent); }
.lbl.is-guess { background: var(--chg-soft); color: var(--chg); }
.lbl.is-unknown { border: 1px dashed var(--muted); color: var(--muted); }
details { border: 1px solid var(--line); border-radius: 10px; padding: 10px 14px; background: var(--surface); }
summary { cursor: pointer; font-weight: 600; }
```

```html
<li>キューは 1 秒に 500 件を受けられる <span class="lbl is-run">実行した</span></li>
<li>再送は 3 回まで <span class="lbl is-read">設定を読んだ</span></li>
<details>
  <summary>根拠（測定の手順と結果）</summary>
  <p>…細かい根拠はここに書く。上限の字数に数えない…</p>
</details>
```

確かめたら、ラベルを書き換える（推定 → 実行した）。表のラベルと、図の説明の中のラベルの両方を直す。

文の量が `page-prose` を超えたら、相手に聞くことと未確認の一覧を折りたたみに入れ、summary に件数を書く
（「相手に確かめたいこと（2 点）」）。採らない案や「こういう案もある」程度の案は、ページの最後の折りたたみに入れる。
折りたたみだけの節でも、summary の字数は `figure-first` に数えられ、上限を超えると落ちる。検査の側の課題で、今は summary を短くして避ける。

## 8. 画像を埋め込む

公開先は外の画像を読めない（`<img src="https://…">` は表示されない）。画像は data: の URL で埋め込む。

- スクリーンショットは幅 1200px 以下に縮め、JPEG（写真や画面）か PNG（線と文字だけの図）にする。1 枚は `external` の上限（limits.json の `data_uri_max`。base64 の長さ）以下、ページ全体で 2MB 以下を目安にする。
- macOS では `sips -Z 1200 -s format jpeg -s formatOptions 70 in.png --out out.jpg` で縮め、`base64 -i out.jpg` の結果を `<img src="data:image/jpeg;base64,…">` に入れる。
- 画像の中の文字に説明を任せない。何を見ればよいかを `<figcaption>` に書き、`alt` にも同じことを書く。
- 線と箱で描ける図は、画像にせず SVG で描く（暗いテーマで色が変わらず、拡大しても崩れないため）。

## 9. 図と番号で対応させたコード

置き場所が 2 か所以上あるコードは、置き場所ごとに 1 枚のカードにする。決まり（検査の ID は SKILL.md の 3）:

- カードの見出しに、図の箱と同じ番号・置き場所（パッケージやファイル）・一言の役割を書く（`code-block`、`code-number`）。
- 新しく作る所のカードは、見出しに図と同じ色（`is-chg`）を付ける。
- `<code>` に `language-…` の class を付け、highlight.js で色を付ける（`code-color`）。
  コマンドや出力は `<pre>` だけで書くか `class="nohighlight"` を付け、色分けしない。
- 色は `.hljs-…` の class に `:root` の変数を当てる。highlight.js のテーマの CSS は外の stylesheet になり、`external` で落ちる。
- 節の頭に、出どころを 1 行で書く（「案で、コンパイルしていない。番号は上の図と同じ」）。
- 既にあるファイルに足す所は `language-diff` にし、足す行を `+` で書く。

```css
:root { --code-bg: #f7f9fc; --code-kw: #8a3ea8; --code-type: #1f6f8b; --code-str: #2b7a55; }
/* 暗いテーマ（2 か所）: --code-bg: #141a23; --code-kw: #d59cf0; --code-type: #7fc8e0; --code-str: #75cfa5; */
.code-card { padding: 0; gap: 0; overflow: hidden; }
.code-head { display: flex; align-items: center; gap: 10px; padding: 8px 14px; border-bottom: 1px solid var(--line); font-size: 13px; font-weight: 600; }
.code-head.is-chg { background: var(--chg-soft); }
.code-head small { font-weight: 400; color: var(--muted); font-size: 12px; }
.num { flex: none; width: 22px; height: 22px; border-radius: 50%; background: var(--accent); color: var(--surface); font-size: 12.5px; font-weight: 600; display: inline-flex; align-items: center; justify-content: center; }
.code-card .scroll { background: var(--code-bg); padding: 12px 14px; }
pre { margin: 0; font-size: 12.5px; line-height: 1.55; }
pre code { font-family: ui-monospace, "SF Mono", Menlo, monospace; white-space: pre; }
.hljs-keyword, .hljs-literal, .hljs-built_in { color: var(--code-kw); }
.hljs-type, .hljs-title, .hljs-title.class_, .hljs-title.function_ { color: var(--code-type); }
.hljs-string, .hljs-number, .hljs-addition { color: var(--code-str); }
.hljs-deletion { color: var(--chg); }
.hljs-comment { color: var(--muted); }
```

```html
<p class="meta">案で、コンパイルしていない。番号は上の図と同じ。</p>
<figure class="code-card">
  <div class="code-head is-chg"><span class="num">1</span><span>PaymentCore <small>PaymentKit。SDK を知らない</small></span></div>
  <div class="scroll"><pre><code class="language-typescript">export interface PaymentClient {
  charge(amount: Money, method: MethodId): Promise&lt;Receipt&gt;;
}</code></pre></div>
</figure>
<!-- ページの最後に 1 回。highlight.min.js（common の版）は typescript・swift・kotlin・diff・json などを含む -->
<script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/highlight.min.js"></script>
<script>if (window.hljs) { document.querySelectorAll("pre code[class*=language-]").forEach(function (el) { window.hljs.highlightElement(el); }); }</script>
```

common の版に無い言語は、`languages/<言語>.min.js` を同じ版で足す。

## 10. 画像と説明の 2 カラム、画像の上の番号付きの枠

画面の画像を状態ごとに見せるときの形。決まり（検査の ID は SKILL.md の 3）:

- 1 つの状態を 1 つの `<figure>`（1 行）にする。左に画像、右に項目名と値の表（状態・いつ・できる操作など）。状態の名前は `<b>` で太字にする。
- 行はまとめて 1 つの `.shots` に入れ、細い線で区切る。右の表が説明を兼ねるので、行ごとの `<figcaption>` は無くてよい。
- 画像の無い状態も行を残し、`.shot-empty`（破線の空の枠）に「画像なし」と理由を書く。
- 部品の内訳は、別の行に同じ画像を置き、`.mark` の枠を重ねる。右に同じ番号の表を置き、番号の組を枠と表で同じにする（`image-number`）。
- 枠は `left`・`top`・`width`・`height` を画像に対する % で書く。`position: relative` の `.shot` には余白も枠線も付けず、画像の大きさとぴったり同じにする（余白があると、% が画像からずれる）。
- 枠の種類は、線の形（新規は実線、既存は破線、デザインシステムは点線）と色の両方で分ける。凡例は `.shots` の上に 1 行で置く。番号の丸は種類の色にする。
- 画像は暗いテーマでも明るいままなので、画像の上の枠と番号は `--mark-…` の変数で描き、暗いテーマで定義し直さない。表と凡例の色は `--kind-…` にして、暗いテーマで明るくする。
- 表は番号・部品・定義したファイル・種類の 4 つのセルにし、CSS の grid でファイルを部品の下の段に置く。1 つのセルにまとめると `cell` の上限を超えやすい。
- 画像の枠の % は、画像を作った画面で要素の位置を測って決める（例: headless の Chrome で `getBoundingClientRect()` を画像の大きさで割る）。目で合わせない。
- 画像は 8 の手順で縮め、data: の URL にする。同じ画像を 2 行で使うと、ページの大きさも 2 倍になる。

```css
:root {
  --kind-new: #2459a6; --kind-old: #b4521d; --kind-ds: #4b5563;
  --mark-new: #2459a6; --mark-old: #b4521d; --mark-ds: #4b5563; --mark-on: #ffffff;
}
/* 暗いテーマ（2 か所）: --kind-new: #84b1ef; --kind-old: #f2a774; --kind-ds: #b7c0cc; （--mark-… は定義し直さない） */
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; font-size: 13px; color: var(--muted); }
.kind { font-size: 12px; padding: 0 7px; border-radius: 4px; border: 1.5px solid; white-space: nowrap; }
.kind.is-new { color: var(--kind-new); border-style: solid; }
.kind.is-old { color: var(--kind-old); border-style: dashed; }
.kind.is-ds { color: var(--kind-ds); border-style: dotted; }
.shots { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 0 16px; }
.shots > figure { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); gap: 12px 24px; align-items: start;
  background: none; border: 0; border-radius: 0; padding: 16px 0; }
.shots > figure + figure { border-top: 1px solid var(--line); }
.shot-frame { border: 1px solid var(--line); border-radius: 8px; padding: 12px; }
.shot { position: relative; }
.shot img { display: block; width: 100%; height: auto; }
.shot-empty { border: 1.5px dashed var(--line); border-radius: 8px; min-height: 120px; padding: 16px;
  display: flex; align-items: center; justify-content: center; text-align: center; color: var(--muted); font-size: 13px; }
.mark { position: absolute; box-sizing: border-box; border: 2px solid var(--mark-new); border-radius: 3px; }
.mark.is-old { border: 2px dashed var(--mark-old); }
.mark.is-ds { border: 2px dotted var(--mark-ds); }
.num { width: 20px; height: 20px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600; background: var(--kind-new); color: var(--surface); }
.num.is-old { background: var(--kind-old); }
.num.is-ds { background: var(--kind-ds); }
.mark .num { position: absolute; left: -11px; top: -11px; background: var(--mark-new); color: var(--mark-on); box-shadow: 0 0 0 2px var(--mark-on); }
.mark.is-old .num { background: var(--mark-old); }
.mark.is-ds .num { background: var(--mark-ds); }
.kv, .parts { min-width: 0; }
.kv th { width: 7em; color: var(--muted); font-weight: 400; white-space: nowrap; }
.parts tr { display: grid; grid-template-columns: 28px minmax(0, 1fr) auto; gap: 2px 10px; padding: 8px 0; border-bottom: 1px solid var(--line); }
.parts th, .parts td { padding: 0; border: 0; }
.parts td.path { grid-column: 2 / 4; grid-row: 2; }
.parts td.type { grid-column: 3; grid-row: 1; }
.parts code { font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 12.5px; overflow-wrap: anywhere; }
@media (max-width: 640px) { .shots > figure { grid-template-columns: minmax(0, 1fr); } }
```

`.kv, .parts { min-width: 0; }` は、6 の `table` の `min-width` を打ち消す（残すと右の列の中で横に動き、種類の列が隠れる）。表は `.scroll` には入れる（`scroll-box`）。

```html
<p class="legend">部品の枠: <span class="kind is-new">新規</span><span class="kind is-old">既存</span><span class="kind is-ds">デザインシステム</span></p>
<div class="shots">
  <figure>
    <div class="shot-empty">画像なし。読み込み中の場面は撮っていない</div>
    <div class="scroll"><table class="kv"><tbody>
      <tr><th scope="row">状態</th><td><b>読み込み中</b></td></tr>
      <tr><th scope="row">いつ</th><td>画面を開いてから、設定が届くまで</td></tr>
      <tr><th scope="row">できる操作</th><td>なし</td></tr>
    </tbody></table></div>
  </figure>
  <figure>
    <div class="shot-frame"><div class="shot">
      <img src="data:image/jpeg;base64,…" alt="読み込みに失敗した画面の部品に、番号付きの枠を重ねたもの">
      <span class="mark" style="left: 0%; top: 0%; width: 100%; height: 100%"><span class="num">1</span></span>
      <span class="mark is-ds" style="left: 4.4%; top: 69.5%; width: 91.1%; height: 21%"><span class="num">2</span></span>
    </div></div>
    <div class="scroll"><table class="parts">
      <thead><tr><th>番号</th><th>部品と、定義したファイル</th><th>種類</th></tr></thead>
      <tbody>
        <tr><td><span class="num">1</span></td><td><code>SettingsErrorContent</code></td>
          <td class="path"><code>ui/settings/SettingsErrorContent.kt</code></td><td class="type"><span class="kind is-new">新規</span></td></tr>
        <tr><td><span class="num is-ds">2</span></td><td><code>PrimaryButton</code></td>
          <td class="path"><code>designsystem/button/Button.kt</code></td><td class="type"><span class="kind is-ds">デザインシステム</span></td></tr>
      </tbody>
    </table></div>
  </figure>
</div>
```

1 つの部品を画像の上で何か所も囲むとき（同じ部品が並ぶ行など）は、どの枠にも同じ番号を付け、表には 1 行だけ書く。
2 つの枠の左上の角が重なるときは、内側の枠の番号を `right: -11px; left: auto;` で右上に移す。
