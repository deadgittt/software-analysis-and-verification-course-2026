import argparse
from pathlib import Path

from clang_ast import (
    parse_cpp,
    find_function,
    print_tree,
)

from cfg import build_cfg
from asg import EDGE_STYLES, build_asg
from basic_blocks import merge_basic_blocks
from dot import draw_graph


def main():
    parser = argparse.ArgumentParser(description="Анализ функции из C++ файла")
    parser.add_argument("source", type=Path, help="Путь к C++ файлу")
    parser.add_argument("function", help="Имя функции для анализа")
    parser.add_argument("--model", choices=("cfg", "asg"), default="cfg", help="Модель: cfg или asg")
    parser.add_argument(
        "--asg-edge", dest="asg_edges", action="append",
        choices=[kind for kind in EDGE_STYLES if kind != "child"],
        help="Показать только выбранные семантические связи ASG; можно повторять",
    )
    parser.add_argument(
        "--output", type=Path,
        help="Путь для графа (.svg, .png или .dot), по умолчанию output/<модель>.png",
    )
    parser.add_argument("--view", action="store_true", help="Открыть изображение графа")
    parser.add_argument(
        "--no-merge", action="store_true",
        help="Не объединять последовательные инструкции CFG в базовые блоки",
    )
    args = parser.parse_args()
    if args.asg_edges and args.model != "asg":
        parser.error("--asg-edge используется с --model asg")

    ast = parse_cpp(args.source)
    function = find_function(ast, args.function)

    source = args.source.read_bytes()
    if args.model == "asg":
        asg = build_asg(function, source)
        graph = asg.filtered_graph(set(args.asg_edges)) if args.asg_edges else asg.graph
    else:
        graph = build_cfg(function, source)
        if not args.no_merge:
            graph = merge_basic_blocks(graph)
    print(graph)
    output_path = args.output or Path("output") / f"{args.model}.png"
    try:
        output = draw_graph(
            graph, output_path, title=f"{args.model.upper()}: {args.function}", view=args.view
        )
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Ошибка отрисовки: {error}\n")
    print(f"Граф сохранён: {output}")

    # print_tree(function)


if __name__ == "__main__":
    main()
