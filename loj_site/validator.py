"""検査器（loj-validator）を取得し、版パッケージを検査して意味ASTを読む。

    python -m loj_site.validator        # 固定した版のリリースを取得する

使う版とOSごとのSHA-256は、リポジトリの`validator.json`に固定する。リリースに添付された`SHA256SUMS`は
根拠にしない。リリースが差し替えられると、一緒に差し替えられるためである。

出力の形は、loj-validatorの`docs/output-contract.md`（報告）と、loj-specのAST-01（意味AST）による。
"""

from __future__ import annotations

import functools
import hashlib
import http.client
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, "validator.json")
INSTALL_DIR = os.path.join(ROOT, ".validator")
RELEASES = "https://github.com/law-of-japan/loj-validator/releases/download"
TARGETS = {("Linux", "x86_64"): "x86_64-unknown-linux-musl",
           ("Windows", "amd64"): "x86_64-pc-windows-msvc",
           ("Darwin", "arm64"): "aarch64-apple-darwin"}
MAX_BYTES = 64 * 1024 * 1024
ATTEMPTS = 3                # 取得を試す回数。通信の一時の失敗で、毎日の作り直しを止めないため
LEVELS = ("L0", "L1")       # サイトが求める適合レベル。意味ASTはL1に合格した版にだけ出る


class ValidatorError(Exception):
    """検査器を取得・実行できない。正本についての所見ではない。"""


class NotConforming(Exception):
    """版パッケージがL0・L1に合格しない（違反、または未完了）。"""


# ---------------------------------------------------------------- 取得

def load_pins(path: str = PINS) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def target() -> str:
    key = (platform.system(), platform.machine().lower())
    if key not in TARGETS:
        raise ValidatorError(f"{' '.join(key)}のビルド済みの検査器はない。loj-validatorをソースからビルドし、"
                             "環境変数LOJ_VALIDATORに実行ファイルのパスを入れる")
    return TARGETS[key]


def installed_path(version: str, directory: str = INSTALL_DIR) -> str:
    return os.path.join(directory, version, "loj-validator" + (".exe" if os.name == "nt" else ""))


def check_sha256(data: bytes, expected: str, name: str):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValidatorError(f"{name}のSHA-256が、validator.jsonの値と違う: {actual}（固定した値: {expected}）")


def download(url: str, opener=urllib.request.urlopen, wait: float = 2) -> bytes:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with opener(url, timeout=60) as r:
                data = r.read(MAX_BYTES + 1)
        except (OSError, urllib.error.URLError, http.client.HTTPException) as e:
            if attempt == ATTEMPTS:
                raise ValidatorError(f"検査器を取得できない: {url}: {e}") from e
            time.sleep(wait * attempt)
            continue
        if len(data) > MAX_BYTES:
            raise ValidatorError(f"検査器が大きすぎる（{MAX_BYTES}バイトを超える）: {url}")
        return data
    raise AssertionError("unreachable")


def fetch(pins: dict | None = None, directory: str = INSTALL_DIR, opener=urllib.request.urlopen,
          wait: float = 2) -> str:
    """固定した版の検査器を取得し、SHA-256が合うときだけ置く。すでに正しいものがあれば、取得しない。"""
    pins = pins or load_pins()
    version, tgt = pins["version"], target()
    expected = pins["sha256"][tgt]
    path = installed_path(version, directory)
    if os.path.isfile(path):
        with open(path, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() == expected:
                return path
    name = f"loj-validator-{version}-{tgt}" + (".exe" if "windows" in tgt else "")
    data = download(f"{RELEASES}/v{version}/{name}", opener, wait)
    check_sha256(data, expected, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    partial = path + ".partial"
    with open(partial, "wb") as f:
        f.write(data)
    os.chmod(partial, 0o755)
    os.replace(partial, path)
    return path


@functools.lru_cache(maxsize=None)
def _verified(path: str, version: str, sha256: str | None) -> str:
    if sha256:
        with open(path, "rb") as f:
            check_sha256(f.read(), sha256, path)
    reported = _run([path, "--version"]).stdout.decode("utf-8", "replace").strip()
    if reported != f"loj-validator {version}":
        raise ValidatorError(f"検査器の版が、validator.jsonの版（{version}）と違う: {path}: {reported!r}")
    return path


def find() -> str:
    """使う検査器のパス。`LOJ_VALIDATOR`があればそれを、なければ`fetch`で置いたものを使う。

    `LOJ_VALIDATOR`はソースからビルドしたもののこともあるので、SHA-256は比べず、版だけを確かめる。
    """
    pins = load_pins()
    explicit = os.environ.get("LOJ_VALIDATOR")
    path = explicit or installed_path(pins["version"])
    if not os.path.isfile(path):
        raise ValidatorError(f"検査器がない: {path}（python -m loj_site.validator で取得する）")
    return _verified(path, pins["version"], None if explicit else pins["sha256"][target()])


# ---------------------------------------------------------------- 実行

def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValidatorError(f"検査器を実行できない: {cmd[0]}: {e}") from e


def _describe(d: dict) -> str:
    loc = d.get("location") or {}
    place = loc.get("path") or loc.get("file") or ""
    if "start" in loc:
        place += f"（{loc['start']}バイト目）"
    elif loc.get("pointer"):
        place += f"（{loc['pointer']}）"
    return f"{d.get('rule', '')} {place}: {d.get('message', '')}"


def read_ast(package: str) -> dict:
    """版パッケージ（`law.yaml`のあるディレクトリ）を検査し、意味ASTを返す。

    L0・L1のどちらかに合格しなければ`NotConforming`とする。違反と未完了は区別して文に書く。
    """
    exe = find()
    with tempfile.TemporaryDirectory(prefix="loj-ast-") as tmp:
        out = os.path.join(tmp, "ast.json")
        levels = [a for level in LEVELS for a in ("--level", level)]
        r = _run([exe, "check", package, *levels, "--format", "json", "--ast", out])
        try:
            report = json.loads(r.stdout.decode("utf-8"))
        except ValueError as e:
            raise ValidatorError(f"検査器の出力がJSONでない（終了コード{r.returncode}）: {package}") from e
        if "error" in report:
            err = report["error"]
            raise ValidatorError(f"検査器がエラーで終わった: {package}: {err.get('kind')}: {err.get('message')}")
        results = {x["check"]: x["result"] for x in report.get("results", [])}
        if r.returncode != 0 or any(results.get(level) != "pass" for level in LEVELS):
            state = "違反" if "fail" in results.values() else "未完了"
            lines = [f"版パッケージが検査に合格しない（{state}）: {package}"]
            lines += ["  " + _describe(d) for d in report.get("diagnostics", [])[:10]]
            raise NotConforming("\n".join(lines))
        try:
            with open(out, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as e:
            raise ValidatorError(f"検査器が意味ASTを出していない: {package}: {e}") from e


def main() -> int:
    try:
        path = fetch()
        _verified(path, load_pins()["version"], None)
    except ValidatorError as e:
        print(e, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
