from query_service.retrieval.vector_retriever import VectorRetriever
from query_service.retrieval.graph_retriever import GraphRetriever

class ContextAssembler:
    def __init__(self, repo_id: str):
        self.repo_id = repo_id
        self.vector_retriever = VectorRetriever()
        self.graph_retriever = GraphRetriever()

    def assemble(self, question: str, top_k: int = 5) -> tuple[list[dict], list[dict]]:
        """
        Returns (vector_chunks, graph_neighbors).
        vector_chunks: direct semantic matches
        graph_neighbors: structurally related symbols from call graph
        """
        # 1. vector search
        chunks = self.vector_retriever.retrieve(question, top_k=top_k)

        # 2. expand via call graph
        hit_files = list(set(c["file_path"] for c in chunks))
        neighbors = self.graph_retriever.get_neighbors(self.repo_id, hit_files, depth=1)

        return chunks, neighbors