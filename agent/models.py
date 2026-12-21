"""The only file that talks to a model provider.

complete() sends a system prompt, messages and tools, and returns exactly one tool call.
Swapping providers means writing another class with the same complete() method.

Caching: the system prompt goes as one block marked cache_control, so tools + system are cached between calls.
Callers may pass user content as blocks and mark the static ones (the Writer's GOAL). Nothing else is marked and
there's no automatic caching: every call ends in content unique to that step.
"""
import json
import os
from dataclasses import dataclass

from intake.extract import Spend

DEFAULT_MODEL = "claude-sonnet-5-5"
RETRY_MAX_TOKENS = 16000    # thinking counts against max_tokens; the most a non-streaming call should ask for


@dataclass
class Call:
    name: str           # tool the model picked ("" if it picked none)
    args: dict
    text: str = ""      # any words the model wrote before the call
    tokens: int = 0     # input (cached or not) + output
    cost_usd: float = 0.0
    stop_reason: str = ""   # why the reply ended: tool_use, end_turn, max_tokens...
    cache_read: int = 0     # usage.cache_read_input_tokens
    cache_write: int = 0    # usage.cache_creation_input_tokens

    def usage_note(self):
        return f"(stop_reason {self.stop_reason}, cache read {self.cache_read}, cache write {self.cache_write})"


class Claude:
    def __init__(self, model="", client=None, spend=None):
        self.model = model or os.environ.get("WORKER_MODEL") or DEFAULT_MODEL
        self.client = client
        self.spend = spend or Spend()

    def complete(self, system, messages, tools, max_tokens=1024):
        """Newer models reject a forced tool_choice, so it's "auto" plus an instruction, with one nudge if needed.
        Thinking counts against max_tokens: a reply cut off there is asked again with more room instead."""
        if self.client is None:
            import anthropic

            self.client = anthropic.Anthropic()
        system += "\n\nAlways answer by calling exactly one tool."
        call = self.ask(system, messages, tools, max_tokens)
        if not call.name:
            if call.stop_reason == "max_tokens":
                retry = self.ask(system, messages, tools, max(max_tokens, RETRY_MAX_TOKENS))
            else:
                nudge = messages + [{"role": "assistant", "content": call.text or "(no tool call)"},
                                    {"role": "user", "content": "Call exactly one of the tools now."}]
                retry = self.ask(system, nudge, tools, max_tokens)
            retry.tokens += call.tokens
            retry.cost_usd += call.cost_usd
            retry.cache_read += call.cache_read
            retry.cache_write += call.cache_write
            call = retry
        return call

    def ask(self, system, messages, tools, max_tokens):
        self.spend.check(self.model, len(system + json.dumps(messages)) // 4)
        before = self.spend.total
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            tool_choice={"type": "auto"},
            messages=messages,
        )
        usage = response.usage
        self.spend.add(self.model, usage)
        read = getattr(usage, "cache_read_input_tokens", 0) or 0
        write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        tokens = usage.input_tokens + read + write + usage.output_tokens
        text = " ".join(b.text for b in response.content if b.type == "text").strip()
        use = next((b for b in response.content if b.type == "tool_use"), None)
        name, args = (use.name, dict(use.input)) if use else ("", {})
        return Call(name, args, text, tokens, self.spend.total - before, response.stop_reason or "", read, write)
