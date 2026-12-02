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
}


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
        return node_id

    def add_edge(self, source: str, target: str, kind: str) -> None:
        if source not in self.graph.nodes or target not in self.graph.nodes:
            raise ValueError(f"Неизвестная вершина ASG: {source} -> {target}")
        self.graph.edges.append((source, target, kind))

    def source_text(self, node_id: str) -> str:
        node = self.ast_nodes[node_id]
        if node_id in self.external_nodes or "range" not in node:
            return ""
        return node_text(node, self.source)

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


def direct_callee(node: dict) -> dict | None:
    children = node.get("inner", [])
    if not children:
        return None
    callee = children[0]
    while callee.get("kind") in ("ImplicitCastExpr", "ParenExpr"):
        callee = callee["inner"][0]
    declaration = callee.get("referencedDecl")
    if declaration and declaration.get("kind") == "FunctionDecl":
        return declaration
    return None


def build_asg_node(node: dict, asg: ASG) -> str | None:
    kind = node.get("kind")
    if not kind:
        return None  # Пустые части for представлены словарями {}
    if node.get("id") in asg.node_ids:
        return asg.node_ids[node["id"]]

    node_id = asg.add_node(node)
    if kind == "DeclRefExpr":
        asg.pending_references.append((node_id, node["referencedDecl"], "refers_to"))
    elif kind == "CallExpr":
        declaration = direct_callee(node)
        if declaration:
            asg.pending_references.append((node_id, declaration, "calls"))
    elif kind == "GotoStmt":
        declaration = {"id": node["targetLabelDeclId"], "kind": "LabelDecl"}
        asg.pending_references.append((node_id, declaration, "goto_target"))

    opens_scope = kind in {
        "FunctionDecl", "CXXMethodDecl", "CompoundStmt", "IfStmt", "WhileStmt",
        "ForStmt", "DoStmt", "SwitchStmt", "LambdaExpr",
    }
    if opens_scope:
        asg.scope_stack.append(node_id)
    try:
        for index, child in enumerate(node.get("inner", [])):
            child_id = build_asg_node(child, asg)
            if child_id is not None:
                asg.add_edge(node_id, child_id, f"child[{index}]")
    finally:
        if opens_scope:
            asg.scope_stack.pop()
    return node_id


def build_asg(function_ast: dict, source: bytes) -> ASG:
    """структура AST, ссылки на объявления, вызовы и метки"""
    asg = ASG(source=source)
    asg.root_id = build_asg_node(function_ast, asg)
    asg.resolve_references()
    return asg
