from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from query_service.retrieval.context_assembler import ContextAssembler
from query_service.llm.llm_service import LLMService
from query_service.llm.prompt_builder import PromptBuilder
from indexer.invalidation.provenance_registry import ProvenanceRegistry

app = FastAPI(title="Codebase Memory")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

assembler = ContextAssembler(repo_id="codebase-memory")
llm = LLMService()
prompt_builder = PromptBuilder()
registry = ProvenanceRegistry()


class QueryRequest(BaseModel):
    question: str
    top_k: int = 5


class CacheInfo(BaseModel):
    hit: bool
    match_type: str | None = None        # "exact" | "semantic" | None
    similarity: float | None = None
    matched_question: str | None = None
    stale: bool = False


class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]
    graph_neighbors: list[str]
    cache: CacheInfo
    latency_ms: float


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    import time
    start = time.perf_counter()

    # 1. check cache first
    cached = registry.get(req.question)

    if cached and not cached.get("stale"):
        elapsed = (time.perf_counter() - start) * 1000
        return QueryResponse(
            answer=cached["answer"],
            sources=[],
            graph_neighbors=[],
            cache=CacheInfo(
                hit=True,
                match_type=cached.get("match_type", "exact"),
                similarity=cached.get("similarity"),
                matched_question=cached.get("matched_question"),
                stale=False,
            ),
            latency_ms=round(elapsed, 2),
        )

    # 2. cache miss — full retrieval + LLM
    chunks, neighbors = assembler.assemble(req.question, top_k=req.top_k)
    prompt = prompt_builder.build(req.question, chunks, neighbors)
    answer = llm.answer(prompt)

    # 3. store in cache
    source_files = list(set(c["file_path"] for c in chunks))
    registry.store(req.question, answer, source_files, commit_sha="live")

    elapsed = (time.perf_counter() - start) * 1000

    return QueryResponse(
        answer=answer,
        sources=[
            {
                "file": c["file_path"],
                "symbol": c.get("symbol_name"),
                "lines": f"{c['line_start']}-{c['line_end']}",
                "score": round(c["score"], 3),
            }
            for c in chunks
        ],
        graph_neighbors=[
            f"{n['file_path']} :: {n['symbol_name']}"
            for n in neighbors
        ],
        cache=CacheInfo(hit=False),
        latency_ms=round(elapsed, 2),
    )


@app.get("/health")
def health():
    return {"status": "ok"}