"""Read-only pilot audit for multi-model-consensus c87c6c7; Python 3.8+.

python pilot_audit.py --summary  # bundled aggregate numbers, no private files
python pilot_audit.py            # requires the pilot machine's pairs.jsonl
python pilot_audit.py "PATH/TO/v4/pilot/pairs.jsonl"
Optional: --previous PATH/TO/v3/results.sqlite  --draws 2000
Only reads existing local files. No HTTP, secrets, package installs or model calls.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import random
import sqlite3
from statistics import mean


SUMMARY = Path(__file__).resolve().parent / "audio" / "progress" / "v4_summary.json"


def check_summary(snapshot):
    """Check reported aggregates. Never manufacture rows or bootstrap CIs from them."""
    def check(condition, label):
        if not condition:
            raise ValueError("Aggregate check failed: " + label)

    def close(actual, expected, label):
        check(abs(actual - expected) <= .005001, label)

    n, m = snapshot["pairs"], snapshot["metrics_pct"]
    check(n == snapshot["clips"] == 100 and snapshot["orders_per_pair"] == 2, "pilot size")
    check(24*n == snapshot["valid"] == snapshot["attempts"] - snapshot["invalid"], "attempts")
    totals = snapshot["tokens"]
    for key in ("input", "output"):
        check(sum(totals[slot][key] for slot in snapshot["models"]) == totals["total"][key],
              "token sum " + key)
    for name, arm in m.items():
        if arm["agreement"] is None:
            close(arm["vote_error"], 100 - arm["accuracy"], name + " single vote")
            continue
        close(arm["wrong_given_agree"], 100*arm["all_wrong"]/arm["agreement"], name + " conditional")
        # Split majority wrong contributes 2 errors, split majority correct contributes 1.
        close(arm["vote_error"], (2*arm["all_wrong"] + 200 - arm["agreement"] - arm["accuracy"])/3,
              name + " vote error")
    for item in snapshot["contrasts_pp"]:
        x, y = item["contrast"].split("-")
        key = item["metric"]
        close(m[x][key] - m[y][key], item["delta"], item["contrast"] + " " + key)
    transitions = snapshot["transitions_C_to_E_mean_pairs"]
    close(transitions["old_all_wrong"], n*m["C"]["all_wrong"]/100, "C errors")
    close(sum(transitions[k] for k in ("now_correct", "now_split_wrong", "still_all_wrong")),
          transitions["old_all_wrong"], "transition sum")
    close(transitions["rescued"] - transitions["harmed"],
          n*(m["E"]["accuracy"]-m["C"]["accuracy"])/100, "net rescues")
    print("Reported v4 aggregates: arithmetic OK. No raw votes or confidence intervals verified.")
    print("Attempts=%d valid=%d invalid=%d" % (snapshot["attempts"], snapshot["valid"], snapshot["invalid"]))
    for name in (*snapshot["models"], "F"):
        flips = n*m[name]["order_flip"]/100
        both_ok = n*m[name]["accuracy"]/100 - flips/2
        print("Derived %s both_ok=%.1f both_wrong=%.1f flips=%.1f" %
              (name, both_ok, n-flips-both_ok, flips))
    flips = n*m["F"]["order_flip"]/100
    errors = n*(100-m["F"]["accuracy"])/100
    # A flip means exactly one of two decisions is wrong. Tie sampling is uniform in expectation.
    result = {}
    for row in snapshot["review_F_errors"]:
        k = int(n*row["budget_pct"]/100)
        hits = min(k, flips)*.5
        if k > flips:
            hits += (k-flips)*(errors-flips*.5)/(n-flips)
        result[k] = 100*hits/errors
        print("Derived F_swap k=%d recall=%.2f%%, reported F+E recall=%.2f%%" %
              (k, result[k], row["recall_pct"]["F+E"]))
    return result


def preference(row, arm, model=2):
    # C/E/F votes are in relative X,Y,Z order, rotated by zero-based anchor.
    if arm in ("C", "E", "F"):
        return tuple(row[arm]["votes"][i][(model - row["anchor"]) % 3] for i in (0, 1))
    return tuple(row[arm]["pred"])


def order_counts(rows, arm):
    out = Counter()
    for row in rows:
        first, reversed_choice = preference(row, arm)
        # Canonical +1 means original first candidate, displayed second after reversal.
        if first != reversed_choice:
            out["AA" if first == 1 else "BB"] += 1
        else:
            out["both_ok" if first == row["y"] else "both_wrong"] += 1
    return tuple(out[x] for x in ("AA", "BB", "both_ok", "both_wrong"))


def metrics(row):
    scored = []
    for order in (0, 1):
        f = row["F"]["pred"][order]
        n = {g: sum(v != f for v in row[g]["votes"][order]) for g in ("F", "C", "E")}
        scored.append((int(f != row["y"]), n["F"], n["F"] + n["C"], n["F"] + n["E"],
                       int(f != row["F"]["pred"][1-order]), int(f != row["M2"]["pred"][order])))
    return scored


POLICIES = ("F", "F+C", "F+E", "F_swap", "M2_dissent")


def review(blocks, k):
    total, hits = 0, [0.] * len(POLICIES)
    for order in (0, 1):
        group = [b[order] for b in blocks]
        total += sum(item[0] for item in group)
        for i in range(len(POLICIES)):
            bins = defaultdict(list)
            for item in group:
                bins[item[i+1]].append(item[0])
            room = k
            for value in sorted(bins, reverse=True):
                errors = bins[value]
                take = min(len(errors), room)
                hits[i] += take * sum(errors) / len(errors)
                room -= take
                if not room:
                    break
    # Pool both display orders. Each order has the same number of reviews.
    return total / 2, [h / 2 for h in hits]


def quantile(values, p):
    a = sorted(values)
    j = p * (len(a) - 1)
    i = int(j)
    return a[i] + (a[min(i+1, len(a)-1)] - a[i]) * (j-i)


def review_report(rows, draws):
    # Pilot contains one candidate pair per audio; resample paired rows within source.
    by_source = defaultdict(list)
    for row in rows:
        by_source[row["ds"]].append(metrics(row))
    blocks = [b for src in by_source.values() for b in src]
    for k in (10, 20):
        total, found = review(blocks, k)
        print("\nF error review: k=%d; F errors=%.1f. Random tie breaking in expectation." % (k, total))
        if not total:
            print("No target errors; recall undefined.")
            continue
        for name, count in zip(POLICIES, found):
            print("  %-12s caught=%6.3f   recall=%6.2f%%   precision=%6.2f%%" %
                  (name, count, 100*count/total, 100*count/k))
        rng = random.Random("pilot-v4-audit")
        deltas = defaultdict(list)
        for _ in range(draws):
            sample = []
            for src in by_source.values():
                sample.extend(rng.choices(src, k=len(src)))
            err, h = review(sample, k)
            if err:
                for j in (1, 3, 4):
                    deltas[j].append(100*(h[2]-h[j])/err)
        for j, values in deltas.items():
            print("  F+E minus %-12s recall delta=%+.2f pp; exploratory 95%% interval "
                  "[%+.2f, %+.2f], usable draws=%d" %
                  (POLICIES[j], 100*(found[2]-found[j])/total,
                   quantile(values, .025), quantile(values, .975), len(values)))


def wrong(row, arm, order):
    return all(v != row["y"] for v in row[arm]["votes"][order])


def changed_cases(rows):
    counts = Counter()
    print("\nC vs E: changes of unanimous errors. Models compared within the same display order.")
    for r in rows:
        delta = 0
        for o in (0, 1):
            c, e = wrong(r, "C", o), wrong(r, "E", o)
            if c == e:
                continue
            delta += int(e) - int(c)
            changed = ["M%d" % (j+1) for j in range(3)
                       if preference(r, "C", j)[o] != preference(r, "E", j)[o]]
            print("  %s %s order=%d C_wrong=%d E_wrong=%d E_correct=%d changed=%s" %
                  (r["id"], r["ds"], o, c, e, r["E"]["pred"][o] == r["y"], ",".join(changed)))
        counts[delta] += 1
    print("  Independent pilot clips by E-C change in 0/1/2 wrong orders:", dict(sorted(counts.items())))


def ledger(path, pilot_ids):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        lock = json.loads(db.execute("SELECT value FROM meta WHERE name='lock'").fetchone()[0])
        records = [r for r in db.execute(
            "SELECT job,slot,status,choice,out_tokens,served_model FROM calls")
                   if r[0].split("-")[0] in pilot_ids]
    return lock, records


def compare(rows, path, prior):
    if not path.is_file():
        print("\nNo results.sqlite beside pilot/. Skipping provider and repeat checks.")
        return
    ids = {r["id"] for r in rows}
    current, calls = ledger(path, ids)
    if current.get("mock"):
        print("\nMOCK data. No live evidence. Skipping provider and repeat checks.")
        return
    print("\nPilot attempts including retries:", len(calls), dict(Counter(c[2] for c in calls)))
    for i in range(3):
        group = [r for r in calls if r[1] == i]
        spec = current["models"][i]
        params = spec["params"]
        limit = params.get("max_tokens", params.get("max_completion_tokens"))
        ts = [r[4] for r in group if isinstance(r[4], (int, float))]
        print("  M%d attempts=%d reported_usage_rows=%d served_names=%d" %
              (i+1, len(group), len(ts), len({r[5] for r in group if r[5]})))
        if ts and limit:
            print("    reported output: mean=%.2f max=%d above_requested_%d=%d (check gateway semantics)" %
                  (mean(ts), max(ts), limit, sum(x > limit for x in ts)))
    if not prior.is_file():
        print("No v3 ledger. Skipping matched repeat check.")
        return
    previous, earlier = ledger(prior, ids)
    if previous.get("mock") or previous["protocol"] != current["protocol"]:
        print("v3 protocol or mode mismatch. Cannot compare.")
        return
    for field in ("endpoint", "model", "params"):
        if current["models"][2][field] != previous["models"][2][field]:
            print("M3 configuration changed. Cannot compare.")
            return
    def index(records):
        return {j: (value, name) for j, slot, status, value, _, name in records
                if slot == 2 and status == "ok"}
    old, new = index(earlier), index(calls)
    c = Counter()
    for row in rows:
        jobs = ["%s-%d30-%d" % (row["id"], (2-row["anchor"]) % 3, o) for o in (0, 1)]
        if not all(j in old and j in new for j in jobs):
            c["missing_pair"] += 1
            continue
        if any(old[j][1] != new[j][1] or old[j][1] in (None, "", "unknown") for j in jobs):
            c["name_mismatch_or_unknown"] += 1
            continue
        a, b = [[index_[j][0] for j in jobs] for index_ in (old, new)]
        if tuple(b) != preference(row, "M3"):
            raise ValueError("M3 database and pairs.jsonl do not match")
        c["matched"] += 1
        c["same_order_changes"] += sum(x != y for x, y in zip(a, b))
        c["v3_flips"] += a[0] != a[1]
        c["v4_flips"] += b[0] != b[1]
        c["repeat_same_display_bias"] += a == b and a[0] != a[1]
    print("\nMatched M3 full-reference v3 vs v4 (served names alone cannot verify routing):", dict(c))
    if c["matched"]:
        print("  Same-order cross-run disagreement=%.2f%% across %d matched calls" %
              (50*c["same_order_changes"]/c["matched"], 2*c["matched"]))


def main():
    folder = Path(os.getenv("ICME_AUDIO_HOME") or Path.home() / ".icme-audio") / "live"
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pairs", type=Path, nargs="?")
    cli.add_argument("--summary", action="store_true", help="only check the public aggregate snapshot")
    cli.add_argument("--previous", type=Path)
    cli.add_argument("--draws", type=int, default=2000)
    args = cli.parse_args()
    if args.summary:
        if args.pairs or args.previous:
            cli.error("--summary uses no raw data. Run separately for pair-level diagnostics.")
        check_summary(json.loads(SUMMARY.read_text(encoding="utf-8")))
        return
    args.pairs = args.pairs or folder / "v4/pilot/pairs.jsonl"
    if not args.pairs.is_file():
        cli.error("Pilot pairs.jsonl not found. Supply the file path or use --summary for aggregates.")
    if args.draws < 1:
        cli.error("--draws must be positive")
    rows = [json.loads(line) for line in args.pairs.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if (len(rows) != 100 or len({r["clip"] for r in rows}) != 100 or len({r["id"] for r in rows}) != 100
            or Counter(r["ds"] for r in rows) != {"clotho": 50, "audiocaps": 50}):
        raise ValueError("Use pilot/pairs.jsonl with 100 independent clips (50 per source).")
    for r in rows:
        if any(preference(r, "F", j) != preference(r, "M%d" % (j+1)) for j in range(3)):
            raise ValueError("Model identity not consistent with anchor")
    print("AA/BB = always chose the displayed A/B across the two orders.")
    print("C/E/F below show only the M3 vote in that arm.")
    print("arm         AA   BB   both_ok both_wrong")
    for arm in ("M1", "M2", "M3", "C", "E", "F"):
        print("%-10s %3d  %3d     %3d    %3d" % (arm, *order_counts(rows, arm)))
    changed_cases(rows)
    review_report(rows, args.draws)
    run = args.pairs.resolve().parent.parent
    compare(rows, run / "results.sqlite", args.previous or run.parent / "v3/results.sqlite")


if __name__ == "__main__":
    main()
