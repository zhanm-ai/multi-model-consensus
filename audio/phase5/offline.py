"""Read only existing audio-v1 scores. No model calls, no training, no raw rows in output."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
import protocol as p
from phase4 import phase4_offline as old


SEED = "audio-v4-phase5-20261230"
POLICIES = old.NAMES + ("random", "P", "P+C", "P+E", "P+swap", "P+lex", "P+sub")
CONTRASTS = (
    ("tier", "F"), ("tier", "M2_dissent"), ("tier", "F_swap"), ("tier", "P"),
    ("F+E", "tier"), ("F+E", "F+C"), ("tier+E", "tier"), ("tier+E", "tier+C"),
    ("P+E", "P+C"), ("P+E", "P"), ("P+E", "P+swap"), ("P+E", "P+lex"),
    ("P+E", "P+sub"), ("P+sub", "P+lex"),
)
PATTERNS = ("U", "D1", "D2", "D3")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def pattern(votes):
    """Dissent by model identity, independent of canonical winner and position."""
    majority = 1 if sum(votes) > 0 else -1
    return next((i + 1 for i, v in enumerate(votes) if v != majority), 0)


def crossed(x0, x1, y0, y1):
    """Each argument indicates a wrong vote. Return twice (same - crossed)."""
    return (x0 - x1) * (y0 - y1)


def extract(row, spec):
    # The phase-4 implementation checks majority, M1/M2/M3 identity and C/E overlap.
    obs = old.prepare(row)
    margins = [p.f1(spec["candidates"][0], ref) - p.f1(spec["candidates"][1], ref)
               for ref in spec["refs"]]
    subsets = [sum(t) for t in combinations(margins, 3)]
    data = []
    for o, (err, risks, c3, e3, c2, e2) in enumerate(obs):
        c, d, e = [row[g]["votes"][o] for g in "CDE"]
        check(len(c) == len(d) == len(e) == 3 and all(v in (-1, 1) for v in d)
              and c[0] == d[0] == e[0], "Invalid C/D/E shared anchor.")
        # Raw C/D/E slots are X,Y,Z relative to the rotating anchor. D uses X only.
        blocks = tuple(crossed(int(c[0] != row["y"]), int(d[j] != row["y"]),
                               int(c[j] != row["y"]), int(e[j] != row["y"]))
                       for j in (1, 2))
        f = row["F"]["pred"][o]
        fv = old.unpack(row, "F", o)
        data.append(dict(err=err, pattern=pattern(fv), risks=risks, fv=fv,
                         lex=int(f * sum(margins) < -1e-9),
                         sub=sum(f * m < -1e-9 for m in subsets),
                         blocks=blocks, m2=int(fv[1] != row["y"]),
                         delta3=e3-c3, delta2=e2-c2))
    return {"ds": row["ds"], "clip": row["clip"], "human4": row["unanimous"], "obs": data}


def load_rows(folder, phase, specs):
    path = folder / phase / "pairs.jsonl"
    check(path.is_file(), "Missing local " + phase + "/pairs.jsonl.")
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    by_id = {r["id"]: r for r in rows}
    check(len(rows) == len(by_id) == len(specs) and set(by_id) == {r["id"] for r in specs},
          "Missing, duplicate or unexpected pair IDs for " + phase)
    sample = []
    for spec in specs:
        row = by_id[spec["id"]]
        check(all(row[k] == spec[k] for k in ("ds", "clip", "y", "anchor", "sets", "votes"))
              and row["unanimous"] == (abs(sum(spec["votes"])) == 4),
              "Source, label, anchor or reference assignment mismatch.")
        sample.append(extract(row, spec))
    return sample


def cells(sample):
    bins = [[0, 0] for _ in PATTERNS]
    for row in sample:
        for obs in row["obs"]:
            cell = bins[obs["pattern"]]
            cell[0] += obs["err"]
            cell[1] += 1
    return bins


def fit(pilot):
    # Half-count smoothing for ordering only, no independence assumption for uncertainty.
    return [Fraction(2*wrong+1, 2*total+2) for wrong, total in cells(pilot)]


def ranked(obs, rates):
    risks = obs["risks"]
    first = rates[obs["pattern"]]
    # Subtract the original split indicator to recover counts of supplementary votes.
    c, e = risks[3] - risks[0], risks[4] - risks[0]
    return risks + (0, first, (first, c), (first, e), (first, risks[2]),
                    (first, obs["lex"]), (first, obs["sub"]))


def prepare(sample, rates):
    # Convert possible scores to dense indices once. Tie handling is per order, per draw.
    for row in sample:
        for ob in row["obs"]:
            ob["scores"] = ranked(ob, rates)
    cols = zip(*(ob["scores"] for r in sample for ob in r["obs"]))
    levels = [{v: j for j, v in enumerate(sorted(set(col), reverse=True))} for col in cols]
    check(len(levels) == len(POLICIES), "Policy count mismatch.")
    prepared = []
    for row in sample:
        orders = []
        for ob in row["obs"]:
            ids = tuple(tab[v] for tab, v in zip(levels, ob["scores"]))
            orders.append((ob["err"], ids, sum(ob["blocks"]), ob["delta2"],
                           ob["delta3"], ob["m2"]))
        prepared.append(orders)
    return prepared, [len(col) for col in levels]


def measure(sample, widths):
    n = len(sample)
    wrong = signed = two = three = m2 = 0
    stats = {}
    for pct in (10, 20):
        stats[pct] = dict(k=max(1, n*pct//100), hits=[0.] * len(POLICIES))
    for o in (0, 1):
        bins = [[[0, 0] for _ in range(w)] for w in widths]
        for row in sample:
            err, ids, blocks, d2, d3, m = row[o]
            wrong += err
            signed += blocks
            two += d2
            three += d3
            m2 += m
            for col, i in zip(bins, ids):
                col[i][0] += 1
                col[i][1] += err
        for st in stats.values():
            for j, col in enumerate(bins):
                st["hits"][j] += old.expected_hits(col, st["k"])
    diffs = {"G_same_minus_cross": signed/(8*n),
             "joint_E-C_M12": two/(2*n), "joint_E-C_M123": three/(2*n),
             "accuracy_M2-F": (wrong-m2)/(2*n)}
    for pct, st in stats.items():
        caught = dict(zip(POLICIES, st["hits"]))
        for a, b in CONTRASTS:
            diffs[f"R{pct} {a} minus {b}"] = old.divide(caught[a]-caught[b], wrong)
    return wrong, stats, diffs


def paired(sample, rates, draws):
    prepared, widths = prepare(sample, rates)
    wrong, stats, point = measure(prepared, widths)
    groups = defaultdict(lambda: defaultdict(list))
    for row, data in zip(sample, prepared):
        groups[row["ds"]][row["clip"]].append(data)
    strata = [[groups[ds][c] for c in sorted(groups[ds])] for ds in sorted(groups)]
    boot = defaultdict(list)
    rng = Random(SEED)
    for _ in range(draws):
        replicate = [r for pool in strata for clip in rng.choices(pool, k=len(pool)) for r in clip]
        for k, v in measure(replicate, widths)[2].items():
            if v is not None:
                boot[k].append(v)
    contrasts = {}
    for k, val in point.items():
        values = sorted(boot[k])
        ci = [old.quantile(values, q) for q in (.025, .975)] if values else None
        contrasts[k] = dict(delta=val, ci95=ci, valid_draws=len(values))
    metrics = {}
    for pct, st in stats.items():
        metrics[pct] = {"k_per_order": st["k"], "policies": {
            k: dict(recall=old.divide(h, wrong), precision=h/(2*st["k"]),
                    hits_per_order=h/2, residual_error=(wrong-h)/(2*len(sample)))
            for k, h in zip(POLICIES, st["hits"])}}
    return metrics, contrasts


def report(sample, rates, draws):
    metrics, contrasts = paired(sample, rates, draws)
    blocks = [Counter(), Counter()]
    alerts = {k: dict.fromkeys(("none", "C_only", "E_only", "both"), 0)
              for k in ("F_right", "F_wrong")}
    nonzero = defaultdict(int)
    changed = {key: defaultdict(int) for key in ("delta2", "delta3")}
    positions = [Counter() for _ in range(3)]
    for r in sample:
        for j, count in enumerate(positions):
            # Scores were mapped back to the canonical candidate. Undo the reversal.
            count["".join("A" if ob["fv"][j] == 1-2*o else "B"
                          for o, ob in enumerate(r["obs"]))] += 1
        for ob in r["obs"]:
            for key, changes in changed.items():
                changes[r["clip"]] += ob[key]
            for j, v in enumerate(ob["blocks"]):
                blocks[j][v] += 1
                nonzero[r["clip"]] += v
            if ob["pattern"] == 0:
                vote = ob["risks"]
                typ = ("none", "C_only", "E_only", "both")[int(vote[3] > 0)+2*int(vote[4] > 0)]
                alerts[("F_right", "F_wrong")[ob["err"]]][typ] += 1
    signed = {k: dict(same_direction=c[1], opposite=c[-1], other=c[0])
              for k, c in zip(("XY_01", "XZ_02"), blocks)}
    clip_signs = {k: dict(improved=sum(x < 0 for x in v.values()),
                          worsened=sum(x > 0 for x in v.values()),
                          tied=sum(x == 0 for x in v.values())) for k, v in changed.items()}
    fixed = {"M"+str(j+1): {k: c[k] for k in ("AA", "AB", "BA", "BB")}
             for j, c in enumerate(positions)}
    return dict(pairs=len(sample), clips=len(nonzero), cells_wrong_total=dict(zip(PATTERNS, cells(sample))),
                F_display_positions=fixed, E_minus_C_clip_signs=clip_signs,
                unanimous_alerts=alerts, block_counts=signed,
                G_nonzero_clips=sum(v != 0 for v in nonzero.values()),
                review=metrics, paired=contrasts)


def verify_pilot(pilot, stats):
    ref = json.loads((ROOT / "phase4/results.json").read_text(encoding="utf-8"))
    u, a, b, c = cells(pilot)
    check([b, [a[0]+c[0], a[1]+c[1]], u] ==
          [ref["tiers_wrong_total"][k] for k in ("M2_dissent", "other_dissent", "unanimous")],
          "v4 tier counts do not match the reported pilot.")
    for k in (10, 20):
        known = ref["strategies_recall_precision"]["k"+str(k)]
        for name, values in known.items():
            item = stats["review"][k]["policies"][name]
            check(all(abs(item[key]*100 - v) <= .005001
                      for key, v in zip(("recall", "precision"), values)),
                  "v4 review metrics do not match the reported pilot.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--phase", choices=("pilot", "test"), default="pilot")
    cli.add_argument("--draws", type=int, default=2000)
    cli.add_argument("--mock-id", help="Only for software tests, under the separate mock directory")
    cli.add_argument("--out", type=Path, help="New, local JSON file. Existing files are never replaced.")
    args = cli.parse_args()
    check(0 <= args.draws <= 10000, "Invalid number of draws.")
    mock = args.mock_id is not None
    if mock:
        import re
        check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", args.mock_id), "Invalid mock ID.")
    else:
        check(args.draws == 2000, "Use 2000 draws for live records.")
    folder = p.HOME / ("mock" if mock else "live") / (args.mock_id if mock else "v4")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    check(manifest["mock"] is mock and manifest["protocol"] == engine.protocol_id()
          and manifest["hashes"] == p.HASHES and manifest["seed"] == p.SEED,
          "Wrong mode, protocol or data.")
    splits, _ = p.prepare_rows(p.load_sources())
    pilot = load_rows(folder, "pilot", splits["pilot"])
    rates = fit(pilot)
    if not mock:
        verify_pilot(pilot, report(pilot, rates, 0))
    sample = pilot if args.phase == "pilot" else load_rows(folder, "test", splits["test"])
    if args.phase == "test":
        check({r["clip"] for r in pilot}.isdisjoint(r["clip"] for r in sample),
              "Pilot/test clips overlap.")
    out = dict(mode="MOCK_ONLY" if mock else "LIVE_OFFLINE_V4",
               phase=args.phase, calibration="pilot (in-sample)" if args.phase == "pilot" else "pilot (frozen)",
               units="fractions, multiply deltas by 100 for pp", seed=SEED, draws=args.draws,
               pilot_wrong_total=dict(zip(PATTERNS, cells(pilot))),
               pilot_scores=dict(zip(PATTERNS, map(float, rates))), results={})
    out["results"]["all"] = report(sample, rates, args.draws)
    for ds in sorted(p.HASHES):
        subset = [r for r in sample if r["ds"] == ds]
        out["results"][ds] = report(subset, rates, args.draws)
        transfer = [r for r in pilot if r["ds"] != ds]
        out["results"]["transfer_to_" + ds] = report(subset, fit(transfer), 0)
    human = [r for r in sample if r["human4"]]
    if human:
        out["results"]["human4"] = report(human, rates, args.draws)
    data = json.dumps(out, indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8") as fh:
            fh.write(data + "\n")
    else:
        print(data)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
        sys.exit("Offline check failed: " + str(exc))
