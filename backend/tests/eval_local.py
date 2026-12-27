"""Opt-in isolated HTTP evaluation. No mock inference or commerce bypass."""

import logging
import os

from chat_helpers import setup

from evals.run_evals import ROOT, run


def test_m6(live, isolated):
    logging.disable(logging.CRITICAL)
    try:
        setup(isolated)
        run(
            f"http://127.0.0.1:{live}",
            ROOT / "evals" / os.environ["EVAL_RUN"],
            ids=os.getenv("EVAL_IDS") or None,
            workers=int(os.getenv("EVAL_WORKERS", "2")),
            pause=4,
            resume=True,
            isolated=True,
        )
    finally:
        logging.disable(logging.NOTSET)
