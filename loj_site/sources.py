"""出典の資料の実体と、その置き場所。

共通アーカイブ（loj-artifacts）のファイル名は、媒体によらず`.bin`で終わり、GitHubは媒体の種類を返さないので、
リンクしてもブラウザで開けない。アーカイブの複製は、同じファイルを媒体の種類を付けて返すので、PDF・画像は
複製へリンクする（docs/policy.md「出典の資料」）。
"""

from __future__ import annotations

import re

ARCHIVE = "https://raw.githubusercontent.com/law-of-japan/loj-artifacts/main/artifacts/"   # 原典資料の共通アーカイブ
REPLICA = "https://s3.isk01.sakurastorage.jp/loj-artifacts/artifacts/"   # アーカイブの複製。媒体の種類を返す
# 複製がブラウザで開ける形で返す媒体（loj-artifactsの`scripts/sync-replica.sh`が種類を付けるもの）
VIEWABLE = {"application/pdf", "image/jpeg", "image/png"}
# `loj-history/v1alpha1`の`fixed`の項目（ガイドライン「`loj-history/v1alpha1`の間の`fixed`の書き方」）。`; `で区切って並ぶ
FIXED_ITEM = re.compile(r"(sha256:[0-9a-f]{64})\s+(\w+/[\w.+-]+)(?:\s+(.+))?", re.DOTALL)


def artifacts(src: dict, digests: list[str] | None) -> list[dict]:
    """出典の資料の実体のうち、根拠が指すもの。`digest`・`mediaType`と、あれば`part`・`size`を持つ。

    `loj-history/v1alpha2`では、根拠が`artifacts`で実体を選ぶ（`digests`）。`loj-history/v1alpha1`では、実体を
    `fixed`の文字列に並べ、根拠は出典だけを指すので、その全部とする。
    """
    if src.get("artifacts"):
        return [a for a in src["artifacts"] if a["digest"] in (digests or [])]
    fixed = src.get("fixed")
    items = (FIXED_ITEM.fullmatch(x.strip()) for x in fixed.split(";")) if isinstance(fixed, str) else ()
    return [{"digest": m[1], "mediaType": m[2], "part": m[3]} for m in items if m]


def link(artifact: dict) -> tuple[str, bool]:
    """実体へのリンクと、ブラウザで開けるか。"""
    viewable = artifact["mediaType"] in VIEWABLE
    sha = artifact["digest"].removeprefix("sha256:")
    return f"{REPLICA if viewable else ARCHIVE}{sha}.bin", viewable
