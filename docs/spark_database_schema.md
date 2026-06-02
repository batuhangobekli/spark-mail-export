# Spark Mail Database Schema

Technical documentation of how Spark Mail stores email data locally on macOS.

> **Note:** This schema was documented through observation and may change in future Spark updates.

## File Locations

Spark Classic stores mail data in a shared Group Container:

```
~/Library/Group Containers/3L68KQB4HG.group.com.readdle.smartemail/
├── databases/
│   ├── messages.sqlite          # Accounts, messages, folders, attachments metadata
│   ├── cache.sqlite             # Cached HTML bodies and IMAP data
│   ├── search_fts5.sqlite       # Full-text search index
│   ├── settings.sqlite          # App settings
│   ├── smart.sqlite             # Smart inbox categorization
│   ├── contactsDictionary4.sqlite
│   ├── calendarsapi.sqlite
│   ├── sharedDrafts.sqlite
│   └── messagesData/            # Locally cached attachment files
│       ├── <account_pk>/
│       │   ├── <message_pk>/
│       │   │   ├── attachment1.pdf
│       │   │   └── image.png
│       │   └── ...
│       └── ...
```

Spark Desktop stores mail data in its app container:

```
~/Library/Containers/com.readdle.SparkDesktop.appstore/Data/Library/Application Support/Spark Desktop/
├── core-data/
│   ├── messages.sqlite          # Accounts, messages, folders, attachments metadata
│   ├── cache.sqlite             # Cached HTML bodies and IMAP data
│   ├── search_fts5.sqlite       # Full-text search index
│   ├── settings.sqlite          # App settings
│   └── ...

~/Library/Containers/com.readdle.SparkDesktop.appstore/Data/Library/Caches/Spark Desktop/
└── messagesData/                # Locally cached attachment files
```

The Classic and Desktop schemas are compatible for the account, message, folder, body, and attachment fields used by this exporter.

## messages.sqlite

### `accounts` Table

| Column | Type | Description |
|--------|------|-------------|
| pk | INTEGER PRIMARY KEY | Internal account ID |
| accountType | INTEGER | 0=Gmail/Google, 3=Microsoft/Exchange |
| accountTitle | TEXT | User-defined label (often contains email address) |
| ownerFullName | TEXT | Account owner's name |
| ownerPictureURL | TEXT | Profile picture URL |
| orderNumber | INTEGER | Display order |
| additionalInfo | TEXT | JSON blob with server config and account details (see below) |

#### `additionalInfo` JSON Structure

The `additionalInfo` column contains a JSON object with important account data. Key fields:

| Key | Description |
|-----|-------------|
| `accountAddress` | **The actual email address** (most reliable source) |
| `mailServer` | IMAP server and port (e.g., `imap.gmail.com:993`) |
| `smtpServer` | SMTP server and port |
| `companyName` | Organization name |
| `emailEnabled` | Whether email sync is enabled |
| `calendarEnabled` | Whether calendar sync is enabled |
| `emailAliases` | Comma-separated email aliases |

> **Note:** The `accountTitle` and `ownerFullName` fields often contain display names rather than the email address. Always prefer `additionalInfo.accountAddress` for the actual email.

### `messages` Table

| Column | Type | Description |
|--------|------|-------------|
| pk | INTEGER PRIMARY KEY | Internal message ID |
| accountPk | INTEGER | FK to accounts.pk |
| messageType | INTEGER | Message type |
| creationDate | INTEGER | Unix timestamp of creation |
| receivedDate | INTEGER | Unix timestamp of receipt |
| messageId | TEXT | RFC 2822 Message-ID |
| messageFrom | TEXT | Sender (JSON or plain text) |
| messageSender | TEXT | Sender info |
| messageReplayTo | TEXT | Reply-To address |
| messageTo | TEXT | Recipients (JSON or plain text) |
| messageCc | TEXT | CC recipients |
| messageBcc | TEXT | BCC recipients |
| subject | TEXT | Email subject line |
| shortBody | TEXT | First ~200 chars of body |
| inInbox | INTEGER | 1 if in inbox |
| inSent | INTEGER | 1 if in sent |
| inDrafts | INTEGER | 1 if draft |
| inTrash | INTEGER | 1 if trashed |
| starred | INTEGER | 1 if starred |
| unseen | INTEGER | 1 if unread |
| snoozed | INTEGER | 1 if snoozed |
| numberOfFileAttachments | INTEGER | Attachment count |
| conversationPk | INTEGER | Thread/conversation ID |

### `folders` Table

| Column | Type | Description |
|--------|------|-------------|
| pk | INTEGER PRIMARY KEY | Internal folder ID |
| accountPk | INTEGER | FK to accounts.pk |
| folderName | TEXT | Display name (e.g., "INBOX") |
| folderPath | TEXT | Full path (e.g., "[Gmail]/All Mail") |
| imapPath | TEXT | IMAP path |

### `messageFoldersInfo` Table (Join Table)

| Column | Type | Description |
|--------|------|-------------|
| messagePk | INTEGER | FK to messages.pk |
| folderPk | INTEGER | FK to folders.pk |
| messageImapUID | INTEGER | IMAP UID |

### `messageAttachment` Table

| Column | Type | Description |
|--------|------|-------------|
| pk | INTEGER PRIMARY KEY | Attachment ID |
| messagePk | INTEGER | FK to messages.pk |
| attachmentMIMEType | TEXT | MIME type |
| attachmentSize | INTEGER | Size in bytes |
| attachmentName | TEXT | File name |
| attachmentContentId | TEXT | Content-ID for inline attachments |

## cache.sqlite

### `messageBodyHtml` Table

| Column | Type | Description |
|--------|------|-------------|
| messagePk | INTEGER | FK to messages.pk in messages.sqlite |
| lastAccessDate | INTEGER | Last time this body was accessed |
| dataSize | INTEGER | Size of HTML data |
| data | BLOB | Raw HTML content (UTF-8 or Latin-1 encoded) |

### `messageImapData` Table

| Column | Type | Description |
|--------|------|-------------|
| messagePk | INTEGER | FK to messages.pk |
| data | BLOB | Apple binary plist (NSKeyedArchiver format) |

## Address Format

Spark stores email addresses in multiple formats:

```
# Plain text
"John Doe <john@example.com>"

# JSON array
[{"name": "John Doe", "email": "john@example.com"}]

# Simple email
"john@example.com"
```

The export tool handles all three formats automatically.
