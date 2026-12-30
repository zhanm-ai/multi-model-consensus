"""Screen FENSE machine-caption pairs for reference sensitivity with word-set F1.

Python 3.8+, standard library. No LLM, GPU, or audio downloads.
Run python caption_reference_probe.py [directory_with_eval_json_files]
Data: https://github.com/blmoistawinde/fense/tree/experiment-code/dataset
"""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
from urllib.request import urlopen

ROOT = "https://raw.githubusercontent.com/blmoistawinde/fense/experiment-code/dataset/"


def read_data(name, directory):
    filename = name + "_eval.json"
    if directory is not None:
        return json.loads((directory / filename).read_text(encoding="utf-8"))
    with urlopen(ROOT + filename, timeout=30) as response:
        return json.load(response)


def tokens(s):
    return tuple(re.findall("[a-z0-9]+", s.lower()))


def f1(x, y):
    x, y = set(x), set(y)
    return 2 * len(x & y) / (len(x) + len(y)) if x or y else 0


def audit(data):
    stats = Counter()
    seen = set()
    audio_ids = set()
    for clip in data:
        clip_id = clip.get("audio_id") or clip["raw_name"]
        refs = list(map(tokens, clip["references"]))
        for number in range(1, 6):
            entry = clip.get("MM_" + str(number))
            if not entry:
                continue
            stats["raw"] += 1
            a, b = map(tokens, entry[:2])
            votes = entry[-1]
            if sum(votes) == 0 or a == b or a in refs or b in refs:
                continue
            if len(refs) != 5 or len(set(refs)) != 5:
                continue
            key = (clip_id, *sorted((a, b)))
            if key in seen:
                continue
            seen.add(key)
            audio_ids.add(clip_id)
            # Sign of the three-reference mean difference. Ties never count as reversals.
            diffs = [f1(a, ref) - f1(b, ref) for ref in refs]
            scores = [sum(t) / 3 for t in combinations(diffs, 3)]
            pos = sum(d > 1e-9 for d in scores)
            neg = sum(d < -1e-9 for d in scores)
            stats["pairs"] += 1
            stats["any_flip"] += int(pos * neg > 0)
            # Each of the 45 unordered pairs of distinct triples is equally likely.
            stats["reversals"] += pos * neg
            if len(votes) == 4 and abs(sum(votes)) == 4:
                stats["unanimous"] += 1
                stats["unanimous_flip"] += int(pos * neg > 0)
    stats["audio_ids"] = len(audio_ids)
    return stats


def report(name, stats):
    print(name, dict(stats))
    for label, numerator, denominator in [
        ("any of 10 subsets flips", stats["any_flip"], stats["pairs"]),
        ("any flip, unanimous listeners", stats["unanimous_flip"], stats["unanimous"]),
        ("two random distinct subsets disagree strictly", stats["reversals"], 45 * stats["pairs"]),
    ]:
        if denominator:
            print(f"  {label}: {numerator}/{denominator} = {numerator / denominator:.2%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", help="contains clotho_eval.json and audiocaps_eval.json")
    args = parser.parse_args()
    total = Counter()
    for dataset in ("clotho", "audiocaps"):
        summary = audit(read_data(dataset, args.directory))
        report(dataset, summary)
        total.update(summary)
    report("Combined", total)
