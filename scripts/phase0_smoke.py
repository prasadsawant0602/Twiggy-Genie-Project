"""Run explicitly from the project venv. Uses up to two live Gemini calls."""

import json
import logging
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from google import genai
from google.genai import types


def main():
    logging.disable(logging.CRITICAL)
    env = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    try:
        with psycopg.connect(env["DATABASE_URL"], connect_timeout=10) as db:
            connected = db.execute("SELECT 1").fetchone() == (1,)
        print("Database", "PASS" if connected else "FAIL")
    except Exception as error:
        connected = False
        print("Database FAIL", type(error).__name__)

    stage = "Gemini setup"
    try:
        options = types.HttpOptions(
            timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)
        )
        with genai.Client(api_key=env["GEMINI_API_KEY"], http_options=options) as client:
            stage = "Plain text"
            reply = client.models.generate_content(
                model=env["LLM_MODEL"], contents="Reply with only READY"
            )
            if (reply.text or "").strip().upper() != "READY":
                print(stage, "FAIL unexpected response")
                return 1
            print(stage, "PASS")
            stage = "Structured JSON"
            reply = client.models.generate_content(
                model=env["LLM_MODEL"],
                contents="Return a JSON object with status set to READY.",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema={
                        "type": "OBJECT",
                        "properties": {"status": {"type": "STRING"}},
                        "required": ["status"],
                    },
                ),
            )
            valid = json.loads(reply.text) == {"status": "READY"}
            print(stage, "PASS" if valid else "FAIL unexpected response")
            return int(not (connected and valid))
    except Exception as error:
        # Provider and database exception messages may include sensitive details.
        code = getattr(error, "code", None)
        print(stage, "FAIL", type(error).__name__, code if isinstance(code, int) else "")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
