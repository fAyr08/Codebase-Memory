import json
from pathlib import Path
from indexer.graph.call_graph import CallGraph
import networkx as nx
from networkx.readwrite import json_graph

class GraphStore:
    def __init__(self, store_path: str = ".graph_store"):
        self.store_path = Path(store_path)
        self.store_path.mkdir(exist_ok=True)

    def save(self, repo_id: str, graph: CallGraph):
        path = self.store_path / f"{repo_id}.json"
        data = json_graph.node_link_data(graph.graph)
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        print(f"Graph saved: {path} ({graph.stats()})")

    def load(self, repo_id: str) -> CallGraph | None:
        path = self.store_path / f"{repo_id}.json"
        if not path.exists():
            return None
        with open(path) as f:
            data = json.load(f)
        cg = CallGraph()
        cg.graph = json_graph.node_link_graph(data)
        return cg