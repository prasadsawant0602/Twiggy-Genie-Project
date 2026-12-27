"""Opt-in browser test with a real isolated catalogue and provider."""

import logging
import shutil
import subprocess
from pathlib import Path

from chat_helpers import setup


def test_browser(live, isolated):
    logging.disable(logging.CRITICAL)
    try:
        setup(isolated)
        subprocess.run(
            [shutil.which("node"), "tests/live.mjs", str(live)],
            cwd=Path(__file__).resolve().parents[2] / "frontend",
            check=True,
            timeout=300,
        )
    finally:
        logging.disable(logging.NOTSET)
