"""Tests for filename sanitization."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spark_mail_export import sanitize_filename


def test_basic_subject():
    assert sanitize_filename("Hello World") == "Hello World"


def test_special_characters():
    result = sanitize_filename('Test: "Hello" <World> /path\\to|file')
    assert "<" not in result
    assert ">" not in result
    assert '"' not in result
    assert "/" not in result
    assert "\\" not in result
    assert "|" not in result
    assert ":" not in result


def test_empty_string():
    assert sanitize_filename("") == "no_subject"
    assert sanitize_filename(None) == "no_subject"


def test_only_special_chars():
    assert sanitize_filename("***???") == "no_subject"


def test_max_length():
    long_subject = "A" * 200
    result = sanitize_filename(long_subject)
    assert len(result) <= 60


def test_max_length_custom():
    long_subject = "A" * 200
    result = sanitize_filename(long_subject, max_len=30)
    assert len(result) <= 30


def test_dots_and_spaces_stripped():
    result = sanitize_filename("...hello...")
    assert not result.startswith(".")
    assert not result.endswith(".")


def test_consecutive_underscores_collapsed():
    result = sanitize_filename("Hello:::World")
    assert "___" not in result


def test_unicode_subject():
    result = sanitize_filename("Proje güncellemesi — Türkçe konu")
    assert len(result) > 0
    assert result == "Proje güncellemesi — Türkçe konu"


def test_emoji_subject():
    result = sanitize_filename("🎉 Great news! 🚀")
    assert len(result) > 0


def test_question_marks_removed():
    result = sanitize_filename("Re: Where is the file?")
    assert "?" not in result


if __name__ == "__main__":
    test_funcs = [v for k, v in globals().items() if k.startswith("test_")]
    passed = 0
    failed = 0
    for func in test_funcs:
        try:
            func()
            print(f"  ✓ {func.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  ✗ {func.__name__}: {e}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
