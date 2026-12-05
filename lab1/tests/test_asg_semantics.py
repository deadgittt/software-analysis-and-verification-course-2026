from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import unittest

from asg import build_asg
from clang_ast import find_function, parse_cpp


SOURCE = """
int sample(int y) {
    int x = y;
    int unused;
    x = y + 1;
    x += y;
    x++;
    return x;
}
void empty_return() { return; }
int conditional(int x, int y, int z) { return x ? y++ : z++; }
int shadowing(int x) { { int x = 1; x++; } return x; }
int pointer_access(int *p, int y) {
    int *q = &y;
    *p = y;
    int size = sizeof(y++);
    return size;
}
void modify(int &);
void reference_argument(int &x) { modify(x); }
using Number = int;
int typed(Number y) { Number x = y; return x; }
int nested_return(int x) {
    auto function = [](int value) { return value + 1; };
    return function(x);
}
int helper(int);
int external_call(int x) { return helper(x); }
void address_cases(int x, int *p) {
    &(x);
    &*p;
    sizeof(&x);
    &helper;
}
using Reference = int &;
void alias_cases(int x) {
    int copied = x;
    int *p = &x;
    int &r = (x);
    Reference s = r;
    const int &temporary = x + 1;
    r = 3;
}
void alias_shadowing(int x) {
    int &r = x;
    { int x = 1; int &s = x; }
}
"""


class ASGSemanticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        path = Path(directory.name) / "semantics.cpp"
        path.write_text(SOURCE, encoding="utf-8")
        cls.source = path.read_bytes()
        cls.ast = parse_cpp(path)

    def build(self, name):
        asg = build_asg(find_function(self.ast, name), self.source)
        self.assertFalse(asg.scope_stack)
        self.assertFalse(asg.function_stack)
        self.assertEqual(asg.unevaluated_depth, 0)
        self.assertFalse(asg.pending_references)
        self.assertTrue(all(a in asg.graph.nodes and b in asg.graph.nodes for a, b, _ in asg.graph.edges))
        return asg

    def node(self, asg, kind, text):
        matches = [
            key for key, node in asg.ast_nodes.items()
            if node["kind"] == kind and asg.source_text(key) == text
        ]
        self.assertEqual(len(matches), 1, (kind, text))
        return matches[0]

    def accesses(self, asg, node_id, relation):
        return {
            asg.ast_nodes[target]["name"] for source, target, kind in asg.graph.edges
            if source == node_id and kind == relation
        }

    def test_assignment_reads_right_and_writes_left(self):
        asg = self.build("sample")
        assignment = self.node(asg, "BinaryOperator", "x = y + 1")
        self.assertEqual(self.accesses(asg, assignment, "reads"), {"y"})
        self.assertEqual(self.accesses(asg, assignment, "writes"), {"x"})

    def test_compound_assignment_and_increment(self):
        asg = self.build("sample")
        assignment = self.node(asg, "CompoundAssignOperator", "x += y")
        self.assertEqual(self.accesses(asg, assignment, "reads"), {"x", "y"})
        self.assertEqual(self.accesses(asg, assignment, "writes"), {"x"})
        increment = self.node(asg, "UnaryOperator", "x++")
        self.assertEqual(self.accesses(asg, increment, "reads"), {"x"})
        self.assertEqual(self.accesses(asg, increment, "writes"), {"x"})

    def test_initialization_and_uninitialized_declaration(self):
        asg = self.build("sample")
        initialized = self.node(asg, "DeclStmt", "int x = y;")
        self.assertEqual(self.accesses(asg, initialized, "reads"), {"y"})
        self.assertEqual(self.accesses(asg, initialized, "writes"), {"x"})
        uninitialized = self.node(asg, "DeclStmt", "int unused;")
        self.assertEqual(self.accesses(asg, uninitialized, "writes"), set())

    def test_types_are_shared_and_available_on_expressions(self):
        asg = self.build("typed")
        int_type = asg.type_nodes["int"]
        self.assertEqual(asg.graph.kinds[int_type], "Type")
        self.assertEqual(asg.source_text(int_type), "")
        for node_id, node in asg.ast_nodes.items():
            type_info = node.get("type", {})
            name = type_info.get("desugaredQualType") or type_info.get("qualType")
            if name:
                self.assertIn((node_id, asg.type_nodes[name], "has_type"), asg.graph.edges)
        self.assertNotIn("Number", asg.type_nodes)

    def test_return_targets_include_void_returns(self):
        for name in ("sample", "empty_return"):
            with self.subTest(name=name):
                asg = self.build(name)
                returns = [key for key, node in asg.ast_nodes.items() if node["kind"] == "ReturnStmt"]
                for node_id in returns:
                    self.assertIn((node_id, asg.root_id, "return_target"), asg.graph.edges)

    def test_lambda_return_targets_its_own_function(self):
        asg = self.build("nested_return")
        inner = self.node(asg, "ReturnStmt", "return value + 1")
        outer = self.node(asg, "ReturnStmt", "return function(x)")
        inner_target = next(b for a, b, kind in asg.graph.edges if a == inner and kind == "return_target")
        self.assertEqual(asg.graph.kinds[inner_target], "CXXMethodDecl")
        self.assertNotEqual(inner_target, asg.root_id)
        self.assertIn((outer, asg.root_id, "return_target"), asg.graph.edges)
        call = self.node(asg, "CXXOperatorCallExpr", "function(x)")
        self.assertIn((call, inner_target, "calls"), asg.graph.edges)
        self.assertEqual(asg.ast_nodes[inner_target]["name"], "operator()")

    def test_shadowed_names_resolve_to_distinct_declarations(self):
        asg = self.build("shadowing")
        increment = self.node(asg, "UnaryOperator", "x++")
        returned = self.node(asg, "ReturnStmt", "return x")
        written = next(b for a, b, kind in asg.graph.edges if a == increment and kind == "writes")
        read = next(b for a, b, kind in asg.graph.edges if a == returned and kind == "reads")
        self.assertEqual(asg.graph.kinds[written], "VarDecl")
        self.assertEqual(asg.graph.kinds[read], "ParmVarDecl")
        self.assertNotEqual(written, read)

    def test_address_pointer_and_unevaluated_operand(self):
        asg = self.build("pointer_access")
        address = self.node(asg, "UnaryOperator", "&y")
        self.assertEqual(self.accesses(asg, address, "reads"), set())
        self.assertEqual(self.accesses(asg, address, "takes_address_of"), {"y"})
        assignment = self.node(asg, "BinaryOperator", "*p = y")
        self.assertEqual(self.accesses(asg, assignment, "reads"), {"p", "y"})
        self.assertEqual(self.accesses(asg, assignment, "writes"), set())
        increment = self.node(asg, "UnaryOperator", "y++")
        self.assertEqual(self.accesses(asg, increment, "reads"), set())
        self.assertEqual(self.accesses(asg, increment, "writes"), set())

    def test_address_targets_and_unsupported_indirection(self):
        asg = self.build("address_cases")
        address = self.node(asg, "UnaryOperator", "&(x)")
        self.assertEqual(self.accesses(asg, address, "takes_address_of"), {"x"})
        self.assertEqual(self.accesses(asg, address, "reads"), set())
        indirect = self.node(asg, "UnaryOperator", "&*p")
        self.assertEqual(self.accesses(asg, indirect, "takes_address_of"), set())
        self.assertEqual(self.accesses(asg, indirect, "reads"), {"p"})
        unevaluated = self.node(asg, "UnaryOperator", "&x")
        self.assertEqual(self.accesses(asg, unevaluated, "takes_address_of"), set())
        function_address = self.node(asg, "UnaryOperator", "&helper")
        self.assertEqual(self.accesses(asg, function_address, "takes_address_of"), {"helper"})

    def test_reference_aliases_and_chains_without_copies_or_temporaries(self):
        asg = self.build("alias_cases")
        aliases = [(a, b) for a, b, kind in asg.graph.edges if kind == "aliases"]
        names = {(asg.ast_nodes[a]["name"], asg.ast_nodes[b]["name"]) for a, b in aliases}
        self.assertEqual(names, {("r", "x"), ("s", "r")})
        binding = self.node(asg, "DeclStmt", "Reference s = r;")
        self.assertEqual(self.accesses(asg, binding, "reads"), set())
        assignment = self.node(asg, "BinaryOperator", "r = 3")
        self.assertEqual(self.accesses(asg, assignment, "writes"), {"r"})
        filtered = asg.filtered_graph({"aliases"})
        self.assertEqual(
            {kind for _, _, kind in filtered.edges if not kind.startswith("child[")},
            {"aliases"},
        )

    def test_alias_targets_distinguish_shadowed_declarations(self):
        asg = self.build("alias_shadowing")
        targets = {
            asg.ast_nodes[a]["name"]: b for a, b, kind in asg.graph.edges if kind == "aliases"
        }
        self.assertEqual(asg.graph.kinds[targets["r"]], "ParmVarDecl")
        self.assertEqual(asg.graph.kinds[targets["s"]], "VarDecl")
        self.assertNotEqual(targets["r"], targets["s"])

    def test_reference_argument_does_not_invent_effects_of_callee(self):
        asg = self.build("reference_argument")
        call = self.node(asg, "CallExpr", "modify(x)")
        self.assertEqual(self.accesses(asg, call, "reads"), set())
        self.assertEqual(self.accesses(asg, call, "writes"), set())

    def test_conditional_effects_are_possible_effects_of_both_branches(self):
        asg = self.build("conditional")
        expression = self.node(asg, "ConditionalOperator", "x ? y++ : z++")
        self.assertEqual(self.accesses(asg, expression, "reads"), {"x", "y", "z"})
        self.assertEqual(self.accesses(asg, expression, "writes"), {"y", "z"})

    def test_external_declarations_also_have_types(self):
        asg = self.build("external_call")
        self.assertEqual(len(asg.external_nodes), 1)
        external = next(iter(asg.external_nodes))
        self.assertTrue(any(a == external and kind == "has_type" for a, b, kind in asg.graph.edges))
        self.assertTrue(any(b == external and kind == "calls" for a, b, kind in asg.graph.edges))

    def test_filtered_graph_keeps_structure_and_selected_semantics(self):
        asg = self.build("sample")
        original = deepcopy(asg.graph)
        graph = asg.filtered_graph({"reads"})
        self.assertEqual(asg.graph, original)
        self.assertEqual(
            {kind for _, _, kind in graph.edges if not kind.startswith("child[")},
            {"reads"},
        )
        self.assertNotIn("Type", graph.kinds.values())
        self.assertIn(asg.root_id, graph.nodes)
        for edge in asg.graph.edges:
            if edge[2].startswith("child["):
                self.assertIn(edge, graph.edges)

    def test_filtered_graph_only_keeps_referenced_external_declarations(self):
        asg = self.build("external_call")
        returns = asg.filtered_graph({"return_target"})
        calls = asg.filtered_graph({"calls"})
        self.assertFalse(asg.external_nodes & returns.nodes.keys())
        self.assertTrue(asg.external_nodes <= calls.nodes.keys())
        combined = asg.filtered_graph({"calls", "return_target"})
        self.assertEqual(
            {kind for _, _, kind in combined.edges if not kind.startswith("child[")},
            {"calls", "return_target"},
        )


if __name__ == "__main__":
    unittest.main()
