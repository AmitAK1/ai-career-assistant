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


def test_connection_errors_do_not_reveal_the_link(monkeypatch):
    def fail(url):
        raise RuntimeError(f"cannot reach {url}")
    monkeypatch.setattr(jobs.config, "MCP_URL", "https://example.test/mcp/SECRET")
    monkeypatch.setattr(jobs, "Client", fail)
    with pytest.raises(jobs.JobsError) as caught:
        jobs.call_tool("search_jobs_by_keyword", {"keyword": "x"})
    assert "SECRET" not in str(caught.value) and caught.value.__suppress_context__
