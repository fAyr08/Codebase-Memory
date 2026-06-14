import sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indexer.ingestion.git_watcher import GitWatcher

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--id", default=None)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()

    repo_path = os.path.abspath(args.path)
    repo_id = args.id or os.path.basename(repo_path)

    watcher = GitWatcher(repo_path, repo_id, poll_interval=args.interval)
    watcher.watch()