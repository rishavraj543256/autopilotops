"""Opt-in live inference test. Start a local Ollama server and pull the model first."""
import json
import os
import time
import unittest

from autopilotops.invoices import PLAN
from autopilotops.planning import Ollama, assisted_plan


class LiveOllamaIntegration(unittest.TestCase):
    def test_local_model_selects_registry_validated_workflow(self):
        model = os.environ.get("AUTOPILOTOPS_OLLAMA_MODEL", "qwen2.5:0.5b")
        started = time.perf_counter()
        result = assisted_plan(
            "Download pending invoices, find duplicates, validate amounts and create a discrepancy report.",
            Ollama(model),
        )
        duration = time.perf_counter() - started
        self.assertEqual(result, PLAN)
        print(json.dumps({"planning_mode": "local Ollama", "model": model,
                          "case": "structured_invoice_plan", "passed": True,
                          "seconds": round(duration, 3), "tools": [tool.value for tool in result]}))
