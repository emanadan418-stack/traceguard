"""Ollama LLM adapter – the only place that talks to the model."""
from __future__ import annotations
import json
import re
import time
from typing import Any

import ollama

from traceguard.config import settings


class LLMResponse:
    def __init__(self, content: str, model: str, duration_ms: int):
        self.content = content
        self.model = model
        self.duration_ms = duration_ms

    def extract_json(self) -> dict | list | None:
        """Try to extract a JSON object or array from the response text."""
        # Try direct parse
        try:
            return json.loads(self.content.strip())
        except json.JSONDecodeError:
            pass
        # Find first {...} or [...]
        for pattern in (r'\{[\s\S]*\}', r'\[[\s\S]*\]'):
            m = re.search(pattern, self.content)
            if m:
                try:
                    return json.loads(m.group())
                except json.JSONDecodeError:
                    pass
        # Find ```json ... ``` blocks
        m = re.search(r'```(?:json)?\s*([\s\S]*?)```', self.content)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except json.JSONDecodeError:
                pass
        return None


class OllamaAdapter:
    """Thin wrapper around the ollama Python client."""

    def __init__(self, model: str | None = None):
        self.model = model or settings.default_model
        self._client = ollama.Client(host=settings.ollama_host)

    def available_models(self) -> list[str]:
        try:
            resp = self._client.list()
            return [m.model for m in resp.models]
        except Exception:
            return []

    def is_connected(self) -> bool:
        try:
            self._client.list()
            return True
        except Exception:
            return False

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        t0 = time.time()
        resp = self._client.chat(
            model=self.model,
            messages=messages,
            options={
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        )
        duration_ms = int((time.time() - t0) * 1000)
        content = resp.message.content or ""
        return LLMResponse(content=content, model=self.model, duration_ms=duration_ms)

    def generate_plan(self, task: str, attempt: int = 0) -> LLMResponse:
        system = (
            "You are a task planning AI. Produce a JSON execution plan for the given task.\n"
            "Output ONLY valid JSON with no markdown fences and no explanation:\n"
            '{"steps": [{"step": 1, "description": "...", "tool": "<tool_name_or_null>", "args": {}, "depends_on": []}]}\n'
            "\n"
            "TOOL SELECTION RULES — read carefully:\n"
            "  text_analyzer : Use when the task contains TEXT INLINE (quoted, in the message).\n"
            "                  Pass the text directly as the 'text' argument.\n"
            "                  Use for: word counts, sentence counts, top words, readability.\n"
            "                  NEVER use document_reader or calculator for inline text.\n"
            "  calculator    : Use ONLY for arithmetic and math expressions.\n"
            "                  NEVER use it to count words, sentences, or characters.\n"
            "  document_reader: Use ONLY when reading FROM A FILE (e.g. 'read notes.txt').\n"
            "                  Requires a file_path argument pointing to data/samples/.\n"
            "  csv_analyzer  : Use ONLY when analyzing a CSV FILE. Requires file_path.\n"
            "  json_validator: Use when a JSON string is supplied in the task to validate.\n"
            "                  Pass the json string as the 'json_string' argument.\n"
            "  dataset_search: Use ONLY when searching rows in a CSV FILE. Requires file_path and query.\n"
            "\n"
            "Use null for tool ONLY for pure reasoning steps with no computed output\n"
            "  (e.g., interpreting context, selecting between known alternatives).\n"
            "NEVER use null for arithmetic or computation — these MUST use calculator.\n"
            "For chained arithmetic (e.g., 'multiply 15 by 8 then divide by 4'):\n"
            "  - Preferred: ONE calculator step with the full expression: '15*8/4'\n"
            "  - Alternative: separate steps, computing each intermediate value mentally:\n"
            "    step1 calculator '15*8', step2 calculator '120/4' (you know 15*8=120)\n"
            "Keep steps minimal. Maximum 8 steps. Never plan a step that uses an unknown tool.\n"
            "\n"
            "ARGUMENT RULES:\n"
            "  - text_analyzer args: {\"text\": \"<the actual text from the task>\"}\n"
            "  - calculator args: {\"expression\": \"<math expression>\"}\n"
            "  - json_validator args: {\"json_string\": \"<json text>\"}\n"
            "  - document_reader args: {\"file_path\": \"data/samples/<filename>\"}\n"
            "  - csv_analyzer args: {\"file_path\": \"data/samples/<filename>\"}\n"
            "  - dataset_search args: {\"file_path\": \"data/samples/<filename>\", \"query\": \"<search term>\"}"
        )
        if attempt > 0:
            hint = self._retry_tool_hint(task)
            system += (
                f"\n\nRETRY #{attempt}: The previous plan was REJECTED because no tool was selected. "
                f"You MUST include at least one registered tool call. {hint}"
            )
        user_content = f"Task: {task}"
        if attempt > 0:
            user_content += f"\n\n{self._retry_example(task)}"
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ]
        return self.chat(messages, temperature=0.0 if attempt > 0 else 0.1)

    @staticmethod
    def _retry_tool_hint(task: str) -> str:
        """Return a targeted tool-selection hint for plan-generation retries."""
        t = task.lower()
        if re.search(r'\d+\s*[+\-*/]\s*\d+|\d+\s+(?:times|divided\s+by|multiplied\s+by|plus|minus)\s+\d+', t, re.I) \
                or any(kw in t for kw in ("calculat", "comput", "percent", "sqrt", "multiply",
                                           "divide", "subtract", "square root", "power")):
            return (
                "Use tool: 'calculator' with args: {\"expression\": \"<full math expression>\"}. "
                "Combine all arithmetic into one expression when possible."
            )
        if "json" in t or (("{" in task or "[" in task) and "valid" in t):
            return "Use tool: 'json_validator' with args: {\"json_string\": \"<the json from the task>\"}."
        if any(kw in t for kw in ("word", "sentence", "text", "count", "analyz", "paragraph")):
            return "Use tool: 'text_analyzer' with args: {\"text\": \"<the inline text from the task>\"}."
        fname = re.search(r'[\w\-]+\.(?:txt|csv|json)', task, re.I)
        fp = f"data/samples/{fname.group()}" if fname else "data/samples/<filename>"
        if ".csv" in t:
            return f"Use tool: 'csv_analyzer' with args: {{\"file_path\": \"{fp}\"}}."
        if any(kw in t for kw in ("read", "file", ".txt")):
            return f"Use tool: 'document_reader' with args: {{\"file_path\": \"{fp}\"}}."
        return ("Select the appropriate tool from: "
                "calculator, text_analyzer, json_validator, csv_analyzer, document_reader, dataset_search.")

    @staticmethod
    def _retry_example(task: str) -> str:
        """Return a filled-in JSON example output to steer the retry toward the correct format."""
        t = task.lower()
        if re.search(r'\d+\s*[+\-*/]\s*\d+|\d+\s+(?:times|divided\s+by|multiplied\s+by|plus|minus)\s+\d+', t, re.I) \
                or any(kw in t for kw in ("calculat", "comput", "percent", "sqrt", "multiply",
                                           "divide", "subtract", "square root", "power")):
            nums = re.findall(r'\d+(?:\.\d+)?', task)
            expr = "*".join(nums[:2]) if len(nums) >= 2 else "0"
            return (
                f'Your response MUST be ONLY this JSON (replace the expression with the actual math):\n'
                f'{{"steps": [{{"step": 1, "description": "Calculate", "tool": "calculator", '
                f'"args": {{"expression": "{expr}"}}, "depends_on": []}}]}}'
            )
        if "json" in t or (("{" in task or "[" in task) and "valid" in t):
            json_snippet = re.search(r'(\{[^{}]+\}|\[[^\[\]]+\])', task)
            snippet = json_snippet.group(1) if json_snippet else "{}"
            safe = snippet.replace('"', '\\"')
            return (
                f'Your response MUST be ONLY this JSON:\n'
                f'{{"steps": [{{"step": 1, "description": "Validate the JSON", "tool": "json_validator", '
                f'"args": {{"json_string": "{safe}"}}, "depends_on": []}}]}}'
            )
        if any(kw in t for kw in ("word", "sentence", "text", "count", "analyz", "paragraph")):
            return (
                'Your response MUST be ONLY this JSON (replace text with the actual text from the task):\n'
                '{"steps": [{"step": 1, "description": "Analyze the text", "tool": "text_analyzer", '
                '"args": {"text": "<TEXT FROM TASK>"}, "depends_on": []}]}'
            )
        return (
            'Your response MUST be ONLY valid JSON with a "steps" array where each step has: '
            '"step", "description", "tool", "args", "depends_on". '
            'Choose tool from: calculator, text_analyzer, json_validator, csv_analyzer, document_reader.'
        )

    def decide_next_action(
        self,
        task: str,
        plan: list[dict],
        completed_steps: list[dict],
        current_step: int,
    ) -> LLMResponse:
        history = json.dumps(completed_steps, indent=2) if completed_steps else "none"
        system = (
            "You are an autonomous agent executor. Decide the next action.\n"
            "Output ONLY valid JSON:\n"
            '{"action": "execute_tool"|"replan"|"complete"|"fail", '
            '"tool": "<name_or_null>", "args": {}, "reason": "..."}\n'
            "action must be one of: execute_tool, replan, complete, fail\n"
            "Use complete when the task goal is fully achieved.\n"
            "Use fail only when the task cannot be completed.\n"
            "Use replan when the current plan is no longer valid.\n"
        )
        plan_text = json.dumps(plan, indent=2)
        user_msg = (
            f"Task: {task}\n"
            f"Original plan:\n{plan_text}\n"
            f"Completed steps so far:\n{history}\n"
            f"Current step index: {current_step}"
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ]
        return self.chat(messages, temperature=0.1)

    def verify_completion(self, task: str, results: list[dict]) -> LLMResponse:
        system = (
            "You are a task completion verifier. Review execution results honestly.\n"
            "Output ONLY valid JSON:\n"
            '{"completed": true|false, "confidence": 0.0-1.0, "summary": "...", "gaps": []}\n'
            "Rules:\n"
            "  - Set completed=false if any REQUIRED step failed with an error.\n"
            "  - Set completed=true only if the task goal was actually achieved.\n"
            "  - confidence must be below 0.5 when any step has an error field.\n"
            "  - List unfinished requirements in gaps."
        )
        # Count errors explicitly and include in context
        failed = [r for r in results if "error" in r]
        succeeded = [r for r in results if "error" not in r and r.get("tool")]
        context = (
            f"Task: {task}\n"
            f"Steps succeeded: {len(succeeded)}, Steps failed: {len(failed)}\n"
            f"Execution results:\n{json.dumps(results, indent=2)}"
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": context},
        ]
        return self.chat(messages, temperature=0.0)

    def summarize_result(self, task: str, results: list[dict]) -> LLMResponse:
        system = (
            "You are a helpful AI assistant. Summarize the results of a completed task "
            "in a clear, concise paragraph. Focus on what was accomplished and key findings."
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Task: {task}\nResults:\n{json.dumps(results, indent=2)}"},
        ]
        return self.chat(messages, temperature=0.3, max_tokens=512)
