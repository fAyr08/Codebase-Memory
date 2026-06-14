import subprocess
import time
import os
from indexer.invalidation.staleness_tracker import StalenessTracker
from indexer.ingestion.ingestion_pipeline import IngestionPipeline

class GitWatcher:
    """
    Polls git log every N seconds.
    On new commit: triggers incremental reindex + staleness cascade.
    """
    def __init__(self, repo_path: str, repo_id: str, poll_interval: int = 30):
        self.repo_path = repo_path
        self.repo_id = repo_id
        self.poll_interval = poll_interval
        self.last_sha = self._current_sha()
        self.tracker = StalenessTracker(repo_id)
        self.pipeline = IngestionPipeline()
        print(f"GitWatcher started. Watching {repo_path} at SHA {self.last_sha}")

    def watch(self):
        while True:
            time.sleep(self.poll_interval)
            current = self._current_sha()
            if current != self.last_sha:
                print(f"\nNew commit detected: {self.last_sha} → {current}")
                changed = self._changed_files(self.last_sha, current)
                print(f"Changed files: {changed}")

                # 1. reindex changed files
                self.pipeline.index_changed_files(
                    self.repo_path, self.repo_id, changed, current
                )

                # 2. cascade staleness
                self.tracker.process_commit(changed, current)

                self.last_sha = current
            else:
                print(f"No new commits. HEAD={current}")

    def _current_sha(self) -> str:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=self.repo_path,
            capture_output=True, text=True
        )
        return result.stdout.strip()

    def _changed_files(self, old_sha: str, new_sha: str) -> list[str]:
        result = subprocess.run(
            ["git", "diff", "--name-only", old_sha, new_sha],
            cwd=self.repo_path,
            capture_output=True, text=True
        )
        return [
            f for f in result.stdout.strip().splitlines()
            if f.endswith(".py")
        ]