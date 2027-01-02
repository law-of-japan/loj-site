# AGENTS.md

このリポジトリで作業するAIエージェント向けの手引きである。利用者向けの説明は[README](README.md)にある。

## このリポジトリ

- LoJの正本から、一般の人が法令を読める静的なウェブサイトを作る生成器である。主な読み手は、gitを知らずに検索やSNSのリンクから来る一般の人である。
- 正本（法令リポジトリ・登録台帳）は「原典で確かめた事実の記録」である。本リポジトリは正本を読むだけで、写しを置かず、書き換えない。
- 生成物は正本ではない。法令の本文の意味を変える加工（言い換え、要約、語の追加・削除）をしない。要約や改正の理由は編集の層（loj-notes）から読み、「LoJによる要約」と明示して、本文と見た目でも区別する。
- 閲覧サイト独自の方針は[docs/policy.md](docs/policy.md)に書く。見せ方の方針を決めたり変えたりしたら、同じ変更で直す。決まっていない論点はissueにして、同書の「検討中の論点」に並べる。
- 本文の構造・番号・ノードIDは、検査器（loj-validator）の意味ASTから読む。Markdownの見出しや`loj:`の印を、生成器で独自に読まない。検査に合格しない版と、表示に対応していない構造では、生成を止める（docs/policy.md「検査と、表示できない構造」）。

## 検査

変更したら、次を実行して成功することを確かめる。

```sh
python -m loj_site.validator
python -m unittest discover -s tests -v
python -m loj_site.build --root .. --out dist --base-path ""
```

- 生成と試験は、出典のPDF・画像を取得しない（共通アーカイブの複製へリンクするだけである）。
- 祝日法の正本で確かめる試験は、`../19480720-law-178`・`../loj-registry`・`../loj-notes`にcheckoutがあるときだけ動く。手元で飛ばされていないことを確かめる。
- 生成したページで内部リンクが壊れていないこと、`id`が重複していないことは`tests/test_build.py`が確かめる。
- 版パッケージを読む試験は、`python -m loj_site.validator`で取得した検査器が要る。Markdownの見本は、`tests/packages.py`で検査器に通して読む。検査に合格しない見本を使わない。ないと飛ばすので、手元で飛ばされていないことを確かめる。CIでは`LOJ_REQUIRE_VALIDATOR=1`で、飛ばさずに失敗させる。
- JavaScriptの試験（`tests/test_theme.py`・`tests/test_site_js.py`）は、ヘッドレスのChrome・Edgeが要る。ないと飛ばすので、手元で飛ばされていないことを確かめる。CIでは、Ubuntuだけで動かし（`LOJ_REQUIRE_BROWSER=1`で、飛ばさずに失敗させる）、Windowsでは飛ばす（`LOJ_SKIP_BROWSER=1`）。
- `site.js`を変えたら、`tests/test_site_js.py`を直す。試験のページは手で書いた小さなページなので、`site.js`の使う印（`data-*`・クラス名）をテンプレートで変えたら、`tests/test_build.py`の印の試験と`tests/test_site_js.py`のページも合わせて直す。
- 生成物（`dist/`）はコミットしない。

## 気を付けること

- 版の突き合わせは位置と`key`による。条の同一性や、改正法による改正箇所を示すものとして表示しない。
- URLのパスは正本の識別子（Record ID、revision_id、ノードID）と機械的に対応させる。`/laws/{Record ID}/`の直下の語（`text`・`amendments`・`v`・`at`）はサイトが決め、ノードIDは必ず`text/`の下に置く。
- 範囲の削除条のノードID（`article/66:68`）は`:`を含む。Windowsではこの名前のディレクトリを作れないので、生成はその場合に止まる（WSLかCIで作る）。民法と皇室典範が当たるので、公開の設定での生成と、これらの試験は、WSLかCIで確かめる。
- 色は`site.css`の意味の変数（`--ink`、`--accent`など）で書き、値はDADSのトークンを参照する。意味の変数や色の組を足したら、暗い配色にも値を与え、`tests/test_contrast.py`の組に加える。
- 本文の文字は正本のまま出す（字体の「國」「條」等も変えない）。Unicode正規化（NFC等）もかけない。かけると、互換漢字（U+FA19等）が統合漢字に変わる。字を変えずに出すことは`tests/test_characters.py`が確かめる。目次の書き出しのような読む助けは、本文と見た目で区別する。
- 使う検査器の版を上げるときは、`validator.json`の版と、三つのOSのSHA-256を同じ変更で直す（README「検査器」）。
- GitHub Actionsのactionは、`uses:`に完全な版のタグ（`@v7.0.1`等）を書き、commitは`.github/workflows/actions.lock`で固定する。`uses:`を変えたら`gh actions-lock`を実行し、`actions.lock`の変更を同じPRに含める。`actions.lock`は手で編集しない（README「GitHub Actions の依存の固定」）。
- 日本語で、である体で書く。
