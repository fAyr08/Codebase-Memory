import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indexer.invalidation.provenance_registry import ProvenanceRegistry
from query_service.retrieval.context_assembler import ContextAssembler
from query_service.llm.llm_service import LLMService
from query_service.llm.prompt_builder import PromptBuilder

REPO_ID = "codebase-memory"

QUESTIONS_COLD = [
    "how does the call graph get built from parsed files?",
    "how are files chunked for embedding?",
    "how does staleness tracking work?",
]

QUESTIONS_VARIANT = [
    "how is the call graph constructed?",
    "how does the chunking of files work for embeddings?",
    "how are cached answers marked as stale?",
]

assembler = ContextAssembler(repo_id=REPO_ID)
llm = LLMService()
prompt_builder = PromptBuilder()
registry = ProvenanceRegistry()


def answer_cold(question: str) -> tuple[str, float]:
    start = time.perf_counter()
    chunks, neighbors = assembler.assemble(question)
    prompt = prompt_builder.build(question, chunks, neighbors)
    answer = llm.answer(prompt)
    elapsed = time.perf_counter() - start

    source_files = list(set(c["file_path"] for c in chunks))
    registry.store(question, answer, source_files, commit_sha="benchmark")

    return answer, elapsed


def answer_cached(question: str) -> tuple[str, float, str]:
    start = time.perf_counter()
    cached = registry.get(question)
    elapsed = time.perf_counter() - start

    if not cached:
        return "", elapsed, "miss"

    match_type = cached.get("match_type", "exact")
    if match_type == "semantic":
        label = (
            f"semantic (similarity={cached.get('similarity')}) "
            f"matched: '{cached.get('matched_question')}'"
        )
        return cached["answer"], elapsed, label

    return cached["answer"], elapsed, "exact"


def run():
    print("=" * 60)
    print("CODEBASE MEMORY — BENCHMARK")
    print("=" * 60)

    cold_times = []
    cached_exact_times = []
    cached_variant_times = []
    variant_hits = 0

    for original, variant in zip(QUESTIONS_COLD, QUESTIONS_VARIANT):
        print(f"\nQ (original): {original}")
        print(f"Q (variant) : {variant}")

        # cold run — original question
        print("  [cold - original]        ", end="", flush=True)
        _, cold_t = answer_cold(original)
        cold_times.append(cold_t)
        print(f"{cold_t:.2f}s")

        # cached — exact same question
        print("  [cached - exact match]   ", end="", flush=True)
        _, exact_t, match = answer_cached(original)
        cached_exact_times.append(exact_t)
        speedup = cold_t / exact_t if exact_t > 0 else float("inf")
        print(f"{exact_t * 1000:.2f}ms  ✓ {match}  ({speedup:.0f}x speedup)")

        # cached — variant question
        print("  [cached - variant]       ", end="", flush=True)
        answer, var_t, match = answer_cached(variant)

        if match != "miss":
            cached_variant_times.append(var_t)
            variant_hits += 1
            print(f"{var_t * 1000:.2f}ms  ✓ {match}")
        else:
            # full cold run on variant — genuine cache miss
            start = time.perf_counter()
            _, var_t = answer_cold(variant)
            elapsed = time.perf_counter() - start
            cached_variant_times.append(elapsed)
            print(f"{elapsed:.2f}s   ✗ miss")

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    avg_cold    = sum(cold_times) / len(cold_times)
    avg_exact   = sum(cached_exact_times) / len(cached_exact_times)
    avg_speedup = avg_cold / avg_exact if avg_exact > 0 else float("inf")

    print(f"  avg cold response          : {avg_cold:.2f}s")
    print(f"  avg cached (exact match)   : {avg_exact * 1000:.2f}ms   → {avg_speedup:.0f}x speedup")
    print(f"  variant cache hit rate     : {variant_hits}/{len(QUESTIONS_VARIANT)}", end="")

    if variant_hits == len(QUESTIONS_VARIANT):
        avg_variant = sum(cached_variant_times) / len(cached_variant_times)
        print(f"   → avg {avg_variant * 1000:.2f}ms")
    elif variant_hits > 0:
        hits = cached_variant_times[:variant_hits]
        avg_hit = sum(hits) / len(hits)
        print(f"   → partial hits, avg {avg_hit * 1000:.2f}ms on hits")
    else:
        print(f"   → all misses, full LLM call each time")

    print()
    print("  Retrieval architecture:")
    print("    1. vector search (all-MiniLM-L6-v2 embeddings → Qdrant)")
    print("    2. call graph expansion (NetworkX, 1-hop neighbors)")
    print("    3. exact-match cache  → O(1) MongoDB lookup by question hash")
    print("    4. semantic cache     → cosine similarity over question embeddings")
    print()
    print("  Invalidation:")
    print("    cached answers store source_files[] provenance")
    print("    on commit → staleness_tracker marks answers stale in O(changed_files)")
    print("    via MongoDB $in query — no full cache scan needed")
    print()


if __name__ == "__main__":
    run()