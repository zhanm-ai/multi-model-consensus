"""ICME pilot v4, post-pilot exploratory diagnostics. Python 3.8+ standard library.

python phase4_offline.py --bounds           # only the reported aggregate margins
python phase4_offline.py                    # reads the local 100-pair v4 pilot
python phase4_offline.py PATH/TO/pairs.jsonl
No API access, no labels used to rank, no row IDs in output. Does not open test data.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
from random import Random


def divide(x, y):
    return x / y if y else None


def pct(value):
    return "NA" if value is None else f"{value*100:.2f}%"


def binary_hits(n, t, e, k):
    """100 pairs/order; n flagged, t flagged errors, e total errors."""
    if n >= k:
        return k*t/n
    return t + (k-n)*(e-t)/(100-n)


def compatible(e, n, t, target):
    if any(not (0 <= t[i] <= e[i] and t[i] <= n[i] <= 100-e[i]+t[i]) for i in (0, 1)):
        return False
    for k, reported in zip((10, 20), target):
        h = sum(binary_hits(n[i], t[i], e[i], k) for i in (0, 1))
        if abs(100*h/29 - reported) > 0.005001:
            return False
    return True


def bounds():
    """Exhaust integer margins, not individual rows. Uses the operator's rounded percentages."""
    # Per 200 displays: F has 29 errors, 56 split decisions, 11 unanimous errors.
    # Of its 13 flips, one vote per flip is wrong, so 8 pairs are wrong both ways.
    # M2 has 23 errors and 1 flip, hence 11 and 12 errors in some order.
    solutions = []
    for e0 in range(8, 22):
        e = (e0, 29-e0)
        for m0 in (11, 12):
            m = (m0, 23-m0)
            for t0 in range(min(18, e0)+1):
                for t1 in range(min(18-t0, e[1])+1):
                    t = (t0, t1)  # F wrong, M2 right
                    d = tuple(m[i]-e[i]+2*t[i] for i in (0, 1))  # F differs from M2
                    if not compatible(e, d, t, (39.10, 45.87)):
                        continue
                    for n0 in range(57):
                        n = (n0, 56-n0)  # any F dissent
                        for s0 in range(19):
                            s = (s0, 18-s0)  # F wrong on split
                            if any(s[i] < t[i] or n[i]-s[i] < d[i]-t[i] for i in (0, 1)):
                                continue
                            if not compatible(e, n, s, (22.33, 44.66)):
                                continue
                            bins = [[(d[i], t[i]), (n[i]-d[i], s[i]-t[i]), (100-n[i], e[i]-s[i])]
                                    for i in (0, 1)]
                            counts = tuple((sum(b[j][0] for b in bins), sum(b[j][1] for b in bins))
                                           for j in range(3))
                            rec = tuple(sum(expected_hits(b, k) for b in bins)/29 for k in (10, 20))
                            solutions.append((counts, rec))
    if not solutions:
        raise ValueError("No compatible aggregate margins. Recheck the source metrics.")
    print("AGGREGATE INFERENCE ONLY. Feasible directional margins:", len(solutions))
    for counts in sorted({x[0] for x in solutions}):
        for label, (n, t) in zip(("M2 dissents", "Other dissent", "Unanimous"), counts):
            print(f"  {label:15s} {t}/{n} F errors, error rate {pct(divide(t,n))}")
    for i, k in enumerate((10, 20)):
        vals = sorted(set(pct(rec[i]) for _, rec in solutions))
        print(f"  k={k} tiered recall compatible with these margins: {', '.join(vals)}")
    print("These are feasible point estimates, not confidence intervals or raw observations.")
    print("Four nonzero clip differences, all one sign: exact two-sided sign p=2/16=0.125.")
    return solutions


def expected_hits(bins, k):
    """High to low. Expected flagged errors when uniformly sampling a boundary tie."""
    hits = 0
    for size, errors in bins:
        if size and k:
            take = min(size, k)
            hits += errors * take / size
            k -= take
    return hits


def unpack(row, group, order):
    return tuple(row[group]["votes"][order][(j-row["anchor"]) % 3] for j in range(3))


def prepare(row):
    out = []
    y = row["y"]
    if y not in (-1, 1) or row["anchor"] not in (0, 1, 2):
        raise ValueError("Invalid target or model anchor")
    for o in (0, 1):
        f, c, e = (unpack(row, arm, o) for arm in ("F", "C", "E"))
        for arm, votes in zip(("F", "C", "E"), (f, c, e)):
            if (not all(v in (-1, 1) for v in votes) or
                    row[arm]["pred"][o] != (1 if sum(votes) > 0 else -1)):
                raise ValueError("Vote or majority mismatch")
        if any(row["M"+str(j+1)]["pred"][o] != f[j] for j in range(3)):
            raise ValueError("Model rotation mismatch")
        if c[row["anchor"]] != e[row["anchor"]]:
            raise ValueError("Shared C/E vote mismatch")
        target = row["F"]["pred"][o]
        split = int(len(set(f)) > 1)
        veto = int(f[1] != target)
        tier = split + veto  # 2 M2 dissents, 1 other dissent, 0 unanimous
        against_c = sum(v != target for v in c)
        against_e = sum(v != target for v in e)
        risks = (split, veto, int(row["F"]["pred"][1-o] != target),
                 split + against_c, split + against_e, tier, 4*tier+against_c, 4*tier+against_e)
        def joint(v, n):
            return int(all(x != y for x in v[:n]))
        out.append((int(target != y), risks, joint(c,3), joint(e,3), joint(c,2), joint(e,2)))
    return out


NAMES = ("F", "M2_dissent", "F_swap", "F+C", "F+E", "tier", "tier+C", "tier+E")
COMPARISONS = ((4,5), (7,5), (7,6), (4,3))


def measures(sample):
    out = {}
    for j in (2, 4):
        out["E-C all wrong " + ("M123" if j == 2 else "M12")] = sum(
            b[j+1]-b[j] for pair in sample for b in pair) / (2*len(sample))
    denom = sum(b[0] for pair in sample for b in pair)
    hits = {k: [0.]*len(NAMES) for k in (10, 20)}
    for o in (0, 1):
        all_bins = [defaultdict(lambda: [0, 0]) for _ in NAMES]
        for pair in sample:
            error, risks = pair[o][:2]
            for bins, risk in zip(all_bins, risks):
                rec = bins[risk]
                rec[0] += 1
                rec[1] += error
        for j, bins in enumerate(all_bins):
            ranked = [bins[v] for v in sorted(bins, reverse=True)]
            for k in hits:
                hits[k][j] += expected_hits(ranked, k)
    for k in hits:
        for i, j in COMPARISONS:
            out[f"k={k} {NAMES[i]} minus {NAMES[j]}"] = divide(hits[k][i]-hits[k][j],denom)
    return out, denom, hits


def sign_check(sample, j):
    d = [sum(b[j+1]-b[j] for b in p) for p in sample]
    better, worse = sum(x < 0 for x in d), sum(x > 0 for x in d)
    n = better + worse
    p = min(1, 2*sum(math.comb(n,i) for i in range(min(better,worse)+1))/2**n)
    return better, worse, p


def quantile(v, q):
    i = (len(v)-1)*q
    x = int(i)
    return v[x]+(v[min(x+1,len(v)-1)]-v[x])*(i-x)


def analyze(rows, draws):
    if (len(rows) != 100 or len({r["id"] for r in rows}) != 100 or
        len({r["clip"] for r in rows}) != 100 or
        Counter(r["ds"] for r in rows) != {"clotho":50,"audiocaps":50}):
        raise ValueError("Use the 100-pair pilot with 50 independent clips per source.")
    groups = defaultdict(list)
    for row in rows:
        groups[row["ds"]].append(prepare(row))
    sample = [pair for g in groups.values() for pair in g]
    point, denom, hits = measures(sample)
    print("PILOT ONLY. Exploratory. 100 clips / 200 displays. F errors:",denom)
    for tier, label in [(2,"M2 dissents"),(1,"Other dissent"),(0,"Unanimous")]:
        sub = [b for pair in sample for b in pair if b[1][5] == tier]
        err = sum(b[0] for b in sub)
        print(f"  {label:15s} {err}/{len(sub)} F errors, error rate {pct(divide(err,len(sub)))}")
    for i, name in enumerate(NAMES):
        print(f"  {name:12s}", "  ".join(f"k={k} recall={pct(divide(hits[k][i],denom))} "
              f"precision={pct(hits[k][i]/(2*k))}" for k in (10,20)))
    for j, panel in ((2,"M1+M2+M3"),(4,"M1+M2 only")):
        better, worse, p = sign_check(sample, j)
        print(f"  {panel}: C/E joint-error displays="
              f"{sum(b[j] for pair in sample for b in pair)}/{sum(b[j+1] for pair in sample for b in pair)}; "
              f"improved/worsened clips={better}/{worse}; two-sided sign p={p:.4f}")
    print("F unanimous only: fraction flagged by at least one opposing supplemental vote")
    quiet = [b for pair in sample for b in pair if b[1][5] == 0]
    for arm,i in (("C",3),("E",4)):
        for err in (1,0):
            part = [b for b in quiet if b[0]==err]
            flagged = sum(b[1][i]>0 for b in part)
            print(f"  {arm} | F {'wrong' if err else 'right'}: {flagged}/{len(part)} "
                  f"({pct(divide(flagged,len(part)))})")
    rng = Random("v4-tiers-postpilot")
    boot = defaultdict(list)
    for _ in range(draws):
        same = [p for ds in sorted(groups) for p in rng.choices(groups[ds],k=len(groups[ds]))]
        for key, val in measures(same)[0].items():
            if val is not None:
                boot[key].append(val)
    print("Exploratory paired 95% percentile intervals in percentage points. No multiplicity adjustment.")
    for key, val in point.items():
        v = sorted(boot[key])
        if val is not None and v:
            print(f"  {key:31s} {100*val:+.2f} [{100*quantile(v,.025):+.2f}, "
                  f"{100*quantile(v,.975):+.2f}] draws={len(v)}")
    return point, denom, hits


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pairs", type=Path, nargs="?")
    cli.add_argument("--bounds", action="store_true")
    cli.add_argument("--draws", type=int, default=2000)
    a = cli.parse_args()
    if a.bounds:
        bounds()
    else:
        root = Path(os.getenv("ICME_AUDIO_HOME") or Path.home()/".icme-audio")
        path = a.pairs or root/"live/v4/pilot/pairs.jsonl"
        if not path.is_file():
            cli.error("Pilot file missing. Specify the pilot pairs.jsonl path or use --bounds.")
        if a.draws < 1:
            cli.error("--draws must be positive")
        source = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        analyze(source, a.draws)
