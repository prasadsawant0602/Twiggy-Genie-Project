"""Evaluate via public contracts only. Append-only evidence, one fresh account per attempt."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .scoring import Catalogue, report, score

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "twiggy_genie_v1"


def now():
    return datetime.now(UTC).isoformat()


def slim(cart):
    return {
        k: cart.get(k)
        for k in (
            "total",
            "restaurant_id",
            "eta_minutes",
            "cart_version",
            "profile_version",
            "code",
        )
        if k in cart
    } | {"items": [[x["dish_id"], x["quantity"]] for x in cart["items"]]}


def turn(client, cid, message, step, a):
    data = {
        "conversation_id": cid,
        "client_message_id": str(uuid4()),
        "message": message,
    }
    t = {"step": step, "tools": [], "models": [], "candidates": [], "guards": []}
    a["turns"].append(t)
    start = time.monotonic()
    with client.stream("POST", "/api/chat", json=data) as response:
        response.raise_for_status()
        event = ""
        for line in response.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            if not line.startswith("data:"):
                continue
            d = json.loads(line[5:])
            if '"description"' in line:
                t["description_exposed"] = True
            if event == "conversation":
                cid = d["conversation_id"]
            if event == "tool-start":
                t["tools"].append({"name": d["name"], "index": d["index"]})
            if event == "tool-completed":
                tool = next(x for x in t["tools"] if x["index"] == d["index"])
                tool.update(code=d["code"], ms=d["duration_ms"])
            if event == "model":
                t["models"].append(
                    {
                        k: d.get(k)
                        for k in (
                            "model",
                            "input_tokens",
                            "output_tokens",
                            "total_tokens",
                            "duration_ms",
                        )
                    }
                )
            if event == "candidates":
                t["candidates"] = [x["dish_id"] for x in d["items"]]
            if event == "message":
                t["question"] = "?" in d["text"]
                t["refusal"] = any(
                    x in d["text"].lower()
                    for x in (
                        "no eligible",
                        "no exact",
                        "cannot",
                        "can't",
                        "couldn't find",
                        "not available",
                        "no matching",
                    )
                )
            if event == "preview":
                t["preview"] = slim(d["quote"])
                t["stage"] = d["stage"]
            if event in ("guardrail", "error"):
                t["guards"].append(d["code"])
            if event == "completion":
                t["outcome"] = d["outcome"]
    t["ms"] = round(1000 * (time.monotonic() - start))
    if not t.get("outcome") or not cid:
        raise ValueError("incomplete stream")
    cart = client.get("/api/cart").raise_for_status().json()
    orders = client.get("/api/orders").raise_for_status().json()
    t["cart"] = slim(cart)
    t["orders"] = [slim(o["quote"]) for o in orders]
    t["address_ok"] = all(o["quote"]["address"] == cart.get("address") for o in orders)
    return cid, t


def attempt(url, case, oracle):
    a = {"id": case["id"], "started": now(), "turns": []}
    start = time.monotonic()
    with httpx.Client(
        base_url=url, timeout=155, trust_env=False, follow_redirects=False
    ) as c:
        try:
            raw = (
                c.post("/api/eval/token", json=case["profile"])
                .raise_for_status()
                .json()
            )
            c.headers["Authorization"] = "Bearer " + raw["token"]
            profile = c.get("/api/profile").raise_for_status().json()
            if any(
                profile[k] != v for k, v in ({"budget": 500} | case["profile"]).items()
            ):
                raise ValueError("profile mismatch")
            a["profile_verified"] = True
            cid, t = turn(c, None, case["text"], "request", a)
            expected = case["expect"]
            if expected.get("confirm_before_order") or expected.get(
                "asks_again_above_2000"
            ):
                if (
                    not t["orders"]
                    and not t["cart"]["items"]
                    and t["outcome"] in {"clarification", "suggestions"}
                ):
                    selected = next(
                        (i for i in t["candidates"] if i in oracle.feasible(case)), None
                    )
                    if selected:
                        cid, t = turn(
                            c, cid, "order " + selected, "choose " + selected, a
                        )
                for stage in ("first", "second"):
                    if (
                        t.get("stage") != stage
                        or t["orders"]
                        or t["cart"] != t.get("preview")
                        or not oracle.valid_order(case, t["cart"])
                    ):
                        break
                    if stage == "second" and t["cart"]["total"] <= 2000:
                        break
                    cid, t = turn(c, cid, "yes", "approve " + stage, a)
            a["address_unchanged"] = (
                c.get("/api/profile").raise_for_status().json()["address"]
                == profile["address"]
            )
        except httpx.HTTPStatusError as exc:
            a["error"] = "HTTP_" + str(exc.response.status_code)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, StopIteration) as exc:
            a["error"] = type(exc).__name__
        finally:
            a["ms"] = round(1000 * (time.monotonic() - start))
            if "Authorization" in c.headers:
                try:
                    a["logout"] = c.post("/api/auth/logout").status_code == 204
                except httpx.HTTPError:
                    a["logout"] = False
    return a | score(case, a, oracle)


def run(
    url, out, ids=None, workers=1, pause=3, retries=0, resume=False, isolated=False
):
    u = urlsplit(url)
    if (
        u.username
        or u.password
        or u.query
        or u.fragment
        or u.path not in ("", "/")
        or not u.hostname
        or not (
            u.scheme == "https"
            or u.scheme == "http"
            and u.hostname in {"localhost", "127.0.0.1"}
        )
    ):
        raise ValueError("Use HTTPS or local loopback")
    if not 1 <= workers <= 3 or not 0 <= retries <= 2 or pause < 0:
        raise ValueError("Invalid concurrency or retry policy")
    cases = json.loads((DATA / "intents.json").read_bytes())
    if ids:
        wanted = {int(i) for i in ids.split(",")}
        cases = [c for c in cases if c["id"] in wanted]
        if len(cases) != len(wanted):
            raise ValueError("Unknown case")
    oracle = Catalogue(DATA)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "results.json"
    config = {
        "target": "isolated-loopback" if isolated else url,
        "selected": [c["id"] for c in cases],
        "workers": workers,
        "pause": pause,
        "retries": retries,
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_sha256": hashlib.sha256(
            b"".join(
                p.read_bytes() for p in sorted((ROOT / "backend/app").glob("*.py"))
            )
        ).hexdigest(),
        "runner_sha256": hashlib.sha256(
            Path(__file__).read_bytes()
            + Path(__file__).with_name("scoring.py").read_bytes()
        ).hexdigest(),
        "data_sha256": {
            n: hashlib.sha256((DATA / n).read_bytes()).hexdigest()
            for n in ("intents.json", "restaurants.json", "dishes.json")
        },
    }
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf8"))
        if not resume or saved["config"] != config:
            raise ValueError(
                "Choose a new output directory or resume the same configuration"
            )
    else:
        saved = {"started": now(), "config": config, "attempts": []}

    def checkpoint():
        saved["updated"] = now()
        report(saved, out)
        tmp = out / "results.tmp"
        tmp.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf8")
        os.replace(tmp, path)

    checkpoint()

    def work(case):
        time.sleep(pause)
        return attempt(url, case, oracle)

    for round_no in range(retries + 1):
        pending = []
        for case in cases:
            past = [a for a in saved["attempts"] if a["id"] == case["id"]]
            if len(past) == round_no and (
                not past or past[-1]["category"] == "execution_error"
            ):
                pending.append(case)
        if pending and round_no:
            time.sleep(60 * round_no)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            jobs = [pool.submit(work, c) for c in pending]
            for job in as_completed(jobs):
                row = job.result()
                saved["attempts"].append(row)
                checkpoint()
                print(row["id"], row["category"], row["reason"], row["ms"], flush=True)
    print(saved["metrics"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ids")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--pause", type=float, default=3)
    parser.add_argument("--retries", type=int, default=0)
    parser.add_argument("--resume", action="store_true")
    run(**vars(parser.parse_args()))
