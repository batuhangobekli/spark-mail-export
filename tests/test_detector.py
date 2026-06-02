"""Tests for Spark app and data-source detection."""

import os
import plistlib
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from io import StringIO

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import spark_mail_export as sme


class MockSparkInstall:
    """Creates temporary Spark app bundles and database paths."""

    def __init__(self, classic=False, desktop=False):
        self.temp_dir = tempfile.mkdtemp()
        self.classic_path = os.path.join(self.temp_dir, "Spark.app")
        self.desktop_path = os.path.join(self.temp_dir, "Spark Desktop.app")
        self.classic_data_path = os.path.join(self.temp_dir, "shared")
        self.desktop_core_data_path = os.path.join(
            self.temp_dir,
            "DesktopContainer",
            "Data",
            "Library",
            "Application Support",
            "Spark Desktop",
            "core-data",
        )

        if classic:
            self._make_app(
                self.classic_path,
                "com.readdle.smartemail-Mac",
                "2.11.58",
            )
            self._make_classic_data()
        if desktop:
            self._make_app(
                self.desktop_path,
                "com.readdle.SparkDesktop.appstore",
                "3.29.3",
            )
            self._make_desktop_data()

    def cleanup(self):
        shutil.rmtree(self.temp_dir)

    def _make_app(self, path, bundle_id, version):
        contents = os.path.join(path, "Contents")
        os.makedirs(contents)
        with open(os.path.join(contents, "Info.plist"), "wb") as f:
            plistlib.dump(
                {
                    "CFBundleIdentifier": bundle_id,
                    "CFBundleShortVersionString": version,
                },
                f,
            )

    def _make_classic_data(self):
        db_dir = os.path.join(self.classic_data_path, "databases")
        os.makedirs(db_dir)
        open(os.path.join(db_dir, "messages.sqlite"), "w").close()
        open(os.path.join(db_dir, "cache.sqlite"), "w").close()
        os.makedirs(os.path.join(db_dir, "messagesData"))

    def _make_desktop_data(self):
        os.makedirs(self.desktop_core_data_path)
        open(os.path.join(self.desktop_core_data_path, "messages.sqlite"), "w").close()
        open(os.path.join(self.desktop_core_data_path, "cache.sqlite"), "w").close()


def with_mock_install(mock, func):
    original_system = sme.platform.system
    original_classic_data_paths = sme.SPARK_CLASSIC_DATA_PATHS
    original_desktop_core_data_paths = sme.SPARK_DESKTOP_CORE_DATA_PATHS
    original_classic_paths = sme.SPARK_CLASSIC_APP_PATHS
    original_desktop_paths = sme.SPARK_DESKTOP_APP_PATHS
    try:
        sme.platform.system = lambda: "Darwin"
        sme.SPARK_CLASSIC_DATA_PATHS = [mock.classic_data_path]
        sme.SPARK_DESKTOP_CORE_DATA_PATHS = [mock.desktop_core_data_path]
        sme.SPARK_CLASSIC_APP_PATHS = [mock.classic_path]
        sme.SPARK_DESKTOP_APP_PATHS = [mock.desktop_path]
        return func()
    finally:
        sme.platform.system = original_system
        sme.SPARK_CLASSIC_DATA_PATHS = original_classic_data_paths
        sme.SPARK_DESKTOP_CORE_DATA_PATHS = original_desktop_core_data_paths
        sme.SPARK_CLASSIC_APP_PATHS = original_classic_paths
        sme.SPARK_DESKTOP_APP_PATHS = original_desktop_paths


def test_detect_classic_only():
    mock = MockSparkInstall(classic=True)
    try:
        def run():
            detector = sme.SparkDetector()
            assert detector.detect("auto") is True
            assert detector.apps["classic"]["installed"] is True
            assert detector.apps["desktop"]["installed"] is False
            assert detector.selected_app["kind"] == "classic"
            assert detector.spark_version == "Spark Classic v2.11.58 (Legacy)"
            assert detector.data_sources["classic"]["label"] == "Spark Classic shared data"

        with_mock_install(mock, run)
    finally:
        mock.cleanup()


def test_detect_desktop_only():
    mock = MockSparkInstall(desktop=True)
    try:
        def run():
            detector = sme.SparkDetector()
            assert detector.detect("auto") is True
            assert detector.apps["classic"]["installed"] is False
            assert detector.apps["desktop"]["installed"] is True
            assert detector.selected_app["kind"] == "desktop"
            assert detector.spark_version == "Spark Desktop v3.29.3 (New)"
            assert detector.data_sources["desktop"]["label"] == "Spark Desktop core-data"

        with_mock_install(mock, run)
    finally:
        mock.cleanup()


def test_detect_both_apps_have_separate_data_sources():
    mock = MockSparkInstall(classic=True, desktop=True)
    try:
        def run():
            detector = sme.SparkDetector()
            assert detector.detect("auto") is True
            assert detector.apps["classic"]["installed"] is True
            assert detector.apps["desktop"]["installed"] is True
            assert detector.data_sources_are_same() is False
            assert detector.selected_app["kind"] == "classic"
            assert detector.messages_db.endswith("messages.sqlite")
            assert detector.cache_db.endswith("cache.sqlite")

            assert detector.select_app("desktop") is True
            assert detector.selected_app["kind"] == "desktop"
            assert detector.data_path == mock.desktop_core_data_path

        with_mock_install(mock, run)
    finally:
        mock.cleanup()


def test_explicit_desktop_missing_fails():
    mock = MockSparkInstall(classic=True)
    try:
        def run():
            detector = sme.SparkDetector()
            with redirect_stdout(StringIO()):
                assert detector.detect("desktop") is False

        with_mock_install(mock, run)
    finally:
        mock.cleanup()


def test_explicit_classic_missing_fails():
    mock = MockSparkInstall(desktop=True)
    try:
        def run():
            detector = sme.SparkDetector()
            with redirect_stdout(StringIO()):
                assert detector.detect("classic") is False

        with_mock_install(mock, run)
    finally:
        mock.cleanup()


def test_parser_accepts_app_choices():
    parser = sme.build_parser()
    assert parser.parse_args(["--app", "auto"]).app == "auto"
    assert parser.parse_args(["--app", "classic"]).app == "classic"
    assert parser.parse_args(["--app", "desktop"]).app == "desktop"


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
        except Exception as e:
            print(f"  ✗ {func.__name__} raised error: {e}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
