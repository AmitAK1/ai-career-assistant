"""Alumnx Jobs through MCP. Only the two search tools can ever be called."""
import asyncio
import logging
import re
import threading
import time

from mcp import Client

from . import config

ALLOWED_TOOLS = {"search_jobs_by_keyword", "search_jobs_by_resume"}
TIMEOUT_SECONDS = 30
RETRY_DELAYS = (1, 3)  # seconds
# The portal rejected calls when 9 arrived together, so the whole server shares 3 places.
portal_places = threading.BoundedSemaphore(3)

JOB = re.compile(
    r"^\d+\.\s+\*\*(?P<title>.+?)\*\*(?:[ \t]+at[ \t]+(?P<company>[^\n]+?))?[ \t]*\n"
    r"(?P<details>.*?)Apply:\s*(?P<link>https?://\S+)", re.MULTILINE | re.DOTALL)
# Locations can contain " | " too, so a detail ends only where the next label starts.
DETAIL = re.compile(r"(Mode|Location|Experience|Skills):\s*(.*?)\s*(?=\|\s*(?:Mode|Location|Experience|Skills):|\n|$)")


class JobsError(Exception):
    """Carries a message that is safe to show to the user."""


def parse_jobs(text: str) -> list[dict]:
    """Turn the portal's text into jobs. Links are copied, never rebuilt."""
    jobs, seen = [], set()
    for match in JOB.finditer(text):
        if match["link"] in seen:
            continue
        seen.add(match["link"])
        job = {"title": match["title"].strip(), "link": match["link"]}
        if match["company"]:
            job["company"] = match["company"].strip()
        for label, value in DETAIL.findall(match["details"]):
            if value and label == "Skills":
                job["skills"] = [skill.strip() for skill in value.split(",") if skill.strip()]
            elif value and label == "Location":  # the portal sometimes repeats a place
                job["location"] = " | ".join(dict.fromkeys(part.strip() for part in value.split("|")))
            elif value:
                job[label.lower()] = value
        jobs.append(job)
    return jobs


def call_tool(name: str, arguments: dict) -> str:
    if name not in ALLOWED_TOOLS:
        raise PermissionError(f"MCP tool not allowed: {name}")

    async def run():
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with Client(config.MCP_URL) as client:
                return await client.call_tool(name, arguments)

    for delay in (*RETRY_DELAYS, None):
        try:
            with portal_places:
                result = asyncio.run(run())
            break
        except Exception as error:  # the error text can contain the personal MCP link
            logging.warning("Jobs portal call failed: %s", type(error).__name__)
            if delay is None or isinstance(error, TimeoutError):
                raise JobsError("The jobs portal is not responding. Please try again later.") from None
        time.sleep(delay)
    text = "\n".join(part.text for part in result.content if part.type == "text")
    if result.is_error:
        raise JobsError("The jobs portal could not run this search.")
    return text


def by_keyword(keyword: str, limit: int = 10) -> list[dict]:
    return _jobs(call_tool("search_jobs_by_keyword", {"keyword": keyword, "topN": limit}))


def by_resume(profile_text: str, limit: int = 25) -> list[dict]:
    """The portal needs only skills and experience, so it never gets the full resume."""
    return _jobs(call_tool("search_jobs_by_resume", {"resumeText": profile_text, "topN": limit}))


def _jobs(text: str) -> list[dict]:
    jobs = parse_jobs(text)
    if not jobs and "Apply:" in text:
        raise JobsError("The jobs portal sent results in a format I could not read.")
    return jobs
