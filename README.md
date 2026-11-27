# AutoPilotOps

The local invoice scenario uses deterministic planning and a read-only synthetic ERP. It normalizes invoice IDs, validates dates and monetary amounts, flags duplicates, and exports an Excel discrepancy report. The workflow reopens the workbook, verifies records and totals, and prints a SHA-256 digest. The CLI uses a fixed loopback endpoint and rejects redirects.

Install dependencies with `python -m pip install -r requirements.txt`. Run `python -m autopilotops.sandbox` in one terminal and `python -m autopilotops` in another. The command creates `invoice-discrepancies.xlsx` in the current directory. It refuses to overwrite an existing report.

Run `python -m unittest discover -s tests -v`.

The current planner accepts one supported instruction. The engineering integration uses LangGraph with a dedicated Chromium context and a fixed allowlist for the loopback ERP. Install `requirements-full.txt`, run `python -m playwright install chromium`, then run `python -m unittest discover -s tests -p full_integration.py -v` to exercise that path. The basic CLI uses HTTP.

Persistent execution state, approvals, additional scenarios, the web dashboard, and public hosting are pending.

### Offline benchmark

Run `python benchmark.py` to measure validation, workbook generation, and reopening the workbook for verification. A Windows 11 run with Python 3.14.3 measured 0.0830 s for 100 rows and 0.6157 s for 1,000 rows. These timings exclude browser startup, HTTP and disk writes.
