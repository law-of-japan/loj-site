"""出典の資料の実体の写しを、ブラウザで開ける名前でサイトに置く。

共通アーカイブ（loj-artifacts）のファイル名は、媒体によらず`.bin`で終わり、配信元も媒体の種類を返さないので、
リンクしてもブラウザで開けない。そこで、生成のときに取得し、媒体に合う拡張子を付けて`sources/`に置く
（docs/policy.md「出典の資料」）。保存する場所はアーカイブで、サイトに置くのは閲覧のための写しである。
"""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, ".sources")
ARCHIVE = "https://raw.githubusercontent.com/law-of-japan/loj-artifacts/main/artifacts/"   # 原典資料の共通アーカイブ
# 写しを置く媒体。HTML等は、サイトのドメインで動くページになるので置かない
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
MAX_FILE = 16 * 1024 * 1024         # アーカイブの1ファイルの上限
MAX_TOTAL = 200 * 1000 * 1000       # 写しの合計の上限。GitHub Pagesの1GBを、ページと分け合うため
ATTEMPTS = 3
WORKERS = 4                         # 同時に取得する数
# `loj-history/v1alpha1`の`fixed`の項目（ガイドライン「`loj-history/v1alpha1`の間の`fixed`の書き方」）。`; `で区切って並ぶ
FIXED_ITEM = re.compile(r"(sha256:[0-9a-f]{64})\s+(\w+/[\w.+-]+)(?:\s+(.+))?", re.DOTALL)


class SourceError(Exception):
    """写しをサイトに置けない（SHA-256の不一致、1件の大きさの超過）。"""


class Unavailable(Exception):
    """アーカイブから取得できない。"""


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


def referenced(history: dict) -> dict[str, str]:
    """根拠が指す資料のうち、写しを置くもの。`{SHA-256: ファイル名}`。"""
    refs: list[dict] = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("source"), str):
                refs.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk({k: v for k, v in history.items() if k != "sources"})
    srcs = {s["id"]: s for s in history.get("sources") or []}
    out = {}
    for ref in refs:
        for a in artifacts(srcs.get(ref["source"], {}), ref.get("artifacts")):
            ext = EXTENSIONS.get(a["mediaType"])
            if ext:
                sha = a["digest"].removeprefix("sha256:")
                out[sha] = f"{sha}.{ext}"
    return out


def download(url: str, opener=urllib.request.urlopen, wait: float = 2) -> bytes:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with opener(url, timeout=60) as r:
                data = r.read(MAX_FILE + 1)
        except (OSError, http.client.HTTPException) as e:
            missing = isinstance(e, urllib.error.HTTPError) and e.code == 404
            if missing or attempt == ATTEMPTS:
                raise Unavailable(f"{url}: {e}") from e
            time.sleep(wait * attempt)
            continue
        if len(data) > MAX_FILE:
            raise SourceError(f"出典の資料が大きすぎる（{MAX_FILE}バイトを超える）: {url}")
        return data
    raise AssertionError("unreachable")


def fetch(shas, directory: str = CACHE_DIR, opener=urllib.request.urlopen, wait: float = 2) -> dict[str, str]:
    """資料を取得し、`{SHA-256: 手元のパス}`を返す。すでに正しいものがあれば、取得しない。

    取得できない資料は、知らせて除く（ページはアーカイブへリンクする）。通信の失敗で、毎日の作り直しを
    止めないためである。SHA-256が違うときは、内容を信用できないので止める。
    """
    def one(sha: str) -> str | None:
        path = os.path.join(directory, sha)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == sha:
                    return path
        try:
            data = download(f"{ARCHIVE}{sha}.bin", opener, wait)
        except Unavailable as e:
            print(f"出典の資料を取得できないので、アーカイブへリンクする: {e}", file=sys.stderr)
            return None
        actual = hashlib.sha256(data).hexdigest()
        if actual != sha:
            raise SourceError(f"出典の資料のSHA-256が、正本の値と違う: {actual}（正本の値: {sha}）")
        os.makedirs(directory, exist_ok=True)
        with open(path + ".partial", "wb") as f:
            f.write(data)
        os.replace(path + ".partial", path)
        return path

    shas = sorted(shas)
    with ThreadPoolExecutor(WORKERS) as pool:
        return {sha: path for sha, path in zip(shas, pool.map(one, shas)) if path}


def fit(laws: dict[str, dict[str, str]], files: dict[str, str]) -> dict[str, str]:
    """取得した資料（`files`）のうち、写しを置くもの。`laws`は法令ごとの`referenced`。

    合計が`MAX_TOTAL`に収まるよう、資料の少ない法令から順に、法令ごとに置く。収まらない法令は、知らせて除く
    （ページはアーカイブへリンクする）。正本に資料が増えただけで、サイトの生成を止めないためである。
    """
    sizes = {sha: os.path.getsize(path) for sha, path in files.items()}
    groups = {rid: {sha for sha in names if sha in files} for rid, names in laws.items()}
    out, total = {}, 0
    for rid in sorted(groups, key=lambda r: (sum(sizes[s] for s in groups[r]), r)):
        new = [sha for sha in sorted(groups[rid]) if sha not in out]
        size = sum(sizes[sha] for sha in new)
        if total + size > MAX_TOTAL:
            print(f"{rid}: 出典の資料の写しが上限（合計{MAX_TOTAL // 1_000_000} MB）に収まらないので、アーカイブへリンクする",
                  file=sys.stderr)
            continue
        out |= {sha: files[sha] for sha in new}
        total += size
    return out
