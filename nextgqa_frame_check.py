"""Reproduce the NExT-GQA *annotation-only* frame coverage pilot.

Python 3.8+, standard library. Run: python nextgqa_frame_check.py [gsub_val.json]
Source: https://github.com/doc-doc/NExT-GQA/tree/main/datasets/nextgqa
No API calls to models, no video decoding. Windows: use a local JSON if offline.
The span labels are for evaluation only. Never send them to the models.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/doc-doc/NExT-GQA/main/datasets/nextgqa/gsub_val.json"
EXPECTED_BLOB = "dc7d05b0afdeb081863924c9b1f08a96754862f8"


def summarize(data, n):
    # Split into n equal bins. Each view takes one point per bin:
    # 1/6, 1/2 or 5/6 of the way through. Together: 3*n uniform midpoints.
    counts = [0] * 4
    center = 0
    for video in data.values():
        d = video["duration"]
        views = [[d * (6*i + 2*j + 1) / (6*n) for i in range(n)] for j in range(3)]
        for intervals in video["location"].values():
            hits = [any(a <= t <= b for t in view for a, b in intervals) for view in views]
            counts[sum(hits)] += 1
            center += hits[1]
    return center, counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="Path to gsub_val.json")
    args = parser.parse_args()
    if args.path:
        raw = args.path.read_bytes()
    else:
        with urlopen(URL, timeout=30) as response:
            raw = response.read()
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    print("Git blob:", blob)
    if blob != EXPECTED_BLOB:
        print("Note: file differs from the pilot version.")
    dataset = json.loads(raw)
    total = sum(len(v["location"]) for v in dataset.values())
    print(f"Videos: {len(dataset)}; questions: {total}")
    print("Per-view samples | same center view x3 | any staggered view | hit views [0,1,2,3]")
    for n in (4, 8, 16):
        center, counts = summarize(dataset, n)
        union = total - counts[0]
        print(f"{n:16} | {center:5} ({center/total:7.2%})     | {union:5} ({union/total:7.2%})   | {counts}")
    print("A hit means at least one timestamp inside any labeled interval, not answer correctness.")
