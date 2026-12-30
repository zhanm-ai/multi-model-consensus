"""Offline panel-size comparison, only after the full audio-v1 report exists."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from random import Random

if __package__:
    from . import offline as a
else:
    import offline as a


def policies(ob):
    votes = ob["fv"]
    split = int(len(set(votes)) > 1)
    for i, v in enumerate(votes):
        wrong = int(bool(ob["m2"]) != (v != votes[1]))
        name = f"M{i+1}"
        yield name+"_random", 0, wrong
        for j, w in enumerate(votes):
            if i != j:
                yield name+f"_with_M{j+1}", int(v != w), wrong
        yield name+"_split", split, wrong
    yield "F", split, ob["err"]


def missed(n, errors, flagged, hits, k):
    """Expected errors left after k reviews with uniform ties."""
    if flagged >= k:
        return errors - k*hits/flagged
    return (errors-hits)*(n-k)/(n-flagged)


def metrics(orders, rates):
    n = orders[0][0]
    return {pct: 50*sum(missed(*v, max(1, n*pct//100)) for v in orders)/n
            for pct in rates}


def counts(sample):
    result = defaultdict(lambda: [[0]*4 for _ in range(2)])
    for row in sample:
        for o, ob in enumerate(row["obs"]):
            for name, flag, wrong in policies(ob):
                v = result[name][o]
                v[0] += 1
                v[1] += wrong
                v[2] += flag
                v[3] += flag*wrong
    return result


def target(data):
    two, three = [metrics(data[name], (10, 20)) for name in ("M2_with_M1", "M2_split")]
    return [three[k]-two[k] for k in (10, 20)]


def analyze(sample, draws=2000):
    full = counts(sample)
    strata = defaultdict(lambda: defaultdict(list))
    for r in sample:
        strata[r["ds"]][r["clip"]].append(r)
    groups = []
    keys = ("M2_with_M1", "M2_split")
    for ds in sorted(strata):
        pool = []
        for clip in sorted(strata[ds]):
            c = counts(strata[ds][clip])
            pool.append(tuple(x for key in keys for v in c[key] for x in v))
        groups.append(pool)
    rng = Random("audio-v4-5B-size-v1")
    boot = [[], []]
    for _ in range(draws):
        sampled = [v for pool in groups for v in rng.choices(pool, k=len(pool))]
        totals = list(map(sum, zip(*sampled)))
        d = target({key: [totals[i:i+4], totals[i+4:i+8]] for key, i in zip(keys, (0, 8))})
        for col, x in zip(boot, d):
            col.append(x)
    intervals = {}
    for pct, point, col in zip((10, 20), target(full), boot):
        col.sort()
        intervals[pct] = dict(delta=point, ci95=[a.old.quantile(col, q) for q in (.025, .975)])
    table = {}
    for name, orders in full.items():
        n = orders[0][0]
        table[name] = dict(error_pct=50*sum(v[1] for v in orders)/n,
                           missed_per100=metrics(orders, range(1, 51)),
                           counts_by_order=orders)
    return dict(pairs=len(sample), clips=sum(map(len, groups)),
                M2_split_minus_M2_with_M1=intervals, policies=table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    folder = a.p.HOME / "live/v4"
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    a.check(meta["mock"] is False and meta["protocol"] == a.engine.protocol_id()
            and meta["hashes"] == a.p.HASHES and meta["seed"] == a.p.SEED,
            "Wrong run or configuration.")
    splits, _ = a.p.prepare_rows(a.p.load_sources())
    pilot = a.load_rows(folder, "pilot", splits["pilot"])
    a.verify_pilot(pilot, a.report(pilot, a.fit(pilot), 0))
    sample = a.load_rows(folder, "test", splits["test"])
    a.check(len(sample) == 1291 and len({r["clip"] for r in sample}) == 483
            and {r["clip"] for r in sample}.isdisjoint(r["clip"] for r in pilot),
            "Invalid test split.")
    results = {"all": analyze(sample)}
    for ds in sorted(a.p.HASHES):
        results[ds] = analyze([r for r in sample if r["ds"] == ds])
    results["human4"] = analyze([r for r in sample if r["human4"]])
    with args.out.open("x", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
