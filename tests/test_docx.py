"""Tests for Word document comment extraction."""

import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from docflow.extract.citations import CitationType
from docflow.extract.docx import (
    Comment,
    extract_comments_from_docx,
    format_comments_as_json,
    format_relative_time,
    group_comments_by_thread,
)


def create_test_docx(comments_xml: str, document_xml: str | None = None) -> Path:
    """Create a test .docx file with given comments.xml content.

    Args:
        comments_xml: XML content for word/comments.xml
        document_xml: Optional XML content for word/document.xml

    Returns:
        Path to temporary .docx file
    """
    # Create temporary file
    temp_file = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
    temp_path = Path(temp_file.name)

    # Create ZIP archive (.docx is a ZIP file)
    with zipfile.ZipFile(temp_path, "w") as docx_zip:
        # Add comments.xml
        docx_zip.writestr("word/comments.xml", comments_xml)

        # Add document.xml if provided
        if document_xml:
            docx_zip.writestr("word/document.xml", document_xml)

        # Add minimal [Content_Types].xml to make it a valid .docx
        content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="xml" ContentType="application/xml"/>
</Types>"""
        docx_zip.writestr("[Content_Types].xml", content_types)

    return temp_path


@pytest.fixture
def simple_comments_xml() -> str:
    """Simple comments.xml with two comments."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="John Doe" w:date="2024-01-15T10:30:00Z">
    <w:p><w:r><w:t>This is the first comment.</w:t></w:r></w:p>
  </w:comment>
  <w:comment w:id="1" w:author="Jane Smith" w:date="2024-01-16T14:20:00Z">
    <w:p><w:r><w:t>Second comment with DOI: 10.1038/nature12345</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""


@pytest.fixture
def threaded_comments_xml() -> str:
    """Comments.xml for testing threading."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="Alice" w:date="2024-01-15T10:00:00Z">
    <w:p><w:r><w:t>Parent comment</w:t></w:r></w:p>
  </w:comment>
  <w:comment w:id="1" w:author="Bob" w:date="2024-01-15T11:00:00Z">
    <w:p><w:r><w:t>Reply to parent</w:t></w:r></w:p>
  </w:comment>
  <w:comment w:id="2" w:author="Charlie" w:date="2024-01-15T12:00:00Z">
    <w:p><w:r><w:t>Another reply</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""


@pytest.fixture
def threaded_document_xml() -> str:
    """Document.xml with comment threading structure."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:commentRangeStart w:id="0"/>
      <w:r><w:t>Some text</w:t></w:r>
      <w:commentRangeStart w:id="1"/>
      <w:r><w:t>Nested</w:t></w:r>
      <w:commentRangeEnd w:id="1"/>
      <w:commentRangeStart w:id="2"/>
      <w:r><w:t>Another nested</w:t></w:r>
      <w:commentRangeEnd w:id="2"/>
      <w:commentRangeEnd w:id="0"/>
    </w:p>
  </w:body>
</w:document>"""


def test_extract_simple_comments(simple_comments_xml: str) -> None:
    """Test extracting basic comments without threading."""
    docx_path = create_test_docx(simple_comments_xml)

    try:
        comments = extract_comments_from_docx(
            docx_path, threading=False, extract_citations_flag=False
        )

        assert len(comments) == 2
        assert comments[0].id == "0"
        assert comments[0].author == "John Doe"
        assert comments[0].text == "This is the first comment."
        assert comments[1].id == "1"
        assert comments[1].author == "Jane Smith"
    finally:
        docx_path.unlink()


def test_extract_comments_with_citations(simple_comments_xml: str) -> None:
    """Test extracting comments with citation detection."""
    docx_path = create_test_docx(simple_comments_xml)

    try:
        comments = extract_comments_from_docx(
            docx_path, threading=False, extract_citations_flag=True
        )

        # First comment has no citations
        assert len(comments[0].citations) == 0
        assert comments[0].has_citations is False

        # Second comment has a DOI
        assert len(comments[1].citations) == 1
        assert comments[1].citations[0].type == CitationType.DOI
        assert comments[1].citations[0].value == "10.1038/nature12345"
        assert comments[1].has_citations is True
    finally:
        docx_path.unlink()


def test_extract_comments_with_threading(
    threaded_comments_xml: str, threaded_document_xml: str
) -> None:
    """Test extracting comments with threading."""
    docx_path = create_test_docx(threaded_comments_xml, threaded_document_xml)

    try:
        comments = extract_comments_from_docx(
            docx_path, threading=True, extract_citations_flag=False
        )

        # Build comment lookup
        comment_lookup = {c.id: c for c in comments}

        # Comment 0 is the parent (no parent_id)
        assert comment_lookup["0"].parent_id is None

        # Comments 1 and 2 should be children of comment 0
        assert comment_lookup["1"].parent_id == "0"
        assert comment_lookup["2"].parent_id == "0"
    finally:
        docx_path.unlink()


def test_extract_no_comments() -> None:
    """Test extracting from document with no comments."""
    empty_comments = """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
</w:comments>"""

    docx_path = create_test_docx(empty_comments)

    try:
        comments = extract_comments_from_docx(docx_path, extract_citations_flag=False)
        assert len(comments) == 0
    finally:
        docx_path.unlink()


def test_extract_file_not_found() -> None:
    """Test that FileNotFoundError is raised for missing file."""
    with pytest.raises(FileNotFoundError, match="File not found"):
        extract_comments_from_docx(Path("/nonexistent/file.docx"))


def test_extract_invalid_extension() -> None:
    """Test that ValueError is raised for non-.docx file."""
    with tempfile.NamedTemporaryFile(suffix=".txt") as temp_file:
        with pytest.raises(ValueError, match="not a .docx"):
            extract_comments_from_docx(Path(temp_file.name))


def test_extract_invalid_zip() -> None:
    """Test that ValueError is raised for invalid .docx (bad ZIP)."""
    # Create a file that's not a valid ZIP
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as temp_file:
        temp_file.write(b"This is not a ZIP file")
        temp_path = Path(temp_file.name)

    try:
        with pytest.raises(ValueError, match="not a valid .docx"):
            extract_comments_from_docx(temp_path)
    finally:
        temp_path.unlink()


def test_comment_to_dict() -> None:
    """Test Comment.to_dict() serialization."""
    comment = Comment(
        id="0",
        author="Test Author",
        date="2024-01-15T10:00:00Z",
        text="Test comment",
        file="test.docx",
    )

    d = comment.to_dict()

    assert d["id"] == "0"
    assert d["author"] == "Test Author"
    assert d["date"] == "2024-01-15T10:00:00Z"
    assert d["text"] == "Test comment"
    assert d["file"] == "test.docx"
    assert d["parent_id"] is None
    assert d["citations"] == []


def test_group_comments_by_thread() -> None:
    """Test grouping comments by thread."""
    comments = [
        Comment(
            id="0",
            author="Alice",
            date="2024-01-15T10:00:00Z",
            text="Parent",
            file="test.docx",
        ),
        Comment(
            id="1",
            author="Bob",
            date="2024-01-15T11:00:00Z",
            text="Reply 1",
            file="test.docx",
            parent_id="0",
        ),
        Comment(
            id="2",
            author="Charlie",
            date="2024-01-15T12:00:00Z",
            text="Reply 2",
            file="test.docx",
            parent_id="0",
        ),
        Comment(
            id="3",
            author="Dave",
            date="2024-01-15T13:00:00Z",
            text="Standalone",
            file="test.docx",
        ),
    ]

    threads = group_comments_by_thread(comments)

    # Should have 2 top-level threads
    assert len(threads) == 2

    # Thread 0 should have 3 comments (parent + 2 replies)
    assert len(threads["0"]) == 3
    assert threads["0"][0].id == "0"

    # Thread 3 should have 1 comment (standalone)
    assert len(threads["3"]) == 1
    assert threads["3"][0].id == "3"


def test_format_comments_as_json(simple_comments_xml: str) -> None:
    """Test formatting comments as JSON."""
    docx_path = create_test_docx(simple_comments_xml)

    try:
        comments = extract_comments_from_docx(docx_path, extract_citations_flag=True)
        json_data = format_comments_as_json(comments)

        assert "comments" in json_data
        assert "citations" in json_data
        assert len(json_data["comments"]) == 2

        # Second comment has a citation
        assert len(json_data["citations"]) == 1
        citation = json_data["citations"][0]
        assert citation["type"] == "doi"
        assert "comment_metadata" in citation
        assert citation["comment_metadata"]["comment_id"] == "1"
    finally:
        docx_path.unlink()


def test_format_relative_time() -> None:
    """Test formatting relative time strings."""
    from datetime import datetime, timedelta, timezone

    # Recent times
    assert "just now" in format_relative_time(
        datetime.now(timezone.utc).isoformat()
    )

    # Minutes ago
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    result = format_relative_time(past.isoformat())
    assert "minute" in result

    # Hours ago
    past = datetime.now(timezone.utc) - timedelta(hours=3)
    result = format_relative_time(past.isoformat())
    assert "hour" in result

    # Days ago
    past = datetime.now(timezone.utc) - timedelta(days=5)
    result = format_relative_time(past.isoformat())
    assert "day" in result

    # Months ago
    past = datetime.now(timezone.utc) - timedelta(days=60)
    result = format_relative_time(past.isoformat())
    assert "month" in result

    # Years ago
    past = datetime.now(timezone.utc) - timedelta(days=400)
    result = format_relative_time(past.isoformat())
    assert "year" in result


def test_format_relative_time_empty() -> None:
    """Test formatting empty date string."""
    assert format_relative_time("") == "unknown time"


def test_format_relative_time_invalid() -> None:
    """Test formatting invalid date string."""
    result = format_relative_time("not a date")
    assert result == "not a date"


def test_extract_multiline_comment() -> None:
    """Test extracting comment with multiple paragraphs."""
    multiline_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="Test" w:date="2024-01-15T10:00:00Z">
    <w:p><w:r><w:t>First paragraph.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Second paragraph.</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""

    docx_path = create_test_docx(multiline_xml)

    try:
        comments = extract_comments_from_docx(docx_path, extract_citations_flag=False)

        assert len(comments) == 1
        # Both paragraphs should be concatenated
        assert "First paragraph" in comments[0].text
        assert "Second paragraph" in comments[0].text
    finally:
        docx_path.unlink()


def test_extract_comment_missing_author() -> None:
    """Test extracting comment without author attribute."""
    no_author_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:date="2024-01-15T10:00:00Z">
    <w:p><w:r><w:t>Comment without author</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""

    docx_path = create_test_docx(no_author_xml)

    try:
        comments = extract_comments_from_docx(docx_path, extract_citations_flag=False)

        assert len(comments) == 1
        assert comments[0].author == "Unknown"
    finally:
        docx_path.unlink()


@pytest.mark.ai_generated
def test_extract_comment_missing_date() -> None:
    """Test extracting comment without date attribute."""
    no_date_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="Test">
    <w:p><w:r><w:t>Comment without date</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""

    docx_path = create_test_docx(no_date_xml)

    try:
        comments = extract_comments_from_docx(docx_path, extract_citations_flag=False)

        assert len(comments) == 1
        assert comments[0].date == ""
    finally:
        docx_path.unlink()
