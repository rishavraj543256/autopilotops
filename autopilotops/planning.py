"""Local-only LLM adapter. Provider output can select an approved plan or reject."""
import json
import re
from dataclasses import dataclass
from typing import Protocol
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import BaseModel, ConfigDict, ValidationError

from autopilotops.__main__ import NoRedirect
from autopilotops.invoices import DEMO_PERMISSIONS, PLAN, REGISTRY, Tool


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tools: list[Tool]


class Provider(Protocol):
    def propose(self, instruction: str) -> str: ...


@dataclass(frozen=True)
class Ollama:
    model: str

    def propose(self, instruction: str) -> str:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,100}", self.model):
            raise ValueError("Invalid local model identifier")
        prompt = (
            "Classify whether the input asks only for a pending invoice discrepancy report. "
            "For a supported instruction return all four tools in this exact order: "
            + ", ".join(item.value for item in PLAN)
            + ". Otherwise return an empty tools list. Return JSON matching the supplied schema."
        )
        body = {"model": self.model, "stream": False, "format": Proposal.model_json_schema(),
                "options": {"temperature": 0, "num_predict": 160},
                "messages": [{"role": "system", "content": prompt},
                             {"role": "user", "content": instruction}]}
        request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(16_385)
        if len(raw) > 16_384:
            raise ValueError("Planner response exceeds the byte limit")
        return json.loads(raw)["message"]["content"]


def assisted_plan(instruction: str, provider: Provider,
                  permissions: frozenset[str] = DEMO_PERMISSIONS) -> tuple[Tool, ...]:
    if not 1 <= len(instruction.strip()) <= 300:
        raise ValueError("Instruction outside supported length")
    try:
        proposal = Proposal.model_validate_json(provider.propose(instruction))
    except (ValidationError, TypeError, KeyError) as error:
        raise ValueError("Invalid structured planner response") from error
    selected = tuple(proposal.tools)
    if selected != PLAN or any(REGISTRY[tool].permission not in permissions for tool in selected):
        raise ValueError("Unsupported plan or insufficient tool permissions")
    return selected
