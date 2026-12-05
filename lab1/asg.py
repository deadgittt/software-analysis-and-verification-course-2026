from dataclasses import dataclass, field

from clang_ast import node_text
from graph import Graph


EDGE_STYLES = {
    "child": {
        "color": "#6b7280", "fontcolor": "#6b7280",
        "tooltip": "Структура AST",
    },
    "refers_to": {
        "color": "#0072b2", "fontcolor": "#0072b2", "style": "dashed",
        "penwidth": "1.5", "constraint": "false",
        "tooltip": "Использование -> объявление",
    },
    "calls": {
        "color": "#009e73", "fontcolor": "#009e73", "style": "bold",
        "penwidth": "1.8", "constraint": "false",
        "tooltip": "Прямой вызов функции",
    },
    "goto_target": {
        "color": "#d55e00", "fontcolor": "#d55e00", "style": "dotted",
        "penwidth": "1.8", "constraint": "false",
        "tooltip": "Переход -> метка",
    },
    "has_type": {
        "color": "#8e44ad", "fontcolor": "#8e44ad", "style": "dotted",
        "penwidth": "1.5", "constraint": "false",
        "tooltip": "Узел -> тип",
    },
    "return_target": {
        "color": "#8c564b", "fontcolor": "#8c564b", "style": "dashed",
        "penwidth": "1.5", "constraint": "false",
        "tooltip": "Возврат -> функция",
    },
    "reads": {
        "color": "#b07d00", "fontcolor": "#b07d00", "style": "dashed",
        "penwidth": "1.5", "constraint": "false",
        "tooltip": "Операция -> читаемая переменная",
    },
    "writes": {
        "color": "#cc3366", "fontcolor": "#cc3366", "style": "bold",
        "penwidth": "1.8", "constraint": "false",
        "tooltip": "Операция -> изменяемая переменная",
    },
    "takes_address_of": {
        "color": "#00838f", "fontcolor": "#00838f", "style": "dashed",
        "penwidth": "1.5", "constraint": "false",
        "tooltip": "Взятие адреса -> объявление",
    },
    "aliases": {
        "color": "#4b5aa8", "fontcolor": "#4b5aa8", "style": "bold",
        "penwidth": "1.8", "constraint": "false",
        "tooltip": "Ссылка -> связанное объявление",
    },
}


FUNCTION_KINDS = {
    "FunctionDecl", "CXXMethodDecl", "CXXConstructorDecl",
    "CXXDestructorDecl", "CXXConversionDecl",
}
UNEVALUATED_KINDS = {"UnaryExprOrTypeTraitExpr", "CXXNoexceptExpr", "TypeTraitExpr"}


def node_label(node: dict) -> str:
    label = node["kind"]
    name = node.get("name") or node.get("referencedDecl", {}).get("name")
    if name:
        label += f" {name}"
    for key in ("opcode", "value"):
        if key in node:
            label += f" {node[key]}"
    if "type" in node:
        label += f"\n{node['type']['qualType']}"
    return label


@dataclass
class ASG:
    source: bytes = field(repr=False)
    graph: Graph = field(default_factory=Graph)
    root_id: str | None = None
    # AST ID -> вершина ASG; объявления индексируются по их declaration ID
    node_ids: dict[str, str] = field(default_factory=dict)
    declarations: dict[str, str] = field(default_factory=dict)
    ast_nodes: dict[str, dict] = field(default_factory=dict, repr=False)
    external_nodes: set[str] = field(default_factory=set)
    scope_stack: list[str] = field(default_factory=list)
    node_scopes: dict[str, str] = field(default_factory=dict)
    type_nodes: dict[str, str] = field(default_factory=dict)
    function_stack: list[str] = field(default_factory=list)
    unevaluated_depth: int = 0
    # источник, описание целевого объявления, вид семантической связи
    pending_references: list[tuple[str, dict, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        for kind, style in EDGE_STYLES.items():
            self.graph.edge_styles.setdefault(kind, dict(style))

    def add_node(self, node: dict) -> str:
        ast_id = node.get("id")
        if ast_id in self.node_ids:
            return self.node_ids[ast_id]

        node_id = f"node_{len(self.graph.nodes)}"
        self.graph.nodes[node_id] = node_label(node)
        self.graph.kinds[node_id] = node["kind"]
        self.ast_nodes[node_id] = node
        if ast_id:
            self.node_ids[ast_id] = node_id
            if node["kind"].endswith("Decl"):
                self.declarations[ast_id] = node_id
        if node["kind"] == "LabelStmt":
            self.declarations[node["declId"]] = node_id
        if self.scope_stack:
            self.node_scopes[node_id] = self.scope_stack[-1]
        type_info = node.get("type", {})
        type_name = type_info.get("desugaredQualType") or type_info.get("qualType")
        if type_name:
            self.add_type(node_id, type_name)
        return node_id

    def add_type(self, node_id: str, type_name: str) -> None:
        if type_name not in self.type_nodes:
            type_id = f"type_{len(self.type_nodes)}"
            self.type_nodes[type_name] = type_id
            self.graph.nodes[type_id] = f"TYPE\n{type_name}"
            self.graph.kinds[type_id] = "Type"
            self.graph.shapes[type_id] = "ellipse"
        self.add_edge(node_id, self.type_nodes[type_name], "has_type")

    def add_edge(self, source: str, target: str, kind: str) -> None:
        if source not in self.graph.nodes or target not in self.graph.nodes:
            raise ValueError(f"Неизвестная вершина ASG: {source} -> {target}")
        self.graph.edges.append((source, target, kind))

    def source_text(self, node_id: str) -> str:
        if node_id not in self.graph.nodes:
            raise KeyError(node_id)
        node = self.ast_nodes.get(node_id)
        if node is None or node_id in self.external_nodes or "range" not in node:
            return ""
        return node_text(node, self.source)

    def filtered_graph(self, relations: set[str]) -> Graph:
        """Структура AST и выбранные семантические связи без изменения полного ASG"""
        unknown = relations - (EDGE_STYLES.keys() - {"child"})
        if unknown:
            raise ValueError(f"Неизвестные связи ASG: {', '.join(sorted(unknown))}")
        edges = [
            edge for edge in self.graph.edges
            if edge[2].startswith("child[") or edge[2] in relations
        ]
        outgoing = {node_id: [] for node_id in self.graph.nodes}
        for source, target, kind in edges:
            outgoing[source].append(target)

        # Убираем типы и внешние объявления, которые не нужны выбранным связям
        visible = set()
        pending = [self.root_id] if self.root_id is not None else []
        while pending:
            node_id = pending.pop()
            if node_id in visible:
                continue
            visible.add(node_id)
            pending.extend(outgoing[node_id])

        return Graph(
            nodes={key: value for key, value in self.graph.nodes.items() if key in visible},
            edges=[edge for edge in edges if edge[0] in visible and edge[1] in visible],
            shapes={key: value for key, value in self.graph.shapes.items() if key in visible},
            kinds={key: value for key, value in self.graph.kinds.items() if key in visible},
            edge_styles={key: dict(value) for key, value in self.graph.edge_styles.items()},
        )

    def resolve_references(self) -> None:
        for source, declaration, kind in self.pending_references:
            decl_id = declaration["id"]
            target = self.declarations.get(decl_id)
            if target is None:
                if declaration["kind"] == "LabelDecl":
                    raise ValueError(f"Не найдена метка AST: {decl_id}")
                # Тело выбранной функции может ссылаться на внешние объявления
                target = self.add_node(declaration)
                self.external_nodes.add(target)
                self.graph.nodes[target] = "External declaration\n" + node_label(declaration)
            self.add_edge(source, target, kind)
        self.pending_references.clear()


def referenced_declaration(expression: dict) -> dict | None:
    while expression.get("kind") in ("ImplicitCastExpr", "ParenExpr"):
        expression = expression["inner"][0]
    if expression.get("kind") == "DeclRefExpr":
        return expression.get("referencedDecl")
    return None


def is_reference(declaration: dict) -> bool:
    type_info = declaration.get("type", {})
    type_name = type_info.get("desugaredQualType") or type_info.get("qualType", "")
    return type_name.rstrip().endswith("&")


def declaration_initializer(declaration: dict) -> dict | None:
    if not declaration.get("init"):
        return None
    return next(
        (child for child in reversed(declaration.get("inner", []))
         if child.get("kind") and not child["kind"].endswith("Attr")),
        None,
    )


def direct_callee(node: dict) -> dict | None:
    children = node.get("inner", [])
    if not children:
        return None
    declaration = referenced_declaration(children[0])
    if declaration and declaration.get("kind") in ("FunctionDecl", "CXXMethodDecl"):
        return declaration
    return None


def variable_accesses(expression: dict, mode: str = "read") -> tuple[dict, dict]:
    """Возможные чтения и записи простых переменных при вычислении выражения"""
    reads = {}
    writes = {}

    def visit(node: dict, access: str = "read") -> None:
        kind = node.get("kind")
        children = [child for child in node.get("inner", []) if child.get("kind")]
        if not kind or kind in UNEVALUATED_KINDS or kind in FUNCTION_KINDS or kind == "LambdaExpr":
            return
        if kind == "DeclRefExpr":
            declaration = node["referencedDecl"]
            if declaration.get("kind") in ("VarDecl", "ParmVarDecl", "BindingDecl"):
                if access in ("read", "read_write"):
                    reads[declaration["id"]] = declaration
                if access in ("write", "read_write"):
                    writes[declaration["id"]] = declaration
            return
        if kind in ("ImplicitCastExpr", "ParenExpr", "ExprWithCleanups"):
            if node.get("castKind") == "ArrayToPointerDecay":
                access = "address"
            elif node.get("castKind") == "LValueToRValue":
                access = "read"
            if children:
                visit(children[0], access)
            return
        if kind in ("BinaryOperator", "CompoundAssignOperator"):
            left, right = children
            opcode = node["opcode"]
            if opcode == "=":
                visit(left, "write")
                visit(right)
            elif kind == "CompoundAssignOperator":
                visit(left, "read_write")
                visit(right)
            elif opcode == ",":
                visit(left)
                visit(right, access)
            else:
                visit(left)
                visit(right)
            return
        if kind == "UnaryOperator":
            opcode = node["opcode"]
            if opcode in ("++", "--"):
                visit(children[0], "read_write")
            elif opcode == "&":
                visit(children[0], "address")
            else:
                # Для *p читается p, но запись в *p не является записью в p
                visit(children[0])
            return
        if kind == "ConditionalOperator":
            visit(children[0])
            visit(children[1], access)
            visit(children[2], access)
            return
        if kind == "MemberExpr":
            if children:
                visit(children[0], "read" if node.get("isArrow") else "address")
            return
        if kind in ("CallExpr", "CXXMemberCallExpr", "CXXOperatorCallExpr"):
            for child in children:
                # Передача lvalue по ссылке не означает чтение хранимого значения
                child_access = "address" if child.get("valueCategory") in ("lvalue", "xvalue") else "read"
                visit(child, child_access)
            return
        for child in children:
            visit(child)

    visit(expression, mode)
    return reads, writes


def add_access_edges(node: dict, node_id: str, asg: ASG) -> None:
    kind = node["kind"]
    children = node.get("inner", [])
    reads = {}
    writes = {}
    if kind == "DeclStmt":
        for declaration in children:
            if declaration.get("kind") != "VarDecl":
                continue
            initializer = declaration_initializer(declaration)
            if initializer is None:
                continue
            mode = "address" if is_reference(declaration) else "read"
            initializer_reads, initializer_writes = variable_accesses(initializer, mode)
            reads.update(initializer_reads)
            writes.update(initializer_writes)
            writes[declaration["id"]] = declaration
    else:
        if kind in {
            "BinaryOperator", "CompoundAssignOperator", "UnaryOperator", "ConditionalOperator",
            "CallExpr", "CXXMemberCallExpr", "CXXOperatorCallExpr",
        }:
            expression = node
        elif kind == "ReturnStmt":
            expression = children[0] if children else {}
        elif kind == "IfStmt":
            expression = children[int(bool(node.get("hasInit"))) + int(bool(node.get("hasVar")))]
        elif kind in ("WhileStmt", "SwitchStmt"):
            expression = children[-2]
        elif kind == "ForStmt":
            expression = children[2]
        elif kind == "DoStmt":
            expression = children[-1]
        else:
            return
        reads, writes = variable_accesses(expression)

    for relation, declarations in (("reads", reads), ("writes", writes)):
        for declaration in declarations.values():
            asg.pending_references.append((node_id, declaration, relation))


def build_asg_node(node: dict, asg: ASG) -> str | None:
    kind = node.get("kind")
    if not kind:
        return None  # Пустые части for представлены словарями {}
    if node.get("id") in asg.node_ids:
        return asg.node_ids[node["id"]]

    node_id = asg.add_node(node)
    if kind == "DeclRefExpr":
        asg.pending_references.append((node_id, node["referencedDecl"], "refers_to"))
    elif kind in ("CallExpr", "CXXOperatorCallExpr"):
        declaration = direct_callee(node)
        if declaration:
            asg.pending_references.append((node_id, declaration, "calls"))
    elif kind == "GotoStmt":
        declaration = {"id": node["targetLabelDeclId"], "kind": "LabelDecl"}
        asg.pending_references.append((node_id, declaration, "goto_target"))
    elif kind == "UnaryOperator" and node.get("opcode") == "&" and not asg.unevaluated_depth:
        declaration = referenced_declaration(node["inner"][0])
        if declaration:
            asg.pending_references.append((node_id, declaration, "takes_address_of"))
    elif kind == "VarDecl" and is_reference(node):
        initializer = declaration_initializer(node)
        declaration = referenced_declaration(initializer) if initializer is not None else None
        if declaration and declaration.get("kind") in ("VarDecl", "ParmVarDecl", "BindingDecl"):
            asg.pending_references.append((node_id, declaration, "aliases"))

    if kind == "ReturnStmt" and asg.function_stack:
        asg.add_edge(node_id, asg.function_stack[-1], "return_target")
    if not asg.unevaluated_depth:
        add_access_edges(node, node_id, asg)

    opens_function = kind in FUNCTION_KINDS
    opens_scope = opens_function or kind in {
        "CompoundStmt", "IfStmt", "WhileStmt",
        "ForStmt", "DoStmt", "SwitchStmt", "LambdaExpr",
    }
    if opens_scope:
        asg.scope_stack.append(node_id)
    if opens_function:
        asg.function_stack.append(node_id)
    if kind in UNEVALUATED_KINDS:
        asg.unevaluated_depth += 1
    try:
        for index, child in enumerate(node.get("inner", [])):
            child_id = build_asg_node(child, asg)
            if child_id is not None:
                asg.add_edge(node_id, child_id, f"child[{index}]")
    finally:
        if kind in UNEVALUATED_KINDS:
            asg.unevaluated_depth -= 1
        if opens_function:
            asg.function_stack.pop()
        if opens_scope:
            asg.scope_stack.pop()
    return node_id


def build_asg(function_ast: dict, source: bytes) -> ASG:
    """Структура AST, объявления, типы, обращения к переменным и цели переходов"""
    asg = ASG(source=source)
    asg.root_id = build_asg_node(function_ast, asg)
    asg.resolve_references()
    return asg
