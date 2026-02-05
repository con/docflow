# Docflow Examples

This directory contains example scripts showing how to use docflow in your projects.

## Available Examples

### 1. `extract_comments_example.py`

Extract comments from Word documents (.docx) with automatic citation detection.

**Features:**
- Extracts all comments with author, date, and text
- Parses comment threading (nested replies)
- Automatically detects citations (DOIs, arXiv, PMID, URLs)
- Exports to JSON format

**Usage:**
```bash
python extract_comments_example.py manuscript.docx
# Creates: manuscript_comments.json
```

**Output format:**
```json
{
  "comments": [
    {
      "id": "1",
      "author": "Alice",
      "date": "2024-01-15T10:30:00Z",
      "text": "See doi:10.1038/nature12345",
      "parent_id": null,
      "citations": [{"type": "doi", "value": "10.1038/nature12345"}]
    }
  ],
  "citations": [...]
}
```

### 2. `push_to_zotero_example.py`

Push citations from extracted comments to your Zotero library.

**Features:**
- Loads citations from JSON (output from extract_comments_example.py)
- Checks which citations are new vs. already in Zotero
- Fetches full metadata from CrossRef for DOIs
- Deduplicates using normalized DOIs
- Creates properly formatted Zotero items

**Setup:**
```bash
# Set your Zotero API key
export ZOTERO_API_KEY="your-api-key-here"

# Edit script to set your group ID
vim push_to_zotero_example.py
# Change: ZOTERO_GROUP_ID = "12345"
```

**Usage:**
```bash
python push_to_zotero_example.py manuscript_comments.json
```

## Quick Start

### Install docflow

From your project directory:
```bash
# Using uv
uv pip install -e /home/yoh/proj/docflow

# Or using pip
pip install -e /home/yoh/proj/docflow
```

### Run examples

```bash
# 1. Copy examples to your project
cp /home/yoh/proj/docflow/examples/*.py .

# 2. Extract comments from a Word document
python extract_comments_example.py path/to/your/file.docx

# 3. (Optional) Push citations to Zotero
export ZOTERO_API_KEY="your-key"
vim push_to_zotero_example.py  # Set your group ID
python push_to_zotero_example.py path/to/your/file_comments.json
```

## Using as a Library

You can also use docflow directly in your Python scripts:

```python
from pathlib import Path
from docflow.extract.docx import extract_comments_from_docx
from docflow.integrations.zotero import ZoteroClient

# Extract comments
comments = extract_comments_from_docx(
    Path("manuscript.docx"),
    threading=True,
    extract_citations_flag=True,
)

# Print summary
print(f"Found {len(comments)} comments")
for comment in comments:
    if comment.citations:
        print(f"{comment.author}: {len(comment.citations)} citations")

# Push to Zotero
client = ZoteroClient(
    group_id="YOUR_GROUP_ID",
    api_key="YOUR_API_KEY",
    mode="group",
)

all_citations = [
    cit for comment in comments for cit in comment.citations
]

result = client.check_items(all_citations)
print(f"New: {len(result['new'])}, Existing: {len(result['existing'])}")
```

## Common Tasks

### Extract all citations from multiple files

```bash
for file in gdrive/*.docx; do
    python extract_comments_example.py "$file"
done

# Combine all citations
jq -s '[.[].citations] | add' gdrive/*_comments.json > all_citations.json
```

### Filter comments by author

```python
from pathlib import Path
import json

with open("manuscript_comments.json") as f:
    data = json.load(f)

# Get comments from specific author
alice_comments = [
    c for c in data["comments"]
    if c["author"] == "Alice"
]

print(f"Alice made {len(alice_comments)} comments")
```

### Find comments with citations

```bash
# Using jq
jq '.comments[] | select(.citations | length > 0)' manuscript_comments.json
```

## Troubleshooting

**"ModuleNotFoundError: No module named 'docflow'"**
- Install docflow: `pip install -e /home/yoh/proj/docflow`

**"File not found" when running examples**
- Make sure you're passing the correct path to your .docx file
- Check the file exists: `ls -l path/to/file.docx`

**"ZOTERO_API_KEY environment variable not set"**
- Set it: `export ZOTERO_API_KEY="your-key"`
- Get your key from: https://www.zotero.org/settings/keys

**No comments extracted from Word document**
- The document might not have any comments
- Try opening in Word/LibreOffice to verify comments exist

## See Also

- [QUICKSTART.md](../QUICKSTART.md) - Full setup guide
- [README.md](../README.md) - Project overview
- [tests/](../tests/) - More code examples in test files
