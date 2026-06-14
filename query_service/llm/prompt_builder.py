class PromptBuilder:
    MAX_CONTEXT_CHARS = 12000   # safe limit before context gets noisy

    def build(self, question: str, chunks: list[dict], graph_neighbors: list[dict] = None) -> str:
        context_parts = []
        total_chars = 0

        for chunk in chunks:
            block = (
                f"### {chunk['file_path']} :: {chunk.get('symbol_name', 'module-level')}\n"
                f"Lines {chunk['line_start']}-{chunk['line_end']}\n"
                f"```\n{chunk['content']}\n```"
            )
            if total_chars + len(block) > self.MAX_CONTEXT_CHARS:
                break
            context_parts.append(block)
            total_chars += len(block)

        # append graph neighbor context if provided
        if graph_neighbors:
            neighbor_summary = "### Related symbols (from call graph):\n"
            for n in graph_neighbors[:5]:   # cap at 5 neighbors
                neighbor_summary += f"- {n['file_path']} :: {n['symbol_name']}\n"
            context_parts.append(neighbor_summary)

        context = "\n\n".join(context_parts)

        return f"""You are an expert software engineer analyzing a codebase.
Answer the question using ONLY the provided code context.
If the answer is not in the context, say so clearly.
Always mention which file and function your answer is based on.

## Codebase Context
{context}

## Question
{question}

## Answer"""