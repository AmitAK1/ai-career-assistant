import io
import zipfile
from datetime import date

import docx
import pytest
from reportlab.pdfgen import canvas

from app import llm, resume

LINES = ["Asha Test-Person", "asha.t@example.com | +91 98765 43210 | linkedin.com/in/asha-test",
         "Date of Birth: 01/02/2001", "Software Engineer, Example Corp, 2021 - 2024",
         "Built APIs in Python and FastAPI. Asha Test-Person led a team of 3.",
         "B.Tech Computer Science, 2017-2021, CGPA 8.5", "Skills: Python, FastAPI, React, SQL, Docker"]


def pdf(lines, pages=1):
    out = io.BytesIO()
    page = canvas.Canvas(out)
    for _ in range(pages):
        for i, line in enumerate(lines):
            page.drawString(50, 800 - 20 * i, line)
        page.showPage()
    page.save()
    return out.getvalue()


def word(lines, in_table=False):
    document, out = docx.Document(), io.BytesIO()
    if in_table:
        cells = document.add_table(rows=1, cols=2).rows[0].cells
        cells[0].text, cells[1].text = "\n".join(lines[:4]), "\n".join(lines[4:])
    else:
        for line in lines:
            document.add_paragraph(line)
    document.save(out)
    return out.getvalue()


@pytest.mark.parametrize("data", [pdf(LINES), word(LINES), word(LINES, in_table=True)])
def test_reads_pdf_and_word_and_removes_personal_details(data):
    text = resume.remove_personal_details(resume.extract_text(data))
    for private in ("Asha", "example.com", "98765", "linkedin", "01/02/2001"):
        assert private not in text
    for useful in ("Python", "2021 - 2024", "2017-2021", "8.5", "Example Corp", "Software Engineer"):
        assert useful in text


def test_a_job_title_on_top_is_not_mistaken_for_a_name():
    assert "Senior Data Analyst" in resume.remove_personal_details("Senior Data Analyst\nExcel")


def zip_with(name, content):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize("data, words", [
    (b"just text", "PDF or Word"),
    (b"\xd0\xcf\x11\xe0old", "old .doc"),
    (b"%PDF-1.4 broken", "could not open"),
    (b"PK broken", "could not open"),
    (zip_with("a.txt", "x"), "PDF or Word"),
    (zip_with("word/document.xml", b"0" * (resume.MAX_UNZIPPED + 1)), "too large when opened"),
    (pdf([]), "enough text"),
    (pdf(LINES, pages=11), "more than 10 pages"),
    (b"%PDF" + b"0" * resume.MAX_BYTES, "5 MB"),
])
def test_bad_files_get_a_clear_message(data, words):
    with pytest.raises(resume.ResumeError, match=words):
        resume.extract_text(data)


@pytest.mark.parametrize("periods, years", [
    ([("2024-07", "present")], 2.4),
    ([("2020", "2024")], 4),
    ([("2020-01", "2020-12"), ("2020-06", "2021-06")], 1.5),  # the overlap counts once
    ([("2023", "present")], 3.9),
    ([("last year", "present"), ("2024-05", "2023-01")], 0),   # unreadable dates are skipped
    ([], 0),
])
def test_experience_is_worked_out_from_the_dates(periods, years):
    periods = [resume.Period(start=start, end=end) for start, end in periods]
    assert resume.years_worked(periods, date(2026, 12, 30)) == years


def test_only_cleaned_text_reaches_the_model(monkeypatch):
    from types import SimpleNamespace as NS
    sent = []
    profile = resume.Profile(is_resume=True, headline="Engineer", years_experience=3, skills=["Python", "Python"],
                             education=[], experience=[], job_searches=["a", "b", "c"])
    monkeypatch.setattr(llm, "generate", lambda step, text, *_: sent.append(text) or NS(text=profile.model_dump_json()))
    built = resume.build_profile("\n".join(LINES), llm.CallContext())
    assert "Asha" not in sent[0] and "98765" not in sent[0]
    assert built.skills == ["Python"] and built.job_searches == ["a", "b"]
    profile.is_resume = False
    with pytest.raises(resume.ResumeError):
        resume.build_profile("\n".join(LINES), llm.CallContext())
