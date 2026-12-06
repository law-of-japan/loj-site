"""日付の表示。西暦に和暦を添える（例: 1948年（昭和23年）7月20日）。"""

from __future__ import annotations

import datetime as dt

ERAS = [  # (始まりの日, 元号)
    (dt.date(2019, 5, 1), "令和"),
    (dt.date(1989, 1, 8), "平成"),
    (dt.date(1926, 12, 25), "昭和"),
    (dt.date(1912, 7, 30), "大正"),
    (dt.date(1868, 10, 23), "明治"),
]


def wareki_year(d: dt.date) -> str:
    for start, name in ERAS:
        if d >= start:
            y = d.year - start.year + 1
            return f"{name}{'元' if y == 1 else y}年"
    return ""


def jp(value: str | dt.date | None, wareki: bool = True) -> str:
    if not value:
        return ""
    d = dt.date.fromisoformat(value) if isinstance(value, str) else value
    w = wareki_year(d) if wareki else ""
    return f"{d.year}年{f'（{w}）' if w else ''}{d.month}月{d.day}日"
