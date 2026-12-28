"""Tree-sitter C/C++ parsing and function-definition extraction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tree_sitter import Language, Parser
import tree_sitter_cpp

from .ast_utils import (
    PREPROC_CONDITIONAL_TYPES,
    clean_scope,
    find_function_declarator,
    node_text_raw,
    point_line,
)


@dataclass(frozen=True)
class ExtractedFunction:
    name: str
    start_line: int
    end_line: int
    definition: Any
    body: Any | None
    pre_unsupported: str | None


@dataclass(frozen=True)
class FileParseFailure:
    line: int
    line_count: int


def _parser() -> Parser:
    return Parser(Language(tree_sitter_cpp.language()))


def _first_error_line(root: Any) -> int:
    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_error or node.is_missing:
            return point_line(node.start_point)
        stack.extend(reversed(node.children))
    return 1


def _declarator_name(definition: Any) -> str:
    fdecl = find_function_declarator(definition.child_by_field_name("declarator"))
    if fdecl is None:
        return "<anonymous>"
    decl = fdecl.child_by_field_name("declarator")
    if decl is None:
        return "<anonymous>"
    raw = "".join(node_text_raw(decl).split())
    return raw or "<anonymous>"


def _qualify(scope: str, base: str) -> str:
    if not scope:
        return base
    if base == scope or base.startswith(scope + "::"):
        return base
    return f"{scope}::{base}"


class _Extractor:
    def __init__(self, source: bytes) -> None:
        self.source = source
        self.functions: list[ExtractedFunction] = []

    def extract(self, root: Any) -> list[ExtractedFunction]:
        self._walk_children(root, scope="", template=False, preproc=False)
        return self.functions

    def _walk_children(
        self, node: Any, *, scope: str, template: bool, preproc: bool
    ) -> None:
        for child in node.named_children:
            self._walk_node(child, scope=scope, template=template, preproc=preproc)

    def _walk_node(
        self, node: Any, *, scope: str, template: bool, preproc: bool
    ) -> None:
        ntype = node.type
        if ntype in ("comment", "preproc_include", "preproc_def", "preproc_function_def"):
            return

        if ntype in (
            "translation_unit",
            "declaration_list",
            "field_declaration_list",
            "linkage_specification",
        ):
            self._walk_children(node, scope=scope, template=template, preproc=preproc)
            return

        if ntype == "namespace_definition":
            name_node = node.child_by_field_name("name")
            ns_name = clean_scope(node_text_raw(name_node)) if name_node is not None else ""
            new_scope = f"{scope}::{ns_name}" if scope and ns_name else (scope or ns_name)
            body = node.child_by_field_name("body")
            if body is not None:
                self._walk_node(
                    body, scope=new_scope, template=template, preproc=preproc
                )
            return

        if ntype == "template_declaration":
            self._walk_children(node, scope=scope, template=True, preproc=preproc)
            return

        if ntype in PREPROC_CONDITIONAL_TYPES:
            self._walk_children(node, scope=scope, template=template, preproc=True)
            return

        if ntype in ("struct_specifier", "class_specifier", "union_specifier"):
            name_node = node.child_by_field_name("name")
            cls_name = (
                clean_scope(node_text_raw(name_node)) if name_node is not None else ""
            )
            new_scope = (
                f"{scope}::{cls_name}" if scope and cls_name else (scope or cls_name)
            )
            body = node.child_by_field_name("body")
            if body is not None and body.type == "field_declaration_list":
                self._walk_node(
                    body, scope=new_scope, template=template, preproc=preproc
                )
            return

        if ntype == "type_definition":
            self._walk_children(node, scope=scope, template=template, preproc=preproc)
            return

        if ntype == "declaration":
            # A declaration can wrap an inline struct/class/union definition.
            for child in node.named_children:
                if child.type in (
                    "struct_specifier",
                    "class_specifier",
                    "union_specifier",
                ):
                    self._walk_node(
                        child, scope=scope, template=template, preproc=preproc
                    )
            return

        if ntype == "function_definition":
            self._add_function(node, scope=scope, template=template, preproc=preproc)
            return

    def _add_function(
        self, node: Any, *, scope: str, template: bool, preproc: bool
    ) -> None:
        base = _declarator_name(node)
        name = _qualify(scope, base)
        body = node.child_by_field_name("body")

        pre_unsupported: str | None = None
        if preproc:
            pre_unsupported = "preprocessor conditional"
        elif template:
            pre_unsupported = "template"
        else:
            for child in node.named_children:
                if child.type == "field_initializer_list":
                    pre_unsupported = "constructor initializer list"
                    break

        self.functions.append(
            ExtractedFunction(
                name=name,
                start_line=point_line(node.start_point),
                end_line=point_line(node.end_point),
                definition=node,
                body=body,
                pre_unsupported=pre_unsupported,
            )
        )


def parse_source(content: str) -> tuple[Any | None, bytes, FileParseFailure | None]:
    """Parse source bytes, returning ``(root, source_bytes, failure)``.

    Tree-sitter parse failures are reported with only a safe line number; no
    source text is included in the failure object.
    """
    source = content.encode("utf-8", errors="replace")
    line_count = max(1, content.count("\n") + 1)
    try:
        tree = _parser().parse(source)
    except Exception:
        return None, source, FileParseFailure(line=1, line_count=line_count)
    root = tree.root_node if tree is not None else None
    if root is None or root.has_error:
        line = _first_error_line(root) if root is not None else 1
        return None, source, FileParseFailure(line=line, line_count=line_count)
    return root, source, None


def extract_functions(
    content: str,
) -> tuple[list[ExtractedFunction], bytes, FileParseFailure | None]:
    root, source, failure = parse_source(content)
    if failure is not None or root is None:
        return [], source, failure
    extractor = _Extractor(source)
    functions = extractor.extract(root)
    return functions, source, None
