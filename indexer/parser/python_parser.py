import tree_sitter_python as tspython
from tree_sitter import Language, Parser, Node
from indexer.parser.ast_parser import ASTParser
from indexer.parser.parsed_file import ParsedFile
from common.models.symbol import Symbol, SymbolType

PY_LANGUAGE = Language(tspython.language())

class PythonParser(ASTParser):
    def __init__(self):
        self.parser = Parser(PY_LANGUAGE)

    def supports(self, file_path: str) -> bool:
        return file_path.endswith(".py")

    def parse(self, file_path: str, content: str, commit_sha: str = "") -> ParsedFile:
        tree = self.parser.parse(content.encode())
        root = tree.root_node

        symbols = []
        imports = []

        self._walk(root, content, file_path, symbols, imports, parent=None)

        return ParsedFile(
            file_path=file_path,
            language="python",
            raw_content=content,
            symbols=symbols,
            imports=imports,
            commit_sha=commit_sha,
        )

    def extract_class_names(self, parsed_file: ParsedFile) -> list[str]:
        return [symbol.name for symbol in parsed_file.classes()]

    def _walk(self, node: Node, content: str, file_path: str,
              symbols: list, imports: list, parent: str | None):

        if node.type == "function_definition":
            name = self._get_child_text(node, "identifier", content)
            calls = self._extract_calls(node, content)
            sym_type = SymbolType.METHOD if parent else SymbolType.FUNCTION
            symbols.append(Symbol(
                name=name,
                symbol_type=sym_type,
                file_path=file_path,
                line_start=node.start_point[0],
                line_end=node.end_point[0],
                parent=parent,
                calls=calls,
            ))
            # walk children with this function as parent context
            for child in node.children:
                self._walk(child, content, file_path, symbols, imports, parent=name)
            return

        if node.type == "class_definition":
            name = self._get_child_text(node, "identifier", content)
            symbols.append(Symbol(
                name=name,
                symbol_type=SymbolType.CLASS,
                file_path=file_path,
                line_start=node.start_point[0],
                line_end=node.end_point[0],
                parent=None,
                calls=[],
            ))
            for child in node.children:
                self._walk(child, content, file_path, symbols, imports, parent=name)
            return

        if node.type in ("import_statement", "import_from_statement"):
            imports.append(content[node.start_byte:node.end_byte])

        for child in node.children:
            self._walk(child, content, file_path, symbols, imports, parent=parent)

    def _get_child_text(self, node: Node, child_type: str, content: str) -> str:
        for child in node.children:
            if child.type == child_type:
                return content[child.start_byte:child.end_byte]
        return "unknown"

    def _extract_calls(self, node: Node, content: str) -> list[str]:
        calls = []
        self._find_calls(node, content, calls)
        return list(set(calls))

    def _find_calls(self, node: Node, content: str, calls: list):
        if node.type == "call":
            func_node = node.child_by_field_name("function")
            if func_node:
                calls.append(content[func_node.start_byte:func_node.end_byte])
        for child in node.children:
            self._find_calls(child, content, calls)
