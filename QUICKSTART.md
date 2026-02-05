# Docflow Quick Start Guide

## Installation

### Option 1: Install from local development copy

From the DANDI project directory (or any project where you want to use docflow):

```bash
cd /home/yoh/doc/papers.withothers/2026-dandi

# Using uv (recommended)
uv venv
source .venv/bin/activate
uv pip install -e /home/yoh/proj/docflow

# Or using pip
python -m venv .venv
source .venv/bin/activate
pip install -e /home/yoh/proj/docflow
```

### Option 2: Install with uv run (no venv needed)

```bash
# Run docflow commands directly without creating a venv
uv run --with /home/yoh/proj/docflow docflow --version
```

## Usage

### 1. Extract Comments from Word Documents

If you have `.docx` files with comments (e.g., from Google Drive):

```bash
# Copy the example script
cp /home/yoh/proj/docflow/examples/extract_comments_example.py .

# Run on a Word document
python extract_comments_example.py path/to/manuscript.docx

# Output: manuscript_comments.json with:
# - All comments with metadata (author, date, text)
# - Comment threading (replies)
# - Extracted citations (DOIs, arXiv IDs, PMIDs, URLs)
```

**Example output:**
```json
{
  "comments": [
    {
      "id": "1",
      "author": "John Doe",
      "date": "2024-01-15T10:30:00Z",
      "text": "See doi:10.1038/nature12345 for similar work",
      "parent_id": null,
      "citations": [
        {
          "type": "doi",
          "value": "10.1038/nature12345"
        }
      ]
    }
  ],
  "citations": [...]
}
```

### 2. Push Citations to Zotero

If you have Zotero set up for bibliography management:

```bash
# Set up Zotero credentials
export ZOTERO_API_KEY="your-api-key-here"

# Edit the example script to set your group ID
vim /home/yoh/proj/docflow/examples/push_to_zotero_example.py
# Change ZOTERO_GROUP_ID = "12345" to your actual group ID

# Copy and run
cp /home/yoh/proj/docflow/examples/push_to_zotero_example.py .
python push_to_zotero_example.py manuscript_comments.json

# This will:
# 1. Check which citations are new vs. already in Zotero
# 2. Fetch metadata from CrossRef for DOIs
# 3. Create Zotero items with proper metadata
# 4. Deduplicate (skip existing items)
```

### 3. Use as a Library (Python Code)

```python
from pathlib import Path
from docflow.extract.docx import extract_comments_from_docx
from docflow.extract.citations import extract_citations

# Extract comments from Word document
comments = extract_comments_from_docx(
    Path("manuscript.docx"),
    threading=True,           # Parse reply threads
    extract_citations_flag=True,  # Auto-detect citations
)

# Work with comments
for comment in comments:
    print(f"{comment.author}: {comment.text}")
    if comment.citations:
        print(f"  Citations: {[c.value for c in comment.citations]}")

# Or extract citations from any text
text = "See arXiv:2301.12345 and doi:10.1038/nature12345"
citations = extract_citations(text)
# Returns: [Citation(type=ARXIV, value="2301.12345"), ...]
```

## Configuration (Optional)

For projects with multiple collaborators and workflows, create `.docflow/config.yaml`:

```yaml
project:
  name: "DANDI Paper 2026"
  type: "paper-nature"  # Sets word count limits, etc.
  description: "Distributed Archive for Neurophysiology Data Integration"

zotero:
  mode: "group"
  group_id: "12345"
  collection_key: "ABCD1234"
  api_key_env: "ZOTERO_API_KEY"

extract:
  comments:
    sources:
      - "gdrive/*.docx"
    threading: true
    output_format: "json"

output:
  logs:
    level: "INFO"
    file: ".docflow/cache/docflow.log"
```

Then use with configuration:

```python
from docflow.config import load_config
from docflow.integrations.zotero import ZoteroClient

# Load configuration
config = load_config()

# Create Zotero client from config
client = ZoteroClient.from_config(config)
```

## Common Workflows

### Workflow 1: Extract citations from collaborative comments

```bash
# 1. Sync Word documents from Google Drive (manual or with rclone)
rclone sync gdrive:MyPaper/Documents ./gdrive/

# 2. Extract comments and citations
for file in gdrive/*.docx; do
    python extract_comments_example.py "$file"
done

# 3. Review the _comments.json files
cat gdrive/manuscript_comments.json | jq '.citations'

# 4. Push to Zotero
python push_to_zotero_example.py gdrive/manuscript_comments.json
```

### Workflow 2: Find all citations in comments

```python
from pathlib import Path
from docflow.extract.docx import extract_comments_from_docx

# Process all .docx files
all_citations = []
for docx_file in Path("gdrive").glob("*.docx"):
    comments = extract_comments_from_docx(docx_file)
    for comment in comments:
        all_citations.extend(comment.citations)

# Get unique DOIs
unique_dois = {c.value for c in all_citations if c.type.value == "doi"}
print(f"Found {len(unique_dois)} unique DOIs")
```

## Supported Citation Types

docflow automatically detects:

- **DOI**: `10.1038/nature12345`, `doi:10.1038/nature12345`
- **bioRxiv/medRxiv**: `10.1101/2024.01.15.123456` (with version normalization)
- **arXiv**: `arXiv:2301.12345`, `2301.12345`
- **PubMed**: `PMID:12345678`, `PMID 12345678`
- **URLs**: `https://example.com/paper`

## Troubleshooting

### Import errors

```bash
# Make sure docflow is installed
python -c "import docflow; print(docflow.__version__)"

# If not, reinstall
pip install -e /home/yoh/proj/docflow
```

### Zotero connection issues

```bash
# Verify API key is set
echo $ZOTERO_API_KEY

# Test connection
python -c "from pyzotero import zotero; z = zotero.Zotero('GROUP_ID', 'group', 'API_KEY'); print(z.items())"
```

### Word document not found

```bash
# Check file exists and is a valid .docx
file manuscript.docx
# Should show: "Microsoft Word 2007+"
```

## Next Steps

- See `examples/` directory for more usage examples
- Run tests: `cd /home/yoh/proj/docflow && pytest tests/`
- Read architecture: `.specify/specs/docflow-architecture-final.md`

## Getting Help

- Check logs: `.docflow/cache/docflow.log`
- Run tests to verify installation: `pytest /home/yoh/proj/docflow/tests/`
- Review examples: `/home/yoh/proj/docflow/examples/`
