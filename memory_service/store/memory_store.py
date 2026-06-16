from pymongo import MongoClient
from common.config import settings
from memory_service.models.file_memory import FileMemory, KeyFunction
from datetime import datetime


class MemoryStore:
    def __init__(self):
        self.client = MongoClient(settings.mongo_url)
        self.db = self.client[settings.mongo_db]
        self.col = self.db["file_memories"]
        self.col.create_index(
            [("repo_id", 1), ("file_path", 1)],
            unique=True
        )

    def get(self, repo_id: str, file_path: str) -> FileMemory | None:
        doc = self.col.find_one({"repo_id": repo_id, "file_path": file_path})
        if not doc:
            return None
        return self._deserialize(doc)

    def save(self, memory: FileMemory):
        memory.updated_at = datetime.utcnow()
        self.col.update_one(
            {"repo_id": memory.repo_id, "file_path": memory.file_path},
            {"$set": self._serialize(memory)},
            upsert=True,
        )

    def delete(self, repo_id: str, file_path: str):
        self.col.delete_one({"repo_id": repo_id, "file_path": file_path})

    def list_stale(self, repo_id: str, current_sha: str) -> list[FileMemory]:
        """Files whose memory was formed at a different SHA — needs patching."""
        docs = self.col.find({
            "repo_id": repo_id,
            "commit_sha": {"$ne": current_sha}
        })
        return [self._deserialize(d) for d in docs]

    def _serialize(self, m: FileMemory) -> dict:
        return {
            "file_path": m.file_path,
            "repo_id": m.repo_id,
            "commit_sha": m.commit_sha,
            "purpose": m.purpose,
            "key_functions": [
                {
                    "name": fn.name,
                    "does": fn.does,
                    "gotchas": fn.gotchas,
                    "last_modified_sha": fn.last_modified_sha,
                }
                for fn in m.key_functions
            ],
            "dependencies": m.dependencies,
            "decisions": m.decisions,
            "open_questions": m.open_questions,
            "last_task": m.last_task,
            "memory_tokens": m.memory_tokens,
            "full_file_tokens": m.full_file_tokens,
            "created_at": m.created_at,
            "updated_at": m.updated_at,
        }

    def _deserialize(self, doc: dict) -> FileMemory:
        return FileMemory(
            file_path=doc["file_path"],
            repo_id=doc["repo_id"],
            commit_sha=doc["commit_sha"],
            purpose=doc.get("purpose", ""),
            key_functions=[
                KeyFunction(
                    name=fn["name"],
                    does=fn["does"],
                    gotchas=fn.get("gotchas", ""),
                    last_modified_sha=fn.get("last_modified_sha", ""),
                )
                for fn in doc.get("key_functions", [])
            ],
            dependencies=doc.get("dependencies", []),
            decisions=doc.get("decisions", []),
            open_questions=doc.get("open_questions", []),
            last_task=doc.get("last_task", ""),
            memory_tokens=doc.get("memory_tokens", 0),
            full_file_tokens=doc.get("full_file_tokens", 0),
            created_at=doc.get("created_at", datetime.utcnow()),
            updated_at=doc.get("updated_at", datetime.utcnow()),
        )