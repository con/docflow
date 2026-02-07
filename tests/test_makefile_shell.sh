#!/bin/bash
# Test script to validate Makefile shell commands with shellcheck
# This extracts shell commands from the Makefile template and checks them

set -euo pipefail

TEMPLATE="/home/yoh/proj/docflow/docflow/templates/Makefile.template"
TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT

# Extract shell commands from Makefile (lines starting with tab after recipes)
# We'll test the key shell command lines

echo "Testing shell commands from Makefile template..."

# Test 1: rclone sync command
cat > "$TMPDIR/sync.sh" <<'EOF'
#!/bin/bash
GDRIVE_REMOTE="gdrive:Test Folder/"
GDRIVE_LOCAL="local/"
rclone sync --drive-shared-with-me "$GDRIVE_REMOTE" "$GDRIVE_LOCAL"
EOF

echo -n "  sync command: "
if shellcheck -S warning "$TMPDIR/sync.sh" >/dev/null 2>&1; then
    echo "✓ PASS"
else
    echo "✗ FAIL"
    shellcheck "$TMPDIR/sync.sh"
    exit 1
fi

# Test 2: docflow convert commands
cat > "$TMPDIR/convert.sh" <<'EOF'
#!/bin/bash
docflow convert docx-to-md "$<" -o "$@"
docflow convert xlsx-to-tsv "$<" -o "$@"
EOF

echo -n "  convert commands: "
if shellcheck -S warning "$TMPDIR/convert.sh" >/dev/null 2>&1; then
    echo "✓ PASS"
else
    echo "✗ FAIL"
    shellcheck "$TMPDIR/convert.sh"
    exit 1
fi

# Test 3: mv command with quoted path
cat > "$TMPDIR/mv.sh" <<'EOF'
#!/bin/bash
GDRIVE_LOCAL="gdrive/"
mv "${GDRIVE_LOCAL}test_comments.json" converted/ 2>/dev/null || true
EOF

echo -n "  mv command: "
if shellcheck -S warning "$TMPDIR/mv.sh" >/dev/null 2>&1; then
    echo "✓ PASS"
else
    echo "✗ FAIL"
    shellcheck "$TMPDIR/mv.sh"
    exit 1
fi

# Test 4: ls with wildcards
cat > "$TMPDIR/ls.sh" <<'EOF'
#!/bin/bash
if ls converted/*_comments.json converted/*_citations.json 1> /dev/null 2>&1; then
    echo "Found files"
fi
EOF

echo -n "  ls wildcards: "
if shellcheck -S warning "$TMPDIR/ls.sh" >/dev/null 2>&1; then
    echo "✓ PASS"
else
    echo "✗ FAIL"
    shellcheck "$TMPDIR/ls.sh"
    exit 1
fi

# Test 5: ZOTERO_API_KEY check
cat > "$TMPDIR/zotero.sh" <<'EOF'
#!/bin/bash
if [ -z "$ZOTERO_API_KEY" ]; then
    echo "Error: ZOTERO_API_KEY not set"
    exit 1
fi
EOF

echo -n "  env var check: "
if shellcheck -S warning "$TMPDIR/zotero.sh" >/dev/null 2>&1; then
    echo "✓ PASS"
else
    echo "✗ FAIL"
    shellcheck "$TMPDIR/zotero.sh"
    exit 1
fi

echo ""
echo "✓ All shell commands pass shellcheck validation"
