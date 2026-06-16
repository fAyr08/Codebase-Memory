import json
import re
from memory_service.models.file_memory import FileMemory, KeyFunction
from query_service.llm.llm_service import LLMService


class MemoryBuilder:
    """
    First time an agent touches a file.
    Reads full file, builds FileMemory via LLM.
    All subsequent touches use MemoryPatcher (diff only).
    """

    def __init__(self):
        self.llm = LLMService()

    def build(
        self,
        file_path: str,
        content: str,
        repo_id: str,
        commit_sha: str,
        task: str = "",
    ) -> FileMemory:

        full_tokens = self._estimate_tokens(content)

        prompt = self._build_prompt(file_path, content, task)
        raw = self.llm.answer(prompt)
        parsed = self._parse(raw)

        memory = FileMemory(
            file_path=file_path,
            repo_id=repo_id,
            commit_sha=commit_sha,
            purpose=parsed.get("purpose", ""),
            key_functions=[
                KeyFunction(
                    name=fn.get("name", "unknown"),
                    does=fn.get("does", ""),
                    gotchas=fn.get("gotchas", ""),
                    last_modified_sha=commit_sha,
                )
                for fn in parsed.get("key_functions", [])
            ],
            dependencies=parsed.get("dependencies", []),
            decisions=parsed.get("decisions", []),
            open_questions=parsed.get("open_questions", []),
            last_task=task,
            full_file_tokens=full_tokens,
        )

        memory.memory_tokens = self._estimate_tokens(memory.to_context_block())
        return memory

    def _build_prompt(self, file_path: str, content: str, task: str) -> str:
        return f"""You are analyzing a source code file to build a persistent memory for an AI coding assistant.

        This memory will be injected into future agent sessions INSTEAD of re-reading the full file.
        Be concise but complete. Every word costs tokens in future sessions.

        File: {file_path}
        Task context: {task or "general analysis — no specific task"}
        {content}

        Respond ONLY with a valid JSON object using this exact structure:
        {{
        "purpose": "one clear sentence: what this file does and why it exists",
        "key_functions": [
            {{
            "name": "exact_function_name",
            "does": "what it does in one sentence — include inputs/outputs if non-obvious",
            "gotchas": "non-obvious behavior, silent failures, edge cases, or traps — empty string if none"
            }}
        ],
        "dependencies": [
            "other_file.py or external_package — only direct dependencies"
        ],
        "decisions": [
            "architectural or design decisions embedded in this code that future engineers should know"
        ],
        "open_questions": [
            "things that seem incomplete, risky, undocumented, or worth flagging"
        ]
        }}

        Rules:
        - key_functions: include top 5-7 most important functions only. skip trivial getters, setters, __repr__, and boilerplate.
        - dependencies: only files/packages that this file directly imports or meaningfully couples to.
        - decisions: only include non-obvious decisions. "used a list here" is not a decision. "chose Redis over DB for latency reasons" is.
        - open_questions: be honest. if something looks risky or unclear, flag it.
        - gotchas: this is the most valuable field. silent None returns, reversed boolean logic, shared mutable state, ordering dependencies — flag these.
        - Return ONLY the JSON object. No explanation. No markdown fences. No preamble."""

    def _parse(self, raw: str) -> dict:
        # strip markdown fences if the model added them anyway
        cleaned = re.sub(r"```(?:json)?", "", raw)
        cleaned = re.sub(r"```", "", cleaned).strip()

        # attempt direct parse
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # fallback: extract first JSON object found
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        # nothing worked — return empty, caller handles gracefully
        print(f"[MemoryBuilder] Failed to parse LLM response:\n{raw[:300]}")
        return {}

    def _estimate_tokens(self, text: str) -> int:
        # rough estimate: ~0.75 tokens per word for code
        # good enough for savings percentage calculation
        return int(len(text.split()) * 0.75)