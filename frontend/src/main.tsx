import { useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const instructionText = "Download pending invoices, identify duplicates, validate amounts, and generate a discrepancy report";
const stages = [
  ["download", "Read invoice batch", "Capture the fixed synthetic ERP source."],
  ["validate", "Validate records", "Normalize IDs and check dates, amounts, and duplicates."],
  ["export", "Generate workbook", "Write accepted records and discrepancies to Excel."],
  ["verify", "Verify workbook", "Reopen the artifact and compare totals and row evidence."],
] as const;

type Run = {
  id: string;
  status: string;
  artifact_available: boolean;
  completed?: string[];
  tools?: string[];
  planning_mode?: string;
  execution_mode?: string;
  source?: string;
  validation?: { accepted: Array<Array<string>>; discrepancies: Array<[number, string, string]>; total: string };
  verification?: { accepted_count: number; discrepancy_count: number; total: string; sha256: string };
  recovery?: Array<{ attempt: number; category: string; delay: number }>;
  action?: { sku: string; quantity: number };
  approval_expires?: number;
  decision?: string;
  sandbox_order_id?: string;
  document?: Record<string, string>;
  source_sha256?: string;
  differences?: Array<Record<string, string | number>>;
};

function readSession(key: string) {
  try { return window.sessionStorage.getItem(key) ?? ""; } catch { return ""; }
}

function saveSession(key: string, value: string) {
  try { window.sessionStorage.setItem(key, value); } catch { /* The active tab can still operate without storage. */ }
}

async function request(path: string, token = "", body?: unknown) {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(API + path, {
    method: body === undefined ? "GET" : "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(90_000),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : `Request failed (${response.status}).`);
  }
  return response;
}

function App() {
  const [token, setToken] = useState(() => readSession("autopilotops-session"));
  const [runId, setRunId] = useState(() => readSession("autopilotops-run"));
  const [run, setRun] = useState<Run>();
  const [activeStep, setActiveStep] = useState("download");
  const [instruction, setInstruction] = useState(instructionText);
  const [sku, setSku] = useState("DEMO-DESK");
  const [quantity, setQuantity] = useState(2);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [light, setLight] = useState(false);
  const [evaluation, setEvaluation] = useState<unknown>();

  async function perform(label: string, task: () => Promise<void>) {
    setError("");
    setBusy(label);
    try { await task(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Unexpected request failure."); }
    finally { setBusy(""); }
  }

  function remember(item: Run) {
    setRun(item);
    setRunId(item.id);
    saveSession("autopilotops-run", item.id);
  }

  async function begin() {
    const result = await request("/demo/sessions", "", {});
    const next = (await result.json()).token as string;
    setToken(next);
    setRun(undefined);
    setRunId("");
    saveSession("autopilotops-session", next);
    saveSession("autopilotops-run", "");
  }

  async function queue() {
    const result = await request("/demo/runs/checkpointed-invoice", token, { instruction });
    remember(await result.json() as Run);
    setActiveStep("download");
  }

  async function advance(all: boolean) {
    for (let attempt = 0; attempt < (all ? 4 : 1); attempt++) {
      const result = await request(`/demo/runs/${runId}/resume`, token, {});
      const updated = await result.json() as Run;
      remember(updated);
      if (updated.completed?.length) setActiveStep(updated.completed.at(-1)!);
      if (updated.status === "completed") break;
    }
  }

  async function decide(decision: "approve" | "reject") {
    const result = await request(`/demo/runs/${runId}/decision`, token, { decision });
    remember(await result.json() as Run);
  }

  async function download() {
    const result = await request(`/demo/runs/${runId}/report`, token);
    const url = URL.createObjectURL(await result.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "invoice-discrepancies.xlsx";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const locked = Boolean(busy);
  const invoice = run?.completed !== undefined;
  const selectedStage = stages.find(([id]) => id === activeStep);

  return <div className={light ? "shell light" : "shell"}>
    <a href="#main" className="skip">Skip to content</a>
    <aside><strong>AutoPilot<span>Ops</span></strong><p className="muted">Automation control room</p>
      <nav aria-label="Console sections">
        <a href="#workflows">Workflow studio</a>
        <a href="#execution">Execution monitor</a>
        <a href="#approvals">Approval center</a>
        <a href="#evidence">Execution evidence</a>
        <a href="#evaluation">Agent evaluation</a>
      </nav>
    </aside>
    <main id="main">
      <header><div><h1>Automation control room</h1><p className="muted">Deterministic planning · Synthetic data · No external business actions</p></div>
        <button type="button" onClick={() => setLight(!light)}>{light ? "Dark theme" : "Light theme"}</button></header>
      {!token && <section><h2>Try the synthetic ERP workflows</h2>
        <p>Inspect each committed invoice checkpoint or approve a synthetic purchase order. Demo sessions allow five runs and expire after one hour.</p>
        <button className="primary" disabled={locked} onClick={() => void perform("Starting demo session", begin)}>Try Live Demo</button>
      </section>}
      {busy && <p role="status" className="notice">{busy}… Free hosting may take a moment to wake.</p>}
      {error && <p role="alert" className="notice error">{error}</p>}
      <section id="workflows">
        <h2>Workflow studio</h2>
        <div className="grid">
          <form onSubmit={event => { event.preventDefault(); void perform("Creating invoice run", queue); }}>
            <h3>Invoice discrepancy report</h3>
            <label>Supported instruction<textarea value={instruction} maxLength={300} required onChange={event => setInstruction(event.target.value)} /></label>
            <button className="primary" disabled={locked || !token}>Create checkpointed run</button>
          </form>
          <div className="control-row">
            {(["document", "inventory"] as const).map(workflow => <button key={workflow} disabled={locked || !token}
              onClick={() => void perform(`Running ${workflow} workflow`, async () => {
                remember(await (await request(`/demo/runs/${workflow}`, token, {})).json() as Run);
              })}>{workflow === "document" ? "Extract synthetic PDF" : "Audit synthetic inventory"}</button>)}
          </div>
          <form onSubmit={event => {
            event.preventDefault();
            void perform("Preparing approval", async () => {
              const result = await request("/demo/runs/order", token, { sku, quantity });
              remember(await result.json() as Run);
            });
          }}>
            <h3>Synthetic purchase order</h3>
            <div className="control-row">
              <label>Item<select value={sku} onChange={event => setSku(event.target.value)}><option>DEMO-DESK</option><option>DEMO-CHAIR</option></select></label>
              <label>Quantity<input type="number" min={1} max={20} required value={Number.isNaN(quantity) ? "" : quantity} onChange={event => setQuantity(event.target.valueAsNumber)} /></label>
            </div>
            <button disabled={locked || !token}>Request approval</button>
          </form>
        </div>
      </section>
      <section id="execution">
        <div className="section-heading"><h2>Execution monitor</h2>
          {token && runId && <button disabled={locked} onClick={() => void perform("Loading saved execution", async () => {
            remember(await (await request(`/demo/runs/${runId}`, token)).json() as Run);
          })}>Load saved run</button>}
        </div>
        {!run && <p className="muted">Create a run to see execution status and checkpoint evidence.</p>}
        {run && <p className="muted"><code>{run.id}</code> · {run.status.replaceAll("_", " ")}{run.execution_mode ? ` · ${run.execution_mode}` : ""}</p>}
        {invoice && run && <>
          <ol className="stages" aria-label="Invoice execution steps">
            {stages.map(([id, label], index) => <li key={id}><button type="button" aria-pressed={activeStep === id} onClick={() => setActiveStep(id)}>
              <span>{index + 1}. {label}</span><small>{run.completed?.includes(id) ? "Committed" : "Pending"}</small>
            </button></li>)}
          </ol>
          <p>{selectedStage?.[2]} <code>{run.tools?.[stages.findIndex(item => item[0] === activeStep)]}</code></p>
          {run.status !== "completed" && <div className="control-row">
            <button disabled={locked} onClick={() => void perform("Committing next stage", () => advance(false))}>Run next stage</button>
            <button className="primary" disabled={locked} onClick={() => void perform("Resuming verified workflow", () => advance(true))}>Run remaining stages</button>
          </div>}
        </>}
      </section>
      <section id="approvals"><h2>Approval center</h2>
        {!run?.action && <p className="muted">Request a synthetic order to review the exact item and quantity.</p>}
        {run?.action && <><p><strong>{run.action.quantity} × {run.action.sku}</strong></p>
          {run.approval_expires && <p className="muted">Approval deadline {new Date(run.approval_expires * 1000).toLocaleTimeString()}</p>}
          {run.status === "awaiting_approval" && <div className="control-row">
            <button className="primary" disabled={locked} onClick={() => void perform("Approving synthetic order", () => decide("approve"))}>Approve order</button>
            <button disabled={locked} onClick={() => void perform("Rejecting synthetic order", () => decide("reject"))}>Reject order</button>
          </div>}
          {run.decision && <p>Decision: {run.decision}</p>}
          {run.sandbox_order_id && <p>Sandbox order <code>{run.sandbox_order_id}</code></p>}
        </>}
      </section>
      <section id="evidence"><h2>Execution evidence</h2>
        <p className="muted">The web demo reads a bounded fixture. Chromium is available in the separate engineering workflow.</p>
        {run?.verification && <><dl className="metrics">
          <div><dt>Accepted</dt><dd>{run.verification.accepted_count}</dd></div>
          <div><dt>Discrepancies</dt><dd>{run.verification.discrepancy_count}</dd></div>
          <div><dt>Verified total</dt><dd>{run.verification.total}</dd></div>
        </dl><details><summary>Artifact SHA-256</summary><code>{run.verification.sha256}</code></details>
        <button className="primary" disabled={locked || !run.artifact_available} onClick={() => void perform("Downloading verified workbook", download)}>Download verified Excel report</button></>}
        {Boolean(run?.validation?.discrepancies.length) && <details><summary>Discrepancy evidence</summary><ul>
          {run?.validation?.discrepancies.map(([line, id, reason]) => <li key={line}>Line {line} · {id || "No ID"} · {reason}</li>)}
        </ul></details>}
        {run?.source && <details><summary>Source snapshot</summary><pre>{run.source}</pre></details>}
        {!!run?.recovery?.length && <details><summary>Recovery events</summary><ul>
          {run.recovery.map(item => <li key={item.attempt}>{item.category} on attempt {item.attempt} · {item.delay} s delay</li>)}
        </ul></details>}
        {run?.document && <><h3>Extracted document</h3><dl>{Object.entries(run.document).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl></>}
        {run?.source_sha256 && <p>Source SHA-256 <code>{run.source_sha256}</code></p>}
        {run?.differences && <><h3>Inventory comparison</h3><ul>{run.differences.map((row, index) =>
          <li key={index}>{Object.entries(row).map(([key, value]) => `${key}: ${value}`).join(" · ")}</li>)}</ul></>}
      </section>
      <section id="evaluation"><h2>Agent evaluation</h2><p className="muted">Results from the server's deterministic evaluation suite.</p>
        <button disabled={locked} onClick={() => void perform("Loading evaluation results", async () => {
          setEvaluation(await (await request("/demo/evaluation")).json());
        })}>Load evaluation results</button>
        {evaluation !== undefined && <pre>{JSON.stringify(evaluation, null, 2)}</pre>}
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<App />);
