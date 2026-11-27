"""Time offline invoice validation, XLSX generation, and revalidation."""
import json
import platform
import time
from decimal import Decimal

from autopilotops.invoices import DEMO_PERMISSIONS, INSTRUCTION, execute, plan


def main():
    results = []
    for size in (100, 1000):
        data = ("invoice_id,vendor,date,amount\n" + "".join(
            f"INV-{index},Synthetic,2026-10-01,12.50\n" for index in range(size)
        )).encode()
        start = time.perf_counter()
        workbook, evidence = execute(plan(INSTRUCTION), lambda: data, DEMO_PERMISSIONS)
        elapsed = time.perf_counter() - start
        assert evidence.accepted_count == size and evidence.discrepancy_count == 0
        assert Decimal(evidence.total) == Decimal("12.50") * size
        results.append({"records": size, "seconds": round(elapsed, 4),
                        "workbook_bytes": len(workbook), "verified_total": evidence.total})
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "results": results}, indent=2))


if __name__ == "__main__":
    main()
