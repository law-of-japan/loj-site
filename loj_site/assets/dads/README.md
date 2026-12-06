# デジタル庁デザインシステムから取り込んだファイル

本サイト（閲覧サイト）の見た目は、[デジタル庁デザインシステム](https://design.digital.go.jp/dads/)（DADS）に基づく。ここには、DADSが公開するファイルのうち、本サイトが使うものを変えずに置く。生成の処理（`build.py`）が、`site.css`の前に結合してページに埋め込む。

| ファイル | 取得元 | 版 | ライセンス |
|---|---|---|---|
| `tokens.css` | [digital-go-jp/design-tokens](https://github.com/digital-go-jp/design-tokens) の `examples/tokens.css` | タグ `v2.1.0`（commit `f4127b6d85e9b8fb698ea849c20fb15b6215521a`） | MIT（[LICENSE](LICENSE)） |

- ここのファイルは編集しない。本サイトに合わせる調整は`site.css`で行う。
- `site.css`は、ここにあるトークン（`--color-primitive-*`、`--color-neutral-*`など）を、意味の名前の変数（`--ink`、`--accent`など）から参照する。
- コンポーネント（メニューリスト、ドロワー、入力欄、注釈ブロック、チップラベル、ディスクロージャー、テーブルなど）は、[HTML版のコードスニペット](https://github.com/digital-go-jp/design-system-example-components-html)（MIT）を取り込まず、その寸法・状態・見た目の規則を`site.css`に書き直して当てている。スニペットのCSSは色を`--color-primitive-*`で直に指定しており、そのままでは暗い配色に従わないためである。`site.css`の該当する規則には、元のコンポーネントの名前をコメントで添えている。参照したスニペットはcommit `bd70c65891c50cdea00897baebb7f269d3635cb6` のものである。
- 暗い配色（`prefers-color-scheme: dark`）は、DADSに定義がないため、本サイトが独自に、ここにあるトークンから選んで組んでいる。主な色の組のコントラスト比は、`tests/test_contrast.py`で確かめる。

## 更新の手順

1. design-tokensの新しいタグを選び、そのタグの `examples/tokens.css` と `LICENSE` を取得して、ここのファイルを置き換える。

   ```sh
   gh api "repos/digital-go-jp/design-tokens/contents/examples/tokens.css?ref=<タグ>" --jq .content | base64 -d > loj_site/assets/dads/tokens.css
   gh api "repos/digital-go-jp/design-tokens/contents/LICENSE?ref=<タグ>" --jq .content | base64 -d > loj_site/assets/dads/LICENSE
   ```

2. 上の表のタグとcommitを書き換える。
3. `python -m unittest discover -s tests -v` を実行し、トークンの名前や色が変わってコントラストの基準を満たさなくなっていないことを確かめる。
