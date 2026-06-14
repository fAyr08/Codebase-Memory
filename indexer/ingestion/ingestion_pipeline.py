import os
from pathlib import Path
from indexer.parser.python_parser import PythonParser
from indexer.parser.ast_parser import ASTParser
from indexer.graph.call_graph import CallGraph
from indexer.graph.graph_store import GraphStore
from indexer.embedding.embedding_service import EmbeddingService
from indexer.embedding.qdrant_client import QdrantStore

SUPPORTED_PARSERS: list[ASTParser] = [
    PythonParser(),
]

class IngestionPipeline:
    def __init__(self):
        self.embedder = EmbeddingService()
        self.qdrant = QdrantStore()
        self.graph_store = GraphStore()

    def index_repo(self, repo_path: str, repo_id: str, commit_sha: str = "HEAD") -> dict:
        print(f"\nIndexing repo: {repo_path} (id={repo_id}, sha={commit_sha})")

        graph = CallGraph()
        total_chunks = 0
        total_files = 0
        skipped = 0

        for file_path in self._walk_repo(repo_path):
            parser = self._get_parser(file_path)
            if not parser:
                skipped += 1
                continue

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()

                if not content.strip():
                    continue

                # 1. Parse → symbols + imports
                relative_path = os.path.relpath(file_path, repo_path)
                parsed = parser.parse(relative_path, content, commit_sha)

                # 2. Add to call graph
                graph.add_file(parsed.file_path, parsed.symbols)

                # 3. Chunk by symbol boundary
                chunks = self.embedder.chunk_file(parsed)

                # 4. Embed + upsert into Qdrant
                if chunks:
                    pairs = self.embedder.embed_chunks(chunks)
                    self.qdrant.upsert_batch(pairs)
                    total_chunks += len(chunks)

                total_files += 1
                print(f"  ✓ {relative_path} ({len(chunks)} chunks)")

            except Exception as e:
                print(f"  ✗ {file_path}: {e}")
                continue

        # 5. Save call graph
        self.graph_store.save(repo_id, graph)

        stats = {
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "files_indexed": total_files,
            "files_skipped": skipped,
            "chunks_stored": total_chunks,
            "graph": graph.stats(),
        }

        print(f"\nDone: {stats}")
        return stats

    def index_changed_files(self, repo_path: str, repo_id: str,
                             changed_files: list[str], commit_sha: str) -> dict:
        """
        Incremental reindex — only process changed files.
        Called by git_watcher on each commit.
        """
        print(f"\nIncremental index: {len(changed_files)} changed files")

        # load existing graph, update it
        graph = self.graph_store.load(repo_id) or CallGraph()
        total_chunks = 0

        for relative_path in changed_files:
            file_path = os.path.join(repo_path, relative_path)
            parser = self._get_parser(file_path)
            if not parser or not os.path.exists(file_path):
                continue

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()

                parsed = parser.parse(relative_path, content, commit_sha)

                # remove old vectors for this file, insert fresh ones
                self.qdrant.delete_by_file(relative_path)
                graph.add_file(parsed.file_path, parsed.symbols)

                chunks = self.embedder.chunk_file(parsed)
                if chunks:
                    pairs = self.embedder.embed_chunks(chunks)
                    self.qdrant.upsert_batch(pairs)
                    total_chunks += len(chunks)

                print(f"  ✓ re-indexed {relative_path}")

            except Exception as e:
                print(f"  ✗ {relative_path}: {e}")
                continue

        self.graph_store.save(repo_id, graph)
        return {"files_reindexed": len(changed_files), "chunks_stored": total_chunks}

    def _walk_repo(self, repo_path: str):
        IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv",
                       "venv", ".mypy_cache", ".pytest_cache", "dist", "build"}
        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
            for fname in files:
                yield os.path.join(root, fname)

    def _get_parser(self, file_path: str) -> ASTParser | None:
        for parser in SUPPORTED_PARSERS:
            if parser.supports(file_path):
                return parser
        return None