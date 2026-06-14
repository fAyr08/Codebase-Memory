`# Codebase Memory

A persistent memory layer for AI-assisted software development.
Instead of re-scanning a repository on every query, this system
maintains a continuously updated understanding of the codebase —
shared across engineers, invalidated automatically on every commit.

![Query UI](ui/screenshot.png)

---

## The Problem

Every time an engineer asks an AI assistant a question about a codebase,
the assistant starts from scratch. Same files re-read, same structure
re-discovered, same reasoning repeated. At team scale this means:

- Redundant computation across engineers asking similar questions
- Slow responses while the AI re-discovers architecture it already knew
- Valuable reasoning discarded instead of reused

## The Solution

Treat the repository as having a persistent **digital twin**:

```
Git Repository
    → AST Parser + Call Graph
    → Embeddings (chunked by symbol boundary, not token count)
    → Qdrant (vector store) + MongoDB (reasoning cache)
    → FastAPI query layer
    → Engineers / AI Agents
```

Indexed once. Updated incrementally on every commit. Shared across the team.

---

## Results

Benchmarked on this codebase (Python, ~15 files) using llama3.2 locally:

| Query type              | Response time | Notes                        |
|-------------------------|---------------|------------------------------|
| Cold (first query)      | 5.20s         | Parse → retrieve → LLM       |
| Cached (exact match)    | 1.77ms        | MongoDB lookup, no LLM call  |
| Cached (variant phrase) | 4.65s         | Cache miss — exact match only|

**2942x speedup on repeated queries.**

Cache misses on rephrased questions are a known limitation.
Semantic cache matching (embed question → cosine similarity over cached
question vectors) is the planned v2 improvement.

---

## Architecture

```
┌─────────────────────────────────────────────┐
│               INGESTION LAYER               │
│                                             │
│  git commit → GitWatcher                   │
│      → CommitAnalyzer (changed files)       │
│      → ASTParser (tree-sitter)              │
│      → CallGraphBuilder (NetworkX DiGraph)  │
│      → EmbeddingService (by symbol boundary)│
│      → QdrantStore (vector upsert)          │
│      → StalenessTracker (invalidation)      │
└─────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────┐
│               KNOWLEDGE LAYER               │
│                                             │
│  Qdrant        — vector embeddings          │
│  MongoDB       — summaries + reasoning cache│
│  NetworkX      — call graph (serialized)    │
│                                             │
│  Every entry stamped with:                  │
│    commit_sha, source_files[], stale: bool  │
└─────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────┐
│               QUERY LAYER                   │
│                                             │
│  POST /query                                │
│      → check reasoning cache (exact match)  │
│      → vector search (Qdrant)               │
│      → graph expansion (call graph, 1 hop)  │
│      → prompt assembly                      │
│      → LLM answer                           │
│      → store in reasoning cache             │
└─────────────────────────────────────────────┘
```

---

## The Hard Part: Semantic Cache Invalidation

The interesting engineering problem is not retrieval — it is knowing
**which cached answers are stale** after a commit.

Naive approach: invalidate everything on every commit. Destroys hit rate.

This system tracks **provenance**: every cached answer records which
source files contributed to it.

```python
# stored in MongoDB on every cache write
{
  "question": "how does the call graph get built?",
  "answer": "...",
  "source_files": ["indexer/graph/call_graph.py", "indexer/parser/python_parser.py"],
  "commit_sha": "abc123",
  "stale": false
}
```

On commit, the invalidation pipeline:

1. Extracts changed files from git diff
2. Traverses call graph to find **transitive dependents**
   (if `ast_parser.py` changes, `python_parser.py` is also affected)
3. Marks all summaries and cached answers stale via a single MongoDB
   `$in` query — O(changed files), not O(cache size)

```
commit: ast_parser.py changed
    → call graph traversal finds: python_parser.py depends on it
    → affected = {ast_parser.py, python_parser.py}
    → 2 summaries marked stale
    → 1 cached answer marked stale
    → stale entries served with warning, not deleted
```

Stale entries are kept (not deleted) because a stale answer is still
useful as a rough guide. A missing answer forces a full LLM call.

---

## Key Design Decisions

**Chunk by symbol boundary, not token count.**
AST parsing gives us function and class boundaries for free.
Chunking along these boundaries means each vector represents a
complete unit of logic, not an arbitrary slice of text.

**Call graph for retrieval expansion.**
Vector search finds semantically similar code. Call graph traversal
finds structurally related code. Both are needed. A query about
`PaymentService` should also surface code that calls into it.

**Exact-match cache as v1, semantic cache as v2.**
Exact matching (`sha256` of question) is simple, fast, and zero false
positives. The hit rate is lower but every hit is correct. Semantic
matching (embed question → cosine similarity over cached questions)
extends hits to synonym phrasings at the cost of occasional false
positives. Planned for v2.

**Stale flag, not deletion.**
Cache entries are marked `stale: true`, not removed. The query layer
can serve stale answers with a staleness warning rather than falling
back to a full LLM call. Engineers can decide whether to trust a
slightly stale answer.

---

## Stack

| Component     | Technology                        |
|---------------|-----------------------------------|
| AST Parsing   | tree-sitter                       |
| Call Graph    | NetworkX DiGraph                  |
| Embeddings    | sentence-transformers (local)     |
| Vector Store  | Qdrant                            |
| Cache + Store | MongoDB                           |
| Event Bus     | Kafka (aiokafka)                  |
| API           | FastAPI + uvicorn                 |
| LLM           | Ollama / llama3.2 (swappable)     |

---

## Running Locally

**Prerequisites:** Docker, Python 3.11+, Poetry, Ollama

```bash
# 1. start infrastructure
docker-compose up -d

# 2. pull local LLM
ollama pull llama3.2

# 3. install dependencies
poetry install

# 4. configure
cp .env.example .env
# edit .env — add API keys if using OpenAI/Anthropic

# 5. index a repository
poetry run python scripts/index_repo.py --path /path/to/your/repo

# 6. start the API
poetry run uvicorn query_service.api.main:app --reload --port 8000

# 7. open the UI
cd ui && python3 -m http.server 3000
# visit http://localhost:3000

# 8. watch for commits (optional)
poetry run python scripts/watch_repo.py --path /path/to/your/repo --interval 30
```

---

## Limitations

- **Exact-match cache only.** Rephrased questions miss the cache.
  Semantic cache matching planned for v2.
- **Python only.** Java parser stub exists but is not wired in.
  Adding a language requires implementing `ASTParser` and registering
  it in `IngestionPipeline`.
- **Cold-start edge case.** GitWatcher has no previous SHA on first
  run — the first commit diff is empty. Fixed by initializing from
  `git log -2` on startup.
- **Local LLM quality.** llama3.2 answer quality is noticeably weaker
  than GPT-4 / Claude. Switching is one line in `llm_service.py`.
- **Single repo.** Cross-repo dependency tracking requires inter-repo
  call graph edges. Planned.

---

## What I Would Build Next

1. **Semantic cache matching** — embed incoming questions, cosine
   search over cached question embeddings, serve if similarity > 0.92
2. **File summarizer** — LLM-generated file and module summaries
   stored in MongoDB, regenerated async when marked stale
3. **Java parser** — wire up the existing stub using tree-sitter-java
4. **GitHub webhook** — replace polling with push-based invalidation
5. **Cross-repo graph** — track inter-service dependencies at the
   import/API call level