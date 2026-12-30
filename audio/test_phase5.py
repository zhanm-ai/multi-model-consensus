"""No external data or remote connections. Run from audio/ via python -m unittest -v."""
from itertools import product
import json
from pathlib import Path
import unittest

import protocol
import report
from phase5 import offline as audit


def synthetic(i, all_good=False):
    row = dict(id=str(i), ds=("clotho", "audiocaps")[i % 2], clip=str((i % 2, i//4)),
               anchor=i % 3, y=1, votes=[1]*4, candidates=["bird", "rain"],
               refs=["bird", "bird calls", "rain", "rain falls", "bird song"],
               sets=[[0, 1, 2], [0, 3, 4], [1, 2, 3], [0, 1, 2, 3, 4]])
    choices = {job["id"]: 1 if all_good or (i*3+j*7) % 11 < 6 else -1
               for j, job in enumerate(protocol.jobs([row]))}
    return dict(report.score(row, choices), anchor=i % 3), row


class PhaseFive(unittest.TestCase):
    def test_tier_equivalence(self):
        for v in product((-1, 1), repeat=3):
            f = 1 if sum(v) > 0 else -1
            tier = int(len(set(v)) > 1) + int(f != v[1])
            self.assertEqual(tier, (0, 1, 2, 1)[audit.pattern(v)])
            self.assertEqual(tier, 2 - abs(v[0]+2*v[1]+v[2])/2)
            self.assertEqual(audit.pattern(v), audit.pattern(tuple(-x for x in v)))

    def test_crossing(self):
        for a, b, c, d in product((0, 1), repeat=4):
            g = audit.crossed(a, b, c, d)
            self.assertEqual(g, a*c + b*d - a*d - b*c)
            self.assertEqual(g, audit.crossed(1-a, 1-b, 1-c, 1-d))
        record, spec = synthetic(1, True)
        record["D"]["votes"][0][1:] = [-1, -1]
        record["E"]["votes"][0][1:] = [-1, -1]
        record["E"]["pred"][0] = record["D"]["pred"][0] = -1
        row = audit.extract(record, spec)
        self.assertEqual(row["obs"][0]["blocks"], (1, 1))
        self.assertEqual(audit.report([row], audit.fit([row]), 0)["paired"]
                         ["G_same_minus_cross"]["delta"], .25)

    def test_same_as_phase_four(self):
        examples = [synthetic(i) for i in range(100)]
        before = [audit.old.prepare(rec) for rec, _ in examples]
        _, errors, hits = audit.old.measures(before)
        observations = [audit.extract(*ex) for ex in examples]
        rates = audit.fit(observations)
        stats = audit.report(observations, rates, 5)
        self.assertEqual(stats, audit.report(observations, rates, 5))
        for k in (10, 20):
            metrics = stats["review"][k]["policies"]
            for j, name in enumerate(audit.old.NAMES):
                self.assertAlmostEqual(metrics[name]["recall"], hits[k][j]/errors)
                self.assertAlmostEqual(metrics[name]["precision"], hits[k][j]/(2*k))
            self.assertAlmostEqual(metrics["random"]["recall"], k/100)
        self.assertEqual(stats["paired"]["R10 P+E minus P+C"]["valid_draws"], 5)

    def test_labels_do_not_rank_test(self):
        record, spec = synthetic(3)
        rates = [0, 3, 2, 1]
        for o in (0, 1):
            ob = audit.extract(record, spec)["obs"][o]
            record["y"] *= -1
            other = audit.extract(record, spec)["obs"][o]
            self.assertEqual(ob["err"], 1-other["err"])
            self.assertEqual(audit.ranked(ob, rates), audit.ranked(other, rates))

    def test_no_errors_no_recall(self):
        samples = [audit.extract(*synthetic(i, True)) for i in range(11)]
        result = audit.report(samples, audit.fit(samples), 3)
        self.assertIsNone(result["review"][10]["policies"]["tier"]["recall"])
        self.assertEqual(result["paired"]["R10 tier minus F"]["valid_draws"], 0)
        self.assertIsNone(result["paired"]["R10 P+E minus P+C"]["ci95"])

    def test_archive_units(self):
        ref = json.loads((Path(__file__).parent / "phase4/results.json").read_text(encoding="utf-8"))
        n = ref["orders"] * ref["pairs"]
        self.assertEqual(list(map(sum, zip(*ref["tiers_wrong_total"].values()))), [ref["F_wrong"], n])
        for tag, table in ref["strategies_recall_precision"].items():
            self.assertEqual(set(table), set(audit.old.NAMES))
            for r, p in table.values():
                self.assertAlmostEqual(r*ref["F_wrong"], p*2*int(tag[1:]), delta=.36)
            for key, (est, lo, hi) in ref["contrasts_estimate_lo_hi"][tag].items():
                a, b = key.split(" minus ")
                self.assertAlmostEqual(table[a][0]-table[b][0], est, delta=.011)
                self.assertLessEqual(lo, est)
                self.assertLessEqual(est, hi)
        for obj in ref["joint_wrong"].values():
            self.assertEqual(obj["diff"][0], (obj["E"]-obj["C"])*100/n)
        self.assertEqual([x["total"] for x in ref["F_unanimous_alerts"].values()], [11, 133])
