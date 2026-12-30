import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import pytest

from app import jobs

# Copied from a real reply on 30 Dec 2026, with one repeated and one unusual entry added.
REPLY = """Here are jobs matching "AI Engineer":

1. **AI Engineer Co-op (Spring 2027)**
   Mode: office | Location: San Francisco, United States | India | Experience: Fresher
   Apply: https://alumnx.com/jobs/cb42a442

2. **Founding AI Engineer**
   Mode: office | Location: San Francisco, United States | Experience: 3+ yrs
   Apply: https://alumnx.com/jobs/312f2425

3. **Founding AI Engineer**
   Mode: office | Location: San Francisco, United States | Experience: 3+ yrs
   Apply: https://alumnx.com/jobs/312f2425

4. **No details**
   Apply: https://alumnx.com/jobs/00000000"""


def test_jobs_are_parsed_without_duplicates():
    found = jobs.parse_jobs(REPLY)
    assert [j["link"][-8:] for j in found] == ["cb42a442", "312f2425", "00000000"]
    assert found[0] == {"title": "AI Engineer Co-op (Spring 2027)", "mode": "office",
                        "location": "San Francisco, United States | India",
                        "experience": "Fresher", "link": "https://alumnx.com/jobs/cb42a442"}


def test_resume_search_format_has_company_and_skills():
    found = jobs.parse_jobs("""Here are jobs matching your resume's skills and experience:

1. **AI Automation Engineer** at DataBeat
   Experience: 0-3 yrs | Location: Hyderabad, India | India | India | Skills: Python, SQL, LangChain
   Apply: https://alumnx.com/jobs/7896e8d9""")
    assert found == [{"title": "AI Automation Engineer", "company": "DataBeat", "experience": "0-3 yrs",
                      "location": "Hyderabad, India | India", "skills": ["Python", "SQL", "LangChain"],
                      "link": "https://alumnx.com/jobs/7896e8d9"}]


def test_no_results_and_unreadable_results(monkeypatch):
    monkeypatch.setattr(jobs, "call_tool", lambda *_: 'No active jobs found matching "x".')
    assert jobs.by_keyword("x") == []
    monkeypatch.setattr(jobs, "call_tool", lambda *_: "New layout Apply: https://alumnx.com/jobs/1")
    with pytest.raises(jobs.JobsError):
        jobs.by_keyword("x")


@pytest.mark.parametrize("name", ["post_job", "match_jobs", "get_recent_jobs", "get_alumni_jobs"])
def test_other_mcp_tools_are_refused_before_connecting(name, monkeypatch):
    monkeypatch.setattr(jobs, "Client", lambda *_: pytest.fail("must not connect"))
    with pytest.raises(PermissionError):
        jobs.call_tool(name, {})


def test_connection_errors_do_not_reveal_the_link(monkeypatch, caplog):
    def fail(url):
        raise RuntimeError(f"cannot reach {url}")
    monkeypatch.setattr(jobs.config, "MCP_URL", "https://example.test/mcp/SECRET")
    monkeypatch.setattr(jobs, "Client", fail)
    monkeypatch.setattr(jobs.time, "sleep", lambda _: None)
    with pytest.raises(jobs.JobsError) as caught:
        jobs.call_tool("search_jobs_by_keyword", {"keyword": "x"})
    assert "SECRET" not in str(caught.value) and caught.value.__suppress_context__
    assert "RuntimeError" in caplog.text and "SECRET" not in caplog.text


class FakePortal:
    """Rejects the first calls, and records how many run at the same time."""
    def __init__(self, rejections=0):
        self.rejections, self.active, self.most, self.lock = rejections, 0, 0, threading.Lock()

    def __call__(self, url):
        return self

    async def __aenter__(self):
        with self.lock:
            if self.rejections:
                self.rejections -= 1
                raise ConnectionError
            self.active += 1
            self.most = max(self.most, self.active)
        return self

    async def __aexit__(self, *_):
        with self.lock:
            self.active -= 1

    async def call_tool(self, name, arguments):
        await asyncio.sleep(0.05)
        return NS(is_error=False, content=[NS(type="text", text="ok")])


def test_a_rejected_call_is_tried_again(monkeypatch):
    monkeypatch.setattr(jobs, "Client", FakePortal(rejections=2))
    monkeypatch.setattr(jobs.time, "sleep", lambda _: None)
    assert jobs.call_tool("search_jobs_by_keyword", {}) == "ok"


def test_many_users_share_a_few_portal_connections(monkeypatch):
    portal = FakePortal()
    monkeypatch.setattr(jobs, "Client", portal)
    with ThreadPoolExecutor(9) as pool:
        assert list(pool.map(lambda _: jobs.call_tool("search_jobs_by_keyword", {}), range(9))) == ["ok"] * 9
    assert portal.most <= 3
