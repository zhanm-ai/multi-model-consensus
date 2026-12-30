"""Offline diagnostic for ASR candidates (no model calls or training).

python -m pip install duckdb
python asr_candidate_audit.py [local_test.parquet]

Data: https://huggingface.co/datasets/PeacefulData/HyPoradise-pilot
No reference text is sent to any model. Counts are per row, not unique clips.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlretrieve

import duckdb

URL = ("https://huggingface.co/datasets/PeacefulData/HyPoradise-pilot/"
       "resolve/main/data/test-00000-of-00001.parquet")
SHA = "b59b719d87d6085653689e092d19d693ac58d239cd25764c8f0999a09b4ebc15"


def edits(ref, hyp):
    # Word-level Levenshtein distance.
    row = list(range(len(hyp) + 1))
    for i, word in enumerate(ref, 1):
        new = [i]
        for j, other in enumerate(hyp, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j-1] + (word != other)))
        row = new
    return row[-1]


def normalize(s):
    return " ".join(s.lower().split())


def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        print("Warning: data snapshot differs from the pilot.")
    rows = duckdb.read_parquet(str(path)).project("source,hypothesis,transcription").fetchall()
    counts = defaultdict(Counter)
    missing = 0
    for source, candidates, reference in rows:
        if not reference or normalize(reference) == "placeholder for ground-truth transcription":
            missing += 1
            continue
        assert len(candidates) == 5
        ref = normalize(reference)
        options = [normalize(s) for s in candidates]
        freq = Counter(options)
        # Mode of exact strings. Break ties by earliest list position.
        mode = max(options, key=freq.get)
        part = 1 < len(freq) < 5
        strict = part and freq[mode] >= 3
        metrics = dict(n=1, repeat=len(freq) < 5, identical=len(freq)==1,
                       partial=part, strict=strict,
                       majority_correct=strict and mode==ref,
                       minority_correct=strict and 0<freq[ref]<3,
                       absent=strict and ref not in freq)
        if part:
            metrics.update(first_em=options[0]==ref, mode_em=mode==ref,
                           changed=mode!=options[0], can_match=ref in freq,
                           words=len(ref.split()), first_ed=edits(ref.split(), options[0].split()),
                           mode_ed=edits(ref.split(), mode.split()))
        counts["ALL"].update(metrics)
        counts[source].update(metrics)
    print("Raw rows:", len(rows), "excluded reference placeholders or empty:", missing)
    print("Rows grouped by source. EM and WER use only partially repeated lists.")
    for name, c in sorted(counts.items()):
        assert c["strict"] == c["majority_correct"] + c["minority_correct"] + c["absent"]
        print(name, dict(c))
        if c["partial"] and c["words"]:
            print("  First vs mode: EM {:.2%} vs {:.2%}, corpus WER {:.2%} vs {:.2%}".format(
                c["first_em"]/c["partial"], c["mode_em"]/c["partial"],
                c["first_ed"]/c["words"], c["mode_ed"]/c["words"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args()
    if args.path:
        audit(args.path)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "test.parquet"
            urlretrieve(URL, dest)
            audit(dest)
