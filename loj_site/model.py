"""正本・登録台帳・編集の層を読み、サイトを作るための形にまとめる。"""

from __future__ import annotations

import datetime as dt
import difflib
import functools
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import quote

import yaml

from . import changes as ch
from . import dates
from . import history as hi
from . import sources as so
from .document import CELL_SEP, Document, Node, Unsupported, read_version, same_row, unit_label

EGOV_LAW = "https://laws.e-gov.go.jp/law/"      # 後に法令IDを付けると、今の条文のページになる
FIXED = re.compile(r"(\S+)\s+SHA-256\s+([0-9a-f]{64})")


def load_yaml(path: str):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def git(repo: str, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return r.stdout.decode("utf-8")


# ---------------------------------------------------------------- 版

@dataclass
class Unit:
    node: Node
    doc: Document

    @property
    def id(self) -> str:
        return self.node.id

    @property
    def label(self) -> str:
        return unit_label(self.node, self.doc)


@dataclass
class Rev:
    data: dict
    law: dict                          # 法令の情報（意味ASTの`law`）。本文のない版では空
    docs: list[Document]               # scope（main・supplement/original等）ごとの本文
    index: int = 0                     # 掲載する版（施行日の順）の中の位置。施行日の確定しない版は-1
    prev: "Rev | None" = None
    next: "Rev | None" = None
    relation: dict | None = None
    headline: dict | None = None       # {text, by: notes|machine|title, sources}
    reason: dict | None = None
    summary: list[str] = field(default_factory=list)   # 概要の項目（changes.summary_parts）
    changes: list[dict] = field(default_factory=list)
    name: str = ""                     # 版の名前（docs/policy.md「版の名前」。`revision_name`）
    base: "Rev | None" = None          # 基礎の版（`basedOn`）。掲載する版にないときはNone
    previous: dict | None = None       # 全部改正で生まれた版の、前の法令 {id, label}（`load_previous`）

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def has_text(self) -> bool:
        """本文のある版か。本文のない版（`text.status: absent`）は版ページを作らない（docs/policy.md「本文のない版」）。"""
        return hi.text_status(self.data) != "absent"

    @property
    def comparable(self) -> bool:
        """前の版と本文を比べられるか。この版と、基礎の版・前の版のどちらにも本文がいる。"""
        return bool(self.prev) and self.has_text and self.prev.has_text and (self.base or self.prev).has_text

    @property
    def undated(self) -> bool:
        """施行日の確定しない版か（docs/policy.md「施行日の確定しない版」）。"""
        return not hi.is_confirmed_date(self.data.get("effective"))

    @property
    def conditions(self) -> list[dict]:
        """適用の条件（`{scope, text, evidence, …}`）。記録されていなければ空（docs/policy.md「適用の条件がある版」）。"""
        return self.data["applicability"].get("conditions", []) if hi.has_conditions(self.data) else []

    @staticmethod
    def condition_scope(condition: dict) -> str:
        """適用の条件の対象の範囲の原文（`scope.text`）。条件の原文に同じ字句があれば、二度言わないよう空にする。"""
        scope = (condition.get("scope") or {}).get("text") or ""
        return "" if scope in condition.get("text", "") else scope

    @property
    def date(self) -> str:
        """確定施行日（YYYY-MM-DD）。施行日の確定しない版では空。"""
        return "" if self.undated else self.data["effective"]["value"]

    @property
    def when(self) -> str:
        """版を施行日で呼ぶ名前（「{施行日}施行の版」）。施行日の確定しない版では「施行日未確認の版」。"""
        return "施行日未確認の版" if self.undated else f"{dates.jp(self.date)}施行の版"

    @property
    def label(self) -> str:
        return self.data.get("label", "")

    @property
    def title(self) -> str:
        return self.law.get("title", "")

    @property
    def preamble(self) -> Node | None:
        """前文の最初の行（目次の「前文」の書き出しと、飛び先に使う）。前文がなければ`None`。"""
        return next((d.preamble for d in self.docs if d.preamble), None)

    def units(self) -> list[Unit]:
        return [Unit(n, d) for d in self.docs for n in d.units()]

    def doc_groups(self) -> list[tuple[str, list[Document]]]:
        """版の文書を、scope（本則・附則・附属資料）ごとの組の名前とともに返す。名前は`Document.group_name`による。"""
        return [(d.group_name, [d]) for d in self.docs]

    def unit_groups(self) -> list[tuple[str, list[Unit]]]:
        """目次のために、ページを作る単位を`doc_groups`の組ごとに分ける。単位のない組は除く。"""
        groups = [(name, [Unit(n, d) for d in docs for n in d.units()]) for name, docs in self.doc_groups()]
        return [(name, units) for name, units in groups if units]

    def unit(self, uid: str) -> Unit | None:
        return self._units_by_id.get(uid)

    @functools.cached_property
    def _units_by_id(self) -> dict[str, Unit]:
        """条の変遷では、各版の各条から全版の同じ番号の条を引く。引くたびに版の全体をたどらないよう、一度だけ作る。"""
        out: dict[str, Unit] = {}
        for u in self.units():
            out.setdefault(u.id, u)
        return out


@dataclass
class End:
    """効力の終了（履歴マニフェストの`termination`。docs/policy.md「効力のない法令」）。"""
    date: str                          # 終了した日（YYYY-MM-DD）
    verb: str                          # 終わり方（「全部改正」「廃止」）
    relation: dict                     # 根拠とする関係


END_VERBS = {"totallyRevised": "全部改正", "repealed": "廃止"}


def load_end(history: dict, today: dt.date) -> End | None:
    """効力の終了。時点は、根拠とする関係の内訳の`effective`から得る（loj-spec HIST-12）。

    表示を決めていない形（失効、まだ来ていない終了、日の確定しない終了、二つ以上の項目、終了より後に施行される版）では止める。
    黙って除くと、効力のない法令の条文を「今の条文」と示すことになるためである。
    """
    entries = history.get("termination") or []
    if not entries:
        return None
    rid = (history.get("record") or {}).get("id", "")
    if len(entries) > 1 or entries[0].get("type") not in END_VERBS:
        raise Unsupported(f"効力の終了の表示に対応していない: {rid}: {[e.get('type') for e in entries]}")
    entry = entries[0]
    relation = next((r for r in history.get("relations", []) if r["id"] == entry.get("relation")), None)
    items = [i for i in (relation or {}).get("items", []) if (i.get("verification") or {}).get("state") != "retracted"]
    date = hi.tp_value(items[0].get("effective")) if len(items) == 1 else None
    if not date or dt.date.fromisoformat(date) > today:
        raise Unsupported(f"効力の終了の日が確定していないか、まだ来ていない法令の表示に対応していない: {rid}: {date}")
    for r in history.get("revisions", []):
        if r.get("status") == "active" and (hi.tp_value(r.get("effective")) or "") > date:
            raise Unsupported(f"効力の終了より後に施行される版の表示に対応していない: {rid}: {r['id']}")
    return End(date, END_VERBS[entry["type"]], relation)


def check_survival(rid: str, end: End | None, latest: Rev | None, declared: bool | None) -> bool:
    """終了の後も効力のある規定が残っている場合がある法令か。設定（`config.json`の`survivingProvisions`）で決める。

    最後の版の適用の条件には、終了の後の適用の定めも、終了の前の改正の経過措置も書かれ、正本からは区別できない（loj-spec HIST-07）。
    要るのに設定がない法令では止める。黙ってどちらかに決めると、残る効力をないと、又はない効力を残っていると示すためである。
    要らない設定でも止める。「定めの原文」へのリンクの先がないためである。
    """
    needed = bool(end and latest and latest.conditions)
    if needed and declared is None:
        raise Unsupported(f"効力の終わった法令の最後の版に適用の条件がある。終了の後の適用の定めかを確かめて、"
                          f"設定の`survivingProvisions`にtrueかfalseで書く: {rid}")
    if not needed and declared is not None:
        raise Unsupported(f"設定の`survivingProvisions`にあるが、効力が終わり、最後の版に適用の条件がある法令ではない: {rid}")
    return bool(declared)


@dataclass
class Law:
    rid: str
    root: str
    record: dict
    history: dict
    revs: list[Rev]
    unlisted: list
    undated: list[Rev]                 # 施行日の確定しない、本文のある版。版ページにだけ出す
    latest: Rev | None                 # 掲載する版のうち、今日までに施行された最後の版。本文のない版のこともある
    repo_url: str
    commit: str | None
    coverage_date: str | None
    sources: dict
    end: End | None = None             # 効力の終了。効力のある法令ではNone
    may_survive: bool = False          # 終了の後も効力のある規定が残っている場合がある法令か（`check_survival`）

    @property
    def confirmed(self) -> bool:
        return (self.history.get("coverage") or {}).get("state") == "confirmed"

    @property
    def current(self) -> Rev | None:
        """今の条文とする版。収録を確認していない法令と、効力のない法令ではNone（docs/policy.md「収録を確認していない法令」「効力のない法令」）。"""
        return None if self.end else self.shown

    @property
    def shown(self) -> Rev | None:
        """法令ページと条ページに本文を出す版。今の条文か、効力のない法令では最後の条文。収録を確認していない法令ではNone。"""
        if not self.confirmed or not self.latest or not self.latest.has_text:
            return None
        return self.latest

    @property
    def shown_name(self) -> str:
        """`shown`の版の条文の呼び方。"""
        return "最後の条文" if self.end else "今の条文"

    @property
    def end_name(self) -> str:
        """効力の終了が記録された法令の呼び方。"""
        return f"{self.end.verb}された法令" if self.may_survive else "今は効力のない法令"

    @property
    def gap(self) -> Rev | None:
        """今日までに施行された最後の版が本文のない版なら、その版（docs/policy.md「本文のない版」）。"""
        return self.latest if self.latest and not self.latest.has_text else None

    @property
    def title(self) -> str:
        """表示の題名。登録台帳の`label`（今の字体）から番号の括弧書きを除いたもの。"""
        label = self.record.get("label") or ""
        name = re.sub(r"（[^（）]*）$", "", label).strip()
        return name or self.original_title or self.rid

    @property
    def original_title(self) -> str:
        """今日までに施行された、本文のある最後の版の題名（原典の字体のまま）。そうした版がないときは空。"""
        if not self.latest:
            return ""
        return next((r.title for r in reversed(self.revs[:self.latest.index + 1]) if r.has_text), "")

    @property
    def number(self) -> str:
        """法令番号。登録台帳の`label`（今の字体）の末尾の括弧書き。ないときは履歴の`record.label`。"""
        return number_of(self.record.get("label") or "") or self.history.get("record", {}).get("label", "")

    @property
    def egov_urls(self) -> list[str]:
        """e-Gov法令検索の、同じ法令のページ（docs/policy.md「e-Gov法令検索へのリンク」）。

        法令IDは登録台帳の外部識別子（仕様REG-05）のうち、確かめたものだけから読む。法令番号からは作らない。
        """
        return [EGOV_LAW + quote(x["value"], safe="") for x in self.record.get("externalIds") or []
                if x.get("issuer") == "egov" and x.get("kind") == "law"
                and (x.get("verification") or {}).get("state") == "confirmed"]

    def rev(self, rev_id: str) -> Rev | None:
        return next((r for r in self.revs if r.id == rev_id), None)

    def future(self, today: dt.date) -> list[Rev]:
        return [r for r in self.revs if dt.date.fromisoformat(r.date) > today]

    def fixed_files(self, src: dict) -> list[dict]:
        out = []
        fixed = src.get("fixed")            # `loj-history/v1alpha2`では、文字列でなくLoJ内の資料への固定参照
        for path, sha in FIXED.findall(fixed if isinstance(fixed, str) else ""):
            url = path if path.startswith("http") else (
                f"{self.repo_url}/blob/{self.commit}/{path}" if self.commit else f"{self.repo_url}/blob/main/{path}")
            out.append({"path": path.rsplit("/", 1)[-1], "url": url, "sha256": sha})
        return out

    def artifact_files(self, src: dict, digests: list[str] | None) -> list[dict]:
        """根拠が指す資料の実体（`sources.artifacts`）。

        PDF・画像は共通アーカイブの複製へ、ほかはアーカイブへのリンクとともに返す（docs/policy.md「出典の資料」）。
        """
        out = []
        for a in so.artifacts(src, digests):
            sha = a["digest"].removeprefix("sha256:")
            url, viewable = so.link(a)
            kind = a["mediaType"].rpartition("/")[2].upper()
            size = f"、{a['size'] / 1_000_000:.1f} MB" if a.get("size") else ""
            out.append({"path": a.get("part") or src.get("title", ""), "url": url, "sha256": sha,
                        "note": f"{kind}{size}" + ("" if viewable else "。ファイル名の末尾は.bin"), "viewable": viewable})
        return out

    def source_refs(self, refs: list[dict]) -> list[dict]:
        """`[{source, locator}]`を、出典の題名・URL・固定のファイルとあわせて返す。"""
        out = []
        for ref in refs or []:
            src = self.sources.get(ref.get("source"), {})
            out.append({"title": src.get("title", ref.get("source")), "uri": src.get("uri"),
                        "locator": ref.get("locator", ""), "files": self.fixed_files(src) + self.artifact_files(src, ref.get("artifacts")),
                        "kind": src.get("kind")})
        return out


def coverage_confirmed_on(repo: str) -> str | None:
    """`coverage`を今の内容にしたcommitの日（収録確認日）。gitの履歴がなければNone。"""
    log = git(repo, "log", "--format=%H %cs", "--", "history.yaml")
    if not log:
        return None
    found, latest = None, None
    for line in log.splitlines():
        sha, day = line.split()
        text = git(repo, "show", f"{sha}:history.yaml")
        cov = (yaml.safe_load(text) or {}).get("coverage") if text else None
        if latest is None:
            latest = cov
        if cov != latest:
            break
        found = day
    return found


def load_notes(notes_root: str | None, rid: str) -> dict[str, dict]:
    out = {}
    if not notes_root:
        return out
    d = os.path.join(notes_root, "notes", rid)
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d)):
        if name.endswith(".yaml"):
            data = load_yaml(os.path.join(d, name))
            target = data.get("target", {})
            key = target.get("relation") or target.get("revision") or name[:-5]
            out[key] = {n["kind"]: n for n in data.get("notes", [])}
    return out


def load_previous(data: dict, registry: dict[str, dict]) -> dict | None:
    """前の法令の全部改正で生まれた版（`origin: totalRevision`）の、前の法令。ほかの版ではNone。

    名前は登録台帳の`label`、ないときは履歴の`label`。`origin`と`totallyRevises`が食い違うとき（loj-spec HIST-04）と、
    名前がないときは止める。黙って除いたり、Record IDを名前として出したりしないためである。
    """
    old = (data.get("totallyRevises") or {}).get("record") or {}
    if (data.get("origin") == "totalRevision") != bool(old.get("id")):
        raise Unsupported(f"全部改正で生まれた版の`origin`と`totallyRevises`が合わない: {data['id']}")
    if not old:
        return None
    label = (registry.get(old["id"]) or {}).get("label") or old.get("label")
    if not label:
        raise Unsupported(f"全部改正した前の法令の名前がない: {data['id']}: {old['id']}")
    return {"id": old["id"], "label": label}


def load_law(root: str, rid: str, registry: dict[str, dict], notes_root: str | None, today: dt.date,
             survives: bool | None = None) -> Law:
    repo = os.path.join(root, rid)
    history = load_yaml(os.path.join(repo, "history.yaml"))
    plan = hi.select(history)
    record = registry.get(rid, {})
    location = (record.get("repository") or {}).get("location") or f"github.com/law-of-japan/{rid}"
    relations = {r["id"]: r for r in history.get("relations", [])}
    notes = load_notes(notes_root, rid)

    def load_rev(data: dict, index: int) -> Rev:
        if hi.text_status(data) == "absent":        # 本文のない版。版パッケージを読まない
            rev = Rev(data, {}, [], index=index)
        else:
            law, docs = read_version(os.path.join(repo, "versions", data["id"]))
            rev = Rev(data, law, docs, index=index)
        basis = data.get("basis") or []
        if basis:
            rev.relation = relations.get(basis[0].get("relation"))
        rev.name = revision_name(rev, registry)
        rev.previous = load_previous(data, registry)
        return rev

    revs: list[Rev] = []
    for i, data in enumerate(plan.listed):
        rev = load_rev(data, i)
        if revs:
            rev.prev, revs[-1].next = revs[-1], rev
        revs.append(rev)

    for rev in revs:
        if not rev.prev:
            continue
        rev.base = next((r for r in revs if r.id == hi.based_on_id(rev.data)), None)
        # 本文のない版をまたいで比べない。別の版との差分を、この改正の変化として示さない（docs/policy.md「本文のない版」）
        if rev.comparable:
            check_comparable(rev)
            rev.changes = rev_changes(rev.base or rev.prev, rev)
            rev.summary = ch.summary_parts(rev.changes)
        note = notes.get((rev.relation or {}).get("id"), {}) or notes.get(rev.id, {})
        if "headline" in note:
            rev.headline = {"text": note["headline"]["text"], "by": "notes",
                            "sources": note["headline"].get("sources", [])}
        else:
            text = ch.headline(rev.changes) if rev.comparable else ""
            if text:
                rev.headline = {"text": _one_line(text), "by": "machine", "sources": []}
            else:
                text = ch.title_headline(amending_label(rev.relation, registry), ch.places(rev.changes))
                rev.headline = {"text": text, "by": "title", "sources": []}
        if "reason" in note:
            rev.reason = note["reason"]

    found = hi.current(plan, today)
    latest = next((r for r in revs if found and r.id == found["id"]), None)
    end = load_end(history, today)
    return Law(
        rid=rid, root=repo, record=record, history=history, revs=revs, unlisted=plan.unlisted,
        undated=[load_rev(data, -1) for data in plan.undated],
        latest=latest,
        repo_url=f"https://{location}", commit=(git(repo, "rev-parse", "HEAD") or "").strip() or None,
        coverage_date=coverage_confirmed_on(repo),
        sources={s["id"]: s for s in history.get("sources", [])},
        end=end, may_survive=check_survival(rid, end, latest, survives),
    )


def check_comparable(rev: Rev):
    """新旧対照と変更の一覧に出す条に、ルビ・図がないことを確かめる。

    新旧対照は列で前の版と、変更の一覧（`rev_changes`）は基礎の版と比べるので、両方の組を見る。

    新旧対照は字だけを比べて出すので、ルビ・図があると黙って落ちる（docs/policy.md「ルビと図」）。
    """
    new = {u.id: u.node for u in rev.units()}
    for other in [rev.prev] + ([rev.base] if rev.base and rev.base is not rev.prev else []):
        old = {u.id: u.node for u in other.units()}
        for uid in [*new, *(i for i in old if i not in new)]:
            x, y = old.get(uid), new.get(uid)
            if x and y and x.content_key() == y.content_key():
                continue
            if any(n and n.has_ruby_or_figure for n in (x, y)):
                raise Unsupported(f"ルビ・図のある条の新旧対照の表示に対応していない: {rev.id}: {uid}")


def rev_changes(base: Rev, rev: Rev) -> list[dict]:
    """基礎の版からの変更の一覧。本則・附則等の組（scope）ごとに本文を比べ、本則、附則の順に並べる。

    附則の条・項の名前は、附則の見出しのラベルを頭に付ける（document.unit_labelと同じ。例: 附則第一条）。
    """
    old, new = {d.scope: d for d in base.docs}, {d.scope: d for d in rev.docs}
    out: list[dict] = []
    for scope in sorted([*new, *(s for s in old if s not in new)], key=lambda s: s != "main"):   # 本則を先に。残りは現れた順
        doc = new.get(scope) or old[scope]      # 名前は新しい版の文書による。削られた組だけ基礎の版による
        if scope == "main":
            head, note = "", ""
        elif doc.is_supplement:
            head, note = doc.label, doc.note
        else:
            head, note = doc.title, ""
        out += ch.changes(old.get(scope), new.get(scope), head=head, note=note)
    return out


def number_of(label: str) -> str:
    """登録台帳の`label`の末尾の括弧書き（法令番号）。ないときは空。"""
    m = re.search(r"（([^（）]*)）$", label or "")
    return m.group(1) if m else ""


# 漢数字の法令番号（例: 平成二十九年法律第六十三号）。版の名前に使ってよい形かを確かめる
LAW_NUMBER = re.compile(r"(明治|大正|昭和|平成|令和)(元|[一二三四五六七八九十百]+)年[^（）\s第]+第[〇一二三四五六七八九十百千]+号")


def revision_name(rev: Rev, registry: dict[str, dict]) -> str:
    """版の名前（docs/policy.md「版の名前」）。

    一つの改正法による版は「{改正法の法令番号}による改正後」とする。法令番号は登録台帳の`label`の括弧書き、
    ないときは関係の`from.label`。どちらも漢数字の法令番号の形（`LAW_NUMBER`）のときだけ使う。
    それ以外の版（制定、複数の改正法による版、法令番号の取れない版）は履歴の`label`のまま。
    """
    if rev.relation and len(rev.data.get("basis") or []) == 1:
        frm = rev.relation.get("from", {})
        for number in (number_of((registry.get(frm.get("id")) or {}).get("label", "")), frm.get("label", "")):
            if LAW_NUMBER.fullmatch(number or ""):
                return f"{number}による改正後"
    return rev.label


def amending_label(relation: dict | None, registry: dict[str, dict]) -> str:
    if not relation:
        return ""
    rid = relation.get("from", {}).get("id")
    rec = registry.get(rid)
    if rec and rec.get("label"):
        return rec["label"]
    return relation.get("from", {}).get("label", rid or "")


# ---------------------------------------------------------------- 新旧対照

def blocks(node: Node) -> list[tuple[str, str, str, Node]]:
    """比べる単位の列: (ノードID, 種類, 文, ノード)。表の行は、列ごとの字（`Node.row_cells`）を「｜」でつなぐ。"""
    out = []
    if node.kind == "article":
        out.append((node.id, "title", node.title, node))
    if node.caption:
        out.append((node.id + "#caption", "caption", node.caption, node))
    if node.kind in ("paragraph", "item", "line") and node.text:      # 行は、条の中では削除条の「削除」だけ
        out.append((node.id, node.kind, node.text, node))
    if node.kind == "row":
        out.append((node.id, "row", node.plain(), node))
        return out
    for c in node.children:
        out.extend(blocks(c))
    return out


def char_diff(a: str, b: str) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """文字の単位の差分。前と後のそれぞれを(文字列, 変わったか)の列で返す。"""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    old, new = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            old.append((a[i1:i2], False))
            new.append((b[j1:j2], False))
        else:
            if i2 > i1:
                old.append((a[i1:i2], True))
            if j2 > j1:
                new.append((b[j1:j2], True))
    return old, new


def mark_carried(parts: list[tuple[str, bool]], row: Node) -> list[tuple]:
    """表の行の`parts`のうち、上や左の欄が続く列に補った字を、括弧で囲んだ(文字列, 変わったか, True)に分ける。

    その行の本文にない字なので、見た目でも本文と区別する（docs/policy.md「版の突き合わせ」）。
    """
    if row.kind != "row" or not any(c.carried for c in row.row_cells()):
        return parts
    out: list[tuple] = []
    rest = list(parts)

    def put(text: str, *marks: bool):
        if out and out[-1][1:] == marks:            # 印の同じ続きはつなぐ
            text = out.pop()[0] + text
        out.append((text, *marks))

    def take(n: int, carried: bool):
        while n:
            text, changed = rest.pop(0)
            if len(text) > n:
                rest.insert(0, (text[n:], changed))
                text = text[:n]
            put(text, changed, *([True] if carried else []))
            n -= len(text)

    for i, c in enumerate(row.row_cells()):
        take(len(CELL_SEP) if i else 0, False)
        if c.carried:
            put("（", False, True)
        take(len(c.text), c.carried)
        if c.carried:
            put("）", False, True)
    return out


def compare_units(old: Rev, new: Rev) -> list[dict]:
    """変わった条（または条の外の項）ごとに、新旧の対照の行を作る。

    突き合わせはノードID（位置と`key`）による。条の同一性や改正箇所を示すものではない。
    """
    ou = {u.id: u for u in old.units()}
    nu = {u.id: u for u in new.units()}
    order = [u.id for u in new.units()] + [i for i in ou if i not in nu]
    out = []
    for uid in order:
        a, b = ou.get(uid), nu.get(uid)
        if a and b and a.node.content_key() == b.node.content_key():
            continue
        ab = blocks(a.node) if a else []
        bb = blocks(b.node) if b else []
        sm = difflib.SequenceMatcher(None, [x[0] for x in ab], [x[0] for x in bb], autojunk=False)
        rows = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for x, y in zip(ab[i1:i2], bb[j1:j2]):
                    if same_row(x[3], y[3]) if y[1] == "row" else x[2] == y[2]:
                        rows.append({"state": "same", "kind": y[1], "old": [(x[2], False)], "new": [(y[2], False)]})
                    else:
                        o, n = char_diff(x[2], y[2])
                        rows.append({"state": "changed", "kind": y[1], "old": mark_carried(o, x[3]),
                                     "new": mark_carried(n, y[3])})
                continue
            for x in ab[i1:i2]:
                rows.append({"state": "deleted", "kind": x[1], "old": mark_carried([(x[2], True)], x[3]), "new": None})
            for y in bb[j1:j2]:
                rows.append({"state": "added", "kind": y[1], "old": None, "new": mark_carried([(y[2], True)], y[3])})
        if a and b and all(r["state"] == "same" for r in rows):
            rows.append({"state": "spans"})             # 字は同じで、表のセルの結合だけが違う
        out.append({"id": uid, "label": (b or a).label, "state": "added" if not a else "deleted" if not b else "changed",
                    "is_deleted": bool(b) and b.node.is_deleted, "rows": fold_same_rows(rows)})
    return out


def fold_same_rows(rows: list[dict]) -> list[dict]:
    """変わらない表の行が続くところを「変更のない行 N」にまとめる。

    変わらない表の行は必ずここで畳むので、続く欄に補った字の印（`mark_carried`）を付けていない。
    """
    out, run = [], 0
    for r in rows:
        if r["state"] == "same" and r["kind"] == "title":
            continue                                    # 変わらない条の見出しは、表の題で足りる
        if r["state"] == "same" and r["kind"] == "row":
            run += 1
            continue
        if run:
            out.append({"state": "folded", "count": run})
            run = 0
        out.append(r)
    if run:
        out.append({"state": "folded", "count": run})
    return out


def unit_history(law: Law, uid: str) -> list[dict]:
    """番号（ノードID）で対応させた、その条の変遷。中身が変わった版だけを並べる。

    本文のない版は`unknown`（変わったか分からない）として並べ、その次の本文のある版は`resumed`（前の版と比べられない）
    として並べる。本文のない版をまたいで「変わっていない」とは言わない（docs/policy.md「本文のない版」）。
    条がその前にもその後にもないときは、どちらも並べない。
    """
    out, last, gaps = [], None, []
    for rev in law.revs:
        if not rev.has_text:
            gaps.append(rev)
            continue
        u = rev.unit(uid)
        text = u.node.content_key() if u else None
        if gaps:
            if text is not None or last is not None:
                out += [{"rev": g, "state": "unknown", "present": False} for g in gaps]
                out.append({"rev": rev, "state": "resumed", "present": text is not None})
            gaps = []
        elif text != last:
            state = "added" if last is None and text is not None else "deleted" if text is None else "changed"
            if u and u.node.is_deleted:
                state = "repealed"
            if rev.index == 0:
                state = "enacted"
            out.append({"rev": rev, "state": state, "present": text is not None})
        last = text
    if gaps and last is not None:
        out += [{"rev": g, "state": "unknown", "present": False} for g in gaps]
    return out


def here_in(history: list[dict], rev: "Rev") -> str | None:
    """変遷のうち、その版の時点の中身を作った版のID。"""
    found = None
    for h in history:
        if h["rev"].index <= rev.index:
            found = h["rev"].id
    return found


def _one_line(t: str) -> str:
    """書き出しや一言に使うとき、本文の改行を空白にする。そのままだと、ブラウザが前後の行をつないで見せることがある。"""
    return t.replace("\n", " ")


def _cut(t: str, limit: int, more: bool = False) -> str:
    """先頭から`limit`字で切り、続きがあれば「…」を付ける。字は変えない。"""
    end = limit
    # 異体字セレクタ（IVS等）・結合文字を、前の字から切り離さない
    while end < len(t) and unicodedata.category(t[end]) in ("Mn", "Me"):
        end += 1
    if len(t) <= end:
        return t + "…" if more else t
    return t[:end] + "…"


def _lead(node: Node) -> str:
    """書き出しの先頭に置く文。項の番号を除き、項の見出しがあれば前に付ける。"""
    return node.caption + re.sub(r"^[０-９0-9]+　", "", _one_line(node.text))


def preview(node: Node, limit: int = 48) -> str:
    """目次に添える書き出し（本文の先頭）。"""
    first = node if node.kind == "line" else next((n for n in node.walk() if n.kind in ("paragraph", "item") and n.text), None)
    return _cut(_lead(first), limit) if first else ""


def excerpt(node: Node, limit: int = 100) -> str:
    """ページの説明（meta description・OGP）に使う本文の書き出し。項・号の文を順に空白でつなぎ、
    `limit`字で切る。項・号の外の文（表・図等）に当たったら、途中が抜けて前後が続いて見えないよう、そこで切って
    「…」を付ける。"""
    texts: list[str] = []
    more = False
    for n in node.walk():
        if n is node or n.kind in ("article", "paragraph", "item"):
            if n.kind in ("paragraph", "item") and n.text:
                texts.append(n.caption + _one_line(n.text) if texts else _lead(n))
        elif n.text or n.children or n.kind == "figure":
            more = True
            break
    if not texts:
        return ""
    return _cut(" ".join(texts), limit, more=more)
