# Spreadsheet Workflow Development Plan

**Feature**: Support Google Sheets/Excel workflows with citation extraction from tabular data

**Date**: 2026-02-07
**Status**: Planning Phase
**Framework**: LAD (LLM-Assisted Development) 7-Phase Approach

## Executive Summary

Add support for collaborative spreadsheet workflows where:
- Spreadsheets are synced from Google Drive (e.g., "Priority datasets - Meta x Dartmouth")
- Converted to `.tsv` for version control and analysis
- Citations extracted from URL/DOI columns
- Integrated with visidata for interactive exploration
- Converted files stored in `converted/` directory (not `gdrive/`)

## Use Case

**Current Scenario:**
- Shared Google Sheets with dataset metadata
- Contains DOIs/URLs in columns (e.g., `publication_url`)
- Need to sync, convert, extract citations, and analyze

**Desired Workflow:**
```bash
# Initialize project
docflow init --name "Priority Datasets" \
  --gdrive-remote "gdrive:Priority datasets - Meta x Dartmouth"

# Run automated workflow
make              # sync + convert + extract

# Analyze with visidata
vd converted/Priority_datasets_Meta_x_Dartmouth.tsv
```

**File Structure:**
```
project/
├── .docflow/
│   ├── config.yaml
│   └── .visidatarc          # Custom shortcuts
├── gdrive/
│   └── Priority datasets - Meta x Dartmouth.xlsx  # Synced original
├── converted/
│   └── Priority_datasets_Meta_x_Dartmouth.tsv    # Converted
└── Makefile
```

## Architecture Changes

### 1. Configuration Schema Updates

**Location**: `docflow/config/schema.py`

Add new configuration sections:

```python
class SpreadsheetConfig(BaseModel):
    """Spreadsheet conversion configuration."""

    output_format: str = Field(
        default="tsv",
        description="Output format: tsv, csv, json"
    )
    citation_columns: list[str] = Field(
        default_factory=lambda: ["publication_url", "doi", "url"],
        description="Columns to scan for citations"
    )

    @field_validator("output_format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        if v not in ["tsv", "csv", "json"]:
            raise ValueError("format must be tsv, csv, or json")
        return v


class ConvertConfig(BaseModel):
    """Conversion settings."""

    output_dir: str = Field(
        default="converted/",
        description="Directory for converted files"
    )
    spreadsheets: SpreadsheetConfig = Field(
        default_factory=lambda: SpreadsheetConfig()
    )


class DocflowConfig(BaseModel):
    # ... existing fields ...
    convert: ConvertConfig = Field(
        default_factory=lambda: ConvertConfig()
    )
```

### 2. Spreadsheet Conversion Module

**Location**: `docflow/convert/spreadsheet.py`

**New Module** with functionality:

```python
@dataclass
class SpreadsheetData:
    """Spreadsheet data with metadata."""

    data: list[dict[str, Any]]  # Row data
    headers: list[str]
    source_file: str
    citations: list[Citation]  # Extracted from citation columns

    def to_tsv(self, output_path: Path) -> None:
        """Write to TSV format."""
        pass

    def to_csv(self, output_path: Path) -> None:
        """Write to CSV format."""
        pass

    def to_dict(self) -> dict[str, Any]:
        """Convert to JSON-serializable dict."""
        pass


def read_spreadsheet(path: Path) -> SpreadsheetData:
    """Read Excel/Google Sheets file.

    Supports: .xlsx, .xls, .ods
    Uses: openpyxl or pandas
    """
    pass


def extract_citations_from_spreadsheet(
    data: SpreadsheetData,
    citation_columns: list[str]
) -> list[Citation]:
    """Extract citations from specified columns."""
    pass


def convert_spreadsheet(
    input_path: Path,
    output_path: Path,
    output_format: str = "tsv",
    extract_citations_flag: bool = True,
    citation_columns: list[str] | None = None,
) -> SpreadsheetData:
    """Convert spreadsheet with citation extraction."""
    pass
```

### 3. CLI Commands

**Location**: `docflow/cli/main.py`

Add new commands:

```python
@convert.command(name="xlsx-to-tsv")
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path())
@click.option("--citation-columns", multiple=True)
@click.option("--no-citations", is_flag=True)
def xlsx_to_tsv(input_file, output, citation_columns, no_citations):
    """Convert Excel/Sheets to TSV with citation extraction.

    Examples:
        docflow convert xlsx-to-tsv data.xlsx
        docflow convert xlsx-to-tsv data.xlsx --citation-columns publication_url
        docflow convert xlsx-to-tsv data.xlsx -o output.tsv
    """
    pass


@extract.command(name="spreadsheet-citations")
@click.argument("files", nargs=-1, type=click.Path(exists=True))
@click.option("--columns", multiple=True)
def spreadsheet_citations(files, columns):
    """Extract citations from spreadsheet columns.

    Examples:
        docflow extract spreadsheet-citations data.xlsx
        docflow extract spreadsheet-citations data.xlsx --columns publication_url --columns doi
    """
    pass
```

### 4. Makefile Template Updates

**Location**: `docflow/templates/Makefile.template`

Add spreadsheet conversion targets:

```makefile
# Spreadsheet files
XLSX_FILES := $(wildcard {gdrive_local}*.xlsx)
TSV_FILES := $(patsubst {gdrive_local}%.xlsx,converted/%.tsv,$(XLSX_FILES))

# Ensure converted directory exists
converted:
	@mkdir -p converted

# Convert spreadsheets to TSV
tsv: converted $(TSV_FILES)

# Pattern rule for .xlsx to .tsv conversion
converted/%.tsv: {gdrive_local}%.xlsx
	@echo "Converting $< to $@..."
	docflow convert xlsx-to-tsv "$<" -o "$@"

# Update default and all targets
default: sync md tsv comments

all: sync md tsv comments zotero-check
```

### 5. Visidata Integration

**Location**: `docflow/templates/.visidatarc.template`

**New Template** for visidata configuration:

```python
# Docflow visidata configuration
# Custom keybindings for spreadsheet workflow

# Open original file (Google Sheets/Excel)
globalCommand('g^O', 'vd.push(openSource(sheet.options.docflow_original_path))', 'open original file')

# Export citations to Zotero
globalCommand('z', 'vd.execAsync("docflow extract spreadsheet-citations " + sheet.source)', 'extract citations')

# Reload from converted/
globalCommand('g^R', 'vd.reload()', 'reload from disk')

# Set theme
options.theme = 'light'
options.color_current_row = 'black on cyan'
```

### 6. Directory Structure Refactoring

**Changes to `docflow init`**:

Create directory structure:
```
.docflow/
  config.yaml
  .visidatarc      # If spreadsheet support enabled
gdrive/            # Synced originals (read-only)
converted/         # Generated files (.md, .tsv, etc.)
  .gitkeep
```

Update `.gitignore`:
```
gdrive/
.docflow/cache/
```

Keep `converted/` in git (for version control of conversions).

## Development Phases (LAD Framework)

### Phase 01: Context Gathering ✓

**Completed in this document**:
- Use case analysis
- Architecture design
- Configuration schema planning

**Additional Research Needed**:
- [ ] Review openpyxl vs pandas for Excel reading
- [ ] Check visidata plugin system
- [ ] Survey Google Sheets rclone sync behavior

### Phase 02: Design & Planning

**Tasks**:
1. **API Design**:
   - [ ] Define `SpreadsheetData` interface
   - [ ] Design citation column detection (regex patterns)
   - [ ] Plan error handling for malformed spreadsheets

2. **Configuration**:
   - [ ] Schema validation for citation_columns
   - [ ] Default column names (publication_url, doi, url, pmid)
   - [ ] Output format preferences

3. **Integration Points**:
   - [ ] How to merge with existing convert module
   - [ ] Zotero push from spreadsheet citations
   - [ ] Makefile pattern rules

**Dependencies**:
- New: `openpyxl` or `pandas` (for Excel reading)
- Optional: `visidata` (user installs separately)

**Deliverables**:
- API specification document
- Configuration examples
- Integration test plan

### Phase 03: Implementation

**Module 1: Spreadsheet Reader** (2-3 hours)

Files to create:
- `docflow/convert/__init__.py`
- `docflow/convert/spreadsheet.py`

Implementation order:
1. `read_spreadsheet()` - Basic Excel/xlsx reading
2. `SpreadsheetData` class with to_tsv(), to_csv()
3. Unit tests with sample .xlsx files

**Module 2: Citation Extraction** (2 hours)

Extend existing citation detection:
1. `extract_citations_from_spreadsheet()` - Scan columns
2. Handle URLs, DOIs, PMIDs in cells
3. Associate citations with row numbers
4. Unit tests

**Module 3: CLI Commands** (1-2 hours)

Add to `docflow/cli/main.py`:
1. `convert xlsx-to-tsv` command
2. `extract spreadsheet-citations` command
3. Integration with config system
4. CLI tests

**Module 4: Makefile Integration** (1 hour)

Update templates:
1. Add pattern rules for .xlsx → .tsv
2. Add `tsv` target
3. Update `default` and `all` targets
4. Add `converted/` directory creation

**Module 5: Visidata Configuration** (1 hour)

Create template:
1. `.visidatarc.template` with custom bindings
2. Optional installation during `docflow init`
3. Documentation

### Phase 04: Test Quality (PDCA Cycles)

**Test Suite Structure**:

```
tests/
├── test_convert_spreadsheet.py   # New: 15-20 tests
├── test_cli_convert.py            # Extend: xlsx-to-tsv tests
├── test_init_spreadsheet.py       # New: init with spreadsheet support
└── fixtures/
    └── spreadsheets/
        ├── simple.xlsx            # Basic test file
        ├── with_citations.xlsx    # Contains DOIs/URLs
        ├── multi_sheet.xlsx       # Multiple sheets
        └── malformed.xlsx         # Error handling
```

**Test Coverage Goals**:
- Spreadsheet reading: >95%
- Citation extraction: >95%
- CLI commands: >90%
- Overall: Maintain >85%

**Test Data Creation**:
```python
# Use openpyxl to create test fixtures
def create_test_spreadsheet(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.append(["title", "publication_url", "notes"])
    ws.append([
        "DANDI Archive",
        "https://doi.org/10.1038/s41597-022-01896-6",
        "Primary paper"
    ])
    wb.save(path)
```

**PDCA Iterations**:

**Iteration 1**: Basic conversion
- Plan: Read .xlsx, write .tsv
- Do: Implement, test with simple.xlsx
- Check: Does it preserve data? Handle Unicode?
- Act: Fix encoding issues, add error handling

**Iteration 2**: Citation extraction
- Plan: Scan configured columns for DOIs/URLs
- Do: Implement regex matching per column
- Check: Does it find all citations? False positives?
- Act: Refine regex, add validation

**Iteration 3**: Makefile integration
- Plan: Generate working Makefile with tsv target
- Do: Update template, test with docflow init
- Check: Does make tsv work? Pattern rules correct?
- Act: Fix path handling, test on real project

### Phase 05: Integration

**Integration with Existing Features**:

1. **Config System**:
   - Add ConvertConfig to schema
   - Validate in loader
   - Test with existing configs

2. **Extract Pipeline**:
   - Spreadsheet citations → same format as docx citations
   - Compatible with `docflow zotero push`
   - Test end-to-end workflow

3. **Makefile Generation**:
   - Backward compatible with existing projects
   - Auto-detect spreadsheet files
   - Test with mixed content (docx + xlsx)

4. **Documentation**:
   - Update QUICKSTART.md with spreadsheet example
   - Add to README.md
   - Update CLI help text

### Phase 06: Documentation

**User Documentation**:

1. **QUICKSTART.md** - Add section:
   ```markdown
   ## Working with Spreadsheets

   ### Convert Google Sheets to TSV

   ### Extract Citations from Columns

   ### Analyze with Visidata
   ```

2. **README.md** - Update features list:
   - Spreadsheet conversion (.xlsx/.ods → .tsv/.csv)
   - Citation extraction from tabular data
   - Visidata integration

3. **Example Workflow**:
   ```bash
   # In examples/spreadsheet_workflow.md
   ```

**Developer Documentation**:

1. **API Documentation**:
   - `docflow/convert/spreadsheet.py` docstrings
   - Usage examples in module header

2. **Architecture Decision Record**:
   - Why TSV over CSV (better for version control)
   - Why `converted/` directory (separate concerns)
   - Why visidata (industry standard for terminal data analysis)

### Phase 07: Validation

**Validation Criteria**:

1. **Functional Requirements**:
   - [ ] Can sync Google Sheets via rclone
   - [ ] Can convert .xlsx → .tsv
   - [ ] Extracts citations from specified columns
   - [ ] Stores converted files in `converted/`
   - [ ] Makefile automates workflow
   - [ ] Visidata config works (optional)

2. **Quality Requirements**:
   - [ ] >85% test coverage maintained
   - [ ] All tests pass (110 existing + ~20 new)
   - [ ] Type checking passes (mypy)
   - [ ] Linting passes (ruff)

3. **Integration Requirements**:
   - [ ] Works with existing docx workflow
   - [ ] Compatible with existing Makefiles
   - [ ] Config backward compatible
   - [ ] No breaking changes

**Acceptance Test**:

Create real-world test case in `docflow-testcases/`:

```bash
# Setup
cd /home/yoh/proj/docflow
mkdir -p docflow-testcases/priority-datasets
cd docflow-testcases/priority-datasets

# Initialize
docflow init --name "Priority Datasets" \
  --gdrive-remote "gdrive:Priority datasets - Meta x Dartmouth"

# Run workflow
make

# Verify outputs
ls converted/*.tsv
cat converted/*_citations.json
vd converted/*.tsv

# Clean up for next test
make clean
```

## Testing Plan

### Test Environment Setup

**Directory Structure**:
```bash
docflow/
├── docflow-testcases/          # Git ignored
│   ├── priority-datasets/
│   │   ├── .docflow/
│   │   ├── gdrive/
│   │   ├── converted/
│   │   └── Makefile
│   └── mixed-content/          # Test docx + xlsx together
└── .gitignore                  # Add docflow-testcases/
```

**Update .gitignore**:
```
docflow-testcases/
```

### Unit Tests

**File**: `tests/test_convert_spreadsheet.py`

```python
def test_read_simple_xlsx()
def test_read_multiple_sheets()
def test_convert_to_tsv()
def test_convert_to_csv()
def test_extract_citations_from_column()
def test_extract_citations_multiple_columns()
def test_citation_column_detection()
def test_handle_empty_cells()
def test_handle_malformed_urls()
def test_preserve_unicode()
def test_large_spreadsheet_performance()
```

### Integration Tests

**File**: `tests/test_init_spreadsheet.py`

```python
def test_init_with_spreadsheet_config()
def test_generated_makefile_has_tsv_target()
def test_makefile_converts_xlsx()
def test_visidata_config_generation()
```

### End-to-End Test

**File**: `tests/test_e2e_spreadsheet_workflow.py`

```python
@pytest.mark.e2e
def test_complete_spreadsheet_workflow(tmp_path):
    """Test: init → make → extract → push to Zotero."""
    # 1. Create test spreadsheet
    # 2. Run docflow init
    # 3. Run make tsv
    # 4. Run make comments (should also process spreadsheets)
    # 5. Verify converted/ output
    # 6. Verify citations extracted
```

### Manual Test Cases

**Test Case 1: Priority Datasets Spreadsheet**

Setup:
```bash
cd docflow-testcases/priority-datasets
docflow init --name "Priority Datasets" \
  --gdrive-remote "gdrive:Priority datasets - Meta x Dartmouth"
```

Manual steps:
1. Copy test .xlsx to gdrive/
2. Run `make tsv`
3. Verify converted/*.tsv created
4. Run `vd converted/*.tsv`
5. Check citations in publication_url column
6. Run `make zotero-check`

Expected results:
- TSV file in converted/
- Citations extracted from publication_url
- Visidata opens file correctly
- Zotero check shows new citations

**Test Case 2: Mixed Content (docx + xlsx)**

Setup:
```bash
cd docflow-testcases/mixed-content
docflow init --name "Mixed Project"
```

Manual steps:
1. Copy test .docx and .xlsx to gdrive/
2. Run `make`
3. Verify both md and tsv in converted/
4. Verify citations from both sources

Expected results:
- Both file types processed
- Citations combined
- No conflicts in Makefile

## Future Enhancements (TODO)

### 1. Article Provisioning (Not in current scope)

**Feature**: Download articles referenced in spreadsheets

**Design**:
```bash
# Future command
docflow provision articles \
  --from converted/datasets.tsv \
  --column publication_url \
  --output articles/

# Would create:
articles/
  10.1038_s41597-022-01896-6.pdf
  arxiv_2301.12345.pdf
```

**Implementation**: Separate feature, requires:
- PDF download from DOI (sci-hub alternative)
- arXiv PDF fetching
- Open access detection
- File naming conventions

**Priority**: Low (manual download easier for now)

### 2. Automatic Column Detection

**Feature**: Auto-detect citation columns without config

```python
def detect_citation_columns(headers: list[str]) -> list[str]:
    """Auto-detect likely citation columns."""
    citation_keywords = ["url", "doi", "pmid", "publication", "paper", "reference"]
    # Fuzzy match headers
```

### 3. Google Sheets Direct API

**Feature**: Read Google Sheets via API (no rclone needed)

Advantages:
- No rclone dependency
- Can read shared sheets directly
- Real-time updates

Disadvantages:
- Requires OAuth setup
- More complex authentication

**Priority**: Medium (rclone works fine for now)

### 4. Spreadsheet Diffing

**Feature**: Track changes in spreadsheets over time

```bash
docflow diff converted/data_v1.tsv converted/data_v2.tsv
```

## Dependencies

**New Python Dependencies**:
- `openpyxl>=3.0` - Excel file reading/writing
- Alternative: `pandas>=2.0` (heavier but more features)

**Update pyproject.toml**:
```toml
dependencies = [
    # ... existing ...
    "openpyxl>=3.0",
]

[project.optional-dependencies]
analysis = [
    "pandas>=2.0",
    "visidata>=3.0",  # Optional user install
]
```

**External Tools**:
- `visidata` - User installs separately
- `rclone` - Already required for gdrive sync

## Success Metrics

**Coverage**:
- Unit tests: 20+ new tests
- Integration tests: 5+ tests
- Overall coverage: Maintain >85%

**Functionality**:
- Converts .xlsx/.ods to .tsv
- Extracts citations from configured columns
- Stores in `converted/` directory
- Makefile automation works
- Visidata integration functional

**Quality**:
- All existing tests still pass
- No regressions in docx workflow
- Type checking passes
- Documentation complete

## Timeline Estimate

**Phase 01-02** (Planning): ✓ Complete
**Phase 03** (Implementation): 8-10 hours
**Phase 04** (Testing): 4-6 hours
**Phase 05** (Integration): 2-3 hours
**Phase 06** (Documentation): 2 hours
**Phase 07** (Validation): 1-2 hours

**Total**: 17-23 hours of focused development

## Risk Assessment

**Low Risk**:
- Spreadsheet reading (openpyxl is mature)
- TSV conversion (simple format)
- Citation extraction (reuse existing patterns)

**Medium Risk**:
- Visidata integration (less common tool)
- Makefile pattern rules (need careful testing)
- Multi-format support (.xlsx, .ods, .csv)

**Mitigation**:
- Start with .xlsx only (most common)
- Make visidata optional
- Extensive testing with real files
- Clear error messages

## Approval Checklist

Before starting implementation:
- [ ] User approves overall architecture
- [ ] Directory structure (`converted/`) accepted
- [ ] Visidata integration desired
- [ ] Test plan adequate
- [ ] Timeline reasonable

## References

- Original grant Makefile: `/home/yoh/doc/grants/2026-shirazi-annotate-r01/Makefile`
- LAD Framework: Migration plan phases
- Existing docx workflow: `docflow/extract/docx.py`
- Citation extraction: `docflow/extract/citations.py`
