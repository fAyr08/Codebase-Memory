import subprocess
from memory_service.models.file_memory import FileMemory, KeyFunction
from query_service.llm.llm_service import LLMService
import json
import re


class MemoryPatcher:
    """
    File changed since memory was formed.
    Feed only the diff to LLM — not the full file.
    This is the key token saving on updates.
    """

    def __init__(self):
        self.llm = LLMService()

    def patch(self, memory: FileMemory, repo_path: str,
              new_sha: str, task: str = "") -> FileMemory:

        diff = self._get_diff(repo_path, memory.commit_sha, new_sha, memory.file_path)

        if not diff.strip():
            # no diff — just update SHA, memory is still valid
            memory.commit_sha = new_sha
            return memory

        prompt = f"""You are updating an AI coding assistant's memory of a file.
The file has changed since the memory was last formed. 
You have the existing memory and only the diff — you do NOT need to re-read the full file.

## Existing Memory
{memory.to_context_block()}

## What Changed (git diff)
```diff
{diff}
```

Task context: {task or 'general update'}

Update the memory to reflect the changes. Respond ONLY with valid JSON:
{{
  "purpose": "updated or same purpose",
  "key_functions": [
    {{
      "name": "function_name",
      "does": "updated description",
      "gotchas": "updated gotchas or empty string"
    }}
  ],
  "dependencies": ["updated dependency list"],
  "decisions": ["updated decisions list"],
  "open_questions": ["updated open questions"]
}}

Rules:
- Keep functions that didn't change as-is
- Update functions that were modified in the diff
- Add new functions if the diff introduces them
- Remove functions if the diff deletes them
- Return ONLY the JSON, no markdown, no explanation."""

        raw = self.llm.answer(prompt)
        parsed = self._parse(raw)

        if not parsed:
            # LLM failed to parse — update SHA only, keep old memory
            memory.commit_sha = new_sha
            return memory

        memory.purpose = parsed.get("purpose", memory.purpose)
        memory.key_functions = [
            KeyFunction(
                name=fn["name"],
                does=fn["does"],
                gotchas=fn.get("gotchas", ""),
                last_modified_sha=new_sha,
            )
            for fn in parsed.get("key_functions", memory.key_functions)
        ]
        memory.dependencies = parsed.get("dependencies", memory.dependencies)
        memory.decisions = parsed.get("decisions", memory.decisions)
        memory.open_questions = parsed.get("open_questions", memory.open_questions)
        memory.commit_sha = new_sha
        memory.last_task = task
        memory.memory_tokens = len(memory.to_context_block().split())

        return memory

    def _get_diff(self, repo_path: str, old_sha: str,
                  new_sha: str, file_path: str) -> str:
        try:
            result = subprocess.run(
                ["git", "diff", old_sha, new_sha, "--", file_path],
                cwd=repo_path,
                capture_output=True,
                text=True,
            )
            return result.stdout
        except Exception as e:
            return f"# diff unavailable: {e}"

    def _parse(self, raw: str) -> dict:
        raw = re.sub(r"```(?:json)?|```", "", raw).strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except Exception:
                    return {}
            return {}