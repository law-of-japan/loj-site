"""本文を表示のための木に読み、ノードIDを付ける。

版パッケージの本文（Markdownと`loj:`の印）から、条・項・号・表・行・セルの木を作る。
ノードIDは仕様ID-01（`loj-spec/spec/v1alpha2/07-identifiers.md`）による。検査を通った正本を
読む前提で、表示に要る印だけを読む。本文の文字は変えずに持つ。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MARK = re.compile(r"^<!--\s*loj:([a-z-]+)(.*?)-->\s*$")
ATTR = re.compile(r"(\w+)=(\S+)")
HEADING = re.compile(r"^(#+)\s*(.*)$")

KANJI_DIGITS = {"〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
KANJI_UNITS = {"十": 10, "百": 100, "千": 1000}
NUM = "〇一二三四五六七八九十百千"
ARTICLE = re.compile(rf"^第([{NUM}]+)[条條]((?:の[{NUM}]+)*)(?:\s|$)")
ARTICLE_RANGE = re.compile(rf"^第([{NUM}]+)[条條]((?:の[{NUM}]+)*)(?:から|乃至)第([{NUM}]+)[条條]((?:の[{NUM}]+)*)まで")


def kanji_to_int(s: str) -> int:
    """漢数字（十・百・千の位取り、または「一〇」のような桁並び）を整数にする。"""
    if not s:
        raise ValueError("空の漢数字")
    if not any(ch in KANJI_UNITS for ch in s):
        return int("".join(str(KANJI_DIGITS[ch]) for ch in s))
    total, digit = 0, None
    for ch in s:
        if ch in KANJI_DIGITS:
            digit = KANJI_DIGITS[ch]
        else:
            total += (1 if digit is None else digit) * KANJI_UNITS[ch]
            digit = None
    return total + (digit or 0)


def branch_number(main: str, branches: str) -> str:
    """「二」「の二」から`2-2`のような番号を作る（枝番号のハイフンは番号の一部）。"""
    parts = [str(kanji_to_int(main))]
    parts += [str(kanji_to_int(b)) for b in branches.split("の") if b]
    return "-".join(parts)


def article_number(heading: str) -> str | None:
    """条の見出しから、ノードIDの条番号を作る。条でなければNone。"""
    m = ARTICLE_RANGE.match(heading)
    if m:
        return f"{branch_number(m.group(1), m.group(2))}:{branch_number(m.group(3), m.group(4))}"
    m = ARTICLE.match(heading)
    if m:
        return branch_number(m.group(1), m.group(2))
    return None


@dataclass
class Node:
    kind: str                         # article / paragraph / item / table / row / cell / heading / line
    id: str                           # scope以降のノードID（例: main/article/2/paragraph/1）
    number: str = ""
    title: str = ""                   # 条・見出しの見出し文
    text: str = ""                    # 項・号・セル・行の文（本文のまま）
    children: list["Node"] = field(default_factory=list)
    level: int = 0                    # 見出しの階層（heading）

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def plain(self) -> str:
        """比べるための平文。子の文を順につなぐ。"""
        parts = [self.title] if self.kind in ("article", "heading") and self.title else []
        if self.text:
            parts.append(self.text)
        for c in self.children:
            p = c.plain()
            if p:
                parts.append(p)
        sep = " ｜ " if self.kind == "row" else "\n"
        return sep.join(parts)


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


def parse(md: str, scope: str, title: str) -> Document:
    doc = Document(scope, title)
    stack: list[Node] = []           # 条・項・号・表・行・セルの入れ子
    article: Node | None = None

    def parent_list() -> list[Node]:
        if stack:
            return stack[-1].children
        if article is not None:
            return article.children
        return doc.children

    def base_id() -> str:
        if stack:
            return stack[-1].id
        if article is not None:
            return article.id
        return scope

    def pop_to(kind: str):
        while stack and stack[-1].kind != kind:
            stack.pop()
        if stack:
            stack.pop()

    for line in md.splitlines():
        m = MARK.match(line)
        if m:
            name, attrs = m.group(1), dict(ATTR.findall(m.group(2)))
            if name in ("paragraph", "item", "table"):
                num = attrs.get("number", "")
                node = Node(name, f"{base_id()}/{name}/{num}", number=num)
                parent_list().append(node)
                stack.append(node)
            elif name == "row":
                node = Node("row", f"{base_id()}/row/{attrs.get('key', '')}", number=attrs.get("key", ""))
                parent_list().append(node)
                stack.append(node)
            elif name == "cell":
                row = stack[-1]
                node = Node("cell", f"{row.id}/cell/{len(row.children) + 1}", number=str(len(row.children) + 1))
                row.children.append(node)
                stack.append(node)
            elif name.startswith("end-") and name[4:] in ("paragraph", "item", "table", "row", "cell"):
                pop_to(name[4:])
            continue
        if not line.strip():
            continue
        h = HEADING.match(line)
        if h:
            text = h.group(2).strip()
            stack.clear()
            num = article_number(text)
            if num is not None:
                article = Node("article", f"{scope}/article/{num}", number=num, title=text)
                doc.children.append(article)
            else:
                article = None
                if doc.is_supplement and not doc.label and not doc.children:
                    doc.label = text.replace("\u3000", "")      # 附則の最初の見出し（HEAD-03）
                doc.children.append(Node("heading", "", title=text, level=len(h.group(1))))
            continue
        if stack:
            cur = stack[-1]
            cur.text += line
        else:
            parent_list().append(Node("line", "", text=line))
    return doc


def scope_title(law: dict, scope: str) -> str:
    if scope == "main":
        return "本則"
    kind, _, key = scope.partition("/")
    items = law.get("supplements" if kind == "supplement" else "appendices", []) or []
    for s in items:
        if s.get("key") == key:
            t = (s.get("title") or ("附則" if kind == "supplement" else key)).replace("　", "")
            return t
    return "附則" if kind == "supplement" else scope


def read_version(law: dict, read) -> list[Document]:
    """版パッケージの`law.yaml`の`documents`の順に、本文を読む。`read(path)`は本文の文字列を返す。

    附則の見出しは、その附則の最初のファイルにだけある（HEAD-03）。後続のファイルにも同じラベルを付ける。
    附則が二つ以上あるときは、区別のために`supplements[].title`を添える。
    """
    docs = []
    labels: dict[str, str] = {}
    for d in law.get("documents", []):
        scope = d["parent"]
        doc = parse(read(d["path"]), scope, scope_title(law, scope))
        if doc.is_supplement:
            doc.label = labels.setdefault(scope, doc.label or "附則")
        docs.append(doc)
    supplements = {d.scope for d in docs if d.is_supplement}
    if len(supplements) > 1:
        for doc in docs:
            if doc.is_supplement:
                doc.note = doc.title
    return docs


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
        return head + (node.title.split()[0] if node.title else f"第{node.number}条") + tail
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
