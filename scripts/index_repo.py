import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indexer.ingestion.ingestion_pipeline import IngestionPipeline
import subprocess

def get_current_sha(repo_path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_path, capture_output=True, text=True
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Index a repository into codebase memory")
    parser.add_argument("--path", required=True, help="Path to the repository")
    parser.add_argument("--id", default=None, help="Repo ID (defaults to folder name)")
    args = parser.parse_args()

    repo_path = os.path.abspath(args.path)
    repo_id = args.id or os.path.basename(repo_path)
    commit_sha = get_current_sha(repo_path)

    pipeline = IngestionPipeline()
    stats = pipeline.index_repo(repo_path, repo_id, commit_sha)

    print(f"\nSummary:")
    print(f"  Files indexed : {stats['files_indexed']}")
    print(f"  Chunks stored : {stats['chunks_stored']}")
    print(f"  Graph nodes   : {stats['graph']['nodes']}")
    print(f"  Graph edges   : {stats['graph']['edges']}")