"""Tests for SparkDatabaseReader and EmailExporter using a mock SQLite database."""

import json
import os
import sqlite3
import sys
import tempfile
import shutil
import mailbox
from email import policy
from email.parser import BytesParser

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spark_mail_export import SparkDatabaseReader, EmailExporter, parse_spark_address


class MockSparkDatabase:
    """Creates a temporary mock Spark SQLite database for testing."""

    def __init__(self):
        self.temp_dir = tempfile.mkdtemp()
        self.messages_db_path = os.path.join(self.temp_dir, "messages.sqlite")
        self.cache_db_path = os.path.join(self.temp_dir, "cache.sqlite")
        self.messages_data_dir = os.path.join(self.temp_dir, "messagesData")
        os.makedirs(self.messages_data_dir)

        self._create_messages_db()
        self._create_cache_db()

    def cleanup(self):
        shutil.rmtree(self.temp_dir)

    def _create_messages_db(self):
        conn = sqlite3.connect(self.messages_db_path)
        c = conn.cursor()

        # Create accounts table
        c.execute("""
            CREATE TABLE accounts (
                pk INTEGER PRIMARY KEY AUTOINCREMENT,
                accountType INTEGER,
                accountTitle TEXT,
                ownerFullName TEXT,
                additionalInfo TEXT
            )
        """)

        # Insert accounts
        # 1. Standard account
        c.execute(
            "INSERT INTO accounts (pk, accountType, accountTitle, ownerFullName) VALUES (1, 0, 'test@example.com', 'Test User')"
        )
        # 2. Account requiring additionalInfo for email (e.g. Company)
        c.execute(
            "INSERT INTO accounts (pk, accountType, accountTitle, ownerFullName, additionalInfo) VALUES (2, 0, 'Company', 'Company', ?)",
            (json.dumps({"accountAddress": "user@company.com"}),)
        )

        # Create messages table
        c.execute("""
            CREATE TABLE messages (
                pk INTEGER PRIMARY KEY,
                accountPk INTEGER,
                messageType INTEGER,
                creationDate INTEGER,
                receivedDate INTEGER,
                messageId TEXT,
                messageFrom TEXT,
                messageSender TEXT,
                messageReplayTo TEXT,
                messageTo TEXT,
                messageCc TEXT,
                messageBcc TEXT,
                subject TEXT,
                shortBody TEXT,
                inInbox INTEGER,
                inSent INTEGER,
                inDrafts INTEGER,
                inTrash INTEGER,
                starred INTEGER,
                unseen INTEGER,
                snoozed INTEGER,
                numberOfFileAttachments INTEGER,
                conversationPk INTEGER
            )
        """)

        # Insert message for account 1
        c.execute("""
            INSERT INTO messages (pk, accountPk, messageType, creationDate, receivedDate, subject, messageFrom, messageTo, inInbox, shortBody, snoozed, conversationPk)
            VALUES (101, 1, 0, 1704067200, 1704067200, 'Test Subject', 'sender@example.com', 'test@example.com', 1, 'Short body preview', 0, 1)
        """)

        # Insert message for account 2
        c.execute("""
            INSERT INTO messages (pk, accountPk, messageType, creationDate, receivedDate, subject, messageFrom, messageTo, inInbox, shortBody, snoozed, conversationPk)
            VALUES (102, 2, 0, 1704153600, 1704153600, 'Company Email', 'boss@company.com', 'user@company.com', 1, 'Hello', 0, 2)
        """)

        # Create folders table
        c.execute("""
            CREATE TABLE folders (
                pk INTEGER PRIMARY KEY,
                accountPk INTEGER,
                folderName TEXT,
                folderPath TEXT,
                imapPath TEXT
            )
        """)
        c.execute("INSERT INTO folders (pk, accountPk, folderName, folderPath) VALUES (201, 1, 'INBOX', 'INBOX')")
        c.execute("INSERT INTO folders (pk, accountPk, folderName, folderPath) VALUES (202, 2, 'INBOX', 'INBOX')")

        # Create messageFoldersInfo table
        c.execute("""
            CREATE TABLE messageFoldersInfo (
                messagePk INTEGER,
                folderPk INTEGER
            )
        """)
        c.execute("INSERT INTO messageFoldersInfo (messagePk, folderPk) VALUES (101, 201)")
        c.execute("INSERT INTO messageFoldersInfo (messagePk, folderPk) VALUES (102, 202)")

        # Create messageAttachment table
        c.execute("""
            CREATE TABLE messageAttachment (
                pk INTEGER PRIMARY KEY,
                messagePk INTEGER,
                attachmentMIMEType TEXT,
                attachmentSize INTEGER,
                attachmentName TEXT,
                attachmentId TEXT,
                attachmentContentId TEXT
            )
        """)

        conn.commit()
        conn.close()

    def _create_cache_db(self):
        conn = sqlite3.connect(self.cache_db_path)
        c = conn.cursor()

        c.execute("""
            CREATE TABLE messageBodyHtml (
                messagePk INTEGER,
                data BLOB
            )
        """)
        
        # Only message 101 has body cache
        c.execute(
            "INSERT INTO messageBodyHtml (messagePk, data) VALUES (?, ?)",
            (101, b"<html><body><p>Full HTML body content</p></body></html>")
        )

        conn.commit()
        conn.close()


def test_database_reader_accounts():
    mock_db = MockSparkDatabase()
    try:
        reader = SparkDatabaseReader(mock_db.messages_db_path, mock_db.cache_db_path, mock_db.messages_data_dir)
        assert reader.connect() is True

        accounts = reader.get_accounts()
        assert len(accounts) == 2
        
        # Check standard account (highest count first? wait, both have 1 msg. Sort order might be pk desc if counts tie)
        acc_emails = [a["email"] for a in accounts]
        assert "test@example.com" in acc_emails
        assert "user@company.com" in acc_emails

        reader.close()
    finally:
        mock_db.cleanup()


def test_adjacent_date_filters_do_not_duplicate_midnight():
    mock_db = MockSparkDatabase()
    reader = SparkDatabaseReader(mock_db.messages_db_path, mock_db.cache_db_path, mock_db.messages_data_dir)
    try:
        assert reader.connect()
        # Message 101 arrived at 2024-01-01 00:00:00 UTC.
        assert reader.get_messages(1, date_to="2023-12-31") == []
        rows = reader.get_messages(1, date_from="2024-01-01", date_to="2024-01-01")
        assert [row["pk"] for row in rows] == [101]
    finally:
        reader.close()
        mock_db.cleanup()


def test_database_reader_messages():
    mock_db = MockSparkDatabase()
    try:
        reader = SparkDatabaseReader(mock_db.messages_db_path, mock_db.cache_db_path, mock_db.messages_data_dir)
        reader.connect()

        accounts = reader.get_accounts()
        # Find account 1
        acc1 = next(a for a in accounts if a["email"] == "test@example.com")
        
        msgs = reader.get_messages(acc1["pk"])
        assert len(msgs) == 1
        assert msgs[0]["subject"] == "Test Subject"

        # Check body cache
        body = reader.get_html_body(msgs[0]["pk"])
        assert body == "<html><body><p>Full HTML body content</p></body></html>"

        # Find account 2
        acc2 = next(a for a in accounts if a["email"] == "user@company.com")
        msgs2 = reader.get_messages(acc2["pk"])
        assert len(msgs2) == 1
        # No body cache for message 102
        body2 = reader.get_html_body(msgs2[0]["pk"])
        assert body2 is None

        reader.close()
    finally:
        mock_db.cleanup()


def test_email_exporter_eml():
    mock_db = MockSparkDatabase()
    out_dir = tempfile.mkdtemp()
    try:
        reader = SparkDatabaseReader(mock_db.messages_db_path, mock_db.cache_db_path, mock_db.messages_data_dir)
        reader.connect()
        accounts = reader.get_accounts()
        acc1 = next(a for a in accounts if a["email"] == "test@example.com")

        exporter = EmailExporter(reader, out_dir, export_format="eml")
        exporter.export_account(acc1)

        # Check output directory structure
        acc_dir = os.path.join(out_dir, "test@example.com")
        assert os.path.exists(acc_dir)
        
        eml_dir = os.path.join(acc_dir, "eml", "INBOX")
        assert os.path.exists(eml_dir)

        # Check EML file
        eml_files = os.listdir(eml_dir)
        assert len(eml_files) == 1
        eml_path = os.path.join(eml_dir, eml_files[0])
        
        with open(eml_path, "rb") as f:
            msg = BytesParser(policy=policy.default).parse(f)
            assert msg["Subject"] == "Test Subject"
            assert "sender@example.com" in msg["From"]
            assert "test@example.com" in msg["To"]
            assert msg["X-Export-Tool"].startswith("spark-mac-mail-export")

        reader.close()
    finally:
        mock_db.cleanup()
        shutil.rmtree(out_dir)

def test_email_exporter_mbox():
    mock_db = MockSparkDatabase()
    out_dir = tempfile.mkdtemp()
    try:
        reader = SparkDatabaseReader(mock_db.messages_db_path, mock_db.cache_db_path, mock_db.messages_data_dir)
        reader.connect()
        accounts = reader.get_accounts()
        acc1 = next(a for a in accounts if a["email"] == "test@example.com")

        exporter = EmailExporter(reader, out_dir, export_format="mbox")
        exporter.export_account(acc1)

        # Check output directory structure
        acc_dir = os.path.join(out_dir, "test@example.com")
        mbox_dir = os.path.join(acc_dir, "mbox")
        assert os.path.exists(mbox_dir)

        # Check MBOX file
        mbox_path = os.path.join(mbox_dir, "INBOX.mbox")
        assert os.path.exists(mbox_path)

        mbox = mailbox.mbox(mbox_path)
        assert len(mbox) == 1
        msg = mbox[0]
        assert msg["Subject"] == "Test Subject"
        assert "sender@example.com" in msg["From"]

        reader.close()
    finally:
        mock_db.cleanup()
        shutil.rmtree(out_dir)


def test_attachment_lookup_rejects_path_traversal():
    mock_db = MockSparkDatabase()
    try:
        reader = SparkDatabaseReader(
            mock_db.messages_db_path,
            mock_db.cache_db_path,
            mock_db.messages_data_dir,
        )
        msg_dir = os.path.join(mock_db.messages_data_dir, "1", "101")
        os.makedirs(msg_dir)
        outside_path = os.path.join(mock_db.temp_dir, "outside.txt")
        with open(outside_path, "w", encoding="utf-8") as f:
            f.write("outside")

        assert reader.find_local_attachment(1, 101, "../../outside.txt") is None
    finally:
        mock_db.cleanup()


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
