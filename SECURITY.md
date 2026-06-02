# Security Policy

## How This Tool Handles Your Data

`spark-mac-mail-export` is designed with security as a first-class concern:

### Read-Only Access
All Spark database connections are opened in **read-only mode** (`?mode=ro`). The tool cannot modify, corrupt, or delete any of Spark's data, even accidentally.

### No Network Access
This tool works **100% offline**. It makes zero HTTP requests, DNS lookups, or any other network calls. Your email data never leaves your machine.

### No Credentials
This tool does **not** read, access, or store any passwords, OAuth tokens, API keys, or authentication credentials. It only reads email metadata, cached message content, and locally cached attachment files.

### Zero Dependencies
The tool uses **only the Python standard library**. There are no third-party packages that could introduce supply chain vulnerabilities.

### No Telemetry
No analytics, crash reports, or usage data is collected or transmitted.

## Verifying the Script

Since this is a single-file Python script, you can audit the entire source code before running it:

```bash
# View the script
cat spark_mail_export.py

# Check for any network-related imports (there should be none)
grep -n "urllib\|requests\|http\|socket\|ssl" spark_mail_export.py

# Check for any write operations on Spark's database (there should be none)
grep -n "INSERT\|UPDATE\|DELETE\|DROP\|ALTER\|CREATE" spark_mail_export.py

# Check the selectable Spark sources
python3 spark_mail_export.py --list-accounts --app classic
python3 spark_mail_export.py --list-accounts --app desktop
```

## Reporting a Vulnerability

If you discover a security issue, please report it responsibly:

1. **Do NOT** open a public GitHub issue for security vulnerabilities.
2. Email the maintainer directly at the email listed in the repository's profile.
3. Include a description of the vulnerability and steps to reproduce it.
4. We will acknowledge receipt within 48 hours.

## Scope

This tool only interacts with files on your local filesystem. The security scope is limited to:

- Reading Spark Classic SQLite databases in `~/Library/Group Containers/3L68KQB4HG.group.com.readdle.smartemail/databases/`
- Reading Spark Desktop SQLite databases in `~/Library/Application Support/Spark Desktop/core-data/` or `~/Library/Containers/com.readdle.SparkDesktop*/Data/Library/Application Support/Spark Desktop/core-data/`
- Reading locally cached attachment files from Spark Classic `messagesData/` or Spark Desktop's `Library/Caches/Spark Desktop/messagesData/`
- Reading installed Spark app `Info.plist` metadata to display app names and versions
- Writing exported `.eml`, `.mbox`, `.csv`, and summary `.txt` files to a user-specified directory

No other files, directories, or system resources are accessed.
