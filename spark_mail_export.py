#!/usr/bin/env python3
"""
spark-mac-mail-export — Export emails from Spark Mail's local cache on macOS.

Works with both Spark Classic (v2) and Spark Desktop (v3, +AI).
Reads your own email data from Spark's local SQLite databases.
Zero external dependencies — uses only Python standard library.

Usage:
    python3 spark_mail_export.py                      # Interactive mode
    python3 spark_mail_export.py --account EMAIL      # Export specific account
    python3 spark_mail_export.py --all                # Export all accounts

For more options:
    python3 spark_mail_export.py --help

License: MIT
Repository: https://github.com/batuhangobekli/spark-mac-mail-export
"""

__version__ = "0.0.2"

import argparse
import csv
import curses
import json
import mailbox
import os
import platform
import re
import shutil
import sqlite3
import sys
import textwrap
import time
from datetime import datetime, timezone
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate

# ============================================================
# Constants
# ============================================================

# Known Spark data locations on macOS
SPARK_CLASSIC_DATA_PATHS = [
    # Shared Group Container used by Spark Classic
    os.path.expanduser(
        "~/Library/Group Containers/3L68KQB4HG.group.com.readdle.smartemail"
    ),
]

SPARK_DESKTOP_CORE_DATA_PATHS = [
    # Spark Desktop (website download)
    os.path.expanduser("~/Library/Application Support/Spark Desktop/core-data"),
    # Spark Desktop (App Store)
    os.path.expanduser(
        "~/Library/Containers/com.readdle.SparkDesktop.appstore/Data/Library/Application Support/Spark Desktop/core-data"
    ),
    # Spark Desktop (direct download / alternative bundle id)
    os.path.expanduser(
        "~/Library/Containers/com.readdle.SparkDesktop/Data/Library/Application Support/Spark Desktop/core-data"
    ),
]

SPARK_CLASSIC_APP_PATHS = [
    "/Applications/Spark.app",
    os.path.expanduser("~/Applications/Spark.app"),
]

SPARK_DESKTOP_APP_PATHS = [
    "/Applications/Spark Desktop.app",
    os.path.expanduser("~/Applications/Spark Desktop.app"),
]

DEFAULT_OUTPUT_DIR = os.path.expanduser("~/Desktop/spark-export")

BANNER = r"""
╔══════════════════════════════════════════════════════════════╗
║              ✉  Spark Mac Mail Export v0.0.2                 ║
║     Export your emails from Spark's local cache on macOS     ║
╚══════════════════════════════════════════════════════════════╝
"""

ANSI_CYAN = "\033[96m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_RESET = "\033[0m"


def print_banner(animated=False):
    """Print the app banner with subtle terminal styling."""
    lines = BANNER.strip("\n").splitlines()
    use_style = sys.stdout.isatty()
    for line in lines:
        if use_style:
            print(f"{ANSI_BOLD}{ANSI_CYAN}{line}{ANSI_RESET}")
        else:
            print(line)
        if animated and use_style:
            time.sleep(0.035)
    print()


# ============================================================
# Interactive Terminal UI (curses-based)
# ============================================================


class InteractiveMenu:
    """
    Arrow-key navigable terminal menu using curses (Python stdlib).
    Supports single-select and multi-select (checkbox) modes.
    Falls back to plain text input if curses is unavailable.
    """

    @staticmethod
    def _can_use_curses():
        """Check if curses is available and terminal is interactive."""
        return sys.stdin.isatty() and sys.stdout.isatty()

    @staticmethod
    def select_one(title, options, default=0):
        """
        Single-select menu. Returns the index of the selected option.

        Args:
            title: Header text shown above the menu
            options: List of strings to display as options
            default: Default selected index
        """
        if not InteractiveMenu._can_use_curses():
            return InteractiveMenu._fallback_select_one(title, options, default)
        try:
            return curses.wrapper(InteractiveMenu._curses_select_one, title, options, default)
        except Exception:
            return InteractiveMenu._fallback_select_one(title, options, default)

    @staticmethod
    def select_many(title, options, min_select=1):
        """
        Multi-select menu with checkboxes. Returns list of selected indices.

        Args:
            title: Header text shown above the menu
            options: List of strings to display as options
            min_select: Minimum number of selections required
        """
        if not InteractiveMenu._can_use_curses():
            return InteractiveMenu._fallback_select_many(title, options)
        try:
            return curses.wrapper(InteractiveMenu._curses_select_many, title, options, min_select)
        except Exception:
            return InteractiveMenu._fallback_select_many(title, options)

    # ---- Curses implementations ----

    @staticmethod
    def _draw_banner(stdscr):
        """Draw the persistent app banner and return the next row."""
        banner_lines = BANNER.strip("\n").splitlines()
        for i, line in enumerate(banner_lines):
            attr = curses.A_BOLD
            try:
                attr |= curses.color_pair(3)
            except curses.error:
                pass
            stdscr.addstr(i, 0, line, attr)
        return len(banner_lines) + 1

    @staticmethod
    def _curses_select_one(stdscr, title, options, default):
        curses.curs_set(0)  # Hide cursor
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(3, curses.COLOR_CYAN, -1)

        current = default
        while True:
            stdscr.clear()
            start_y = InteractiveMenu._draw_banner(stdscr)
            stdscr.addstr(start_y, 0, title, curses.A_BOLD)
            stdscr.addstr(start_y + 1, 0, "Use ↑/↓ to navigate, Enter to select", curses.A_DIM)
            stdscr.addstr(start_y + 2, 0, "")

            for i, opt in enumerate(options):
                y = start_y + i + 3
                if i == current:
                    stdscr.attron(curses.color_pair(1))
                    stdscr.addstr(y, 0, f"  ▸ {opt}  ")
                    stdscr.attroff(curses.color_pair(1))
                else:
                    stdscr.addstr(y, 0, f"    {opt}")

            stdscr.refresh()
            key = stdscr.getch()

            if key == curses.KEY_UP and current > 0:
                current -= 1
            elif key == curses.KEY_DOWN and current < len(options) - 1:
                current += 1
            elif key in (curses.KEY_ENTER, 10, 13):
                return current
            elif key == ord('q'):
                return -1

    @staticmethod
    def _curses_select_many(stdscr, title, options, min_select):
        curses.curs_set(0)
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_CYAN, -1)

        current = 0
        selected = set()
        # Add "Select All" as a virtual option
        display_options = ["Select All"] + options

        while True:
            stdscr.clear()
            start_y = InteractiveMenu._draw_banner(stdscr)
            stdscr.addstr(start_y, 0, title, curses.A_BOLD)
            stdscr.addstr(start_y + 1, 0, "Use ↑/↓ to navigate, Space to toggle, Enter to confirm", curses.A_DIM)
            stdscr.addstr(start_y + 2, 0, "")

            for i, opt in enumerate(display_options):
                y = start_y + i + 3
                if i == 0:
                    # "Select All" option
                    all_selected = len(selected) == len(options)
                    checkbox = "✓" if all_selected else " "
                    label = f"  [{checkbox}] {opt}"
                else:
                    real_idx = i - 1
                    checkbox = "✓" if real_idx in selected else " "
                    label = f"  [{checkbox}] {opt}"

                if i == current:
                    stdscr.attron(curses.color_pair(1))
                    stdscr.addstr(y, 0, label + "  ")
                    stdscr.attroff(curses.color_pair(1))
                elif (i > 0 and (i - 1) in selected) or (i == 0 and len(selected) == len(options)):
                    stdscr.addstr(y, 0, label, curses.color_pair(2))
                else:
                    stdscr.addstr(y, 0, label)

            # Footer
            footer_y = start_y + len(display_options) + 4
            count = len(selected)
            stdscr.addstr(footer_y, 0, f"  {count} selected", curses.A_DIM)

            stdscr.refresh()
            key = stdscr.getch()

            if key == curses.KEY_UP and current > 0:
                current -= 1
            elif key == curses.KEY_DOWN and current < len(display_options) - 1:
                current += 1
            elif key == ord(' '):
                if current == 0:
                    # Toggle all
                    if len(selected) == len(options):
                        selected.clear()
                    else:
                        selected = set(range(len(options)))
                else:
                    real_idx = current - 1
                    if real_idx in selected:
                        selected.discard(real_idx)
                    else:
                        selected.add(real_idx)
            elif key in (curses.KEY_ENTER, 10, 13):
                if len(selected) >= min_select:
                    return sorted(selected)
            elif key == ord('q'):
                return []

    # ---- Fallback (plain text) implementations ----

    @staticmethod
    def _fallback_select_one(title, options, default):
        print(f"\n{title}")
        for i, opt in enumerate(options):
            marker = "→" if i == default else " "
            print(f"  {marker} [{i + 1}] {opt}")
        choice = input(f"\nSelect [1-{len(options)}] (Enter for {default + 1}): ").strip()
        if not choice:
            return default
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(options):
                return idx
        except ValueError:
            pass
        return default

    @staticmethod
    def _fallback_select_many(title, options):
        print(f"\n{title}")
        for i, opt in enumerate(options):
            print(f"  [{i + 1}] {opt}")
        choice = input("\nSelect (comma-separated, or 'all'): ").strip()
        if choice.lower() == "all":
            return list(range(len(options)))
        try:
            return [int(x.strip()) - 1 for x in choice.split(",") if 1 <= int(x.strip()) <= len(options)]
        except ValueError:
            return []


# ============================================================
# Utilities
# ============================================================


def sanitize_filename(name, max_len=60):
    """Create a safe filename from a string."""
    if not name:
        return "no_subject"
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.strip(". ")
    name = re.sub(r"_+", "_", name)
    name = name.strip("_ ")
    if not name:
        return "no_subject"
    return name[:max_len].rstrip("_. ")


def parse_spark_address(addr_str):
    """
    Parse Spark's address format.

    Spark stores email addresses in multiple formats:
    - Plain text: "John Doe <john@example.com>"
    - JSON array: [{"name":"John","email":"john@example.com"}]
    - Just email: "john@example.com"
    """
    if not addr_str:
        return ""
    try:
        data = json.loads(addr_str)
        if isinstance(data, list):
            parts = []
            for item in data:
                if isinstance(item, dict):
                    name = item.get("name", item.get("displayName", ""))
                    email_addr = item.get("email", item.get("address", ""))
                    if name and email_addr:
                        parts.append(f"{name} <{email_addr}>")
                    elif email_addr:
                        parts.append(email_addr)
                    elif name:
                        parts.append(name)
                elif isinstance(item, str):
                    parts.append(item)
            return ", ".join(parts)
        elif isinstance(data, dict):
            name = data.get("name", data.get("displayName", ""))
            email_addr = data.get("email", data.get("address", ""))
            if name and email_addr:
                return f"{name} <{email_addr}>"
            return email_addr or name or addr_str
    except (json.JSONDecodeError, TypeError):
        pass
    return addr_str


def extract_email_from_address(addr_str):
    """Extract just the email address from a parsed address string."""
    parsed = parse_spark_address(addr_str)
    match = re.search(r"<([^>]+)>", parsed)
    if match:
        return match.group(1)
    if "@" in parsed:
        return parsed.strip()
    return parsed


def format_size(size_bytes):
    """Format bytes into human-readable size."""
    for unit in ["B", "KB", "MB", "GB"]:
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} TB"


def progress_bar(current, total, prefix="", width=40):
    """Print a progress bar to stdout."""
    if total == 0:
        return
    pct = current / total
    filled = int(width * pct)
    bar = "█" * filled + "░" * (width - filled)
    sys.stdout.write(f"\r  {prefix}{bar} {pct:.0%}  ({current:,}/{total:,})")
    if current >= total:
        sys.stdout.write("\n")
    sys.stdout.flush()


# ============================================================
# Spark Detection
# ============================================================


class SparkDetector:
    """Detect Spark installation and locate databases."""

    def __init__(self):
        self.spark_version = None
        self.data_path = None
        self.messages_db = None
        self.cache_db = None
        self.messages_data_dir = None
        self.app_path = None
        self.data_sources = {
            "classic": None,
            "desktop": None,
        }
        self.apps = {
            "classic": self._empty_app("classic", "Spark Classic"),
            "desktop": self._empty_app("desktop", "Spark Desktop"),
        }
        self.selected_app = None

    @staticmethod
    def _empty_app(kind, name):
        return {
            "kind": kind,
            "name": name,
            "path": None,
            "bundle_id": "",
            "version": "",
            "installed": False,
        }

    def app_display_name(self, app):
        """Return the user-facing app name."""
        if app["kind"] == "classic":
            return "Spark Classic"
        if app["kind"] == "desktop":
            return "Spark Desktop"
        return app["name"]

    def app_generation_label(self, app):
        """Return the app generation label."""
        if app["kind"] == "classic":
            return "Legacy"
        if app["kind"] == "desktop":
            return "New"
        return ""

    def app_selection_label(self, app):
        """Return the app label shown in interactive selectors."""
        version = f" v{app['version']}" if app["version"] else ""
        generation = self.app_generation_label(app)
        suffix = f" ({generation})" if generation else ""
        return f"{self.app_display_name(app)}{version}{suffix}"

    def detect(self, app_choice="auto"):
        """Find Spark installation and data. Returns True if found."""
        if platform.system() != "Darwin":
            print("✗ Error: This tool only works on macOS.")
            print("  Spark Mail stores its local data in macOS-specific locations.")
            return False

        self._detect_apps()
        self._detect_data_sources()

        if not any(self.data_sources.values()):
            print("✗ Error: Could not find Spark Mail data on this Mac.")
            print()
            print("  Checked the following locations:")
            for p in self._checked_data_locations():
                print(f"    • {p}")
            print()
            print("  Possible reasons:")
            print("    1. Spark Mail is not installed")
            print("    2. Spark Mail has never been opened")
            print("    3. The data is in a non-standard location")
            print()
            if not self.installed_apps():
                print("  Spark Mail app was also not found in /Applications.")
                print("  Install Spark from: https://sparkmailapp.com")
            return False

        if app_choice is not None and not self.select_app(app_choice):
            return False

        self._sync_legacy_app_fields()
        return True

    def _detect_apps(self):
        """Detect installed Spark apps independently."""
        self.apps["classic"] = self._detect_app(
            "classic", "Spark Classic", SPARK_CLASSIC_APP_PATHS
        )
        self.apps["desktop"] = self._detect_app(
            "desktop", "Spark Desktop", SPARK_DESKTOP_APP_PATHS
        )

    def _detect_data_sources(self):
        """Detect Classic and Desktop database sources independently."""
        self.data_sources["classic"] = self._detect_classic_data_source()
        self.data_sources["desktop"] = self._detect_desktop_data_source()

    def _detect_classic_data_source(self):
        """Find Spark Classic's shared-container database source."""
        for base_path in SPARK_CLASSIC_DATA_PATHS:
            db_dir = os.path.join(base_path, "databases")
            source = self._build_data_source(
                "classic",
                "Spark Classic shared data",
                base_path,
                db_dir,
                os.path.join(db_dir, "messagesData"),
            )
            if source:
                return source
        return None

    def _detect_desktop_data_source(self):
        """Find Spark Desktop's core-data database source."""
        for db_dir in SPARK_DESKTOP_CORE_DATA_PATHS:
            source = self._build_data_source(
                "desktop",
                "Spark Desktop core-data",
                db_dir,
                db_dir,
                self._desktop_messages_data_dir(db_dir),
            )
            if source:
                return source
        return None

    def _build_data_source(self, kind, label, data_path, db_dir, messages_data_dir):
        """Build a data-source record if the expected DB files exist."""
        messages_db = os.path.join(db_dir, "messages.sqlite")
        cache_db = os.path.join(db_dir, "cache.sqlite")
        if not (os.path.isfile(messages_db) and os.path.isfile(cache_db)):
            return None
        return {
            "kind": kind,
            "label": label,
            "data_path": data_path,
            "db_dir": db_dir,
            "messages_db": messages_db,
            "cache_db": cache_db,
            "messages_data_dir": messages_data_dir,
        }

    def _desktop_messages_data_dir(self, db_dir):
        """Return Spark Desktop's cached attachment directory."""
        app_support_suffix = os.path.join(
            "Library", "Application Support", "Spark Desktop", "core-data"
        )
        caches_suffix = os.path.join("Library", "Caches", "Spark Desktop", "messagesData")
        if db_dir.endswith(app_support_suffix):
            base = db_dir[: -len(app_support_suffix)].rstrip(os.sep)
            return os.path.join(base, caches_suffix)

        user_caches = os.path.expanduser("~/Library/Caches/Spark Desktop/messagesData")
        return user_caches

    def _checked_data_locations(self):
        """Return data locations checked during detection."""
        locations = [os.path.join(p, "databases") for p in SPARK_CLASSIC_DATA_PATHS]
        locations.extend(SPARK_DESKTOP_CORE_DATA_PATHS)
        return locations

    def _detect_app(self, kind, name, paths):
        """Return metadata for the first installed app in paths."""
        app = self._empty_app(kind, name)
        for path in paths:
            if not os.path.exists(path):
                continue

            app.update({"path": path, "installed": True})
            info_plist = os.path.join(path, "Contents", "Info.plist")
            if os.path.exists(info_plist):
                try:
                    import plistlib

                    with open(info_plist, "rb") as f:
                        plist = plistlib.load(f)
                    app["bundle_id"] = plist.get("CFBundleIdentifier", "")
                    app["version"] = plist.get("CFBundleShortVersionString", "")
                except Exception:
                    pass
            return app
        return app

    def installed_apps(self):
        """Return installed Spark app metadata."""
        return [app for app in self.apps.values() if app["installed"]]

    def select_app(self, app_choice="auto"):
        """Select the Spark app and matching data source."""
        if app_choice not in ("auto", "classic", "desktop"):
            print(f"✗ Error: Unknown Spark app choice '{app_choice}'.")
            return False

        installed = self.installed_apps()
        if app_choice == "auto":
            if len(installed) == 1:
                return self.select_app(installed[0]["kind"])
            if self.data_sources["classic"]:
                return self.select_app("classic")
            if self.data_sources["desktop"]:
                return self.select_app("desktop")
            self.selected_app = installed[0] if installed else None
            self._clear_data_source()
            self._sync_legacy_app_fields()
            return bool(self.selected_app)

        app = self.apps[app_choice]
        if not app["installed"]:
            label = app["name"]
            print(f"✗ Error: {label} is not installed on this Mac.")
            print(f"  Use --app auto, or install {label} and try again.")
            return False

        source = self.data_sources[app_choice]
        if not source:
            print(f"✗ Error: Could not find local data for {app['name']}.")
            print("  Open Spark, let it sync, then try again.")
            return False

        self.selected_app = app
        self._apply_data_source(source)
        self._sync_legacy_app_fields()
        return True

    def _apply_data_source(self, source):
        """Apply a detected data source to legacy detector fields."""
        self.data_path = source["data_path"]
        self.messages_db = source["messages_db"]
        self.cache_db = source["cache_db"]
        self.messages_data_dir = source["messages_data_dir"]

    def _clear_data_source(self):
        self.data_path = None
        self.messages_db = None
        self.cache_db = None
        self.messages_data_dir = None

    def _sync_legacy_app_fields(self):
        """Keep existing public fields aligned with the selected app."""
        if self.selected_app:
            self.app_path = self.selected_app["path"]
            version = self.selected_app["version"] or "unknown"
            generation = self.app_generation_label(self.selected_app)
            suffix = f" ({generation})" if generation else ""
            self.spark_version = f"{self.app_display_name(self.selected_app)} v{version}{suffix}"
        else:
            self.app_path = None
            self.spark_version = "Spark (version unknown)"

    def data_sources_are_same(self):
        """Return True when Classic and Desktop resolve to the same DB files."""
        classic = self.data_sources.get("classic")
        desktop = self.data_sources.get("desktop")
        if not (classic and desktop):
            return False
        return (
            os.path.abspath(classic["messages_db"]) == os.path.abspath(desktop["messages_db"])
            and os.path.abspath(classic["cache_db"]) == os.path.abspath(desktop["cache_db"])
        )

    def app_status_lines(self):
        """Return human-readable install status lines."""
        lines = []
        for kind in ("classic", "desktop"):
            app = self.apps[kind]
            if app["installed"]:
                lines.append(f"✓ {self.app_selection_label(app)}")
            else:
                text = f"• {app['name']}: not installed"
                if sys.stdout.isatty():
                    text = f"\033[2m{text}\033[0m"
                lines.append(text)
        return lines

    def print_status(self):
        """Print detection results."""
        self.print_app_status()
        self.print_selected_source_status()

    def print_app_status(self):
        """Print installed Spark app availability."""
        print("Detected Spark installations:")
        for line in self.app_status_lines():
            print(f"  {line}")

    def print_selected_source_status(self):
        """Print the selected Spark source and database paths."""
        if self.selected_app:
            print(f"✓ Selected {self.spark_version}")


# ============================================================
# Database Reader (Read-Only)
# ============================================================


class SparkDatabaseReader:
    """Read-only access to Spark's SQLite databases."""

    def __init__(self, messages_db, cache_db, messages_data_dir):
        self._messages_db_path = messages_db
        self._cache_db_path = cache_db
        self._messages_data_dir = messages_data_dir
        self._msg_conn = None
        self._cache_conn = None

    def connect(self):
        """Open read-only connections to databases."""
        try:
            # Open in read-only mode to ensure we never modify Spark's data
            self._msg_conn = sqlite3.connect(
                f"file:{self._messages_db_path}?mode=ro", uri=True
            )
            self._msg_conn.row_factory = sqlite3.Row
            self._cache_conn = sqlite3.connect(
                f"file:{self._cache_db_path}?mode=ro", uri=True
            )
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e).lower():
                print()
                print("✗ Error: Spark's database is locked.")
                print("  Please quit Spark Mail and try again.")
                print("  (Spark keeps the database locked while running)")
                return False
            elif "unable to open" in str(e).lower():
                print()
                print("✗ Error: Cannot open Spark's database.")
                print("  You may need to grant this terminal Full Disk Access.")
                print("  System Preferences → Privacy & Security → Full Disk Access")
                return False
            raise
        return True

    def close(self):
        """Close database connections."""
        if self._msg_conn:
            self._msg_conn.close()
        if self._cache_conn:
            self._cache_conn.close()

    def get_accounts(self):
        """Get all email accounts with message counts."""
        accounts = []
        try:
            cursor = self._msg_conn.execute(
                "SELECT pk, accountType, accountTitle, ownerFullName, additionalInfo FROM accounts"
            )
            for row in cursor:
                pk = row["pk"]
                count = self._msg_conn.execute(
                    "SELECT COUNT(*) FROM messages WHERE accountPk = ?", (pk,)
                ).fetchone()[0]

                title = row["accountTitle"] or ""
                owner = row["ownerFullName"] or ""
                additional = row["additionalInfo"] or ""

                # Try to get the email from additionalInfo JSON first
                email_addr = ""
                try:
                    info = json.loads(additional)
                    email_addr = info.get("accountAddress", "")
                except (json.JSONDecodeError, TypeError):
                    pass

                # Fallback: check title and owner fields for @ sign
                if not email_addr:
                    if "@" in title:
                        email_addr = title
                    elif "@" in owner:
                        email_addr = owner

                display_name = owner if owner and "@" not in owner else title

                accounts.append(
                    {
                        "pk": pk,
                        "email": email_addr,
                        "display_name": display_name,
                        "account_type": row["accountType"],
                        "message_count": count,
                    }
                )
        except sqlite3.OperationalError as e:
            print(f"✗ Error reading accounts: {e}")
        accounts.sort(key=lambda a: a["message_count"], reverse=True)
        return accounts

    def get_folders(self, account_pk):
        """Get folders for an account."""
        try:
            cursor = self._msg_conn.execute(
                "SELECT pk, folderName, folderPath FROM folders WHERE accountPk = ?",
                (account_pk,),
            )
            return [dict(row) for row in cursor]
        except sqlite3.OperationalError:
            return []

    def get_messages(self, account_pk, folder_name=None, date_from=None, date_to=None):
        """Get messages for an account with optional filters."""
        columns = self._table_columns("messages")

        def col(name, default="NULL"):
            if name in columns:
                return name
            return f"{default} AS {name}"

        query = f"""
            SELECT {col("pk")}, {col("accountPk")}, {col("messageType")},
                   {col("creationDate")}, {col("receivedDate")},
                   {col("messageId")}, {col("messageFrom")}, {col("messageSender")},
                   {col("messageReplayTo")}, {col("messageTo")}, {col("messageCc")}, {col("messageBcc")},
                   {col("subject")}, {col("shortBody")},
                   {col("inInbox", "0")}, {col("inSent", "0")}, {col("inDrafts", "0")}, {col("inTrash", "0")},
                   {col("starred", "0")}, {col("unseen", "0")}, {col("snoozed", "0")},
                   {col("numberOfFileAttachments", "0")},
                   {col("conversationPk")}
            FROM messages
            WHERE accountPk = ?
        """
        params = [account_pk]

        if date_from:
            ts = int(
                datetime.strptime(date_from, "%Y-%m-%d")
                .replace(tzinfo=timezone.utc)
                .timestamp()
            )
            query += " AND receivedDate >= ?"
            params.append(ts)

        if date_to:
            ts = int(
                datetime.strptime(date_to, "%Y-%m-%d")
                .replace(tzinfo=timezone.utc)
                .timestamp()
            )
            query += " AND receivedDate < ?"
            params.append(ts + 86400)  # Exclusive start of the next UTC day

        query += " ORDER BY receivedDate ASC"

        try:
            cursor = self._msg_conn.execute(query, params)
            messages = [dict(row) for row in cursor]

            # Filter by folder if requested
            if folder_name:
                filtered = []
                for msg in messages:
                    msg_folder = self._get_folder_name(msg["pk"])
                    if msg_folder and msg_folder.lower() == folder_name.lower():
                        filtered.append(msg)
                return filtered

            return messages
        except sqlite3.OperationalError as e:
            print(f"✗ Error reading messages: {e}")
            return []

    def _table_columns(self, table_name):
        """Return a set of column names for a table."""
        try:
            cursor = self._msg_conn.execute(f"PRAGMA table_info({table_name})")
            return {row["name"] for row in cursor}
        except sqlite3.OperationalError:
            return set()

    def _get_folder_name(self, message_pk):
        """Get the folder name for a message."""
        try:
            cursor = self._msg_conn.execute(
                """
                SELECT f.folderName
                FROM messageFoldersInfo mfi
                JOIN folders f ON f.pk = mfi.folderPk
                WHERE mfi.messagePk = ?
                LIMIT 1
            """,
                (message_pk,),
            )
            row = cursor.fetchone()
            if row:
                return row[0]
        except sqlite3.OperationalError:
            pass
        return "Unknown"

    def get_folder_for_message(self, message_pk):
        """Get the full folder path for organizing output."""
        try:
            cursor = self._msg_conn.execute(
                """
                SELECT f.folderName, f.folderPath
                FROM messageFoldersInfo mfi
                JOIN folders f ON f.pk = mfi.folderPk
                WHERE mfi.messagePk = ?
                LIMIT 1
            """,
                (message_pk,),
            )
            row = cursor.fetchone()
            if row:
                folder_path = row["folderPath"] or row["folderName"]
                return sanitize_filename(folder_path.replace("/", os.sep), max_len=120)
        except sqlite3.OperationalError:
            pass
        return "Unknown"

    def get_html_body(self, message_pk):
        """Get the HTML body from the cache database."""
        try:
            cursor = self._cache_conn.execute(
                "SELECT data FROM messageBodyHtml WHERE messagePk = ?", (message_pk,)
            )
            row = cursor.fetchone()
            if row and row[0]:
                data = row[0]
                if isinstance(data, bytes):
                    try:
                        return data.decode("utf-8")
                    except UnicodeDecodeError:
                        return data.decode("latin-1", errors="replace")
                return str(data)
        except sqlite3.OperationalError:
            pass
        return None

    def get_attachments(self, message_pk):
        """Get attachment metadata for a message."""
        try:
            cursor = self._msg_conn.execute(
                """
                SELECT pk, attachmentName, attachmentMIMEType, attachmentSize,
                       attachmentId, attachmentContentId
                FROM messageAttachment
                WHERE messagePk = ?
            """,
                (message_pk,),
            )
            return [dict(row) for row in cursor]
        except sqlite3.OperationalError:
            return []

    def find_local_attachment(self, account_pk, message_pk, attachment_name):
        """Find a locally cached attachment file."""
        if not self._messages_data_dir:
            return None
        msg_data_dir = os.path.join(
            self._messages_data_dir, str(account_pk), str(message_pk)
        )
        if not os.path.isdir(msg_data_dir):
            return None

        # Try exact name match first
        if attachment_name:
            exact_path = self._safe_child_path(msg_data_dir, attachment_name)
            if os.path.isfile(exact_path):
                return exact_path

        # Fallback: return first file found
        try:
            files = [
                f
                for f in os.listdir(msg_data_dir)
                if os.path.isfile(os.path.join(msg_data_dir, f))
                and f != "picture"
                and not f.startswith(".")
            ]
            if files:
                return os.path.join(msg_data_dir, files[0])
        except OSError:
            pass
        return None

    @staticmethod
    def _safe_child_path(base_dir, child_name):
        """Return child path only if it stays inside base_dir."""
        base_abs = os.path.abspath(base_dir)
        child_abs = os.path.abspath(os.path.join(base_abs, child_name))
        try:
            if os.path.commonpath([base_abs, child_abs]) != base_abs:
                return ""
        except ValueError:
            return ""
        return child_abs


# ============================================================
# Email Exporter
# ============================================================


class EmailExporter:
    """Export emails to .eml files and/or .mbox archives."""

    def __init__(self, db_reader, output_dir, export_format="eml"):
        self.db = db_reader
        self.output_dir = output_dir
        self.export_format = export_format  # 'eml', 'mbox', or 'both'

        # Stats
        self.total = 0
        self.exported = 0
        self.with_body = 0
        self.with_attachments = 0
        self.errors = 0
        self.error_messages = []

    def export_account(self, account, folder_filter=None, date_from=None, date_to=None):
        """Export all emails for an account."""
        account_pk = account["pk"]
        account_email = account["email"] or f"account_{account_pk}"
        account_dir = os.path.join(self.output_dir, sanitize_filename(account_email, max_len=100))

        # Get messages
        messages = self.db.get_messages(account_pk, folder_filter, date_from, date_to)
        self.total = len(messages)

        if self.total == 0:
            print(f"  No emails found for {account_email}")
            if folder_filter:
                print(f"  (filter: folder={folder_filter})")
            return

        print(f"\n  Exporting {self.total:,} emails for {account_email}...")

        # Create output directory
        os.makedirs(account_dir, exist_ok=True)

        # Open CSV index
        csv_path = os.path.join(account_dir, "email_index.csv")
        csv_file = open(csv_path, "w", newline="", encoding="utf-8")
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(
            [
                "date",
                "from",
                "to",
                "cc",
                "subject",
                "folder",
                "starred",
                "unread",
                "has_attachments",
                "num_attachments",
                "has_full_body",
                "eml_filename",
                "body_preview",
            ]
        )

        # MBOX archive (if requested)
        mbox_archives = {}

        # Filename dedup tracker
        used_filenames = set()

        for i, msg in enumerate(messages):
            try:
                self._export_message(
                    msg, account_pk, account_email, account_dir,
                    csv_writer, mbox_archives, used_filenames
                )
                self.exported += 1
            except Exception as e:
                self.errors += 1
                if len(self.error_messages) < 10:
                    self.error_messages.append(
                        f"Message pk={msg['pk']}: {e}"
                    )

            progress_bar(i + 1, self.total)

        csv_file.close()

        # Close MBOX archives
        for mbox_obj in mbox_archives.values():
            mbox_obj.close()

        # Write summary
        self._write_summary(account_dir, account_email)

    def _export_message(self, msg, account_pk, account_email, account_dir,
                        csv_writer, mbox_archives, used_filenames):
        """Export a single message."""
        pk = msg["pk"]

        # Get folder
        folder = self.db.get_folder_for_message(pk)

        # Get HTML body
        html_body = self.db.get_html_body(pk)
        if html_body:
            self.with_body += 1

        # Get attachments
        attachments = self.db.get_attachments(pk)
        if attachments:
            self.with_attachments += 1

        # Build the MIME message
        eml_msg = self._create_mime_message(
            msg, html_body, folder, attachments, account_pk, account_email
        )

        # Date string for filename
        try:
            dt = datetime.fromtimestamp(msg["receivedDate"], tz=timezone.utc)
            date_str = dt.strftime("%Y-%m-%d_%H%M%S")
            date_display = dt.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OSError, OverflowError):
            date_str = "unknown_date"
            date_display = "unknown"

        # Sender for filename
        from_str = parse_spark_address(msg["messageFrom"])
        sender_name = from_str.split("<")[0].strip().split("@")[0] if from_str else "unknown"
        sender_name = sanitize_filename(sender_name, max_len=20)

        # Subject for filename
        subject_safe = sanitize_filename(msg["subject"])

        # EML output
        if self.export_format in ("eml", "both"):
            # Create per-folder directory
            folder_dir = os.path.join(account_dir, "eml", folder)
            os.makedirs(folder_dir, exist_ok=True)

            # Build unique filename
            base_name = f"{date_str}_{sender_name}_{subject_safe}"
            eml_filename = f"{base_name}.eml"

            # Dedup
            if eml_filename in used_filenames:
                counter = 2
                while f"{base_name}_{counter}.eml" in used_filenames:
                    counter += 1
                eml_filename = f"{base_name}_{counter}.eml"
            used_filenames.add(eml_filename)

            eml_path = os.path.join(folder_dir, eml_filename)
            with open(eml_path, "w", encoding="utf-8") as f:
                f.write(eml_msg.as_string())

        # MBOX output
        if self.export_format in ("mbox", "both"):
            mbox_dir = os.path.join(account_dir, "mbox")
            os.makedirs(mbox_dir, exist_ok=True)
            mbox_name = sanitize_filename(folder, max_len=60) + ".mbox"
            mbox_path = os.path.join(mbox_dir, mbox_name)

            if mbox_path not in mbox_archives:
                mbox_archives[mbox_path] = mailbox.mbox(mbox_path)
            mbox_archives[mbox_path].add(eml_msg)

        # CSV row
        to_str = parse_spark_address(msg["messageTo"])
        cc_str = parse_spark_address(msg["messageCc"])
        preview = (msg["shortBody"] or "")[:200].replace("\n", " ")

        csv_writer.writerow(
            [
                date_display,
                from_str,
                to_str,
                cc_str,
                msg["subject"] or "(No Subject)",
                folder,
                bool(msg["starred"]),
                bool(msg["unseen"]),
                bool(attachments),
                len(attachments),
                bool(html_body),
                eml_filename if self.export_format in ("eml", "both") else "",
                preview,
            ]
        )

    def _create_mime_message(self, msg, html_body, folder, attachments,
                             account_pk, account_email):
        """Create a MIME message from Spark data."""
        mime_msg = MIMEMultipart("mixed")

        # Headers
        from_addr = parse_spark_address(msg["messageFrom"])
        to_addr = parse_spark_address(msg["messageTo"])
        cc_addr = parse_spark_address(msg["messageCc"])
        bcc_addr = parse_spark_address(msg["messageBcc"])
        subject = msg["subject"] or "(No Subject)"

        mime_msg["Subject"] = subject
        mime_msg["From"] = from_addr
        if to_addr:
            mime_msg["To"] = to_addr
        if cc_addr:
            mime_msg["Cc"] = cc_addr
        if bcc_addr:
            mime_msg["Bcc"] = bcc_addr

        # Date
        try:
            mime_msg["Date"] = formatdate(
                timeval=msg["receivedDate"], localtime=False, usegmt=True
            )
        except (ValueError, OSError, OverflowError):
            mime_msg["Date"] = formatdate(localtime=False, usegmt=True)

        if msg["messageId"]:
            mime_msg["Message-ID"] = msg["messageId"]

        if msg.get("messageReplayTo"):
            mime_msg["Reply-To"] = parse_spark_address(msg["messageReplayTo"])

        # Custom headers for metadata preservation
        mime_msg["X-Export-Tool"] = f"spark-mac-mail-export v{__version__}"
        mime_msg["X-Export-Folder"] = folder
        mime_msg["X-Export-Account"] = account_email

        # Body
        if html_body:
            html_part = MIMEText(html_body, "html", "utf-8")
            mime_msg.attach(html_part)
        elif msg["shortBody"]:
            text_part = MIMEText(msg["shortBody"], "plain", "utf-8")
            mime_msg.attach(text_part)
        else:
            text_part = MIMEText(
                "(No body content cached locally)", "plain", "utf-8"
            )
            mime_msg.attach(text_part)

        # Attachments
        if attachments:
            for att in attachments:
                local_path = self.db.find_local_attachment(
                    account_pk, msg["pk"], att["attachmentName"]
                )
                if local_path and os.path.isfile(local_path):
                    try:
                        with open(local_path, "rb") as f:
                            att_data = f.read()

                        mime_type = att["attachmentMIMEType"] or "application/octet-stream"
                        if "/" in mime_type:
                            maintype, subtype = mime_type.split("/", 1)
                        else:
                            maintype, subtype = "application", "octet-stream"

                        attachment = MIMEBase(maintype, subtype)
                        attachment.set_payload(att_data)
                        encoders.encode_base64(attachment)
                        attachment.add_header(
                            "Content-Disposition",
                            "attachment",
                            filename=att["attachmentName"] or f"attachment_{att['pk']}",
                        )
                        mime_msg.attach(attachment)
                    except (OSError, ValueError):
                        pass  # Skip unreadable attachments

        return mime_msg

    def _write_summary(self, account_dir, account_email):
        """Write a human-readable export summary."""
        summary_path = os.path.join(account_dir, "export_summary.txt")
        lines = [
            f"Email Export Summary",
            f"========================",
            f"",
            f"Account:           {account_email}",
            f"Export Date:        {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Tool Version:      spark-mac-mail-export v{__version__}",
            f"",
            f"Results:",
            f"  Total emails:        {self.total:,}",
            f"  Exported:            {self.exported:,}",
            f"  With full HTML body: {self.with_body:,}",
            f"  With attachments:    {self.with_attachments:,}",
            f"  Errors:              {self.errors:,}",
            f"",
            f"Output:",
            f"  Directory:   {account_dir}",
        ]

        if self.export_format in ("eml", "both"):
            lines.append(f"  EML files:   {account_dir}/eml/<folder>/")
        if self.export_format in ("mbox", "both"):
            lines.append(f"  MBOX files:  {account_dir}/mbox/")
        lines.append(f"  CSV index:   {account_dir}/email_index.csv")

        lines += [
            f"",
            f"Note: {self.with_body:,} of {self.total:,} emails have full HTML bodies.",
            f"Remaining emails include metadata and a short body preview.",
            f"",
            f"To view .eml files:",
            f"  • macOS Quick Look: Select file → press Space",
            f"  • Apple Mail: Drag files into a mailbox",
            f"  • Thunderbird: File → Open → Open Saved Message",
            f"  • Outlook: Double-click any .eml file",
        ]

        if self.errors > 0:
            lines += [f"", f"Errors ({self.errors}):"]
            for err in self.error_messages:
                lines.append(f"  • {err}")
            if self.errors > 10:
                lines.append(f"  ... and {self.errors - 10} more")

        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


# ============================================================
# CLI Interface
# ============================================================


def interactive_select_app(detector):
    """Select which installed Spark app/source to use for the export."""
    installed = detector.installed_apps()
    if not installed:
        return detector.select_app("auto")

    if detector.data_sources_are_same():
        detector.selected_app = None
        detector._sync_legacy_app_fields()
        print()
        print("✓ Classic and Desktop use the same shared Spark data cache.")
        print("  No Spark app selection is needed for this export.")
        return detector.select_app("auto")

    if len(installed) == 1:
        if not detector.select_app(installed[0]["kind"]):
            return False
        return True

    options = []
    for app in installed:
        display_name = detector.app_selection_label(app)
        source = detector.data_sources.get(app["kind"])
        if source:
            options.append(display_name)
        else:
            options.append(f"{display_name} (no local data found)")

    idx = InteractiveMenu.select_one("Select Spark app to export from:", options, default=0)
    if idx < 0:
        return False

    if not detector.select_app(installed[idx]["kind"]):
        return False
    return True


def interactive_select_accounts(accounts):
    """Let user select accounts using arrow-key navigation."""
    options = []
    for acc in accounts:
        email = acc["email"] or acc["display_name"] or f"Account {acc['pk']}"
        count = acc["message_count"]
        options.append(f"{email:<40} ({count:,} emails)")

    indices = InteractiveMenu.select_many(
        f"Found {len(accounts)} email account(s) — select to export:",
        options,
        min_select=1,
    )

    if not indices:
        return []
    return [accounts[i] for i in indices]


def format_selected_accounts(accounts):
    """Return display labels for selected accounts."""
    labels = []
    for acc in accounts:
        email = acc["email"] or acc["display_name"] or f"Account {acc['pk']}"
        labels.append(f"{email} ({acc['message_count']:,} emails)")
    return labels


def print_selected_accounts_context(accounts):
    """Print currently selected accounts for plain input prompts."""
    print()
    print("  Selected account(s):")
    for label in format_selected_accounts(accounts):
        print(f"    • {label}")


def interactive_export_options(selected_accounts):
    """Let user choose export options using arrow-key navigation."""
    options = [
        "Export all emails",
        "Filter by folder",
        "Filter by date range",
    ]
    idx = InteractiveMenu.select_one("Export options:", options, default=0)

    folder_filter = None
    date_from = None
    date_to = None

    if idx == 1:
        print_selected_accounts_context(selected_accounts)
        folder_filter = input("\n  Folder name (e.g., INBOX, Sent Mail): ").strip()
    elif idx == 2:
        print_selected_accounts_context(selected_accounts)
        date_from = input("\n  Start date (YYYY-MM-DD): ").strip() or None
        date_to = input("  End date (YYYY-MM-DD): ").strip() or None

    return folder_filter, date_from, date_to


def interactive_format():
    """Let user choose export format using arrow-key navigation."""
    options = [
        "EML files + CSV index (most compatible)",
        "MBOX archives + CSV index (single file per folder)",
        "Both EML and MBOX",
    ]
    idx = InteractiveMenu.select_one("Export format:", options, default=0)

    if idx == 1:
        return "mbox"
    elif idx == 2:
        return "both"
    return "eml"


def interactive_output_dir(selected_accounts=None):
    """Let user choose output directory."""
    default = DEFAULT_OUTPUT_DIR
    if selected_accounts:
        print_selected_accounts_context(selected_accounts)
    print()
    path = input(f"  Output directory [{default}]: ").strip()
    return path if path else default


def build_parser():
    """Build the argparse argument parser."""
    parser = argparse.ArgumentParser(
        prog="spark-mac-mail-export",
        description="Export emails from Spark Mail's local cache on macOS.",
        epilog=textwrap.dedent(
            """
        examples:
          %(prog)s                                    Interactive mode
          %(prog)s --account user@example.com          Export specific account
          %(prog)s --app desktop --account user@example.com
          %(prog)s --all --format both                 Export all accounts, EML + MBOX
          %(prog)s --account user@example.com --folder INBOX --date-from 2024-01-01

        For more info: https://github.com/batuhangobekli/spark-mac-mail-export
        """
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--account",
        metavar="EMAIL",
        help="Export a specific account (by email address or display name)",
    )
    parser.add_argument(
        "--all", action="store_true", dest="export_all",
        help="Export all accounts without prompting",
    )
    parser.add_argument(
        "--app",
        choices=["auto", "classic", "desktop"],
        default="auto",
        help="Spark app/source to export from (default: auto)",
    )
    parser.add_argument(
        "--output", "-o",
        metavar="DIR",
        default=None,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["eml", "mbox", "both"],
        default=None,
        help="Export format (default: eml)",
    )
    parser.add_argument(
        "--folder",
        metavar="NAME",
        help="Filter by folder name (e.g., INBOX, 'Sent Mail')",
    )
    parser.add_argument(
        "--date-from",
        metavar="YYYY-MM-DD",
        help="Export emails received on or after this date",
    )
    parser.add_argument(
        "--date-to",
        metavar="YYYY-MM-DD",
        help="Export emails received on or before this date",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be exported without writing files",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Suppress progress output",
    )
    parser.add_argument(
        "--list-accounts",
        action="store_true",
        help="List all accounts and exit",
    )
    parser.add_argument(
        "--list-folders",
        metavar="EMAIL",
        default=None,
        help="List all folders for an account and exit",
    )
    parser.add_argument(
        "--include-no-body",
        action="store_true",
        help="Include emails even if no body content is cached (default: include all)",
    )

    return parser


# ============================================================
# Main
# ============================================================


def main():
    parser = build_parser()
    args = parser.parse_args()

    # Determine if interactive mode — ANY argument means non-interactive
    is_interactive = len(sys.argv) == 1

    # Check Python version
    if sys.version_info < (3, 8):
        print(f"✗ Error: Python 3.8+ required (found {sys.version})")
        sys.exit(1)

    # Banner
    if not args.quiet:
        print_banner(animated=is_interactive)

    # Detect Spark
    detector = SparkDetector()
    if not detector.detect(app_choice=None if is_interactive else args.app):
        sys.exit(1)

    if is_interactive:
        if not args.quiet:
            detector.print_app_status()
            print()
            input("  Press Enter to select Spark app...")
        if not interactive_select_app(detector):
            print("No Spark app selected. Exiting.")
            sys.exit(0)
        if not args.quiet:
            print()
            detector.print_selected_source_status()
    elif not args.quiet:
        detector.print_status()

    # Connect to databases
    db = SparkDatabaseReader(
        detector.messages_db, detector.cache_db, detector.messages_data_dir
    )
    if not db.connect():
        sys.exit(1)

    try:
        # Get accounts
        accounts = db.get_accounts()
        if not accounts:
            print("\n✗ No email accounts found in Spark database.")
            sys.exit(1)

        # --list-accounts: just print and exit
        if args.list_accounts:
            print(f"\nFound {len(accounts)} account(s):\n")
            for acc in accounts:
                email = acc["email"] or acc["display_name"] or f"Account {acc['pk']}"
                print(f"  • {email:<40} ({acc['message_count']:,} emails)")
            sys.exit(0)

        # --list-folders: show folders for an account and exit
        if args.list_folders:
            target = args.list_folders.lower()
            match = [a for a in accounts if target in a["email"].lower() or target in a["display_name"].lower()]
            if not match:
                print(f"\n✗ Account '{args.list_folders}' not found.")
                sys.exit(1)
            acc = match[0]
            folders = db.get_folders(acc["pk"])
            email = acc["email"] or acc["display_name"]
            print(f"\nFolders for {email}:\n")
            for f in folders:
                name = f.get("folderName", "Unknown")
                path = f.get("folderPath", "")
                if path and path != name:
                    print(f"  • {name:<30} ({path})")
                else:
                    print(f"  • {name}")
            sys.exit(0)

        # Select accounts
        if args.account:
            # Match by email or display name
            selected = [
                a
                for a in accounts
                if args.account.lower() in (a["email"].lower(), a["display_name"].lower())
            ]
            if not selected:
                # Fuzzy match
                selected = [
                    a
                    for a in accounts
                    if args.account.lower() in a["email"].lower()
                    or args.account.lower() in a["display_name"].lower()
                ]
            if not selected:
                print(f"\n✗ Account '{args.account}' not found.")
                print("  Available accounts:")
                for a in accounts:
                    email = a["email"] or a["display_name"]
                    print(f"    • {email}")
                sys.exit(1)
        elif args.export_all:
            selected = accounts
        elif not is_interactive:
            # Non-interactive but no account specified — error
            print("\n✗ Error: --account EMAIL or --all is required when using command-line arguments.")
            print("  Run without arguments for interactive mode, or specify an account:")
            print(f"  python3 spark_mail_export.py --account EMAIL")
            print(f"  python3 spark_mail_export.py --all")
            sys.exit(1)
        else:
            selected = interactive_select_accounts(accounts)
            if not selected:
                print("No accounts selected. Exiting.")
                sys.exit(0)

        # Export options
        if is_interactive:
            folder_filter, date_from, date_to = interactive_export_options(selected)
            export_format = interactive_format()
            output_dir = interactive_output_dir(selected)
        else:
            folder_filter = args.folder
            date_from = args.date_from
            date_to = args.date_to
            export_format = args.format or "eml"
            output_dir = args.output or DEFAULT_OUTPUT_DIR

        # Dry run
        if args.dry_run:
            print("\n[DRY RUN] Would export the following:\n")
            for acc in selected:
                email = acc["email"] or acc["display_name"]
                msgs = db.get_messages(acc["pk"], folder_filter, date_from, date_to)
                print(f"  • {email}: {len(msgs):,} emails")
            print(f"\n  Output:  {output_dir}")
            print(f"  Format:  {export_format}")
            if folder_filter:
                print(f"  Folder:  {folder_filter}")
            if date_from:
                print(f"  From:    {date_from}")
            if date_to:
                print(f"  To:      {date_to}")
            sys.exit(0)

        # Create output directory
        os.makedirs(output_dir, exist_ok=True)

        # Export each selected account
        for acc in selected:
            exporter = EmailExporter(db, output_dir, export_format)
            exporter.export_account(acc, folder_filter, date_from, date_to)

            email = acc["email"] or acc["display_name"]
            print(f"\n  ✓ {email}: {exporter.exported:,} exported", end="")
            if exporter.with_body:
                print(f", {exporter.with_body:,} with full body", end="")
            if exporter.errors:
                print(f", {exporter.errors} errors", end="")
            print()

        # Final summary
        print(f"\n{'=' * 50}")
        print(f"✓ Export complete!")
        print(f"  Output: {output_dir}")
        print()
        print("  How to view your .eml files:")
        print("    • macOS Quick Look: Select file → press Space")
        print("    • Apple Mail: Drag .eml files into a mailbox")
        print("    • Thunderbird: File → Open → Open Saved Message")
        print("    • Outlook: Double-click any .eml file")
        print()

    finally:
        db.close()


if __name__ == "__main__":
    main()
