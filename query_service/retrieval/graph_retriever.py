from indexer.graph.graph_store import GraphStore
from indexer.graph.call_graph import CallGraph

class GraphRetriever:
    def __init__(self):
        self.graph_store = GraphStore()
        self._graphs: dict[str, CallGraph] = {}

    def _get_graph(self, repo_id: str) -> CallGraph | None:
        if repo_id not in self._graphs:
            g = self.graph_store.load(repo_id)
            if g:
                self._graphs[repo_id] = g
        return self._graphs.get(repo_id)

    def get_neighbors(self, repo_id: str, file_paths: list[str], depth: int = 1) -> list[dict]:
        """
        Given files returned by vector search, expand context
        by traversing the call graph one hop out.
        """
        graph = self._get_graph(repo_id)
        if not graph:
            return []

        neighbors = []
        seen_files = set(file_paths)

        for file_path in file_paths:
            for neighbor in graph.get_neighbors(file_path, depth=depth):
                nfile = neighbor.get("file_path")
                if nfile and nfile not in seen_files:
                    neighbors.append(neighbor)
                    seen_files.add(nfile)

        return neighbors