"""Budgeted Chat Completions calls. Only the main thread writes the local SQLite ledger."""
import concurrent.futures as futures
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

import protocol as p


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def config(path):
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, list) or len(cfg) != 3:
        raise ValueError("Configure exactly 3 models")
    for i, spec in enumerate(cfg):
        if not isinstance(spec, dict) or set(spec) != {"model", "endpoint", "key_env", "params"}:
            raise ValueError("Only model, endpoint, key_env, params are allowed. Never store keys here.")
        if any(not isinstance(spec[k], str) or not spec[k].strip()
               for k in ("model", "endpoint", "key_env")):
            raise ValueError("Check model fields in slot " + str(i + 1))
        url = urlsplit(spec["endpoint"])
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (not url.hostname or (url.scheme != "https" and not (local and url.scheme == "http"))
                or url.username is not None or url.query or url.fragment
                or not url.path.endswith("/chat/completions")
                or "REPLACE" in spec["endpoint"] + spec["model"]):
            raise ValueError("Replace placeholders. Use a full HTTPS /chat/completions endpoint without credentials.")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", spec["key_env"]):
            raise ValueError("key_env must be an environment variable name")
        pars = spec["params"]
        caps = {"max_tokens", "max_completion_tokens"}
        if not isinstance(pars, dict) or set(pars) - (caps | {"temperature", "top_p"}):
            raise ValueError("Unsupported params. See models.example.json.")
        if len(caps.intersection(pars)) != 1:
            raise ValueError("Set exactly one output token cap")
        if any(type(v) not in (int, float) for v in pars.values()):
            raise ValueError("Parameters must be numbers")
        cap = pars[next(iter(caps.intersection(pars)))]
        if type(cap) is not int or not 1 <= cap <= 32768:
            raise ValueError("Invalid output cap")
    if len(set(s["model"] for s in cfg)) != 3:
        raise ValueError("Use three different model IDs")
    return cfg


def keys_for(cfg):
    keys = {}
    for spec in cfg:
        name = spec["key_env"]
        if name not in keys:
            secret = os.environ.get(name)
            if not secret and sys.stdin.isatty():
                secret = getpass.getpass("Enter " + name + " (hidden, memory only): ")
            if not secret or not secret.strip():
                raise ValueError("Missing environment variable " + name)
            keys[name] = secret.strip()
    return [keys[s["key_env"]] for s in cfg]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def parse_answer(text):
    if not isinstance(text, str):
        return None
    match = re.fullmatch(r'["\s]*([AB])[".\s]*', text, flags=re.I)
    return match.group(1).upper() if match else None


def request(job, spec, key, timeout):
    if spec is None:
        return "ok", p.mock_answer(job), 0, 0, "MOCK"
    body = {"model": spec["model"], "messages": p.messages(job), "stream": False, **spec["params"]}
    req = Request(spec["endpoint"], json.dumps(body).encode("utf-8"),
                  {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            obj = json.load(response)
        usage = obj.get("usage") or {}
        inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
        answer = parse_answer(obj["choices"][0]["message"]["content"])
        model = str(obj.get("model") or "unknown")[:200]
        if key and key in model:
            model = "redacted"
        return ("ok" if answer else "invalid"), answer, inp, out, model
    except HTTPError as e:
        # Do not echo bodies, full URLs or credentials into logs.
        status = "retry" if e.code in (408, 425, 429, 500, 502, 503, 504, 529) else "fatal"
        return status + "_" + str(e.code), None, None, None, None
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return "bad_response", None, None, None, None
    except Exception as exc:
        return "network_" + type(exc).__name__, None, None, None, None


def protocol_id():
    root = Path(__file__).parent
    return p.digest(p.VERSION, p.HASHES, p.SEED, *[
        (root / name).read_text(encoding="utf-8") for name in ("protocol.py", "engine.py")])


def ledger(folder, cfg, mock):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(folder / "results.sqlite"), timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS calls (
        seq INTEGER PRIMARY KEY, job TEXT NOT NULL, slot INTEGER, started TEXT,
        status TEXT, answer TEXT, choice INTEGER, in_tokens INTEGER, out_tokens INTEGER,
        served_model TEXT, elapsed_s REAL)""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS done ON calls(job) WHERE status='ok'")
    db.execute("CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT)")
    info = dict(protocol=protocol_id(), models=cfg, mock=mock, seed=p.SEED, hashes=p.HASHES)
    prior = db.execute("SELECT value FROM meta WHERE name='lock'").fetchone()
    if prior and json.loads(prior[0]) != info:
        db.close()
        raise ValueError("Config or protocol differs. Choose a new --run-id. Do not mix runs.")
    if not prior:
        db.execute("INSERT INTO meta VALUES ('lock',?)", (json.dumps(info, sort_keys=True),))
        db.commit()
    (folder / "manifest.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return db


def completed(db):
    return dict(db.execute("SELECT job, choice FROM calls WHERE status='ok'"))


def collect(db, tasks, cfg, keys, args):
    """Count actual attempts, including failed ones. Schedule at most workers outstanding."""
    done = completed(db)
    pending = [j for j in tasks if j["id"] not in done]
    cached = len(tasks) - len(pending)
    cap = len(pending) if args.mock else args.max_requests
    print(f"jobs={len(tasks)} cached={cached} remaining={len(pending)} attempt_limit={cap}", flush=True)
    if not pending:
        return True
    if not args.mock and not cap:
        raise ValueError("Set --max-requests to a positive per-invocation attempt limit")
    if keys is None and not args.mock:
        keys = keys_for(cfg)
    # Retries are bounded by both the per-job setting and the invocation limit.
    from collections import deque
    queue = deque((j, 0) for j in pending)
    pool = futures.ThreadPoolExecutor(max_workers=args.workers)
    active = {}
    attempts = successes = failures = streak = 0
    interval = 0 if args.mock else 60 / args.rpm
    next_send = 0.0
    stop = False
    try:
        while active or (queue and attempts < cap and not stop):
            delay = next_send - time.monotonic()
            if queue and not stop and attempts < cap and len(active) < args.workers and delay <= 0:
                job, retry = queue.popleft()
                slot = job["slot"]
                with db:
                    seq = db.execute("INSERT INTO calls(job,slot,started,status) VALUES(?,?,?,'pending')",
                                     (job["id"], slot, utc())).lastrowid
                start = time.monotonic()
                next_send = start + interval
                attempts += 1
                work = pool.submit(request, job, None if args.mock else cfg[slot],
                                   None if args.mock else keys[slot], args.timeout)
                active[work] = (job, retry, seq, start)
                continue
            if not active:
                time.sleep(min(0.5, max(0, delay)))
                continue
            timeout = min(0.5, delay) if delay > 0 and len(active) < args.workers else 0.5
            finished, _ = futures.wait(active, timeout=timeout, return_when=futures.FIRST_COMPLETED)
            for task in finished:
                job, retry, seq, start = active.pop(task)
                status, answer, inp, out, model = task.result()
                choice = None
                if status == "ok":
                    choice = (1 if answer == "A" else -1) * (-1 if job["rev"] else 1)
                    successes += 1
                    streak = 0
                else:
                    print(f"slot={job['slot'] + 1} job={job['id']} {status}", flush=True)
                    streak += 1
                    failures += 1
                    if status.startswith("fatal") or streak >= 6 or (attempts >= 30 and failures / attempts > .2):
                        stop = True
                    elif retry < args.retries:
                        queue.appendleft((job, retry + 1))
                        pause = (10 if status == "retry_429" else 1) * (2 ** retry)
                        next_send = max(next_send, time.monotonic() + min(120, pause))
                with db:
                    db.execute("""UPDATE calls SET status=?,answer=?,choice=?,in_tokens=?,
                                  out_tokens=?,served_model=?,elapsed_s=? WHERE seq=?""",
                               (status, answer, choice, inp, out, model, round(time.monotonic() - start, 3), seq))
                if (successes + failures) % (1000 if args.mock else 50) == 0:
                    print(f"valid={cached+successes}/{len(tasks)} attempted={attempts} failed={failures}", flush=True)
    finally:
        pool.shutdown(wait=True)
    print(f"valid={cached+successes}/{len(tasks)} attempted={attempts} failed={failures}", flush=True)
    if stop:
        print("Stopped early. Check endpoint, quota and response format before resuming.")
    return successes == len(pending)
