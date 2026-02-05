"""Word document comment extraction with threading support."""

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from docflow.extract.citations import Citation, extract_citations


@dataclass
class Comment:
    """Word document comment with metadata."""

    id: str
    author: str
    date: str
    text: str
    file: str
    parent_id: str | None = None
    citations: list[Citation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Returns:
            Dictionary representation
        """
        return {
            "id": self.id,
            "author": self.author,
            "date": self.date,
            "text": self.text,
            "file": self.file,
            "parent_id": self.parent_id,
            "citations": [c.to_dict() for c in self.citations],
        }

    @property
    def has_citations(self) -> bool:
        """Check if comment contains citations."""
        return len(self.citations) > 0


# Word XML namespace
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def extract_comments_from_docx(
    path: Path,
    threading: bool = True,
    extract_citations_flag: bool = True,
) -> list[Comment]:
    """Extract comments from Word document with optional threading.

    Args:
        path: Path to .docx file
        threading: Parse comment threading (nested replies)
        extract_citations_flag: Extract citations from comment text

    Returns:
        List of Comment objects with metadata

    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If file is not a valid .docx
    """
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if not path.suffix.lower() == ".docx":
        raise ValueError(f"File is not a .docx: {path}")

    comments = _extract_comments_xml(path)

    if threading:
        thread_map = _extract_threading_from_document_xml(path)
        _apply_threading(comments, thread_map)

    if extract_citations_flag:
        _extract_citations_from_comments(comments)

    return comments


def _extract_comments_xml(docx_path: Path) -> list[Comment]:
    """Extract comments from word/comments.xml.

    Args:
        docx_path: Path to .docx file

    Returns:
        List of Comment objects
    """
    comments: list[Comment] = []

    try:
        with zipfile.ZipFile(docx_path, "r") as docx_zip:
            # Check if comments.xml exists
            if "word/comments.xml" not in docx_zip.namelist():
                return comments

            # Read and parse comments.xml
            with docx_zip.open("word/comments.xml") as comments_xml:
                tree = ET.parse(comments_xml)
                root = tree.getroot()

                # Extract each comment
                for comment_elem in root.findall(".//w:comment", WORD_NS):
                    comment_id = comment_elem.get(
                        f"{{{WORD_NS['w']}}}id"
                    )
                    if not comment_id:
                        continue  # Skip comments without ID

                    author = comment_elem.get(
                        f"{{{WORD_NS['w']}}}author", "Unknown"
                    )
                    date = comment_elem.get(
                        f"{{{WORD_NS['w']}}}date", ""
                    )

                    # Extract text from comment paragraphs
                    text_parts = []
                    for text_elem in comment_elem.findall(".//w:t", WORD_NS):
                        if text_elem.text:
                            text_parts.append(text_elem.text)

                    comment_text = "".join(text_parts)

                    comments.append(
                        Comment(
                            id=comment_id,
                            author=author,
                            date=date,
                            text=comment_text,
                            file=docx_path.name,
                        )
                    )

    except zipfile.BadZipFile:
        raise ValueError(f"File is not a valid .docx (bad ZIP): {docx_path}")
    except ET.ParseError as e:
        raise ValueError(f"Failed to parse comments.xml: {e}")

    return comments


def _extract_threading_from_document_xml(docx_path: Path) -> dict[str, list[str]]:
    """Extract comment threading by analyzing comment range nesting in document.xml.

    Comment threading in Word is determined by the nesting of commentRangeStart/End
    markers in the document structure, not by attributes in comments.xml.

    Args:
        docx_path: Path to .docx file

    Returns:
        Dictionary mapping parent_comment_id to list of child_comment_ids
    """
    try:
        with zipfile.ZipFile(docx_path, "r") as docx_zip:
            # Check if document.xml exists
            if "word/document.xml" not in docx_zip.namelist():
                return {}

            with docx_zip.open("word/document.xml") as doc_xml:
                tree = ET.parse(doc_xml)
                root = tree.getroot()

                # Find all comment range markers
                comment_ranges: list[tuple[str, str]] = []
                for elem in root.iter():
                    if elem.tag == f"{{{WORD_NS['w']}}}commentRangeStart":
                        comment_id = elem.get(f"{{{WORD_NS['w']}}}id")
                        if comment_id:
                            comment_ranges.append(("start", comment_id))
                    elif elem.tag == f"{{{WORD_NS['w']}}}commentRangeEnd":
                        comment_id = elem.get(f"{{{WORD_NS['w']}}}id")
                        if comment_id:
                            comment_ranges.append(("end", comment_id))

                # Build threading map by analyzing nesting
                thread_map: dict[str, list[str]] = {}
                active_ranges: list[str] = []

                for marker_type, comment_id in comment_ranges:
                    if marker_type == "start":
                        # If there's an active parent range, this is a child
                        if active_ranges:
                            parent_id = active_ranges[-1]
                            if parent_id not in thread_map:
                                thread_map[parent_id] = []
                            thread_map[parent_id].append(comment_id)
                        active_ranges.append(comment_id)
                    elif marker_type == "end":
                        if comment_id in active_ranges:
                            active_ranges.remove(comment_id)

                return thread_map

    except Exception:
        # If threading extraction fails, return empty map (no threading)
        return {}


def _apply_threading(comments: list[Comment], thread_map: dict[str, list[str]]) -> None:
    """Apply threading information to comments.

    Args:
        comments: List of Comment objects to modify
        thread_map: Dictionary mapping parent_id to list of child_ids
    """
    # Build comment ID lookup
    comment_lookup = {c.id: c for c in comments}

    # Apply parent_id to child comments
    for parent_id, child_ids in thread_map.items():
        for child_id in child_ids:
            if child_id in comment_lookup:
                comment_lookup[child_id].parent_id = parent_id


def _extract_citations_from_comments(comments: list[Comment]) -> None:
    """Extract citations from comment text.

    Args:
        comments: List of Comment objects to modify (citations added in-place)
    """
    for comment in comments:
        citations = extract_citations(comment.text, extract_context=False)
        comment.citations = citations


def group_comments_by_thread(comments: list[Comment]) -> dict[str, list[Comment]]:
    """Group comments by threading (top-level comments with their replies).

    Args:
        comments: List of Comment objects

    Returns:
        Dictionary mapping top-level comment ID to list of all comments in that thread
    """
    threads: dict[str, list[Comment]] = {}

    # Build comment lookup
    comment_lookup = {c.id: c for c in comments}

    # Find top-level comments (no parent)
    for comment in comments:
        if comment.parent_id is None:
            threads[comment.id] = [comment]

    # Add child comments to their parent's thread
    for comment in comments:
        if comment.parent_id:
            # Find the top-level parent
            parent: Comment | None = comment
            while parent and parent.parent_id is not None:
                parent = comment_lookup.get(parent.parent_id)
                if parent is None:
                    break

            if parent and parent.id in threads:
                threads[parent.id].append(comment)

    return threads


def format_comments_as_json(comments: list[Comment]) -> dict[str, Any]:
    """Format comments as JSON-serializable dictionary.

    Args:
        comments: List of Comment objects

    Returns:
        Dictionary with comments and citations
    """
    # Extract all citations from all comments
    all_citations = []
    for comment in comments:
        for citation in comment.citations:
            citation_data = citation.to_dict()
            citation_data["comment_metadata"] = {
                "file": comment.file,
                "comment_id": comment.id,
                "author": comment.author,
                "date": comment.date,
            }
            all_citations.append(citation_data)

    return {
        "comments": [c.to_dict() for c in comments],
        "citations": all_citations,
    }


def format_relative_time(date_str: str) -> str:
    """Format date as relative time (e.g., '2 days ago').

    Args:
        date_str: ISO format date string

    Returns:
        Relative time string
    """
    if not date_str:
        return "unknown time"

    try:
        # Parse ISO format datetime
        comment_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        now = datetime.now(comment_date.tzinfo)
        delta = now - comment_date

        if delta.days > 365:
            years = delta.days // 365
            return f"{years} year{'s' if years > 1 else ''} ago"
        elif delta.days > 30:
            months = delta.days // 30
            return f"{months} month{'s' if months > 1 else ''} ago"
        elif delta.days > 0:
            return f"{delta.days} day{'s' if delta.days > 1 else ''} ago"
        elif delta.seconds > 3600:
            hours = delta.seconds // 3600
            return f"{hours} hour{'s' if hours > 1 else ''} ago"
        elif delta.seconds > 60:
            minutes = delta.seconds // 60
            return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
        else:
            return "just now"
    except (ValueError, AttributeError):
        return date_str
