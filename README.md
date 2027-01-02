# loj-site

LoJ（Law of Japan）の正本から、一般の人が法令を読める静的なウェブサイトを作る生成器である。

- 正本（各法令リポジトリと[登録台帳](https://github.com/law-of-japan/loj-registry)）と、編集の層（[loj-notes](https://github.com/law-of-japan/loj-notes)）を読んで、静的なHTMLを作る。
- 本サイトは正本ではない。法令の本文の正は、各法令リポジトリの版パッケージと、その出典（官報等）である。
- 祝日法（`19480720-law-178`）・民法（`18960427-law-89`）・皇室典範（`qzsqt2agfh`）・日本国憲法（`19461103-constitution`）・元号法（`d29fegjvfh`）・国旗及び国歌に関する法律（`9j331epxx7`）・天皇の即位の日及び即位礼正殿の儀の行われる日を休日とする法律（`5gy7yv1btg`）・昭和22年制定の教育基本法（`kfyevv8xbz`）・平成18年制定の教育基本法（`dce95bjpjm`）・明治13年布告の刑法（旧刑法。`yv56z0jf36`）を載せる。民法は、制定時の版（明治31年7月16日施行）から昭和25年法律第123号（精神衛生法）による改正後の版（昭和25年5月1日施行）までを収録した。それより後の改正は収録していないので、収録を確認するまでは今の条文とせず、版ページにだけ本文を出す（[docs/policy.md](docs/policy.md)「収録を確認していない法令」）。皇室典範は、制定時の版から令和8年法律第66号による改正後の版までの四つを収録し、改正の網羅を確認した。日本国憲法・元号法・国旗及び国歌に関する法律・天皇の即位の日及び即位礼正殿の儀の行われる日を休日とする法律・平成18年制定の教育基本法は、制定時の版を収録し、改正がないことを確認した。昭和22年制定の教育基本法は、制定時の版を収録し、平成18年の全部改正まで改正がないことを確認した。今は効力がないので、「最後の条文」として出す（[docs/policy.md](docs/policy.md)「効力のない法令」）。明治13年布告の刑法は、制定時の版と、民法施行法による改正後の版を収録し、明治41年の廃止を記録した。改正の網羅を確認していないので、本文は版ページにだけ出す。廃止の後の適用に特別の定めがあるので、効力がないとは言わない（同「効力のない法令」）。
- 閲覧サイト独自の方針（見せ方と作り方の判断）と、検討中の論点は[docs/policy.md](docs/policy.md)にある。

## 作るもの

| 画面 | URL | 中身 |
|---|---|---|
| 入口のページ | `/` | LoJ全体の入口。文言とリンクは`loj_site/entry.yaml`にある |
| 法令の一覧 | `/laws/` | 収録している法令と、その今の条文の施行日 |
| 法令ページ | `/laws/{Record ID}/` | 題名、施行前の改正の知らせ、今の条文の全文（長い法令は、編・章・節で畳んだ目次）、改正の年表、収録確認日 |
| 条ページ | `/laws/{Record ID}/text/{ノードID}/` | 一つの条（附則の条・項を含む）の本文と、その条の変遷。パンくずに条の属する編・章・節。附則は`text/supplement/{key}/…`に置く |
| 改正ページ | `/laws/{Record ID}/amendments/{改正法のRecord ID}/` | 一本の改正による変更箇所の一言・概要・新旧対照と施行日 |
| 版ページ | `/laws/{Record ID}/v/{revision_id}/` | ある版の全文と出典。変わらない参照先 |
| 版の中の条 | `/laws/{Record ID}/v/{revision_id}/text/{ノードID}/` | ある版の条と、「今の条文と同じか」の帯 |
| 日付で引く | `/laws/{Record ID}/at/?date=YYYY-MM-DD` | その日に施行されていた版へ移る（ページのJavaScript） |
| 改正法のページ | `/laws/{改正法のRecord ID}/` | この法律が改めた法令の一覧 |
| サイトの説明 | `/about/` | 正本との関係、今の条文の選び方、字体、版の比較の限界、誤りの知らせ方 |

`https://law-of-japan.org/`にGitHub Pagesで公開し（`.github/workflows/pages.yml`）、今の版が施行日に切り替わるよう毎日作り直す（[毎日の作り直し](#毎日の作り直し)）。版ページ・版の中の条・日付で引くページは`noindex`とし、検索エンジンに載せるページは[docs/policy.md](docs/policy.md#検索エンジン)に書いた。

## 作り方

`--root`の下に、法令リポジトリ（Record ID名）・`loj-registry`・`loj-notes`のcheckoutを置く。

```sh
python -m pip install -r requirements.txt
python -m loj_site.validator
python -m loj_site.build --root .. --out dist --base-path ""
python -m http.server 8000 --directory dist
```

- 載せる法令・公開のURL（`origin`・`basePath`）は`config.json`で決める。手元で見るときは`--base-path ""`で上書きする。
- 効力の終わった法令で、最後の版に適用の条件があるものは、終了の後も効力のある規定が残りうるかを、`config.json`の`survivingProvisions`に`true`か`false`で書く。書かないと生成を止める（[docs/policy.md](docs/policy.md#効力のない法令)）。
- 版パッケージは[検査器](#検査器)で検査して読む。載せる版が検査に合格しないとき、表示に対応していない構造があるときは、生成を止める（[docs/policy.md](docs/policy.md#検査と表示できない構造)）。
- 出典のPDF・画像は、共通アーカイブの複製へ直接リンクする。写しは置かない（[docs/policy.md](docs/policy.md#出典の資料)）。
- 今の版は日本時間の今日で選ぶ。`--today YYYY-MM-DD`で変えられる。
- 収録確認日は、法令リポジトリのgitの履歴から読む（`coverage`を今の内容にしたcommitの日）。浅いcheckoutでは正しく出ない。
- 範囲の削除条のように`:`を含むノードIDのページは、Windowsでは作れないので止まる（WSLかCIで作る）。民法（第十四条〜第十八条）や皇室典範（第十二条及び第十三条）が当たるので、公開の設定（`config.json`）のままではWindowsで生成できない。CIでも、生成はLinuxだけで確かめる。

## 毎日の作り直し

- `pages.yml`は、push・`repository_dispatch`（`sources-updated`）のほか、毎日、日本時間の00:23・01:41・03:17に作り直す。時刻を毎時0分から離し、回数を増やすのは、GitHubが定期の実行を遅らせたり飛ばしたりすることがあるためである（[docs/policy.md](docs/policy.md#今の版)）。
- 作り直しが遅れても、施行日を過ぎた版があることは、ページの上の帯で読み手に知らせる。
- 作り直しが失敗すると、issue「サイトの作り直しが失敗した」が立つ（開いていれば、コメントが足される）。直したら閉じる。
- 既定のブランチへの最後のcommitから45日を過ぎると、issue「60日の動きがなく、毎日の作り直しが止まりそう」が立つ。GitHubは、公開リポジトリに60日間動きがないと、定期の実行を止めるためである。止まる前に、既定のブランチへcommitする。issueは、commitのない間に一つだけ立つ（閉じても、次のcommitまでは立て直さない）。
- 止まったら、次のどれかで戻す。止まったかは、Actionsの画面か`gh workflow view pages.yml`で分かる（REST APIのworkflowの`state`が`disabled_inactivity`になる）。
  - Actionsの画面で、Pagesのworkflowを選び、Enable workflowを押す。
  - `gh workflow enable pages.yml --repo law-of-japan/loj-site`
  - 書き込み権限のある人が、`pages.yml`の`cron`の行を変えるcommitをする。
- 戻したら、`gh workflow run pages.yml --repo law-of-japan/loj-site`ですぐ作り直す。

## 構成

| 場所 | 内容 |
|---|---|
| `loj_site/build.py` | 生成の本体。ページ・`sitemap.xml`・`robots.txt`を書く |
| `loj_site/model.py` | 正本・登録台帳・`loj-notes`を読んでまとめる。新旧対照（`compare_units`）、条の変遷（`unit_history`） |
| `loj_site/document.py` | 検査器の意味ASTから、表示のための木（条・項・号・表・分類の見出し・ルビ・図の位置）を作る。表示に対応していない構造では止める |
| `loj_site/dates.py` | 日付の表示（西暦に和暦を添える） |
| `loj_site/templates/` | ページの雛形（Jinja2） |
| `loj_site/assets/` | CSS・JavaScript・アイコン。`dads/`はデジタル庁デザインシステムのトークン（編集しない） |
| `loj_site/history.py` | 履歴マニフェストから掲載する版を選んで施行日の順に並べる（`select`）。今日の日付での今の版（`current`） |
| `loj_site/validator.py` | 検査器（loj-validator）の取得（`fetch`）と、版パッケージを検査して意味ASTを読む処理（`read_ast`） |
| `loj_site/sources.py` | 出典の資料の実体の読み取りと、そのリンク先（共通アーカイブとその複製） |
| `validator.json` | 使う検査器の版と、OSごとのSHA-256 |
| `loj_site/changes.py` | 版とその基礎の版の変更の一覧（`changes`。本則と附則を組ごとに比べる）、概要（`summary`）、変更が小さいときの一言（`headline`） |
| `docs/policy.md` | 閲覧サイトの方針と、検討中の論点 |
| `.github/ISSUE_TEMPLATE/report.yml` | 全ページの下部の「誤りを報告する」から開くフォーム |

## 検査器

版パッケージの検査と意味ASTの読み取りに、[loj-validator](https://github.com/law-of-japan/loj-validator)のリリースのバイナリを使う。版とSHA-256は`validator.json`に固定する。

```sh
python -m loj_site.validator
```

- `.validator/`に取得し、SHA-256が`validator.json`の値と一致したものだけを置く。
- バイナリがあるのは、Linux x86_64・Windows x86_64・macOS arm64である。ほかの環境では、同じ版をソースからビルドし、環境変数`LOJ_VALIDATOR`に実行ファイルのパスを入れる。このときは、SHA-256を比べず、版だけを確かめる。
- 版を上げるときは、リリースの`SHA256SUMS`の値を`validator.json`に写し、版と三つのSHA-256を同じ変更で直す。

## テスト

Python 3.10以上が要る。

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

祝日法の正本で確かめる試験は、checkoutがなければ飛ばす。`tests/test_holiday_law.py`は`../19480720-law-178`（または環境変数`LOJ_HOLIDAY_REPO`）、`tests/test_build.py`は`..`（または`LOJ_ROOT`）の下に`19480720-law-178`・`loj-registry`・`loj-notes`を要る。民法の正本で確かめる試験は、あわせて`18960427-law-89`を要り、Windowsでは飛ばす。皇室典範の正本で確かめる試験は、`qzsqt2agfh`を要り、Windowsでは飛ばす。日本国憲法の正本で確かめる試験は、`19461103-constitution`を要る。元号法の正本で確かめる試験は、`d29fegjvfh`を要る。国旗及び国歌に関する法律の正本で確かめる試験は、`9j331epxx7`を要る。天皇の即位の日及び即位礼正殿の儀の行われる日を休日とする法律の正本で確かめる試験は、`5gy7yv1btg`を要る。昭和22年制定の教育基本法の正本で確かめる試験は、`kfyevv8xbz`を要る。平成18年制定の教育基本法の正本で確かめる試験は、`kfyevv8xbz`と`dce95bjpjm`を要る。明治13年布告の刑法の正本で確かめる試験は、`yv56z0jf36`を要る。

版パッケージを読む試験は、[検査器](#検査器)を取得していなければ飛ばす（環境変数`LOJ_REQUIRE_VALIDATOR=1`のときは、飛ばさずに失敗させる。CIではこうする）。

JavaScriptの振る舞いを確かめる試験（配色の切替は`tests/test_theme.py`、`site.js`は`tests/test_site_js.py`）は、ヘッドレスのChrome（Chromium・Edge）を使う。ブラウザがないときは飛ばす（環境変数`LOJ_REQUIRE_BROWSER=1`のときは、飛ばさずに失敗させる。UbuntuのCIではこうする）。環境変数`LOJ_SKIP_BROWSER=1`のときは、ブラウザがあっても飛ばす。法令にもOSにもよらず、時間がかかる試験なので、WindowsのCIと、毎日の作り直しではこうする。ブラウザは環境変数`LOJ_BROWSER`に実行ファイルのパスを入れて選べる（前の名前の`LOJ_THEME_BROWSER`も読む）。

## GitHub Actions の依存の固定

ワークフローが使う Actions は、`.github/workflows/actions.lock` に記録したコミットで実行されます（[Workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)、[loj-spec#249](https://github.com/law-of-japan/loj-spec/issues/249)）。このファイルは `gh actions-lock` が生成するもので、手で編集しません。

- 準備：`gh extension install github/gh-actions-lock`
- ワークフローを加えたとき、`uses:` を変えたとき：リポジトリの根で `gh actions-lock` を実行し、ワークフローと `actions.lock` の変更を同じPRに含めます。`@v4` のような参照は、`@v4.4.0` のような完全なタグに書き換わります。
- 記録したコミットを上流の新しいコミットへ進めるとき：`gh actions-lock --relock` を実行します。
- `--accept-moved` は、記録したコミットが上流から消えた理由を確かめるまで使いません。
- PRでは、`verify-lockfile` ワークフローが `gh actions-lock --verify` で食い違いを検査します。手元では、`gh actions-lock --verify-local` でネットワークを使わずに確かめられます。
- レビューでは、`actions.lock` の差分で、加わった・変わった依存の `commit` と出所（`owner_id`・`repo_id`）が意図したものかを確かめます。lockfile は意図しない変更を防ぐもので、依存が安全であることを保証するものではありません。

## ライセンス

[MIT](LICENSE)
