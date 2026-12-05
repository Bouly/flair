"""Appels à Mistral, tracés dans Langfuse avec leurs jetons et leur coût."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field

from dotenv import load_dotenv
from langfuse import get_client, observe

# Dollars par million de jetons (entrée, sortie) — docs.mistral.ai, lu le 05/12/2026.
PRICES = {"mistral-large-4-0": (0.7, 2.1), "mistral-large": (0.7, 2.1)}
ORCHESTRATOR = "mistral-large-4-0"


@dataclass
class Call:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str
    calls: list[Call] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    cost_usd: float | None = None


def cost(model: str, tokens_in: int, tokens_out: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000


def _text(content) -> str:
    """Le contenu peut être une chaîne ou une liste de morceaux ; on ne garde que le texte."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for chunk in content:
        text = getattr(chunk, "text", None) or (chunk.get("text") if isinstance(chunk, dict) else None)
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts)


def trace_safely(action, **kwargs) -> None:
    """Une panne de traçage ne doit jamais faire tomber une exécution."""
    try:
        getattr(get_client(), action)(**kwargs)
    except Exception:  # noqa: BLE001
        pass


@contextmanager
def span(name: str, as_type: str = "tool", **input_fields):
    """Ouvre une étape dans la trace Langfuse (requête SQL, appel Timestral). Rend un dict à remplir en sortie."""
    output: dict = {}
    try:
        manager = get_client().start_as_current_observation(name=name, as_type=as_type, input=input_fields)
        manager.__enter__()
    except Exception:  # noqa: BLE001
        manager = None
    try:
        yield output
    finally:
        if manager is not None:
            trace_safely("update_current_span", output=output)
            try:
                manager.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass


class MistralLLM:
    def __init__(self):
        from mistralai.client import Mistral

        load_dotenv()
        key = os.environ.get("MISTRAL_API_KEY")
        if not key:
            raise SystemExit("MISTRAL_API_KEY manque dans .env (voir .env.example).")
        self.client = Mistral(api_key=key)
        self.orchestrator = os.environ.get("MISTRAL_MODEL") or ORCHESTRATOR
        self.worker = os.environ.get("MISTRAL_WORKER_MODEL") or self.orchestrator

    @observe(name="mistral.chat", as_type="generation", capture_input=False, capture_output=False)
    def chat(self, messages: list[dict], *, model: str | None = None, tools: list[dict] | None = None,
             json_mode: bool = False, effort: str | None = None) -> Reply:
        model = model or self.orchestrator
        kwargs = {"model": model, "messages": messages, "temperature": 0.1}
        if effort:
            kwargs["reasoning_effort"] = effort          # « low » pour les agents : plus rapide, moins cher
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self.client.chat.complete(**kwargs)
        message = response.choices[0].message
        calls = []
        for call in message.tool_calls or []:
            arguments = call.function.arguments
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments or "{}")
                except ValueError:
                    arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}
            calls.append(Call(call.id, call.function.name, arguments))
        usage = response.usage
        tokens_in = getattr(usage, "prompt_tokens", 0) or 0
        tokens_out = getattr(usage, "completion_tokens", 0) or 0
        reply = Reply(_text(message.content), calls, tokens_in, tokens_out, model, cost(model, tokens_in, tokens_out))
        details = {"input": tokens_in, "output": tokens_out}
        trace_safely(
            "update_current_generation", model=model, input=messages,
            output={"content": reply.content, "tool_calls": [{"name": c.name, "arguments": c.arguments} for c in calls]},
            usage_details=details,
            cost_details=None if reply.cost_usd is None else {"total": reply.cost_usd},
        )
        return reply
