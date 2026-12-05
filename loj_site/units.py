"""本文の構造単位と、版の間の構造差分。

loj-view（派生ビューの試作）から移したもの。突き合わせは見出しの階層と番号による
位置で行い、条の同一性を判断しない（ID-02）。条の繰上げ・繰下げは「移動の疑い」として
検出し、位置による比較から外す。
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

MARKER = re.compile(r"^<!--\s*loj:([a-z-]+)(.*?)-->\s*$")


@dataclass
class Unit:
    key: tuple            # 突き合わせの位置
    label: str            # 表示する位置
    text: str             # 表示する本文


def parse_units(md: str) -> list[Unit]:
    """本文を構造単位（見出し・項の文・号・表の行・改正規定・目次・区切りのない行）に分ける。

    突き合わせの位置は見出しの階層と番号で作る。位置による突き合わせであり、
    条の同一性の判断ではない（VIEW-05）。
    """
    units: list[Unit] = []
    headings: dict[int, str] = {}          # 見出しの階層 -> 見出し
    para = None
    items: list[str] = []                  # 号の入れ子
    table = None
    row_key = None
    row_cells: list[str] = []
    cell: list[str] | None = None
    buf: list[str] = []                    # 項の文・号の文
    amend: dict | None = None              # 改正規定（中の見出しは本文として扱う）
    toc: list[str] | None = None
    seq: dict[tuple, int] = {}

    def hpath() -> tuple:
        return tuple(headings[k] for k in sorted(headings))

    def where() -> str:
        h = headings[max(headings)] if headings else ""
        s = h
        if para:
            s += f" 第{para}項"
        for n in items:
            s += f" 第{n}号"
        return s.strip()

    def add(kind: str, key_tail: tuple, label: str, text: str):
        base = (kind, hpath(), para, tuple(items), *key_tail)
        n = seq.get(base, 0)
        seq[base] = n + 1
        units.append(Unit(base + (n,), label, text))

    def flush():
        nonlocal buf
        if buf:
            add("t", (), where(), "".join(buf))
            buf = []

    for line in md.splitlines():
        m = MARKER.match(line)
        if m:
            name, attrs = m.group(1), m.group(2)
            kv = dict(re.findall(r"(\w+)=(\S+)", attrs))
            if amend is not None and name not in ("end-amendment",):
                if name in ("amendment-content", "end-amendment-content"):
                    amend["lines"].append("〔改正の内容〕" if name == "amendment-content" else "〔ここまで〕")
                continue
            if name == "paragraph":
                flush()
                para, items = kv.get("number"), []
            elif name == "end-paragraph":
                flush()
                para, items = None, []
            elif name == "item":
                flush()
                items = items + [kv.get("number", "")]
            elif name == "end-item":
                flush()
                items = items[:-1]
            elif name == "amendment":
                flush()
                amend = {"number": kv.get("number", ""), "lines": []}
            elif name == "end-amendment":
                add("a", (amend["number"],), f"{where()} 改正規定{amend['number']}",
                    " ／ ".join(amend["lines"]))
                amend = None
            elif name == "toc":
                flush()
                toc = []
            elif name == "end-toc":
                add("c", (), "目次", " ／ ".join(toc or []))
                toc = None
            elif name == "table":
                flush()
                table = kv.get("number")
            elif name == "end-table":
                table = None
            elif name == "row":
                row_key, row_cells = kv.get("key"), []
            elif name == "end-row":
                add("r", (table, row_key), f"{where()} 表{table or ''}", " ｜ ".join(row_cells))
                row_key = None
            elif name == "cell":
                cell = []
            elif name == "end-cell":
                row_cells.append("".join(cell or []))
                cell = None
            # 他のマーカーは表示しない
            continue
        if not line.strip():
            continue
        if amend is not None:
            amend["lines"].append(line.strip())
            continue
        if toc is not None:
            toc.append(line.strip())
            continue
        if cell is not None:
            cell.append(line)
            continue
        h = re.match(r"^(#+)\s*(.*)$", line)
        if h:
            flush()
            level = len(h.group(1))
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = h.group(2).strip()
            para, items = None, []
            add("h", (), headings[level], headings[level])
            continue
        if para is None and not items:
            # 項に属さない行（Markdownの表の行等）は、行ごとの単位にする
            if re.match(r"^\|[\s\-|]*\|$", line.strip()):
                continue                           # 表の区切り行
            add("l", (line.strip(),), where() or "（見出しなし）", line.strip())
            continue
        buf.append(line)
    flush()
    return units


def doc_title(law: dict, parent: str) -> str:
    if parent == "main":
        return "本則"
    if parent.startswith("supplement/"):
        key = parent.split("/", 1)[1]
        for s in law.get("supplements", []):
            if s.get("key") == key:
                t = (s.get("title") or "附則").replace("　", "")
                return f"{t}（{key}）" if len(law.get("supplements", [])) > 1 else t
        return f"附則（{key}）"
    if parent.startswith("appendix/"):
        key = parent.split("/", 1)[1]
        for s in law.get("appendices", []):
            if s.get("key") == key:
                return (s.get("title") or key).replace("　", "")
        return f"別表（{key}）"
    return parent


def diff_units(old: list[Unit], new: list[Unit]) -> list[str]:
    """変化した単位を diff 形式の行で返す。変化がなければ空。"""
    ok = [u.key for u in old]
    nk = [u.key for u in new]
    sm = difflib.SequenceMatcher(a=ok, b=nk, autojunk=False)
    out: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for a, b in zip(old[i1:i2], new[j1:j2]):
                if a.text != b.text:
                    out.append(f"@@ {b.label} @@")
                    out.append(f"- {a.text}")
                    out.append(f"+ {b.text}")
            continue
        ctx = new[j1 - 1] if j1 > 0 else None
        label = (new[j1] if j2 > j1 else old[i1]).label
        out.append(f"@@ {label} @@")
        if ctx is not None and ctx.label == label:
            out.append(f"  {ctx.text}")
        for u in old[i1:i2]:
            out.append(f"- {u.text}")
        for u in new[j1:j2]:
            out.append(f"+ {u.text}")
    return out


# ---------------------------------------------------------------- 条の移動の疑い
#
# 位置による突き合わせは、条の繰上げ・繰下げがあると別の条どうしを比べてしまう。
# ここでは条の同一性を判断せず、「本文がほぼ同じ条が別の条番号の位置にある」ことだけを
# 検出し、その条を位置による比較から外す。

ARTICLE = re.compile(r"^(第[一二三四五六七八九十百千〇]+[条條](?:の[一二三四五六七八九十百千〇]+)*)\s*(.*)$")
MOVE_MIN_CHARS = 20        # これより短い本文（「削除」等）は手掛かりにしない
MOVE_MIN_RATIO = 0.85      # 移動先とみなす本文の一致度
MOVE_MARGIN = 0.10         # 同じ条番号の条より、これだけ高く一致すること
MOVE_WINDOW = 10           # 条の並びで前後これだけの範囲を探す


@dataclass
class Article:
    path: tuple            # 見出しの階層（条の見出しまで）
    number: str            # 第五條 等
    body: str              # 見出し（条番号を除く）と本文


@dataclass
class Move:
    old: Article
    new: Article
    ratio: float


def article_path(hpath: tuple) -> tuple | None:
    for i, h in enumerate(hpath):
        if ARTICLE.match(h):
            return hpath[: i + 1]
    return None


def articles(units: list[Unit]) -> list[Article]:
    out: dict[tuple, Article] = {}
    for u in units:
        p = article_path(u.key[1])
        if p is None:
            continue
        if p not in out:
            m = ARTICLE.match(p[-1])
            out[p] = Article(p, m.group(1).replace("條", "条"), m.group(2))   # 字体の違いは移動ではない
        if u.key[0] != "h" or u.key[1] != p:
            out[p].body += u.text
    return list(out.values())


def detect_moves(old_units: list[Unit], new_units: list[Unit]) -> list[Move]:
    old, new = articles(old_units), articles(new_units)
    by_number = {a.number: a for a in old}
    by_body: dict[str, list[int]] = {}
    for i, a in enumerate(old):
        by_body.setdefault(a.body, []).append(i)

    def ratio(a: str, b: str) -> float:
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        if sm.real_quick_ratio() < MOVE_MIN_RATIO or sm.quick_ratio() < MOVE_MIN_RATIO:
            return 0.0
        return sm.ratio()

    cands = []
    for j, b in enumerate(new):
        if len(b.body) < MOVE_MIN_CHARS:
            continue
        idx = set(range(max(0, j - MOVE_WINDOW), min(len(old), j + MOVE_WINDOW + 1)))
        idx |= set(by_body.get(b.body, []))
        same = by_number.get(b.number)
        same_r = ratio(same.body, b.body) if same else 0.0
        for i in idx:
            a = old[i]
            if a.number == b.number or len(a.body) < MOVE_MIN_CHARS:
                continue
            r = 1.0 if a.body == b.body else ratio(a.body, b.body)
            if r >= MOVE_MIN_RATIO and r - same_r >= MOVE_MARGIN:
                cands.append((r, i, j))
    # 一致度の高い順に、旧・新それぞれ一度だけ使う
    used_old, used_new, moves = set(), set(), []
    for r, i, j in sorted(cands, key=lambda x: (-x[0], x[2], x[1])):
        if i in used_old or j in used_new:
            continue
        used_old.add(i)
        used_new.add(j)
        moves.append(Move(old[i], new[j], r))
    return sorted(moves, key=lambda m: new.index(m.new))


def diff_document(old_md: str, new_md: str) -> tuple[list[Move], list[str]]:
    """文書の差分。移動の疑いがある条は位置による比較から外す。"""
    old, new = parse_units(old_md), parse_units(new_md)
    moves = detect_moves(old, new)
    if moves:
        drop_old = {m.old.path for m in moves}
        drop_new = {m.new.path for m in moves}
        old = [u for u in old if article_path(u.key[1]) not in drop_old]
        new = [u for u in new if article_path(u.key[1]) not in drop_new]
    return moves, diff_units(old, new)


def render_moves(moves: list[Move]) -> list[str]:
    L = ["> **条の移動の疑い**: 本文がほぼ同じ条が、別の条番号の位置にあります。"
         "条の繰上げ・繰下げ等の可能性があり、位置による比較は信頼できないため、"
         "次の条は比較から外しました（条の同一性を判断したものではありません）。",
         ">", "> | 旧 | 新 | 本文の一致度 |", "> |---|---|---|"]
    for m in moves:
        L.append(f"> | {m.old.number} | {m.new.number} | {m.ratio:.0%} |")
    return L + [""]
