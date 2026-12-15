"""Export a small Notion page tree to JSON. Requires Python 3.9+.

Source: https://notionbackups.com/guides/automated-notion-backup-api
By Notion Backups (https://notionbackups.com)
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

VERSION = "2026-12-01"
PAGE_SIZE = 100
RETRY = (429, 500, 502, 503, 504, 529)
page_id = os.getenv("NOTION_PAGE_ID")
token = os.getenv("NOTION_TOKEN")
if sys.stdin.isatty():
    page_id = page_id or input("Notion page ID: ").strip()
    token = token or getpass("Notion API token: ").strip()
if not page_id or not token:
    sys.exit("Set NOTION_PAGE_ID and NOTION_TOKEN or run in a terminal.")
try:
    root = str(UUID(page_id))
except ValueError:
    sys.exit("Enter just the page ID, without the page URL.")


def api(path, *, query=False, skip=(), **params):
    url = "https://api.notion.com/v1/" + path
    body = None
    if query:
        body = json.dumps(params).encode()
    elif params:
        url += "?" + urlencode(params)
    request = Request(url, data=body, headers={
        "Authorization": "Bearer " + token,
        "Notion-Version": VERSION,
        "Content-Type": "application/json",
    })
    for attempt in range(4):
        try:
            with urlopen(request, timeout=45) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code in skip:
                return None
            if error.code not in RETRY or attempt == 3:
                sys.exit(f"HTTP {error.code} on {path}. Export stopped.")
            wait = int(error.headers.get("Retry-After") or 5 * 2 ** attempt)
        except OSError as error:  # dropped connection or timeout
            if attempt == 3:
                sys.exit(f"{error} on {path}. Export stopped.")
            wait = 5 * 2 ** attempt
        time.sleep(wait)


def items(path, *, query=False):
    params = {"page_size": PAGE_SIZE}
    seen = set()
    while True:
        batch = api(path, query=query, **params)
        if (batch.get("request_status") or {}).get("type") == "incomplete":
            sys.exit(f"Notion cut off the results for {path}. Export stopped.")
        yield from batch["results"]
        if not batch["has_more"]:
            return
        cursor = batch["next_cursor"]
        if not cursor or cursor in seen:
            sys.exit(f"Missing or repeated cursor on {path}. Export stopped.")
        seen.add(cursor)
        params["start_cursor"] = cursor


# Follow child pages and databases, without chasing links or relations.
pages, children, databases, sources, rows = {}, {}, {}, {}, {}
warnings = []
pending = [("page", root)]
started = datetime.now(timezone.utc)

while pending:
    kind, uid = pending.pop()
    if kind == "database":
        if uid in databases:
            continue
        # A linked view of an unshared database can't be read. Note it, go on.
        db = api(f"databases/{uid}", skip=(400, 404))
        if not db or not db["data_sources"]:
            warnings.append(f"Skipped database {uid} (not shared?)")
            continue
        databases[uid] = db
        for source in db["data_sources"]:
            pending.append(("data_source", source["id"]))
        continue

    if kind == "data_source":
        if uid in sources:
            continue
        source = api(f"data_sources/{uid}", skip=(400, 404))
        if not source:
            warnings.append(f"Skipped data source {uid} (not shared?)")
            continue
        sources[uid] = source
        rows[uid] = []
        for row in items(f"data_sources/{uid}/query", query=True):
            if row["object"] not in ("page", "data_source"):
                sys.exit("Unexpected query result. Export stopped.")
            rows[uid].append(row["id"])
            pending.append((row["object"], row["id"]))
        continue

    if kind == "page" and uid not in pages:
        # Database queries return only the title property by default.
        page = api(f"pages/{uid}")
        pages[uid] = page
        for name, prop in page["properties"].items():
            if prop.get("has_more"):
                warnings.append(f"Partial property on {uid}: {name}")

    if uid in children:
        continue
    children[uid] = list(items(f"blocks/{uid}/children"))
    for block in children[uid]:
        block_type, bid = block["type"], block["id"]
        if block_type == "child_page":
            pending.append(("page", bid))
        elif block_type == "child_database":
            pending.append(("database", bid))
        elif block_type == "unsupported":
            warnings.append(f"Unsupported block: {bid}")
        elif block_type != "link_to_page" and block["has_children"]:
            pending.append(("block", bid))

snapshot = {
    "root": root, "notion_version": VERSION, "started": started.isoformat(),
    "pages": pages, "children": children, "databases": databases,
    "data_sources": sources, "rows": rows, "warnings": warnings,
}
folder = Path.home() / "notion-exports"
folder.mkdir(mode=0o700, exist_ok=True)
stamp = started.strftime("%Y-%m-%dT%H-%M-%SZ")
with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                        prefix=f"{root}-{stamp}-", suffix=".tmp",
                        delete=False) as out:
    json.dump(snapshot, out, ensure_ascii=False, indent=2)
temp = Path(out.name)
saved = temp.rename(temp.with_suffix(".json"))
print(f"Saved {len(pages)} pages and {len(databases)} databases to {saved}")
for warning in warnings:
    print("Warning:", warning, file=sys.stderr)
