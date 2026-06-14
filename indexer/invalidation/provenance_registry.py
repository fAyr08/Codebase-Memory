from pymongo import MongoClient, ASCENDING
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, ScoredPoint
from common.config import settings
from indexer.embedding.embedding_service import EmbeddingService
from datetime import datetime
import hashlib

SEMANTIC_COLLECTION = "question_cache"
SIMILARITY_THRESHOLD = 0.85      # tune this — lower = more aggressive matching

class ProvenanceRegistry:
    """
    Maps cached Q&A answers → the source files that produced them.
    When a file changes, we look up which cached answers are now stale.
    This is the core of the invalidation system.
    """
    def __init__(self):
        self.client = MongoClient(settings.mongo_url)
        self.db = self.client[settings.mongo_db]
        self.col = self.db["reasoning_cache"]
        self.col.create_index([("question_hash", ASCENDING)], unique=True)
        self.col.create_index([("source_files", ASCENDING)])

        # semantic cache — separate Qdrant collection for question embeddings
        self.qdrant = QdrantClient(url=settings.qdrant_url)
        self.embedder = EmbeddingService()
        self._ensure_semantic_collection()

    def store(self, question: str, answer: str,
              source_files: list[str], commit_sha: str):
        q_hash = self._hash(question)

        # 1. store in MongoDB as before
        self.col.update_one(
            {"question_hash": q_hash},
            {"$set": {
                "question": question,
                "answer": answer,
                "source_files": source_files,
                "commit_sha": commit_sha,
                "stale": False,
                "updated_at": datetime.utcnow(),
            }},
            upsert=True,
        )

        # 2. embed the question and store in Qdrant
        vector = self.embedder.embed_query(question)
        point_id = int(q_hash[:8], 16)
        self.qdrant.upsert(
            collection_name=SEMANTIC_COLLECTION,
            points=[PointStruct(
                id=point_id,
                vector=vector,
                payload={
                    "question_hash": q_hash,
                    "question": question,
                }
            )]
        )

    def get(self, question: str) -> dict | None:
        # 1. try exact match first (fast path)
        exact = self._get_exact(question)
        if exact:
            exact["match_type"] = "exact"
            return exact

        # 2. fall back to semantic match
        return self._get_semantic(question)

    def invalidate_by_files(self, repo_id: str, changed_files: list[str]) -> int:
        result = self.col.update_many(
            {"source_files": {"$in": changed_files}},
            {"$set": {"stale": True, "updated_at": datetime.utcnow()}}
        )
        return result.modified_count

    def _get_exact(self, question: str) -> dict | None:
        doc = self.col.find_one({"question_hash": self._hash(question)})
        if not doc:
            return None
        return {
            "answer": doc["answer"],
            "source_files": doc["source_files"],
            "commit_sha": doc["commit_sha"],
            "stale": doc["stale"],
        }

    def _get_semantic(self, question: str) -> dict | None:
        vector = self.embedder.embed_query(question)
        results = self.qdrant.query_points(
            collection_name=SEMANTIC_COLLECTION,
            query=vector,
            limit=1,
            with_payload=True,
        )
  
        if not results.points:
            return None

        top: ScoredPoint = results.points[0]
        if top.score < SIMILARITY_THRESHOLD:
            return None     # not similar enough

        # fetch the actual answer from MongoDB using the matched hash
        q_hash = top.payload["question_hash"]
        doc = self.col.find_one({"question_hash": q_hash})
        if not doc or doc.get("stale"):
            return None

        return {
            "answer": doc["answer"],
            "source_files": doc["source_files"],
            "commit_sha": doc["commit_sha"],
            "stale": doc["stale"],
            "match_type": "semantic",
            "matched_question": top.payload["question"],
            "similarity": round(top.score, 3),
        }

    def _ensure_semantic_collection(self):
        existing = [c.name for c in self.qdrant.get_collections().collections]
        if SEMANTIC_COLLECTION not in existing:
            self.qdrant.create_collection(
                collection_name=SEMANTIC_COLLECTION,
                vectors_config=VectorParams(
                    size=EmbeddingService.VECTOR_SIZE,
                    distance=Distance.COSINE,
                )
            )

    def _hash(self, question: str) -> str:
        return hashlib.sha256(question.strip().lower().encode()).hexdigest()