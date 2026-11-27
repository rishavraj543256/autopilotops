"""Run the invoice workflow against the built-in synthetic ERP."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from autopilotops.invoices import DEMO_PERMISSIONS, INSTRUCTION, MAX_BYTES, execute, plan


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_sandbox():
    with build_opener(ProxyHandler({}), NoRedirect()).open("http://127.0.0.1:8765/invoices.csv", timeout=5) as response:
        if response.headers.get_content_type() != "text/csv":
            raise ValueError("Sandbox returned an unexpected format")
        return response.read(MAX_BYTES + 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", default=INSTRUCTION)
    parser.add_argument("--browser", action="store_true", help="Use the LangGraph and Chromium engineering path")
    parser.add_argument("--ollama-model", help="Use optional loopback Ollama to select an approved plan")
    options = parser.parse_args()
    instruction = options.instruction
    mode = "deterministic"
    if options.ollama_model:
        from autopilotops.planning import Ollama, assisted_plan

        assisted_plan(instruction, Ollama(options.ollama_model))
        instruction = INSTRUCTION
        mode = "local Ollama"
    if options.browser:
        from autopilotops.browser import fetch_with_browser
        from autopilotops.graph import build_graph

        state = build_graph(fetch_with_browser).invoke({"instruction": instruction})
        workbook, evidence = state["workbook"], state["verification"]
    else:
        workbook, evidence = execute(plan(instruction), fetch_sandbox, DEMO_PERMISSIONS)
    with Path("invoice-discrepancies.xlsx").open("xb") as output:
        output.write(workbook)
    print(json.dumps({"planning_mode": mode, **asdict(evidence)}, indent=2))


if __name__ == "__main__":
    main()
