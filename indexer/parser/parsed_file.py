from dataclasses import dataclass, field
from common.models.symbol import Symbol

@dataclass
class ParsedFile:
    file_path: str
    language: str
    raw_content: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    commit_sha: str = ""

    def functions(self):
        from common.models.symbol import SymbolType
        return [s for s in self.symbols if s.symbol_type in (SymbolType.FUNCTION, SymbolType.METHOD)]

    def classes(self):
        from common.models.symbol import SymbolType
        return [s for s in self.symbols if s.symbol_type == SymbolType.CLASS]