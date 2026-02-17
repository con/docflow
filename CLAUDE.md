# Claude Instructions for docflow

## File Organization

Keep the project root clean. Only standard top-level files belong there:
`README.md`, `pyproject.toml`, `Makefile`, `CLAUDE.md`, `.gitignore`, `tox.ini`, etc.

### Scripts → `code/`

Any helper or utility scripts go under `code/`, not the root:

```
# ❌ WRONG
check-for-edits.sh
force-sync.sh

# ✅ CORRECT
code/check-for-edits.sh
code/force-sync.sh
```

### Documentation → `docs/`

Any documentation beyond `README.md` goes under `docs/`:

```
# ❌ WRONG
SNAKEMAKE.md
SYNC-SAFETY.md
REMOTE-SYNC.md

# ✅ CORRECT
docs/snakemake.md
docs/sync-safety.md
docs/remote-sync.md
```

This also applies to files generated **for users deploying docflow** — e.g. when
`docflow init` creates files in a user's project, scripts go under `code/` and
extra docs go under `docs/` in that project too.

### Internal specs/plans → `.specify/specs/`

Architectural decisions, implementation plans, and session notes stay in
`.specify/specs/` (already established convention for this project).

### Summary

| File type | Location |
|-----------|----------|
| Shell/utility scripts | `code/` |
| Extra documentation | `docs/` |
| Internal specs/plans | `.specify/specs/` |
| Top-level config/meta | root only |
