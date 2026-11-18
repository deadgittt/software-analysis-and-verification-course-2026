from graph import Graph
from clang_ast import (
    find_function,
    print_tree,
)

def node_text(node: dict, source: bytes) -> str:
    node_range = node["range"]
    begin = node_range["begin"]["offset"]
    end = node_range["end"]["offset"] + node_range["end"]["tokLen"]

    return source[begin:end].decode("utf-8")


def build_decl_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: str,
    node_id: str,
):
    graph.nodes[node_id] = node_text(statement, source)
    graph.edges.append((previous, node_id, ""))

def build_return_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: str,
    node_id: str,
):
    graph.nodes[node_id] = node_text(statement, source)
    graph.edges.append((previous, node_id, ""))
    graph.edges.append((node_id, "exit" , ""))

def build_if_stmt(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: str,
    node_id: str,
):
    children = statement.get("inner")
    condition = children[0]
    then_statement = children[1]

    graph.nodes[node_id] = node_text(condition, source)
    graph.edges.append((previous, node_id, ""))
    
    


def build_statement(
    statement: dict,
    graph: Graph,
    source: bytes,
    previous: str,
) -> str | None:
    node_id = f"node_{len(graph.nodes)}"
    match statement.get("kind"):
        case "DeclStmt":
            # Добавить вершину объявления
            build_decl_stmt(statement, graph, source, previous, node_id)
            return node_id
        
        case "ReturnStmt":
            # Добавить вершину возврата и переход к exit
            build_return_stmt(statement, graph, source, previous, node_id)
            return None
        
        case "IfStmt":
            # Построить условие и ветки
            build_if_stmt(statement, graph, source, previous, node_id)
            return
        
        case "CompoundStmt":
            # Последовательно обработать инструкции блока
            for child in statement.get("inner", []):
                previous = build_statement(child, graph, source, previous)

                if previous is None:
                    return None
            
            return previous
        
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
   # print(graph)

    body = None
    for child in function_ast.get("inner", []):
        if child.get("kind") == "CompoundStmt":
            body = child
            break
    if body is None:
        raise ValueError("У функции нет тела")

    previous = "entry"

    for statement in body.get("inner", []):
        previous = build_statement(statement, graph, source, previous)

        if previous is None:
            break

    if previous is not None:
        graph.edges.append((previous, "exit", ""))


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
