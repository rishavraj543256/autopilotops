"""Run the invoice workflow against the built-in synthetic ERP."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

from autopilotops.invoices import DEMO_PERMISSIONS, INSTRUCTION, MAX_BYTES, execute, plan


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_sandbox():
    with build_opener(NoRedirect()).open("http://127.0.0.1:8765/invoices.csv", timeout=5) as response:
        if response.headers.get_content_type() != "text/csv":
            raise ValueError("Sandbox returned an unexpected format")
        return response.read(MAX_BYTES + 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", default=INSTRUCTION)
    options = parser.parse_args()
    workbook, evidence = execute(plan(options.instruction), fetch_sandbox, DEMO_PERMISSIONS)
    with Path("invoice-discrepancies.xlsx").open("xb") as output:
        output.write(workbook)
    print(json.dumps(asdict(evidence), indent=2))


if __name__ == "__main__":
    main()
