---
name: slide-craft
description: スライド（PowerPoint）を作る・作り込む手順。構成の決め方、タイトルと文章の書き方、内容に合うレイアウトと図解の選び方、キャンバスの型、結果（to_fix / to_polish）と pptx_view を使った仕上げ方。
---

# スライドを作る・作り込む（アプリ内蔵の手順）

依頼文の指定、依頼者が `$名前` で指定したスキル、会社テンプレートがこの手順と食い違うときは、そちらに従う。

## 1. 書く前に決める

1. 読み手と目的を1文で書く（誰が、これを見て、何を決める・知るのか）。
2. 資料全体の結論を1文で書く。
3. スライドごとの「言いたいこと」を1文ずつ並べる。それを順に読んで話が通ることを確かめてから、中身を作る。
4. 枚数は指定に従う。指定がなければ、説明する資料は持ち時間1〜2分に1枚、読んでもらう資料は5〜12枚を目安にする。
5. 並べ方の基本は、表紙 → 要約（結論と要点3つ）→ 本編 → まとめと次の一手。本編が6枚を超えるなら section で区切る。
6. 数字と事実は、確認できたものだけを書く。出典（資料名とページ）は、そのスライドの本文の最後の行に書く。

## 2. タイトルと文章

- タイトルには、見出しではなく「言いたいこと」を書く。×「売上の推移」 ○「売上は3年で1.8倍に伸びた」。1行、30字以内。
- 1枚に言いたいことは1つ。入りきらないときは、字を小さくせず、スライドを分けるか言葉を削る。
- 箇条書きは3〜5行、1行は25字以内。文末の形（体言止め／です・ます）をそろえる。
- 同じものは、資料の最初から最後まで同じ言葉で呼ぶ。
- 強調（色・太字）は1枚に1か所だけ。

## 3. 内容に合う形を選ぶ

箇条書き（bullets）は最後の手段。次の表で内容に合う形を先に探す。箇条書きのスライドが2枚続いたら、どちらかを別の形に変える。

| 伝えたいこと | 使う形 |
|---|---|
| 大事な数字1つ | `kpi` |
| 大事な数字2〜4つ | canvas「数字の並び」 |
| 数の比較・推移・内訳 | `chart`（比較は bar / column、推移は line、内訳は pie で5項目まで） |
| 細かい値の一覧 | `table`（6行・5列まで。多いときは分ける） |
| 2つを並べて比べる | `two_column`。変化を見せるなら canvas「いま→これから」 |
| 要点・打ち手・特徴が2〜4つ | canvas「カード」 |
| 手順・段階 | canvas の `steps`。分かれ道があるなら `flow` |
| 日程 | `timeline`。期間の重なりは `gantt` |
| 組織・分類 | `tree` |
| 2つの軸での位置づけ | `matrix` |
| 繰り返し／積み上げ／絞り込み | `cycle`／`pyramid`／`funnel` |
| 写真・画面・保存した図 | `image` |

## 4. キャンバスの型

キャンバスは横1600×縦900。タイトルを出すスライドでは、図形を x=80〜1520、y=250〜800 の中に置く。`row`・`column`・`grid` に入れた図形には場所を書かない（`weight` で取り分を変える）。色は色名（accent, accent2, text, muted, panel, background）で書き、色コードを増やさない。次の型は、言葉と数を入れ替えてそのまま使える。

**カード**（要点が3つ。2つ・4つのときは図形の数を変える）。背景の row に中身の row を重ねる。中身の row は、背景より x と y を +40、w と h を −80、gap を +80 にする。

```json
{"title": "3つの打ち手で残業を2割減らす", "shapes": [
  {"type": "row", "x": 80, "y": 260, "w": 1440, "h": 500, "gap": 40, "shapes": [
    {"type": "round_rect", "fill": "panel", "line": "none", "radius": 8},
    {"type": "round_rect", "fill": "panel", "line": "none", "radius": 8},
    {"type": "round_rect", "fill": "panel", "line": "none", "radius": 8}]},
  {"type": "row", "x": 120, "y": 300, "w": 1360, "h": 420, "gap": 120, "shapes": [
    {"type": "column", "shapes": [
      {"type": "icon", "name": "clock", "weight": 3},
      {"type": "text", "text": "会議を30分に", "size": 28, "bold": true, "align": "center", "weight": 2},
      {"type": "text", "text": "議題を事前に共有し、決めることだけを扱う", "size": 18, "color": "muted", "align": "center", "valign": "top", "weight": 3}]},
    {"type": "column", "shapes": [
      {"type": "icon", "name": "refresh", "weight": 3},
      {"type": "text", "text": "承認を2段に", "size": 28, "bold": true, "align": "center", "weight": 2},
      {"type": "text", "text": "5段ある承認を、課長と部長の2段にまとめる", "size": 18, "color": "muted", "align": "center", "valign": "top", "weight": 3}]},
    {"type": "column", "shapes": [
      {"type": "icon", "name": "laptop", "weight": 3},
      {"type": "text", "text": "集計を自動に", "size": 28, "bold": true, "align": "center", "weight": 2},
      {"type": "text", "text": "月次の手集計をやめ、入力から帳票まで一度で作る", "size": 18, "color": "muted", "align": "center", "valign": "top", "weight": 3}]}]}]}
```

**数字の並び**（大きい数字、その名前、補足の3段）。

```json
{"title": "主要3指標はすべて計画を上回った", "shapes": [
  {"type": "row", "x": 80, "y": 290, "w": 1440, "h": 360, "gap": 40, "shapes": [
    {"type": "column", "shapes": [
      {"type": "text", "text": "128億円", "size": 60, "bold": true, "color": "accent", "align": "center", "weight": 3},
      {"type": "text", "text": "売上高", "size": 24, "bold": true, "align": "center"},
      {"type": "text", "text": "計画比 +6%", "size": 18, "color": "muted", "align": "center", "valign": "top"}]},
    {"type": "column", "shapes": [
      {"type": "text", "text": "9.4%", "size": 60, "bold": true, "color": "accent", "align": "center", "weight": 3},
      {"type": "text", "text": "営業利益率", "size": 24, "bold": true, "align": "center"},
      {"type": "text", "text": "計画比 +1.2pt", "size": 18, "color": "muted", "align": "center", "valign": "top"}]},
    {"type": "column", "shapes": [
      {"type": "text", "text": "412社", "size": 60, "bold": true, "color": "accent", "align": "center", "weight": 3},
      {"type": "text", "text": "取引先数", "size": 24, "bold": true, "align": "center"},
      {"type": "text", "text": "前年比 +38社", "size": 18, "color": "muted", "align": "center", "valign": "top"}]}]},
  {"type": "text", "x": 80, "y": 730, "w": 1440, "h": 50, "text": "出典：2026年度決算短信 p.3", "size": 14, "color": "muted"}]}
```

**いま→これから**（変わる前を panel、変わった後を accent で見せる）。

```json
{"title": "申請から承認まで、5日が1日になる", "shapes": [
  {"type": "round_rect", "x": 80, "y": 280, "w": 600, "h": 460, "fill": "panel", "line": "none", "radius": 8,
   "text": "いま\n\n紙の申請書を回覧\n承認は5段\n平均5日", "size": 24},
  {"type": "arrow_right", "x": 740, "y": 460, "w": 120, "h": 100, "fill": "accent", "line": "none"},
  {"type": "round_rect", "x": 920, "y": 280, "w": 600, "h": 460, "fill": "accent", "line": "none", "radius": 8,
   "text": "これから\n\n画面で申請\n承認は2段\n平均1日", "size": 24, "bold": true}]}
```

**手順と説明**（`steps` の下に、同じ数の説明を row で並べる）。

```json
{"title": "導入は4つの段階で進める", "shapes": [
  {"type": "steps", "x": 80, "y": 300, "w": 1440, "h": 150, "items": ["現状の把握", "1部署で試行", "全社へ展開", "定着と見直し"]},
  {"type": "row", "x": 80, "y": 480, "w": 1440, "h": 160, "gap": 20, "shapes": [
    {"type": "text", "text": "4月\n業務と時間を計る", "size": 18, "color": "muted", "align": "center", "valign": "top"},
    {"type": "text", "text": "5〜6月\n経理部で試す", "size": 18, "color": "muted", "align": "center", "valign": "top"},
    {"type": "text", "text": "7〜9月\n部ごとに切り替える", "size": 18, "color": "muted", "align": "center", "valign": "top"},
    {"type": "text", "text": "10月〜\n四半期ごとに効果を確認", "size": 18, "color": "muted", "align": "center", "valign": "top"}]}]}
```

- 同じ役割の文字は同じ大きさにする（見出し 24〜28、説明 18、出典 14）。18 より小さい説明は書かない。
- アイコン（`icon`）は、カードや見出しに1つずつ、同じ大きさ・同じ色で使う。飾りとして散らさない。
- 図形をそろえるときは座標を計算せず、`arrange`（align / distribute / same）を使う。

## 5. 作って、確かめて、直す

1. `pptx_write` で全体を1回で書く。theme は資料に1つ（白基調は paper、濃い背景は midnight、暖色は sand）。会社テンプレートを使うときは theme・colors・fonts を書かない。
2. 結果を必ず読む。
   - `to_fix`：はみ出し・重なり・入りきらない文字。すべて直す。
   - `adjusted`：文字を縮めた、次のスライドへ送った、という知らせ。言葉を削るかスライドを分ける。
   - `to_polish`：直すと仕上がりが良くなる点。直す。
3. `pptx_view` が使えるときは、表紙と、図のあるスライドを見て確かめる。
4. 直すときは `pptx_edit` で、そのスライド（replace / set）かその図形（shape の set）だけを直す。全体を書き直さない。
5. 直したら結果をもう一度読む。`to_fix` が無くなるまで続ける。3回直しても残るものは、形を単純にする（図形を減らす、言葉を削る）。

## 6. 渡す前に確かめる

- スライドのタイトルだけを順に読んで、話が通る。
- どのスライドも言いたいことは1つで、タイトルがそれを言っている。
- 箇条書きだけのスライドが続いていない。
- 数字に単位と時点があり、出典がある。確認していない数字はない。
- 言葉・色・文字の大きさが、スライドの間でそろっている。
- `to_fix` が残っていない。
- 報告には、作ったファイル、確かめたこと、確かめられなかったこと（PowerPoint での見え方など）を書く。

## 7. しないこと

- 字を小さくして1枚に詰め込む。
- 色や書体を増やす。
- 意味のない飾り（図形・アイコン・絵）を足す。
- 確認していない数字で表やグラフを作る。
