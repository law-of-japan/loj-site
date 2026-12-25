"""Markdownの見本を版パッケージにし、検査器に通して読む、試験の共通の仕組み。

見本も、サイトが読む正本と同じく、検査（L0・L1）に合格するものに限る。検査器がなければ、使う試験を飛ばす。
`LOJ_REQUIRE_VALIDATOR=1`のとき（CI）は、飛ばさずに失敗させる。
"""

from __future__ import annotations

import functools
import os
import tempfile
import unittest

import yaml

from loj_site import document, validator

PARA = "<!-- loj:paragraph number={} -->\n{}\n<!-- loj:end-paragraph -->\n"
MAIN = "## 第一条\n" + PARA.format(1, "本文。")


def table(rows: list[tuple[str, list]]) -> str:
    """表のMarkdown。`rows`は(行の`key`, セルの列)で、結合したセルは(字, 属性)とする（例: ("第一項", "rowspan=2")）。"""
    out = ["<!-- loj:table number=1 -->"]
    for key, cells in rows:
        out.append(f"<!-- loj:row key={key} -->")
        for cell in cells:
            text, attrs = cell if isinstance(cell, tuple) else (cell, "")
            out += [f"<!-- loj:cell{' ' + attrs if attrs else ''} -->", text, "<!-- loj:end-cell -->"]
        out.append("<!-- loj:end-row -->")
    return "\n".join(out + ["<!-- loj:end-table -->"])


@functools.lru_cache(maxsize=None)
def missing() -> str | None:
    """検査器を使えない理由。使えるならNone。"""
    try:
        validator.find()
    except validator.ValidatorError as e:
        return str(e)
    return None


def needs_validator(cls):
    """検査器がなければ、クラスの試験を飛ばす。`LOJ_REQUIRE_VALIDATOR=1`なら飛ばさない（検査器を探す所で失敗する）。"""
    if os.environ.get("LOJ_REQUIRE_VALIDATOR") == "1" or not missing():
        return cls
    return unittest.skip(missing())(cls)


def manifest(documents: list[tuple[str, str]], supplements: dict[str, str] | None = None,
             appendices: dict[str, str] | None = None, rid: str = "20990101-act-1", title: str = "見本法",
             schema: str = "loj/v1alpha4") -> str:
    """`law.yaml`の文字列。`documents`は(パス, scope)、`supplements`・`appendices`は{key: title}。"""
    data = {"schemaVersion": schema,
            "law": {"id": rid, "title": title, "type": "act", "number": "法律第一号",
                    "promulgatedAt": "2099-01-01", "language": "ja"}}
    for name, items in (("supplements", supplements), ("appendices", appendices)):
        if items:
            data[name] = [{"key": k, "title": t} for k, t in items.items()]
    data["documents"] = [{"path": p, "parent": s} for p, s in documents]
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def read(files: list[tuple[str, str]], supplements: dict[str, str] | None = None,
         appendices: dict[str, str] | None = None) -> list[document.Document]:
    """(scope, Markdown)の並びを版パッケージにして読む。同じscopeを二度書くと、分割したファイルになる。"""
    with tempfile.TemporaryDirectory(prefix="loj-package-") as d:
        docs = [(f"{i}.md", scope) for i, (scope, _) in enumerate(files)]
        texts = {"law.yaml": manifest(docs, supplements, appendices)}
        texts.update({path: md for (path, _), (_, md) in zip(docs, files)})
        for path, text in texts.items():
            with open(os.path.join(d, path), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        return document.read_version(d)[1]


def main(md: str) -> document.Document:
    return read([("main", md)])[0]


def supplement(md: str) -> document.Document:
    return read([("main", MAIN), ("supplement/original", md)], {"original": "制定附則"})[1]


def appendix(md: str, title: str) -> document.Document:
    return read([("main", MAIN), ("appendix/a1", md)], appendices={"a1": title})[1]
