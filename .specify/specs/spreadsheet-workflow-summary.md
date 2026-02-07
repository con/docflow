# Spreadsheet Workflow - Quick Reference

**Status**: Planning Complete, Ready for Implementation
**Estimated Effort**: 17-23 hours
**Priority**: High (active use case)

## What This Adds

### User-Facing Features

1. **Spreadsheet Conversion**:
   ```bash
   docflow convert xlsx-to-tsv spreadsheet.xlsx
   # Creates: converted/spreadsheet.tsv
   ```

2. **Citation Extraction from Columns**:
   ```bash
   docflow extract spreadsheet-citations data.xlsx --columns publication_url
   # Scans publication_url column for DOIs/URLs
   ```

3. **Automated Makefile Workflow**:
   ```makefile
   make tsv          # Convert all .xlsx to .tsv
   make              # sync + md + tsv + comments
   ```

4. **Visidata Integration** (optional):
   - Custom `.visidatarc` with shortcuts
   - Open original file: `g^O`
   - Extract citations: `z`

### File Organization Change

**Before**: Mixed storage
```
gdrive/
  manuscript.docx
  manuscript.md        # Converted - clutters gdrive/
  manuscript_comments.json
```

**After**: Clean separation
```
gdrive/               # Synced originals only (read-only)
  manuscript.docx
  data.xlsx
converted/            # All generated files
  manuscript.md
  manuscript_comments.json
  data.tsv
  data_citations.json
```

## Implementation Checklist

### Core Modules

- [ ] `docflow/convert/__init__.py` - Module init
- [ ] `docflow/convert/spreadsheet.py` - Main implementation
  - [ ] `SpreadsheetData` class
  - [ ] `read_spreadsheet()` function
  - [ ] `convert_spreadsheet()` function
  - [ ] `extract_citations_from_spreadsheet()` function

### Configuration

- [ ] Update `docflow/config/schema.py`:
  - [ ] Add `SpreadsheetConfig` class
  - [ ] Add `ConvertConfig` class
  - [ ] Add to `DocflowConfig`

### CLI Commands

- [ ] `docflow convert xlsx-to-tsv`
- [ ] `docflow extract spreadsheet-citations`
- [ ] Update help text

### Makefile Template

- [ ] Add `tsv` target
- [ ] Add pattern rule: `%.tsv: %.xlsx`
- [ ] Update `default` and `all` targets
- [ ] Create `converted/` directory

### Templates

- [ ] `docflow/templates/.visidatarc.template` - Visidata config

### Tests

- [ ] `tests/test_convert_spreadsheet.py` (15-20 tests)
- [ ] `tests/test_cli_convert.py` (extend)
- [ ] `tests/test_init_spreadsheet.py` (5+ tests)
- [ ] Create test fixtures in `tests/fixtures/spreadsheets/`

### Documentation

- [ ] Update `QUICKSTART.md` - Add spreadsheet section
- [ ] Update `README.md` - Add to features
- [ ] Update CLI help text
- [ ] Create `examples/spreadsheet_workflow.md`

### Testing Infrastructure

- [ ] Create `docflow-testcases/` directory
- [ ] Add to `.gitignore`
- [ ] Create test case: `docflow-testcases/priority-datasets/`
- [ ] Manual test with real Google Sheets file

## Dependencies to Add

```toml
# pyproject.toml
dependencies = [
    # ... existing ...
    "openpyxl>=3.0",
]
```

## Key Design Decisions

1. **TSV over CSV**: Better for version control (no quoting issues)
2. **`converted/` directory**: Separate synced originals from generated files
3. **openpyxl over pandas**: Lighter weight, sufficient for our needs
4. **Pattern rules in Makefile**: Automatic conversion, no manual file listing

## Breaking Changes

**None** - This is purely additive:
- Existing projects continue to work
- New `converted/` directory is opt-in
- Backward compatible Makefile generation

## Migration Path for Existing Projects

Projects with converted files in `gdrive/`:

```bash
# Optional: Move existing converted files
mkdir converted
mv gdrive/*.md converted/
mv gdrive/*_comments.json converted/

# Update config if needed
# No code changes required
```

## Test Case Scenarios

### Scenario 1: Google Sheets with Citations

**Input**: `Priority datasets - Meta x Dartmouth.xlsx`
- Columns: title, publication_url, notes
- Contains DOIs and URLs in publication_url

**Expected**:
- Converts to `converted/Priority_datasets_Meta_x_Dartmouth.tsv`
- Extracts citations from publication_url column
- Creates `converted/Priority_datasets_Meta_x_Dartmouth_citations.json`

### Scenario 2: Mixed Content Project

**Input**:
- `gdrive/manuscript.docx`
- `gdrive/data.xlsx`

**Expected**:
- `make` runs both md and tsv conversions
- `converted/manuscript.md`
- `converted/data.tsv`
- Both comment and spreadsheet citations combined

### Scenario 3: Multiple Sheets in One File

**Input**: `analysis.xlsx` with sheets: "datasets", "papers", "notes"

**Expected**:
- Converts all sheets to separate TSV files
- Or: Converts active sheet only (configuration option)

## Future Enhancements (Not Now)

1. **Article Provisioning**: Download PDFs from DOIs
   ```bash
   # Future command
   docflow provision articles --from data.tsv --column publication_url
   ```

2. **Auto-detect Citation Columns**: Fuzzy match column headers

3. **Google Sheets API**: Direct access without rclone

4. **Spreadsheet Diffing**: Track changes over time

## Success Criteria

- [ ] Can convert .xlsx to .tsv
- [ ] Citations extracted from specified columns
- [ ] Files stored in `converted/` directory
- [ ] Makefile automation works
- [ ] All 110+ tests still pass
- [ ] >85% test coverage maintained
- [ ] Visidata config works (optional)
- [ ] Real-world test case passes

## Next Steps

1. **Review this plan** - User approval of architecture
2. **Start Phase 03** - Implementation
3. **Create test fixtures** - Sample .xlsx files
4. **Implement core module** - `spreadsheet.py`
5. **Add CLI commands** - `xlsx-to-tsv`
6. **Update Makefile** - Pattern rules
7. **Write tests** - Unit + integration
8. **Test real-world** - Priority datasets spreadsheet
9. **Document** - Update guides
10. **Commit** - Following LAD framework
