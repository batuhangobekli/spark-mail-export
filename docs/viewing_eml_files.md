# How to View Exported .eml Files

`.eml` is a standard email format (RFC 822) supported by virtually all email clients. Here's how to view your exported emails.

## Quick View (No Setup Needed)

### macOS Quick Look
1. Open Finder and navigate to your export directory
2. Select any `.eml` file
3. Press **Space** to preview it with Quick Look

### Web Browser
For emails with HTML bodies, you can view them directly:
1. Right-click the `.eml` file → Open With → your web browser
2. The HTML content will render in the browser

> **Note:** Some formatting may differ from the original since embedded images may not load.

## Import into Email Clients

### Apple Mail
1. Open Apple Mail
2. Create a new mailbox: Mailbox → New Mailbox → name it "Spark Import"
3. Open Finder and navigate to your exported `.eml` files
4. Select all `.eml` files (Cmd+A)
5. Drag them into the new mailbox in Apple Mail

### Mozilla Thunderbird
1. Install the **ImportExportTools NG** add-on:
   - Tools → Add-ons → Search for "ImportExportTools NG" → Install
2. Right-click on a folder in Thunderbird → ImportExportTools NG
3. Select "Import all eml files from a directory"
4. Choose your export directory
5. Thunderbird will import all `.eml` files

### Microsoft Outlook (Mac or Windows)
- **Single file:** Double-click any `.eml` file to open it
- **Bulk import:** Drag `.eml` files into an Outlook folder

### Gmail (Web)
Gmail doesn't support direct `.eml` import. Use one of these methods:
1. **Via Thunderbird:** Import `.eml` files into Thunderbird, then add your Gmail account via IMAP and drag emails to your Gmail folders
2. **Via Google Workspace Migration:** Use the [Google Workspace Migration for Microsoft Outlook](https://support.google.com/a/answer/6167865) tool

## Working with .eml Files Programmatically

### Python
```python
import email
from email import policy

with open("message.eml", "r") as f:
    msg = email.message_from_file(f, policy=policy.default)

print(f"From:    {msg['From']}")
print(f"To:      {msg['To']}")
print(f"Date:    {msg['Date']}")
print(f"Subject: {msg['Subject']}")

# Get body text
body = msg.get_body(preferencelist=('html', 'plain'))
if body:
    print(f"\nBody:\n{body.get_content()[:500]}...")
```

### Command Line
```bash
# View headers
head -30 message.eml

# Search across all emails
grep -rl "search term" ./eml/

# Count emails by folder
find ./eml/ -name "*.eml" -type f | sed 's|/[^/]*$||' | sort | uniq -c | sort -rn
```

## Working with .mbox Files

If you exported in MBOX format, here's how to use them:

### Apple Mail
1. File → Import Mailboxes
2. Select "Files in mbox format"
3. Navigate to the `.mbox` file
4. Click Import

### Thunderbird
1. Simply copy `.mbox` files to your Thunderbird profile's `Mail/Local Folders/` directory
2. Restart Thunderbird

## Understanding the CSV Index

The `email_index.csv` file is a searchable index of all exported emails. Open it with:
- **Numbers** (macOS): Double-click the file
- **Excel**: File → Open
- **Google Sheets**: Upload to Google Drive

Columns:
| Column | Description |
|--------|-------------|
| date | When the email was received |
| from | Sender's name and email |
| to | Recipient(s) |
| cc | CC'd recipients |
| subject | Email subject line |
| folder | Which folder the email was in |
| starred | Whether the email was starred |
| unread | Whether the email was unread |
| has_attachments | Whether the email has attachments |
| has_full_body | Whether the full HTML body was available |
| eml_filename | The corresponding .eml file name |
| body_preview | First ~200 characters of the email body |

## FAQ

### Why do some emails show "(No body content cached locally by Spark)"?
Spark only caches the full HTML body of emails you've actually opened. Emails you never viewed in Spark will only have metadata (subject, sender, date) and a short preview.

### Why are attachments shown as base64 in the .eml file?
This is standard MIME encoding. When you open the `.eml` file in any email client, attachments will appear normally and can be saved/opened.

### Can I convert .eml to PDF?
Yes — open the `.eml` in Apple Mail or Thunderbird, then use File → Print → Save as PDF.
