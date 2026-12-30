"""出典の資料の実体（`loj-history/v1alpha2`の`artifacts`）の写しを、ブラウザで開ける名前でサイトに置く。

共通アーカイブ（loj-artifacts）のファイル名は、媒体によらず`.bin`で終わり、配信元も媒体の種類を返さないので、
リンクしてもブラウザで開けない。そこで、生成のときに取得し、媒体に合う拡張子を付けて`sources/`に置く
（docs/policy.md「出典の資料」）。保存する場所はアーカイブで、サイトに置くのは閲覧のための写しである。
"""

from __future__ import annotations

import hashlib
import http.client
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, ".sources")
ARCHIVE = "https://raw.githubusercontent.com/law-of-japan/loj-artifacts/main/artifacts/"   # 原典資料の共通アーカイブ
# 写しを置く媒体。HTML等は、サイトのドメインで動くページになるので置かない
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
MAX_FILE = 16 * 1024 * 1024         # アーカイブの1ファイルの上限
MAX_TOTAL = 200 * 1000 * 1000       # 写しの合計の上限。GitHub Pagesの1GBを、ページと分け合うため
ATTEMPTS = 3


class SourceError(Exception):
    """写しをサイトに置けない（SHA-256の不一致、大きさの超過）。"""


class Unavailable(Exception):
    """アーカイブから取得できない。"""


def referenced(history: dict) -> dict[str, str]:
    """根拠（`source`と`artifacts`の組）が指す資料のうち、写しを置くもの。`{SHA-256: ファイル名}`。"""
    found: set[tuple[str, str]] = set()

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("source"), str):
                found.update((x["source"], d) for d in x.get("artifacts") or [])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk({k: v for k, v in history.items() if k != "sources"})
    out = {}
    for src in history.get("sources") or []:
        for a in src.get("artifacts") or []:
            ext = EXTENSIONS.get(a["mediaType"])
            if ext and (src["id"], a["digest"]) in found:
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
    out, total = {}, 0
    for sha in sorted(shas):
        path = os.path.join(directory, sha)
        data = None
        if os.path.isfile(path):
            with open(path, "rb") as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() != sha:
                data = None
        if data is None:
            try:
                data = download(f"{ARCHIVE}{sha}.bin", opener, wait)
            except Unavailable as e:
                print(f"出典の資料を取得できないので、アーカイブへリンクする: {e}", file=sys.stderr)
                continue
            actual = hashlib.sha256(data).hexdigest()
            if actual != sha:
                raise SourceError(f"出典の資料のSHA-256が、正本の値と違う: {actual}（正本の値: {sha}）")
            os.makedirs(directory, exist_ok=True)
            with open(path + ".partial", "wb") as f:
                f.write(data)
            os.replace(path + ".partial", path)
        total += len(data)
        if total > MAX_TOTAL:
            raise SourceError(f"出典の資料の写しの合計が、上限（{MAX_TOTAL // 1_000_000} MB）を超える。"
                              "置き場所を決め直す（docs/policy.md「出典の資料」）")
        out[sha] = path
    return out
