from dataclasses import dataclass, field

from graph import Graph
from clang_ast import (
    find_function,
    node_text,
    print_tree,
)

# Переходы к следующей инструкции: (ID исходной вершины, подпись ребра)
PendingEdges = list[tuple[str, str]]


@dataclass
class FunctionContext:
    # ID объявления метки в AST -> ID вершины CFG.
    label_nodes: dict[str, str] = field(default_factory=dict)


@dataclass
class BreakContext:
    break_edges: PendingEdges = field(default_factory=list)


@dataclass
class ContinueContext:
    continue_edges: PendingEdges = field(default_factory=list)


@dataclass
class SwitchContext:
    node_id: str
    has_default: bool = False



def collect_labels(node: dict, graph: Graph, context: FunctionContext) -> None:
    if node.get("kind") == "LabelStmt":
        decl_id = node["declId"]
        if decl_id not in context.label_nodes:
            node_id = f"label_{len(context.label_nodes)}"
            context.label_nodes[decl_id] = node_id
            graph.nodes[node_id] = f"{node['name']}:"
            graph.kinds[node_id] = "LabelStmt"

    for child in node.get("inner", []):
        collect_labels(child, graph, context)


def build_decl_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    node_id: str,
) -> PendingEdges:
    for variable in statement.get("inner", []):
        if variable.get("kind") != "VarDecl":
            raise NotImplementedError("Пока поддерживаются только объявления переменных")

        variable_type = variable["type"]["qualType"]
        name = variable["name"]
        label = f"{variable_type} {name}"

        init = variable.get("init")

        if init is not None:
            if init != "c":
                raise NotImplementedError("Пока поддерживается инициализация через =")

            expression = variable["inner"][-1]
            previous, value = build_expression(
                expression, graph, source, previous
            )
            label += f" = {value}"

        node_id = f"node_{len(graph.nodes)}"
        graph.nodes[node_id] = label + ";"
        graph.kinds[node_id] = "DeclStmt"

        for source_id, edge_label in previous:
            graph.edges.append((source_id, node_id, edge_label))

        previous = [(node_id, "")]

    return previous


def build_return_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    node_id: str,
) -> PendingEdges:
    children = statement.get("inner", [])
    label = "return"

    if children:
        previous, value = build_expression(
            children[0], graph, source, previous
        )
        label = f"return {value}"

    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = label
    graph.kinds[node_id] = "ReturnStmt"

    for source_id, edge_label in previous:
        graph.edges.append((source_id, node_id, edge_label))

    graph.edges.append((node_id, "exit", ""))
    return []


def build_if_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    node_id: str,
    continue_context: ContinueContext | None = None,
    function_context: FunctionContext | None = None,
    break_context: BreakContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    if any(statement.get(flag) for flag in ("hasInit", "hasVar", "isConstexpr", "isConsteval")):
        raise NotImplementedError("Пока поддерживается обычный if с выражением в условии и такой же if-else, if-else-if")

    children = statement["inner"]
    expected_count = 3 if statement.get("hasElse") else 2
    if len(children) != expected_count:
        raise NotImplementedError("Неподдерживаемая структура IfStmt")
    condition = children[0]
    then_statement = children[1]

    previous, condition_value = build_expression(
        condition, graph, source, previous
    )

    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.kinds[node_id] = "IfStmt"

    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    then_end = build_statement(
        then_statement, graph, source, [(node_id, "true")], continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )

    if statement.get("hasElse"):
        else_statement = children[2]
        else_end = build_statement(
            else_statement, graph, source, [(node_id, "false")], continue_context, function_context,
            break_context=break_context, switch_context=switch_context,
        )
    else:
        # Без else ложный переход ждёт следующую инструкцию после if
        else_end = [(node_id, "false")]

    return then_end + else_end


def build_while_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    function_context: FunctionContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    children = statement["inner"]
    if statement.get("hasVar") or len(children) != 2:
        raise NotImplementedError("Пока поддерживается while с выражением в условии")
    condition, body = children

    # Возвращаемся к началу вычисления условия, включая вложенные тернарники.
    condition_entry = f"node_{len(graph.nodes)}"
    previous, condition_value = build_expression(condition, graph, source, previous)

    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.kinds[node_id] = "WhileStmt"
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    # У каждого вложенного цикла собственные контексты break и continue.
    break_context = BreakContext()
    continue_context = ContinueContext()
    body_end = build_statement(
        body, graph, source, [(node_id, "true")], continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )
    for source_id, label in body_end + continue_context.continue_edges:
        graph.edges.append((source_id, condition_entry, label))

    return [(node_id, "false")] + break_context.break_edges


def build_for_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    function_context: FunctionContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    children = statement["inner"]
    if len(children) != 5:
        raise NotImplementedError("Неподдерживаемая структура ForStmt")

    # Пустые части for представлены пустыми словарями, позиции сохраняем
    init, condition_variable, condition, increment, body = children
    if condition_variable:
        raise NotImplementedError("Пока поддерживается for с выражением в условии")

    if init:
        previous = build_statement(init, graph, source, previous, function_context=function_context)

    condition_entry = f"node_{len(graph.nodes)}"
    if condition:
        previous, condition_value = build_expression(condition, graph, source, previous)
    else:
        # for (;;) имеет неявное истинное условие и не имеет ложного выхода
        condition_value = "true"

    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.kinds[node_id] = "ForStmt"
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    break_context = BreakContext()
    continue_context = ContinueContext()
    body_end = build_statement(
        body, graph, source, [(node_id, "true")], continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )
    iteration_end = body_end + continue_context.continue_edges

    # continue проходит через шаг; break и return шаг не выполняют
    if increment and iteration_end:
        iteration_end = build_statement(
            increment, graph, source, iteration_end, function_context=function_context
        )

    for source_id, label in iteration_end:
        graph.edges.append((source_id, condition_entry, label))

    false_edges = [(node_id, "false")] if condition else []
    return false_edges + break_context.break_edges


def build_do_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    function_context: FunctionContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    children = statement["inner"]
    if len(children) != 2:
        raise NotImplementedError("Неподдерживаемая структура DoStmt")
    body, condition = children

    # Первый вход и повторные итерации начинаются с тела
    body_entry = f"node_{len(graph.nodes)}"
    break_context = BreakContext()
    continue_context = ContinueContext()
    body_end = build_statement(
        body, graph, source, previous, continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )

    condition_previous = body_end + continue_context.continue_edges
    if not condition_previous:
        # Все пути тела завершились break'ом, return'ом или бесконечным циклом
        return break_context.break_edges

    condition_previous, condition_value = build_expression(
        condition, graph, source, condition_previous
    )
    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.kinds[node_id] = "DoStmt"
    graph.shapes[node_id] = "diamond"
    for source_id, label in condition_previous:
        graph.edges.append((source_id, node_id, label))

    # При пустом теле body_entry совпадёт с началом вычисления условия
    graph.edges.append((node_id, body_entry, "true"))
    return [(node_id, "false")] + break_context.break_edges


def build_switch_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    continue_context: ContinueContext | None = None,
    function_context: FunctionContext | None = None,
) -> PendingEdges:
    children = statement["inner"]
    if statement.get("hasInit") or statement.get("hasVar") or len(children) != 2:
        raise NotImplementedError("Пока поддерживается switch с выражением без начальной инструкции")
    condition, body = children

    previous, value = build_expression(condition, graph, source, previous)
    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = f"switch ({value})"
    graph.kinds[node_id] = "SwitchStmt"
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    break_context = BreakContext()
    switch_context = SwitchContext(node_id=node_id)
    # Вход в тело осуществляется через case/default, а не через первую строку
    body_end = build_statement(
        body, graph, source, [], continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )

    pending = body_end + break_context.break_edges
    if not switch_context.has_default:
        pending.append((node_id, "no match"))
    return pending


def build_case_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    continue_context: ContinueContext | None,
    function_context: FunctionContext | None,
    break_context: BreakContext | None,
    switch_context: SwitchContext,
) -> PendingEdges:
    children = statement["inner"]
    if statement["kind"] == "CaseStmt":
        if statement.get("isGNURange") or len(children) != 2:
            raise NotImplementedError("Пока поддерживается case с одним значением")
        label = f"case {node_text(children[0], source)}"
        body = children[1]
    else:
        label = "default"
        body = children[0]
        switch_context.has_default = True

    # Сохраняем как вход от switch, так и проваливание из предыдущего case.
    incoming = previous + [(switch_context.node_id, label)]
    return build_statement(
        body, graph, source, incoming, continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )


def build_operator_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
) -> PendingEdges:
    previous, value = build_expression(statement, graph, source, previous)

    # Вычисление вложенного выражения могло добавить новые вершины.
    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = value
    graph.kinds[node_id] = statement["kind"]

    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label)) # добавление веток из прошлых вершин в данную
    return [(node_id, "")]


def has_conditional_operator(expression: dict) -> bool:
    if expression.get("kind") == "ConditionalOperator":
        return True
    return any(has_conditional_operator(child) for child in expression.get("inner", []))


def build_expression(
    expression: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
) -> tuple[PendingEdges, str]:
    """Раскрывает тернарники; возвращает переходы и текст оставшегося выражения"""
    kind = expression.get("kind")

    if kind in ("ImplicitCastExpr", "ParenExpr"):
        pending, value = build_expression(expression["inner"][0], graph, source, previous)
        if kind == "ParenExpr":
            value = f"({value})"
        return pending, value

    if kind == "ConditionalOperator":
        return build_conditional_operator(expression, graph, source, previous)

    if kind == "BinaryOperator" and expression.get("opcode") == "=":
        left, right = expression["inner"]
        if has_conditional_operator(left):
            raise NotImplementedError("Тернарник слева от присваивания пока не поддерживается")
        pending, value = build_expression(right, graph, source, previous)
        return pending, f"{node_text(left, source)} = {value}"

    if has_conditional_operator(expression):
        raise NotImplementedError(
            "Пока тернарник раскрывается только отдельно, в скобках или справа от ="
        )

    # Простые выражения пока не дробим: их вычислит использующая вершина.
    return previous, node_text(expression, source)


def build_conditional_operator(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
) -> tuple[PendingEdges, str]:
    condition, true_expression, false_expression = statement["inner"]

    previous, condition_value = build_expression(condition, graph, source, previous)
    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.kinds[node_id] = "ConditionalOperator"
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    # Обе ветки записывают выбранное значение в одно временное имя графа.
    result = f"tmp_{node_id}"
    pending = []
    for expression, label in ((true_expression, "true"), (false_expression, "false")):
        branch_end, value = build_expression(expression, graph, source, [(node_id, label)])
        value_id = f"node_{len(graph.nodes)}"
        graph.nodes[value_id] = f"{result} = {value}"
        graph.kinds[value_id] = "ValueAssignment"
        for source_id, edge_label in branch_end:
            graph.edges.append((source_id, value_id, edge_label))
        pending.append((value_id, ""))

    return pending, result


def build_goto_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    node_id: str,
    function_context: FunctionContext,
) -> PendingEdges:
    target = function_context.label_nodes[statement["targetLabelDeclId"]]
    graph.nodes[node_id] = node_text(statement, source)
    graph.kinds[node_id] = "GotoStmt"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))
    graph.edges.append((node_id, target, ""))
    return []


def build_label_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    continue_context: ContinueContext | None,
    function_context: FunctionContext,
    break_context: BreakContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    label_id = function_context.label_nodes[statement["declId"]]
    for source_id, label in previous:
        graph.edges.append((source_id, label_id, label))

    return build_statement(
        statement["inner"][0], graph, source, [(label_id, "")],
        continue_context, function_context,
        break_context=break_context, switch_context=switch_context,
    )


def remove_jump_nodes(graph: Graph) -> None:
    jump_actions = {"BreakStmt": "break", "ContinueStmt": "continue"}
    for node_id in list(graph.nodes):
        kind = graph.kinds.get(node_id)
        if kind not in ("BreakStmt", "ContinueStmt", "GotoStmt"):
            continue

        outgoing = [edge for edge in graph.edges if edge[0] == node_id]
        if len(outgoing) != 1:
            raise ValueError(f"У вершины перехода {node_id} должен быть один выход")
        _, target, outgoing_label = outgoing[0]
        if target == node_id:
            raise ValueError(f"Вершина перехода {node_id} ссылается сама на себя")

        if kind == "GotoStmt":
            action = f"goto {graph.nodes[target].removesuffix(':')}"
        else:
            action = jump_actions[kind]

        # Склеиваем подпись входа, действие перехода и подпись выхода
        graph.edges = [
            (
                source,
                target if end == node_id else end,
                ", ".join(part for part in (label, action, outgoing_label) if part)
                if end == node_id else label,
            )
            for source, end, label in graph.edges
            if source != node_id
        ]
        del graph.nodes[node_id]
        graph.shapes.pop(node_id, None)
        graph.kinds.pop(node_id, None)


def remove_unreachable(graph: Graph) -> None:
    outgoing = {node_id: [] for node_id in graph.nodes}
    for source_id, target, label in graph.edges:
        outgoing[source_id].append(target)

    reachable = set()
    pending = ["entry"]
    while pending:
        node_id = pending.pop()
        if node_id in reachable:
            continue
        reachable.add(node_id)
        pending.extend(outgoing[node_id])

    graph.nodes = {node_id: label for node_id, label in graph.nodes.items() if node_id in reachable}
    graph.shapes = {node_id: shape for node_id, shape in graph.shapes.items() if node_id in reachable}
    graph.kinds = {node_id: kind for node_id, kind in graph.kinds.items() if node_id in reachable}
    graph.edges = [
        (source_id, target, label) for source_id, target, label in graph.edges
        if source_id in reachable and target in reachable
    ]


def build_statement(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    continue_context: ContinueContext | None = None,
    function_context: FunctionContext | None = None,
    break_context: BreakContext | None = None,
    switch_context: SwitchContext | None = None,
) -> PendingEdges:
    # Пустой previous прекращает текущий путь, но не поиск меток дальше в AST.
    node_id = f"node_{len(graph.nodes)}"
    match statement.get("kind"):
        case "DeclStmt":
            # Добавить вершину объявления
            return build_decl_stmt(statement, graph, source, previous, node_id)
        
        case "ReturnStmt":
            # Добавить вершину возврата и переход к exit
            return build_return_stmt(statement, graph, source, previous, node_id)
        
        case "IfStmt":
            # Построить условие и ветки
            return build_if_stmt(
                statement, graph, source, previous, node_id, continue_context, function_context,
                break_context=break_context, switch_context=switch_context,
            )

        case "WhileStmt":
            return build_while_stmt(
                statement, graph, source, previous, function_context, switch_context
            )

        case "ForStmt":
            return build_for_stmt(
                statement, graph, source, previous, function_context, switch_context
            )

        case "DoStmt":
            return build_do_stmt(
                statement, graph, source, previous, function_context, switch_context
            )

        case "SwitchStmt":
            return build_switch_stmt(
                statement, graph, source, previous, continue_context, function_context
            )

        case "CaseStmt" | "DefaultStmt":
            if switch_context is None:
                raise ValueError("case и default должны находиться внутри switch")
            return build_case_stmt(
                statement, graph, source, previous, continue_context,
                function_context, break_context, switch_context,
            )

        case "BreakStmt" | "ContinueStmt":
            if statement["kind"] == "BreakStmt":
                if break_context is None:
                    raise ValueError("break должен находиться внутри цикла или switch")
                jump_edges = break_context.break_edges
            else:
                if continue_context is None:
                    raise ValueError("continue должен находиться внутри цикла")
                jump_edges = continue_context.continue_edges

            graph.nodes[node_id] = node_text(statement, source)
            graph.kinds[node_id] = statement["kind"]
            for source_id, label in previous:
                graph.edges.append((source_id, node_id, label))

            jump_edges.append((node_id, ""))
            return []

        case "NullStmt":
            # Пустая инструкция, например тело while (condition);
            return previous
        
        case "CompoundStmt":
            # Последовательно обработать инструкции блока
            for child in statement.get("inner", []):
                previous = build_statement(
                    child, graph, source, previous, continue_context, function_context,
                    break_context=break_context, switch_context=switch_context,
                )
            
            return previous

        case "GotoStmt":
            if function_context is None:
                raise ValueError("Для goto требуется контекст функции")
            return build_goto_stmt(statement, graph, source, previous, node_id, function_context)

        case "LabelStmt":
            if function_context is None:
                raise ValueError("Для метки требуется контекст функции")
            return build_label_stmt(
                statement, graph, source, previous, continue_context, function_context,
                break_context=break_context, switch_context=switch_context,
            )

        case "BinaryOperator" | "CompoundAssignOperator" | "UnaryOperator" | "CallExpr" | "ParenExpr" | "ImplicitCastExpr":
            return build_operator_stmt(statement, graph, source, previous)

        case "ConditionalOperator":
            pending, value = build_expression(statement, graph, source, previous)
            return pending

        case _:
            raise NotImplementedError(f"Стейтмент пока не поддерживается: {statement.get("kind")}")


def build_cfg(function_ast: dict, source: bytes) -> Graph:
    graph = Graph()
    # print_tree(function_ast)
    # print(function_ast)

    name = function_ast["name"]
    function_type = function_ast["type"]["qualType"]
    graph.nodes["entry"] = f"Вход: {name}: {function_type}"
    graph.nodes["exit"] = "Выход"
    graph.kinds["entry"] = "Entry"
    graph.kinds["exit"] = "Exit"
    graph.shapes["entry"] = "ellipse"
    graph.shapes["exit"] = "ellipse"
   # print(graph)

    body = None
    for child in function_ast.get("inner", []):
        if child.get("kind") == "CompoundStmt":
            body = child
            break
    if body is None:
        raise ValueError("У функции нет тела")

    function_context = FunctionContext()
    collect_labels(body, graph, function_context)

    previous = build_statement(
        body, graph, source, [("entry", "")], function_context=function_context
    )

    for source_id, label in previous:
        graph.edges.append((source_id, "exit", label))


    remove_unreachable(graph)
    remove_jump_nodes(graph)
    return graph




# node = {
#     "kind": "VarDecl",
#     "name": "x",
#     "id": "0x1234"
# }

# # Перебор ключей
# for key in node:
#     print(key)

# # Перебор значений
# for value in node.values():
#     print(value)

# # Перебор пар (ключ, значение)
# for key, value in node.items():
#     print(key, value)

# # или обход дочерних узлов через inner:
# for child in node.get("inner", []):
#     print(child["kind"])


# # Рекурсивный обход AST:
# def walk(node: dict, depth: int = 0):
#     print("  " * depth + node["kind"])

#     for child in node.get("inner", []):
#         walk(child, depth + 1)
