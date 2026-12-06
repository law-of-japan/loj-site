"""Contrast of the reading site's main color pairs, in the light (DADS) and the dark (the site's own) schemes.

The colors are read from the CSS itself: the role variables of site.css (--ink, --accent, ...) are
resolved through the vendored DADS tokens (assets/dads/tokens.css). The thresholds are those of DADS
and WCAG 2.2: 4.5:1 for text, 3:1 for the boundaries of controls and the focus indicator.
"""
import re
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "loj_site" / "assets"
TOKENS = (ASSETS / "dads" / "tokens.css").read_text(encoding="utf-8")
SITE = (ASSETS / "site.css").read_text(encoding="utf-8")

DARK = "@media screen and (prefers-color-scheme: dark)"
SYSTEM_DARK = 'html:not([data-theme="light"]) {'  # the system prefers dark, and the reader did not pick light
EXPLICIT_DARK = 'html[data-theme="dark"] {'      # the reader picked dark with the 配色の切替
DECL = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")
VAR = re.compile(r"^var\((--[\w-]+)\)$")


def declarations(block):
    return {k: v.strip() for k, v in DECL.findall(re.sub(r"/\*.*?\*/", "", block, flags=re.S))}


def root_block(css, start=0):
    m = re.compile(r":root\s*\{([^}]*)\}").search(css, start)
    return m.group(1)


def selector_block(css, selector):
    return re.compile(r"\{([^}]*)\}").search(css, css.index(selector) + len(selector) - 1).group(1)


def scheme(dark):
    tokens = declarations(root_block(TOKENS))
    roles = declarations(root_block(SITE))
    if dark:
        roles.update(declarations(selector_block(SITE, SYSTEM_DARK)))
    return {**tokens, **roles}


def resolve(env, name, seen=()):
    if name in seen:
        raise ValueError(f"circular reference: {name}")
    if name not in env:
        raise KeyError(f"undefined: {name}")
    value = env[name]
    m = VAR.match(value)
    return resolve(env, m.group(1), (*seen, name)) if m else value


def luminance(hex_color):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"not an opaque #rrggbb color: {hex_color}")

    def channel(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(h[i:i + 2]) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (foreground, background, where it is used)
TEXT_PAIRS = [
    ("--ink", "--bg", "本文（地）"), ("--ink", "--paper", "法令の本文・表"),
    ("--muted", "--bg", "補助の文字（地）"), ("--muted", "--paper", "補助の文字（紙）"),
    ("--link", "--paper", "リンク"), ("--link", "--bg", "リンク（地）"),
    ("--link-visited", "--paper", "訪問済みのリンク"), ("--link-visited", "--bg", "訪問済みのリンク（地）"),
    ("--link-hover", "--paper", "リンク（hover）"), ("--link-hover", "--bg", "リンク・折りたたみの見出し（hover、地）"),
    ("--link-active", "--paper", "リンク（押下）"),
    ("--accent", "--paper", "ボタンの文字"), ("--paper", "--accent", "チップ・主なボタン"),
    ("--paper", "--ok", "チップ（新設）"), ("--paper", "--ng", "チップ（削除）"),
    ("--ink", "--mark", "リンク先の強調"),
    ("--ok", "--ok-bg", "新旧対照の改正後の文字"), ("--ng", "--ng-bg", "新旧対照の改正前の文字"),
    ("--warn", "--warn-bg", "LoJによる要約のラベル"), ("--ok", "--bg", "コピーの知らせ"), ("--ng", "--bg", "日付の知らせ"),
    ("--ink-strong", "--surface", "表の見出しのセル"), ("--ink", "--hover-bg", "目次の項目のhover"),
    ("--muted", "--hover-bg", "目次の書き出しのhover"),
    ("--button", "--paper", "配色の切替の文字"), ("--button-hover", "--button-hover-bg", "配色の切替の文字（hover）"),
    ("--button-active", "--button-active-bg", "配色の切替の文字（押下）"),
    ("--ink", "--info-bg", "注釈ブロックの文字"), ("--link", "--info-bg", "注釈ブロックのリンク"),
]
NON_TEXT_PAIRS = [
    ("--border", "--paper", "入力欄・チップの枠"), ("--border", "--bg", "入力欄の枠（地）"),
    ("--accent", "--paper", "ボタンの枠"), ("--ok", "--paper", "帯の枠（同じ）"), ("--warn", "--paper", "帯・LoJによる要約の枠"),
    ("--accent", "--bg", "年表の今の版の印"), ("--button", "--paper", "配色の切替の枠"),
    ("--button-hover", "--button-hover-bg", "配色の切替の枠（hover）"),
    ("--button-active", "--button-active-bg", "配色の切替の枠（押下）"),
]


class ContrastTest(unittest.TestCase):
    def check(self, dark):
        env = scheme(dark)
        for fg, bg, where, minimum in ([(*p, 4.5) for p in TEXT_PAIRS] + [(*p, 3.0) for p in NON_TEXT_PAIRS]):
            with self.subTest(dark=dark, pair=f"{fg} on {bg}", where=where):
                ratio = contrast(resolve(env, fg), resolve(env, bg))
                self.assertGreaterEqual(ratio, minimum, f"{where}: {ratio:.2f}:1")
        # the focus indicator is a black outline with a yellow ring: one of them must stand out
        for bg in ("--bg", "--paper"):
            with self.subTest(dark=dark, focus_on=bg):
                ratio = max(contrast(resolve(env, c), resolve(env, bg)) for c in ("--focus-outline", "--focus-ring"))
                self.assertGreaterEqual(ratio, 3.0)

    def test_light(self):
        self.check(dark=False)

    def test_dark(self):
        self.check(dark=True)

    def test_dark_scheme_overrides_every_color_role(self):
        light = declarations(root_block(SITE))
        dark = declarations(selector_block(SITE, SYSTEM_DARK))
        fixed = {"--focus-ring", "--focus-outline"}  # DADS: never changed
        colors = {k for k, v in light.items() if "color" in v} - fixed
        self.assertEqual(sorted(colors - dark.keys()), [])

    def test_every_token_used_exists(self):
        tokens = declarations(root_block(TOKENS))
        for name in ("site.css",):
            css = (ASSETS / name).read_text(encoding="utf-8")
            used = set(re.findall(r"var\((--(?:color|font|line-height|border-radius|elevation)[\w-]*)\)", css))
            with self.subTest(file=name):
                self.assertEqual(sorted(used - tokens.keys()), [])

    def test_dark_scheme_blocks_declare_the_same_values(self):
        # the dark scheme is written twice: once for the system's preference, once for the reader's choice
        system = selector_block(SITE, SYSTEM_DARK)
        explicit = selector_block(SITE, EXPLICIT_DARK)
        self.assertNotEqual(declarations(system), {})
        self.assertEqual(declarations(explicit), declarations(system))
        self.assertIn("color-scheme: dark", explicit)

    def test_dark_scheme_is_for_screens_only(self):
        # printing from a dark browser must still give the light scheme on paper
        queries = re.findall(r"@media[^{]*prefers-color-scheme:\s*dark[^{]*\{", SITE)
        self.assertEqual([q for q in queries if not q.startswith(DARK)], [])
        # the reader's choice, too: every rule on data-theme is inside a screen-only @media
        for m in re.finditer(r'html(?::not\()?\[data-theme="(?:light|dark)"\]', SITE):
            before = SITE[:m.start()]
            query = before[before.rindex("@media"):]
            with self.subTest(at=m.start()):
                self.assertTrue(query.startswith("@media screen"), query[:40])
                self.assertEqual(query.count("{") - query.count("}"), 1)

    def test_no_raw_color_values(self):
        # colors are written by role and resolved through the tokens, so that the tests above see them
        templates = ASSETS.parent / "templates"
        for path in [ASSETS / "site.css", ASSETS / "theme.js", *sorted(templates.glob("*.html"))]:
            name = path.name
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(", text), [])


class ContrastFormulaTest(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(contrast("#ffffff", "#ffffff"), 1.0, places=2)
        self.assertAlmostEqual(contrast("#767676", "#ffffff"), 4.54, places=2)


if __name__ == "__main__":
    unittest.main()
