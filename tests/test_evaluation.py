import unittest

from autopilotops.evaluation import evaluate


class DeterministicEvaluationTest(unittest.TestCase):
    def test_all_named_cases_pass(self):
        result = evaluate()
        self.assertEqual(result["total"], 7)
        self.assertEqual(result["passed"], result["total"], result["cases"])
        self.assertEqual(result["planning_mode"], "deterministic")
