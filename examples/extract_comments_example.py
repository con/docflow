#!/usr/bin/env python3
"""Example: Extract comments from Word documents with citations.

This demonstrates how to use docflow to extract comments from .docx files,
automatically detect citations within those comments, and export to JSON.

Usage:
    python extract_comments_example.py <path/to/file.docx>
"""

import json
import sys
from pathlib import Path

from docflow.extract.docx import extract_comments_from_docx, format_comments_as_json


def main():
    if len(sys.argv) < 2:
        print("Usage: python extract_comments_example.py <file.docx>")
        sys.exit(1)

    docx_path = Path(sys.argv[1])

    if not docx_path.exists():
        print(f"Error: File not found: {docx_path}")
        sys.exit(1)

    print(f"Extracting comments from: {docx_path}")
    print("-" * 60)

    # Extract comments with threading and citations
    comments = extract_comments_from_docx(
        docx_path,
        threading=True,  # Parse comment threading (nested replies)
        extract_citations_flag=True,  # Detect citations (DOIs, arXiv, etc.)
    )

    print(f"Found {len(comments)} comment(s)")
    print()

    # Display summary
    for comment in comments:
        indent = "  " if comment.parent_id else ""
        print(f"{indent}[{comment.id}] {comment.author}: {comment.text[:60]}...")
        if comment.citations:
            for citation in comment.citations:
                print(f"{indent}  └─ {citation.type.value}: {citation.value}")
    print()

    # Export to JSON
    output_path = docx_path.with_suffix("").with_name(
        f"{docx_path.stem}_comments.json"
    )
    output_data = format_comments_as_json(comments)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)

    print(f"Exported to: {output_path}")
    print(f"  - {len(output_data['comments'])} comments")
    print(f"  - {len(output_data['citations'])} citations")


if __name__ == "__main__":
    main()
