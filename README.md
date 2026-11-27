# AutoPilotOps

The local invoice scenario uses deterministic planning and a read-only synthetic ERP. It normalizes invoice IDs, validates dates and monetary amounts, flags duplicates, and exports an Excel discrepancy report. The workflow reopens the workbook, verifies records and totals, and prints a SHA-256 digest. The CLI uses a fixed loopback endpoint and rejects redirects.

Install dependencies with `python -m pip install -r requirements.txt`. Run `python -m autopilotops.sandbox` in one terminal and `python -m autopilotops` in another. The command creates `invoice-discrepancies.xlsx` in the current directory. It refuses to overwrite an existing report.

Run `python -m unittest discover -s tests -v`.

The current planner accepts one supported instruction. The engineering integration uses LangGraph with a dedicated Chromium context and a fixed allowlist for the loopback ERP. Install `requirements-full.txt`, run `python -m playwright install chromium`, then run `python -m unittest discover -s tests -p full_integration.py -v` to exercise that path. The basic CLI uses HTTP.

### Database-backed API

Install `requirements-api.txt`, set `DATABASE_URL` to a dedicated PostgreSQL database using the `postgresql+psycopg://` scheme, run `alembic upgrade head`, then start `uvicorn autopilotops.api:app`. Swagger is available at `/docs`.

The invoice endpoint runs LangGraph against an in-process synthetic fixture and persists execution evidence and the verified workbook. The local Chromium path remains separate. Synthetic purchase orders use a five-minute approval window and are stored only after approval. One transaction locks the session and pending run, validates the exact action, and writes one order per run. Repeat decisions return the previous result.

Sessions expire after one hour, permit five runs each, and are capped at 50 active sessions. Artifact access is session-scoped. Expired records are removed when new sessions are admitted. No user-provided URL or executable tool instruction is supported.

For a resumable invoice run, create it through `POST /demo/runs/checkpointed-invoice` and advance it with `POST /demo/runs/{id}/resume`. Each call commits one stage to PostgreSQL. A completed run returns its existing result on replay. The Excel download opens only after verification. This API path uses bounded application checkpoints. The separate Chromium path uses LangGraph.

The local CLI accepts `--ollama-model <installed-model>` to call an existing loopback Ollama server. The structured response may select the fixed invoice plan or be rejected. The registry checks exact tool order and permissions. CI tests the provider contract with fixtures. Live model execution remains unverified.

CV/OCR, Excel order ingestion, PDF and inventory workflows, the dashboard, and public hosting are pending.

### Offline benchmark

Run `python benchmark.py` to measure validation, workbook generation, and reopening the workbook for verification. A Windows 11 run with Python 3.14.3 measured 0.0830 s for 100 rows and 0.6157 s for 1,000 rows. These timings exclude browser startup, HTTP and disk writes.
