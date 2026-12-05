# loj-site

LoJ（Law of Japan）の正本から、一般の人が法令を読める静的なウェブサイトを作る生成器である。

- 正本（各法令リポジトリと[登録台帳](https://github.com/law-of-japan/loj-registry)）と、編集の層（[loj-notes](https://github.com/law-of-japan/loj-notes)）を読んで、静的なHTMLを作る。
- 本サイトは正本ではない。法令の本文の正は、各法令リポジトリの版パッケージと、その出典（官報等）である。
- 状態: 準備中。サイトを作る部分はまだない。

## 作るもの（予定）

| 画面 | URL | 中身 |
|---|---|---|
| 法令ページ | `/laws/{Record ID}/` | 題名・通称、今の条文の目次、改正の年表、収録を確認した日 |
| 条ページ | `/laws/{Record ID}/text/{ノードID}/` | 一つの条の本文と、その条の変遷 |
| 改正ページ | `/laws/{Record ID}/amendments/{改正法のRecord ID}/` | 一本の改正で変わった箇所の一言・概要・新旧対照と施行日 |
| 版ページ | `/laws/{Record ID}/v/{revision_id}/` | ある版の全文。変わらない参照先 |

GitHub Pagesで公開し、今の版が施行日に切り替わるよう毎日作り直す。

## 今あるもの

loj-view（派生ビューの試作。リポジトリではない）から、閲覧サイトで使う部品を移した。

| 場所 | 内容 |
|---|---|
| `loj_site/history.py` | 履歴マニフェストから掲載する版を選んで施行日の順に並べる（`select`）。今日の日付での今の版（`current`） |
| `loj_site/units.py` | 本文の構造単位（`parse_units`）と、版の間の構造差分（`diff_units`・`diff_document`。条の移動の疑いの検出を含む） |
| `loj_site/changes.py` | 版とその基礎の版の変更の一覧（`changes`）、概要（`summary`）、変更が小さいときの一言（`headline`） |

## テスト

Python 3.10以上が要る。

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

祝日法の正本で確かめる試験（`tests/test_holiday_law.py`）は、`../19480720-law-178`（または環境変数`LOJ_HOLIDAY_REPO`の場所）に正本のcheckoutがなければ飛ばす。

## ライセンス

[MIT](LICENSE)
