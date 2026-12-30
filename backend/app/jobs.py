"""Alumnx Jobs through MCP. Only the two search tools can ever be called."""
import asyncio
import re

from mcp import Client

from . import config

ALLOWED_TOOLS = {"search_jobs_by_keyword", "search_jobs_by_resume"}
TIMEOUT_SECONDS = 30

JOB = re.compile(
    r"^\d+\.\s+\*\*(?P<title>.+?)\*\*[ \t]*\n(?P<details>.*?)Apply:\s*(?P<link>https?://\S+)",
    re.MULTILINE | re.DOTALL)
DETAILS = re.compile(r"Mode:\s*(?P<mode>.*?)\s*\|\s*Location:\s*(?P<location>.*?)\s*"
                     r"\|\s*Experience:\s*(?P<experience>[^|\n]+)")


class JobsError(Exception):
    """Carries a message that is safe to show to the user."""


def parse_jobs(text: str) -> list[dict]:
    """Turn the portal's text into jobs. Links are copied, never rebuilt."""
    jobs, seen = [], set()
    for match in JOB.finditer(text):
        if match["link"] in seen:
            continue
        seen.add(match["link"])
        details = DETAILS.search(match["details"])
        jobs.append({"title": match["title"].strip(), "link": match["link"],
                     **({k: v.strip() for k, v in details.groupdict().items()} if details else {})})
    return jobs


def call_tool(name: str, arguments: dict) -> str:
    if name not in ALLOWED_TOOLS:
        raise PermissionError(f"MCP tool not allowed: {name}")

    async def run():
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with Client(config.MCP_URL) as client:
                return await client.call_tool(name, arguments)

    try:
        result = asyncio.run(run())
    except Exception:  # the error text can contain the personal MCP link
        raise JobsError("The jobs portal is not responding. Please try again later.") from None
    text = "\n".join(part.text for part in result.content if part.type == "text")
    if result.is_error:
        raise JobsError("The jobs portal could not run this search.")
    return text


def by_keyword(keyword: str, limit: int = 10) -> list[dict]:
    text = call_tool("search_jobs_by_keyword", {"keyword": keyword, "topN": limit})
    jobs = parse_jobs(text)
    if not jobs and "Apply:" in text:
        raise JobsError("The jobs portal sent results in a format I could not read.")
    return jobs
