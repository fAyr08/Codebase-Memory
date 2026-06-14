from pymongo import MongoClient, ASCENDING
from common.config import settings
from common.models.summary_entry import SummaryEntry
from datetime import datetime

class SummaryStore:
    def __init__(self):
        self.client = MongoClient(settings.mongo_url)
        self.db = self.client[settings.mongo_db]
        self.col = self.db["summaries"]
        self.col.create_index(
            [("repo_id", ASCENDING), ("file_path", ASCENDING)],
            unique=True
        )

    def upsert(self, entry: SummaryEntry):
        self.col.update_one(
            {"repo_id": entry.repo_id, "file_path": entry.file_path},
            {"$set": {
                "summary": entry.summary,
                "commit_sha": entry.commit_sha,
                "stale": entry.stale,
                "source_files": entry.source_files,
                "updated_at": datetime.utcnow(),
            }},
            upsert=True,
        )

    def get(self, repo_id: str, file_path: str) -> SummaryEntry | None:
        doc = self.col.find_one({"repo_id": repo_id, "file_path": file_path})
        if not doc:
            return None
        return SummaryEntry(
            repo_id=doc["repo_id"],
            file_path=doc["file_path"],
            summary=doc["summary"],
            commit_sha=doc["commit_sha"],
            stale=doc["stale"],
            source_files=doc.get("source_files", []),
        )

    def mark_stale(self, repo_id: str, file_paths: list[str]):
        result = self.col.update_many(
            {
                "repo_id": repo_id,
                "file_path": {"$in": file_paths},
            },
            {"$set": {"stale": True, "updated_at": datetime.utcnow()}}
        )
        return result.modified_count

    def get_stale(self, repo_id: str) -> list[SummaryEntry]:
        docs = self.col.find({"repo_id": repo_id, "stale": True})
        return [SummaryEntry(
            repo_id=d["repo_id"],
            file_path=d["file_path"],
            summary=d["summary"],
            commit_sha=d["commit_sha"],
            stale=d["stale"],
            source_files=d.get("source_files", []),
        ) for d in docs]