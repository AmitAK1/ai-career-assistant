"""Make one tiny text call and one tiny embedding call to check the key.

Run from the project root:  python scripts/check_gemini.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from google import genai
from google.genai import errors

from app import config

if not config.GEMINI_KEY:
    sys.exit("GEMINI_FDE_TALENT_HUNT_KEY is missing. Add it to .env first.")

client = genai.Client(api_key=config.GEMINI_KEY, http_options={"base_url": config.GEMINI_BASE_URL})
try:
    reply = client.models.generate_content(model=config.TEXT_MODEL, contents="Reply with only: OK")
    print(config.TEXT_MODEL, "->", reply.text)
    print("usage:", reply.usage_metadata)
    vectors = client.models.embed_content(model=config.EMBEDDING_MODEL, contents=["one", "two"])
    print(config.EMBEDDING_MODEL, "->", [len(e.values) for e in vectors.embeddings])
except errors.APIError as error:
    sys.exit(f"Failed with code {error.code}. See the errors table in the key instructions.")
