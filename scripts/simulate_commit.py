import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indexer.invalidation.staleness_tracker import StalenessTracker
from indexer.summarizer.summary_store import SummaryStore
from common.models.summary_entry import SummaryEntry
from datetime import datetime

# 1. seed some fake summaries so we have something to invalidate
store = SummaryStore()
repo_id = "codebase-memory"

fake_summaries = [
    SummaryEntry(
        repo_id=repo_id,
        file_path="indexer/parser/ast_parser.py",
        summary="Abstract base class for all AST parsers.",
        commit_sha="abc123",
        source_files=["indexer/parser/ast_parser.py"],
    ),
    SummaryEntry(
        repo_id=repo_id,
        file_path="indexer/parser/python_parser.py",
        summary="Parses Python files using tree-sitter.",
        commit_sha="abc123",
        source_files=["indexer/parser/python_parser.py", "indexer/parser/ast_parser.py"],
    ),
    SummaryEntry(
        repo_id=repo_id,
        file_path="indexer/graph/call_graph.py",
        summary="Builds and queries a NetworkX call graph.",
        commit_sha="abc123",
        source_files=["indexer/graph/call_graph.py"],
    ),
]

for s in fake_summaries:
    store.upsert(s)
print("Seeded 3 summaries into MongoDB")

# 2. seed a fake cached answer
from indexer.invalidation.provenance_registry import ProvenanceRegistry
registry = ProvenanceRegistry()
registry.store(
    question="how does ast parsing work?",
    answer="The ASTParser abstract class defines the interface...",
    source_files=["indexer/parser/ast_parser.py", "indexer/parser/python_parser.py"],
    commit_sha="abc123",
)
print("Seeded 1 cached answer into MongoDB")

# 3. simulate a commit that changes ast_parser.py
print("\nSimulating commit: ast_parser.py changed...")
tracker = StalenessTracker(repo_id=repo_id)
result = tracker.process_commit(
    changed_files=["indexer/parser/ast_parser.py"],
    commit_sha="def456",
)

# 4. verify
print("\nVerification:")
stale = store.get_stale(repo_id)
print(f"  Stale summaries: {[s.file_path for s in stale]}")

cached = registry.get("how does ast parsing work?")
print(f"  Cached answer stale: {cached['stale']}")