"""PostgreSQL-backed synthetic invoice and approval service."""
import hashlib
import os
import secrets
import time
from decimal import Decimal
from dataclasses import asdict
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import JSON, ForeignKey, LargeBinary, String, create_engine, delete, func, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from autopilotops.graph import build_graph
from autopilotops.automation import extract_invoice_pdf, inventory_audit, sample_pdf
from autopilotops.evaluation import evaluate
from autopilotops.invoices import SANDBOX_CSV, Audit, audit, plan, verify_report, write_report


class Base(DeclarativeBase):
    pass


class DemoSession(Base):
    __tablename__ = "demo_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires: Mapped[int] = mapped_column(index=True)
    remaining: Mapped[int]


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("demo_sessions.digest", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict] = mapped_column(JSON)
    artifact: Mapped[bytes | None] = mapped_column(LargeBinary)


class Order(Base):
    __tablename__ = "synthetic_orders"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    sku: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[int]


class PlanRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=300)


class OrderRequest(BaseModel):
    sku: Literal["DEMO-CHAIR", "DEMO-DESK"]
    quantity: int = Field(ge=1, le=20, strict=True)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]


app = FastAPI(title="AutoPilotOps Synthetic Lab")
app.add_middleware(CORSMiddleware,
                   allow_origins=[item.strip() for item in os.getenv("CORS_ORIGINS", "").split(",") if item.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer()


@lru_cache
def engine():
    return create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def database():
    with Session(engine()) as db:
        yield db


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def owner(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    return digest(credentials.credentials)


def active_session(db: Session, identity: str, *, lock: bool = False):
    query = select(DemoSession).where(DemoSession.digest == identity, DemoSession.expires > int(time.time()))
    session = db.scalar(query.with_for_update() if lock else query)
    if session is None:
        raise HTTPException(401, "Invalid or expired session")
    return session


def consume(db: Session, identity: str):
    session = active_session(db, identity, lock=True)
    if session.remaining == 0:
        raise HTTPException(429, "Run quota exhausted")
    session.remaining -= 1


def get_owned_run(db: Session, identity: str, run_id: str, *, lock: bool = False):
    active_session(db, identity, lock=lock)
    query = select(Run).where(Run.id == run_id, Run.owner == identity)
    execution = db.scalar(query.with_for_update() if lock else query)
    if execution is None:
        raise HTTPException(404, "Run not found")
    return execution


def response(run: Run):
    return {"id": run.id, "status": run.status, "artifact_available": run.artifact is not None, **run.details}


@app.post("/demo/runs/document", status_code=201)
def document_run(identity: str = Depends(owner), db: Session = Depends(database)):
    consume(db, identity)
    document = sample_pdf()
    execution = Run(id=secrets.token_hex(16), owner=identity, status="completed",
                    details={"execution_mode": "synthetic PDF text extraction",
                             "document": extract_invoice_pdf(document),
                             "source_sha256": hashlib.sha256(document).hexdigest()})
    db.add(execution)
    db.commit()
    return response(execution)


@app.post("/demo/runs/inventory", status_code=201)
def inventory_run(identity: str = Depends(owner), db: Session = Depends(database)):
    consume(db, identity)
    differences = inventory_audit([("DEMO-CHAIR", 12), ("DEMO-DESK", 5)],
                                  [("demo chair", 10), ("demo desk", 7)])
    execution = Run(id=secrets.token_hex(16), owner=identity, status="completed",
                    details={"execution_mode": "synthetic inventory reconciliation", "differences": differences})
    db.add(execution)
    db.commit()
    return response(execution)


@app.get("/ready")
def ready(db: Session = Depends(database)):
    return {"ready": True, "revision": db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()}


@app.get("/demo/evaluation")
@lru_cache(maxsize=1)
def evaluation_results():
    return evaluate()


@app.post("/demo/sessions", status_code=201)
def create_session(db: Session = Depends(database)):
    now = int(time.time())
    db.execute(text("SELECT pg_advisory_xact_lock(30740123)"))
    db.execute(delete(DemoSession).where(DemoSession.expires <= now))
    if db.scalar(select(func.count()).select_from(DemoSession)) >= 50:
        raise HTTPException(429, "Demo capacity reached")
    token = secrets.token_urlsafe(32)
    db.add(DemoSession(digest=digest(token), expires=now + 3600, remaining=5))
    db.commit()
    return {"token": token, "expires_in": 3600}


@app.post("/demo/runs/invoice", status_code=201)
def run_invoice(body: PlanRequest, identity: str = Depends(owner), db: Session = Depends(database)):
    try:
        selected = plan(body.instruction)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    consume(db, identity)
    state = build_graph(lambda: SANDBOX_CSV.encode()).invoke({"instruction": body.instruction})
    execution = Run(id=secrets.token_hex(16), owner=identity, status="completed",
                    details={"planning_mode": "deterministic", "execution_mode": "in-process synthetic fixture",
                             "tools": [tool.value for tool in selected], "completed": state["completed"],
                             "recovery": state["recovery"],
                             "verification": asdict(state["verification"])}, artifact=state["workbook"])
    db.add(execution)
    db.commit()
    return response(execution)


@app.post("/demo/runs/checkpointed-invoice", status_code=201)
def queue_invoice(body: PlanRequest, identity: str = Depends(owner), db: Session = Depends(database)):
    try:
        selected = plan(body.instruction)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    consume(db, identity)
    execution = Run(id=secrets.token_hex(16), owner=identity, status="pending",
                    details={"planning_mode": "deterministic",
                             "execution_mode": "checkpointed synthetic fixture",
                             "tools": [tool.value for tool in selected], "completed": []})
    db.add(execution)
    db.commit()
    return response(execution)


@app.post("/demo/runs/{run_id}/resume")
def resume_invoice(run_id: str, identity: str = Depends(owner), db: Session = Depends(database)):
    """Advance one committed stage, serializing concurrent requests for the same run."""
    execution = get_owned_run(db, identity, run_id, lock=True)
    details = dict(execution.details)
    if details.get("execution_mode") != "checkpointed synthetic fixture":
        raise HTTPException(409, "Run does not support checkpoint resumption")
    if execution.status == "completed":
        return response(execution)
    completed = details["completed"]
    if not completed:
        details["source"] = SANDBOX_CSV
        stage = "download"
    elif completed == ["download"]:
        result = audit(details["source"].encode())
        details["validation"] = {"accepted": result.accepted, "discrepancies": result.discrepancies,
                                 "total": str(result.total)}
        stage = "validate"
    else:
        snapshot = details["validation"]
        result = Audit(tuple(map(tuple, snapshot["accepted"])), tuple(map(tuple, snapshot["discrepancies"])),
                       Decimal(snapshot["total"]))
        if completed == ["download", "validate"]:
            execution.artifact = write_report(result)
            stage = "export"
        else:
            details["verification"] = asdict(verify_report((execution.artifact, result)))
            stage = "verify"
            execution.status = "completed"
    details["completed"] = [*completed, stage]
    execution.details = details
    db.commit()
    return response(execution)


@app.post("/demo/runs/order", status_code=201)
def request_order(body: OrderRequest, identity: str = Depends(owner), db: Session = Depends(database)):
    consume(db, identity)
    execution = Run(id=secrets.token_hex(16), owner=identity, status="awaiting_approval",
                    details={"action": body.model_dump(), "approval_expires": int(time.time()) + 300})
    db.add(execution)
    db.commit()
    return response(execution)


@app.post("/demo/runs/{run_id}/decision")
def decide(run_id: str, body: Decision, identity: str = Depends(owner), db: Session = Depends(database)):
    execution = get_owned_run(db, identity, run_id, lock=True)
    if execution.status != "awaiting_approval":
        if execution.details.get("decision") == body.decision:
            return response(execution)
        raise HTTPException(409, "Approval is no longer pending")
    if execution.details["approval_expires"] <= time.time():
        execution.status = "expired"
        db.commit()
        raise HTTPException(409, "Approval expired")
    details = {**execution.details, "decision": body.decision, "decided_at": int(time.time())}
    if body.decision == "approve":
        action = OrderRequest.model_validate(execution.details["action"])
        db.add(Order(run_id=execution.id, **action.model_dump()))
        execution.status = "completed"
        details["sandbox_order_id"] = execution.id
    else:
        execution.status = "rejected"
    execution.details = details
    db.commit()
    return response(execution)


@app.get("/demo/runs/{run_id}")
def get_run(run_id: str, identity: str = Depends(owner), db: Session = Depends(database)):
    return response(get_owned_run(db, identity, run_id))


@app.get("/demo/runs/{run_id}/report")
def download(run_id: str, identity: str = Depends(owner), db: Session = Depends(database)):
    execution = get_owned_run(db, identity, run_id)
    if execution.artifact is None or execution.status != "completed":
        raise HTTPException(404, "Report not found")
    return Response(execution.artifact,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="invoice-discrepancies.xlsx"',
                             "Cache-Control": "no-store"})
