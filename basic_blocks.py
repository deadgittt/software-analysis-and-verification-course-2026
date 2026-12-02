from graph import Graph


def merge_basic_blocks(graph: Graph) -> Graph:
    """Объединяет линейные инструкции в новом графе, сохраняя структуру и переходы"""
    result = Graph(
        nodes=dict(graph.nodes),
        edges=list(graph.edges),
        shapes=dict(graph.shapes),
        kinds=dict(graph.kinds),
        edge_styles={kind: dict(style) for kind, style in graph.edge_styles.items()},
    )
    boundaries = {
        "Entry", "Exit", "LabelStmt", "GotoStmt", "ReturnStmt",
        "BreakStmt", "ContinueStmt", "IfStmt", "WhileStmt", "ForStmt",
        "DoStmt", "SwitchStmt", "ConditionalOperator",
    }

    def is_instruction(node_id: str) -> bool:
        return (
            node_id not in ("entry", "exit")
            and result.shapes.get(node_id, "box") == "box"
            and result.kinds.get(node_id) not in boundaries
        )

    while True:
        incoming = {node_id: 0 for node_id in result.nodes}
        outgoing = {node_id: 0 for node_id in result.nodes}
        for source, target, label in result.edges:
            outgoing[source] += 1
            incoming[target] += 1

        for index, (source, target, label) in enumerate(result.edges):
            if (
                source != target
                and label == ""
                and outgoing[source] == 1
                and incoming[target] == 1
                and is_instruction(source)
                and is_instruction(target)
            ):
                break
        else:
            return result

        result.nodes[source] += "\n" + result.nodes[target]
        del result.nodes[target]
        result.shapes[source] = "box"
        result.shapes.pop(target, None)
        result.kinds[source] = "BasicBlock"
        result.kinds.pop(target, None)

        # Удаляем внутреннее ребро и перенаправляем остальные к новому блоку
        result.edges = [
            (
                source if start == target else start,
                source if end == target else end,
                edge_label,
            )
            for edge_index, (start, end, edge_label) in enumerate(result.edges)
            if edge_index != index
        ]
