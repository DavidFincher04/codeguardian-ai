"""Statement-level CAG construction for a single C/C++ function.

The builder never executes or compiles source. It works purely on the
tree-sitter AST, creates one node per executable statement/control predicate
plus synthetic ENTRY/EXIT nodes, and derives six edge types:

``ast``, ``cfg``, ``control`` (post-dominator frontier), ``data`` (reaching
definitions), ``dom`` and ``postdom`` (iterative set-based dataflow trees).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .ast_utils import (
    NUMBER_LITERAL_TYPES,
    PREPROC_CONDITIONAL_TYPES,
    SETJMP_NAMES,
    STRING_LITERAL_TYPES,
    UNSUPPORTED_NODE_REASONS,
    declaration_is_scalar,
    declarator_fields,
    find_function_declarator,
    function_parameters,
    iter_declaration_bindings,
    make_tokens,
    node_text,
    node_text_raw,
    point_line,
    point_col,
    unwrap_init_declarator,
)
from .constants import (
    CAG_BUILDER_VERSION,
    CAG_SCHEMA_VERSION,
    EDGE_TYPES,
    MAX_CONSTRUCTION_WORK,
    MAX_EDGES,
    MAX_NODES,
    MAX_TOKENS,
)
from .errors import (
    ConstructionFailed,
    EdgeLimitExceeded,
    NodeLimitExceeded,
    UnsupportedConstruct,
)


@dataclass
class _Node:
    kind: str
    text: str
    tokens: list[str]
    start_line: int | None
    end_line: int | None
    start_col: int | None
    end_col: int | None
    is_synthetic: bool
    defs: set[str] = field(default_factory=set)
    uses: set[str] = field(default_factory=set)


@dataclass
class _Fragment:
    entry: int | None
    falls: list[tuple[int, str]]
    breaks: list[int]
    continues: list[int]
    tops: list[int]


def _empty_fragment() -> _Fragment:
    return _Fragment(entry=None, falls=[], breaks=[], continues=[], tops=[])


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def _line_col(source: bytes, offset: int) -> tuple[int, int]:
    """Return 1-based (line, column) of the byte at ``offset``."""
    prefix = source[:offset]
    line = prefix.count(b"\n") + 1
    last_nl = prefix.rfind(b"\n")
    col = offset - (last_nl + 1) + 1
    return line, col


@dataclass(frozen=True)
class _Span:
    text: str
    start_byte: int
    end_byte: int
    start_line: int
    end_line: int
    start_col: int
    end_col: int


def _make_span(source: bytes, start_byte: int, end_byte: int) -> _Span | None:
    if end_byte <= start_byte:
        return None
    raw = source[start_byte:end_byte]
    stripped = raw.strip()
    if not stripped:
        return None
    leading = len(raw) - len(raw.lstrip())
    trailing = len(raw) - len(raw.rstrip())
    start = start_byte + leading
    end = end_byte - trailing
    sl, sc = _line_col(source, start)
    el, ec = _line_col(source, end - 1)
    return _Span(
        text=_decode(source[start:end]),
        start_byte=start,
        end_byte=end,
        start_line=sl,
        end_line=el,
        start_col=sc,
        end_col=ec,
    )


def _contains_type(node: Any, wanted: str) -> bool:
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur.type == wanted:
            return True
        stack.extend(cur.children)
    return False


def _declarator_identifier_name(node: Any) -> str | None:
    """Best-effort name of a non-simple declarator (used to exclude names)."""
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur.type == "identifier":
            return node_text_raw(cur)
        declarator = cur.child_by_field_name("declarator")
        if declarator is not None:
            stack.insert(0, declarator)
        for child in reversed(cur.named_children):
            if child is declarator:
                continue
            stack.insert(0, child)
    return None


def _number_truthy(text: str) -> bool | None:
    cleaned = text.strip().replace("'", "")
    while cleaned and cleaned[-1] in "uUlLfF":
        cleaned = cleaned[:-1]
    if not cleaned:
        return None
    lowered = cleaned.lower()
    try:
        if lowered.startswith("0x"):
            return int(lowered, 16) != 0
        if lowered.startswith("0b"):
            return int(lowered, 2) != 0
        if "." in lowered or "e" in lowered:
            return float(lowered) != 0.0
        return int(lowered, 8 if lowered.startswith("0") and len(lowered) > 1 else 10) != 0
    except ValueError:
        return None


def _always_true_condition(expr: Any | None) -> bool:
    """Recognise literal truthy loop conditions (``1``, ``true``) only."""
    cur = expr
    seen = 0
    while cur is not None and seen < 32:
        seen += 1
        ntype = cur.type
        if ntype == "condition_clause":
            nxt = cur.child_by_field_name("value")
            if nxt is None:
                named = [c for c in cur.named_children if c.type != "comment"]
                nxt = named[0] if named else None
            cur = nxt
            continue
        if ntype == "parenthesized_expression" and cur.named_children:
            cur = cur.named_children[0]
            continue
        if ntype == "number_literal":
            return _number_truthy(node_text_raw(cur)) is True
        if ntype in ("true", "boolean_literal", "identifier"):
            return node_text_raw(cur) == "true"
        return False
    return False


class CagGraphBuilder:
    """Build one deterministic CAG JSON graph for a parsed function."""

    def __init__(
        self,
        *,
        source: bytes,
        definition: Any,
        body: Any,
        function_name: str,
        start_line: int,
        end_line: int,
        mode: str,
    ) -> None:
        self.source = source
        self.definition = definition
        self.body = body
        self.function_name = function_name
        self.function_start_line = start_line
        self.function_end_line = end_line
        self.mode = mode

        self.nodes: list[_Node] = []
        self.edges: set[tuple[int, int, str, str | None]] = set()
        self.return_nodes: list[int] = []
        self.eligible: set[str] = set()
        self.eligible_params: list[str] = []
        self.work = 0

    # ------------------------------------------------------------------ utils
    def _tick(self, amount: int = 1) -> None:
        self.work += amount
        if self.work > MAX_CONSTRUCTION_WORK:
            raise ConstructionFailed("construction work limit exceeded")

    def _add_node(
        self,
        kind: str,
        text: str,
        tokens: list[str],
        start_line: int | None,
        end_line: int | None,
        start_col: int | None,
        end_col: int | None,
        is_synthetic: bool,
        defs: set[str] | None = None,
        uses: set[str] | None = None,
    ) -> int:
        self._tick()
        if len(self.nodes) >= MAX_NODES:
            raise NodeLimitExceeded(f"node limit exceeded (max {MAX_NODES})")
        idx = len(self.nodes)
        self.nodes.append(
            _Node(
                kind=kind,
                text=text,
                tokens=tokens[:MAX_TOKENS],
                start_line=start_line,
                end_line=end_line,
                start_col=start_col,
                end_col=end_col,
                is_synthetic=is_synthetic,
                defs=set(defs or ()),
                uses=set(uses or ()),
            )
        )
        return idx

    def _add_span_node(
        self,
        kind: str,
        token_root: Any,
        start_byte: int,
        end_byte: int,
        *,
        defs: set[str] | None = None,
        uses: set[str] | None = None,
    ) -> int:
        span = _make_span(self.source, start_byte, end_byte)
        if span is None:
            raise ConstructionFailed("empty statement span")
        tokens = make_tokens(token_root, self.source, span.start_byte, span.end_byte, MAX_TOKENS)
        return self._add_node(
            kind,
            span.text,
            tokens,
            span.start_line,
            span.end_line,
            span.start_col,
            span.end_col,
            False,
            defs,
            uses,
        )

    def _add_edge(self, source: int, target: int, etype: str, label: str | None) -> None:
        self.edges.add((source, target, etype, label))

    def _add_cfg(self, source: int, target: int, label: str) -> None:
        self._add_edge(source, target, "cfg", label)

    def _add_ast(self, source: int, target: int, label: str) -> None:
        self._add_edge(source, target, "ast", label)

    # -------------------------------------------------------- unsupported scan
    def _scan_unsupported(self) -> None:
        stack: list[Any] = [self.body]
        while stack:
            node = stack.pop()
            self._tick()
            ntype = node.type
            if ntype == "comment":
                continue
            if ntype in UNSUPPORTED_NODE_REASONS:
                raise UnsupportedConstruct(UNSUPPORTED_NODE_REASONS[ntype])
            if ntype.startswith("preproc_"):
                if ntype in PREPROC_CONDITIONAL_TYPES:
                    raise UnsupportedConstruct("preprocessor conditional")
                raise UnsupportedConstruct("preprocessor directive")
            if ntype == "identifier" and node_text_raw(node) in SETJMP_NAMES:
                raise UnsupportedConstruct("setjmp/longjmp")
            if ntype in ("if_statement", "while_statement", "switch_statement"):
                cond = node.child_by_field_name("condition")
                if cond is not None and _contains_type(cond, "declaration"):
                    raise UnsupportedConstruct("declaration in condition")
            if ntype in ("struct_specifier", "class_specifier", "union_specifier"):
                # Nested type definitions inside a body are not executable
                # statements; their fields are not function-local variables.
                continue
            stack.extend(reversed(node.children))

    # -------------------------------------------------- variable eligibility
    def _collect_variables(self) -> None:
        eligible: set[str] = set()
        excluded: set[str] = set()
        address_taken: set[str] = set()

        def analyse_declaration(node: Any) -> None:
            scalar = declaration_is_scalar(node)
            for raw_decl in declarator_fields(node):
                inner, _value = unwrap_init_declarator(raw_decl)
                if inner is None:
                    continue
                if scalar and inner.type == "identifier":
                    eligible.add(node_text_raw(inner))
                else:
                    name = _declarator_identifier_name(inner)
                    if name:
                        excluded.add(name)

        # Parameters.
        param_names: list[str] = []
        for param in function_parameters(self.definition):
            scalar = declaration_is_scalar(param)
            decl = param.child_by_field_name("declarator")
            if decl is None:
                continue
            inner, _ = unwrap_init_declarator(decl)
            if inner is None:
                continue
            name = None
            if inner.type == "identifier":
                name = node_text_raw(inner)
            else:
                name = _declarator_identifier_name(inner)
            if name is None:
                continue
            param_names.append(name)
            if scalar and inner.type == "identifier":
                eligible.add(name)
            else:
                excluded.add(name)

        stack: list[Any] = [self.body]
        while stack:
            node = stack.pop()
            self._tick()
            ntype = node.type
            if ntype == "comment":
                continue
            if ntype in ("struct_specifier", "class_specifier", "union_specifier"):
                continue
            if ntype == "declaration":
                analyse_declaration(node)
            if ntype == "pointer_expression":
                op = node.child_by_field_name("operator")
                if op is not None and node_text_raw(op) == "&":
                    arg = node.child_by_field_name("argument")
                    if arg is not None:
                        ident_stack = [arg]
                        while ident_stack:
                            cur = ident_stack.pop()
                            if cur.type == "identifier":
                                address_taken.add(node_text_raw(cur))
                            else:
                                ident_stack.extend(cur.children)
            stack.extend(reversed(node.children))

        eligible -= excluded
        eligible -= address_taken
        self.eligible = eligible
        self.eligible_params = [n for n in param_names if n in eligible]

    # -------------------------------------------------------- expression uses
    def _collect_expr(
        self,
        node: Any,
        defs: set[str],
        uses: set[str],
    ) -> None:
        """Collect eligible variable definitions/uses from an expression."""
        if node is None:
            return
        self._tick()
        ntype = node.type

        if ntype == "comment":
            return
        if ntype == "assignment_expression":
            op_node = node.child_by_field_name("operator")
            op = node_text_raw(op_node) if op_node is not None else "="
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            if left is not None:
                if op == "=":
                    if left.type == "identifier":
                        name = node_text_raw(left)
                        if name in self.eligible:
                            defs.add(name)
                    else:
                        self._collect_lhs_uses(left, uses)
                else:
                    if left.type == "identifier":
                        name = node_text_raw(left)
                        if name in self.eligible:
                            uses.add(name)
                            defs.add(name)
                    else:
                        self._collect_lhs_uses(left, uses)
            if right is not None:
                self._collect_expr(right, defs, uses)
            return

        if ntype == "update_expression":
            arg = node.child_by_field_name("argument")
            if arg is not None:
                if arg.type == "identifier":
                    name = node_text_raw(arg)
                    if name in self.eligible:
                        uses.add(name)
                        defs.add(name)
                else:
                    self._collect_lhs_uses(arg, uses)
            return

        if ntype == "identifier":
            name = node_text_raw(node)
            if name in self.eligible:
                uses.add(name)
            return

        if ntype in (
            "field_identifier",
            "type_identifier",
            "primitive_type",
            "namespace_identifier",
            "statement_identifier",
            "operator_name",
            "destructor_name",
            "sized_type_specifier",
        ):
            return
        if ntype in STRING_LITERAL_TYPES or ntype in NUMBER_LITERAL_TYPES:
            return
        if ntype == "sizeof_expression":
            return

        if ntype == "call_expression":
            fn = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            if fn is not None:
                if fn.type == "identifier":
                    name = node_text_raw(fn)
                    if name in self.eligible:
                        uses.add(name)
                elif fn.type == "field_expression":
                    arg = fn.child_by_field_name("argument")
                    if arg is not None:
                        self._collect_expr(arg, defs, uses)
                else:
                    self._collect_expr(fn, defs, uses)
            if args is not None:
                self._collect_expr(args, defs, uses)
            return

        if ntype == "pointer_expression":
            op = node.child_by_field_name("operator")
            optext = node_text_raw(op) if op is not None else ""
            arg = node.child_by_field_name("argument")
            if arg is not None and optext != "&":
                self._collect_expr(arg, defs, uses)
            return

        if ntype == "field_expression":
            arg = node.child_by_field_name("argument")
            if arg is not None:
                self._collect_expr(arg, defs, uses)
            return

        for child in node.named_children:
            self._collect_expr(child, defs, uses)

    def _collect_lhs_uses(self, left: Any, uses: set[str]) -> None:
        scratch: set[str] = set()
        self._collect_expr(left, scratch, uses)

    def _declaration_effects(self, decl_node: Any) -> tuple[set[str], set[str]]:
        defs: set[str] = set()
        uses: set[str] = set()
        scalar = declaration_is_scalar(decl_node)
        for inner, value in iter_declaration_bindings(decl_node):
            if value is None:
                continue
            if scalar and inner is not None and inner.type == "identifier":
                name = node_text_raw(inner)
                if name in self.eligible:
                    defs.add(name)
            self._collect_expr(value, defs, uses)
        return defs, uses

    @staticmethod
    def _declaration_has_initializer(decl_node: Any) -> bool:
        return any(value is not None for _inner, value in iter_declaration_bindings(decl_node))

    # ------------------------------------------------------------- statements
    def _build_stmt_list(self, children: list[Any]) -> _Fragment:
        result_entry: int | None = None
        pending_falls: list[tuple[int, str]] = []
        breaks: list[int] = []
        continues: list[int] = []
        tops: list[int] = []
        started = False
        reachable = True

        for child in children:
            if child.type == "comment":
                continue
            if not reachable:
                break
            frag = self._build_stmt(child)
            if frag.entry is None:
                continue
            if not started:
                result_entry = frag.entry
                started = True
            else:
                for src, label in pending_falls:
                    self._add_cfg(src, frag.entry, label)
            pending_falls = list(frag.falls)
            breaks.extend(frag.breaks)
            continues.extend(frag.continues)
            tops.extend(frag.tops)
            if not pending_falls:
                reachable = False
                break

        if not started:
            return _empty_fragment()
        return _Fragment(
            entry=result_entry,
            falls=pending_falls,
            breaks=breaks,
            continues=continues,
            tops=tops,
        )

    def _build_body(self) -> _Fragment:
        if self.body.type == "compound_statement":
            return self._build_stmt_list(self.body.named_children)
        return self._build_stmt(self.body)

    def _expression_effects(self, expr: Any) -> tuple[set[str], set[str]]:
        defs: set[str] = set()
        uses: set[str] = set()
        self._collect_expr(expr, defs, uses)
        return defs, uses

    @staticmethod
    def _classify_expression(expr: Any) -> str:
        if expr.type in ("assignment_expression", "update_expression"):
            return "assignment"
        if expr.type == "call_expression":
            return "call"
        return "expression-other"

    def _build_expression_node(self, expr: Any) -> int:
        defs, uses = self._expression_effects(expr)
        kind = self._classify_expression(expr)
        return self._add_span_node(
            kind,
            expr,
            expr.start_byte,
            expr.end_byte,
            defs=defs,
            uses=uses,
        )

    def _build_stmt(self, node: Any) -> _Fragment:
        self._tick()
        ntype = node.type

        if ntype == "comment":
            return _empty_fragment()

        if ntype == "null_statement":
            return _empty_fragment()

        if ntype == "compound_statement":
            return self._build_stmt_list(node.named_children)

        if ntype == "expression_statement":
            expr = None
            for child in node.named_children:
                if child.type != "comment":
                    expr = child
                    break
            if expr is None:
                return _empty_fragment()
            defs, uses = self._expression_effects(expr)
            kind = self._classify_expression(expr)
            nid = self._add_span_node(
                kind,
                node,
                node.start_byte,
                node.end_byte,
                defs=defs,
                uses=uses,
            )
            return _Fragment(entry=nid, falls=[(nid, "epsilon")], breaks=[], continues=[], tops=[nid])

        if ntype == "declaration":
            if not self._declaration_has_initializer(node):
                return _empty_fragment()
            defs, uses = self._declaration_effects(node)
            nid = self._add_span_node(
                "declaration",
                node,
                node.start_byte,
                node.end_byte,
                defs=defs,
                uses=uses,
            )
            return _Fragment(entry=nid, falls=[(nid, "epsilon")], breaks=[], continues=[], tops=[nid])

        if ntype == "if_statement":
            return self._build_if(node)
        if ntype == "while_statement":
            return self._build_while(node)
        if ntype == "do_statement":
            return self._build_do(node)
        if ntype == "for_statement":
            return self._build_for(node)
        if ntype == "switch_statement":
            return self._build_switch(node)

        if ntype == "return_statement":
            expr = None
            for child in node.named_children:
                if child.type != "comment":
                    expr = child
                    break
            defs, uses = self._expression_effects(expr) if expr is not None else (set(), set())
            nid = self._add_span_node(
                "return",
                node,
                node.start_byte,
                node.end_byte,
                defs=defs,
                uses=uses,
            )
            self.return_nodes.append(nid)
            return _Fragment(entry=nid, falls=[], breaks=[], continues=[], tops=[nid])

        if ntype == "break_statement":
            nid = self._add_span_node("jump", node, node.start_byte, node.end_byte)
            return _Fragment(entry=nid, falls=[], breaks=[nid], continues=[], tops=[nid])

        if ntype == "continue_statement":
            nid = self._add_span_node("jump", node, node.start_byte, node.end_byte)
            return _Fragment(entry=nid, falls=[], breaks=[], continues=[nid], tops=[nid])

        raise UnsupportedConstruct(f"statement type '{ntype}'")

    def _build_if(self, node: Any) -> _Fragment:
        cond = node.child_by_field_name("condition")
        end_byte = cond.end_byte if cond is not None else node.start_byte
        defs = set()
        uses = set()
        if cond is not None:
            self._collect_expr(cond, defs, uses)
        if_id = self._add_span_node(
            "if",
            node,
            node.start_byte,
            end_byte,
            defs=defs,
            uses=uses,
        )

        consequence = node.child_by_field_name("consequence")
        then_frag = self._build_stmt(consequence) if consequence is not None else _empty_fragment()
        alternative = node.child_by_field_name("alternative")
        else_stmt = None
        if alternative is not None:
            for child in alternative.named_children:
                if child.type != "comment":
                    else_stmt = child
                    break
        else_frag = self._build_stmt(else_stmt) if else_stmt is not None else _empty_fragment()

        for top in then_frag.tops:
            self._add_ast(if_id, top, "then")
        for top in else_frag.tops:
            self._add_ast(if_id, top, "else")

        if then_frag.entry is None:
            then_falls: list[tuple[int, str]] = [(if_id, "true")]
        else:
            self._add_cfg(if_id, then_frag.entry, "true")
            then_falls = list(then_frag.falls)

        if else_frag.entry is None:
            else_falls: list[tuple[int, str]] = [(if_id, "false")]
        else:
            self._add_cfg(if_id, else_frag.entry, "false")
            else_falls = list(else_frag.falls)

        return _Fragment(
            entry=if_id,
            falls=then_falls + else_falls,
            breaks=then_frag.breaks + else_frag.breaks,
            continues=then_frag.continues + else_frag.continues,
            tops=[if_id],
        )

    def _build_while(self, node: Any) -> _Fragment:
        cond = node.child_by_field_name("condition")
        end_byte = cond.end_byte if cond is not None else node.start_byte
        defs = set()
        uses = set()
        if cond is not None:
            self._collect_expr(cond, defs, uses)
        loop_id = self._add_span_node(
            "loop",
            node,
            node.start_byte,
            end_byte,
            defs=defs,
            uses=uses,
        )
        always_true = _always_true_condition(cond)
        body_node = node.child_by_field_name("body")
        body_frag = self._build_stmt(body_node) if body_node is not None else _empty_fragment()

        for top in body_frag.tops:
            self._add_ast(loop_id, top, "body")

        if body_frag.entry is None:
            self._add_cfg(loop_id, loop_id, "true")
        else:
            self._add_cfg(loop_id, body_frag.entry, "true")
            for src, label in body_frag.falls:
                self._add_cfg(src, loop_id, label if label != "epsilon" else "epsilon")
            for cont in body_frag.continues:
                self._add_cfg(cont, loop_id, "epsilon")

        falls: list[tuple[int, str]] = []
        if not always_true:
            falls.append((loop_id, "false"))
        for brk in body_frag.breaks:
            falls.append((brk, "epsilon"))

        return _Fragment(
            entry=loop_id,
            falls=falls,
            breaks=[],
            continues=[],
            tops=[loop_id],
        )

    def _build_do(self, node: Any) -> _Fragment:
        body_node = node.child_by_field_name("body")
        body_frag = self._build_stmt(body_node) if body_node is not None else _empty_fragment()

        while_token = None
        for child in node.children:
            if child.type == "while":
                while_token = child
                break
        cond = node.child_by_field_name("condition")
        start_byte = while_token.start_byte if while_token is not None else node.start_byte
        end_byte = cond.end_byte if cond is not None else node.end_byte
        defs = set()
        uses = set()
        if cond is not None:
            self._collect_expr(cond, defs, uses)
        cond_id = self._add_span_node(
            "loop",
            node,
            start_byte,
            end_byte,
            defs=defs,
            uses=uses,
        )
        always_true = _always_true_condition(cond)

        for top in body_frag.tops:
            self._add_ast(cond_id, top, "body")

        if body_frag.entry is None:
            self._add_cfg(cond_id, cond_id, "true")
        else:
            for src, label in body_frag.falls:
                self._add_cfg(src, cond_id, label)
            for cont in body_frag.continues:
                self._add_cfg(cont, cond_id, "epsilon")
            self._add_cfg(cond_id, body_frag.entry, "true")

        falls: list[tuple[int, str]] = []
        if not always_true:
            falls.append((cond_id, "false"))
        for brk in body_frag.breaks:
            falls.append((brk, "epsilon"))

        entry = body_frag.entry if body_frag.entry is not None else cond_id
        return _Fragment(
            entry=entry,
            falls=falls,
            breaks=[],
            continues=[],
            tops=[cond_id],
        )

    def _build_for(self, node: Any) -> _Fragment:
        close_paren = None
        for child in node.children:
            if child.type == ")":
                close_paren = child
                break
        end_byte = close_paren.end_byte if close_paren is not None else node.start_byte
        cond = node.child_by_field_name("condition")
        defs = set()
        uses = set()
        if cond is not None:
            self._collect_expr(cond, defs, uses)
        loop_id = self._add_span_node(
            "loop",
            node,
            node.start_byte,
            end_byte,
            defs=defs,
            uses=uses,
        )
        always_true = cond is None or _always_true_condition(cond)

        init_node = node.child_by_field_name("initializer")
        init_id: int | None = None
        if init_node is not None:
            if init_node.type == "declaration":
                if self._declaration_has_initializer(init_node):
                    idefs, iuses = self._declaration_effects(init_node)
                    init_id = self._add_span_node(
                        "declaration",
                        init_node,
                        init_node.start_byte,
                        init_node.end_byte,
                        defs=idefs,
                        uses=iuses,
                    )
            else:
                init_id = self._build_expression_node(init_node)

        update_node = node.child_by_field_name("update")
        update_id: int | None = None
        if update_node is not None:
            update_id = self._build_expression_node(update_node)

        body_node = node.child_by_field_name("body")
        body_frag = self._build_stmt(body_node) if body_node is not None else _empty_fragment()

        if init_id is not None:
            self._add_ast(loop_id, init_id, "init")
            self._add_cfg(init_id, loop_id, "epsilon")
        if update_id is not None:
            self._add_ast(loop_id, update_id, "update")
        for top in body_frag.tops:
            self._add_ast(loop_id, top, "body")

        if body_frag.entry is not None:
            self._add_cfg(loop_id, body_frag.entry, "true")
        elif update_id is not None:
            self._add_cfg(loop_id, update_id, "true")
        else:
            self._add_cfg(loop_id, loop_id, "true")

        step_target = update_id if update_id is not None else loop_id
        if body_frag.entry is not None:
            for src, label in body_frag.falls:
                self._add_cfg(src, step_target, label)
        for cont in body_frag.continues:
            self._add_cfg(cont, step_target, "epsilon")
        if update_id is not None:
            self._add_cfg(update_id, loop_id, "epsilon")

        falls: list[tuple[int, str]] = []
        if not always_true:
            falls.append((loop_id, "false"))
        for brk in body_frag.breaks:
            falls.append((brk, "epsilon"))

        entry = init_id if init_id is not None else loop_id
        return _Fragment(
            entry=entry,
            falls=falls,
            breaks=[],
            continues=[],
            tops=[loop_id],
        )

    def _build_switch(self, node: Any) -> _Fragment:
        cond = node.child_by_field_name("condition")
        end_byte = cond.end_byte if cond is not None else node.start_byte
        defs = set()
        uses = set()
        if cond is not None:
            self._collect_expr(cond, defs, uses)
        switch_id = self._add_span_node(
            "switch",
            node,
            node.start_byte,
            end_byte,
            defs=defs,
            uses=uses,
        )
        body_node = node.child_by_field_name("body")
        arm_nodes: list[Any] = []
        if body_node is not None:
            if body_node.type == "case_statement":
                arm_nodes = [body_node]
            elif body_node.type == "compound_statement":
                arm_nodes = [c for c in body_node.named_children if c.type == "case_statement"]

        has_default = False
        prev_falls: list[tuple[int, str]] = []
        last_falls: list[tuple[int, str]] = []
        arm_breaks: list[int] = []
        arm_continues: list[int] = []
        arm_count = 0

        for arm in arm_nodes:
            colon = None
            is_default = False
            for child in arm.children:
                if child.type == "default":
                    is_default = True
                if child.type == ":":
                    colon = child
                    break
            if colon is None:
                colon = arm
            label_span = _make_span(self.source, arm.start_byte, colon.end_byte)
            if label_span is None:
                raise ConstructionFailed("empty case label")
            label_tokens = make_tokens(
                arm, self.source, label_span.start_byte, label_span.end_byte, MAX_TOKENS
            )
            label_id = self._add_node(
                "block-other",
                label_span.text,
                label_tokens,
                label_span.start_line,
                label_span.end_line,
                label_span.start_col,
                label_span.end_col,
                False,
            )
            if is_default:
                has_default = True
            arm_count += 1

            for src, label in prev_falls:
                self._add_cfg(src, label_id, label)
            prev_falls = []

            self._add_ast(switch_id, label_id, "case")
            self._add_cfg(switch_id, label_id, "true")

            arm_stmt_nodes = [
                c
                for c in arm.named_children
                if c.type != "comment" and c.start_byte >= colon.end_byte
            ]
            arm_frag = self._build_stmt_list(arm_stmt_nodes)
            for top in arm_frag.tops:
                self._add_ast(label_id, top, "body")

            if arm_frag.entry is not None:
                self._add_cfg(label_id, arm_frag.entry, "epsilon")
                arm_out = list(arm_frag.falls)
            else:
                arm_out = [(label_id, "epsilon")]
            prev_falls = arm_out
            last_falls = arm_out
            arm_breaks.extend(arm_frag.breaks)
            arm_continues.extend(arm_frag.continues)

        falls: list[tuple[int, str]] = []
        if arm_count == 0:
            falls.append((switch_id, "false"))
        else:
            falls.extend(last_falls)
            if not has_default:
                falls.append((switch_id, "false"))
        for brk in arm_breaks:
            falls.append((brk, "epsilon"))

        return _Fragment(
            entry=switch_id,
            falls=falls,
            breaks=[],
            continues=arm_continues,
            tops=[switch_id],
        )

    # ----------------------------------------------------------- graph builds
    def build(self) -> dict[str, Any]:
        self._scan_unsupported()
        self._collect_variables()

        entry_id = self._add_node(
            "entry",
            f"ENTRY {self.function_name}",
            ["ENTRY", self.function_name],
            self.function_start_line,
            self.function_start_line,
            None,
            None,
            True,
            defs=set(self.eligible_params),
        )
        assert entry_id == 0

        body_frag = self._build_body()
        if body_frag.breaks or body_frag.continues:
            raise UnsupportedConstruct("break/continue outside loop or switch")

        exit_id = self._add_node(
            "exit",
            f"EXIT {self.function_name}",
            ["EXIT", self.function_name],
            self.function_end_line,
            self.function_end_line,
            None,
            None,
            True,
        )
        if body_frag.entry is not None:
            self._add_cfg(entry_id, body_frag.entry, "epsilon")
            for src, label in body_frag.falls:
                self._add_cfg(src, exit_id, label)
        else:
            self._add_cfg(entry_id, exit_id, "epsilon")
        for ret in self.return_nodes:
            self._add_cfg(ret, exit_id, "epsilon")

        # ------------------------------------------------------ reachability
        cfg_successors: dict[int, set[int]] = {i: set() for i in range(len(self.nodes))}
        cfg_predecessors: dict[int, set[int]] = {i: set() for i in range(len(self.nodes))}
        for src, dst, etype, _label in self.edges:
            if etype == "cfg":
                cfg_successors[src].add(dst)
                cfg_predecessors[dst].add(src)

        reachable: set[int] = {entry_id}
        queue = [entry_id]
        while queue:
            cur = queue.pop()
            for nxt in cfg_successors[cur]:
                if nxt not in reachable:
                    reachable.add(nxt)
                    queue.append(nxt)

        can_reach_exit: set[int] = {exit_id}
        queue = [exit_id]
        while queue:
            cur = queue.pop()
            for prv in cfg_predecessors[cur]:
                if prv not in can_reach_exit:
                    can_reach_exit.add(prv)
                    queue.append(prv)

        if exit_id not in reachable:
            raise UnsupportedConstruct("infinite loop", "CFG cannot reach EXIT")
        for node_idx in reachable:
            if node_idx not in can_reach_exit:
                raise UnsupportedConstruct("infinite loop", "CFG cannot reach EXIT")

        keep = sorted(reachable)
        remap = {old: new for new, old in enumerate(keep)}
        nodes = [self.nodes[old] for old in keep]

        ast_edges: set[tuple[int, int, str | None]] = set()
        cfg_edges: set[tuple[int, int, str | None]] = set()
        for src, dst, etype, label in self.edges:
            if etype == "cfg" and src in remap and dst in remap:
                cfg_edges.add((remap[src], remap[dst], label))
            elif etype == "ast" and src in remap and dst in remap:
                ast_edges.add((remap[src], remap[dst], label))

        n_nodes = len(nodes)

        # ----------------------------------------------- dominator/postdom
        dom_succ: list[set[int]] = [set() for _ in range(n_nodes)]
        dom_pred: list[set[int]] = [set() for _ in range(n_nodes)]
        for src, dst, _label in cfg_edges:
            dom_succ[src].add(dst)
            dom_pred[dst].add(src)

        universe = set(range(n_nodes))
        dom: list[set[int]] = [set(universe) for _ in range(n_nodes)]
        dom[0] = {0}
        changed = True
        while changed:
            changed = False
            for node_idx in range(1, n_nodes):
                preds = dom_pred[node_idx]
                if not preds:
                    continue
                inter = set(universe)
                for p in preds:
                    inter &= dom[p]
                new_dom = inter | {node_idx}
                if new_dom != dom[node_idx]:
                    dom[node_idx] = new_dom
                    changed = True

        idom: list[int | None] = [None] * n_nodes
        for node_idx in range(1, n_nodes):
            strict = dom[node_idx] - {node_idx}
            if not strict:
                raise ConstructionFailed("dominator computation failed")
            idom[node_idx] = max(strict, key=lambda d: (len(dom[d]), -d))

        exit_idx = n_nodes - 1
        postdom: list[set[int]] = [set(universe) for _ in range(n_nodes)]
        postdom[exit_idx] = {exit_idx}
        changed = True
        while changed:
            changed = False
            for node_idx in range(exit_idx):
                succs = dom_succ[node_idx]
                if not succs:
                    continue
                inter = set(universe)
                for s in succs:
                    inter &= postdom[s]
                new_post = inter | {node_idx}
                if new_post != postdom[node_idx]:
                    postdom[node_idx] = new_post
                    changed = True

        ipdom: list[int | None] = [None] * n_nodes
        for node_idx in range(n_nodes):
            if node_idx == exit_idx:
                continue
            strict = postdom[node_idx] - {node_idx}
            if not strict:
                raise ConstructionFailed("post-dominator computation failed")
            ipdom[node_idx] = max(strict, key=lambda d: (len(postdom[d]), -d))

        # ----------------------------------------- control (postdom frontier)
        control_edges: set[tuple[int, int]] = set()
        for src, dst, _label in cfg_edges:
            if src == dst:
                continue
            if dst in postdom[src]:
                continue
            runner: int | None = dst
            stop = ipdom[src]
            guard = 0
            while runner is not None and runner != stop:
                if runner != src:
                    control_edges.add((src, runner))
                nxt = ipdom[runner] if runner != exit_idx else None
                if nxt == runner:
                    break
                runner = nxt
                guard += 1
                if guard > n_nodes + 5:
                    raise ConstructionFailed("control dependence walk failed")

        # -------------------------------------------------- reaching defs
        data_edges: set[tuple[int, int, str]] = set()
        if self.mode == "full":
            gen: list[dict[str, set[int]]] = []
            for idx, node_rec in enumerate(nodes):
                gen.append({var: {idx} for var in node_rec.defs})

            in_sets: list[dict[str, frozenset[int]]] = [{} for _ in range(n_nodes)]
            out_sets: list[dict[str, frozenset[int]]] = [
                {var: frozenset(val) for var, val in g.items()} for g in gen
            ]
            data_preds: list[list[int]] = [[] for _ in range(n_nodes)]
            for src, dst, _label in cfg_edges:
                if src != dst:
                    data_preds[dst].append(src)

            iterations = 0
            changed = True
            while changed:
                changed = False
                iterations += 1
                if iterations > 10_000:
                    raise ConstructionFailed("dataflow convergence failed")
                for idx in range(n_nodes):
                    self._tick()
                    if idx == 0:
                        new_in: dict[str, frozenset[int]] = {}
                    else:
                        merged: dict[str, set[int]] = {}
                        for p in data_preds[idx]:
                            for var, defs_set in out_sets[p].items():
                                merged.setdefault(var, set()).update(defs_set)
                        new_in = {var: frozenset(ds) for var, ds in merged.items()}
                    node_defs = nodes[idx].defs
                    new_out = dict(new_in)
                    for var in node_defs:
                        new_out[var] = frozenset((idx,))
                    if new_in != in_sets[idx] or new_out != out_sets[idx]:
                        in_sets[idx] = new_in
                        out_sets[idx] = new_out
                        changed = True

            for idx, node_rec in enumerate(nodes):
                for var in node_rec.uses:
                    for def_idx in in_sets[idx].get(var, frozenset()):
                        if def_idx != idx:
                            data_edges.add((def_idx, idx, var))

        # -------------------------------------------------------- assemble
        all_edges: set[tuple[int, int, str, str | None]] = set()
        for src, dst, label in ast_edges:
            all_edges.add((src, dst, "ast", label))
        for src, dst, label in cfg_edges:
            all_edges.add((src, dst, "cfg", label))
        for src, dst in control_edges:
            all_edges.add((src, dst, "control", None))
        for src, dst, var in data_edges:
            all_edges.add((src, dst, "data", var))
        for node_idx in range(1, n_nodes):
            parent = idom[node_idx]
            assert parent is not None
            all_edges.add((parent, node_idx, "dom", None))
        for node_idx in range(n_nodes):
            if node_idx == exit_idx:
                continue
            parent = ipdom[node_idx]
            assert parent is not None
            all_edges.add((parent, node_idx, "postdom", None))

        if len(all_edges) > MAX_EDGES:
            raise EdgeLimitExceeded(f"edge limit exceeded (max {MAX_EDGES})")

        type_order = {t: i for i, t in enumerate(EDGE_TYPES)}
        sorted_edges = sorted(
            all_edges,
            key=lambda item: (type_order[item[2]], item[0], item[1], item[3] or ""),
        )

        edge_counts = {etype: 0 for etype in EDGE_TYPES}
        edge_dicts: list[dict[str, Any]] = []
        for src, dst, etype, label in sorted_edges:
            edge_counts[etype] += 1
            edge_dicts.append(
                {
                    "source": f"n{src}",
                    "target": f"n{dst}",
                    "type": etype,
                    "label": label,
                }
            )

        node_dicts: list[dict[str, Any]] = []
        for idx, node_rec in enumerate(nodes):
            node_dicts.append(
                {
                    "id": f"n{idx}",
                    "kind": node_rec.kind,
                    "text": node_rec.text,
                    "tokens": node_rec.tokens,
                    "start_line": node_rec.start_line,
                    "end_line": node_rec.end_line,
                    "start_col": node_rec.start_col,
                    "end_col": node_rec.end_col,
                    "is_synthetic": node_rec.is_synthetic,
                }
            )

        return {
            "schema_version": CAG_SCHEMA_VERSION,
            "mode": self.mode,
            "builder_version": CAG_BUILDER_VERSION,
            "nodes": node_dicts,
            "edges": edge_dicts,
            "stats": {
                "node_count": len(node_dicts),
                "total_edges": len(edge_dicts),
                "edge_counts": edge_counts,
            },
            "warnings": [],
        }


def build_function_graph(
    *,
    source: bytes,
    definition: Any,
    body: Any,
    function_name: str,
    start_line: int,
    end_line: int,
    mode: str,
) -> dict[str, Any]:
    """Build and return the plain-dict CAG graph for one function."""
    builder = CagGraphBuilder(
        source=source,
        definition=definition,
        body=body,
        function_name=function_name,
        start_line=start_line,
        end_line=end_line,
        mode=mode,
    )
    return builder.build()
