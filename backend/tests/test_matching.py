from types import SimpleNamespace as NS

import pytest

from app import jobs, llm, matching
from app.resume import Profile

PROFILE = Profile(is_resume=True, headline="Python developer", years_experience=2, skills=["Python", "React.js", "REST API"],
                  education=[], experience=[], job_searches=["python developer"])


def job(n, experience="1-3 yrs", skills=("Python", "ReactJS", "AWS"), **more):
    return {"title": f"Job {n}", "link": f"https://alumnx.com/jobs/{n}", "experience": experience,
            **({"skills": list(skills)} if skills else {}), **more}


@pytest.fixture
def portal(monkeypatch):
    state = NS(resume=[job(1), job(2)], keyword=[job(2, skills=None, mode="remote"), job(3, skills=None)],
               matches=[], prompts=[])

    def result(value):
        if isinstance(value, Exception):
            raise value
        return [dict(j) for j in value]

    def generate(step, prompt, *_):
        state.prompts.append(prompt)
        if isinstance(state.matches, Exception):
            raise state.matches
        return NS(text=matching.Ranking(matches=state.matches).model_dump_json())

    monkeypatch.setattr(jobs, "by_resume", lambda *_: result(state.resume))
    monkeypatch.setattr(jobs, "by_keyword", lambda *_: result(state.keyword))
    monkeypatch.setattr(llm, "generate", generate)
    return state


def match(i, fit="partial", missing=(), meets="yes"):
    return matching.Match(id=i, fit=fit, meets_preference=meets, reason="Because.", missing_skills=list(missing))


def find(**more):
    return matching.find_jobs(PROFILE, llm.CallContext(), **more)


def test_merges_checks_and_orders_what_the_model_says(portal):
    portal.matches = [match(3), match(1, "strong", ["aws", "Python", "Kubernetes"]), match(1), match(99), match(2, "poor")]
    found = find()
    assert [j["title"] for j in found] == ["Job 1", "Job 3"]  # strong first; no poor, repeated or invented jobs
    assert found[0]["missing_skills"] == ["AWS"]              # the user has Python; Kubernetes is not listed
    assert found[0]["shared_skills"] == ["Python", "ReactJS"]
    assert (found[0]["portal_match"], found[1]["portal_match"]) == (True, False)
    assert "alumnx.com/jobs" not in portal.prompts[0]


def test_same_job_from_two_searches_is_combined(portal):
    portal.matches = [match(1), match(2), match(3)]
    second = next(j for j in find() if j["title"] == "Job 2")
    assert second["mode"] == "remote" and second["skills"] and second["portal_match"]


def test_jobs_far_above_the_users_experience_never_reach_the_model(portal):
    portal.resume, portal.keyword = [job(1, "5+ yrs"), job(2, "3+ yrs")], []
    find()
    assert "Job 1" not in portal.prompts[0] and "Job 2" in portal.prompts[0]


def test_strong_needs_as_many_shared_skills_as_gaps(portal):
    portal.resume, portal.keyword = [job(1, skills=["Python", "Java", "Go"]), job(2)], []
    # Candidates are numbered by shared skills, so number 1 is "Job 2".
    portal.matches = [match(2, "strong", ["Java", "Go"]), match(1, "strong", ["AWS"])]
    assert [(j["title"], j["fit"]) for j in find()] == [("Job 2", "strong"), ("Job 1", "partial")]


def test_a_request_removes_jobs_that_go_against_it_and_sorts_unclear_ones_last(portal):
    portal.matches = [match(1, "strong", meets="not_stated"), match(2, "strong", meets="no"), match(3)]
    assert [j["title"] for j in find(preference="Hyderabad")] == ["Job 3", "Job 1"]
    assert "Hyderabad" in portal.prompts[0]
    assert len(find()) == 3  # without a request nothing is removed


def test_nothing_suitable_gives_an_empty_list(portal):
    portal.matches = [match(1, "poor"), match(2, "poor"), match(3, "poor")]
    assert find() == []
    assert find(skip_links=frozenset(j["link"] for j in [job(1), job(2), job(3)])) == []


def test_failures_fall_back_when_possible(portal):
    portal.resume = jobs.JobsError("down")
    portal.matches = [match(1)]
    assert len(find()) == 1
    portal.keyword = jobs.JobsError("down")
    with pytest.raises(jobs.JobsError):
        find()
    portal.resume, portal.matches = [job(1), job(2, skills=["Java"])], llm.LLMError("busy")
    assert [j["title"] for j in find()] == ["Job 1"]


@pytest.mark.parametrize("text, expected", [
    ("0-3 yrs", (0, 3)), ("3+ yrs", (3, float("inf"))), ("Fresher", (0, 1)), ("not given", None)])
def test_years(text, expected):
    assert matching.years_range(text) == expected
