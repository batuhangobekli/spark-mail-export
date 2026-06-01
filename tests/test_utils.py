"""Tests for utility functions."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spark_mail_export import format_size


def test_format_size_bytes():
    assert format_size(500) == "500.0 B"
    assert format_size(1023) == "1023.0 B"

def test_format_size_kb():
    assert format_size(1024) == "1.0 KB"
    assert format_size(1536) == "1.5 KB"

def test_format_size_mb():
    assert format_size(1048576) == "1.0 MB"
    assert format_size(2560000) == "2.4 MB"

def test_format_size_gb():
    assert format_size(1073741824) == "1.0 GB"

def test_format_size_tb():
    assert format_size(1099511627776) == "1.0 TB"
    assert format_size(2199023255552) == "2.0 TB"

def test_format_size_zero():
    assert format_size(0) == "0.0 B"

def test_format_size_negative():
    assert format_size(-1024) == "-1.0 KB"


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
