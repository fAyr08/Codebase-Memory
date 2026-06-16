import asyncio
import subprocess
import os
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

REPO_ID = os.getenv("REPO_ID", "codebase-memory")
REPO_PATH = os.getenv("REPO_PATH", ".")

server = Server("codebase-memory")

# lazy globals — initialized on first tool call, not on import
_store = None
_builder = None
_patcher = None

def get_store():
    global _store
    if _store is None:
        from memory_service.store.memory_store import MemoryStore
        _store = MemoryStore()
    return _store

def get_builder():
    global _builder
    if _builder is None:
        from memory_service.core.memory_builder import MemoryBuilder
        _builder = MemoryBuilder()
    return _builder

def get_patcher():
    global _patcher
    if _patcher is None:
        from memory_service.core.memory_patcher import MemoryPatcher
        _patcher = MemoryPatcher()
    return _patcher


def current_sha(repo_path: str) -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_path, capture_output=True, text=True
        )
        return r.stdout.strip()
    except Exception:
        return "unknown"


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_file_memory",
            description=(
                "Get persistent memory for a file before editing it. "
                "Returns what was previously understood about this file — "
                "purpose, key functions, dependencies, decisions, and open questions. "
                "Call this BEFORE reading or editing any file to avoid redundant re-analysis."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative path to the file, e.g. src/auth/auth.py"
                    },
                    "task": {
                        "type": "string",
                        "description": "What you are trying to do with this file"
                    }
                },
                "required": ["file_path"]
            }
        ),
        types.Tool(
            name="update_file_memory",
            description=(
                "Update the memory for a file after you have finished editing it. "
                "Call this AFTER completing your task to record what you learned, "
                "what changed, and any open questions for future sessions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative path to the file"
                    },
                    "task": {
                        "type": "string",
                        "description": "What task you just completed"
                    },
                    "what_changed": {
                        "type": "string",
                        "description": "Brief description of what you changed and why"
                    }
                },
                "required": ["file_path", "task"]
            }
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:

    if name == "get_file_memory":
        file_path = arguments["file_path"]
        task = arguments.get("task", "")
        sha = current_sha(REPO_PATH)

        store = get_store()
        memory = store.get(REPO_ID, file_path)

        if memory is None:
            full_path = os.path.join(REPO_PATH, file_path)
            if not os.path.exists(full_path):
                return [types.TextContent(
                    type="text",
                    text=f"File not found: {file_path}"
                )]

            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()

            print(f"[memory] Building first-time memory for {file_path}", flush=True)
            memory = get_builder().build(file_path, content, REPO_ID, sha, task)
            store.save(memory)

            return [types.TextContent(
                type="text",
                text=f"[NEW MEMORY BUILT]\n\n{memory.to_context_block()}"
            )]

        if memory.commit_sha != sha:
            print(f"[memory] Patching stale memory for {file_path}", flush=True)
            memory = get_patcher().patch(memory, REPO_PATH, sha, task)
            store.save(memory)

            return [types.TextContent(
                type="text",
                text=f"[MEMORY UPDATED via diff]\n\n{memory.to_context_block()}"
            )]

        print(f"[memory] Cache hit for {file_path} — {memory.savings_pct()}% token saving", flush=True)
        return [types.TextContent(
            type="text",
            text=f"[MEMORY HIT — {memory.savings_pct()}% token saving]\n\n{memory.to_context_block()}"
        )]

    if name == "update_file_memory":
        file_path = arguments["file_path"]
        task = arguments["task"]
        what_changed = arguments.get("what_changed", "")
        sha = current_sha(REPO_PATH)

        store = get_store()
        memory = store.get(REPO_ID, file_path)

        if memory is None:
            return [types.TextContent(
                type="text",
                text="No memory found for this file. Call get_file_memory first."
            )]

        if what_changed:
            memory.decisions.append(f"[{sha[:8]}] {what_changed}")

        memory.last_task = task
        memory.commit_sha = sha
        store.save(memory)

        return [types.TextContent(
            type="text",
            text=f"Memory updated for {file_path}. Decisions recorded: {len(memory.decisions)}"
        )]

    return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())