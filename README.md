# Back up Notion with Python and the Notion API

`notionbackup.py` exports a Notion page, its subpages and its database rows to a dated JSON file in `~/notion-exports`.

It needs Python 3.9 or later and nothing else: there are no packages to install.

## Run it

1. Create a Notion connection with the **Read content** capability and copy its API token.
2. Add the connection to the page you want to back up, and copy the page ID.
3. Run the script:

   ```bash
   python3 notionbackup.py
   ```

   It asks for the page ID and token. To run it without prompts, for example from cron, set `NOTION_PAGE_ID` and `NOTION_TOKEN` instead.

The full walkthrough covers creating the connection, checking the backup, recovering text and scheduling backups with cron: [How to back up Notion with Python and the Notion API](https://notionbackups.com/guides/automated-notion-backup-api).

## What it doesn't do

This is an introduction to backing up Notion, not a complete backup. It saves text and properties, not attachments, and it doesn't restore anything. For scheduled backups that include files and can be restored, see [Notion Backups](https://notionbackups.com).
