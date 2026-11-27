import unittest

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from autopilotops.api import Order, Run, app, engine
from autopilotops.invoices import INSTRUCTION


class PostgresIntegration(unittest.TestCase):
    def test_checkpoint_resume_and_artifact_gate(self):
        with TestClient(app) as client:
            token = client.post("/demo/sessions").json()["token"]
            headers = {"Authorization": f"Bearer {token}"}
            item = client.post("/demo/runs/checkpointed-invoice",
                               json={"instruction": INSTRUCTION}, headers=headers)
            self.assertEqual(item.status_code, 201)
            path = "/demo/runs/" + item.json()["id"]
            stages = []
            for stage in ("download", "validate", "export", "verify"):
                if stage == "verify":
                    self.assertEqual(client.get(path + "/report", headers=headers).status_code, 404)
                result = client.post(path + "/resume", headers=headers).json()
                stages.append(stage)
                self.assertEqual(client.get(path, headers=headers).json()["completed"], stages)
                self.assertEqual(result["completed"], stages)
            self.assertEqual(result["verification"]["total"], "157.75")
            self.assertEqual(client.post(path + "/resume", headers=headers).json(), result)
            self.assertTrue(client.get(path + "/report", headers=headers).content.startswith(b"PK"))

    def test_workbook_isolation_and_idempotent_approval(self):
        with TestClient(app) as client:
            def session():
                return {"Authorization": "Bearer " + client.post("/demo/sessions").json()["token"]}

            first, second = session(), session()
            self.assertEqual(client.get("/ready").json()["revision"], "0001")
            invoice = client.post("/demo/runs/invoice", json={"instruction": INSTRUCTION}, headers=first)
            self.assertEqual(invoice.status_code, 201)
            self.assertEqual(invoice.json()["verification"]["total"], "157.75")
            path = "/demo/runs/" + invoice.json()["id"] + "/report"
            self.assertEqual(client.get(path, headers=second).status_code, 404)
            self.assertTrue(client.get(path, headers=first).content.startswith(b"PK"))

            def request():
                response = client.post("/demo/runs/order", json={"sku": "DEMO-DESK", "quantity": 2}, headers=first)
                self.assertEqual(response.status_code, 201)
                run = response.json()
                self.assertEqual(run["status"], "awaiting_approval")
                return run["id"]

            run_id = request()
            path = "/demo/runs/" + run_id + "/decision"
            approve = {"decision": "approve"}
            self.assertEqual(client.post(path, headers=second, json=approve).status_code, 404)
            with Session(engine()) as db:
                self.assertIsNone(db.get(Order, run_id))
            first_approval = client.post(path, headers=first, json=approve)
            self.assertEqual(first_approval.status_code, 200)
            self.assertEqual(client.post(path, headers=first, json=approve).json(), first_approval.json())
            with Session(engine()) as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(Order).where(Order.run_id == run_id)), 1)
            rejected = request()
            self.assertEqual(client.post(f"/demo/runs/{rejected}/decision", headers=first,
                                         json={"decision": "reject"}).json()["status"], "rejected")
            expired = request()
            with Session(engine()) as db:
                row = db.get(Run, expired)
                row.details = {**row.details, "approval_expires": 0}
                db.commit()
            self.assertEqual(client.post(f"/demo/runs/{expired}/decision", headers=first, json=approve).status_code, 409)
            with Session(engine()) as db:
                self.assertIsNone(db.get(Order, expired))
