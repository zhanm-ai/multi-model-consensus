"""Root-level offline checks for the reported aggregates and exploratory diagnostics."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

import pilot_audit as audit


class AuditTests(unittest.TestCase):
    def test_snapshot(self):
        snapshot = json.loads(audit.SUMMARY.read_text(encoding="utf-8"))
        with redirect_stdout(StringIO()):
            result = audit.check_summary(snapshot)
        self.assertAlmostEqual(result[10], 100 * 5 / 14.5)
        self.assertAlmostEqual(result[20], 100 * (6.5 + 7 * 8 / 87) / 14.5)
        snapshot["metrics_pct"]["C"]["all_wrong"] = 9
        with self.assertRaises(ValueError):
            audit.check_summary(snapshot)

    def test_rotation_and_order(self):
        # Anchor = M2, its second relative vote is M3.
        row = {"anchor": 1, "y": 1, "C": {"votes": [[1, -1, 1], [1, 1, -1]]}}
        self.assertEqual(audit.preference(row, "C", 0), (1, -1))
        self.assertEqual(audit.preference(row, "C", 1), (1, 1))
        self.assertEqual(audit.preference(row, "C", 2), (-1, 1))
        self.assertEqual(audit.order_counts([row], "C"), (0, 1, 0, 0))

    def test_review_cutoff_ties(self):
        # Three synthetic rows. Flip once, always wrong once, always correct once.
        blocks = []
        for pred in ((1, -1), (-1, -1), (1, 1)):
            row = {"y": 1, "M2": {"pred": pred}}
            for arm in ("F", "C", "E"):
                row[arm] = {"pred": pred, "votes": [[t]*3 for t in pred]}
            blocks.append(audit.metrics(row))
        total, found = audit.review(blocks, 1)
        self.assertEqual(total, 1.5)
        self.assertEqual(found, [.5] * 5)
        _, found = audit.review(blocks, 2)
        self.assertEqual(found[audit.POLICIES.index("F_swap")], 1)


if __name__ == "__main__":
    unittest.main()
