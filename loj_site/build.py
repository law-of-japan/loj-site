"""閲覧サイトを作る。

    python -m loj_site.build --root .. --out dist [--base-path /loj-site] [--today 2026-12-06]

`--root`の下に、法令リポジトリ（Record ID名）、`loj-registry`、`loj-notes`があるものとする。
版パッケージは検査器（loj-validator）で検査して読む。先に`python -m loj_site.validator`で取得しておく。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
from dataclasses import dataclass

from jinja2 import Environment, PackageLoader, select_autoescape

from . import changes, dates, model, sources
from .document import Unsupported, outline, to_kanji
from .validator import NotConforming, ValidatorError

HERE = os.path.dirname(os.path.abspath(__file__))
JST = dt.timezone(dt.timedelta(hours=9))
FULL_TEXT_LIMIT = 6000      # 今の条文の本文がこの字数より短い法令は、法令ページに全文を載せる（docs/policy.md）
RECENT_REVISIONS = 3        # 法令ページの改正の年表で、畳まずに見せる新しい版の数（今の版までは必ず見せる）
REPORT_URL = "https://github.com/law-of-japan/loj-site/issues/new?template=report.yml"  # 誤りの知らせ先（docs/policy.md）


@dataclass
class Config:
    origin: str
    base_path: str
    site_name: str
    laws: list[str]
    report_url: str = REPORT_URL    # 誤りを報告するフォーム。`?`を含むこと（サイトは`&page=`で見ていたページのURLを付ける）

    def url(self, *parts: str) -> str:
        """サイト内のパス。末尾に`/`を付ける（ディレクトリのページ）。"""
        path = "/".join(p.strip("/") for p in parts if p)
        return f"{self.base_path}/{path}/" if path else f"{self.base_path}/"

    def abs(self, *parts: str) -> str:
        return self.origin + self.url(*parts)


def load_config(path: str, base_path: str | None) -> Config:
    with open(path, encoding="utf-8") as f:
        c = json.load(f)
    bp = c.get("basePath", "") if base_path is None else base_path
    return Config(c["origin"].rstrip("/"), bp.rstrip("/"), c["siteName"], c["laws"])


def load_registry(root: str) -> dict[str, dict]:
    d = os.path.join(root, "loj-registry", "records")
    out = {}
    if os.path.isdir(d):
        for name in os.listdir(d):
            if name.endswith(".yaml"):
                rec = model.load_yaml(os.path.join(d, name))
                out[rec["id"]] = rec
    return out


class Site:
    def __init__(self, cfg: Config, out: str, today: dt.date):
        self.cfg, self.out, self.today = cfg, out, today
        self.env = Environment(loader=PackageLoader("loj_site", "templates"),
                               autoescape=select_autoescape(["html", "xml"]), extensions=["jinja2.ext.do"],
                               trim_blocks=True, lstrip_blocks=True)
        with open(os.path.join(HERE, "assets", "theme.js"), encoding="utf-8") as f:
            theme_js = f.read()  # inlined into <head>, so that the chosen scheme applies before the page is drawn
        self.env.globals.update(u=cfg.url, jp=dates.jp, kanji=to_kanji, excerpt=model.excerpt, outline=outline,
                                cfg=cfg, today=today, theme_js=theme_js)
        self.sitemap: list[str] = []

    def page(self, template: str, parts: list[str], index: bool, **ctx):
        rel = "/".join(p.strip("/") for p in parts if p)
        if os.name == "nt" and ":" in rel:
            raise SystemExit(f"Windowsでは`:`を含むパスを作れない（WSLかCIで生成する）: {rel}")
        html = self.env.get_template(template).render(
            canonical=self.cfg.abs(*parts), noindex=not index, **ctx)
        d = os.path.join(self.out, *rel.split("/")) if rel else self.out
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        if index:
            self.sitemap.append(self.cfg.abs(*parts))

    def write(self, rel: str, text: str):
        p = os.path.join(self.out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def pending_revs(site: Site, laws: list[model.Law]) -> list[dict]:
    """まだ施行されていない版を、施行日の順に。

    サイトの作り直しが止まったり遅れたりして、ページを作った後にこれらの版の施行日が来たら、
    ページは古い版を今の条文として示したままになる。site.jsが日本時間の今日と比べて、知らせの帯を出す。
    """
    out = [{"date": r.date, "rev_id": r.id, "label": f"{law.title}の{dates.jp(r.date)}施行の版",
            "href": rev_href(site, law, r)}
           for law in laws for r in law.future(site.today)]
    return sorted(out, key=lambda p: p["date"])


def rev_href(site: Site, law: model.Law, rev: model.Rev) -> str | None:
    """版へのリンク先。本文のない版は版ページがないので、改正ページ（なければリンクしない）とする。"""
    if rev.has_text:
        return site.cfg.url("laws", law.rid, "v", rev.id)
    return site.cfg.url("laws", law.rid, "amendments", rev.relation["from"]["id"]) if rev.relation else None


def build_law(site: Site, law: model.Law, registry: dict[str, dict]):
    base = ["laws", law.rid]
    # 今の条文まで揃い、載せる版がある法令だけ検索エンジンに載せる
    idx = law.confirmed and bool(law.revs)
    # 法令ページは、今日の版の本文がないときも載せない。改正ページは記録を出すので載せる（docs/policy.md「本文のない版」）
    idx_law = idx and not law.gap
    # 効力のない法令では、最後の条文の版（docs/policy.md「効力のない法令」）
    cur = law.shown
    amendments = [r for r in law.revs if r.relation]
    url = site.cfg.url
    ctx = dict(law=law, cur=cur, registry=registry, amending_label=lambda r: model.amending_label(r, registry),
               link_cur=lambda i: url(*base, "text", i),
               link_rev=lambda rev: (lambda i: url(*base, "v", rev.id, "text", i)))
    # 今日の日付で中身が変わるページ（法令・条・版）に埋め込む、まだ施行されていない版（docs/policy.md「今の版」）
    pending = pending_revs(site, [law])

    # 法令ページ
    revs = list(reversed(law.revs))         # 新しい順
    # 施行前の版が多くても、今の版までは畳まずに見せる
    cut = max(RECENT_REVISIONS, next((i + 1 for i, r in enumerate(revs) if cur and r.id == cur.id), 0))
    site.page("law.html", base, idx_law, **ctx, pending=pending, preview=model.preview, future=law.future(site.today),
              recent=revs[:cut], older=revs[cut:],
              full=bool(cur) and sum(len(u.node.plain()) for u in cur.units()) < FULL_TEXT_LIMIT)

    # 条ページ（今の版）。効力のない法令では最後の条文で、検索エンジンに載せない（docs/policy.md「検索エンジン」）
    if cur:
        units = cur.units()
        for i, unit in enumerate(units):
            hist = model.unit_history(law, unit.id)
            site.page("unit.html", base + ["text", unit.id], idx and not law.end, **ctx, pending=pending, rev=cur, unit=unit, fixed=False,
                      prev_unit=units[i - 1] if i else None, next_unit=units[i + 1] if i + 1 < len(units) else None,
                      history=hist, here_id=model.here_in(hist, cur))

    # 版ページと、版の中の条。施行日の確定しない版も、ここにだけ出す（docs/policy.md「施行日の確定しない版」）。
    # 本文のない版には作らない（docs/policy.md「本文のない版」）
    for rev in [r for r in law.revs if r.has_text] + law.undated:
        site.page("version.html", base + ["v", rev.id], False, **ctx, pending=pending, rev=rev,
                  text_sources=law.source_refs((rev.data.get("text") or {}).get("sources")))
        units = rev.units()
        for i, unit in enumerate(units):
            same = None
            if cur:
                cu = cur.unit(unit.id)
                same = "absent" if cu is None else "same" if cu.node.content_key() == unit.node.content_key() else "different"
            # 条の変遷は施行日の順に並べるので、施行日の確定しない版の条には出さない
            hist = [] if rev.undated else model.unit_history(law, unit.id)
            site.page("unit.html", base + ["v", rev.id, "text", unit.id], False, **ctx, pending=pending, rev=rev, unit=unit,
                      fixed=True, same=same,
                      prev_unit=units[i - 1] if i else None, next_unit=units[i + 1] if i + 1 < len(units) else None,
                      history=hist, here_id=None if rev.undated else model.here_in(hist, rev))

    # 改正ページ
    for rev in amendments:
        rel = rev.relation
        site.page("amendment.html", base + ["amendments", rel["from"]["id"]], idx, **ctx, rev=rev, rel=rel,
                  compare=model.compare_units(rev.prev, rev) if rev.comparable else None,
                  evidence=law.source_refs(rel.get("evidence")),
                  promulgated=rel.get("promulgated") or {},
                  reason_sources=(rev.reason or {}).get("sources", []), summary_fold=changes.FOLD)

    # 日付で引く（引ける版がないときは作らない）
    if law.revs:
        site.page("at.html", base + ["at"], False, **ctx,
                  # 4つ目は、本文のない版の施行日（site.jsの文に出す）。本文のある版ではNone
                  table=[[r.date, r.id, r.name, None if r.has_text else dates.jp(r.date)] for r in law.revs])


def build_amending_laws(site: Site, laws: list[model.Law], registry: dict[str, dict]):
    """改正法自身のページ: この法律が改めた法令の一覧。全部改正・廃止で効力を終わらせた法令も並べる。"""
    by: dict[str, list] = {}
    for law in laws:
        if law.end:         # 版を作らない改正なので、版の代わりに`None`とする
            by.setdefault(law.end.relation["from"]["id"], []).append((law, None))
        for rev in law.revs:
            if rev.relation:
                by.setdefault(rev.relation["from"]["id"], []).append((law, rev))
    for rid, items in sorted(by.items()):
        if rid in {l.rid for l in laws}:
            continue
        site.page("amending.html", ["laws", rid], all(l.confirmed for l, _ in items),
                  rid=rid, record=registry.get(rid, {}), items=items,
                  label=model.amending_label((items[0][1] or items[0][0].end).relation, registry))


def sample_source(laws: list[model.Law], sample: dict | None) -> dict | None:
    """入口のページに見本として示す原典の頁。`sample`の法令の、その改正法による改正の出典のうち、URLのある最初のもの。

    `sample.source`があれば、その出典（履歴マニフェストの`sources`のid）に限る。出典の並びが変わっても、同じ頁を出すためである。
    """
    if not sample:
        return None
    law = next((l for l in laws if l.rid == sample.get("law")), None)
    rev = next((r for r in law.revs if r.relation and r.relation["from"]["id"] == sample.get("amendment")),
               None) if law else None
    if not rev:
        return None
    refs = [r for r in rev.relation.get("evidence") or [] if not sample.get("source") or r.get("source") == sample["source"]]
    return next((s for s in law.source_refs(refs) if s["uri"]), None)


def build_entry(site: Site, laws: list[model.Law]):
    """入口のページ（/）。LoJ全体の入口で、文言とリンクは entry.yaml にある（docs/policy.md「入口のページ」）。

    収録している法令の一覧は、鎖のそろった法令と、途中の版までの記録だけの法令に分けて、正本から作る。
    今日の日付で中身が変わることは載せない（まだ施行されていない改正、今の条文の版）。
    """
    entry = model.load_yaml(os.path.join(HERE, "entry.yaml"))
    # 実例は、作ったページを指すものだけ出す（実例の法令を載せない設定で、壊れたリンクを出さないため）。
    # 公開の設定で全部が出ることは tests/test_build.py が確かめる
    examples = entry.get("examples")
    if examples:
        examples["items"] = [ex for ex in examples.get("items") or []
                             if os.path.isfile(os.path.join(site.out, *ex["path"].split("/"), "index.html"))]
    listed = [l for l in laws if l.revs]
    site.page("entry.html", [], True, entry=entry, site_label=entry["title"],
              complete=[l for l in listed if l.confirmed], partial=[l for l in listed if not l.confirmed],
              sample=sample_source(laws, entry.get("sources", {}).get("sample")))


def build(root: str, out: str, cfg: Config, today: dt.date, fetch=None):
    """サイトを作る。`fetch`（`sources.fetch`）を渡すと、出典の資料の写しも置く。渡さなければ、通信しない。"""
    registry = load_registry(root)
    notes = os.path.join(root, "loj-notes")
    laws = [model.load_law(root, rid, registry, notes if os.path.isdir(notes) else None, today)
            for rid in cfg.laws]
    referenced = {law.rid: sources.referenced(law.history) for law in laws}
    names = {sha: name for r in referenced.values() for sha, name in r.items()}
    # 取得できずに止まるときに、前に作った`out`が残るよう、消す前に取得する
    files = sources.fit(referenced, fetch(names)) if fetch else {}
    for law in laws:
        law.copies = {sha: (f"{cfg.base_path}/sources/{names[sha]}", os.path.getsize(path)) for sha, path in files.items()}

    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    site = Site(cfg, out, today)

    for law in laws:
        build_law(site, law, registry)
    build_amending_laws(site, laws, registry)
    # 法令の一覧（/laws/）が今日で示し分けるのは、収録を確認した法令の今の条文だけ（docs/policy.md「今の版」）
    site.page("laws.html", ["laws"], True, laws=laws, pending=pending_revs(site, [l for l in laws if l.confirmed]))
    build_entry(site, laws)
    site.page("about.html", ["about"], True)

    for name in ("site.css", "site.js"):
        with open(os.path.join(HERE, "assets", name), encoding="utf-8") as f:
            text = f.read()
        if name == "site.css":
            with open(os.path.join(HERE, "assets", "dads", "tokens.css"), encoding="utf-8") as f:
                text = f.read() + "\n" + text
        site.write(f"assets/{name}", text)
    for name in ("favicon.ico", "favicon.svg", "apple-touch-icon.png", "icon-512.png"):
        shutil.copyfile(os.path.join(HERE, "assets", name), os.path.join(out, name))
    if files:
        os.makedirs(os.path.join(out, "sources"))
    for sha, path in files.items():
        shutil.copyfile(path, os.path.join(out, "sources", names[sha]))
    site.write("404.html", site.env.get_template("404.html").render(canonical="", noindex=True))
    site.write("sitemap.xml", site.env.get_template("sitemap.xml").render(urls=site.sitemap))
    site.write("robots.txt", f"User-agent: *\nAllow: /\nDisallow: {cfg.base_path}/sources/\nSitemap: {cfg.origin}{cfg.base_path}/sitemap.xml\n")
    return laws, site


def main(argv=None):
    p = argparse.ArgumentParser(description="LoJの正本から閲覧サイトを作る")
    p.add_argument("--root", default="..", help="法令リポジトリ・loj-registry・loj-notesがあるフォルダ")
    p.add_argument("--out", default="dist")
    p.add_argument("--config", default=os.path.join(os.path.dirname(HERE), "config.json"))
    p.add_argument("--base-path", help="設定のbasePathを上書きする（手元の確認では空にする）")
    p.add_argument("--today", help="今の版を決める日（YYYY-MM-DD）。既定は日本時間の今日")
    a = p.parse_args(argv)
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(JST).date()
    cfg = load_config(a.config, a.base_path)
    try:
        laws, site = build(a.root, a.out, cfg, today, sources.fetch)
    except (NotConforming, Unsupported, ValidatorError, sources.SourceError) as e:
        # 正本を読む所か、出典の資料を取得する所で止まるので、前に作った`--out`は残る（docs/policy.md「検査と、表示できない構造」）
        raise SystemExit(f"サイトを作らずに止めた: {e}") from e
    for law in laws:
        print(f"{law.rid}: {len(law.revs)}版、今の版 {law.current.id if law.current else '-'}{'（効力なし）' if law.end else ''}", file=sys.stderr)
    print(f"{len(site.sitemap)}ページを検索エンジン向けに出した → {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
