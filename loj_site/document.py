"""検査器の意味ASTから、本文を表示のための木にする。

版パッケージの本文（Markdownと`loj:`の印）は読まない。構造・番号・ノードIDは、検査器（loj-validator）が出す
意味AST（仕様AST-01・ID-01）による。本文の文字は変えずに持つ。

サイトが表示に対応していない構造は、黙って落とさず`Unsupported`とする（docs/policy.md「検査と、表示できない構造」）。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import yaml

from . import validator

# 分類（編・章・節・款・目）のrank（HEAD-02）
DIVISION_RANKS = {"Part": 1, "Chapter": 2, "Section": 3, "Subsection": 4, "Division": 5}
FRONT = ("EnactStatement", "Toc", "Preamble")      # 本則の前に置く、行のまま出す部分
PREAMBLE = "preamble"      # 前文のノードID（scope以降）
BLOCKS = {"Paragraph": "paragraph", "Item": "item", "Table": "table", "Row": "row", "Cell": "cell",
          "Figure": "figure"}
# 意味ASTのノードの項目のうち、サイトが読むもの。ほかの項目（`role`等）は表示に対応していない
FIELDS = {"kind", "id", "number", "display", "content", "status", "numbering", "key", "rowspan", "colspan",
          "caption", "rubies"}
CELL_SEP = " ｜ "            # 表の行を一つの文字列にするときの、列の区切り
# 種類を限って読む項目と、その種類。ほかの種類に付いていれば、落とさずに止める
ONLY = {"caption": {"Paragraph"},
        "rubies": {"Paragraph", "Item", "Cell", "AppendedMaterial", *FRONT}}
DELETED = "削除"            # 削除条の本文。仕様（HEAD-04）がこの字に限り、意味ASTは`status`だけで示す
APPENDIX_HEADING = re.compile(r"^(#{1,6}) (.+)$")   # 附属資料の中の見出し（本文のMarkdownとして残る。HEAD-03）


class Unsupported(Exception):
    """サイトが表示に対応していない構造がある。"""


@dataclass(frozen=True)
class Ruby:
    """ルビ（loj-spec RUBY-02）。`offset`は、持ち主の`Node.text`の中の親字の始まり（コードポイント単位）。"""

    offset: int
    base: str                         # 親字
    text: str


@dataclass
class Node:
    kind: str                         # article / paragraph / item / table / row / cell / figure / heading / line
    id: str                           # scope以降のノードID（例: main/article/2/paragraph/1）
    number: str = ""
    title: str = ""                   # 条・見出しの見出し文
    text: str = ""                    # 項・号・セル・行の文（本文のまま。ルビは親字だけ。項の見出しは`caption`に分ける）
    caption: str = ""                 # 項の見出し（例: （施行期日）。PARA-02）
    rubies: list[Ruby] = field(default_factory=list)   # `text`の字に付くルビ（出現の順）
    children: list["Node"] = field(default_factory=list)
    level: int = 0                    # 分類でない見出しの段（附則・附属資料の見出しは1）。見た目だけに使う
    rank: int = 0                     # 分類の見出しのrank（編=1〜目=5。HEAD-02）。分類でない見出しは0
    depth: int = 0                    # 見出し・条が入っている見出しの数（分類と、附則の見出し等）
    path: tuple["Node", ...] = ()     # 条・条の外の項が属する分類の見出し（外側から）
    trail: tuple["Node", ...] = ()    # 見出しの所から今いる分類となる見出し（外側から。分類の見出しは自分を含み、
                                      # 分類でない見出しは空）。全文で、今読んでいる分類を示す帯に使う
    rowspan: int = 1                  # セルが占める行・列の数（TABLE-03）
    colspan: int = 1
    columns: list["Node"] = field(default_factory=list, repr=False, compare=False)
                                      # 行の列ごとに、その位置を占めるセル。上の行から続くセルも入る（`_place`）

    @property
    def is_division(self) -> bool:
        return self.kind == "heading" and self.rank > 0

    @property
    def is_deleted(self) -> bool:
        """削除条（「第十二条　削除」、「第十二条及び第十三条　削除」）か。"""
        return self.kind == "article" and any(c.kind == "line" for c in self.children)

    @property
    def has_spans(self) -> bool:
        """結合したセルのある表か。"""
        return any(c.rowspan > 1 or c.colspan > 1 for r in self.children for c in r.children)

    def row_cells(self) -> list["RowCell"]:
        """行の列ごとの字。上や左の欄が続く列には、続く元のセルの字を入れる。版の間で行を比べるのに使う。"""
        out: list[RowCell] = []
        previous = None
        for c in self.columns or self.children:
            above = not any(c is own for own in self.children)
            out.append(RowCell(c.text, c.id, above, above or c is previous, c.rowspan > 1))
            previous = c
        return out

    def segments(self) -> list[tuple[str, str]]:
        """`text`を、(字列, その字列に付くルビ)に分ける。ルビのない所は空文字列とする。"""
        out, pos = [], 0
        for r in self.rubies:
            if r.offset > pos:
                out.append((self.text[pos:r.offset], ""))
            pos = r.offset + len(r.base)
            out.append((self.text[r.offset:pos], r.text))
        if pos < len(self.text):
            out.append((self.text[pos:], ""))
        return out

    @property
    def has_ruby_or_figure(self) -> bool:
        return any(n.rubies or n.kind == "figure" for n in self.walk())

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def plain(self) -> str:
        """比べるための平文。子の文を順につなぐ。表の行は、結合したセルの字を、それが占める行・列のすべてに入れる。"""
        if self.kind == "row":
            return CELL_SEP.join(c.text for c in self.row_cells())
        parts = [self.title] if self.kind in ("article", "heading") and self.title else []
        if self.caption:
            parts.append(self.caption)
        if self.text:
            parts.append(self.text)
        for c in self.children:
            p = c.plain()
            if p:
                parts.append(p)
        return "\n".join(parts)

    def content_key(self) -> tuple:
        """条の中身が同じかを比べる値。平文に、セルごとの結合と、ルビ・図の位置を添える（平文だけでは、違いが分からない）。"""
        return (self.plain(), tuple((n.rowspan, n.colspan) for n in self.walk() if n.kind == "cell"),
                tuple((n.id, tuple(n.rubies)) for n in self.walk() if n.rubies or n.kind == "figure"))


@dataclass
class RowCell:
    """表の行の、一つの列の字。"""

    text: str
    cell: str                         # 字の元のセルのノードID
    above: bool = False               # 上の行のセルが続く列か
    carried: bool = False             # 上の行か左の列のセルが続く列か（この位置に、本文としての字はない）
    shared: bool = False              # 二つ以上の行にまたがるセルの列か


def same_row(a: Node, b: Node) -> bool:
    """二つの版の行が同じか。列ごとの字で比べるので、セルの結合の書き方だけの違いは数えない。

    どちらの版でも同じ上の行のセルが続く列は、字が違っても、その上の行の変更なので、この行の変更としない。
    """
    x, y = a.row_cells(), b.row_cells()
    return len(x) == len(y) and all(
        p.text == q.text or (p.above and q.above and p.cell == q.cell) for p, q in zip(x, y))


def _place(table: Node):
    """表のセルを格子の位置に置き（TABLE-04）、行の`columns`を埋める。表が矩形であることは検査器が確かめている。"""
    below: dict[int, tuple[Node, int]] = {}       # 列 → 上の行から続くセルと、残りの行数
    for row in table.children:
        taken = {i: cell for i, (cell, _) in below.items()}
        below = {i: (cell, left - 1) for i, (cell, left) in below.items() if left > 1}
        col = 0
        for cell in row.children:
            while col in taken:
                col += 1
            for i in range(col, col + cell.colspan):
                taken[i] = cell
                if cell.rowspan > 1:
                    below[i] = (cell, cell.rowspan - 1)
        row.columns = [taken[i] for i in sorted(taken)]


@dataclass
class Document:
    scope: str                        # main / supplement/original 等
    title: str                        # 本則・附則等の表示名（附則は`supplements[].title`）
    children: list[Node] = field(default_factory=list)
    label: str = ""                   # 附則の見出しの原文のラベル（字間を除く。例: 附則）
    note: str = ""                    # 附則が二つ以上あるとき、区別のために添える名前

    @property
    def is_supplement(self) -> bool:
        return self.scope.startswith("supplement/")

    @property
    def group_name(self) -> str:
        """目次と全文で、scopeの組に付ける名前。本則は空文字列とし、附則は見出しのラベルとする。"""
        if self.scope == "main":
            return ""
        if self.is_supplement:
            return (self.label or "附則") + (f"（{self.note}）" if self.note else "")
        return self.title

    @property
    def preamble(self) -> Node | None:
        """前文の最初の行。前文がなければ`None`。"""
        return next((c for c in self.children if c.kind == "line" and c.id == PREAMBLE), None)

    def walk(self):
        for c in self.children:
            yield from c.walk()

    def units(self) -> list[Node]:
        """ページを作る単位: 条、または条の外にある項（附則の項等）。"""
        out = []
        for n in self.walk():
            if n.kind == "article":
                out.append(n)
            elif n.kind == "paragraph" and "/article/" not in n.id:
                out.append(n)
        return out


def _lines(n: dict) -> dict[int, list[Node]]:
    """ノード自身の本文を、`content`の中の位置ごとに、空でない行（`line`のノード）の列にする。行の中の字は変えない。

    `rubies`の`offset`は、自身の本文を出現の順につないだ文字列での位置（RUBY-02）なので、行の中の位置に直す。
    """
    rubies = n.get("rubies") or []
    out: dict[int, list[Node]] = {}
    pos = placed = 0
    for i, c in enumerate(n["content"]):
        if "kind" in c:
            continue
        out[i] = []
        for raw in c["text"].splitlines(keepends=True):
            line = raw.splitlines()[0]
            own = []
            while placed < len(rubies) and rubies[placed]["offset"] < pos + len(raw):
                r = rubies[placed]
                at = r["offset"] - pos
                if at < 0 or line[at:at + len(r["base"])] != r["base"]:
                    raise Unsupported(f"ルビの位置が本文と合わない: {n['id']}")
                own.append(Ruby(at, r["base"], r["text"]))
                placed += 1
            if line.strip():
                out[i].append(Node("line", "", text=line, rubies=own))
            elif own:
                raise Unsupported(f"表示に対応していない構造（空白だけの行のルビ）がある: {n['id']}")
            pos += len(raw)
    if placed != len(rubies):
        raise Unsupported(f"ルビの位置が本文と合わない: {n['id']}")
    return out


def _append(node: Node, lines: list[Node]):
    """行を改行でつないで、ノードの文に加える。"""
    for i, line in enumerate(lines):
        if i:
            node.text += "\n"
        node.rubies += [Ruby(len(node.text) + r.offset, r.base, r.text) for r in line.rubies]
        node.text += line.text


def _check(n: dict):
    extra = set(n) - FIELDS | {k for k, kinds in ONLY.items() if n.get(k) and n["kind"] not in kinds}
    if extra:
        raise Unsupported(f"表示に対応していない項目（{'・'.join(sorted(extra))}）がある: {n['id']}")


class _Reader:
    """一つのscope（本則・附則・附属資料）の意味ASTを、`Document`に読む。"""

    def __init__(self, doc: Document, prefix: str):
        self.doc, self.prefix = doc, prefix
        self.open: list[Node] = []          # 開いている見出し（外側から）

    def id(self, n: dict) -> str:
        return n["id"].removeprefix(self.prefix)

    def divisions(self) -> tuple[Node, ...]:
        return tuple(h for h in self.open if h.is_division)

    def heading(self, title: str, level: int = 1):
        """分類でない見出し（附則・附属資料の見出し）。後の分類・条を中に入れる。"""
        node = Node("heading", "", title=title, level=level)
        self.doc.children.append(node)
        self.open = [node]

    def container(self, n: dict):
        """本則・附則・分類の子を、本文の順に並べる。"""
        for c in n["content"]:
            kind = c.get("kind")
            if kind in DIVISION_RANKS:
                self.division(c)
            elif kind == "Article":
                self.article(c)
            elif kind == "Paragraph":
                node = self.block(c)
                node.path, node.depth = self.divisions(), len(self.open)
                self.doc.children.append(node)
            else:
                raise Unsupported(f"表示に対応していない構造（{kind or '本文'}）がある: {n['id']}")

    def division(self, n: dict):
        _check(n)
        node = Node("heading", self.id(n), number=n["number"], title=n["display"], rank=DIVISION_RANKS[n["kind"]],
                    depth=len(self.open))
        node.trail = self.divisions() + (node,)
        self.doc.children.append(node)
        self.open.append(node)
        self.container(n)
        self.open.pop()

    def article(self, n: dict):
        _check(n)
        node = Node("article", self.id(n), number=n["number"], title=n["display"], depth=len(self.open),
                    path=self.divisions())
        if n["status"] == "deleted":
            node.children.append(Node("line", "", text=DELETED))
        node.children += [self.block(c) for c in n["content"]]
        self.doc.children.append(node)

    def block(self, n: dict) -> Node:
        """項・号・表・行・セル・図。"""
        if n["kind"] not in BLOCKS:
            raise Unsupported(f"表示に対応していない構造（{n['kind']}）がある: {n['id']}")
        _check(n)
        node = Node(BLOCKS[n["kind"]], self.id(n), number=n.get("key") or n["number"],
                    rowspan=n.get("rowspan", 1), colspan=n.get("colspan", 1))
        lines = _lines(n)
        if n.get("caption"):
            # 見出しの行は、項の本文の最初の空でない行として`text`にも残る（PARA-02）。二度出さないよう分ける
            first = next((v for v in lines.values() if v), [])
            if not first or first[0].text != n["caption"] or first[0].rubies:
                raise Unsupported(f"項の見出しが本文の最初の行と合わない: {n['id']}")
            node.caption = first.pop(0).text
        for i, c in enumerate(n["content"]):
            if "kind" in c:
                node.children.append(self.block(c))
                continue
            # 項・号・セルの中の改行は、原典で行を分けた本文の改行（loj-spec MD-04）なので、つながずに残す
            if lines[i] and node.children:
                # 文と子の順を保てない（`Node.text`は子より前に出る）
                raise Unsupported(f"表示に対応していない構造（号・表・図の後に続く本文）がある: {n['id']}")
            _append(node, lines[i])
        if node.kind == "table":
            _place(node)
        return node

    def appendix(self, n: dict):
        """附属資料。構造を記録した表・図と、行のままの本文を、出現の順に並べる。"""
        lines = _lines(n)
        for i, c in enumerate(n["content"]):
            if "kind" in c:
                self.doc.children.append(self.block(c))
                continue
            for line in lines[i]:
                h = APPENDIX_HEADING.match(line.text)
                if h and line.rubies:
                    raise Unsupported(f"表示に対応していない構造（見出しの中のルビ）がある: {n['id']}")
                self.doc.children.append(Node("heading", "", title=h.group(2), level=len(h.group(1))) if h else line)


def from_ast(ast: dict, titles: dict[str, str] | None = None) -> list[Document]:
    """意味ASTを、scope（本則・附則・附属資料）ごとの`Document`にする。

    `titles`は附則の`key`ごとの名前（`supplements[].title`）。附則が二つ以上あるときに、区別のために添える。
    """
    root = ast["root"]
    prefix = root["id"] + "/"
    docs: list[Document] = []
    front: list[Node] = []
    for n in root["content"]:
        kind = n.get("kind")
        scope = n.get("id", "").removeprefix(prefix)
        if kind in FRONT:
            _check(n)
            start = len(front)
            for c in n["content"]:
                if "text" not in c:
                    raise Unsupported(f"表示に対応していない構造（{c['kind']}）がある: {n['id']}")
            front += [line for lines in _lines(n).values() for line in lines]
            if kind == "Preamble":
                # 目次から飛べるように、前文の最初の行にノードIDを付ける
                first = next(iter(front[start:]), None)
                if first:
                    first.id = scope
            continue
        if kind not in ("MainProvision", "SupplementaryProvision", "AppendedMaterial"):
            raise Unsupported(f"表示に対応していない構造（{kind or '本文'}）がある: {root['id']}")
        _check(n)
        doc = Document(scope, "本則")
        reader = _Reader(doc, prefix)
        if kind == "MainProvision":
            doc.children += front
            reader.container(n)
        elif kind == "SupplementaryProvision":
            doc.label = n["display"].replace("\u3000", "")
            doc.title = ((titles or {}).get(scope.partition("/")[2]) or "附則").replace("\u3000", "")
            reader.heading(n["display"])
            reader.container(n)
        else:
            doc.title = n["display"].replace("\u3000", "")
            reader.heading(n["display"])
            reader.appendix(n)
        docs.append(doc)
    supplements = [d for d in docs if d.is_supplement]
    if len(supplements) > 1:
        for d in supplements:
            d.note = d.title
    return docs


def read_version(package: str) -> tuple[dict, list[Document]]:
    """版パッケージを検査器で検査し、法令の情報（意味ASTの`law`）と、scopeごとの`Document`を返す。

    検査に合格しなければ`validator.NotConforming`とする。附則の名前（`supplements[].title`）は意味ASTに
    ないので、`law.yaml`から読む。
    """
    ast = validator.read_ast(package)
    with open(os.path.join(package, "law.yaml"), encoding="utf-8") as f:
        manifest = yaml.safe_load(f)
    titles = {s["key"]: s.get("title") or "" for s in manifest.get("supplements") or []}
    try:
        return ast["law"], from_ast(ast, titles)
    except Unsupported as e:
        raise Unsupported(f"{package}: {e}") from e


def outline(units: list) -> list:
    """目次のために、ページを作る単位（`Node`か、`node`を持つもの）を、属する分類の見出しの木に並べる。

    返す列の要素は、単位か、分類の`{"heading": Node, "children": [...], "first": 単位, "last": 単位}`である。
    単位のない分類は出さない。
    """
    root: list = []
    open_: list[dict] = []
    for u in units:
        path = getattr(u, "node", u).path
        i = 0
        while i < len(open_) and i < len(path) and open_[i]["heading"] is path[i]:
            i += 1
        del open_[i:]
        for h in path[i:]:
            entry = {"heading": h, "children": [], "first": u, "last": u}
            (open_[-1]["children"] if open_ else root).append(entry)
            open_.append(entry)
        (open_[-1]["children"] if open_ else root).append(u)
        for e in open_:
            e["last"] = u
    return root


def article_name(title: str) -> str:
    """条の見出しから、`（見出し）`を除いた名前（例: `第三条（定義）`から`第三条`）。"""
    return re.split(r"[\s（]", title, maxsplit=1)[0]


def unit_label(node: Node, doc: Document) -> str:
    """条・項の表示名（例: 第二條、附則第一条、附則第一項）。

    附則の条・項には、附則の見出しのラベルを頭に付け、本則の条と区別する。附則が二つ以上あれば、
    区別のための名前を括弧で添える（例: 附則第一条（制定附則））。
    """
    if doc.is_supplement:
        head = doc.label or "附則"
        tail = f"（{doc.note}）" if doc.note else ""
    else:
        head, tail = "", ""
    if node.kind == "article":
        return head + (article_name(node.title) if node.title else f"第{node.number}条") + tail
    if node.kind == "paragraph":
        if doc.is_supplement:
            return head + (f"第{to_kanji(int(node.number))}項" if node.number.isdigit() else "") + tail
        return f"{doc.title}第{to_kanji(int(node.number))}項" if node.number.isdigit() else doc.title
    return node.id


def to_kanji(n: int) -> str:
    d = "〇一二三四五六七八九"
    if n == 0:
        return d[0]
    out = ""
    for unit, ch in ((1000, "千"), (100, "百"), (10, "十")):
        q, n = divmod(n, unit)
        if q:
            out += ("" if q == 1 else d[q]) + ch
    return out + (d[n] if n else "")
