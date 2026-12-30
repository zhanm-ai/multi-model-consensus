import unittest
from phase5 import plus
from test_phase5 import synthetic


class PilotPlus(unittest.TestCase):
    def test_curve(self):
        self.assertEqual(plus.curve([(2, 1), (1, 1), (1, 0)]), [0, 1, 1.5, 2])
        stats = plus.evaluate([[(0, 0), (0, 1)]]*2)
        self.assertEqual(stats["aurc"], .5)
        self.assertEqual(stats["curve"][0]["recall"], .5)

    def test_pilot(self):
        rows = [plus.a.extract(*synthetic(i)) for i in range(100)]
        for i, row in enumerate(rows):
            row["clip"] = str(i)
        data = plus.summarize(rows)
        self.assertEqual(sum(data["loo_best_counts"]), 100)
        ref = plus.a.report(rows, plus.a.fit(rows), 0)["review"]
        for k in (10, 20):
            for name, expected in ref[k]["policies"].items():
                actual = data["policies"][name]["curve"][k-1]
                self.assertAlmostEqual(actual["recall"], expected["recall"])
                self.assertAlmostEqual(actual["precision"], expected["precision"])
        self.assertEqual(data["policies"]["M2_M12"]["calls_per_pair"], 2)
        self.assertEqual(data["policies"]["blend_E"]["calls_per_pair"], 6)
        for key in ("M2_veto", "M2_M12", "M2_split"):
            self.assertEqual(data["policies"][key]["error_rate"],
                             data["policies"]["M2_random"]["error_rate"])
