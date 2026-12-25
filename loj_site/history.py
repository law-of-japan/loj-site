"""履歴マニフェスト（history.yaml）から、掲載する版を選んで並べる。

loj-view（派生ビューの試作）の選び方と並べ方を移したもの。規則の名前は
`confirmed-date-active-v1`。並び順は一つの並べ方であり、収録の網羅性を示さない。
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

RULE_NAME = "confirmed-date-active-v1"


# ---------------------------------------------------------------- 時点値（TIME-03）

def is_confirmed_date(tp) -> bool:
    """精度が日の`date`、または`base`が確定日の`derived`なら真。"""
    if not isinstance(tp, dict):
        return False
    st = tp.get("state")
    if st == "date":
        return tp.get("precision") == "day"
    if st == "derived":
        return is_confirmed_date(tp.get("base"))
    return False


def tp_value(tp) -> str | None:
    return tp.get("value") if is_confirmed_date(tp) else None


def tp_raw(tp) -> str:
    if not isinstance(tp, dict):
        return ""
    return tp.get("raw") or tp.get("reason") or ""


def based_on_id(rev) -> str | None:
    b = rev.get("basedOn")
    return b if isinstance(b, str) else None


def based_on_kind(rev) -> str:
    """`origin`（起点）、`id`（版を指す）、`unknown`（不明）のどれか。"""
    b = rev.get("basedOn")
    if b is None:
        return "origin"
    if isinstance(b, str):
        return "id"
    return "unknown"


def text_status(rev) -> str:
    return (rev.get("text") or {}).get("status", "absent")


# ---------------------------------------------------------------- 選択と並べ方

@dataclass
class Plan:
    listed: list[dict]                         # 施行日の順に並べた、掲載する版
    unlisted: list[tuple[dict, str]]           # (rev, 状態または理由)
    concurrent: dict[str, list[str]]           # rev -> 併存する版
    staged: dict[str, list[dict]]              # rev -> [後の施行時点のRevision]
    by_id: dict[str, dict] = field(default_factory=dict)
    undated: list[dict] = field(default_factory=list)  # 施行日だけが確定しない、本文のある版（記録の順）


def has_conditions(r: dict) -> bool:
    """適用の条件（改正法の経過措置等）が記録されている版か（loj-spec HIST-07）。"""
    return (r.get("applicability") or {}).get("state") == "conditions"


def siblings(r: dict, revs: list[dict]) -> list[str]:
    """併存する版（同じ基礎の版を持つ、`status: active`の別の版）のrevision_id。"""
    b = based_on_id(r)
    return sorted(o["id"] for o in revs
                  if o is not r and o.get("status") == "active" and based_on_id(o) == b) if b else []


def is_undated(r: dict) -> bool:
    """施行日の確定しない版のうち、版ページに本文を出す版（docs/policy.md「施行日の確定しない版」）。

    `status: active`で、本文があり（`text.status`が`absent`でない）、適用の条件が記録されていないもの。
    """
    return (r.get("status") == "active" and not is_confirmed_date(r.get("effective"))
            and text_status(r) != "absent"
            and not has_conditions(r))


def select(history: dict) -> Plan:
    """掲載する版を選び、確定施行日の順に並べる。

    1. `status: active`でない版は含めない。
    2. 施行時点が確定日でない版は含めない。
    3. 適用の条件が記録されている版（`has_conditions`）は、併存する版（同じ基礎の版を持つ、
       `status: active`の別の版）があれば含めない。一本の列に並べると、どちらが先かを決めることになるためである。
       併存する版がなければ含め、条件の原文をページで示す（docs/policy.md「適用の条件がある版」）。
    4. 残りを確定施行日の順に並べる。同日内は`basedOn`の先後を守り、次に置ける版が
       複数ならrevision_idの順とする。

    2.で除いた版のうち本文のあるもの（`is_undated`）は、`undated`に別に並べる。並べ方には入れない。
    """
    revs = history.get("revisions", [])
    by_id = {r["id"]: r for r in revs}
    listed, unlisted = [], []
    for r in revs:
        status = r.get("status")
        if status != "active":
            reason = f"status: {status}"
            rb = r.get("replacedBy")
            if rb:
                reason += f"（置換先: {', '.join(rb.get('revisions', []))}）"
            unlisted.append((r, reason))
        elif not is_confirmed_date(r.get("effective")):
            eff = r.get("effective") or {}
            unlisted.append((r, f"施行時点が確定日でない（state: {eff.get('state')}。原表記: {tp_raw(eff) or '—'}）"))
        elif has_conditions(r) and siblings(r, revs):
            conds = [c.get("text", "") for c in r["applicability"].get("conditions", [])]
            unlisted.append((r, "適用の条件が記録されていて、併存する版がある。条件: " + " ／ ".join(conds)))
        else:
            listed.append(r)

    remaining = list(listed)
    ordered: list[dict] = []
    while remaining:
        day = min(r["effective"]["value"] for r in remaining)
        same = [r for r in remaining if r["effective"]["value"] == day]
        same_ids = {r["id"] for r in same}
        ready = [r for r in same if based_on_id(r) not in same_ids]
        if not ready:
            raise ValueError(f"basedOn が同日内で循環している: {sorted(same_ids)}")
        nxt = min(ready, key=lambda r: r["id"])
        ordered.append(nxt)
        remaining.remove(nxt)

    # 併存する版（同じ基礎の版を持つ版）
    concurrent: dict[str, list[str]] = {}
    for r in ordered:
        others = siblings(r, revs)
        if others:
            concurrent[r["id"]] = others

    # 後に段階施行の施行時点がある版
    staged: dict[str, list[dict]] = {}
    for later in revs:
        if later.get("status") != "active":
            continue
        if not any("enactment" in b for b in later.get("basis", []) or []):
            continue
        cur = based_on_id(later)
        seen = set()
        while cur and cur in by_id and cur not in seen:
            seen.add(cur)
            staged.setdefault(cur, []).append(later)
            cur = based_on_id(by_id[cur])

    undated = [r for r in revs if is_undated(r)]
    return Plan(ordered, unlisted, concurrent, staged, by_id, undated)


def current(plan: Plan, today: dt.date) -> dict | None:
    """今の版: 掲載する版のうち、確定施行日が今日以前で、施行日の順で最後のもの。"""
    found = None
    for r in plan.listed:
        if dt.date.fromisoformat(r["effective"]["value"]) <= today:
            found = r
    return found
