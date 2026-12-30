"""変更の一覧（B）と一言。

loj-view の試作 changes.py から移したもの。版とその基礎の版（basedOn）の本文を比べ、
変わった構造単位の一覧を作る。表の行は`key`で、項は条と項番号で突き合わせる。一覧から、
変更が小さいときだけ一言の文を作る。本則と附則は、組ごとに本文を比べる（`changes`の`head`）。

位置と`key`による突き合わせであり、条の同一性や改正法による改正箇所を示すものではない。
一言は改正の内容の機械的な言い換えで、改正の趣旨は書かない（編集の層 loj-notes で補う）。
"""
from __future__ import annotations

from dataclasses import dataclass

from .document import Document, Node, article_name, same_row

SMALL = 3          # これ以下の変更なら一言を機械で作る


@dataclass
class Row:
    article: str | None                # 条の見出し。条の外ではNone
    table: str
    key: str
    node: Node

    @property
    def cells(self) -> list[str]:
        """列ごとの字。上や左の欄が続く列には、続く元のセルの字を入れる（`Node.row_cells`）。"""
        return [c.text for c in self.node.row_cells()]

    @property
    def lead(self) -> int:
        """行の初めの、二つ以上の行にまたがる欄の数。この行だけの名前にならないので、文では行の名前にしない。"""
        cells = self.node.row_cells()
        n = next((i for i, c in enumerate(cells) if not c.shared), len(cells))
        return min(n, len(cells) - 1)


@dataclass
class Para:
    article: str | None
    number: str
    text: str


def body(node: Node) -> str:
    """項の文。見出しと号の文を順につなぎ、表は除く。"""
    return node.caption + node.text + "".join(body(c) for c in node.children if c.kind != "table")


def collect(doc: Document | None):
    """一つのscopeの条・項・表の行を取り出す。項の文は表を除いた本文。"""
    paras: dict[tuple, Para] = {}
    rows: dict[tuple, Row] = {}
    order: list[tuple] = []

    def visit(node: Node, article: str | None):
        if node.kind == "article":
            article = node.title
        elif node.kind == "paragraph":
            paras[(article, node.number)] = Para(article, node.number, body(node))
            order.append(("p", article, node.number))
        elif node.kind == "table":
            for r in node.children:
                rows[(article, node.number, r.number)] = Row(article, node.number, r.number, r)
                order.append(("r", article, node.number, r.number))
            return
        for c in node.children:
            visit(c, article)

    for n in doc.children if doc else []:
        visit(n, None)
    return paras, rows, order


def para_label(article: str, number: str, note: str = "") -> str:
    """項の表示名。`note`は附則が二つ以上あるときの区別の名前で、最後に括弧で添える（例: 附則第一項（制定附則））。"""
    tail = f"（{note}）" if note else ""
    return f"{article}第{kanji(int(number))}項{tail}" if number.isdigit() else article + tail


def where(c: dict) -> str:
    """変更のあった条（条の外の項なら、その組）の表示名。"""
    return para_label(c["article"], "", c.get("note", ""))


def kanji(n: int) -> str:
    d = "〇一二三四五六七八九"
    if n < 10:
        return d[n]
    if n < 20:
        return "十" + (d[n % 10] if n % 10 else "")
    return d[n // 10] + "十" + (d[n % 10] if n % 10 else "")


def changes(old: Document | None, new: Document | None, head: str = "", note: str = "") -> list[dict]:
    """変更の一覧。各項目は op（add／delete／replace）と、単位の種類・位置・前後の内容。

    一つの組（本則、または一つの附則）の本文を比べる。片方の版にない組はNoneとする。`article`は条の表示名で、`head`（附則なら
    見出しのラベル「附則」）を頭に付ける（例: 附則第一条）。条の外の項は`head`（本則なら「本則」）を
    名前とする。`note`は附則が二つ以上あるときの区別の名前。表示名は document.unit_label と揃える。
    変更は、条の本文での順に並べる。
    """
    op_, or_, order_old = collect(old)
    np_, nr_, norder = collect(new)
    out = []
    for k, p in np_.items():
        if k not in op_:
            out.append({"op": "add", "unit": "paragraph", "article": p.article, "number": p.number, "after": p.text})
        elif op_[k].text != p.text:
            out.append({"op": "replace", "unit": "paragraph", "article": p.article, "number": p.number,
                        "before": op_[k].text, "after": p.text})
    for k, p in op_.items():
        if k not in np_:
            out.append({"op": "delete", "unit": "paragraph", "article": p.article, "number": p.number, "before": p.text})
    for k, r in nr_.items():
        if k not in or_:
            pos = norder.index(("r",) + k)
            prev = norder[pos - 1] if pos and norder[pos - 1][0] == "r" else None
            nxt = norder[pos + 1] if pos + 1 < len(norder) and norder[pos + 1][0] == "r" else None
            out.append({"op": "add", "unit": "row", "article": r.article, "table": r.table, "key": r.key,
                        "after": r.cells, "lead": r.lead,
                        "previous": nr_[prev[1:]].cells[0] if prev else None,
                        "next": nr_[nxt[1:]].cells[0] if nxt else None})
        elif not same_row(or_[k].node, r.node):
            before, after, lead = or_[k].cells, r.cells, min(or_[k].lead, r.lead)
            out.append({"op": "replace", "unit": "row", "article": r.article, "table": r.table, "key": r.key,
                        "before": before, "after": after, "lead": lead if before[:lead] == after[:lead] else 0})
    for k, r in or_.items():
        if k not in nr_:
            out.append({"op": "delete", "unit": "row", "article": r.article, "table": r.table, "key": r.key,
                        "before": r.cells, "lead": r.lead})
    # 条を本文での順に並べる。新しい版にない条は、古い版でその前にあった条の後に置く。
    # 一つの条の中では、項、表の行の順のまま。
    pos: dict = {}
    for t in norder:
        pos.setdefault(t[1], (len(pos), 0))
    last = (-1, 0)
    for i, t in enumerate(order_old, 1):
        if t[1] in pos:
            last = pos[t[1]]
        else:
            pos[t[1]] = (last[0], i)
            last = pos[t[1]]
    out.sort(key=lambda c: pos[c["article"]])
    # 両方の版の条を本文での順に並べた位置。概要で、間に変わっていない条を挟まない条を範囲にまとめるのに使う。
    # 条の外の項と、範囲の削除条（第六十六条から第六十八条まで）は範囲にまとめない。
    seq = {a: i for i, a in enumerate(sorted(pos, key=pos.get))}
    ranges = {n.title for d in (old, new) if d for n in d.children if n.kind == "article" and ":" in n.number}
    for c in out:
        a = c["article"]
        c["seq"] = seq[a] if a and a not in ranges else None
        c["article"] = head + article_name(a) if a else (head or "本則")
        c["note"] = note
        c["head"] = head
    return out


def row_place(c: dict) -> str:
    """変わった行のある所。二つ以上の行にまたがる欄の中の行なら、その欄の字を添える（例: 第三条の表の「第一項」）。"""
    shared = (c.get("after") or c["before"])[:c["lead"]]
    return f"{where(c)}の表" + ("の" + "".join(f"「{t}」" for t in shared) if shared else "")


def phrase(c: dict) -> str:
    """一つの変更を文にする。表の行は、またがる欄（`lead`）を除いた一つ目の欄を名前、二つ目の欄を括弧書きにする。"""
    if c["unit"] == "row":
        place = row_place(c)
        if c["op"] == "add":
            return f"{place}に{name_with_date(c['after'][c['lead']:])}を加える"
        if c["op"] == "delete":
            return f"{place}から{name_with_date(c['before'][c['lead']:])}を削る"
        b, a = c["before"][c["lead"]:], c["after"][c["lead"]:]
        changed = [i for i in range(max(len(a), len(b))) if (b[i:i + 1] or [""])[0] != (a[i:i + 1] or [""])[0]]
        if changed == [1]:
            return f"{place}の「{a[0]}」を「{b[1]}」から「{a[1]}」に改める"
        if 0 in changed:
            return f"{place}の「{b[0]}」を「{a[0]}」に改める"
        return f"{place}の「{a[0]}」を改める"
    label = para_label(c["article"], c["number"], c.get("note", ""))
    return {"add": f"{label}を加える", "delete": f"{label}を削る", "replace": f"{label}を改める"}[c["op"]]


def name_with_date(cells: list[str]) -> str:
    return f"「{cells[0]}」（{cells[1]}）" if len(cells) > 1 else f"「{cells[0]}」"


def headline(cs: list[dict]) -> str | None:
    """変更が小さいときだけ一言を作る。大きければ None（題名と数で代える。編集の層で補う）。

    同じ表への行の追加（または削除）が続くときは、一つの文にまとめる。
    """
    if not cs or len(cs) > SMALL:
        return None
    parts: list[str] = []
    i = 0
    while i < len(cs):
        c = cs[i]
        if c["unit"] == "row" and c["op"] in ("add", "delete"):
            group = [c]
            while (i + len(group) < len(cs) and cs[i + len(group)]["unit"] == "row"
                   and cs[i + len(group)]["op"] == c["op"] and row_place(cs[i + len(group)]) == row_place(c)):
                group.append(cs[i + len(group)])
            if len(group) > 1:
                side = "after" if c["op"] == "add" else "before"
                names = "".join(name_with_date(g[side][g["lead"]:]) for g in group)
                verb = f"に{names}を加える" if c["op"] == "add" else f"から{names}を削る"
                parts.append(f"{row_place(c)}{verb}")
                i += len(group)
                continue
        parts.append(phrase(c))
        i += 1
    return "、".join(parts) + "。"


OPS = {"add": "追加", "replace": "変更", "delete": "削除"}
RUN = 3             # 間に変わっていない条を挟まずに続く条がこれ以上あれば、範囲にまとめる
FOLD = 10           # 改正ページで、概要の項目がこれより多ければ畳む


def counts(ops: list[str]) -> str:
    return "・".join(f"{OPS[o]}{ops.count(o)}" for o in OPS if o in ops)


def summary_parts(cs: list[dict]) -> list[str]:
    """概要の項目: 条ごとに変わった単位の数（例: 第二条（追加2））。

    附則が二つ以上あり、名前に区別の名前（`note`）を括弧で添えるときは、括弧を重ねず「：」で続ける
    （例: 附則（制定附則）：変更1）。
    同じ組で、両方の版の本文の順で間に変わっていない条を挟まずに`RUN`以上続く条は、範囲にまとめ、
    条の数と単位の数を添える（例: 第七百二十五条〜第千百四十六条（422か条、追加748））。範囲は位置によるもので、
    条の同一性を示すものではない（#71）。
    """
    by: dict[str, dict] = {}
    for c in cs:
        e = by.setdefault(where(c), {"ops": [], "seq": c.get("seq"), "note": c.get("note", ""), "head": c.get("head", "")})
        e["ops"].append(c["op"])
    entries = list(by.items())
    parts: list[str] = []
    i = 0
    while i < len(entries):
        name, e = entries[i]
        run = 1
        while (e["seq"] is not None and not e["note"] and i + run < len(entries)
               and entries[i + run][1]["seq"] == e["seq"] + run and not entries[i + run][1]["note"]
               and entries[i + run][1]["head"] == e["head"]):
            run += 1
        if run >= RUN:
            ops = [o for _, x in entries[i:i + run] for o in x["ops"]]
            parts.append(f"{name}〜{entries[i + run - 1][0]}（{run}か条、{counts(ops)}）")
            i += run
            continue
        parts.append(f"{name}：{counts(e['ops'])}" if e["note"] else f"{name}（{counts(e['ops'])}）")
        i += 1
    return parts


def summary(cs: list[dict]) -> str:
    """概要: `summary_parts`の項目を読点でつないだもの。"""
    return "、".join(summary_parts(cs))


def places(cs: list[dict]) -> int:
    """変更箇所（条、または条の外の項の組）の数。"""
    return len({where(c) for c in cs})


def title_headline(name: str, places: int) -> str:
    """一言がないときに代える文: 改正法の題名と、変更箇所の数。

    概要そのものは付けない。大きな改正では長くなりすぎ、改正ページで「変更箇所」と二度並ぶためである（#71）。
    数が0なら（変わった単位を数えられないとき）括弧を付けない。
    """
    return f"{name}による改正" + (f"（{places}か所）" if places else "")
