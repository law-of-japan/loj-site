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
# 分類（編・章・節・款・目）の見出し（HEAD-01）。rankはHEAD-02、IDの語はID-01による
DIVISION = re.compile(rf"^第([{NUM}]+)([編章節款目])((?:[のノ][{NUM}]+)*)[ 　]\S")
DIVISION_KINDS = {"編": (1, "part"), "章": (2, "chapter"), "節": (3, "section"), "款": (4, "subsection"),
                  "目": (5, "division")}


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
    parts += [str(kanji_to_int(b)) for b in branches.replace("ノ", "の").split("の") if b]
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


def division_of(heading: str) -> tuple[int, str, str] | None:
    """分類の見出しから、(rank, IDの語, 番号)を作る。分類でなければNone。"""
    m = DIVISION.match(heading)
    if not m:
        return None
    rank, word = DIVISION_KINDS[m.group(2)]
    return rank, word, branch_number(m.group(1), m.group(3))


@dataclass
class Node:
    kind: str                         # article / paragraph / item / table / row / cell / heading / line
    id: str                           # scope以降のノードID（例: main/article/2/paragraph/1）
    number: str = ""
    title: str = ""                   # 条・見出しの見出し文
    text: str = ""                    # 項・号・セル・行の文（本文のまま）
    children: list["Node"] = field(default_factory=list)
    level: int = 0                    # 見出しの`#`の数（heading）。表示上の深さで、所属には使わない（HEAD-01）
    rank: int = 0                     # 分類の見出しのrank（編=1〜目=5。HEAD-02）。分類でない見出しは0
    depth: int = 0                    # 見出し・条が入っている見出しの数（分類と、附則の見出し等）
    path: tuple["Node", ...] = ()     # 条・条の外の項が属する分類の見出し（外側から）
    trail: tuple["Node", ...] = ()    # 見出しの所から今いる分類となる見出し（外側から。分類の見出しは自分を含み、
                                      # 分類でない見出しは空）。全文で、今読んでいる分類を示す帯に使う

    @property
    def is_division(self) -> bool:
        return self.kind == "heading" and self.rank > 0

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
    open: list[Node] = field(default_factory=list)   # 文書の終わりで開いている見出し（分割した次のファイルへ続く）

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


def parse(md: str, scope: str, title: str, open_headings: list[Node] | None = None) -> Document:
    """本文を読む。`open_headings`は、同じscopeの前のファイルの終わりで開いていた見出し（`Document.open`）。

    分類の所属は、見出しの`#`の数ではなく分類のrankで決める（HEAD-02）。分類でない見出し（附則の見出し等）は、
    開いている見出しをすべて閉じ、その後の分類・条を入れる。
    """
    doc = Document(scope, title)
    stack: list[Node] = []           # 条・項・号・表・行・セルの入れ子
    article: Node | None = None
    headings: list[Node] = list(open_headings or [])   # 開いている見出し（外側から）

    def divisions() -> tuple[Node, ...]:
        return tuple(h for h in headings if h.is_division)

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
                if name == "paragraph" and not stack and article is None:
                    node.path, node.depth = divisions(), len(headings)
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
                article = Node("article", f"{scope}/article/{num}", number=num, title=text,
                               depth=len(headings), path=divisions())
                doc.children.append(article)
                continue
            article = None
            if doc.is_supplement and not doc.label and not doc.children:
                doc.label = text.replace("\u3000", "")      # 附則の最初の見出し（HEAD-03）
            node = Node("heading", "", title=text, level=len(h.group(1)))
            div = division_of(text)
            if div:
                node.rank, word, node.number = div
                while headings and headings[-1].rank >= node.rank:
                    headings.pop()
                parent = headings[-1].id if headings and headings[-1].is_division else scope
                node.id = f"{parent}/{word}/{node.number}"
                node.trail = divisions() + (node,)
            else:
                # 分類でも条でもない見出し: 附則の見出し（HEAD-03）と附属資料の見出し。本則では、形の合わない見出し
                # （空白のない「第一章総則」、名称のない「第一章」等）は未認識の見出しで、検査（HEAD-01）を通らない
                headings = []
            node.depth = len(headings)
            headings.append(node)
            doc.children.append(node)
            continue
        if stack:
            cur = stack[-1]
            cur.text += line
        else:
            parent_list().append(Node("line", "", text=line))
    doc.open = headings
    return doc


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
    open_headings: dict[str, list[Node]] = {}
    for d in law.get("documents", []):
        scope = d["parent"]
        doc = parse(read(d["path"]), scope, scope_title(law, scope), open_headings.get(scope))
        open_headings[scope] = doc.open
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
