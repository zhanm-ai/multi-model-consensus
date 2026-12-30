"""Offline v4 pilot only. Output contains aggregates, never raw scores or IDs."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

if __package__:
    from . import offline as a
else:
    import offline as a


def curve(items):
    """Risk descending. Fractional hits for every cutoff tie, including AURC."""
    bins = defaultdict(list)
    for score, error in items:
        bins[score].append(error)
    hits = [0.]
    for score in sorted(bins, reverse=True):
        group = bins[score]
        start = hits[-1]
        hits.extend(start + i*sum(group)/len(group) for i in range(1, len(group)+1))
    return hits


def evaluate(orders):
    n = len(orders[0])
    hits = [curve(items) for items in orders]
    total = sum(v[-1] for v in hits)
    caught = [sum(v[k] for v in hits) for k in range(n)]
    risk = [(total-h)/(2*(n-k)) for k,h in enumerate(caught)]
    return dict(error_rate=total/(2*n), aurc=mean(risk),
                curve=[dict(k=k, recall=a.old.divide(caught[k], total),
                            precision=caught[k]/(2*k), retained_risk=risk[k],
                            missed_per100=100*(total-caught[k])/(2*n))
                       for k in range(1, n//2+1)])


def policies(train, ob):
    # Re-select the judge without either display of the held-out recording.
    errors = [sum(o["m2"] ^ (o["fv"][j] != o["fv"][1])
                  for r in train for o in r["obs"]) for j in range(3)]
    best = errors.index(min(errors))
    p = float(a.fit(train)[ob["pattern"]])
    d = int(ob["pattern"] == best+1)
    split, veto, swap, c, e, tier = ob["risks"][:6]
    err = ob["err"]
    out = {"F": (split, err), "tier_pilot": (tier, err),
           "M2_dissent": (veto, err), "tier_LOO": (split+d, err),
           "P_LOO": (p, err)}
    for label, extra in [("C", (c-split)/3), ("E", (e-split)/3),
                         ("swap", swap), ("sub", ob["sub"]/10), ("lex", ob["lex"])]:
        out["blend_"+label] = (p + 0.25*extra, err)
    # Compare different final decisions. Score M1/M2 disagreement without M3.
    out["M2_random"] = (0, ob["m2"])
    out["M2_M12"] = (int(ob["fv"][0] != ob["fv"][1]), ob["m2"])
    out["M2_split"] = (split, ob["m2"])
    out["M2_veto"] = (veto, ob["m2"])
    return out, best


def summarize(sample):
    a.check(len(sample) == len({r["clip"] for r in sample}) == 100,
            "Expected 100 distinct pilot recordings.")
    rates = a.fit(sample)
    tables = []
    for o in (0, 1):
        view = [dict(obs=[r["obs"][o]]) for r in sample]
        counts = a.cells(view)
        edge, exact = 0, False
        for j in sorted(range(4), key=rates.__getitem__, reverse=True):
            edge += counts[j][1]
            if edge == 10:
                exact = True
        tables.append(dict(wrong_total=dict(zip(a.PATTERNS, counts)), edge10=exact))
    scores = defaultdict(lambda: [[], []])
    chosen = [0, 0, 0]
    for row in sample:
        train = [r for r in sample if r["clip"] != row["clip"]]
        for o, ob in enumerate(row["obs"]):
            values, winner = policies(train, ob)
            if o == 0:
                chosen[winner] += 1
            for name, item in values.items():
                scores[name][o].append(item)
            for name, risk in zip(a.POLICIES, a.ranked(ob, rates)):
                scores.setdefault(name, [[], []])
                if name not in values:
                    scores[name][o].append((risk, ob["err"]))
    result = {name: evaluate(items) for name, items in scores.items()}
    for name, stats in result.items():
        calls = 1 if name == "M2_random" else 2 if name == "M2_M12" else (
            6 if name.endswith(("+C", "+E", "+swap", "_C", "_E", "_swap"))
            or name == "F_swap" else 3)
        stats["calls_per_pair"] = calls
        stats["cost_per100"] = {
            str(price): {str(k): stats["curve"][k-1]["missed_per100"] +
                         price*k + 0.001*100*calls for k in (10, 20)}
            for price in (0.05, 0.2, 0.5)}
    return dict(orders=tables, loo_best_counts=chosen, policies=result)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    folder = a.p.HOME / "live/v4"
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    a.check(meta["mock"] is False and meta["protocol"] == a.engine.protocol_id()
            and meta["hashes"] == a.p.HASHES and meta["seed"] == a.p.SEED,
            "Expected the original v4 live manifest.")
    splits, _ = a.p.prepare_rows(a.p.load_sources())
    sample = a.load_rows(folder, "pilot", splits["pilot"])
    a.verify_pilot(sample, a.report(sample, a.fit(sample), 0))
    data = json.dumps(dict(stage="5A+ exploratory v4 pilot", **summarize(sample)),
                      indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            f.write(data + "\n")
    else:
        print(data)


if __name__ == "__main__":
    main()
