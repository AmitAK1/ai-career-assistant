import re
from pathlib import Path

import docx
import pytest
from docx.table import Table

from app.chunker import build_chunks

KB = Path(__file__).parents[2] / "About Alumnx AI Labs.docx"


@pytest.fixture(scope="module")
def chunks():
    return build_chunks(KB)


def find(chunks, ending):
    return next(c for c in chunks if c["source"].endswith(ending))


def test_no_text_is_lost(chunks):
    """Every word after the cover page must appear in some chunk."""
    words = lambda s: set(re.findall(r"\w+", s))
    kept = words(" ".join(c["source"] + " " + c["text"] for c in chunks))
    started, missing = False, set()
    for block in docx.Document(str(KB)).iter_inner_content():
        if isinstance(block, Table):
            text = " ".join(cell.text for row in block.rows for cell in row.cells)
        else:
            started = started or block.style.name == "Heading 1"
            text = block.text
        if started:
            missing |= words(text) - kept
    assert not missing


def test_fees_stay_with_their_plan(chunks):
    lines = find(chunks, "3. Our programs and curriculum")["text"].splitlines()
    assert any("(Standard)" in l and "₹20,060" in l for l in lines)
    assert any("Placement Support" in l and "₹25,000" in l for l in lines)
    assert any("Mentorship" in l and "₹1,25,000" in l for l in lines)


def test_curriculum_and_stories_are_split(chunks):
    assert sum("Curriculum, week by week > Week" in c["source"] for c in chunks) == 6
    assert sum("5.6 Success stories >" in c["source"] for c in chunks) == 10  # 9 people + overview


def test_chunk_sizes_and_ids(chunks):
    assert 35 <= len(chunks) <= 60
    assert all(c["text"].strip() and len(c["text"]) < 2400 for c in chunks)
    assert [c["id"] for c in chunks] == list(range(1, len(chunks) + 1))
