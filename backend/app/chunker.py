"""Split the Knowledge Base .docx into chunks, following its own headings.

Rules: tables are never cut (except the curriculum, one chunk per week),
success stories become one chunk per person, tiny sections join the previous one.

Run from backend/:  python -m app.chunker "../About Alumnx AI Labs.docx" data/kb_chunks.json
"""
import json
import re
import sys
from pathlib import Path

import docx
from docx.table import Table

MIN_CHARS = 240  # about 60 tokens; smaller sections join the previous chunk
CURRICULUM = "Curriculum, week by week"
STORIES = "5.6  Success stories"


def table_lines(table: Table) -> list[str]:
    """One line per row, cells separated by ' | '."""
    return [
        " | ".join(" ".join(cell.text.split()) for cell in row.cells)
        for row in table.rows
    ]


def read_sections(path) -> list[dict]:
    """Group the document into sections: heading path plus its blocks."""
    sections, headings = [], {}
    for block in docx.Document(str(path)).iter_inner_content():
        if isinstance(block, Table):
            if sections:
                sections[-1]["blocks"].append(table_lines(block))
            continue
        text = block.text.strip()
        if not text:
            continue
        match = re.fullmatch(r"Heading (\d)", block.style.name)
        if match:
            level = int(match.group(1))
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = text
            sections.append({"path": list(headings.values()), "blocks": []})
        elif sections:  # text before the first heading is the cover page
            sections[-1]["blocks"].append(text)
    return sections


def plain(blocks) -> str:
    return "\n".join("\n".join(b) if isinstance(b, list) else b for b in blocks)


def split_curriculum(section) -> list[tuple[str, str]]:
    table = next(b for b in section["blocks"] if isinstance(b, list))
    header, *weeks = table
    rest = [b for b in section["blocks"] if b is not table]
    themes = [" | ".join(week.split(" | ")[:2]) for week in weeks]
    parts = [("Overview of all weeks", plain([themes, *rest]))]
    parts += [(week.split(" | ")[0], f"{header}\n{week}") for week in weeks]
    return parts


def split_stories(section) -> list[tuple[str, str]]:
    """A story is a name line followed by a quote line."""
    blocks, people, other, i = section["blocks"], [], [], 0
    while i < len(blocks):
        quote = blocks[i + 1] if i + 1 < len(blocks) else None
        if isinstance(blocks[i], str) and isinstance(quote, str) and quote.startswith("“"):
            people.append((blocks[i], quote))
            i += 2
        else:
            other.append(blocks[i])
            i += 1
    names = "All success stories: " + "; ".join(name for name, _ in people)
    parts = [("Overview of all stories", plain([names, *other]))]
    parts += [(re.split(r"\s{2,}", name)[0], f"{name}\n{quote}") for name, quote in people]
    return parts


def build_chunks(path) -> list[dict]:
    chunks = []

    def add(path_, text):
        chunks.append({"path": path_, "text": text})

    for section in read_sections(path):
        title, text = section["path"][-1], plain(section["blocks"])
        if title == CURRICULUM:
            for name, part in split_curriculum(section):
                add(section["path"] + [name], part)
        elif title == STORIES:
            for name, part in split_stories(section):
                add(section["path"] + [name], part)
        elif len(text) < MIN_CHARS and chunks and chunks[-1]["path"][0] == section["path"][0]:
            chunks[-1]["text"] += f"\n{title}\n{text}"
        elif text:
            add(section["path"], text)

    return [
        {
            "id": number,
            "source": " > ".join(re.sub(r"\s+", " ", p) for p in chunk["path"]),
            "text": chunk["text"],
        }
        for number, chunk in enumerate(chunks, 1)
    ]


if __name__ == "__main__":
    result = build_chunks(sys.argv[1])
    Path(sys.argv[2]).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    sizes = [len(c["text"]) // 4 for c in result]
    print(f"{len(result)} chunks, about {sum(sizes)} tokens, largest about {max(sizes)}")
