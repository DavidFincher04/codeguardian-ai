# CAG builder design (W5)

Implementation: `backend/app/analysis/cag/` (branch `ws/w5-cag`).
Contract: `docs/workstreams.md` §2.5 and §W5, `docs/contracts/analyzers-and-ml.md` §CAG,
`docs/product-plan.md` §5.1–5.3.

This document describes the **CAG-inspired, statement-level** graph built for one C/C++
function. The implementation is a structured-C subset, not a full C++ parser or semantic
analyser. All five paper relation families are represented (AST hierarchy, CFG, PDG control +
data, dominator tree, post-dominator tree), using a statement-level graph rather than the
paper's token/line-level program dependence graph.

## 1. Public interface

```python
CAG_SCHEMA_VERSION = "cag-json-1"
CAG_BUILDER_VERSION = "1.0.0"
CAG_DEFAULT_MODE = "full"

@dataclass(frozen=True)
class CagFile: file_id: str; filename: str; language: str; content: str

@dataclass(frozen=True)
class CagWarning: code: str; message: str

@dataclass
class CagFunctionResult:
    file_id: str; filename: str; function_name: str; start_line: int; end_line: int
    status: str                    # "ok" | "skipped" | "failed"
    graph: dict[str, Any] | None   # plain-dict CagGraph when status == "ok"
    warnings: list[CagWarning]

def analyze_cpp_files(
    files: Sequence[CagFile],
    max_functions: int | None = None,
    *,
    mode: str | None = None,
) -> list[CagFunctionResult]: ...
```

- `mode` is a backward-compatible, keyword-only optional argument. `None` resolves to
  `CAG_DEFAULT_MODE`; valid values are `"full"` and `"lite"`; anything else raises
  `ValueError` before any file is processed.
- `analyze_cpp_source(content, *, filename="<source>", language="c", file_id="source",
  max_functions=None, mode=None)` is a convenience wrapper for one in-memory source string.
- `analyze_cpp_files` never raises for malformed or unsupported source. Every result is
  `ok`, `skipped` or `failed`, with safe warning messages (no source text in warnings).
- W5 does not write to the database and does not add `attention` to nodes. `attention` is
  added later by scoring (W3/W6).
- Only the Python standard library, `tree-sitter` and `tree-sitter-cpp` are used. Source is
  parsed only; it is never compiled or executed. No network or settings imports.

### Output shape

A graph is a plain `dict` with exactly these top-level keys:

```json
{
  "schema_version": "cag-json-1",
  "mode": "full",
  "builder_version": "1.0.0",
  "nodes": [],
  "edges": [],
  "stats": {
    "node_count": 0,
    "total_edges": 0,
    "edge_counts": {"ast": 0, "cfg": 0, "control": 0, "data": 0, "dom": 0, "postdom": 0}
  },
  "warnings": []
}
```

- Node keys: `id`, `kind`, `text`, `tokens`, `start_line`, `end_line`, `start_col`,
  `end_col`, `is_synthetic` (no `attention`).
- Edge keys: `source`, `target`, `type`, `label` (`label` is `null` where unspecified).
- `edge_counts` always contains all six keys, zero-filled (also in `lite` mode).
- `warnings` inside a graph is always `[]` for `ok` graphs; diagnostics are carried on
  `CagFunctionResult.warnings`.
- Every finished graph is validated against the frozen `CagGraph` Pydantic schema and an
  internal invariant checker (`validate.py`) before being returned.

## 2. Pipeline

1. **Input filtering** (`__init__.py`): keep `CagFile` entries whose trimmed, lower-cased
   language is `c`, `cpp` or `c++`; ignore non-`CagFile` entries, unsupported languages and
   empty/whitespace-only content. Files with no function definitions produce no results.
2. **Parse** (`extract.py`): `tree-sitter` with the `tree-sitter-cpp` grammar for both C and
   C++. If the parse tree has errors (`root.has_error`) or no root, the file yields one
   file-level `skipped` result: `function_name="<file>"`, `start_line=1`,
   `end_line=max(1, line_count)` (line count = `content.count("\n") + 1`), warning
   `PARSE_FAILED` with message `Could not parse source near line <first error line>`.
   No source text is included.
3. **Function extraction** (`extract.py`): collect `function_definition` nodes in source
   order, including functions nested in namespaces, classes/structs/unions (inline methods)
   and out-of-line qualified definitions. Function names are qualified by the enclosing
   namespace/class scope (`ns::f`, `Class::method`, `ns::Class::method`) unless the
   declarator name is already qualified. Declarations without bodies (prototypes) parse as
   `declaration` and are ignored; they are not functions. Extraction does not recurse into
   function bodies. Functions inside `template_declaration`, preprocessor conditionals or
   with a constructor initializer list are still recorded but flagged with a
   pre-unsupported reason.
4. **Order and cap** (`__init__.py`): all pending entries (functions and file parse
   failures) are sorted deterministically and processed once, with one shared
   `max_functions` budget across all files.
5. **Build** (`builder.py`): scan for unsupported constructs, determine dataflow-eligible
   variables, allocate synthetic `ENTRY`/`EXIT` and statement nodes, build AST and CFG
   edges, prune unreachable nodes and renumber, compute dominators, post-dominators,
   control edges and (in `full` mode) reaching-definition data edges, enforce limits and
   assemble the graph.
6. **Validate** (`validate.py`): validate plain JSON, schema and invariants. Any validation
   failure becomes a `failed` result with `CONSTRUCTION_FAILED`.

### Ordering and `max_functions`

- Results are ordered by `(filename, start_line, function_name, file_id)` with
  deterministic tie-breakers (`end_line`, source order). File parse-failure entries sort
  at `(filename, 1, "<file>", file_id)`.
- `max_functions` caps the number of `status="ok"` results globally. Entries are processed
  in sorted order; once `ok_count` reaches the cap, every remaining function is `skipped`
  with `FUNCTION_LIMIT` (`Function limit reached (max <cap>); function skipped`) without
  building a graph. Non-`ok` functions before the cap do not consume budget; file parse
  failures never consume budget and are always reported. `None` means only hard limits
  apply; negative values clamp to 0.
- The same input list (and source) always produces equal results and equal graphs.

## 3. Supported C/C++ subset

Supported control and statement constructs:

- straight-line statements: expression statements (assignments, calls, other expressions)
  and declarations **with** an initializer;
- `if` / `else if` / `else`, nested `if`, nested compound blocks (flattened);
- `while`, `do ... while`, `for (init; cond; step)` including omitted init/condition/step
  (omitted condition is treated as always true);
- `switch` with `case` / `default` labels and fallthrough;
- `break`, `continue`, `return` (including early returns and returns with/without value);
- empty statements (`;`), comments and declarations without initializers are ignored (no
  node is created for them);
- nested `struct`/`class`/`union` definitions inside a function body are skipped and do not
  contribute local variables.

Functions using any of the following are `skipped` with `UNSUPPORTED_CONSTRUCT` and the
construct named in the message (the first match in pre-order is reported):

| Construct | Warning detail (`Unsupported construct: <construct>`) |
|---|---|
| `goto` | `goto` |
| labels | `goto/label` |
| `setjmp` / `_setjmp` / `sigsetjmp` / `longjmp` / `_longjmp` / `siglongjmp` identifiers in the body | `setjmp/longjmp` |
| inline assembly | `inline assembly` |
| `try` / `catch` | `exception handling (try/catch)` |
| `throw` | `exception handling (throw)` |
| MSVC `__try` | `exception handling (try)` |
| lambdas | `lambda expression` |
| range-based `for` | `range-based for loop` |
| templates (in body or template function) | `template` |
| preprocessor conditionals (`#if`/`#ifdef`/`#else`/`#elif`) inside the body | `preprocessor conditional` |
| any other preprocessor directive inside the body | `preprocessor directive` |
| `new` / `delete` | `dynamic allocation (new)` / `dynamic deallocation (delete)` |
| `using` declaration / type alias (`using X = ...`) | `using declaration` / `type alias declaration` |
| `static_assert` | `static_assert` |
| coroutine (`co_await`/`co_return`/`co_yield`) | `coroutine` |
| GNU attribute | `GNU attribute` |
| constructor initializer list | `constructor initializer list` |
| declaration inside an `if`/`while`/`switch` condition (C++17 init statements) | `declaration in condition` |
| `break`/`continue` outside a loop or switch | `break/continue outside loop or switch` |
| unknown statement node type | `statement type '<type>'` |
| guaranteed-infinite loop / CFG cannot reach `EXIT` | `infinite loop` with detail `CFG cannot reach EXIT` |

Warning message format: `Unsupported construct: <construct>`, plus ` (<detail>)` when a
detail is present (only the infinite-loop case). `NO_FUNCTION_BODY` is defensive: a
`function_definition` node without a `body` field is skipped with
`Function definition has no body`; normal prototypes are ignored during extraction.

Example — accepted function:

```c
int f(int x) {
  if (x > 0) {
    return x;
  }
  return 0;
}
```

Produces nodes `n0` `entry` (`ENTRY f`), `n1` `if` (`if (x > 0)`), `n2` `return`
(`return x;`), `n3` `return` (`return 0;`), `n4` `exit` (`EXIT f`) and 18 edges:
`ast`: 1 (`n1→n2 then`); `cfg`: 5 (`n0→n1 epsilon`, `n1→n2 true`, `n1→n3 false`,
`n2→n4 epsilon`, `n3→n4 epsilon`); `control`: 2 (`n1→n2`, `n1→n3`); `data`: 2
(`n0→n1 x`, `n0→n2 x`); `dom`: 4 (`n0→n1`, `n1→n2`, `n1→n3`, `n1→n4`); `postdom`: 4
(`n1→n0`, `n4→n1`, `n4→n2`, `n4→n3`).

## 4. Nodes, source spans and token encoding

### Node model

One node is created per executable statement or control predicate, plus synthetic `ENTRY`
and `EXIT`. Compound/block wrappers are flattened; there are no separate condition or
expression-child nodes.

| `kind` | Source construct | `text` / span |
|---|---|---|
| `entry` | synthetic | `ENTRY <function_name>`; tokens `["ENTRY", name]`; lines = function start line; cols `null` |
| `exit` | synthetic | `EXIT <function_name>`; tokens `["EXIT", name]`; lines = function end line; cols `null` |
| `declaration` | declaration with at least one initializer | full trimmed declaration including `;` |
| `assignment` | expression statement whose expression is assignment (`=`, `+=`, …) or update (`++`, `--`) | full trimmed statement including `;` |
| `call` | expression statement whose expression is a call | full trimmed statement including `;` |
| `expression-other` | any other expression statement | full trimmed statement including `;` |
| `if` | `if` statement | `if` keyword through end of condition (includes parentheses) |
| `loop` | `while`, `do...while`, `for` | see below |
| `switch` | `switch` statement | `switch` keyword through end of condition |
| `return` | `return` statement | full trimmed statement including `;` |
| `jump` | `break` / `continue` | full trimmed statement including `;` |
| `block-other` | `case` / `default` label node | label from keyword through `:` |
| `expression-other` | any other expression statement | full trimmed statement including `;` |

Per-construct spans:

- `while`: keyword start → condition end.
- `do ... while (cond);`: the single loop node starts at the `while` keyword and ends at
  the end of the condition; body statements are allocated before the condition node (source
  order). The loop node represents the back-edge predicate.
- `for`: loop node spans the `for` keyword through the closing `)`. A separate init node is
  emitted if there is an initializer: a declaration **with** an initializer (`declaration`,
  full declaration including `;`) or an expression (`assignment`/`call`/`expression-other`,
  expression span without extra `;`); an uninitialized declaration or empty init emits no
  init node. A separate update node is emitted for a non-empty step expression
  (`assignment`/`call`/`expression-other`, expression span). Node ids follow source order:
  loop, init (if any), update (if any), body.
- `if`/`while`/`switch` predicates: only the header up to the condition end is the node's
  `text`; condition expression uses are still attached to the predicate node for dataflow.
- Declarations without an initializer, empty statements (`;`) and comments produce no
  node.

Ids are `n0…nN` in source traversal order with `ENTRY` always `n0` and `EXIT` always the
last node. Internal ids are allocated with `ENTRY` first and `EXIT` last, then pruned and
renumbered after reachability analysis (see §7); the relative allocation order is preserved.

### Source positions

- `start_line`, `end_line`: 1-based lines from tree-sitter byte offsets.
- `start_col`, `end_col`: 1-based columns of the first and last byte of the trimmed span
  (so `end_col` is inclusive). Synthetic `ENTRY`/`EXIT` have `null` columns.
- `text` is the exact contiguous source slice, trimmed of leading/trailing whitespace. It
  can contain multi-line statements and original literal/identifier spelling (the schema
  requires exact source text).
- Spans are contiguous and non-empty; an empty statement span is an internal construction
  failure.

### Token encoding

`tokens` contains at most 10 tokens derived from AST leaves within the node's span:

- comments are skipped;
- string and character literal families (`string_literal`, `concatenated_string`,
  `raw_string_literal`, `char_literal`, `system_lib_string`) become `<STR>`;
- `number_literal` becomes `<NUM>`;
- leaf tokens are kept only when their text starts with a letter or `_` (identifiers,
  keywords, `true`/`false`/`nullptr`, etc.); punctuation and operators (`;`, `(`, `)`,
  `==`, …) are skipped;
- at most 10 tokens are kept, in source order.

This keeps tokens small and project-independent while redacting literal values from the
token stream. Note that node `text` still holds the exact source statement (required by the
contract and used for display), so string/number values in `text` are not redacted.

## 5. Edge semantics

All edges are directed, deduplicated by `(source, target, type, label)`, and contain no
dangling references. No self-loops exist except the semantically required `cfg` `true`
self-loop on a `loop` node whose body is empty (and a `do`/`while`/`for` loop with empty
body). `data` self-edges and `control` self-edges are suppressed.

| Type | Direction | Labels | Meaning |
|---|---|---|---|
| `ast` | controlling statement → directly nested statement | `then`, `else`, `body`, `case`, `init`, `update` | statement-level AST hierarchy |
| `cfg` | statement → next executable statement | `true`, `false`, `epsilon` | execution successor |
| `control` | controlling predicate → controlled statement | `null` | PDG control dependence via post-dominator frontier |
| `data` | definition statement → use statement | variable name | PDG data dependence via reaching definitions |
| `dom` | immediate dominator → node | `null` | dominator tree |
| `postdom` | immediate post-dominator → node | `null` | post-dominator tree |

### AST edges

- `if` → top-level nodes of then branch (`then`) and else branch (`else`). If the branch is
  a nested block, the block is flattened and its top-level statements are attached.
- Loops (`while`, `do`, `for`) → top-level body statements (`body`); `for` additionally →
  init node (`init`) and update node (`update`).
- `switch` → each case/default label node (`case`); each label node → top-level statements
  of its arm (`body`).
- AST edges form an acyclic forest rooted at function top-level statements and predicate
  nodes. The schema also allows a `condition` label; it is reserved and never emitted
  because condition expressions are embedded in predicate nodes rather than separate nodes.

### CFG edges

Labels are `true` / `false` for branches and `epsilon` for unconditional flow. All
reachable nodes can reach `EXIT`; `EXIT` has no outgoing CFG edges. Details in §6.

### Dominator / post-dominator trees

- `dom`: immediate dominator → node for every node except `ENTRY`; exactly `N−1` edges,
  rooted at `ENTRY` (`n0`), `label=null`.
- `postdom`: immediate post-dominator → node for every node except `EXIT`; exactly `N−1`
  edges, rooted at `EXIT` (last node), `label=null`.

### Control edges

For each CFG edge `(u, v)` with `u != v` and `v` not in `postdom[u]`, walk the
post-dominator chain from `v` up to (but excluding) `ipdom[u]`:

```text
runner = v
stop = ipdom[u]
while runner not in (None, stop):
    if runner != u: add control edge (u, runner)
    runner = ipdom[runner]   # stop at EXIT
```

This is the post-dominator frontier: `u` controls every node on the chain until flow
reconverges at `ipdom[u]`. Edges have `label=null` and are deduplicated. Switch predicates
control their case labels and arm statements through the same frontier. CFG self-loops are
ignored.

### Data edges (full mode only)

Intraprocedural reaching definitions for local scalar variables and parameters:

- `label` is the variable name; direction is defining statement → using statement.
- A definition is an assignment (`=`) to an eligible identifier, a compound assignment
  (`+=`, …) or `++`/`--` to an eligible identifier (also a use), or an initialized eligible
  scalar binding in a declaration. Nested assignments are attributed to the enclosing
  statement node. Multiple definitions on one statement share that node.
- Uses are eligible identifiers read by the statement (conditions, return expressions,
  call arguments, initializer values, etc.).
- Function parameters are defined at `ENTRY`, so uses of a parameter produce data edges
  from `n0` until a redefinition kills them; at joins with multiple reaching definitions,
  every reaching definition produces an edge.
- Dataflow equations: `IN[n] = union(OUT[p] for CFG predecessors p, ignoring self-loops)`,
  `OUT[n] = IN[n]` with each variable defined at `n` killed and replaced by `{n}`;
  `ENTRY` has empty `IN` and defines eligible parameters. Iteration stops at a fixed point
  (cap 10,000 iterations → `CONSTRUCTION_FAILED`). Edges are emitted for each reaching
  definition in `IN[use]` where the definition node differs from the use node.
- In `lite` mode no dataflow is computed and no `data` edges are emitted.

## 6. CFG construction

CFG construction is fragment-based. Each statement returns a fragment with:

- `entry`: entry node id or `None` (empty/transparent);
- `falls`: list of `(node, label)` pending fallthrough edges to the next statement;
- `breaks`: pending `break` node ids for the nearest enclosing loop/switch;
- `continues`: pending `continue` node ids for the nearest enclosing loop;
- `tops`: top-level node ids for AST attachment.

A statement sequence connects each statement's pending `falls` to the next statement's
`entry`, stops once `falls` is empty (so statements after an unconditional `return`,
`break` or `continue` are never built), and propagates pending `breaks`/`continues` to the
enclosing construct. A stray top-level `break`/`continue` is rejected as unsupported.

Synthetic flow:

- `ENTRY` connects to the first body statement with `epsilon`, or to `EXIT` with `epsilon`
  for an empty body.
- Pending body falls connect to `EXIT` with their label; every `return` node connects to
  `EXIT` with `epsilon` (in addition to any fall connection, deduplicated).

Per-construct CFG:

- **`if (cond)`**: `if --true--> then entry` (or `(if, true)` fallthrough if the then branch
  is empty) and `if --false--> else entry` (or `(if, false)` fallthrough if there is no
  else / empty else). Both branch fall lists are returned as pending falls; breaks and
  continues propagate.
- **`while (cond)`**: `loop --true--> body entry` (or a `loop --true--> loop` self-loop if
  the body is empty); body falls and continues connect to `loop` with `epsilon`; `loop
  --false--> after` unless the condition is a recognized always-true literal (`1`, `true`,
  nonzero numeric literal, optionally parenthesized); body `break`s become pending falls to
  after (`epsilon`).
- **`do { body } while (cond);`**: body statements are allocated first, then the condition
  `loop` node. Entry is the body entry (or the condition node for an empty body). Body falls
  and continues connect to the condition node (`epsilon`); the condition node
  `--true--> body entry` (or `loop --true--> loop` for an empty body) and `--false--> after`
  unless the condition is always true; body breaks become pending falls to after.
- **`for (init; cond; step)`**: init (if any) is the fragment entry and connects
  `epsilon` to the loop node. The loop node (`condition`, or always-true if the condition
  is omitted) `--true--> body entry` (or to the update node if the body is empty and an
  update exists, otherwise `loop --true--> loop`). Body falls and continues connect to the
  update node if present, else to the loop node (`epsilon`); the update node connects
  `epsilon` to the loop node. `loop --false--> after` unless the condition is omitted or a
  recognized always-true literal; body breaks become pending falls to after.
- **`switch (cond)`**: the switch node connects `--true-->` every `case`/`default` label
  node. Each label node connects `epsilon` to its arm's first statement, or falls
  `(label, epsilon)` if the arm is empty. Statements are partitioned into arms by direct
  `case_statement` children of the switch body; statements before the first case label are
  ignored (unreachable). Fallthrough is approximated by linearly connecting each arm's
  output falls to the next arm's label node (`epsilon`), so consecutive arms form a chain.
  The last arm's output falls and all arm `break`s become the switch's pending falls to
  after; arm `continue`s propagate outward. If there is no `default` arm, the switch node
  also falls `--false-->` after. A switch with zero arms falls `(switch, false)`. Any
  `default` label suppresses the `false` edge regardless of its position.

### Always-true loop detection

Only literal truthy conditions are recognized: numeric literals whose value is non-zero
(decimal, hex `0x`, binary `0b`, octal, optional float/suffix), `true`, or a parenthesized
version of these; a missing `for` condition is always true. `while (1)`, `for (;;)`,
`for (;1;)` and `do {} while (1);` therefore have no `false` fall. If such a loop has no
`break`/`return` path to `EXIT`, the reachability check below skips the function instead of
inventing post-dominators.

### Reachability, pruning and renumbering

After all CFG edges are built:

1. Compute nodes reachable from `ENTRY` (forward CFG) and nodes that can reach `EXIT`
   (backward CFG).
2. If `EXIT` is unreachable, or any reachable node cannot reach `EXIT`, raise
   `UnsupportedConstruct("infinite loop", "CFG cannot reach EXIT")` → result `skipped`,
   warning `Unsupported construct: infinite loop (CFG cannot reach EXIT)`.
3. Otherwise prune every node not reachable from `ENTRY` and its incident `ast`/`cfg`
   edges. This drops dead/unreachable statements (for example statements before the first
   `case` in a switch, or unreachable code left by other control-flow paths).
4. Renumber remaining nodes `n0…nN` in allocation order (`ENTRY` remains first, `EXIT`
   last) and remap all edges. All later analyses run on the pruned, renumbered graph.

## 7. Dominators, post-dominators and control dependence

Because every reachable node can reach `EXIT` and is reachable from `ENTRY`, both trees are
well defined.

- **Dominators**: iterative set dataflow over node index order. `dom[ENTRY] = {ENTRY}`;
  every other node starts with the universe of all nodes. Repeatedly:
  `dom[n] = {n} ∪ ∩(dom[p] for p in cfg_predecessors(n))` until no change (monotone,
  terminates). The immediate dominator `idom[n]` is the strict dominator with the largest
  `|dom[d]|` (deepest), tie-broken by smaller node index. Emit `dom` edge
  `idom[n] → n` for each node except `ENTRY`.
- **Post-dominators**: symmetric backward dataflow. `postdom[EXIT] = {EXIT}`; others start
  with the universe. Repeatedly:
  `postdom[n] = {n} ∪ ∩(postdom[s] for s in cfg_successors(n))` until no change. The
  immediate post-dominator `ipdom[n]` is the strict post-dominator with the largest
  `|postdom[d]|`, tie-broken by smaller node index. Emit `postdom` edge `ipdom[n] → n` for
  each node except `EXIT`.
- **Control edges**: post-dominator frontier as described in §5, using the computed
  `postdom`/`ipdom` sets over unique CFG edges. A walk guard (`n_nodes + 5`) protects
  against malformed chains and raises `CONSTRUCTION_FAILED` rather than looping.

Both `dom` and `postdom` are trees with exactly `N−1` edges rooted at `ENTRY`/`EXIT`
respectively; the invariant checker and validator assert this.

## 8. Dataflow eligibility and approximations

### Eligible variables

Only local scalar variables and scalar parameters with a plain identifier declarator and a
built-in scalar type are tracked:

- Types accepted as scalar: `primitive_type`, `sized_type_identifier`, `sized_type_specifier`
  (with qualifiers/storage modifiers allowed).
- Rejected as non-scalar: pointers, arrays, references, structs/unions/classes/enums,
  typedef/custom type names (`type_identifier`), qualified names, templates, `decltype`,
  placeholders. A non-simple declarator (pointer/array/reference/function) is excluded by
  its identifier name.
- Any name declared non-scalar anywhere in the function (or as a non-scalar parameter) is
  excluded, even if another declaration with the same name is scalar.
- Any name whose address is taken (`&identifier`, including identifiers nested in the
  operand of `&`) is excluded.
- Globals/extern/fields are never eligible because they are not local declarations.
- `static` locals are currently treated like ordinary local scalars (storage modifier
  allowed) — a known approximation.
- Names are tracked **flat** across the whole function; block scopes are not modeled, so
  shadowed variables with the same name are conflated.

### Expression effects

- Assignment `=` to an eligible identifier: definition only (the LHS is not a use).
- Compound assignment (`+=`, `-=`, `*=`, …) and `++`/`--` on an eligible identifier: both a
  use and a definition at the same node.
- Assignment/update to a non-simple LHS (`a[i] = v`, `s.f = v`, `*p = v`): the LHS is
  analysed for nested uses (indices, base, pointer), not for a definition.
- Declarations with an initializer: each initialized eligible scalar binding is a
  definition; initializer values are analysed for uses (and nested assignment definitions
  are attributed to the same declaration node).
- Direct callee identifier in a call is only recorded as a use if it names an eligible
  local scalar (e.g. a function pointer variable); external function names are not tracked.
  Arguments are analysed normally.
- `field_expression` (`s.f`, `p->f`): only the base expression is analysed; field names are
  ignored (no field-sensitive def-use).
- `pointer_expression`: `*p` analyses the operand as a use; `&x` is skipped entirely.
- `sizeof_expression`: skipped entirely (operand is not a use).
- Literals, type names, field identifiers and namespace/operator names are ignored.

### Known gaps and approximations

- **Pointers, aliasing, arrays, structs/fields, globals**: conservatively omitted from data
  edges. Calls are opaque statements and are not modelled as reading/writing memory through
  pointers or globals. Only the base expression of a field/array access may contribute a
  use if it happens to name an eligible scalar.
- **Shadowing/scopes**: flat name-based; shadowed variables are conflated and block scope is
  not represented.
- **Short-circuit and conditional expressions**: `&&`, `||`, `?:` are not split into
  control-flow nodes; all operands are treated as evaluated in the enclosing statement.
- **Calls**: no interprocedural analysis; function calls are opaque. Parameters are
  defined at `ENTRY` and never modelled as modified by calls.
- **Switch fallthrough**: approximated by linearly chaining consecutive arms; the switch
  predicate connects to every case/default label regardless of constant values. Statements
  before the first case label are ignored. Nested switch/case structures are only handled
  as parsed direct `case_statement` arms. `default` anywhere suppresses the `false` edge.
- **Loops**: only literal truthy conditions are recognized as always true; other conditions
  (including variables or complex expressions) get a `false` fall and are treated as
  possibly terminating. `for` init/update are modelled as separate nodes; omitted
  declarations/expressions are omitted.
- **Constant folding**: none beyond literal truthy loop conditions. Dead branches from
  constant conditions are not pruned; only unreachable statements after unconditional
  `return`/`break`/`continue` and non-reachable CFG nodes are dropped.
- **Declarations without initializers**: produce no node and no definition; a later read
  has no reaching definition until an assignment occurs.
- **`static` locals**: treated as ordinary local scalars (lifetime not modelled).
- **`sizeof`**: operand not treated as a use.
- **Typedefs / struct parameters**: excluded from dataflow by conservative type check.
- **Unsupported constructs**: functions using them are skipped with an explicit warning
  rather than approximated.
- **`NO_FUNCTION_BODY`**: defensive path only; ordinary prototypes are not extracted.
- **C++ surface**: parsed with `tree-sitter-cpp`; only the subset above is modelled.
  Overloads/namespaces are distinguished only by qualified names as parsed. Function
  templates and preprocessor-conditional functions are skipped. Constructor initializer
  lists are skipped. Lambdas/range-for/exceptions/`new`/`delete`/coroutines/etc. are
  skipped.
- **Text vs tokens**: tokens normalize literals and drop punctuation, but `text` is the
  exact trimmed source statement (multi-line text can contain literal values).

## 9. Limits, validation and failure modes

| Limit | Value | Behaviour |
|---|---|---|
| Nodes | 300 | Enforced before adding each node (`len(nodes) >= 300` raises); exactly 300 allowed, 301st triggers `NODE_LIMIT` → `skipped`, no partial graph |
| Edges | 4000 | Checked after pruning and after all six edge types are assembled and deduplicated; >4000 triggers `EDGE_LIMIT` → `skipped`, no partial graph |
| Tokens per node | 10 | Truncated to the first 10 |
| Construction work | 2,000,000 ticks | Safety cap over AST scans, node allocation, expression analysis and dataflow iterations → `CONSTRUCTION_FAILED` (`failed`) |
| Dataflow iterations | 10,000 | Convergence cap → `CONSTRUCTION_FAILED` (`failed`) |

- Node ids and `edge_counts` are always internally consistent; `stats` is computed from
  the final graph.
- Limits apply after construction semantics: synthetic `ENTRY`/`EXIT` count as nodes; all
  edge types (including `dom`, `postdom`, `control`, `data`) count toward the edge limit
  after deduplication. Nodes allocated then pruned still counted toward the node cap while
  they existed (the builder aborts at allocation time).
- Warning codes on `CagFunctionResult`:

| Code | Status | Message / meaning |
|---|---|---|
| `PARSE_FAILED` | `skipped` | `Could not parse source near line <n>` (file-level result, `function_name="<file>"`) |
| `NO_FUNCTION_BODY` | `skipped` | `Function definition has no body` |
| `UNSUPPORTED_CONSTRUCT` | `skipped` | `Unsupported construct: <construct>` (+ ` (<detail>)` for infinite loop) |
| `NODE_LIMIT` | `skipped` | `Graph exceeds node limit (max 300); function skipped` |
| `EDGE_LIMIT` | `skipped` | `Graph exceeds edge limit (max 4000); function skipped` |
| `FUNCTION_LIMIT` | `skipped` | `Function limit reached (max <cap>); function skipped` |
| `CONSTRUCTION_FAILED` | `failed` | `Graph construction failed for this function` (internal error, validation failure, work cap, recursion error) |

- All expected failures are caught in `analyze_cpp_files`; the function never raises for
  malformed or unsupported source. `ValueError` for an invalid `mode` is raised before
  processing, as specified.

## 10. Determinism

- Inputs are processed in file order, then results are sorted by
  `(filename, start_line, function_name, file_id)` with deterministic tie-breakers.
- Function extraction walks children in source order; node allocation follows source
  order with `ENTRY` first and `EXIT` last.
- Edge sets are sorted by `(edge_type_order, source_index, target_index, label or "")`,
  where `edge_type_order = ("ast", "cfg", "control", "data", "dom", "postdom")`.
- Dominator/post-dominator tie-breaks use the smallest node index; dataflow iterates in
  node index order; all set-to-list conversions are sorted before output.
- Same inputs twice produce equal `CagFunctionResult` lists and equal graphs.

## 11. Lite mode and Gate A fallback

`CAG_DEFAULT_MODE = "full"` is the default because the conservative dataflow above is
deterministic, bounded and covered by golden/invariant tests; full mode emits all six edge
families.

`mode="lite"` is the Gate A fallback: it drops **all** `data` edges, keeps `ast`, `cfg`,
`control`, `dom` and `postdom`, sets every graph's `"mode": "lite"`, and still zero-fills
all six `edge_counts` keys (so `edge_counts["data"] == 0`). Graphs are still validated
against `CagGraph`, and the model/Graph Explorer can consume the remaining edge types.

How to switch:

- Per call: `analyze_cpp_files(files, max_functions, mode="lite")` or
  `analyze_cpp_source(..., mode="lite")`.
- To make lite the global default, set `CAG_DEFAULT_MODE = "lite"` in
  `backend/app/analysis/cag/constants.py`; every graph is then labelled `mode="lite"`.
- Invalid mode values raise `ValueError(f"unsupported CAG mode: {mode!r}")`.

The choice between full and lite is always explicit in graph metadata (`graph["mode"]`);
there is no silent degradation.

## 12. Deviations from the paper

- **Statement-level graph** instead of the paper's token/line-level program dependence
  graph: one node per executable statement/control predicate plus synthetic `ENTRY`/`EXIT`;
  compound wrappers flattened; no node per expression token or operator.
- **Token embedding instead of pretrained Word2Vec**: nodes carry up to 10 normalized
  tokens (identifiers/keywords/literals, `<STR>`/`<NUM>`); W6 learns an embedding from the
  training split. No gensim/Word2Vec dependency.
- **Scoped structured-C subset**: parsed with `tree-sitter-cpp`; unsupported C/C++
  constructs are skipped with explicit warnings instead of approximated. Calls are opaque,
  no interprocedural analysis, no pointer/alias/global/field-sensitive dataflow.
- **PDG approximations**: control dependence is the post-dominator frontier of the
  statement-level CFG; data dependence is flat-name reaching definitions over conservative
  local scalars/parameters; switch fallthrough is linearly approximated; unreachable
  statements are omitted; functions whose CFG cannot reach `EXIT` are skipped.
- **Graph metadata**: `schema_version`, `mode`, `builder_version`, `stats` and `warnings`
  are included; `attention` is added only by scoring (W3/W6).

## 13. Sample-project results

Running the builder on the C files in `fixtures/sample-project/` (with `buffer.c` and
`safe.c`; non-C files are ignored) produces:

| File | Function | Lines | Status | Nodes | Edges | Edge counts (`ast/cfg/control/data/dom/postdom`) |
|---|---|---|---|---|---|---|
| `buffer.c` | `copy_name` | 8–10 | `ok` | 3 | 6 | 0 / 2 / 0 / 0 / 2 / 2 |
| `buffer.c` | `read_line` | 12–14 | `ok` | 3 | 6 | 0 / 2 / 0 / 0 / 2 / 2 |
| `buffer.c` | `format_path` | 16–18 | `ok` | 3 | 6 | 0 / 2 / 0 / 0 / 2 / 2 |
| `buffer.c` | `weight` | 20–28 | `ok` | 7 | 28 | 2 / 8 / 4 / 2 / 6 / 6 |
| `buffer.c` | `classify_buffer` | 30–57 | `ok` | 24 | 132 | 16 / 29 / 18 / 23 / 23 / 23 |
| `buffer.c` | `cleanup_example` | 59–66 | `skipped` | — | — | `UNSUPPORTED_CONSTRUCT`: `Unsupported construct: goto` |
| `safe.c` | `clamp_int` | 6–14 | `ok` | 7 | 33 | 2 / 8 / 4 / 7 / 6 / 6 |
| `safe.c` | `bounded_copy` | 16–25 | `ok` | 8 | 33 | 1 / 8 / 5 / 5 / 7 / 7 |
| `safe.c` | `count_down` | 27–34 | `ok` | 7 | 29 | 2 / 7 / 2 / 6 / 6 / 6 |

All `ok` graphs pass the frozen `CagGraph` schema and invariant checks. `cleanup_example`
uses `goto`, so it is skipped with a specific warning rather than producing a misleading
graph.

## 14. Tests

Tests live in `backend/tests/cag/` and use only `pytest`, `tree-sitter` and the production
module:

- `invariants.py`: reusable invariant checker independent of `validate.py` plus query
  helpers (`edges_of_type`, `cfg_succ`, `data_pairs`, `node_map`, `find_nodes`,
  `single_node`). Asserts plain JSON, exact keys (no `attention`), versions/mode, node ids
  and kinds, trimmed text, token limits/rules, synthetic rules, edge references and
  uniqueness, allowed labels, AST acyclicity, CFG reachability and EXIT reachability, EXIT
  no outgoing, return→EXIT, dom/postdom `N−1` trees, stats consistency, lite-mode no data
  edges, and limits.
- `test_structure.py`: node taxonomy, positions/spans, token normalization, flattening,
  empty/declaration-only statements, function extraction (namespaces, classes, out-of-line
  methods, prototypes), deterministic ordering.
- `test_control_flow.py`: straight-line, `if`, `if/else`, nested `if`, `while`, `do-while`,
  `for` (including omitted parts), `switch` with `break`/`fallthrough`/`default`,
  early return, `break`/`continue`, nested blocks, unreachable omission, infinite-loop skip.
- `test_dataflow.py`: simple def-use, parameters at ENTRY, multiple definitions at joins,
  compound assignment/update, declarations with initializers, pointer/array/address-taken
  conservative exclusions, `sizeof`, field accesses, lite mode dropping data edges.
- `test_limits_and_errors.py`: node/edge limits, malformed source (`PARSE_FAILED`),
  unsupported constructs with exact warnings, `NO_FUNCTION_BODY`, `max_functions` cap and
  `FUNCTION_LIMIT`, invalid mode, determinism, construction failure handling.
- `test_api.py`: public exports, signatures, `analyze_cpp_files([]) == []`, language
  filtering, file ordering, multi-file behavior, `analyze_cpp_source` helper.
- `test_sample_project.py`: golden results for `fixtures/sample-project` C files.

Commands:

```bash
cd backend
.venv\Scripts\python.exe -m pytest tests/cag -q
.venv\Scripts\python.exe -m pytest tests/smoke -q
```

## 15. Module layout

| File | Responsibility |
|---|---|
| `backend/app/analysis/cag/constants.py` | versions, default mode, limits (`MAX_NODES=300`, `MAX_EDGES=4000`, `MAX_TOKENS=10`, `MAX_CONSTRUCTION_WORK=2_000_000`), `EDGE_TYPES` |
| `backend/app/analysis/cag/errors.py` | internal exceptions (`UnsupportedConstruct`, `NodeLimitExceeded`, `EdgeLimitExceeded`, `ConstructionFailed`) |
| `backend/app/analysis/cag/ast_utils.py` | tree-sitter helpers, literal/token normalization, unsupported-node table, scalar/declarator/parameter helpers |
| `backend/app/analysis/cag/extract.py` | parsing, parse-failure line detection, function extraction/qualification/pre-unsupported flags |
| `backend/app/analysis/cag/builder.py` | `CagGraphBuilder`: fragments/CFG, reachability/pruning, dominators/post-dominators, control/data edges, limits, graph assembly |
| `backend/app/analysis/cag/validate.py` | schema (`CagGraph`) + invariant validation |
| `backend/app/analysis/cag/__init__.py` | frozen dataclasses, constants re-export, `analyze_cpp_files` facade, ordering/cap/mode/error mapping, `analyze_cpp_source` |
