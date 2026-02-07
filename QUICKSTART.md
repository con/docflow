# Docflow Quick Start Guide

## Quick Setup for Automated Workflow

### 1. Initialize Your Project

```bash
cd /home/yoh/doc/papers.withothers/2026-dandi

# Initialize docflow with project settings
docflow init --name "DANDI Paper" \
  --gdrive-remote "gdrive:DANDI/" \
  --zotero-group-id "YOUR_GROUP_ID"

# This creates:
#   .docflow/config.yaml  - Project configuration
#   Makefile              - Automated workflow
```

### 2. Run Automated Workflow

```bash
# Run default workflow: sync, convert to markdown, extract comments
make

# Or run complete workflow including Zotero check
make all

# Individual targets:
make sync           # Sync from Google Drive
make md             # Convert .docx to .md
make tsv            # Convert .xlsx to .tsv
make comments       # Extract comments
make zotero-check   # Check citations (dry-run)
make zotero-push    # Push to Zotero
make clean          # Remove generated files
make help           # Show all targets
```

### 3. Set Up Zotero (Optional)

```bash
# Get API key from https://www.zotero.org/settings/keys
export ZOTERO_API_KEY="your-key-here"

# Add to your shell profile for persistence
echo 'export ZOTERO_API_KEY="your-key"' >> ~/.bashrc
```

## Installation

### Option 1: Using uv (recommended - no venv needed)

Run docflow commands directly from any directory:

```bash
# No installation needed - uv handles it automatically
uv run --with /home/yoh/proj/docflow docflow --version
uv run --with /home/yoh/proj/docflow docflow extract comments file.docx
```

### Option 2: Install in project venv

From your project directory (e.g., DANDI paper):

```bash
cd /home/yoh/doc/papers.withothers/2026-dandi

# Using uv
uv venv
source .venv/bin/activate
uv pip install -e /home/yoh/proj/docflow

# Or using pip
python -m venv .venv
source .venv/bin/activate
pip install -e /home/yoh/proj/docflow

# Then just use docflow directly
docflow --version
```

## Usage

### 1. Extract Comments from Word Documents

Extract comments and citations from `.docx` files (e.g., synced from Google Drive):

```bash
# Extract from a single file
docflow extract comments manuscript.docx

# Extract from multiple files
docflow extract comments gdrive/*.docx

# Quiet mode (no output except errors)
docflow extract comments --quiet manuscript.docx

# Disable threading if you don't need it
docflow extract comments --no-threading manuscript.docx

# Output: manuscript_comments.json with:
# - All comments with metadata (author, date, text)
# - Comment threading (nested replies)
# - Automatically extracted citations (DOIs, arXiv IDs, PMIDs, URLs)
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

Set up your Zotero credentials in `.docflow/config.yaml`:

```yaml
zotero:
  mode: "group"
  group_id: "12345"  # Your Zotero group ID
  collection_key: "ABCD1234"  # Optional: specific collection
  api_key_env: "ZOTERO_API_KEY"
```

Then use the CLI:

```bash
# Set API key
export ZOTERO_API_KEY="your-api-key-here"

# Check what would be added (dry-run)
docflow zotero check manuscript_comments.json

# Push citations to Zotero
docflow zotero push manuscript_comments.json

# Dry-run mode (preview without pushing)
docflow zotero push --dry-run manuscript_comments.json

# Push to specific collection
docflow zotero push --collection ABCD1234 manuscript_comments.json

# This automatically:
# 1. Checks which citations are new vs. already in Zotero
# 2. Fetches metadata from CrossRef for DOIs
# 3. Creates properly formatted Zotero items
# 4. Deduplicates (skips existing items)
```

### 3. Convert Documents (Word ↔ Markdown)

Convert between formats for easier text editing:

```bash
# Convert Word to Markdown for editing
docflow convert docx-to-md manuscript.docx
# Creates: manuscript.md

# Edit in your favorite text editor
vim manuscript.md

# Convert back to Word
docflow convert md-to-docx manuscript.md
# Creates: manuscript.docx

# Extract images while converting
docflow convert docx-to-md manuscript.docx --extract-media ./images

# Use a reference doc for styling when converting to Word
docflow convert md-to-docx manuscript.md --reference-doc template.docx
```

**Requires pandoc**: Install from https://pandoc.org/installing.html

```bash
# Install pandoc (Debian/Ubuntu)
sudo apt install pandoc

# Install pandoc (macOS)
brew install pandoc

# Install pandoc (conda)
conda install -c conda-forge pandoc
```

### 4. Process Spreadsheets

Convert Excel/Google Sheets to TSV/CSV and extract citations from columns:

```bash
# Convert spreadsheet to TSV with citation extraction
docflow convert xlsx-to-tsv data.xlsx
# Creates: converted/data.tsv
#          converted/data_citations.json

# Specify columns to scan for citations
docflow convert xlsx-to-tsv data.xlsx --citation-columns publication_url doi

# Convert to CSV instead of TSV
docflow convert xlsx-to-tsv data.xlsx --format csv

# Skip citation extraction
docflow convert xlsx-to-tsv data.xlsx --no-citations

# Extract citations only (no conversion)
docflow extract spreadsheet-citations data.xlsx
# Creates: converted/data_citations.json
```

**Automated workflow with Makefile:**
```bash
# 1. Initialize project with spreadsheet support
docflow init --name "My Dataset" \
  --gdrive-remote "gdrive:My Spreadsheets/"

# 2. Run automated workflow
make              # Sync, convert .xlsx to .tsv, extract citations
make tsv          # Just convert spreadsheets
make zotero-push  # Push all citations to Zotero
```

**Supported citation formats in spreadsheet cells:**
- DOI: `10.1038/nature12345` or `https://doi.org/10.1038/nature12345`
- arXiv: `arXiv:2301.12345`
- PubMed: `PMID:12345678`
- bioRxiv: `10.1101/2024.01.15.123456`
- URLs: `https://example.com/paper`

**Default citation columns:**
- `publication_url`
- `doi`
- `url`
- `pmid`
- `reference`

**Recommended for analysis:** Use [visidata](https://www.visidata.org/) to explore TSV files:
```bash
pip install visidata
vd converted/data.tsv
```

### 5. Use as a Library (Advanced/Optional)

For custom workflows, you can use docflow as a Python library:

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

# 2. Extract comments and citations from all .docx files
docflow extract comments gdrive/*.docx

# 3. Review the _comments.json files
cat gdrive/manuscript_comments.json | jq '.citations'

# 4. Check what would be added to Zotero
docflow zotero check gdrive/*_comments.json

# 5. Push to Zotero
docflow zotero push gdrive/*_comments.json
```

### Workflow 2: Edit Word documents in Markdown

```bash
# 1. Convert Word to Markdown for easier editing
docflow convert docx-to-md manuscript.docx

# 2. Edit the Markdown file
vim manuscript.md

# 3. Convert back to Word
docflow convert md-to-docx manuscript.md

# 4. (Optional) Use a reference document for consistent styling
docflow convert md-to-docx manuscript.md --reference-doc template.docx
```

### Workflow 3: Process spreadsheets with citations

```bash
# 1. Sync Google Sheets as .xlsx (using rclone)
rclone sync "gdrive:My Datasets/" ./gdrive/

# 2. Convert spreadsheets to TSV
docflow convert xlsx-to-tsv gdrive/*.xlsx

# 3. All outputs go to converted/ directory
ls converted/
# datasets.tsv
# datasets_citations.json

# 4. Analyze data with visidata
vd converted/datasets.tsv

# 5. Push citations to Zotero
docflow zotero push converted/*_citations.json
```

**Note:** Converted files go to `converted/` directory to keep `gdrive/` clean for syncing.

### Workflow 4: Find all citations in comments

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
