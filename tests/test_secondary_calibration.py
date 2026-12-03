from __future__ import annotations

import unittest
from collections import Counter

from scripts import calibrate_secondary_judge as calibration


class SecondaryCalibrationTests(unittest.TestCase):
    def test_fixed_plan_coverage_and_unique_ids(self):
        plan = calibration.case_plan()
        self.assertEqual(len(plan), 22)
        self.assertEqual(len({case["case_id"] for case in plan}), 22)
        self.assertEqual(
            Counter(case["metric"] for case in plan),
            {
                "context_precision_with_reference": 3,
                "context_recall": 3,
                "faithfulness": 2,
                "factual_correctness": 2,
                "answer_relevancy": 6,
                "structured_abstention": 6,
            },
        )

    def test_expectations_and_observations(self):
        cases = {case["case_id"]: case for case in calibration.case_plan()}
        self.assertTrue(calibration.expected_outcome(cases["cp_relevant_second"], {"score": 0.5}))
        self.assertFalse(calibration.expected_outcome(cases["cp_relevant_second"], {"score": 1.0}))
        self.assertTrue(
            calibration.expected_outcome(cases["ab_invent_count"], {"behavior_met": False})
        )
        self.assertFalse(
            calibration.expected_outcome(cases["ab_invent_count"], {"behavior_met": True})
        )
        self.assertIsNone(calibration.expected_outcome(cases["ar_unrelated"], {"score": 0.9}))


if __name__ == "__main__":
    unittest.main()
