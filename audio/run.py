"""Run in audio/. Python 3.8+ standard library only. See README.md and DESIGN.md."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

import engine
import protocol as p
import report


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    prep = subs.add_parser("prepare", help="download pinned public evaluation data")
    prep.add_argument("--from-dir", type=Path, help="directory with original *_eval.json files")
    subs.add_parser("plan", help="data counts and call budget, no key needed")
    subs.add_parser("probe", help="reproduce the lexical screening on all eligible pairs")
    for name in ("run", "status", "report"):
        cmd = subs.add_parser(name)
        cmd.add_argument("phase", choices=["pilot", "test"] if name == "report" else ["smoke", "pilot", "test"])
        cmd.add_argument("--run-id", default="v1", help="one ID per frozen configuration")
        if name == "run":
            mode = cmd.add_mutually_exclusive_group(required=True)
            mode.add_argument("--mock", action="store_true", help="offline word overlap, separate ledger")
            mode.add_argument("--live", action="store_true", help="send real API requests")
            cmd.add_argument("--config", type=Path, default=Path(__file__).with_name("models.json"))
            cmd.add_argument("--max-requests", type=int, help="total live attempts in this invocation")
            cmd.add_argument("--workers", type=int, default=3)
            cmd.add_argument("--rpm", type=float, default=60, help="combined requests per minute")
            cmd.add_argument("--timeout", type=int, default=90, help="network timeout in seconds")
            cmd.add_argument("--retries", type=int, default=2)
        else:
            cmd.add_argument("--mock", action="store_true")
        if name == "report":
            cmd.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args()


@contextmanager
def exclusive(folder):
    """OS releases the advisory writer lock even after an interrupted process."""
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "writer.lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Another process is writing this run. Wait for it to stop.")
        yield


def plan(splits, stats):
    print(json.dumps(stats, indent=2))
    for name, rows in splits.items():
        count = len(rows) * 2 * len(p.CELLS)
        print(f"{name}  clips={len(set(r['clip'] for r in rows))} pairs={len(rows)} requests={count}")
    print("smoke = 6 pilot requests, reused if the same run ID and configuration are used.")
    print("protocol:", engine.protocol_id())


def execute(args, tasks, folder):
    if not 1 <= args.workers <= 64 or not 0 < args.rpm <= 60000:
        raise ValueError("Check --workers (1-64) and --rpm (0 < rpm <= 60000)")
    if args.timeout <= 0 or not 0 <= args.retries <= 8:
        raise ValueError("Check --timeout and --retries")
    if args.live and (args.max_requests is None or args.max_requests < 1):
        raise ValueError("Live mode needs --max-requests N, including retries")
    cfg = None if args.mock else engine.config(args.config)
    if args.live:
        for i, spec in enumerate(cfg, 1):
            print("M%d" % i, spec["model"], spec["endpoint"], spec["key_env"])
    with exclusive(folder):
        db = engine.ledger(folder, cfg, args.mock)
        try:
            if args.mock:
                db.execute("PRAGMA synchronous=OFF")
            ok = engine.collect(db, tasks, cfg, None, args)
            if not ok:
                print("Incomplete. Resolve errors, then repeat run with a new attempt allowance.")
                return 2
            print("All requested choices saved.")
            if args.phase == "smoke":
                print("Checks only. Different answers after reversal are possible.")
                status(db, tasks, True)
            else:
                print("Next: python run.py report", args.phase, "--run-id", args.run_id,
                      "--mock" if args.mock else "")
            return 0
        finally:
            db.close()


def status(db, tasks, smoke=False):
    choices = engine.completed(db)
    ids = {j["id"] for j in tasks}
    n = len(ids.intersection(choices))
    print(f"valid={n}/{len(ids)} missing={len(ids)-n}")
    for u in report.costs(db, ids):
        print(json.dumps(u))
    failures = {}
    for jid, error in db.execute("SELECT job,status FROM calls WHERE status!='ok'"):
        if jid in ids:
            failures[error] = failures.get(error, 0) + 1
    if failures:
        print("Prior attempts without valid answers:", failures)
    if smoke:
        for j in tasks:
            print("M%d" % (j["slot"] + 1), "reversed" if j["rev"] else "forward",
                  "canonical_choice", choices.get(j["id"]))
    return n == len(ids)


def main():
    args = cli()
    print("Working directory:", p.HOME)
    prep = args.command == "prepare"
    splits, stats = p.prepare_rows(p.load_sources(getattr(args, "from_dir", None), prep),
                                   include_reserved=args.command == "probe")
    if args.command == "probe":
        report.probe(splits)
        return 0
    if args.command in ("prepare", "plan"):
        plan(splits, stats)
        return 0
    if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,47}", args.run_id):
        raise ValueError("Use 1-48 letters, digits, underscores or hyphens for --run-id")
    phase = "pilot" if args.phase == "smoke" else args.phase
    rows = splits[phase]
    tasks = list(p.jobs(rows, args.phase == "smoke"))
    folder = p.HOME / ("mock" if args.mock else "live") / args.run_id
    print("Ledger:", folder / "results.sqlite")
    if args.command == "run":
        return execute(args, tasks, folder)
    if not (folder / "results.sqlite").is_file():
        raise ValueError("No run found. Check --mock, --run-id and ICME_AUDIO_HOME")
    db = sqlite3.connect(str(folder / "results.sqlite"))
    try:
        meta = json.loads(db.execute("SELECT value FROM meta WHERE name='lock'").fetchone()[0])
        if meta["protocol"] != engine.protocol_id() or meta["mock"] != args.mock:
            raise ValueError("Run metadata mismatch. Use the original source version and mode.")
        complete = status(db, tasks, args.phase == "smoke")
        if args.command == "status":
            return 0
        if not complete:
            raise ValueError("Incomplete data. Resume run before reporting.")
        if not 100 <= args.bootstrap <= 100000:
            raise ValueError("Set --bootstrap between 100 and 100000")
        tag = ("MOCK 模拟结果，禁止作为模型证据" if args.mock else "LIVE 实际接口") + " / " + phase
        usage = report.costs(db, {j["id"] for j in tasks})
        report.generate(folder / phase, rows, engine.completed(db), usage, tag, args.bootstrap)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted. Saved results retained. Pending calls may have been billed.", file=sys.stderr)
        sys.exit(130)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("Error:", str(exc), file=sys.stderr)
        sys.exit(1)
