"""The only file that talks to a model provider.

complete() sends a system prompt, messages and tools, and returns exactly one tool call.
Swapping providers means writing another class with the same complete() method.
"""
import json
import os
from dataclasses import dataclass

from intake.extract import Spend

DEFAULT_MODEL = "claude-sonnet-5-5"


@dataclass
class Call:
    name: str           # tool the model picked ("" if it picked none)
    args: dict
    text: str = ""      # any words the model wrote before the call
    tokens: int = 0
    cost_usd: float = 0.0


class Claude:
    def __init__(self, model="", client=None, spend=None):
        self.model = model or os.environ.get("WORKER_MODEL") or DEFAULT_MODEL
        self.client = client
        self.spend = spend or Spend()

    def complete(self, system, messages, tools, max_tokens=1024):
        """Newer models reject a forced tool_choice, so it's "auto" plus an instruction, with one nudge if needed."""
        if self.client is None:
            import anthropic

            self.client = anthropic.Anthropic()
        system += "\n\nAlways answer by calling exactly one tool."
        call = self.ask(system, messages, tools, max_tokens)
        if not call.name:
            nudge = messages + [{"role": "assistant", "content": call.text or "(no tool call)"},
                                {"role": "user", "content": "Call exactly one of the tools now."}]
            retry = self.ask(system, nudge, tools, max_tokens)
            retry.tokens += call.tokens
            retry.cost_usd += call.cost_usd
            call = retry
        return call

    def ask(self, system, messages, tools, max_tokens):
        self.spend.check(self.model, len(system + json.dumps(messages)) // 4)
        before = self.spend.total
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            tools=tools,
            tool_choice={"type": "auto"},
            messages=messages,
        )
        self.spend.add(self.model, response.usage)
        tokens = response.usage.input_tokens + response.usage.output_tokens
        text = " ".join(b.text for b in response.content if b.type == "text").strip()
        use = next((b for b in response.content if b.type == "tool_use"), None)
        name, args = (use.name, dict(use.input)) if use else ("", {})
        return Call(name, args, text, tokens, self.spend.total - before)
