from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("CODEX_RELAY_TEST_MODE", "1")

from codex_relay import i18n
from codex_relay.i18n import display_width, format_number, normalize_language, pad_display, resolve_language


ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ("zh-Hans", "zh-Hant", "en", "ja")
_PRINTF = re.compile(r"%(?:\d+\$)?(?:@|lld|ld|d|i|s|\.\d+f|f)")
_NAMED = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def load_catalogs():
    ui = json.loads((ROOT / "i18n" / "strings.json").read_text(encoding="utf-8"))
    cli = json.loads((ROOT / "i18n" / "cli.json").read_text(encoding="utf-8"))
    merged = dict(ui)
    merged.update(cli)
    return ui, cli, merged


class CatalogTests(unittest.TestCase):
    def test_four_language_catalog_is_complete(self) -> None:
        _, _, merged = load_catalogs()
        self.assertIn("自动续跑", merged)
        for key, entry in merged.items():
            self.assertIsInstance(entry, dict, key)
            for language in LANGUAGES:
                value = entry.get(language)
                self.assertIsInstance(value, str, f"{key!r} missing {language}")
                self.assertTrue(value.strip(), f"{key!r} empty {language}")

    def test_resume_navigation_in_all_languages(self):
        _, _, merged = load_catalogs()
        self.assertEqual(merged["自动续跑"], {
            "en": "Auto Resume", "ja": "自動再開", "zh-Hans": "自动续跑", "zh-Hant": "自動續跑"
        })
        text = json.dumps(merged, ensure_ascii=False).lower()
        for label in ("auto relay", "auto handoff", "switch account", "自动接力", "账号接力", "自動接力", "自動引き継ぎ"):
            self.assertNotIn(label, text)

    def test_cli_catalog_does_not_shadow_the_ui_catalog(self) -> None:
        """build_strings.py merges both catalogs; overlapping keys must not differ."""
        ui, cli, _ = load_catalogs()
        duplicated = sorted(set(ui) & set(cli))
        self.assertEqual(duplicated, [], f"cli.json must only contain CLI-specific keys: {duplicated}")

    def test_placeholders_match_across_languages(self) -> None:
        _, _, merged = load_catalogs()
        for key, entry in merged.items():
            named = sorted(_NAMED.findall(key))
            printf = sorted(_PRINTF.findall(key))
            for language in LANGUAGES:
                value = entry[language]
                self.assertEqual(sorted(_NAMED.findall(value)), named, f"named placeholder mismatch: {key!r} {language}")
                self.assertEqual(sorted(_PRINTF.findall(value)), printf, f"printf placeholder mismatch: {key!r} {language}")

    def test_no_simplified_chinese_in_english_or_japanese(self) -> None:
        _, _, merged = load_catalogs()
        simplified_only = set("个时发这为后关开说请读写设计账额进据线网选单启应处确认证验问题页码临备战优势态样际实现环观览视图标准语户权资载连检测统显录复杂简终缓储还转换迁删询筛择项类级别")
        native_names = set(i18n.LANGUAGE_NAMES.values())
        for key, entry in merged.items():
            if key in native_names:
                continue  # language pickers intentionally use native names
            self.assertNotRegex(entry["en"], r"[\u4e00-\u9fff]", f"Chinese leaked into English: {key!r}")
            self.assertFalse(
                [char for char in entry["ja"] if char in simplified_only],
                f"Simplified Chinese character in Japanese: {key!r} -> {entry['ja']}",
            )

    def test_all_code_keys_exist(self) -> None:
        import ast

        _, _, merged = load_catalogs()
        used = set()
        for name in ("cli.py", "usage.py", "portable_gui.py"):
            tree = ast.parse((ROOT / "codex_relay" / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                func = node.func
                attr = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                if attr not in ("t", "tf"):
                    continue
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    used.add(first.value)
        missing = sorted(key for key in used if key not in merged)
        self.assertEqual(missing, [], f"missing catalog keys: {missing}")


class LanguageResolutionTests(unittest.TestCase):
    def test_locale_normalization(self) -> None:
        cases = {
            "zh-Hans": "zh-Hans",
            "zh_CN": "zh-Hans",
            "zh-CN": "zh-Hans",
            "zh": "zh-Hans",
            "zh-Hant": "zh-Hant",
            "zh_TW": "zh-Hant",
            "zh-HK": "zh-Hant",
            "en-US": "en",
            "en_US.UTF-8": "en",
            "ja_JP": "ja",
            "ja_JP.UTF-8": "ja",
            "zh_CN.UTF-8": "zh-Hans",
            "zh_TW.UTF-8": "zh-Hant",
            "fr-FR": None,
        }
        for raw, expected in cases.items():
            self.assertEqual(normalize_language(raw), expected, raw)

    def test_cli_flag_beats_environment(self) -> None:
        with patch.dict(os.environ, {"CODEX_RELAY_LANG": "en", "LC_ALL": "ja_JP.UTF-8"}):
            self.assertEqual(resolve_language("ja"), "ja")
            self.assertEqual(resolve_language(None), "en")

    def test_compact_units_follow_language(self) -> None:
        self.assertEqual(format_number(1_234_567, compact=True, language="en"), "1.23M")
        self.assertEqual(format_number(1_234_567, compact=True, language="zh-Hans"), "123万")
        self.assertEqual(format_number(1_234_567, compact=True, language="zh-Hant"), "123萬")
        self.assertEqual(format_number(100_000_000, compact=True, language="ja"), "1億")

    def test_display_width_and_table_alignment(self) -> None:
        self.assertEqual(display_width("会话"), 4)
        self.assertEqual(display_width("Email"), 5)
        self.assertEqual(pad_display("会话", 6), "会话  ")
