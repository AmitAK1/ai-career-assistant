"""List the Alumnx Jobs MCP tools and their input formats. Calls no tool.

Run from the project root:  python scripts/check_mcp.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import Client

load_dotenv(Path(__file__).parents[1] / ".env")


async def main() -> int:
    url = os.getenv("ALUMNX_MCP_URL")
    if not url:
        print("ALUMNX_MCP_URL is missing. Add it to .env first.")
        return 1
    try:
        async with asyncio.timeout(30):
            async with Client(url) as client:
                tools = (await client.list_tools()).tools
    except Exception as error:
        # Error text can contain the personal URL, so show only the type.
        print(f"Could not connect to the MCP server: {type(error).__name__}")
        return 1
    for tool in tools:
        print(f"\n== {tool.name}\n{tool.description}")
        print("input:", json.dumps(tool.input_schema, indent=2))
        if tool.output_schema:
            print("output:", json.dumps(tool.output_schema, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
