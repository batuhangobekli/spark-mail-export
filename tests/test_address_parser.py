"""Tests for email address parsing."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spark_mail_export import parse_spark_address, extract_email_from_address


# ---- parse_spark_address ----

def test_plain_text_address():
    result = parse_spark_address("John Doe <john@example.com>")
    assert result == "John Doe <john@example.com>"


def test_json_array_single():
    result = parse_spark_address('[{"name":"John Doe","email":"john@example.com"}]')
    assert "John Doe" in result
    assert "john@example.com" in result


def test_json_array_multiple():
    input_str = '[{"name":"Alice","email":"alice@ex.com"},{"name":"Bob","email":"bob@ex.com"}]'
    result = parse_spark_address(input_str)
    assert "Alice" in result
    assert "Bob" in result
    assert "alice@ex.com" in result
    assert "bob@ex.com" in result


def test_json_dict():
    result = parse_spark_address('{"name":"Jane","email":"jane@example.com"}')
    assert "Jane" in result
    assert "jane@example.com" in result


def test_email_only():
    result = parse_spark_address("user@example.com")
    assert result == "user@example.com"


def test_empty_string():
    assert parse_spark_address("") == ""
    assert parse_spark_address(None) == ""


def test_json_with_display_name_key():
    result = parse_spark_address('[{"displayName":"Test User","address":"test@ex.com"}]')
    assert "Test User" in result
    assert "test@ex.com" in result


def test_json_email_only_no_name():
    result = parse_spark_address('[{"email":"solo@example.com"}]')
    assert "solo@example.com" in result


def test_json_name_only_no_email():
    result = parse_spark_address('[{"name":"Just A Name"}]')
    assert "Just A Name" in result


def test_string_items_in_json_array():
    result = parse_spark_address('["user1@example.com", "user2@example.com"]')
    assert "user1@example.com" in result
    assert "user2@example.com" in result


def test_invalid_json_fallback():
    result = parse_spark_address("not json at all")
    assert result == "not json at all"


# ---- extract_email_from_address ----

def test_extract_from_angle_brackets():
    result = extract_email_from_address("John Doe <john@example.com>")
    assert result == "john@example.com"


def test_extract_plain_email():
    result = extract_email_from_address("user@example.com")
    assert result == "user@example.com"


def test_extract_from_json():
    result = extract_email_from_address('[{"name":"J","email":"j@ex.com"}]')
    assert result == "j@ex.com"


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
