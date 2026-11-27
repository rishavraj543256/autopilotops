# AutoPilotOps

- [Live demo](https://autopilotops-rishavraj.netlify.app/)
- [Production API documentation](https://autopilotops.onrender.com/docs)
- [Passing engineering CI](https://github.com/rishavraj543256/autopilotops/actions/runs/46019601857)
- [Production browser test and screenshot artifact](https://github.com/rishavraj543256/autopilotops/actions/runs/46022012161)

![Production dashboard showing all four committed invoice stages and the verified Excel result](docs/production.jpg)

Production reported Alembic revision `0001`. A live checkpointed run verified three invoices, two discrepancies, and a total of 157.75. Downloaded workbook bytes matched the stored SHA-256 digest. Production checks also covered cross-session denial, repeated approvals and rejections, the five-run quota, PDF text extraction, and inventory discrepancies. Chromium verified the browser download and checked for horizontal overflow at 390 pixels. The separate engineering CI job ran actual Ollama inference with `qwen2.5:0.5b`.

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

The dashboard exposes invoice checkpoints, report downloads, synthetic purchase approvals, PDF text extraction, inventory reconciliation, and deterministic evaluations. In `frontend`, run `npm ci` and `npm run dev`. Set `VITE_API_URL` to the API origin if it differs from localhost. For local PostgreSQL and API, set a URL-safe password in `.env` and run `docker compose up --build`.

The public build uses fixed synthetic payloads and does not launch Chromium, OCR, or Ollama. The engineering tests exercise Chromium, OpenCV, and Tesseract separately. The Ollama job attempts actual inference with a local container. Read [deterministic evaluation results](evaluation-results.json) independently of the model test. All seven measured deterministic cases passed.

```mermaid
flowchart LR
    UI["React dashboard"] --> API["FastAPI"]
    API --> DB[("PostgreSQL: sessions, checkpoints, orders, reports")]
    API --> LAB["Bounded synthetic workflows"]
    CLI["Engineering CLI"] --> GRAPH["LangGraph"]
    GRAPH --> ERP["Playwright and synthetic ERP"]
    GRAPH --> XLSX["Validate, generate, and verify Excel"]
```

Remaining limitations include arbitrary workflow authoring, Excel order ingestion, OCR for scanned PDFs, and exposing engineering screenshots in the dashboard.

### Offline benchmark

Run `python benchmark.py` to measure validation, workbook generation, and reopening the workbook for verification. A Windows 11 run with Python 3.14.3 measured 0.0830 s for 100 rows and 0.6157 s for 1,000 rows. These timings exclude browser startup, HTTP and disk writes.
