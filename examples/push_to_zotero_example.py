#!/usr/bin/env python3
"""Example: Push citations to Zotero from extracted comments.

This demonstrates how to:
1. Load citations from a _comments.json file (created by extract_comments_example.py)
2. Check which citations are new vs. already in Zotero
3. Push new citations to Zotero with deduplication

Requirements:
- Set ZOTERO_API_KEY environment variable
- Update ZOTERO_GROUP_ID below with your group ID

Usage:
    export ZOTERO_API_KEY="your-api-key-here"
    python push_to_zotero_example.py <path/to/file_comments.json>
"""

import json
import os
import sys
from pathlib import Path

from docflow.extract.citations import Citation, CitationType
from docflow.integrations.zotero import ZoteroClient


# Configuration
ZOTERO_GROUP_ID = "12345"  # CHANGE THIS to your Zotero group ID
ZOTERO_COLLECTION_KEY = None  # Optional: set to collection key if you want


def load_citations_from_json(json_path: Path) -> list[Citation]:
    """Load citations from JSON export."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    citations = []
    for cit_data in data.get("citations", []):
        citations.append(
            Citation(
                type=CitationType(cit_data["type"]),
                value=cit_data["value"],
                context=cit_data.get("context", ""),
            )
        )

    return citations


def main():
    if len(sys.argv) < 2:
        print("Usage: python push_to_zotero_example.py <file_comments.json>")
        sys.exit(1)

    json_path = Path(sys.argv[1])

    if not json_path.exists():
        print(f"Error: File not found: {json_path}")
        sys.exit(1)

    # Check for API key
    api_key = os.getenv("ZOTERO_API_KEY")
    if not api_key:
        print("Error: ZOTERO_API_KEY environment variable not set")
        print("Run: export ZOTERO_API_KEY='your-api-key-here'")
        sys.exit(1)

    print(f"Loading citations from: {json_path}")
    print("-" * 60)

    # Load citations
    citations = load_citations_from_json(json_path)
    print(f"Found {len(citations)} citation(s)")
    print()

    # Connect to Zotero
    client = ZoteroClient(
        group_id=ZOTERO_GROUP_ID,
        api_key=api_key,
        mode="group",
    )

    # Check what's new (dry-run)
    print("Checking against Zotero library...")
    check_result = client.check_items(citations, collection_key=ZOTERO_COLLECTION_KEY)

    print(f"  New: {len(check_result['new'])}")
    print(f"  Existing: {len(check_result['existing'])}")
    print(f"  Failed: {len(check_result['failed'])}")
    print()

    if check_result["new"]:
        print("New citations to add:")
        for cit in check_result["new"]:
            print(f"  - {cit.type.value}: {cit.value}")
        print()

        # Ask for confirmation
        response = input("Push to Zotero? [y/N]: ")
        if response.lower() == "y":
            print("\nPushing to Zotero...")
            push_result = client.push_items(
                check_result["new"],
                collection_key=ZOTERO_COLLECTION_KEY,
                dry_run=False,
            )

            print(f"  Added: {len(push_result['added'])}")
            print(f"  Skipped: {len(push_result['skipped'])}")
            print(f"  Failed: {len(push_result['failed'])}")
        else:
            print("Cancelled.")
    else:
        print("No new citations to add.")


if __name__ == "__main__":
    main()
