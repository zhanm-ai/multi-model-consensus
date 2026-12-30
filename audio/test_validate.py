import unittest
from phase5 import validate as v
from test_phase5 import synthetic


class Validation(unittest.TestCase):
    def test_priority_ties(self):
        self.assertEqual(v.missed(10, 4, 0, 0, 5), 2)
        self.assertEqual(v.missed(10, 4, 10, 4, 5), 2)
        self.assertEqual(v.missed(10, 4, 2, 2, 6), 1)
        self.assertEqual(v.missed(10, 4, 4, 2, 2), 3)

    def test_comparisons(self):
        sample = [v.a.extract(*synthetic(i)) for i in range(100)]
        stats = v.analyze(sample, 20)
        self.assertEqual(stats, v.analyze(sample, 20))
        tab = stats["policies"]
        self.assertEqual(len(tab), 13)
        for i in range(1, 4):
            for j in range(1, 4):
                if i == j:
                    continue
                key = f"M{i}_with_M{j}"
                self.assertEqual(tab[key]["error_pct"], tab[f"M{i}_random"]["error_pct"])
                for o in range(2):
                    self.assertEqual(tab[key]["counts_by_order"][o][2],
                                     tab[f"M{j}_with_M{i}"]["counts_by_order"][o][2])
        self.assertAlmostEqual(tab["M2_random"]["missed_per100"][10],
                               .9*tab["M2_random"]["error_pct"])
