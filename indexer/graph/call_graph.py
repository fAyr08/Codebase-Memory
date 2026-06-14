import networkx as nx
from common.models.symbol import Symbol, SymbolType

class CallGraph:
    def __init__(self):
        self.graph = nx.DiGraph()

    def add_file(self, file_path: str, symbols: list[Symbol]):
        for symbol in symbols:
            node_id = self._node_id(file_path, symbol.name)
            self.graph.add_node(node_id, **{
                "file_path": file_path,
                "symbol_name": symbol.name,
                "symbol_type": symbol.symbol_type.value,
                "line_start": symbol.line_start,
                "line_end": symbol.line_end,
                "parent": symbol.parent,
            })

        for symbol in symbols:
            caller_id = self._node_id(file_path, symbol.name)
            for raw_call in symbol.calls:
                callee_name = self._resolve_call(raw_call)
                # find matching node in graph
                callee_id = self._find_node(callee_name)
                if callee_id:
                    self.graph.add_edge(caller_id, callee_id)
                else:
                    # add as external/unresolved node
                    ext_id = f"external::{callee_name}"
                    self.graph.add_node(ext_id, **{
                        "file_path": "external",
                        "symbol_name": callee_name,
                        "symbol_type": "external",
                        "line_start": -1,
                        "line_end": -1,
                        "parent": None,
                    })
                    self.graph.add_edge(caller_id, ext_id)

    def get_callers(self, file_path: str, symbol_name: str) -> list[dict]:
        """Who calls this function? Used for impact analysis."""
        node_id = self._node_id(file_path, symbol_name)
        if node_id not in self.graph:
            return []
        return [
            self.graph.nodes[n]
            for n in self.graph.predecessors(node_id)
            if self.graph.nodes[n].get("file_path") != "external"
        ]

    def get_callees(self, file_path: str, symbol_name: str) -> list[dict]:
        """What does this function call?"""
        node_id = self._node_id(file_path, symbol_name)
        if node_id not in self.graph:
            return []
        return [
            self.graph.nodes[n]
            for n in self.graph.successors(node_id)
            if self.graph.nodes[n].get("file_path") != "external"
        ]

    def get_neighbors(self, file_path: str, depth: int = 1) -> list[dict]:
        """
        All symbols reachable from any symbol in this file within N hops.
        Used during retrieval to expand context beyond vector search results.
        """
        file_nodes = [
            n for n, d in self.graph.nodes(data=True)
            if d.get("file_path") == file_path
        ]
        neighbors = set()
        for node in file_nodes:
            # BFS up to depth hops
            for neighbor in nx.single_source_shortest_path_length(
                self.graph, node, cutoff=depth
            ).keys():
                if neighbor != node:
                    neighbors.add(neighbor)

        return [
            self.graph.nodes[n]
            for n in neighbors
            if self.graph.nodes[n].get("file_path") != "external"
        ]

    def get_affected_files(self, changed_files: list[str]) -> set[str]:
        """
        Given a list of changed files, return all files that depend on them.
        This is the invalidation query — called by staleness_tracker.
        """
        affected = set(changed_files)
        for file_path in changed_files:
            file_nodes = [
                n for n, d in self.graph.nodes(data=True)
                if d.get("file_path") == file_path
            ]
            for node in file_nodes:
                # who calls into this file's symbols?
                for caller in nx.ancestors(self.graph, node):
                    caller_file = self.graph.nodes[caller].get("file_path")
                    if caller_file and caller_file != "external":
                        affected.add(caller_file)
        return affected

    def stats(self) -> dict:
        return {
            "nodes": self.graph.number_of_nodes(),
            "edges": self.graph.number_of_edges(),
            "files": len(set(
                d.get("file_path")
                for _, d in self.graph.nodes(data=True)
                if d.get("file_path") != "external"
            ))
        }

    def _node_id(self, file_path: str, symbol_name: str) -> str:
        return f"{file_path}::{symbol_name}"

    def _resolve_call(self, raw_call: str) -> str:
        # strip self., object. prefixes to get base function name
        # e.g. "self.parser.parse" → "parse", "symbols.append" → "append"
        parts = raw_call.split(".")
        return parts[-1]

    def _find_node(self, symbol_name: str) -> str | None:
        for node_id, data in self.graph.nodes(data=True):
            if (data.get("symbol_name") == symbol_name
                    and data.get("file_path") != "external"):
                return node_id
        return None