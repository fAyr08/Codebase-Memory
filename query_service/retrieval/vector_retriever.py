from indexer.embedding.embedding_service import EmbeddingService
from indexer.embedding.qdrant_client import QdrantStore

class VectorRetriever:
    def __init__(self):
        self.embedder = EmbeddingService()
        self.store = QdrantStore()

    def retrieve(self, question: str, top_k: int = 5,
                 file_filter: list[str] | None = None) -> list[dict]:
        vector = self.embedder.embed_query(question)
        return self.store.search(vector, top_k=top_k, file_filter=file_filter)