from abc import ABC, abstractmethod
from indexer.parser.parsed_file import ParsedFile

class ASTParser(ABC):
    @abstractmethod
    def parse(self, file_path: str, content: str, commit_sha: str = "") -> ParsedFile:
        pass

    @abstractmethod
    def supports(self, file_path: str) -> bool:
        pass