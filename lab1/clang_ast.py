import json
import subprocess
from pathlib import Path


def parse_cpp(source: Path) -> dict:
    result = subprocess.run(
        [
            "clang++",
            "-std=c++20",
            "-Xclang", "-ast-dump=json",
            "-fsyntax-only",
            str(source),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def find_function(ast: dict, name: str) -> dict:
    # print(ast.get("inner", "????"))
    # return
    for node in ast.get("inner", []):
        if (
            node.get("kind") == "FunctionDecl"
            and node.get("name") == name
            and any(
                child["kind"] == "CompoundStmt"
                for child in node.get("inner", [])
            )
        ):
            return node

    raise ValueError(f"Функция {name} не найдена")


def node_text(node: dict, source: bytes) -> str:
    node_range = node["range"]
    begin = node_range["begin"]["offset"]
    end = node_range["end"]["offset"] + node_range["end"]["tokLen"]

    return source[begin:end].decode("utf-8")


def print_tree(node: dict, depth: int = 0) -> None:
    if not node:
        return

    label = node["kind"]

    if "name" in node:
        label += f" {node['name']}"

    if "value" in node:
        label += f" {node['value']}"

    if "referencedDecl" in node:
        ref = node["referencedDecl"]
        label += f" -> {ref.get('name', '?')}"

    print("  " * depth + label)

    for child in node.get("inner", []):
        print_tree(child, depth + 1)
