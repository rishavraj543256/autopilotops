import json
import unittest
from threading import Thread
from wsgiref.simple_server import make_server

from autopilotops.browser import fetch_with_browser
from autopilotops.graph import build_graph
from autopilotops.invoices import INSTRUCTION, PLAN, SANDBOX_CSV
from autopilotops.planning import assisted_plan
from autopilotops.sandbox import application


class FullIntegration(unittest.TestCase):
    def test_provider_plan_validation_without_model_inference(self):
        class Provider:
            def __init__(self, tools):
                self.tools = tools

            def propose(self, instruction):
                return json.dumps({"tools": self.tools})

        self.assertEqual(assisted_plan(INSTRUCTION, Provider(PLAN)), PLAN)
        for payload in (["shell"], list(reversed(PLAN)), []):
            with self.assertRaises(ValueError):
                assisted_plan(INSTRUCTION, Provider(payload))
        with self.assertRaises(ValueError):
            assisted_plan(INSTRUCTION, Provider(PLAN), frozenset())

    def test_transient_fetch_retries_and_verifies(self):
        attempts = 0

        def fetch():
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise TimeoutError("controlled timeout")
            return SANDBOX_CSV.encode()

        result = build_graph(fetch).invoke({"instruction": INSTRUCTION})
        self.assertEqual(attempts, 3)
        self.assertEqual([item["delay"] for item in result["recovery"]], [0.05, 0.1])
        self.assertEqual(result["verification"].total, "157.75")

    def test_real_chromium_download_and_langgraph_workbook(self):
        with make_server("127.0.0.1", 8765, application) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = build_graph(fetch_with_browser).invoke({"instruction": INSTRUCTION})
                self.assertEqual(result["completed"], ["download", "validate", "export", "verify"])
                self.assertEqual(result["verification"].accepted_count, 3)
                self.assertEqual(result["verification"].total, "157.75")
            finally:
                server.shutdown()
                thread.join()

    def test_unsupported_plan_stops_before_browser(self):
        engine = build_graph(lambda: self.fail("Unexpected browser operation"))
        with self.assertRaises(ValueError):
            engine.invoke({"instruction": "Visit an unapproved site"})
