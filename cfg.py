from dataclasses import dataclass, field

from graph import Graph
from clang_ast import (
    find_function,
    print_tree,
)

# Переходы к следующей инструкции: (ID исходной вершины, подпись ребра)
PendingEdges = list[tuple[str, str]]


@dataclass
class FunctionContext:
    # ID объявления метки в AST -> ID вершины CFG.
    label_nodes: dict[str, str] = field(default_factory=dict)


@dataclass
class LoopContext:
    break_edges: PendingEdges = field(default_factory=list)
    continue_edges: PendingEdges = field(default_factory=list)


def collect_labels(node: dict, graph: Graph, context: FunctionContext) -> None:
    if node.get("kind") == "LabelStmt":
        decl_id = node["declId"]
        if decl_id not in context.label_nodes:
            node_id = f"label_{len(context.label_nodes)}"
            context.label_nodes[decl_id] = node_id
            graph.nodes[node_id] = f"{node['name']}:"

    for child in node.get("inner", []):
        collect_labels(child, graph, context)


def node_text(node: dict, source: bytes) -> str:
    node_range = node["range"]
    begin = node_range["begin"]["offset"]
    end = node_range["end"]["offset"] + node_range["end"]["tokLen"]

    return source[begin:end].decode("utf-8")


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
    loop_context: LoopContext | None = None,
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

    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    then_end = build_statement(
        then_statement, graph, source, [(node_id, "true")], loop_context
    )

    if statement.get("hasElse"):
        else_statement = children[2]
        else_end = build_statement(
            else_statement, graph, source, [(node_id, "false")], loop_context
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
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    # У каждого вложенного цикла собственные цели break и continue.
    loop_context = LoopContext()
    body_end = build_statement(body, graph, source, [(node_id, "true")], loop_context)
    for source_id, label in body_end + loop_context.continue_edges:
        graph.edges.append((source_id, condition_entry, label))

    return [(node_id, "false")] + loop_context.break_edges


def build_for_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
) -> PendingEdges:
    children = statement["inner"]
    if len(children) != 5:
        raise NotImplementedError("Неподдерживаемая структура ForStmt")

    # Пустые части for представлены пустыми словарями, позиции сохраняем
    init, condition_variable, condition, increment, body = children
    if condition_variable:
        raise NotImplementedError("Пока поддерживается for с выражением в условии")

    if init:
        previous = build_statement(init, graph, source, previous)

    condition_entry = f"node_{len(graph.nodes)}"
    if condition:
        previous, condition_value = build_expression(condition, graph, source, previous)
    else:
        # for (;;) имеет неявное истинное условие и не имеет ложного выхода
        condition_value = "true"

    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.shapes[node_id] = "diamond"
    for source_id, label in previous:
        graph.edges.append((source_id, node_id, label))

    loop_context = LoopContext()
    body_end = build_statement(body, graph, source, [(node_id, "true")], loop_context)
    iteration_end = body_end + loop_context.continue_edges

    # continue проходит через шаг; break и return шаг не выполняют
    if increment and iteration_end:
        iteration_end = build_statement(increment, graph, source, iteration_end)

    for source_id, label in iteration_end:
        graph.edges.append((source_id, condition_entry, label))

    false_edges = [(node_id, "false")] if condition else []
    return false_edges + loop_context.break_edges


def build_do_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
) -> PendingEdges:
    children = statement["inner"]
    if len(children) != 2:
        raise NotImplementedError("Неподдерживаемая структура DoStmt")
    body, condition = children

    # Первый вход и повторные итерации начинаются с тела
    body_entry = f"node_{len(graph.nodes)}"
    loop_context = LoopContext()
    body_end = build_statement(body, graph, source, previous, loop_context)

    condition_previous = body_end + loop_context.continue_edges
    if not condition_previous:
        # Все пути тела завершились break'ом, return'ом или бесконечным циклом
        return loop_context.break_edges

    condition_previous, condition_value = build_expression(
        condition, graph, source, condition_previous
    )
    node_id = f"node_{len(graph.nodes)}"
    graph.nodes[node_id] = condition_value
    graph.shapes[node_id] = "diamond"
    for source_id, label in condition_previous:
        graph.edges.append((source_id, node_id, label))

    # При пустом теле body_entry совпадёт с началом вычисления условия
    graph.edges.append((node_id, body_entry, "true"))
    return [(node_id, "false")] + loop_context.break_edges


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
        for source_id, edge_label in branch_end:
            graph.edges.append((source_id, value_id, edge_label))
        pending.append((value_id, ""))

    return pending, result


def build_statement(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: PendingEdges,
    loop_context: LoopContext | None = None,
) -> PendingEdges:
    if not previous:
        return []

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
            return build_if_stmt(statement, graph, source, previous, node_id, loop_context)

        case "WhileStmt":
            return build_while_stmt(statement, graph, source, previous)

        case "ForStmt":
            return build_for_stmt(statement, graph, source, previous)

        case "DoStmt":
            return build_do_stmt(statement, graph, source, previous)

        case "BreakStmt" | "ContinueStmt":
            if loop_context is None:
                raise ValueError("break и continue должны находиться внутри цикла")

            graph.nodes[node_id] = node_text(statement, source)
            for source_id, label in previous:
                graph.edges.append((source_id, node_id, label))

            if statement["kind"] == "BreakStmt":
                loop_context.break_edges.append((node_id, ""))
            else:
                loop_context.continue_edges.append((node_id, ""))
            return []

        case "NullStmt":
            # Пустая инструкция, например тело while (condition);
            return previous
        
        case "CompoundStmt":
            # Последовательно обработать инструкции блока
            for child in statement.get("inner", []):
                previous = build_statement(child, graph, source, previous, loop_context)

                if not previous:
                    return []
            
            return previous

        case "GotoStmt":
            pass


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

    previous = [("entry", "")]

    for statement in body.get("inner", []):
        previous = build_statement(statement, graph, source, previous)

        if not previous:
            break

    for source_id, label in previous:
        graph.edges.append((source_id, "exit", label))


    print(graph)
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
