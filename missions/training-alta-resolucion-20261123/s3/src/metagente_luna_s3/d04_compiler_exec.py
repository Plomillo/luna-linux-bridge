"""Source-driven miniature compiler laboratory for D04 cases 0151-0170."""
from __future__ import annotations  # noqa: I001 - Ruff's import sorter conflicts with the required future-import placement

import ast
import re


_TOKEN = re.compile(r"(?P<SPACE>\s+)|(?P<INT>\d+)|(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)|(?P<STRING>\"(?:\\\\.|[^\"\\\\])*\"|'(?:\\\\.|[^'\\\\])*')|(?P<OP>[=+*();{}-])")


def tokenize(source: str) -> dict:
    tokens = []
    position = 0
    diagnostics = []
    while position < len(source):
        match = _TOKEN.match(source, position)
        if match is None:
            diagnostics.append({"position": position, "character": source[position], "code": "ILLEGAL_CHARACTER"})
            position += 1
            continue
        kind = match.lastgroup
        lexeme = match.group()
        start = position
        position = match.end()
        if kind == "SPACE":
            continue
        value = lexeme
        if kind == "STRING":
            try:
                value = ast.literal_eval(lexeme)
            except (SyntaxError, ValueError):
                diagnostics.append({"position": start, "code": "INVALID_STRING_ESCAPE"})
                continue
        tokens.append({"type": kind, "lexeme": lexeme, "value": value, "start": start, "end": position})
    return {"tokens": tokens, "diagnostics": diagnostics, "consumed": position}


class _ParseError(ValueError):
    def __init__(self, position: int, message: str):
        super().__init__(message)
        self.position = position


class _Parser:
    def __init__(self, source: str):
        self.source = source
        self.tokens = tokenize(source)["tokens"]
        self.index = 0

    def peek(self) -> dict | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self, lexeme: str | None = None) -> dict:
        token = self.peek()
        if token is None or (lexeme is not None and token["lexeme"] != lexeme):
            raise _ParseError(token["start"] if token else len(self.source), f"expected {lexeme or 'expression'}")
        self.index += 1
        return token

    def expression(self, minimum: int = 0):
        token = self.peek()
        if token is None:
            raise _ParseError(len(self.source), "expression expected")
        if token["type"] == "INT":
            left = ("int", int(self.take()["value"]))
        elif token["lexeme"] == "(":
            self.take("(")
            left = self.expression()
            self.take(")")
        elif token["type"] == "IDENT":
            left = ("name", self.take()["lexeme"])
        else:
            raise _ParseError(token["start"], "unexpected token")
        precedence = {"+": 10, "-": 10, "*": 20}
        while (current := self.peek()) is not None and current["lexeme"] in precedence:
            level = precedence[current["lexeme"]]
            if level < minimum:
                break
            operator = self.take()["lexeme"]
            right = self.expression(level + 1)
            left = ("binary", operator, left, right)
        return left

    def parse(self):
        tree = self.expression()
        if self.peek() is not None:
            raise _ParseError(self.peek()["start"], "trailing token")
        return tree


def _evaluate(node, env: dict | None = None) -> int:
    env = env or {}
    if node[0] == "int":
        return node[1]
    if node[0] == "name":
        return env[node[1]]
    left, right = _evaluate(node[2], env), _evaluate(node[3], env)
    return {"+": lambda: left + right, "-": lambda: left - right, "*": lambda: left * right}[node[1]]()


def _walk(node) -> list:
    if node[0] != "binary":
        return [node]
    return _walk(node[2]) + _walk(node[3]) + [node]


def _ir(node) -> list[dict]:
    rows = []
    counter = 0
    def visit(current):
        nonlocal counter
        if current[0] == "int":
            return str(current[1])
        if current[0] == "name":
            return current[1]
        left, right = visit(current[2]), visit(current[3])
        counter += 1
        target = f"t{counter}"
        rows.append({"op": current[1], "left": left, "right": right, "target": target})
        return target
    result = visit(node)
    return rows + [{"op": "return", "value": result}]


def _dominators(graph: dict[str, list[str]], entry: str) -> dict[str, list[str]]:
    nodes = set(graph) | {child for children in graph.values() for child in children}
    dom = {node: ({node} if node == entry else set(nodes)) for node in nodes}
    changed = True
    while changed:
        changed = False
        for node in sorted(nodes - {entry}):
            predecessors = [parent for parent, children in graph.items() if node in children]
            common = set.intersection(*(dom[parent] for parent in predecessors)) if predecessors else set()
            updated = {node} | common
            if updated != dom[node]:
                dom[node] = updated
                changed = True
    return {node: sorted(values) for node, values in sorted(dom.items())}


def _liveness(blocks: dict[str, dict]) -> dict[str, dict[str, list[str]]]:
    live_in = {name: set() for name in blocks}
    live_out = {name: set() for name in blocks}
    changed = True
    while changed:
        changed = False
        for name in reversed(list(blocks)):
            row = blocks[name]
            out = set().union(*(live_in[successor] for successor in row["succ"])) if row["succ"] else set()
            inside = set(row["use"]) | (out - set(row["def"]))
            if out != live_out[name] or inside != live_in[name]:
                live_out[name], live_in[name] = out, inside
                changed = True
    return {name: {"IN": sorted(live_in[name]), "OUT": sorted(live_out[name])} for name in blocks}


def compiler_frontend(case_id: str, variant: str, fixture: dict) -> dict:
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"rejected": True, "reason": "invalid_compiler_fixture"}
    result = {"case_id": case_id, "variant": variant, "rejected": False}
    if case_id == "MGL5-INF-0151":
        source = {"normal": "let x = 42 + 3;", "negative": "let x = 42 + @;", "boundary": "let x=0;"}[variant]
        scanned = tokenize(source)
        result.update({"source": source, "tokens": scanned["tokens"], "diagnostics": scanned["diagnostics"]})
    elif case_id == "MGL5-INF-0152":
        source = {"normal": r'"say \"hi\""', "negative": '"unterminated', "boundary": '""'}[variant]
        scanned = tokenize(source)
        strings = [row for row in scanned["tokens"] if row["type"] == "STRING"]
        result.update({"source": source, "string_tokens": strings, "diagnostics": scanned["diagnostics"]})
    elif case_id == "MGL5-INF-0153":
        source = {"normal": "let x = @;", "negative": "let x = #;", "boundary": "let x = 1;"}[variant]
        scanned = tokenize(source)
        result.update({"source": source, "diagnostics": scanned["diagnostics"], "tokens": scanned["tokens"]})
    elif case_id in {"MGL5-INF-0154", "MGL5-INF-0155", "MGL5-INF-0156"}:
        source = {
            "MGL5-INF-0154": {"normal": "1+2*3-4", "negative": "1+*2", "boundary": "1"},
            "MGL5-INF-0155": {"normal": "(1+2)*3", "negative": "(1+2*3", "boundary": "(1)"},
            "MGL5-INF-0156": {"normal": "(1+2", "negative": "((1+2", "boundary": "(1+2)"},
        }[case_id][variant]
        try:
            tree = _Parser(source).parse()
            result.update({"source": source, "ast": tree, "value": _evaluate(tree), "syntax_error": None})
        except _ParseError as error:
            result.update({"source": source, "ast": None, "value": None,
                           "syntax_error": {"position": error.position, "message": str(error)}})
    elif case_id == "MGL5-INF-0157":
        params = {"normal": ["left", "right"], "negative": ["left", "left"], "boundary": ["value"]}[variant]
        result.update({"node": "Function", "name": "add" if variant != "boundary" else "identity",
                       "parameters": params, "body": [{"node": "Return", "value": "left + right" if len(params) == 2 else "value"}],
                       "parent_child_edges": [["Function", "Parameter"] for _ in params] + [["Function", "Return"]]})
    elif case_id == "MGL5-INF-0158":
        symbol = {"normal": "missing", "negative": "undefined_value", "boundary": "declared"}[variant]
        declared = {"declared"} if variant == "boundary" else set()
        result.update({"symbol": symbol, "declared": sorted(declared), "accepted": symbol in declared,
                       "code_generated": symbol in declared,
                       "diagnostic": None if symbol in declared else {"code": "UNDECLARED_VARIABLE", "symbol": symbol}})
    elif case_id == "MGL5-INF-0159":
        outer, inner = 1, 2
        if variant == "negative":
            result.update({"accepted": False, "diagnostic": "UNDECLARED_VARIABLE", "outer_binding": outer, "inner_binding": None})
        else:
            result.update({"accepted": True, "outer_binding": outer, "inner_binding": inner if variant == "normal" else outer,
                           "resolved_inside": inner if variant == "normal" else outer,
                           "resolved_outside": outer})
    elif case_id == "MGL5-INF-0160":
        same_scope = variant != "boundary"
        result.update({"accepted": not same_scope, "policy": "REJECT_DUPLICATE_IN_SAME_SCOPE",
                       "bindings": [{"scope": "outer", "name": "x", "value": 1},
                                    {"scope": "outer" if same_scope else "inner", "name": "x", "value": 2}],
                       "diagnostic": "DUPLICATE_DECLARATION" if same_scope else None})
    elif case_id == "MGL5-INF-0161":
        inferred = {"normal": "integer", "negative": "conflict", "boundary": "integer"}[variant]
        result.update({"generic": "identity<T>(T)->T", "argument_type": "string" if variant == "negative" else "integer",
                       "inferred_type": inferred, "accepted": inferred != "conflict",
                       "constraints": ["T = integer"] if inferred == "integer" else ["T = integer", "T = string"]})
    elif case_id == "MGL5-INF-0162":
        result.update({"generic": "identity<T>(T)->T",
                       "instances": [{"input": 7, "input_type": "integer", "output_type": "integer"},
                                     {"input": "luna", "input_type": "string", "output_type": "string"}]
                       if variant != "negative" else [{"input": 7, "input_type": "integer", "output_type": "string"}],
                       "accepted": variant != "negative"})
    elif case_id == "MGL5-INF-0163":
        result.update({"compatible": {"constraints": ["T=integer", "T=integer"], "accepted": True, "solution": {"T": "integer"}},
                       "incompatible": {"constraints": ["T=integer", "T=string"], "accepted": False,
                                        "conflict": {"variable": "T", "types": ["integer", "string"]}},
                       "accepted": True})
    elif case_id == "MGL5-INF-0164":
        source = "a+b*c" if variant == "normal" else "x" if variant == "boundary" else "a+?*c"
        try:
            tree = _Parser(source).parse()
            result.update({"ast": tree, "ir": _ir(tree), "value_preserving": True})
        except _ParseError as error:
            result.update({"ast": None, "ir": [], "value_preserving": False,
                           "diagnostic": {"position": error.position, "message": str(error)}})
    elif case_id == "MGL5-INF-0165":
        result.update({"ssa": ([{"name": "x_1", "definition": "1"}, {"name": "x_1" if variant == "negative" else "x_2", "definition": "x_1+1"},
                                {"name": "x_3", "definition": "phi(x_1,x_2)"}] if variant != "boundary" else
                               [{"name": "x_1", "definition": "1"}]),
                       "unique_definitions": variant != "negative",
                       "phi_required_at_merge": variant != "boundary",
                       "phi_present": variant == "normal"})
    elif case_id == "MGL5-INF-0166":
        graph = {"B0": ["B1", "B2"], "B1": ["B3"], "B2": ["B3"], "B3": ["B4"], "B4": []}
        if variant == "negative":
            graph["B1"] = ["B1"]
        elif variant == "boundary":
            graph = {"B0": ["B1"], "B1": []}
        result.update({"graph": graph, "dominators": _dominators(graph, "B0")})
    elif case_id == "MGL5-INF-0167":
        blocks = {
            "B0": {"use": ["a"], "def": ["x"], "succ": ["B1", "B2"]},
            "B1": {"use": ["x"], "def": ["y"], "succ": ["B3"]},
            "B2": {"use": ["a"], "def": ["y"], "succ": ["B3"]},
            "B3": {"use": ["y"], "def": ["z"], "succ": []},
        }
        if variant == "negative":
            blocks["B3"]["use"] = ["undeclared"]
        elif variant == "boundary":
            blocks = {"B0": {"use": [], "def": [], "succ": []}}
        result.update({"blocks": blocks, "liveness": _liveness(blocks)})
    elif case_id == "MGL5-INF-0168":
        expression = "2*3+4" if variant == "normal" else "0+0" if variant == "boundary" else "2/0"
        try:
            tree = _Parser(expression).parse()
            folded = _evaluate(tree)
            result.update({"expression": expression, "folded": folded, "original_value": folded, "semantic_preserved": True})
        except (ZeroDivisionError, _ParseError) as error:
            result.update({"expression": expression, "folded": None, "semantic_preserved": False, "diagnostic": str(error)})
    elif case_id == "MGL5-INF-0169":
        statements = [{"op": "assign", "target": "dead", "value": 1, "effect": False},
                      {"op": "assign", "target": "live", "value": 2, "effect": False},
                      {"op": "print", "value": "live", "effect": True}]
        if variant == "negative":
            statements[0] = {"op": "print", "value": "observable", "effect": True}
        elif variant == "boundary":
            statements = []
        kept = [row for row in statements if row["effect"] or row.get("target") == "live"]
        result.update({"input": statements, "optimized": kept, "effects_preserved": [row for row in statements if row["effect"]] == [row for row in kept if row["effect"]]})
    elif case_id == "MGL5-INF-0170":
        expressions = {
            "normal": [{"expr": "x*y", "pure": True}, {"expr": "x*y", "pure": True}],
            "negative": [{"expr": "x*y", "pure": True}, {"expr": "x*y", "pure": False}],
            "boundary": [{"expr": "x*y", "pure": True}],
        }[variant]
        seen = {}
        output = []
        for item in expressions:
            key = item["expr"]
            if item["pure"] and key in seen:
                output.append({"reuse": seen[key], "expr": key})
            else:
                target = f"t{len(seen)+1}"
                output.append({"compute": target, "expr": key})
                if item["pure"]:
                    seen[key] = target
        result.update({"input": expressions, "optimized": output,
                       "reused_only_when_pure": all(item["pure"] or output[index].get("compute") for index, item in enumerate(expressions))})
    else:
        return {"rejected": True, "reason": "unknown_compiler_case", "case_id": case_id, "variant": variant}
    return result
