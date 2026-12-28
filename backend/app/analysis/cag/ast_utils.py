"""Low-level tree-sitter helpers shared by extraction and graph building."""

from __future__ import annotations

from typing import Any

# Literal leaf families normalised in tokens to reduce project-specific noise.
STRING_LITERAL_TYPES = {
    "string_literal",
    "concatenated_string",
    "raw_string_literal",
    "char_literal",
    "system_lib_string",
}
NUMBER_LITERAL_TYPES = {"number_literal"}

# Node types rejected by the unsupported-construct scan (checked in this order).
UNSUPPORTED_NODE_REASONS: dict[str, str] = {
    "goto_statement": "goto",
    "labeled_statement": "goto/label",
    "gnu_asm_expression": "inline assembly",
    "gnu_asm_statement": "inline assembly",
    "try_statement": "exception handling (try/catch)",
    "catch_clause": "exception handling (try/catch)",
    "throw_statement": "exception handling (throw)",
    "sehtry_statement": "exception handling (try)",
    "lambda_expression": "lambda expression",
    "for_range_loop": "range-based for loop",
    "template_type": "template",
    "template_function": "template",
    "template_argument_list": "template",
    "new_expression": "dynamic allocation (new)",
    "delete_expression": "dynamic deallocation (delete)",
    "using_declaration": "using declaration",
    "alias_declaration": "type alias declaration",
    "static_assert_statement": "static_assert",
    "co_await_expression": "coroutine",
    "co_return_statement": "coroutine",
    "co_yield_expression": "coroutine",
    "gnu_attribute": "GNU attribute",
    "field_initializer_list": "constructor initializer list",
}

SETJMP_NAMES = {
    "setjmp",
    "_setjmp",
    "sigsetjmp",
    "longjmp",
    "_longjmp",
    "siglongjmp",
}

# Tree-sitter node types that count as executable statements for the early
# construction safety cap (a pathological source could otherwise create a huge
# intermediate graph before the real 300-node limit is applied).
STATEMENT_NODE_TYPES = {
    "expression_statement",
    "declaration",
    "if_statement",
    "while_statement",
    "do_statement",
    "for_statement",
    "switch_statement",
    "return_statement",
    "break_statement",
    "continue_statement",
    "case_statement",
}

NON_SCALAR_TYPE_NODES = {
    "struct_specifier",
    "union_specifier",
    "class_specifier",
    "enum_specifier",
    "placeholder_type_specifier",
    "template_type",
    "dependent_type",
    "decltype",
    "array_type_declarator",
    "type_identifier",
    "qualified_identifier",
}

SCALAR_TYPE_NODES = {
    "primitive_type",
    "sized_type_identifier",
    "sized_type_specifier",
}

DECLARATION_MODIFIER_NODES = {
    "type_qualifier",
    "storage_class_specifier",
    "attribute_specifier",
    "attribute_declaration",
}

PREPROC_CONDITIONAL_TYPES = {
    "preproc_if",
    "preproc_ifdef",
    "preproc_else",
    "preproc_elif",
    "preproc_elifdef",
}


def decode_utf8(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def node_text(source: bytes, node: Any) -> str:
    return decode_utf8(source[node.start_byte : node.end_byte])


def clean_text(text: str) -> str:
    return text.strip()


def clean_scope(text: str) -> str:
    return "".join(text.split())


def point_line(point: Any) -> int:
    return int(point.row) + 1


def point_col(point: Any) -> int:
    return int(point.column) + 1


def make_tokens(
    root: Any,
    source: bytes,
    start_byte: int,
    end_byte: int,
    limit: int = 10,
) -> list[str]:
    """Extract <=limit identifier/keyword/literal tokens from a byte range.

    Comments are skipped; string/char literals become ``<STR>`` and number
    literals become ``<NUM>``. Only AST leaves are used, so no regular
    expression lexer is involved and source text is never executed.
    """
    tokens: list[str] = []

    def visit(node: Any) -> None:
        if len(tokens) >= limit:
            return
        if node.end_byte <= start_byte or node.start_byte >= end_byte:
            return
        ntype = node.type
        if ntype == "comment":
            return
        if ntype in STRING_LITERAL_TYPES or ntype in NUMBER_LITERAL_TYPES:
            if node.start_byte >= start_byte and node.end_byte <= end_byte:
                tokens.append("<STR>" if ntype in STRING_LITERAL_TYPES else "<NUM>")
            return
        if node.child_count == 0:
            if node.start_byte >= start_byte and node.end_byte <= end_byte:
                txt = decode_utf8(source[node.start_byte : node.end_byte]).strip()
                # Keep only identifiers, keywords and named literals; skip
                # punctuation and operator tokens (``;``, ``(``, ``==``...).
                if txt and (txt[0].isalpha() or txt[0] == "_"):
                    tokens.append(txt)
            return
        for child in node.children:
            visit(child)
            if len(tokens) >= limit:
                return

    visit(root)
    return tokens[:limit]


def find_function_declarator(declarator: Any) -> Any | None:
    """Unwrap pointer/reference/parenthesised declarators to function_declarator."""
    cur = declarator
    seen = 0
    while cur is not None and seen < 32:
        seen += 1
        if cur.type == "function_declarator":
            return cur
        if cur.type in (
            "pointer_declarator",
            "reference_declarator",
            "parenthesized_declarator",
            "init_declarator",
        ):
            nxt = cur.child_by_field_name("declarator")
            if nxt is None:
                return None
            cur = nxt
            continue
        return None
    return None


def function_parameters(definition: Any) -> list[Any]:
    """Return parameter_declaration nodes for a function definition."""
    fdecl = find_function_declarator(definition.child_by_field_name("declarator"))
    if fdecl is None:
        return []
    params = fdecl.child_by_field_name("parameters")
    if params is None:
        return []
    out: list[Any] = []
    for child in params.named_children:
        if child.type == "parameter_declaration":
            out.append(child)
    return out


def declarator_fields(node: Any) -> list[Any]:
    """Return the AST children that occupy the ``declarator`` field."""
    result: list[Any] = []
    for index, child in enumerate(node.children):
        if node.field_name_for_child(index) == "declarator":
            result.append(child)
    return result


def unwrap_init_declarator(node: Any) -> tuple[Any, Any | None]:
    """Return (inner declarator, initializer value or None)."""
    if node.type == "init_declarator":
        return node.child_by_field_name("declarator"), node.child_by_field_name("value")
    return node, None


def simple_scalar_declarator_name(declarator: Any) -> str | None:
    """Return the variable name only when the declarator is a bare identifier."""
    if declarator is None:
        return None
    if declarator.type == "init_declarator":
        declarator = declarator.child_by_field_name("declarator")
    if declarator is None:
        return None
    if declarator.type == "identifier":
        return node_text_raw(declarator)
    return None


def node_text_raw(node: Any) -> str:
    return decode_utf8(node.text).strip()


def declaration_type_nodes(declaration: Any) -> list[Any]:
    """Return the direct type-ish children of a declaration/parameter node."""
    out: list[Any] = []
    for index, child in enumerate(declaration.children):
        field = declaration.field_name_for_child(index)
        if field == "declarator":
            continue
        if child.type in (
            ",",
            ";",
            "=",
            ":",
            "comment",
            "init_declarator",
            "identifier",
            "number_literal",
            "string_literal",
        ):
            continue
        if field == "type" or child.type in (
            "primitive_type",
            "sized_type_identifier",
            "type_identifier",
            "type_qualifier",
            "storage_class_specifier",
            "struct_specifier",
            "union_specifier",
            "class_specifier",
            "enum_specifier",
            "placeholder_type_specifier",
            "template_type",
            "dependent_type",
            "decltype",
            "qualified_identifier",
        ):
            out.append(child)
        elif child.type in ("type_descriptor",):
            out.append(child)
    return out


def declaration_is_scalar(declaration: Any) -> bool:
    """Conservative scalar check for a declaration/parameter node.

    Only built-in/primitive/sized scalar types are accepted. Typedef-like
    ``type_identifier`` and qualified names are rejected so the dataflow
    approximation never guesses about unknown scalar/aggregate types.
    """
    has_scalar_type = False
    for index, child in enumerate(declaration.children):
        if declaration.field_name_for_child(index) == "declarator":
            continue
        ntype = child.type
        if ntype in (
            ",",
            ";",
            "=",
            ":",
            "comment",
            "init_declarator",
            "identifier",
            "number_literal",
            "string_literal",
        ):
            continue
        if ntype in NON_SCALAR_TYPE_NODES:
            return False
        if ntype in SCALAR_TYPE_NODES:
            has_scalar_type = True
            continue
        if ntype in DECLARATION_MODIFIER_NODES:
            continue
        if ntype == "type_descriptor":
            # C++ type descriptor (e.g. cast target); treat unknown as non-scalar.
            return False
        # Any other direct child that is not punctuation/comment is a type-ish
        # construct we do not model; stay conservative.
        if declaration.field_name_for_child(index) == "type":
            return False
    return has_scalar_type


def has_declaration_initializer(declaration: Any) -> bool:
    """True if declaration has at least one initialized declarator/value."""
    if declaration.child_by_field_name("value") is not None:
        return True
    for child in declaration.children:
        if child.type == "init_declarator" and child.child_by_field_name("value") is not None:
            return True
    return False


def iter_declaration_bindings(declaration: Any) -> list[tuple[Any, Any | None]]:
    """Return (declarator_node, initializer_value) pairs for a declaration.

    The declarator value is the raw declarator node (possibly init_declarator);
    callers can use :func:`unwrap_init_declarator`.
    """
    pairs: list[tuple[Any, Any | None]] = []
    direct_value = declaration.child_by_field_name("value")
    decls = declarator_fields(declaration)
    for child in decls:
        inner, value = unwrap_init_declarator(child)
        if value is None and direct_value is not None and len(decls) == 1:
            value = direct_value
        pairs.append((inner, value))
    return pairs
