"""LangGraph orchestration for the approved, read-only invoice plan."""
from collections.abc import Callable
from time import sleep
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from autopilotops.invoices import Audit, Verification, audit, plan, verify_report, write_report


class InvoiceState(TypedDict, total=False):
    instruction: str
    source: bytes
    validation: Audit
    workbook: bytes
    verification: Verification
    completed: list[str]
    recovery: list[dict]


def build_graph(fetch: Callable[[], bytes]):
    def validate_plan(state: InvoiceState):
        selected = plan(state["instruction"])
        return {"completed": [], "instruction": state["instruction"]} if selected else {}

    def download(state: InvoiceState):
        retries = []
        for attempt in range(1, 4):
            try:
                return {"source": fetch(), "completed": [*state["completed"], "download"], "recovery": retries}
            except (TimeoutError, ConnectionError) as error:
                if attempt == 3:
                    raise
                delay = 0.05 * 2 ** (attempt - 1)
                retries.append({"attempt": attempt, "category": type(error).__name__, "delay": delay})
                sleep(delay)
        raise AssertionError("unreachable")

    def validate(state: InvoiceState):
        return {"validation": audit(state["source"]), "completed": [*state["completed"], "validate"]}

    def export(state: InvoiceState):
        return {"workbook": write_report(state["validation"]), "completed": [*state["completed"], "export"]}

    def verify(state: InvoiceState):
        evidence = verify_report((state["workbook"], state["validation"]))
        return {"verification": evidence, "completed": [*state["completed"], "verify"]}

    graph = StateGraph(InvoiceState)
    stages = (("plan", validate_plan), ("download", download), ("validate", validate),
              ("export", export), ("verify", verify))
    previous = START
    for name, action in stages:
        graph.add_node(name, action)
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()
