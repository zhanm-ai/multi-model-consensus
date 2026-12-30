"""Offline pairwise metrics. Average both orders before resampling clips."""
from collections import Counter, defaultdict
import csv
from itertools import combinations
import json
import random
from statistics import mean

from protocol import GROUPS, SEED, f1

NAMES = list(GROUPS) + ["M1", "M2", "M3"]
CONTRASTS = {
    "E-C": {"E": 1, "C": -1}, "E-F": {"E": 1, "F": -1},
    "D-B": {"D": 1, "B": -1}, "C-B": {"C": 1, "B": -1},
    "E-D": {"E": 1, "D": -1}, "D-C": {"D": 1, "C": -1},
    "interaction": {"E": 1, "C": -1, "D": -1, "B": 1},
}
KEYS = ("accuracy", "all_wrong", "agreement", "vote_error", "order_flip")


def probe(splits):
    """Exhaustive reference-sensitivity check on the original 1,575 eligible pairs."""
    by_source = defaultdict(Counter)
    for rows in splits.values():
        for r in rows:
            a, b = r["candidates"]
            diffs = [f1(a, ref) - f1(b, ref) for ref in r["refs"]]
            scores = [sum(t) / 3 for t in combinations(diffs, 3)]
            flips = sum(t > 1e-9 for t in scores) * sum(t < -1e-9 for t in scores)
            unanimous = abs(sum(r["votes"])) == 4
            for group in (r["ds"], "all"):
                by_source[group].update(pairs=1, any_flip=int(flips > 0), reversals=flips,
                                        unanimous=int(unanimous), unanimous_flip=int(unanimous and flips > 0))
    for ds, c in sorted(by_source.items()):
        print(ds, dict(c), "random_distinct_flip=%.2f%%" % (100*c["reversals"]/(45*c["pairs"])))
    return by_source


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def score(row, answers):
    y = row["y"]
    out = {"id": row["id"], "clip": row["clip"], "ds": row["ds"],
           "unanimous": abs(sum(row["votes"])) == 4, "y": y}
    groups = dict(GROUPS)
    for i in range(3):
        groups["M" + str(i + 1)] = (str((i - row["anchor"]) % 3) + "30",)
    for name, cells in groups.items():
        votes = [[answers[row["id"] + "-" + c + "-" + str(o)] for c in cells] for o in (0, 1)]
        pred = [1 if sum(v) > 0 else -1 for v in votes]
        multi = len(cells) > 1
        out[name] = {
            "votes": votes, "pred": pred, "accuracy": sum(t == y for t in pred) / 2,
            "all_wrong": sum(all(t != y for t in v) for v in votes) / 2 if multi else None,
            "agreement": sum(len(set(v)) == 1 for v in votes) / 2 if multi else None,
            "vote_error": sum(t != y for v in votes for t in v) / (2 * len(cells)),
            "order_flip": int(pred[0] != pred[1]),
        }
    def lexical(candidate):
        return sum(f1(candidate, r) for r in row["refs"])
    d = lexical(row["candidates"][0]) - lexical(row["candidates"][1])
    out["lexical"] = .5 if abs(d) <= 1e-9 else float(d * y > 0)
    return out


def summary(rows, label):
    lines = []
    for name in NAMES:
        st = dict(subset=label, group=name, pairs=len(rows), clips=len({r["clip"] for r in rows}))
        for k in KEYS:
            st[k] = mean(r[name][k] for r in rows) if rows[0][name][k] is not None else None
        st["wrong_given_agree"] = st["all_wrong"] / st["agreement"] if st["agreement"] else None
        lines.append(st)
    return lines


def fractional_capture(scores, budget):
    """Expected number of errors caught, sampling uniformly within the cutoff tie."""
    bins = defaultdict(list)
    for risk, error in scores:
        bins[risk].append(error)
    found = 0.0
    for risk in sorted(bins, reverse=True):
        vals = bins[risk]
        n = min(budget, len(vals))
        found += n * sum(vals) / len(vals)
        budget -= n
        if budget <= 0:
            break
    return found


def review(rows, label):
    output = []
    for rate in (.1, .2):
        k = max(1, int(len(rows) * rate))
        for policy in ("random", "F", "F+C", "F+E"):
            caught = total = 0
            for order in (0, 1):
                scores = []
                for r in rows:
                    target = r["F"]["pred"][order]
                    votes = [] if policy == "random" else list(r["F"]["votes"][order])
                    if "+" in policy:
                        votes.extend(r[policy[-1]]["votes"][order])
                    risk = sum(x != target for x in votes)
                    scores.append((risk, int(target != r["y"])))
                total += sum(e for _, e in scores)
                caught += fractional_capture(scores, k)
            output.append(dict(subset=label, policy=policy, fraction=rate, k=k,
                               errors=total / 2, caught=caught / 2,
                               recall=caught / total if total else None, precision=caught / (2 * k)))
    return output


def transitions(rows, label):
    """Counts averaged across the two candidate orders, allowing half-pairs."""
    result = []
    for old, new in (("C", "E"), ("B", "D"), ("F", "E")):
        totals = Counter(dict(old_all_wrong=0, still_all_wrong=0, now_split_wrong=0,
                              now_correct=0, rescued=0, harmed=0))
        for r in rows:
            for o in (0, 1):
                before = r[old]["pred"][o] == r["y"]
                after = r[new]["pred"][o] == r["y"]
                totals["rescued"] += .5 * (not before and after)
                totals["harmed"] += .5 * (before and not after)
                if all(v != r["y"] for v in r[old]["votes"][o]):
                    totals["old_all_wrong"] += .5
                    if after:
                        totals["now_correct"] += .5
                    elif all(v != r["y"] for v in r[new]["votes"][o]):
                        totals["still_all_wrong"] += .5
                    else:
                        totals["now_split_wrong"] += .5
        result.append(dict(subset=label, old=old, new=new, **totals))
    return result


def bootstrap(rows, label, reps):
    """Stratified paired cluster bootstrap, weighting pairs equally within each draw."""
    specs = [(k, name, terms) for k in ("all_wrong", "accuracy")
             for name, terms in CONTRASTS.items()]
    clusters = defaultdict(dict)
    for r in rows:
        v = clusters[r["ds"]].setdefault(r["clip"], [0.0] * (1 + len(specs)))
        v[0] += 1
        for i, (metric, _, terms) in enumerate(specs, 1):
            v[i] += sum(coef * r[arm][metric] for arm, coef in terms.items())
    strata = [list(d.values()) for d in clusters.values()]
    def average(sample):
        totals = list(map(sum, zip(*sample)))
        return [val / totals[0] for val in totals[1:]]
    obs = average([v for s in strata for v in s])
    rng = random.Random(SEED + label)
    draws = []
    for _ in range(reps):
        group = []
        for stratum in strata:
            group.extend(rng.choices(stratum, k=len(stratum)))
        draws.append(average(group))
    result = []
    for i, (metric, name, _) in enumerate(specs):
        vals = sorted(v[i] for v in draws)
        def q(p):
            x = p * (len(vals) - 1)
            j = int(x)
            return vals[j] + (x - j) * (vals[min(j + 1, len(vals) - 1)] - vals[j])
        result.append(dict(subset=label, metric=metric, contrast=name, delta=obs[i],
                           lower95=q(.025), upper95=q(.975), draws=reps))
    return result


def costs(db, ids):
    costs, versions = defaultdict(Counter), defaultdict(set)
    for job, slot, status, inp, out, model in db.execute(
            "SELECT job,slot,status,in_tokens,out_tokens,served_model FROM calls"):
        if job not in ids:
            continue
        c = costs[slot]
        c["attempts"] += 1
        c["valid"] += status == "ok"
        c["pending"] += status == "pending"
        c["missing_usage"] += inp is None or out is None
        c["input"] += inp or 0
        c["output"] += out or 0
        if model:
            versions[slot].add(model)
    return [dict(slot=i + 1, **c, served_models=json.dumps(sorted(versions[i])))
            for i, c in sorted(costs.items())]


def pct(x):
    return "—" if x is None else f"{x*100:.2f}%"


def generate(folder, rows, answers, usage, tag, reps):
    folder.mkdir(parents=True, exist_ok=True)
    scored = [score(r, answers) for r in rows]
    subsets = {"all": scored, "clotho": [r for r in scored if r["ds"] == "clotho"],
               "audiocaps": [r for r in scored if r["ds"] == "audiocaps"],
               "human_4of4": [r for r in scored if r["unanimous"]]}
    tab, effects, reviews, baselines, changes = [], [], [], [], []
    for label, sub in subsets.items():
        if not sub:
            continue
        tab += summary(sub, label)
        effects += bootstrap(sub, label, reps)
        reviews += review(sub, label)
        changes += transitions(sub, label)
        baselines.append(dict(subset=label, pairs=len(sub), word_f1=mean(r["lexical"] for r in sub),
                              always_first=mean(int(r["y"] == 1) for r in sub), random=.5))
    for fn, items in [("summary", tab), ("effects", effects), ("review", reviews),
                      ("usage", usage), ("baseline", baselines), ("transitions", changes)]:
        write_csv(folder / (fn + ".csv"), items)
    with (folder / "pairs.jsonl").open("w", encoding="utf-8") as f:
        for row, s in zip(rows, scored):
            meta = {k: row[k] for k in ("audio", "index", "votes", "anchor", "sets")}
            f.write(json.dumps({**s, **meta}, ensure_ascii=False) + "\n")
    main = effects[0]
    lines = ["# " + tag, "", f"共 {len(scored)} 对，按音频分层重采样 {reps} 次。", "",
             "主比较 E 减 C 的全票错误率差值为 "
             f"{main['delta']*100:+.2f} 个百分点，95% 区间为 "
             f"[{main['lower95']*100:+.2f}, {main['upper95']*100:+.2f}]。负值有利于 E。", "",
             "|组别|与人一致率|全票错误率|全票一致率|全票时错误率|单票错误率|顺序翻转率|",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for line in tab:
        if line["subset"] == "all":
            lines.append("|" + line["group"] + "|" + "|".join(pct(line[k]) for k in
                         ("accuracy", "all_wrong", "agreement", "wrong_given_agree",
                          "vote_error", "order_flip")) + "|")
    t = changes[0]
    lines.extend(["", f"以两个展示顺序的平均计，C 全票错的 {t['old_all_wrong']:g} 对中，"
                  f"E 多数票改对 {t['now_correct']:g} 对，转为分歧但仍选错 {t['now_split_wrong']:g} 对，"
                  f"仍全票错 {t['still_all_wrong']:g} 对。全部样本中 C 到 E 改对 {t['rescued']:g} 对，"
                  f"改坏 {t['harmed']:g} 对。", "",
                  "## 按风险复核 F 的错误", "", "|排序|复核比例|发现错误的比例|复核命中率|",
                  "|---|---:|---:|---:|"])
    for r in reviews:
        if r["subset"] == "all":
            lines.append(f"|{r['policy']}|{pct(r['fraction'])}|{pct(r['recall'])}|{pct(r['precision'])}|")
    lines.extend(["", "## 调用统计", ""])
    for u in usage:
        lines.append(f"- M{u['slot']} 有效 {u['valid']} / 记录 {u['attempts']}，"
                     f"已知输入 {u['input']}、输出 {u['output']} tokens，缺用量 {u['missing_usage']} 次。")
    lines.extend(["", "全票错误率下降可能伴随分歧上升。请对照一致率、准确率和全量参考组 F。"
                  "缺失用量不按免费处理。拆分结果见同目录 CSV。", ""])
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(folder / "report.md")
