from indexer.invalidation.provenance_registry import ProvenanceRegistry
from indexer.summarizer.summary_store import SummaryStore
from indexer.graph.graph_store import GraphStore

class StalenessTracker:
    """
    Given a list of changed files from a commit:
    1. Find all files affected via call graph (transitive dependents)
    2. Mark their summaries stale in MongoDB
    3. Mark any cached Q&A answers that used those files as stale
    """
    def __init__(self, repo_id: str):
        self.repo_id = repo_id
        self.provenance = ProvenanceRegistry()
        self.summary_store = SummaryStore()
        self.graph_store = GraphStore()

    def process_commit(self, changed_files: list[str], commit_sha: str) -> dict:
        print(f"\nStaleness check for commit {commit_sha}")
        print(f"  Directly changed: {changed_files}")

        # 1. expand via call graph — find transitive dependents
        graph = self.graph_store.load(self.repo_id)
        if graph:
            affected_files = list(graph.get_affected_files(changed_files))
        else:
            affected_files = changed_files

        print(f"  Affected (incl. dependents): {affected_files}")

        # 2. mark summaries stale
        stale_summaries = self.summary_store.mark_stale(self.repo_id, affected_files)

        # 3. mark cached answers stale
        stale_answers = self.provenance.invalidate_by_files(self.repo_id, affected_files)

        result = {
            "commit_sha": commit_sha,
            "directly_changed": len(changed_files),
            "affected_files": len(affected_files),
            "summaries_marked_stale": stale_summaries,
            "answers_marked_stale": stale_answers,
        }

        print(f"  Result: {result}")
        return result