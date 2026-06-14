from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, MatchValue
)
from common.config import settings
from common.models.file_chunk import FileChunk
import hashlib

class QdrantStore:
    VECTOR_SIZE = 384   # text-embedding-3-small

    def __init__(self):
        self.client = QdrantClient(url=settings.qdrant_url)
        self.collection = settings.qdrant_collection
        self._ensure_collection()

    def _ensure_collection(self):
        existing = [c.name for c in self.client.get_collections().collections]
        if self.collection not in existing:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.VECTOR_SIZE,
                    distance=Distance.COSINE,
                )
            )
            print(f"Created Qdrant collection: {self.collection}")

    def upsert(self, chunk: FileChunk, vector: list[float]):
        point_id = self._chunk_id(chunk)
        self.client.upsert(
            collection_name=self.collection,
            points=[PointStruct(
                id=point_id,
                vector=vector,
                payload={
                    "file_path": chunk.file_path,
                    "symbol_name": chunk.symbol_name,
                    "language": chunk.language,
                    "chunk_index": chunk.chunk_index,
                    "line_start": chunk.line_start,
                    "line_end": chunk.line_end,
                    "content": chunk.content,
                    "commit_sha": chunk.commit_sha,
                }
            )]
        )

    def upsert_batch(self, pairs: list[tuple[FileChunk, list[float]]]):
        points = []
        for chunk, vector in pairs:
            points.append(PointStruct(
                id=self._chunk_id(chunk),
                vector=vector,
                payload={
                    "file_path": chunk.file_path,
                    "symbol_name": chunk.symbol_name,
                    "language": chunk.language,
                    "chunk_index": chunk.chunk_index,
                    "line_start": chunk.line_start,
                    "line_end": chunk.line_end,
                    "content": chunk.content,
                    "commit_sha": chunk.commit_sha,
                }
            ))
        self.client.upsert(collection_name=self.collection, points=points)
        print(f"Upserted {len(points)} chunks into Qdrant")

    def search(self, vector: list[float], top_k: int = 5,
               file_filter: list[str] | None = None) -> list[dict]:
        """
        Similarity search. Optionally filter to specific files
        (used when graph retriever narrows the search space).
        """
        query_filter = None
        if file_filter:
            query_filter = Filter(
                should=[
                    FieldCondition(
                        key="file_path",
                        match=MatchValue(value=fp)
                    )
                    for fp in file_filter
                ]
            )

        results = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            limit=top_k,
            query_filter=query_filter,
            with_payload=True,
        )

        return [
            {**hit.payload, "score": hit.score}
            for hit in results.points
        ]

    def delete_by_file(self, file_path: str):
        """Called during re-indexing when a file changes."""
        self.client.delete(
            collection_name=self.collection,
            points_selector=Filter(
                must=[FieldCondition(
                    key="file_path",
                    match=MatchValue(value=file_path)
                )]
            )
        )

    def _chunk_id(self, chunk: FileChunk) -> int:
        # stable integer ID from file path + symbol name + chunk index
        key = f"{chunk.file_path}::{chunk.symbol_name}::{chunk.chunk_index}"
        return int(hashlib.md5(key.encode()).hexdigest()[:8], 16)