from sentence_transformers import SentenceTransformer
from common.models.file_chunk import FileChunk
from indexer.parser.parsed_file import ParsedFile

class EmbeddingService:
    VECTOR_SIZE = 384   # all-MiniLM-L6-v2 output size

    def __init__(self):
        self.model = SentenceTransformer("all-MiniLM-L6-v2")

    def chunk_file(self, parsed: ParsedFile) -> list[FileChunk]:
        chunks = []
        lines = parsed.raw_content.splitlines()

        for i, symbol in enumerate(parsed.functions()):
            chunk_lines = lines[symbol.line_start: symbol.line_end + 1]
            content = "\n".join(chunk_lines)
            if not content.strip():
                continue
            chunks.append(FileChunk(
                file_path=parsed.file_path,
                content=content,
                language=parsed.language,
                chunk_index=i,
                line_start=symbol.line_start,
                line_end=symbol.line_end,
                symbol_name=symbol.name,
                commit_sha=parsed.commit_sha,
            ))

        if not chunks:
            chunks.append(FileChunk(
                file_path=parsed.file_path,
                content=parsed.raw_content,
                language=parsed.language,
                chunk_index=0,
                line_start=0,
                line_end=len(lines),
                symbol_name=None,
                commit_sha=parsed.commit_sha,
            ))

        return chunks

    def embed_chunks(self, chunks: list[FileChunk]) -> list[tuple[FileChunk, list[float]]]:
        if not chunks:
            return []
        texts = [self._chunk_to_text(c) for c in chunks]
        vectors = self.model.encode(texts, show_progress_bar=False).tolist()
        return list(zip(chunks, vectors))

    def embed_query(self, query: str) -> list[float]:
        return self.model.encode([query]).tolist()[0]

    def _chunk_to_text(self, chunk: FileChunk) -> str:
        return (
            f"File: {chunk.file_path}\n"
            f"Symbol: {chunk.symbol_name or 'module-level'}\n"
            f"Language: {chunk.language}\n"
            f"Lines: {chunk.line_start}-{chunk.line_end}\n\n"
            f"{chunk.content}"
        )